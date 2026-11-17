# syntax=docker/dockerfile:1
# Cibles : development | build | production   (production = cible par défaut)

# ============================================================ base (commun)
FROM node:22.12.0-alpine AS base
WORKDIR /app

# ============================================================ dependencies
# Installation reproductible (package-lock.json) ; couche mise en cache tant que
# package.json / package-lock.json ne changent pas.
FROM base AS dependencies
COPY package.json package-lock.json ./
RUN npm ci

# ============================================================ development
# Vite + HMR. En local, le code est monté depuis votre poste par Compose
# (ajouter le volume anonyme /app/node_modules pour ne pas le masquer).
FROM dependencies AS development
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# ============================================================ build
# tsc -b && vite build  ->  /app/dist
FROM dependencies AS build
# URL publique de l'API, figée dans le bundle (jamais de secret ici).
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL
COPY . .
RUN npm run build

# ============================================================ production (image livrée)
# Nginx non-root : uniquement des fichiers statiques, port 8080 (comme le backend).
FROM nginx/nginx-unprivileged:1.30.6-alpine-slim AS production
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
# L'image alpine-slim n'a pas curl : wget (busybox) suffit.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1