# syntax=docker/dockerfile:1
# =============================================================================
# IntelliOps - frontend (React 19 / Vite / Nginx)
# Cibles : development | test | production (defaut)
# Conventions communes aux Dockerfiles du projet : voir README.md (racine)
# =============================================================================

# ============================================================ base (commun)
FROM node:22.23.5-alpine@sha256:4e5e4d771c83a7427bf92fa7706b43a3bb0e0374ff2583319a4af2e46e05e694 AS base
WORKDIR /app
EXPOSE 8080

# ============================================================ dependencies (interne)
# Installation reproductible (package-lock.json) ; couche en cache tant que
# package.json / package-lock.json ne changent pas.
FROM base AS dependencies
COPY package.json package-lock.json ./
RUN npm ci

# ============================================================ development
# Vite + HMR. En local, le code est monte par Compose (node_modules/ dans un volume dedie).
FROM dependencies AS development
COPY . .
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "8080"]

# ============================================================ test (CI)
# Chaine qualite complete ; s'arrete au premier controle en erreur.
# Rapports dans /reports (recuperes par la CI).
FROM development AS test
RUN mkdir -p /reports
CMD ["sh", "-c", "npm run lint && npm run format:check && npm run type-check && npx vitest run --passWithNoTests --coverage --coverage.reporter=lcov --coverage.reportsDirectory=/reports"]

# ============================================================ build (interne)
# tsc -b && vite build  ->  /app/dist
FROM dependencies AS build
# URL publique de l'API, figee dans le bundle (jamais de secret ici).
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL
COPY . .
RUN npm run build

# ============================================================ production (image livree)
# Nginx non-root : fichiers statiques + proxy /api vers le backend.
FROM nginx/nginx-unprivileged:1.30.7-alpine-slim@sha256:8432c57ac86f178741af2b89948bd9087cb9df1c415bc1ab4d23735c4f0e3e61 AS production
LABEL org.opencontainers.image.title="intelliops-frontend" \
      org.opencontainers.image.source="https://gitlab.com/yasmina-elhnot/intelliops"
# Correctifs de securite d'Alpine sortis depuis l'image de base (root seulement pour cette etape)
USER root
RUN apk upgrade --no-cache
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
# Retour a l'utilisateur de l'image de base (nginx, uid 101) : le conteneur ne tourne jamais en root
USER 101
EXPOSE 8080
# L'image alpine-slim n'a pas curl : wget (busybox) suffit.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
