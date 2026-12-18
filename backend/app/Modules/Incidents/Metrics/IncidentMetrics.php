<?php

namespace App\Modules\Incidents\Metrics;

use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Shared\Enums\Severity;
use App\Shared\Metrics\Metric;
use App\Shared\Metrics\MetricsCollector;
use Illuminate\Support\Facades\DB;

/**
 * Incidents (gravite, statut, methode d'analyse) et validations humaines (approbations).
 *
 * Une demande d'approbation est expiree quand elle attend encore apres
 * config('incidents.approval_ttl_minutes') minutes (30) : l'action n'a pas ete validee a temps.
 */
final class IncidentMetrics implements MetricsCollector
{
    public function name(): string
    {
        return 'incidents';
    }

    public function collect(): array
    {
        $incidents = Metric::gauge('intelliops_incidents', 'Incidents, par gravite et par statut.', ['severity', 'status'])
            ->fill([
                'severity' => array_column(Severity::forIncident(), 'value'),
                'status' => array_column(IncidentStatus::cases(), 'value'),
            ]);

        foreach (DB::table('incidents')->selectRaw('severity, status, COUNT(*) AS total')->groupBy('severity', 'status')->get() as $row) {
            $incidents->set(['severity' => (string) $row->severity, 'status' => (string) $row->status], (int) $row->total);
        }

        $byMethod = Metric::gauge(
            'intelliops_incidents_by_method',
            'Incidents analyses, par methode d\'analyse (RULE : regles, LLM : modele de langage).',
            ['method'],
        )->fill(['method' => array_column(AnalysisMethod::cases(), 'value')]);

        foreach (DB::table('analyses')->selectRaw('method, COUNT(DISTINCT incident_id) AS total')->groupBy('method')->get() as $row) {
            $byMethod->set(['method' => (string) $row->method], (int) $row->total);
        }

        $approvals = Metric::gauge('intelliops_approvals', 'Demandes d\'approbation d\'actions sensibles, par statut.', ['status'])
            ->fill(['status' => array_column(ApprovalStatus::cases(), 'value')]);

        foreach (DB::table('approvals')->selectRaw('status, COUNT(*) AS total')->groupBy('status')->get() as $row) {
            $approvals->set(['status' => (string) $row->status], (int) $row->total);
        }

        $deadline = now()->subMinutes((int) config('incidents.approval_ttl_minutes'));
        $pending = DB::table('approvals')->where('status', ApprovalStatus::Pending->value);

        $overdue = Metric::gauge('intelliops_approvals_expired', 'Demandes d\'approbation expirees : toujours en attente apres le delai de validation.')
            ->set([], (clone $pending)->where('created_at', '<', $deadline)->count());

        $recent = Metric::gauge('intelliops_approvals_expired_15m', 'Demandes d\'approbation dont le delai de validation a expire dans les 15 dernieres minutes, sans decision.')
            ->set([], (clone $pending)
                ->where('created_at', '<', $deadline)
                ->where('created_at', '>=', $deadline->copy()->subMinutes(15))
                ->count());

        return [$incidents, $byMethod, $approvals, $overdue, $recent];
    }
}
