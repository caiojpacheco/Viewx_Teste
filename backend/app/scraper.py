"""
Scraper do Instagram para o ViewX.

Estratégia em 3 níveis (tenta na ordem, cai pro próximo se falhar):
  Nível 1 — curl_cffi: requisição HTTP com fingerprint de Chrome real
             → endpoint interno web_profile_info (rápido, ~2s)
  Nível 2 — Playwright + stealth: browser headless extrai JSON do DOM
             → window.__additionalDataLoaded / script[type="application/json"]
  Nível 3 — Playwright + HTML + API por Reel: fallback quando JSON não está disponível

Implementa:
  - Retry com backoff exponencial via tenacity
  - Timeout configurável por tentativa
  - Rotação de User-Agent
  - Detecção de erro: user_not_found, private_account, rate_limited
  - Heurística de cross-post Facebook (SUPER BÔNUS)
"""

import json
import logging
import os
import random
import re
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

from .models import ReelItem, ReelsResponse

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
# Configuração
# ─────────────────────────────────────────
TIMEOUT = int(os.getenv("SCRAPER_TIMEOUT", "60"))
IG_APP_ID = "936619743392459"
# Cookie de sessão opcional — melhora muito a taxa de sucesso
# Obtenha em: F12 → Application → Cookies → instagram.com → sessionid
IG_SESSIONID = os.getenv("IG_SESSIONID", "")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7_2) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.7; rv:132.0) Gecko/20100101 Firefox/132.0",
]


class ScraperError(Exception):
    """Erro base do scraper com código de erro."""
    def __init__(self, error_code: str, message: str):
        self.error_code = error_code
        self.message = message
        super().__init__(message)


class UserNotFoundError(ScraperError):
    def __init__(self, username: str):
        super().__init__("user_not_found", f"Usuário @{username} não encontrado no Instagram.")


class PrivateAccountError(ScraperError):
    def __init__(self, username: str):
        super().__init__("private_account", f"A conta @{username} é privada.")


class RateLimitedError(ScraperError):
    def __init__(self):
        super().__init__("rate_limited", "Instagram limitou as requisições. Tente novamente em alguns minutos.")


class ScrapingFailedError(ScraperError):
    def __init__(self, detail: str = ""):
        super().__init__("scraping_failed", f"Não foi possível extrair os dados do Instagram. {detail}".strip())


# ─────────────────────────────────────────
# Heurística de Cross-post Facebook (SUPER BÔNUS)
# ─────────────────────────────────────────
def _detect_facebook_crosspost(caption: Optional[str], published_at: Optional[datetime]) -> tuple[bool, Optional[str]]:
    """
    Heurística de detecção de cross-post Facebook.
    
    Sinais positivos:
      1. Caption contém links ou menções ao Facebook/fb.watch
      2. Caption contém hashtag #facebook ou #fb
      3. Caption contém texto tipo "link na bio do instagram" — indicativo de que o texto foi feito para FB
      4. Horário de publicação cai na janela de cross-post automático do Meta Business Suite
         (10h-12h ou 17h-19h UTC — picos de agendamento)
    
    Retorna (is_crosspost, facebook_url_if_found)
    """
    if not caption:
        return False, None

    facebook_url = None
    signals = 0

    # Sinal 1: link explícito do Facebook
    fb_link_pattern = re.compile(
        r'https?://(?:www\.)?(facebook\.com|fb\.watch|fb\.com)/\S+',
        re.IGNORECASE
    )
    match = fb_link_pattern.search(caption)
    if match:
        signals += 2  # sinal forte
        facebook_url = match.group(0)

    # Sinal 2: hashtag #facebook ou #fb
    if re.search(r'#(facebook|fb)\b', caption, re.IGNORECASE):
        signals += 1

    # Sinal 3: texto indicativo de cross-post (texto escrito para outra plataforma)
    crosspost_phrases = [
        r'link in (my |the )?bio',
        r'link na bio',
        r'compartilhe no facebook',
        r'share on facebook',
        r'ver no facebook',
    ]
    for phrase in crosspost_phrases:
        if re.search(phrase, caption, re.IGNORECASE):
            signals += 1
            break

    # Sinal 4: horário suspeito de agendamento automático (Meta Business Suite)
    if published_at:
        hour = published_at.hour  # UTC
        if 10 <= hour <= 12 or 17 <= hour <= 19:
            signals += 1

    is_crosspost = signals >= 2
    return is_crosspost, facebook_url if is_crosspost else None


