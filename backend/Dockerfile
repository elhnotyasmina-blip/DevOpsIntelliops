# syntax=docker/dockerfile:1
# Cibles : development | test | build | production   (production = cible par défaut)

# ============================================================ base (commun à toutes les cibles)
FROM php:8.4-apache-bookworm AS base
# libpq-dev ne sert qu'à compiler pdo_pgsql : on le retire ensuite, seul libpq5 (runtime) reste
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 libpq-dev unzip curl \
    && docker-php-ext-install pdo_pgsql pcntl bcmath \
    && apt-get purge -y libpq-dev \
    && a2enmod rewrite headers \
    && rm -rf /var/lib/apt/lists/*
COPY docker/apache.conf /etc/apache2/sites-available/000-default.conf
RUN sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf
WORKDIR /var/www/html

# ============================================================ development
# Avec les outils de dev (PHPUnit, PHPStan, Deptrac, Pint) et le mode debug.
# En local, le code est monté depuis votre poste par Compose
# (prévoir un volume pour /var/www/html/vendor, sinon le montage le masque).
FROM base AS development
COPY --from=composer:2.8 /usr/bin/composer /usr/local/bin/composer
RUN cp "$PHP_INI_DIR/php.ini-development" "$PHP_INI_DIR/php.ini"
COPY composer.json composer.lock ./
RUN composer install --prefer-dist --no-interaction --no-scripts --no-autoloader
COPY . .
RUN mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload \
    && chown -R www-data:www-data storage bootstrap/cache
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh && chmod +x /usr/local/bin/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["apache2-foreground"]

# ============================================================ test (CI : Jenkins)
# Lance toute la chaîne qualité ; échoue au premier contrôle en erreur.
FROM development AS test
RUN pecl install pcov && docker-php-ext-enable pcov \
    && touch .env
CMD ["sh", "-c", "vendor/bin/pint --test && vendor/bin/phpstan analyse --no-progress --memory-limit=1G && vendor/bin/deptrac analyse --no-progress && php artisan test --coverage-clover=coverage.xml"]

# ============================================================ build
# Prépare ce que la production va réutiliser : dépendances sans outils de dev, code nettoyé.
FROM base AS build
COPY --from=composer:2.8 /usr/bin/composer /usr/local/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --prefer-dist --no-interaction --no-scripts --no-autoloader
COPY . .
RUN rm -rf tests app/Modules/*/Tests app/Shared/Tests \
    phpunit.xml phpstan.neon deptrac.yaml pint.json \
    && mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && composer dump-autoload --no-dev --optimize

# ============================================================ production (image livrée)
FROM base AS production
RUN cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"
COPY docker/php/production.ini "$PHP_INI_DIR/conf.d/zz-production.ini"
COPY --from=build --chown=www-data:www-data /var/www/html /var/www/html
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh \
    && chmod +x /usr/local/bin/docker-entrypoint.sh
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=30s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8080/up >/dev/null || exit 1
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["apache2-foreground"]
