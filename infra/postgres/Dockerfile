# PostgreSQL d'IntelliOps : l'image officielle + pgBackRest (sauvegardes continues et chiffrees).
# Guide : docs/architecture/sauvegardes.md. Construite et publiee par la CI (ci/postgres.yml),
# utilisee en production et en staging (docker-compose.prod.yml). Le dev garde l'image officielle.
#
# pgBackRest est compile depuis ses sources (version et empreinte fixees) : le paquet Alpine
# installerait aussi un serveur PostgreSQL 18 complet a cote du 16 (poids et failles inutiles).

# Meme version que docker-compose.yml (dev) : une base creee par l'une est lisible par l'autre
ARG POSTGRES_IMAGE=postgres:16.16-alpine@sha256:81e77a4833487b8132fe4b00bedd39dc3f74b8641e387f19312a48f7de218c2e

# ----------------------------------------------------------------- compilation
FROM ${POSTGRES_IMAGE} AS build
ARG PGBACKREST_VERSION=2.58.0
ARG PGBACKREST_SHA256=2517ec0a7f66be0f1bc77795c3a19cd41c4b106699321d3ac511bc539dd2bfca
RUN apk add --no-cache build-base meson pkgconf openssl-dev lz4-dev zstd-dev bzip2-dev \
        libxml2-dev yaml-dev zlib-dev
# Sources verifiees par empreinte : un fichier modifie fait echouer la construction
ADD --checksum=sha256:${PGBACKREST_SHA256} \
    https://github.com/pgbackrest/pgbackrest/archive/refs/tags/release/${PGBACKREST_VERSION}.tar.gz \
    /tmp/pgbackrest.tar.gz
# libssh2 (depot SFTP) desactive : le depot est un stockage S3
RUN mkdir /tmp/src \
    && tar -xzf /tmp/pgbackrest.tar.gz -C /tmp/src --strip-components=1 \
    && cd /tmp/src \
    && meson setup build --buildtype=release -Dlibssh2=disabled \
    && ninja -C build

# ----------------------------------------------------------------- production
FROM ${POSTGRES_IMAGE} AS production
# Bibliotheques de pgBackRest absentes de l'image officielle ; jq lit l'etat des sauvegardes ;
# busybox-extras fournit httpd (mesures pour Prometheus, conteneur postgres-sauvegarde)
# upgrade : correctifs de securite d'Alpine sortis depuis l'image officielle
RUN apk upgrade --no-cache \
    && apk add --no-cache libbz2 libxml2 yaml jq busybox-extras su-exec
# gosu (passage de root a postgres au demarrage) est compile avec un Go ancien, dont une faille
# critique (CVE-2025-68121) : supprime, et remplace par su-exec (meme usage, sans Go). Le script de
# demarrage officiel appelle "gosu" : lien dans un AUTRE dossier, car Trivy signale encore
# l'ancien fichier s'il est remplace au meme endroit au lieu d'etre supprime
RUN rm /usr/local/bin/gosu /usr/local/bin/su-exec \
    && ln -s /sbin/su-exec /usr/bin/gosu \
    && gosu postgres true
COPY --from=build /tmp/src/build/src/pgbackrest /usr/local/bin/pgbackrest
COPY --chmod=0755 sauvegarde/ /usr/local/bin/
# Dossier du test de restauration et de ses resultats (volume) : a l'utilisateur postgres (70),
# un volume neuf reprend ces droits
RUN install -d -o postgres -g postgres -m 0700 /restauration
# Echec de la construction si une bibliotheque manque
RUN pgbackrest version