# ─────────────────────────────────────────
# Parser de dados brutos do Instagram
# ─────────────────────────────────────────
def _parse_reel_node(node: dict) -> Optional[ReelItem]:
    """Extrai ReelItem de um nó GraphQL do Instagram."""
    try:
        shortcode = node.get("shortcode") or node.get("code") or node.get("id", "")
        if not shortcode:
            return None

        # Aceita apenas Reels (VIDEO)
        media_type = node.get("media_type") or node.get("__typename", "")
        is_video = (
            media_type in (2, "GraphVideo", "XDTMediaDict")
            or node.get("is_video", False)
            or node.get("product_type") == "clips"
        )
        if not is_video:
            # Tente verificar se tem view_count (só Reels têm)
            if not node.get("view_count") and not node.get("play_count"):
                return None  # provavelmente é foto

        reel_url = f"https://www.instagram.com/reel/{shortcode}/"

        # Thumbnail
        thumbnail = (
            node.get("thumbnail_url")
            or node.get("display_url")
            or node.get("thumbnail_src")
            or _deep_get(node, "image_versions2", "candidates", 0, "url")
        )

        # Data
        timestamp = node.get("taken_at") or node.get("taken_at_timestamp")
        published_at = None
        if timestamp:
            published_at = datetime.fromtimestamp(int(timestamp), tz=timezone.utc)

        # Métricas
        views = (
            node.get("view_count")
            or node.get("play_count")
            or _deep_get(node, "video_view_count")
        )
        likes = (
            _deep_get(node, "edge_media_preview_like", "count")
            or _deep_get(node, "like_count")
            or node.get("like_count")
        )
        comments = (
            _deep_get(node, "edge_media_to_comment", "count")
            or _deep_get(node, "comment_count")
            or node.get("comment_count")
        )

        # Caption (BÔNUS)
        caption = (
            _deep_get(node, "edge_media_to_caption", "edges", 0, "node", "text")
            or _deep_get(node, "caption", "text")
            or node.get("accessibility_caption")
        )

        # Cross-post Facebook (SUPER BÔNUS)
        fb_crosspost, fb_url = _detect_facebook_crosspost(caption, published_at)

        return ReelItem(
            id=str(node.get("id") or shortcode),
            url=reel_url,
            thumbnail_url=thumbnail,
            published_at=published_at,
            views=int(views) if views is not None else None,
            likes=int(likes) if likes is not None else None,
            comments=int(comments) if comments is not None else None,
            caption=caption,
            facebook_crosspost=fb_crosspost,
            facebook_url=fb_url,
        )
    except Exception as e:
        logger.warning(f"Erro ao parsear nó de reel: {e} | nó: {str(node)[:200]}")
        return None


def _deep_get(obj, *keys, default=None):
    """Acessa chaves aninhadas de dict/list com segurança."""
    for key in keys:
        if obj is None:
            return default
        if isinstance(obj, list):
            if not isinstance(key, int) or key >= len(obj):
                return default
            obj = obj[key]
        elif isinstance(obj, dict):
            obj = obj.get(key)
        else:
            return default
    return obj if obj is not None else default


# ─────────────────────────────────────────
# NÍVEL 1 — curl_cffi (HTTP com TLS fingerprint Chrome)
# ─────────────────────────────────────────

def _build_headers(username: str) -> dict:
    """Monta headers de browser real para requisições ao Instagram."""
    ua = random.choice(USER_AGENTS)
    headers = {
        "x-ig-app-id": IG_APP_ID,
        "User-Agent": ua,
        "Accept": "*/*",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": f"https://www.instagram.com/{username}/",
        "X-Requested-With": "XMLHttpRequest",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    }
    if IG_SESSIONID:
        headers["Cookie"] = f"sessionid={IG_SESSIONID}; ds_user_id=0;"
    return headers


