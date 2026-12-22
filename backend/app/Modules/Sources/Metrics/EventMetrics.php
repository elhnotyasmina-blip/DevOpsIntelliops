<?php

namespace App\Modules\Sources\Metrics;

use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\SourceType;
use App\Shared\Metrics\Metric;
use App\Shared\Metrics\MetricsCollector;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;

/**
 * Evenements collectes par l'agent 1 : volume par source et par etape, et evenements
 * marques comme tentative d'injection de prompt (SUSPECTED_INJECTION), dernier evenement recu.
 */
final class EventMetrics implements MetricsCollector
{
    public function name(): string
    {
        return 'sources';
    }

    public function collect(): array
    {
        $types = array_column(SourceType::cases(), 'value');

        $events = Metric::gauge('intelliops_events', 'Evenements enregistres, par type de source et par statut.', ['source_type', 'status'])
            ->fill(['source_type' => $types, 'status' => array_column(EventStatus::cases(), 'value')]);

        $rows = DB::table('events')
            ->join('sources', 'sources.id', '=', 'events.source_id')
            ->selectRaw('sources.type AS source_type, events.status AS status, COUNT(*) AS total')
            ->groupBy('sources.type', 'events.status')
            ->get();

        foreach ($rows as $row) {
            $events->set(['source_type' => (string) $row->source_type, 'status' => (string) $row->status], (int) $row->total);
        }

        $injections = Metric::gauge(
            'intelliops_events_suspected_injection_24h',
            'Evenements marques SUSPECTED_INJECTION (tentative d\'injection de prompt) sur les dernieres 24 h, par type de source.',
            ['source_type'],
        )->fill(['source_type' => $types]);

        $rows = DB::table('events')
            ->join('sources', 'sources.id', '=', 'events.source_id')
            ->where('events.collected_at', '>=', now()->subDay())
            ->whereJsonContains('events.flags', EventFlag::SuspectedInjection->value)
            ->selectRaw('sources.type AS source_type, COUNT(*) AS total')
            ->groupBy('sources.type')
            ->get();

        foreach ($rows as $row) {
            $injections->set(['source_type' => (string) $row->source_type], (int) $row->total);
        }

        // Date de RECEPTION (created_at), fixee par le backend : collected_at vient de l'agent, une
        // horloge en avance cacherait un silence. Source sans evenement : pas de valeur.
        $lastEvent = Metric::gauge(
            'intelliops_last_event_timestamp_seconds',
            'Date de reception du dernier evenement, par type de source.',
            ['source_type'],
        );

        $rows = DB::table('events')
            ->join('sources', 'sources.id', '=', 'events.source_id')
            ->selectRaw('sources.type AS source_type, MAX(events.created_at) AS last_at')
            ->whereNotNull('events.created_at')
            ->groupBy('sources.type')
            ->get();

        foreach ($rows as $row) {
            $lastEvent->set(['source_type' => (string) $row->source_type], Carbon::parse((string) $row->last_at, 'UTC')->getTimestamp());
        }

        return [$events, $injections, $lastEvent];
    }
}
