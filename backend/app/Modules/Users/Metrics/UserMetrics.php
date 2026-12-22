<?php

namespace App\Modules\Users\Metrics;

use App\Modules\Users\Enums\UserStatus;
use App\Shared\Metrics\Metric;
use App\Shared\Metrics\MetricsCollector;
use Illuminate\Support\Facades\DB;

/**
 * Comptes utilisateurs par statut (un nombre, jamais un nom ni un e-mail).
 */
final class UserMetrics implements MetricsCollector
{
    public function name(): string
    {
        return 'users';
    }

    public function collect(): array
    {
        $users = Metric::gauge('intelliops_users', 'Comptes utilisateurs, par statut.', ['status'])
            ->fill(['status' => array_column(UserStatus::cases(), 'value')]);

        foreach (DB::table('users')->selectRaw('status, COUNT(*) AS total')->groupBy('status')->get() as $row) {
            $users->set(['status' => (string) $row->status], (int) $row->total);
        }

        return [$users];
    }
}
