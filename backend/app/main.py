"""
ViewX Backend — FastAPI Application

Endpoint principal:
  GET /api/reels?username={username}

Healthcheck:
  GET /health
"""

import logging
import os
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .scraper import (
    scrape_reels,
    ScraperError,
    UserNotFoundError,
    PrivateAccountError,
    RateLimitedError,
    ScrapingFailedError,
)
from .models import ReelsResponse, ErrorResponse

# ─────────────────────────────────────────
# Logging
# ─────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
# App
# ─────────────────────────────────────────
app = FastAPI(
    title="ViewX API",
    description="API para análise de Reels do Instagram",
    version="1.0.0",
)

# CORS — permite o frontend Next.js (porta 3000) acessar a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Em produção, restrinja aos domínios do frontend
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────
# Exception Handlers
# ─────────────────────────────────────────
@app.exception_handler(UserNotFoundError)
async def user_not_found_handler(request: Request, exc: UserNotFoundError):
    return JSONResponse(
        status_code=404,
        content=ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            username=request.query_params.get("username"),
        ).model_dump(),
    )


@app.exception_handler(PrivateAccountError)
async def private_account_handler(request: Request, exc: PrivateAccountError):
    return JSONResponse(
        status_code=403,
        content=ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            username=request.query_params.get("username"),
        ).model_dump(),
    )


@app.exception_handler(RateLimitedError)
async def rate_limited_handler(request: Request, exc: RateLimitedError):
    return JSONResponse(
        status_code=429,
        content=ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            username=request.query_params.get("username"),
        ).model_dump(),
    )


@app.exception_handler(ScrapingFailedError)
async def scraping_failed_handler(request: Request, exc: ScrapingFailedError):
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error=exc.error_code,
            message=exc.message,
            username=request.query_params.get("username"),
        ).model_dump(),
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Erro não tratado: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error="scraping_failed",
            message="Ocorreu um erro interno inesperado.",
            username=request.query_params.get("username"),
        ).model_dump(),
    )


# ─────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────
@app.get("/health")
async def health():
    """Healthcheck para o Docker."""
    return {"status": "ok", "service": "viewx-backend"}


# Hosts permitidos no proxy de imagem (evita SSRF)
_ALLOWED_IMG_HOSTS = {
    "cdninstagram.com",
    "fbcdn.net",
    "instagram.com",
    "facebook.com",
}


def _is_safe_img_url(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https"):
            return False
        host = p.hostname or ""
        return any(host == h or host.endswith(f".{h}") for h in _ALLOWED_IMG_HOSTS)
    except Exception:
        return False


@app.get("/api/proxy/image")
async def proxy_image(url: str = Query(..., description="URL da imagem no CDN do Instagram")):
    """
    Proxy server-side para thumbnails do Instagram CDN.
    Contorna restrições de Referer/hotlink do CDN quando chamado pelo browser.
    """
    if not _is_safe_img_url(url):
        raise HTTPException(status_code=400, detail="URL não permitida.")

    try:
        from curl_cffi import requests as cffi_requests
        resp = cffi_requests.get(
            url,
            headers={
                "Referer": "https://www.instagram.com/",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Sec-Fetch-Site": "same-site",
                "Sec-Fetch-Mode": "no-cors",
                "Sec-Fetch-Dest": "image",
            },
            impersonate="chrome124",
            timeout=10,
        )
        if resp.status_code == 200:
            ct = resp.headers.get("content-type", "image/jpeg")
            return Response(
                content=resp.content,
                media_type=ct,
                headers={"Cache-Control": "public, max-age=3600"},
            )
    except Exception as e:
        logger.warning(f"[ImageProxy] Erro para {url[:80]}: {e}")

    raise HTTPException(status_code=502, detail="Não foi possível carregar a imagem.")


@app.get(
    "/api/reels",
    response_model=ReelsResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Usuário não encontrado"},
        403: {"model": ErrorResponse, "description": "Conta privada"},
        429: {"model": ErrorResponse, "description": "Rate limit do Instagram"},
        500: {"model": ErrorResponse, "description": "Erro de scraping"},
    },
    summary="Busca os 20 Reels mais recentes de um perfil público do Instagram",
)
async def get_reels(
    username: str = Query(
        ...,
        description="Username do Instagram (sem @)",
        min_length=1,
        max_length=30,
        pattern=r'^[a-zA-Z0-9_.]+$',
    )
):
    """
    Retorna os 20 Reels mais recentes de um perfil público do Instagram.

    - **username**: Username do Instagram sem o @
    - Retorna array de Reels com url, data, views, likes, comentários e caption
    - Inclui flag de cross-post Facebook (heurística)
    """
    logger.info(f"Requisição recebida: GET /api/reels?username={username}")

    try:
        result = scrape_reels(username)
        logger.info(f"Sucesso: {len(result.reels)} Reels para @{username} via {result.scraper_method}")
        return result
    except ScraperError:
        raise  # resolvido pelos exception handlers acima
    except Exception as e:
        logger.error(f"Erro inesperado para @{username}: {e}", exc_info=True)
        raise ScrapingFailedError(str(e))
