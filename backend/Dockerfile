# ─────────────────────────────────────────
# ViewX Backend Dockerfile
# Base: python:3.11-slim
# Inclui Playwright + Chromium para scraping headless
# ─────────────────────────────────────────
FROM python:3.11-slim

# Metadados
LABEL maintainer="ViewX"
LABEL description="Backend FastAPI com Playwright para scraping do Instagram"

# Evita prompts interativos durante apt-get
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PLAYWRIGHT_HEADLESS=true

WORKDIR /backend

# Dependências do sistema necessárias para Playwright/Chromium
# Instalamos manualmente para compatibilidade com Debian Trixie
# (playwright --with-deps falha no Trixie por pacotes renomeados: ttf-unifont → fonts-unifont)
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Chromium runtime deps
    libglib2.0-0t64 \
    libnss3 \
    libnspr4 \
    libdbus-1-3 \
    libatk1.0-0t64 \
    libatk-bridge2.0-0t64 \
    libcups2t64 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2t64 \
    libpango-1.0-0 \
    libcairo2 \
    libatspi2.0-0 \
    libx11-6 \
    libx11-xcb1 \
    libxcb1 \
    libxext6 \
    # Fontes (substitutos Trixie dos pacotes renomeados)
    fonts-unifont \
    fonts-liberation \
    fonts-noto-color-emoji \
    # curl_cffi
    libcurl4t64 \
    # Utilitários
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copia e instala dependências Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Instala apenas o binário do Chromium (sem --with-deps, pois instalamos manualmente acima)
RUN playwright install chromium

# Copia o código da aplicação
COPY app/ ./app/

# Cria __init__.py se não existir
RUN touch app/__init__.py

# Porta de exposição
EXPOSE 8000

# Healthcheck interno
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Comando de início
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
