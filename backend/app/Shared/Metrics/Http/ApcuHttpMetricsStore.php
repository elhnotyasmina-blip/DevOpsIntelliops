<?php

namespace App\Shared\Metrics\Http;

use APCUIterator;
use App\Shared\Metrics\Metric;

/**
 * Compteurs HTTP dans APCu : une memoire partagee par les processus Apache d'un MEME conteneur
 * (chaque conteneur a les siens ; Prometheus lit chaque conteneur).
 *
 * - apcu_inc() est atomique entre processus, mais seulement sur des entiers : les durees
 *   sont comptees en microsecondes, puis converties en secondes a l'affichage ;
 * - les compteurs repartent de 0 au redemarrage du conteneur : Prometheus le gere (rate()) ;
 * - sans APCu (commandes artisan, worker, extension absente), rien n'est compte : jamais d'erreur
 *   pour l'application a cause des mesures.
 *
 * Cles : "intelliops_http|<type>|<route>|<method>[|<status ou palier>]". Les valeurs viennent
 * de listes fermees (noms de routes, methodes, familles de statut) : le nombre de cles est borne.
 */
final class ApcuHttpMetricsStore implements HttpMetricsStore
{
    private const PREFIX = 'intelliops_http|';

    public function record(string $route, string $method, string $status, float $seconds): void
    {
        if (! self::available()) {
            return;
        }

        $micros = max(0, (int) round($seconds * 1_000_000));

        $this->increment(self::PREFIX."req|{$route}|{$method}|{$status}", 1);
        $this->increment(self::PREFIX."count|{$route}|{$method}", 1);
        $this->increment(self::PREFIX."sum|{$route}|{$method}", $micros);

        foreach (self::BUCKETS as $le) {
            if ($seconds <= $le) {
                $this->increment(self::PREFIX."bucket|{$route}|{$method}|".self::le($le), 1);
            }
        }
    }

    public function metrics(): array
    {
        $requests = Metric::counter(
            'intelliops_http_requests_total',
            'Requetes HTTP terminees, par route, methode et famille de statut.',
            ['route', 'method', 'status'],
        );
        $durations = Metric::histogram(
            'intelliops_http_request_duration_seconds',
            'Duree des requetes HTTP, en secondes, par route et methode.',
            ['route', 'method'],
        );

        if (! self::available()) {
            return [$requests, $durations];
        }

        /** @var array<string, array{count: int, sum: int, buckets: array<string, int>}> $series */
        $series = [];

        foreach (new APCUIterator('/^'.preg_quote(self::PREFIX, '/').'/', APC_ITER_KEY | APC_ITER_VALUE) as $entry) {
            $parts = explode('|', substr((string) $entry['key'], strlen(self::PREFIX)));
            $value = (int) $entry['value'];

            match ($parts[0]) {
                'req' => count($parts) === 4
                    ? $requests->set(['route' => $parts[1], 'method' => $parts[2], 'status' => $parts[3]], $value)
                    : null,
                'count' => $series[$parts[1].'|'.$parts[2]]['count'] = $value,
                'sum' => $series[$parts[1].'|'.$parts[2]]['sum'] = $value,
                'bucket' => count($parts) === 4 ? $series[$parts[1].'|'.$parts[2]]['buckets'][$parts[3]] = $value : null,
                default => null,
            };
        }

        foreach ($series as $key => $values) {
            [$route, $method] = explode('|', $key, 2);

            // Paliers jamais atteints (requetes toutes plus lentes) : 0, pour un histogramme complet
            $buckets = [];
            foreach (self::BUCKETS as $le) {
                $buckets[self::le($le)] = $values['buckets'][self::le($le)] ?? 0;
            }

            $durations->setHistogram(
                ['route' => $route, 'method' => $method],
                $buckets,
                ($values['sum'] ?? 0) / 1_000_000,
                $values['count'] ?? 0,
            );
        }

        return [$requests, $durations];
    }

    /**
     * Efface tous les compteurs HTTP (tests).
     */
    public function flush(): void
    {
        if (self::available()) {
            apcu_delete(new APCUIterator('/^'.preg_quote(self::PREFIX, '/').'/', APC_ITER_KEY));
        }
    }

    public static function available(): bool
    {
        return function_exists('apcu_enabled') && apcu_enabled();
    }

    private function increment(string $key, int $step): void
    {
        // apcu_add ne fait rien si la cle existe deja : pas de remise a 0 entre deux processus
        apcu_add($key, 0);
        apcu_inc($key, $step);
    }

    private static function le(float|int $le): string
    {
        return rtrim(rtrim(number_format((float) $le, 3, '.', ''), '0'), '.');
    }
}
