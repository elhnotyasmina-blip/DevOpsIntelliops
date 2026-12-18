<?php

namespace App\Modules\Notifications\Metrics;

use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Shared\Metrics\Metric;
use App\Shared\Metrics\MetricsCollector;
use Illuminate\Support\Facades\DB;

/**
 * Envois de notifications historises par l'agent 3 : resultat par canal.
 */
final class NotificationMetrics implements MetricsCollector
{
    public function name(): string
    {
        return 'notifications';
    }

    public function collect(): array
    {
        $channels = array_column(Channel::cases(), 'value');

        $lastDay = Metric::gauge('intelliops_notifications_24h', 'Notifications des dernieres 24 h, par canal et par resultat.', ['channel', 'status'])
            ->fill(['channel' => $channels, 'status' => array_column(NotificationStatus::cases(), 'value')]);

        $rows = DB::table('notification_logs')
            ->where('created_at', '>=', now()->subDay())
            ->selectRaw('channel, status, COUNT(*) AS total')
            ->groupBy('channel', 'status')
            ->get();

        foreach ($rows as $row) {
            $lastDay->set(['channel' => (string) $row->channel, 'status' => (string) $row->status], (int) $row->total);
        }

        $failed = Metric::gauge('intelliops_notifications_failed_15m', 'Notifications en echec (FAILED) sur les 15 dernieres minutes, par canal.', ['channel'])
            ->fill(['channel' => $channels]);

        $rows = DB::table('notification_logs')
            ->where('created_at', '>=', now()->subMinutes(15))
            ->where('status', NotificationStatus::Failed->value)
            ->selectRaw('channel, COUNT(*) AS total')
            ->groupBy('channel')
            ->get();

        foreach ($rows as $row) {
            $failed->set(['channel' => (string) $row->channel], (int) $row->total);
        }

        return [$lastDay, $failed];
    }
}
