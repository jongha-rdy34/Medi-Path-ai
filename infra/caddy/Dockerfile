# Production web image (T31): build the Vue app, then serve it with Caddy.
# Build context: repository root (see infra/docker-compose.prod.yml).
#   docs: vite.dev/guide/static-deploy, caddyserver.com/docs/running#docker-compose

FROM node:22.23.4-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Vite inlines VITE_* values at build time. The map key is public by design (domain-restricted
# in the Kakao console); server keys never reach this image.
ARG VITE_KAKAO_MAP_JS_KEY=""
ENV VITE_KAKAO_MAP_JS_KEY=${VITE_KAKAO_MAP_JS_KEY}
RUN npm run build

FROM caddy:2.10.2-alpine
COPY infra/caddy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
