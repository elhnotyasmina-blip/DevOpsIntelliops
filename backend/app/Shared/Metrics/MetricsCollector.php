<?php

namespace App\Shared\Metrics;

/**
 * Fournisseur de mesures metier d'un module, lues par Prometheus (GET /api/v1/internal/metrics).
 *
 * Chaque module declare les siens (ModuleServiceProvider::metricsCollectors()) : le noyau
 * partage ne depend d'aucun module (Deptrac).
 *
 * collect() est appele a chaque lecture par Prometheus (toutes les 60 s) : requetes
 * d'agregation simples (COUNT ... GROUP BY), jamais de lecture ligne par ligne.
 */
interface MetricsCollector
{
    /**
     * Nom court du fournisseur (etiquette "collector" de intelliops_metrics_collector_success).
     */
    public function name(): string;

    /**
     * @return list<Metric>
     */
    public function collect(): array;
}