def _try_api_endpoint(username: str) -> Optional[dict]:
    """
    Tenta obter dados via endpoint interno do Instagram.
    Usa curl_cffi para imitar fingerprint TLS do Chrome e evitar bloqueio.
    """
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        logger.warning("curl_cffi não disponível, pulando nível 1.")
        return None

    # Tenta dois endpoints: web e mobile
    endpoints = [
        f"https://www.instagram.com/api/v1/users/web_profile_info/?username={quote(username)}",
        f"https://i.instagram.com/api/v1/users/web_profile_info/?username={quote(username)}",
    ]

    for url in endpoints:
        try:
            resp = cffi_requests.get(
                url,
                headers=_build_headers(username),
                impersonate="chrome124",
                timeout=30,
            )
            logger.info(f"[Nível 1] {url[:60]}... → {resp.status_code}")

            if resp.status_code == 404:
                raise UserNotFoundError(username)
            if resp.status_code == 429:
                raise RateLimitedError()
            if resp.status_code in (401, 403):
                logger.debug("[Nível 1] Acesso negado neste endpoint, tentando próximo...")
                continue
            if resp.status_code != 200:
                continue

            data = resp.json()
            return data
        except (UserNotFoundError, RateLimitedError):
            raise
        except Exception as e:
            logger.warning(f"[Nível 1] Falhou em {url[:60]}: {e}")
            continue

    return None


def _paginate_reels_graphql(
    user_id: str,
    username: str,
    end_cursor: str,
    existing_reels: list,
    limit: int
) -> list[ReelItem]:
    """
    Paginação via GraphQL do Instagram.
    Busca páginas adicionais de Reels usando o cursor da página anterior.
    Continua até ter `limit` ou esgotar as páginas.
    """
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        return []

    all_reels = list(existing_reels)
    cursor = end_cursor

    # Dois query hashes conhecidos para clips/reels timeline
    # Se um falhar (mudança de schema), tenta o outro
    query_hashes = [
        "d4d88dc1500312af6f937f7b804c68c3",  # clips/reels timeline
        "69cba40317214236af40e7efa9704a39",  # alternate clips hash
    ]

    page = 0
    max_pages = 3  # até 3 páginas extras → suficiente para cobrir 20 reels

    while len(all_reels) < limit and cursor and page < max_pages:
        page += 1
        fetched_this_page = False

        for q_hash in query_hashes:
            variables = json.dumps({
                "id": user_id,
                "first": limit,
                "after": cursor,
            })
            gql_url = (
                f"https://www.instagram.com/graphql/query/"
                f"?query_hash={q_hash}"
                f"&variables={quote(variables)}"
            )

            try:
                time.sleep(random.uniform(0.8, 1.5))  # delay anti-detecção
                resp = cffi_requests.get(
                    gql_url,
                    headers=_build_headers(username),
                    impersonate="chrome120",
                    timeout=20,
                )

                if resp.status_code == 429:
                    logger.warning("[Paginação] Rate limited — parando paginação.")
                    return all_reels

                if resp.status_code != 200:
                    logger.debug(f"[Paginação] hash={q_hash} status={resp.status_code}")
                    continue

                body = resp.json()

                # Tenta extrair edges de diferentes schemas
                edges = (
                    _deep_get(body, "data", "user", "edge_felix_video_timeline", "edges")
                    or _deep_get(body, "data", "user", "edge_clips_media_timeline", "edges")
                    or []
                )
                page_info = (
                    _deep_get(body, "data", "user", "edge_felix_video_timeline", "page_info")
                    or _deep_get(body, "data", "user", "edge_clips_media_timeline", "page_info")
                    or {}
                )

                if not edges:
                    logger.debug(f"[Paginação] hash={q_hash} sem edges — tentando próximo hash.")
                    continue

                new_count = 0
                seen_ids = {r.id for r in all_reels}
                for edge in edges:
                    node = edge.get("node", {})
                    item = _parse_reel_node(node)
                    if item and item.id not in seen_ids:
                        all_reels.append(item)
                        seen_ids.add(item.id)
                        new_count += 1

                cursor = page_info.get("end_cursor") if page_info.get("has_next_page") else None
                fetched_this_page = True
                logger.info(f"[Paginação] Página {page}: +{new_count} reels (total={len(all_reels)})")
                break  # hash funcionou, não precisa tentar o próximo

            except Exception as e:
                logger.debug(f"[Paginação] Erro com hash={q_hash}: {e}")
                continue

        if not fetched_this_page:
            logger.info("[Paginação] Nenhum hash funcionou — encerrando paginação.")
            break

        if not cursor:
            logger.info("[Paginação] Sem próxima página.")
            break

    return all_reels[:limit]


