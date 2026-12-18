<?php

namespace App\Shared\Metrics\Http;

use App\Shared\Metrics\Metric;

/**
 * Compteurs des requetes HTTP, partages par tous les processus PHP d'un conteneur.
 *
 * PHP efface sa memoire apres chaque requete : les compteurs vivent hors du processus
 * (APCu en production, voir ApcuHttpMetricsStore). Decisions B1 a B4 :
 * docs/architecture/monitoring.md, section "Requetes HTTP".
 */
interface HttpMetricsStore
{
    /**
     * Paliers de duree, en secondes : d'une page rapide a un appel lent (LLM).
     */
    public const BUCKETS = [0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10];

    /**
     * Ajoute une requete terminee.
     *
     * @param  string  $route  nom de la route (deja normalise : "aucune", "sans_nom")
     * @param  string  $method  methode (deja normalisee : "OTHER")
     * @param  string  $status  famille du statut : "2xx", "4xx", "5xx"...
     */
    public function record(string $route, string $method, string $status, float $seconds): void;

    /**
     * @return list<Metric>
     */
    public function metrics(): array;
}
