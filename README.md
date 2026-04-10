# ViewX — Instagram Reels Analyzer

> Analise os 20 Reels mais recentes de qualquer perfil público do Instagram.
> Desenvolvido como prova de conceito de scraping resiliente sem serviços pagos.

## Como Rodar

```bash
git clone <repo-url>
cd viewx
docker compose up --build
```

Aguarde ~2-3 minutos (build do Playwright Chromium). Depois:

- **Frontend**: http://localhost:3000
- **API**: http://localhost:8000/docs

## Stack

| Componente | Tecnologia |
|------------|-----------|
| Backend     | Python 3.11 + FastAPI + Uvicorn |
| Scraper     | curl_cffi + Playwright + BeautifulSoup4 |
| Frontend    | Next.js 14 (App Router) + TypeScript |
| Serve       | Nginx Alpine (proxy reverso para Next.js standalone) |
| Container   | Docker + Docker Compose v3.9 |

---

## Como o Scraper Funciona

O Instagram bloqueia scrapers simples em 2025. Nossa estratégia usa **3 níveis em cascata**:

### Nível 1 — `curl_cffi` (rápido, ~2s)

Faz uma requisição HTTP ao endpoint interno não-oficial do Instagram:

```
GET https://www.instagram.com/api/v1/users/web_profile_info/?username={username}
```

O diferencial é usar `curl_cffi` com `impersonate="chrome120"` — isso copia o fingerprint TLS
exato do Chrome 120, passando pelo WAF do Instagram que bloqueia `requests`/`httpx` comuns.

**Quando falha:** IP em blocklist, cookie de sessão necessário, ou mudança de schema.

### Nível 2 — Playwright + Interceptação de Rede (~8-15s)

Lança um Chromium headless real com:
- `playwright-stealth` para remover marcadores de automação do DOM/JS
- `navigator.webdriver = undefined` injetado manualmente
- Locale `pt-BR` e timezone `America/Sao_Paulo` para parecer um usuário real

Enquanto navega para `/{username}/reels/`, intercepta respostas JSON que o Instagram carrega
automaticamente via XHR (as mesmas que o browser real usaria).

**Quando falha:** Detecção de headless, timeout de rede.

### Nível 3 — Playwright + HTML Parsing (fallback final)

Extrai todos os links `href="/reel/SHORTCODE/"` visíveis no DOM após scroll.
Métricas são parciais (sem views/likes) porque o HTML renderizado não as expõe diretamente.

### Retry e Backoff

Usado `tenacity` com backoff exponencial (2s → 8s, máximo 3 tentativas) no orquestrador.
Cada tentativa rotaciona o User-Agent entre 8 strings de Chrome/Firefox modernos.

---

## Tratamento de Erros

| Código HTTP | `error` | Causa |
|-------------|---------|-------|
| 404 | `user_not_found` | Username não existe ou conta deletada |
| 403 | `private_account` | Conta privada — sem Reels públicos |
| 429 | `rate_limited` | Instagram limitou o IP do servidor |
| 500 | `scraping_failed` | Falha geral de scraping (timeout, mudança de schema) |

Todos os erros retornam JSON no formato:
```json
{
  "error": "user_not_found",
  "message": "Usuário @xyzabc123 não encontrado no Instagram.",
  "username": "xyzabc123"
}
```

O frontend nunca crasha silenciosamente — cada código de erro tem uma mensagem amigável + dica.

---

## BÔNUS: Caption

A caption (legenda) de cada Reel é extraída nos Níveis 1 e 2, onde o JSON completo do Instagram
inclui o campo `edge_media_to_caption.edges[0].node.text` ou `caption.text`.

---

## SUPER BÔNUS: Detecção de Cross-post Facebook

O Instagram não expõe essa informação publicamente. Implementamos uma **heurística multi-sinal**:

### Sinais Detectados

| Sinal | Peso | Descrição |
|-------|------|-----------|
| Link `facebook.com` ou `fb.watch` na caption | +2 | Sinal forte — link explícito |
| Hashtag `#facebook` ou `#fb` na caption | +1 | Moderado |
| Frase como "link na bio" ou "link in bio" | +1 | Moderado — texto para outra plataforma |
| Horário de publicação 10h-12h ou 17h-19h UTC | +1 | Janelas de agendamento do Meta Business Suite |

**Regra:** `facebook_crosspost = true` se `score >= 2`

### Raciocínio

O Meta Business Suite, ferramenta oficial para cross-posting FB↔IG, agenda publicações em
horários de pico de engajamento (manhã e fim de tarde UTC). Contas que postam nessas janelas
**E** mencionam Facebook na caption têm alta probabilidade de serem cross-posts automáticos.

Quando um link do Facebook é encontrado, ele é incluído em `facebook_url`.

### Limitações

Esta é uma heurística — não é 100% precisa. Falsos positivos ocorrem para criadores que
simplesmente mencionam o Facebook nas captions sem cross-post.

---

## API Reference

### `GET /api/reels?username={username}`

Retorna os 20 Reels mais recentes do perfil.

**Schema de resposta (200):**
```json
{
  "username": "natgeo",
  "full_name": "National Geographic",
  "profile_pic_url": "https://...",
  "followers": 19000000,
  "reels": [
    {
      "id": "ABC123",
      "url": "https://www.instagram.com/reel/ABC123/",
      "thumbnail_url": "https://...",
      "published_at": "2024-03-15T14:30:00Z",
      "views": 1200000,
      "likes": 45300,
      "comments": 820,
      "caption": "Exploring the deep ocean... #nature",
      "facebook_crosspost": false,
      "facebook_url": null
    }
  ],
  "scraped_at": "2024-04-09T18:00:00Z",
  "scraper_method": "playwright_network_intercept"
}
```

### `GET /health`

Healthcheck do Docker. Retorna `{"status": "ok"}`.

---

## O que foi gerado vs modificado manualmente

| Item | Origem |
|------|--------|
| Estrutura de arquivos e Dockerfiles | Gerado por IA |
| Lógica do scraper 3 níveis (`scraper.py`) | Gerado por IA |
| Heurística de cross-post | Design gerado por IA, implementado por IA |
| Design System CSS (`globals.css`) | Gerado por IA |
| Componentes React (SearchBar, ReelCard, etc.) | Gerado por IA |
| README | Gerado por IA |

---

## Limitações Conhecidas

1. **IPs de Datacenter:** Docker em cloud (AWS, GCP) usa IPs de datacenter bloqueados pelo Instagram.
   Em localhost, o IP residencial funciona bem.

2. **Schema do Instagram muda:** O Instagram atualiza sua API interna sem aviso. O Nível 2
   (Playwright) é o mais resiliente a essas mudanças por não depender de um endpoint fixo.

3. **Contas privadas:** Impossível acessar sem autenticação. Retorna 403 corretamente.

4. **Reels recentes vs trending:** Retornamos os 20 mais recentes na ordem em que o Instagram
   os exibe (normalmente cronológico reverso).
