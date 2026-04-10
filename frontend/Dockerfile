# ──────────────────────────────────────────────
# ViewX Frontend — Dockerfile Multi-stage
# Stage 1: Build com Node 20 Alpine
# Stage 2: Serve com Nginx Alpine (runtime mínimo)
# ──────────────────────────────────────────────

# ── Stage 1: Build ──
FROM node:20-alpine AS builder

WORKDIR /app

# Copia package.json e instala dependências antes de copiar o código
# (aproveita cache de layers do Docker)
COPY package.json ./
RUN npm install --frozen-lockfile 2>/dev/null || npm install

# Copia todo o código fonte
COPY . .

# Variável de build: URL do backend (acessada pelo browser, não pelo servidor)
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# Garante que a pasta public exista (Next.js exige na hora do build)
RUN mkdir -p public

# Build Next.js no modo standalone
RUN npm run build

# ── Stage 2: Runtime com Nginx ──
FROM nginx:1.25-alpine AS runner

# Remove config padrão do nginx
RUN rm -rf /etc/nginx/conf.d/default.conf

# Adiciona config customizada para SPA Next.js standalone
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copia artefatos do build standalone
COPY --from=builder /app/.next/standalone /app
COPY --from=builder /app/.next/static /app/.next/static
# Copia public/ apenas se existir (evita erro se vazia)
RUN mkdir -p /app/public
COPY --from=builder /app/public/ /app/public/

# Instala Node.js no runner (necessário para `node server.js` do standalone)
RUN apk add --no-cache nodejs

WORKDIR /app

EXPOSE 80

# Inicia o servidor Next.js standalone na porta 3000, 
# e o nginx como proxy reverso na porta 80
CMD ["sh", "-c", "node server.js & nginx -g 'daemon off;'"]