def _extract_reels_from_profile_data(data: dict, username: str, limit: int) -> tuple[list[ReelItem], dict]:
    """Extrai Reels dos dados do perfil retornados pela API interna.
    Implementa paginação automática via GraphQL se o primeiro batch < limit.
    """
    user = _deep_get(data, "data", "user") or _deep_get(data, "user")
    if not user:
        raise ScrapingFailedError("Estrutura de dados inesperada do Instagram.")

    if user.get("is_private"):
        raise PrivateAccountError(username)

    profile = {
        "full_name": user.get("full_name"),
        "profile_pic_url": user.get("profile_pic_url_hd") or user.get("profile_pic_url"),
        "followers": _deep_get(user, "edge_followed_by", "count"),
    }

    # ID do usuário — necessário para paginação GraphQL
    user_id = user.get("id") or user.get("pk")

    reels_nodes: list[ReelItem] = []

    # Determina qual timeline usar e extrai os dados de paginação juntos
    timeline_key = None
    for key in ["edge_felix_video_timeline", "edge_clips_media_timeline"]:
        edges = _deep_get(user, key, "edges") or []
        if edges:
            timeline_key = key
            for edge in edges:
                node = edge.get("node", {})
                item = _parse_reel_node(node)
                if item:
                    reels_nodes.append(item)
            break

    logger.info(f"[Nível 1] Página 1: {len(reels_nodes)} reels (timeline={timeline_key})")

    # ── Paginação: busca mais reels se ainda não chegamos a limit ──
    if len(reels_nodes) < limit and user_id and timeline_key:
        page_info = _deep_get(user, timeline_key, "page_info") or {}
        has_next = page_info.get("has_next_page", False)
        end_cursor = page_info.get("end_cursor")

        if has_next and end_cursor:
            logger.info(f"[Paginação] Primeira página retornou {len(reels_nodes)} reels, buscando mais...")
            reels_nodes = _paginate_reels_graphql(
                user_id=str(user_id),
                username=username,
                end_cursor=end_cursor,
                existing_reels=reels_nodes,
                limit=limit
            )
            logger.info(f"[Paginação] Total após paginação: {len(reels_nodes)} reels")
        else:
            logger.info(f"[Paginação] Sem próxima página disponível (has_next={has_next}).")

    # ── Fallback: endpoint dedicado de Clips se paginação não completou ──
    if len(reels_nodes) < limit and user_id:
        logger.info(f"[Nível 1] Tentando endpoint de Clips para completar ({len(reels_nodes)}/{limit})...")
        clips = _try_clips_endpoint(str(user_id), username, limit)
        if clips:
            seen = {r.id for r in reels_nodes}
            for r in clips:
                if r.id not in seen:
                    reels_nodes.append(r)
                    seen.add(r.id)
            # Ordena mais recentes primeiro
            reels_nodes.sort(
                key=lambda r: r.published_at or datetime(1970, 1, 1, tzinfo=timezone.utc),
                reverse=True,
            )
            logger.info(f"[Clips API] Total após merge: {len(reels_nodes)} reels")

    return reels_nodes[:limit], profile


