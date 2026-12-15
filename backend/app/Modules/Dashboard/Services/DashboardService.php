<?php

namespace App\Modules\Dashboard\Services;

use App\Modules\Agents\Contracts\AgentsHealthReader;
use App\Modules\Incidents\Contracts\IncidentDashboardReader;
use App\Modules\Notifications\Contracts\NotificationDashboardReader;
use App\Modules\Sources\Contracts\EventDashboardReader;
use App\Modules\Users\Contracts\HasRole;

class DashboardService
{
    public function __construct(
        private readonly EventDashboardReader $events,
        private readonly IncidentDashboardReader $incidents,
        private readonly NotificationDashboardReader $notifications,
        private readonly AgentsHealthReader $agents,
    ) {}

    /**
     * @return array<string, mixed>
     */
    public function read(HasRole $user): array
    {
        $incidentData = $this->incidents->read($user);

        $eventsProcessed = null;
        $eventActivity = null;

        if ($user->isAdmin()) {
            $today = now()->utc()->startOfDay();

            $eventsProcessed = $this->events->countProcessed();

            $eventActivity = $this->events->dailyActivity(
                $today->copy()->subDays(6),
                $today->copy()->addDay(),
            );
        }

        return [
            'kpis' => [
                'events_processed' => $eventsProcessed,
                'active_incidents' => $incidentData['active_incidents'],
                'critical_incidents' => $incidentData['critical_incidents'],
                'pending_approvals' => $incidentData['pending_approvals'],
                'oldest_approval_minutes' => $incidentData['oldest_approval_minutes'],
            ],
            'event_activity' => $eventActivity,
            'incident_severity' => $incidentData['incident_severity'],
            'recent_incidents' => $incidentData['recent_incidents'],
            'pending_approvals' => $incidentData['pending_approval_items'],
            'recent_notifications' => $this->notifications->recent($user),
        ];
    }

    /**
     * @return array<string, mixed>
     */
    public function health(): array
    {
        return [
            'agents' => $this->agents->read(),
            'checked_at' => now()->utc()->toIso8601ZuluString(),
        ];
    }
}
