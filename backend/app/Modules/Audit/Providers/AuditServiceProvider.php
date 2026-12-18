<?php

namespace App\Modules\Audit\Providers;

use App\Modules\Audit\Contracts\UserAccountHistory;
use App\Modules\Audit\Metrics\SecurityMetrics;
use App\Modules\Audit\Services\DatabaseUserAccountHistory;
use App\Shared\Support\ModuleServiceProvider;

/**
 * Module Audit : CONSULTATION du journal d'audit par l'administrateur (lecture seule).
 *
 * L'ecriture est dans le noyau partage (App\Shared\Audit) : chaque module trace ses
 * propres actions. Ce module ne fait que lire, et n'expose aucune route d'ecriture.
 * Droit d'acces : gate "view-audit" (module Users), administrateur uniquement.
 */
class AuditServiceProvider extends ModuleServiceProvider
{
    protected function metricsCollectors(): array
    {
        return [SecurityMetrics::class];
    }

    public function register(): void
    {
        $this->app->bind(
            UserAccountHistory::class,
            DatabaseUserAccountHistory::class,
        );
    }
}