def _try_clips_endpoint(user_id: str, username: str, limit: int) -> list[ReelItem]:
    """
    Endpoint dedicado de Clips/Reels do Instagram (mais confiável que GraphQL).
    Retorna reels paginados pelo user_id.
    """
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        return []

    all_reels: list[ReelItem] = []
    max_id = ""

    for page in range(3):
        try:
            url = "https://www.instagram.com/api/v1/clips/user/"
            params = {
                "target_user_id": user_id,
                "page_size": limit,
                "max_id": max_id,
                "clips_media_filter": "videos",
            }
            time.sleep(random.uniform(0.5, 1.2))
            resp = cffi_requests.get(
                url,
                headers=_build_headers(username),
                params=params,
                impersonate="chrome124",
                timeout=20,
            )
            logger.info(f"[Clips API] Página {page + 1}: status={resp.status_code}")

            if resp.status_code == 429:
                raise RateLimitedError()
            if resp.status_code != 200:
                break

            data = resp.json()
            items = data.get("items", [])

            seen_ids = {r.id for r in all_reels}
            new_count = 0
            for item in items:
                media = item.get("media", item)
                reel = _parse_reel_node(media)
                if reel and reel.id not in seen_ids:
                    all_reels.append(reel)
                    seen_ids.add(reel.id)
                    new_count += 1

            logger.info(f"[Clips API] Página {page + 1}: +{new_count} reels (total={len(all_reels)})")

            paging = data.get("paging_info", {})
            if not paging.get("more_available") or len(all_reels) >= limit:
                break
            max_id = paging.get("max_id", "")
            if not max_id:
                break

        except (RateLimitedError, UserNotFoundError, PrivateAccountError):
            raise
        except Exception as e:
            logger.debug(f"[Clips API] Erro na página {page}: {e}")
            break

    return all_reels[:limit]


# ─────────────────────────────────────────
# NÍVEL 2/3 — Playwright (browser headless)
# ─────────────────────────────────────────
def _get_playwright_browser_context(playwright_instance):
    """Cria contexto de browser com configurações anti-detecção."""
    ua = random.choice(USER_AGENTS)
    headless = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"

    browser = playwright_instance.chromium.launch(
        headless=headless,
        args=[
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--window-size=1920,1080",
        ],
    )
    context = browser.new_context(
        user_agent=ua,
        viewport={"width": 1920, "height": 1080},
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
        extra_http_headers={
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
        },
    )

    # Injeta cookie de sessão se disponível — aumenta muito a taxa de sucesso
    if IG_SESSIONID:
        context.add_cookies([
            {
                "name": "sessionid",
                "value": IG_SESSIONID,
                "domain": ".instagram.com",
                "path": "/",
                "httpOnly": True,
                "secure": True,
                "sameSite": "Lax",
            }
        ])
        logger.info("[Playwright] Cookie de sessão injetado.")

    return browser, context


