# syntax=docker/dockerfile:1
# =============================================================================
# IntelliOps - backend (Laravel 13 / PHP 8.4 / Apache)
# Cibles : development | test | production (defaut)
# Conventions communes aux Dockerfiles du projet : voir README.md (racine)
# =============================================================================

FROM composer:2.11.2@sha256:919efe8e62179c71dfd31fad035fd671fe7454211c6b2aa30a10af0ab4acedba AS composer

# ============================================================ base (commun)
FROM php:8.4.28-apache-trixie@sha256:95c1a1dfaaffef4bcfee563838c50620457a3c00196c4bf5ddb66934d707fea2 AS base
# libpq-dev ne sert qu'a compiler pdo_pgsql : on le retire, seul libpq5 (runtime) reste
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libpq5 libpq-dev unzip curl \
    && docker-php-ext-install pdo_pgsql pcntl bcmath \
    && pecl install apcu-5.1.28 && docker-php-ext-enable apcu \
    && apt-get purge -y libpq-dev \
    && a2enmod rewrite headers \
    && rm -rf /var/lib/apt/lists/*
COPY docker/apache.conf /etc/apache2/sites-available/000-default.conf
# 8080 : l'application ; 9102 : mesures HTTP pour Prometheus seulement (jamais publie, decision B2)
RUN sed -i 's/^Listen 80$/Listen 8080\nListen 9102/' /etc/apache2/ports.conf
COPY docker/php/apcu.ini "$PHP_INI_DIR/conf.d/zz-apcu.ini"
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh
WORKDIR /var/www/html
EXPOSE 8080
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["apache2-foreground"]

# ============================================================ development
# Outils de dev (PHPUnit, PHPStan, Deptrac, Pint) et mode debug.
# En local, le code est monte par Compose (vendor/ dans un volume dedie).
FROM base AS development
COPY --from=composer /usr/bin/composer /usr/local/bin/composer
RUN cp "$PHP_INI_DIR/php.ini-development" "$PHP_INI_DIR/php.ini"
COPY composer.json composer.lock ./
RUN composer install --prefer-dist --no-interaction --no-scripts --no-autoloader
COPY . .
RUN mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload \
    && chown -R www-data:www-data storage bootstrap/cache


# ============================================================ test (CI)
# Chaine qualite complete ; s'arrete au premier controle en erreur.
# Rapports dans /reports (recuperes par la CI).
FROM development AS test
# APCu aussi en ligne de commande, pour tester les compteurs HTTP avec PHPUnit
RUN pecl install pcov && docker-php-ext-enable pcov \
    && echo 'apc.enable_cli = 1' > "$PHP_INI_DIR/conf.d/zzz-apcu-cli.ini" \
    && touch .env \
    && mkdir -p /reports

# Cle temporaire generee au demarrage, uniquement pour les tests.
CMD ["sh", "-c", "APP_KEY=$(php artisan key:generate --show) && export APP_KEY && vendor/bin/pint --test && vendor/bin/phpstan analyse --no-progress --memory-limit=1G && vendor/bin/deptrac analyse --no-progress && php artisan test --coverage-clover=/reports/coverage.xml"]

# ============================================================ build (interne)
# Dependances sans outils de dev, code nettoye des tests et de la config qualite.
FROM base AS build
COPY --from=composer /usr/bin/composer /usr/local/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --prefer-dist --no-interaction --no-scripts --no-autoloader
COPY . .
RUN rm -rf tests app/Modules/*/Tests app/Shared/Tests \
    phpunit.xml phpstan.neon deptrac.yaml pint.json \
    && mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload --no-dev --optimize

# ============================================================ production (image livree)
FROM base AS production
LABEL org.opencontainers.image.title="intelliops-backend" \
    org.opencontainers.image.source="https://gitlab.com/yasmina-elhnot/intelliops"
RUN cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"
COPY docker/php/production.ini "$PHP_INI_DIR/conf.d/zz-production.ini"
# Outils de compilation inutiles a l'execution : linux-libc-dev a deja bloque le scan plusieurs fois
RUN apt-get purge -y --auto-remove linux-libc-dev
#root
#production: the one that faces the internet(strict security terms)
COPY --from=build /var/www/html /var/www/html
#www-data
RUN chown -R www-data:www-data storage bootstrap/cache
# Apache ecoute sur 8080 (> 1024) : aucun processus root
USER www-data
USER www-data
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8080/up >/dev/null || exit 1
