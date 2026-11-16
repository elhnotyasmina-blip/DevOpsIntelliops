# syntax=docker/dockerfile:1
# Un seul Dockerfile, trois cibles :  dev | test | prod  (prod = cible par défaut)

# ============================================================ base
# PHP + Apache + extensions : point de départ commun
FROM php:8.4-apache-bookworm AS base
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq-dev unzip curl \
    && docker-php-ext-install pdo_pgsql pcntl bcmath \
    && a2enmod rewrite headers \
    && rm -rf /var/lib/apt/lists/*
COPY docker/apache.conf /etc/apache2/sites-available/000-default.conf
RUN sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf
WORKDIR /var/www/html

# ============================================================ vendor (sans outils de dev)
FROM base AS vendor
COPY --from=composer:2.8 /usr/bin/composer /usr/local/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --no-autoloader --prefer-dist --no-interaction
COPY . .
# Le code de test et les outils de qualité ne partent pas en production
RUN rm -rf tests app/Modules/*/Tests app/Shared/Tests \
    phpunit.xml phpstan.neon deptrac.yaml pint.json \
    && mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload --no-dev --optimize

# ============================================================ vendor-dev (avec outils de dev)
FROM base AS vendor-dev
COPY --from=composer:2.8 /usr/bin/composer /usr/local/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-scripts --no-autoloader --prefer-dist --no-interaction

# ============================================================ dev
# Le code est monté depuis votre poste (docker-compose.override.yml) : pas de COPY du code
FROM vendor-dev AS dev
RUN cp "$PHP_INI_DIR/php.ini-development" "$PHP_INI_DIR/php.ini"
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh && chmod +x /usr/local/bin/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["apache2-foreground"]

# ============================================================ test (CI : Jenkins)
FROM vendor-dev AS test
COPY . .
RUN mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload --optimize \
    && pecl install pcov && docker-php-ext-enable pcov
CMD ["sh", "-c", "vendor/bin/pint --test && vendor/bin/phpstan analyse --memory-limit=1G && vendor/bin/deptrac analyse && php artisan test --coverage-clover=coverage.xml"]

# ============================================================ prod (image livrée)
FROM base AS prod
RUN cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"
COPY --from=vendor --chown=www-data:www-data /var/www/html /var/www/html
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && chown -R www-data:www-data storage bootstrap/cache
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=30s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8080/up >/dev/null || exit 1
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["apache2-foreground"]