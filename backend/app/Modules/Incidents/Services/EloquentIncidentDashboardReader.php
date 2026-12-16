<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Contracts\IncidentDashboardReader;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Enums\Severity;
use Illuminate\Support\Carbon;

class EloquentIncidentDashboardReader implements IncidentDashboardReader
{
    public function read(HasRole $user): array
    {
        $now = now()->utc();

        $active = Incident::query()
            ->visibleTo($user)
            ->whereIn('status', [
                IncidentStatus::Open->value,
                IncidentStatus::Acknowledged->value,
            ]);

        $counts = (clone $active)
            ->toBase()
            ->selectRaw('severity, COUNT(*) AS total')
            ->groupBy('severity')
            ->pluck('total', 'severity');

        $severity = [];

        foreach (Severity::forIncident() as $level) {
            $severity[$level->value] = (int) $counts->get($level->value, 0);
        }

        $cutoff = $now->copy()->subMinutes(
            (int) config('incidents.approval_ttl_minutes')
        );

        $pending = Approval::query()
            ->visibleTo($user)
            ->where('status', ApprovalStatus::Pending->value)
            ->where('created_at', '>', $cutoff->format('Y-m-d H:i:s.u'));

        $pendingCount = (clone $pending)->count();

        $approvals = (clone $pending)
            ->with('incident:id,title,type')
            ->orderBy('created_at')
            ->orderBy('id')
            ->limit(5)
            ->get();

        $oldest = $this->createdAt($approvals->first());

        $recentIncidents = Incident::query()
            ->visibleTo($user)
            ->orderByDesc('last_seen_at')
            ->orderByDesc('id')
            ->limit(5)
            ->get()
            ->map(fn (Incident $incident): array => [
                'id' => $incident->id,
                'title' => $incident->title,
                'type' => $incident->type->value,
                'severity' => $incident->severity->value,
                'status' => $incident->status->value,
                'component' => $incident->component,
                'environment' => $incident->environment->value,
                'last_seen_at' => $incident->last_seen_at->toISOString(),
            ])
            ->values()
            ->all();

        $pendingItems = $approvals
            ->map(fn (Approval $approval): array => [
                'id' => $approval->id,
                'incident_id' => $approval->incident_id,
                'incident_title' => $approval->incident->title,
                'action' => $approval->action,
                'risk' => $approval->risk->value,
                'status' => $approval->status->value,
                'created_at' => $this->createdAt($approval)?->toISOString(),
            ])
            ->values()
            ->all();

        return [
            'active_incidents' => array_sum($severity),
            'critical_incidents' => $severity[Severity::Critical->value],
            'pending_approvals' => $pendingCount,
            'oldest_approval_minutes' => $oldest === null
                ? null
                : (int) $oldest->diffInMinutes($now),
            'incident_severity' => $severity,
            'recent_incidents' => $recentIncidents,
            'pending_approval_items' => $pendingItems,
        ];
    }

    private function createdAt(?Approval $approval): ?Carbon
    {
        $createdAt = $approval?->getAttribute('created_at');

        return $createdAt instanceof Carbon ? $createdAt : null;
    }
}
