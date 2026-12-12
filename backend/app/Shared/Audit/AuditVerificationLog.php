<?php

namespace App\Shared\Audit;

use Illuminate\Contracts\Cache\Repository;

/**
 * Resultat de la derniere verification du journal d'audit (audit:verify), pour Prometheus.
 *
 * Garde dans le cache (en base) : partage entre backend-scheduler, qui verifie, et
 * backend-internal, que Prometheus lit. Reverifier a chaque lecture relirait tout le journal.
 * Cache vide ou illisible = jamais verifie : l'alerte AuditNotVerified finit par sonner.
 */
class AuditVerificationLog
{
    private const KEY = 'audit:last-verification';

    public function __construct(private readonly Repository $cache) {}

    /**
     * @param  int  $alteredRows  nombre de lignes en cause (0 : journal intact)
     */
    public function record(int $alteredRows): void
    {
        $this->cache->forever(self::KEY, ['at' => now()->getTimestamp(), 'altered_rows' => $alteredRows]);
    }

    /**
     * @return array{at: int, altered_rows: int}|null null : jamais verifie
     */
    public function last(): ?array
    {
        $last = $this->cache->get(self::KEY);

        if (! is_array($last) || ! is_int($last['at'] ?? null) || ! is_int($last['altered_rows'] ?? null)) {
            return null;
        }

        return ['at' => $last['at'], 'altered_rows' => $last['altered_rows']];
    }
}