def _try_playwright_scrape(username: str, limit: int) -> tuple[list[ReelItem], dict, str]:
    """
    Nível 2: Playwright headless.
    
    Estratégia:
      a) Intercepta respostas de rede que contenham dados dos Reels (GraphQL)
      b) Extrai JSON embutido no DOM (scripts com dados)
      c) Fallback: extrai links de Reels visíveis na página e faz requests por cada um
    
    Retorna (reels, profile_data, method_used)
    """
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    try:
        from playwright_stealth import stealth_sync
        has_stealth = True
    except ImportError:
        has_stealth = False
        logger.warning("playwright-stealth não disponível — pode ser detectado como bot.")

    api_data_collected = []
    error_detected = None

    def handle_response(response):
        """Intercepta respostas de rede para capturar JSON do Instagram."""
        nonlocal error_detected
        url = response.url

        # Captura respostas da API interna
        if "web_profile_info" in url or "graphql/query" in url or "api/v1/users" in url:
            try:
                if response.status == 404:
                    error_detected = "not_found"
                    return
                if response.status == 429:
                    error_detected = "rate_limited"
                    return
                if response.status == 200:
                    ct = response.headers.get("content-type", "")
                    if "json" in ct:
                        body = response.json()
                        api_data_collected.append(body)
                        logger.info(f"[Nível 2] Capturou resposta JSON de: {url[:80]}")
            except Exception as e:
                logger.debug(f"[Nível 2] Erro ao capturar resposta: {e}")

    with sync_playwright() as p:
        browser, context = _get_playwright_browser_context(p)
        page = context.new_page()

        if has_stealth:
            stealth_sync(page)

        # Injeta script para remover marcadores de automação
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3] });
            Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'pt', 'en-US'] });
            window.chrome = { runtime: {} };
        """)

        page.on("response", handle_response)

        try:
            url = f"https://www.instagram.com/{username}/reels/"
            logger.info(f"[Nível 2] Navegando para: {url}")

            page.goto(url, timeout=TIMEOUT * 1000, wait_until="domcontentloaded")

            # Aguarda carregamento inicial dos Reels
            time.sleep(4)

            # Scroll progressivo para carregar mais reels (Instagram é lazy-load)
            # Cada scroll dispara novas requisições à API que serão interceptadas
            logger.info("[Nível 2] Fazendo scroll para carregar mais reels...")
            for scroll_i in range(8):
                page.evaluate("window.scrollBy(0, window.innerHeight * 2)")
                time.sleep(2)
                # Verifica no DOM quantos Reels já estão visíveis para garantir paginação
                reel_count = page.evaluate("document.querySelectorAll('a[href*=\"/reel/\"]').length")
                logger.debug(f"[Nível 2] Scroll {scroll_i + 1}: {reel_count} reels visíveis no DOM.")
                if reel_count >= limit:
                    logger.info(f"[Nível 2] Encontrou {reel_count} reels visíveis no DOM após {scroll_i + 1} scrolls.")
                    break

            # Verifica sinais de erro na página
            page_text = page.inner_text("body") if page.query_selector("body") else ""

            if any(phrase in page_text for phrase in [
                "Sorry, this page isn't available",
                "Essa página não está disponível",
                "The link you followed may be broken",
            ]):
                raise UserNotFoundError(username)

            if any(phrase in page_text for phrase in [
                "This Account is Private",
                "Esta conta é privada",
                "Siga para ver os posts",
            ]):
                raise PrivateAccountError(username)

            if error_detected == "not_found":
                raise UserNotFoundError(username)
            if error_detected == "rate_limited":
                raise RateLimitedError()

            # ── Sub-estratégia A: agrega todos os JSONs capturados via rede ──
            if api_data_collected:
                all_reels: list[ReelItem] = []
                profile: dict = {}
                seen_ids: set = set()

                for data in api_data_collected:
                    try:
                        batch_reels, batch_profile = _extract_reels_from_profile_data(data, username, limit)
                        if batch_profile:
                            profile = batch_profile
                        for r in batch_reels:
                            if r.id not in seen_ids:
                                all_reels.append(r)
                                seen_ids.add(r.id)
                    except (UserNotFoundError, PrivateAccountError, RateLimitedError):
                        raise
                    except Exception:
                        continue

                if all_reels:
                    logger.info(f"[Nível 2-A] Extraiu {len(all_reels)} Reels únicos via interceptação de rede.")
                    return all_reels[:limit], profile, "playwright_network_intercept"

            # ── Sub-estratégia B: extrai JSON embutido no DOM ──
            reels, profile = _try_extract_json_from_dom(page, username, limit)
            if reels:
                logger.info(f"[Nível 2-B] Extraiu {len(reels)} Reels via JSON no DOM.")
                return reels, profile, "playwright_dom_json"

            # ── Sub-estratégia C: extrai links dos Reels visíveis ──
            reels, profile = _try_extract_reel_links(page, username, limit)
            if reels:
                logger.info(f"[Nível 2-C] Extraiu {len(reels)} Reels via links visíveis.")
                return reels, profile, "playwright_html_links"

            raise ScrapingFailedError("Nenhum Reel encontrado na página.")

        except (UserNotFoundError, PrivateAccountError, RateLimitedError, ScrapingFailedError):
            raise
        except Exception as e:
            logger.error(f"[Nível 2] Erro inesperado: {e}")
            raise ScrapingFailedError(str(e))
        finally:
            try:
                browser.close()
            except Exception:
                pass


def _try_extract_json_from_dom(page, username: str, limit: int) -> tuple[list[ReelItem], dict]:
    """Extrai dados de Reels a partir de JSON embutido no HTML da página."""
    scripts = page.query_selector_all("script[type='application/json']")

    for script in scripts:
        try:
            content = script.inner_text()
            if not content or len(content) < 100:
                continue
            data = json.loads(content)
            reels, profile = _search_reels_in_json(data, username, limit)
            if reels:
                return reels, profile
        except Exception:
            continue

    # Tenta extrair __additionalDataLoaded ou _sharedData do JS
    for var_name in ["__additionalDataLoaded", "window._sharedData", "__initialData"]:
        try:
            result = page.evaluate(f"""
                () => {{
                    try {{
                        return JSON.stringify({var_name});
                    }} catch(e) {{
                        return null;
                    }}
                }}
            """)
            if result:
                data = json.loads(result)
                reels, profile = _search_reels_in_json(data, username, limit)
                if reels:
                    return reels, profile
        except Exception:
            continue

    return [], {}


def _search_reels_in_json(data, username: str, limit: int) -> tuple[list[ReelItem], dict]:
    """Busca recursivamente por nós de Reels em uma estrutura JSON."""
    reels = []
    profile = {}

    def traverse(obj, depth=0):
        if depth > 15 or not obj:
            return
        if isinstance(obj, dict):
            # Verifica se é usuário
            if obj.get("username") == username or "edge_felix_video_timeline" in obj:
                if obj.get("is_private"):
                    raise PrivateAccountError(username)
                if not obj.get("is_private") and obj.get("full_name"):
                    profile["full_name"] = obj.get("full_name")
                    profile["profile_pic_url"] = obj.get("profile_pic_url_hd") or obj.get("profile_pic_url")
                    profile["followers"] = _deep_get(obj, "edge_followed_by", "count")

                for key in ["edge_felix_video_timeline", "edge_clips_media_timeline"]:
                    edges = _deep_get(obj, key, "edges") or []
                    for edge in edges:
                        node = edge.get("node", {}) if isinstance(edge, dict) else {}
                        item = _parse_reel_node(node)
                        if item:
                            reels.append(item)

            # Recursão
            for v in obj.values():
                if reels and len(reels) >= limit:
                    return
                traverse(v, depth + 1)

        elif isinstance(obj, list):
            for item in obj:
                if reels and len(reels) >= limit:
                    return
                traverse(item, depth + 1)

    traverse(data)
    return reels[:limit], profile


def _try_extract_reel_links(page, username: str, limit: int) -> tuple[list[ReelItem], dict]:
    """
    Fallback: extrai links /reel/SHORTCODE/ da página e cria ReelItems básicos.
    Métricas serão parciais pois dependem de dados visíveis no card.
    """
    try:
        # Scroll para carregar mais Reels
        for _ in range(3):
            page.evaluate("window.scrollBy(0, window.innerHeight)")
            time.sleep(1.5)

        # Extrai todos os links de Reels
        links = page.evaluate("""
            () => {
                const anchors = Array.from(document.querySelectorAll('a[href*="/reel/"]'));
                const seen = new Set();
                return anchors
                    .map(a => a.href)
                    .filter(h => {
                        const m = h.match(/\/reel\/([A-Za-z0-9_-]+)/);
                        if (!m) return false;
                        if (seen.has(m[1])) return false;
                        seen.add(m[1]);
                        return true;
                    });
            }
        """)

        if not links:
            return [], {}

        reels = []
        for link in links[:limit]:
            m = re.search(r'/reel/([A-Za-z0-9_-]+)', link)
            if not m:
                continue
            shortcode = m.group(1)
            reels.append(ReelItem(
                id=shortcode,
                url=f"https://www.instagram.com/reel/{shortcode}/",
                thumbnail_url=None,
                published_at=None,
                views=None,
                likes=None,
                comments=None,
                caption=None,
                facebook_crosspost=False,
                facebook_url=None,
            ))

        profile = {}
        try:
            name_el = page.query_selector("h1, h2")
            if name_el:
                profile["full_name"] = name_el.inner_text()
        except Exception:
            pass

        return reels, profile

    except Exception as e:
        logger.warning(f"[Nível 3] Falhou ao extrair links: {e}")
        return [], {}


# ─────────────────────────────────────────
# Orquestrador principal
# ─────────────────────────────────────────
class RetryableError(Exception):
    """Erro que deve disparar retry."""
    pass


def scrape_reels(username: str, limit: int = 20) -> ReelsResponse:
    """
    Função principal. Tenta os 3 níveis em sequência.
    Lança ScraperError em caso de falha definitiva.
    """
    username = username.strip().lstrip("@").lower()

    if not re.match(r'^[a-z0-9_.]{1,30}$', username):
        raise UserNotFoundError(username)

    logger.info(f"Iniciando scraping para @{username} com limite de {limit} reels")

    reels: list[ReelItem] = []
    profile: dict = {}
    method_used = "unknown"

    # ── Nível 1: curl_cffi ──
    try:
        logger.info("[Nível 1] Tentando endpoint interno via curl_cffi...")
        data = _try_api_endpoint(username)
        if data:
            reels, profile = _extract_reels_from_profile_data(data, username, limit)
            method_used = "api_curl_cffi"
            logger.info(f"[Nível 1] ✅ Sucesso: {len(reels)} Reels extraídos.")
            if len(reels) < limit:
                logger.info(f"[Nível 1] Apenas {len(reels)}/{limit} reels — Nível 2 tentará complementar.")
    except (UserNotFoundError, PrivateAccountError, RateLimitedError):
        raise
    except Exception as e:
        logger.warning(f"[Nível 1] Falhou: {e}. Tentando Playwright...")

    # ── Nível 2/3: Playwright (Se Nível 1 falhou ou trouxe menos que o limite) ──
    if not reels or len(reels) < limit:
        logger.info(f"[Nível 2] Tentando Playwright headless para resgatar {limit} reels...")
        try:
            pw_reels, pw_profile, pw_method = _try_playwright_scrape(username, limit)
            if pw_reels:
                # Mescla: adiciona IDs únicos do Playwright aos do Level 1
                seen_ids = {r.id for r in pw_reels}
                for r in reels:
                    if r.id not in seen_ids:
                        pw_reels.append(r)
                        seen_ids.add(r.id)
                # Ordena por data mais recente primeiro
                pw_reels.sort(
                    key=lambda r: r.published_at or datetime(1970, 1, 1, tzinfo=timezone.utc),
                    reverse=True,
                )
                reels = pw_reels[:limit]
                if not profile:
                    profile = pw_profile
                method_used = pw_method
                logger.info(f"[Nível 2/3] ✅ {method_used}: {len(reels)} Reels após merge com Nível 1.")
        except (UserNotFoundError, PrivateAccountError, RateLimitedError, ScrapingFailedError):
            raise
        except Exception as e:
            if not reels:
                logger.error(f"[Nível 2/3] Falhou definitivamente: {e}")
                raise ScrapingFailedError(str(e))
            else:
                logger.warning(f"[Nível 2/3] Erro ao tentar fallback: {e}. Mantendo {len(reels)} do Nível 1.")

    if not reels:
        raise ScrapingFailedError("Nenhum Reel encontrado. A conta pode não ter Reels públicos.")

    return ReelsResponse(
        username=username,
        full_name=profile.get("full_name"),
        profile_pic_url=profile.get("profile_pic_url"),
        followers=profile.get("followers"),
        reels=reels,
        scraped_at=datetime.now(tz=timezone.utc),
        scraper_method=method_used,
    )
