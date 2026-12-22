<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Enums\TimelineStage;
use App\Modules\Incidents\Enums\TimelineStageStatus;
use App\Modules\Incidents\Models\Analysis;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Incidents\Models\IncidentStatusChange;
use App\Modules\Notifications\Contracts\IncidentNotificationHistory;
use App\Modules\Notifications\Contracts\NotificationDelivery;
use App\Modules\Sources\Contracts\EventCatalog;
use App\Modules\Sources\Contracts\EventTimes;
use App\Modules\Users\Contracts\UserDirectory;
use App\Modules\Users\Contracts\UserProfile;
use DateTimeInterface;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;

/**
 * Chronologie du traitement d'un incident : les 6 etapes de TimelineStage, toujours
 * presentes et dans l'ordre, chacune avec son etat, sa date et un resume.
 *
 * Construite uniquement avec les donnees du backend (evenements, analyses, validations,
 * notifications, historique des statuts). Jamais le journal d'audit (administrateur
 * uniquement), ni les etapes internes de LangGraph (restees chez les agents), ni le
 * contenu brut, les destinataires ou les messages.
 */
class IncidentTimeline
{
    private const SUCCESSFUL_DELIVERIES = ['SENT', 'FALLBACK_SENT'];

    public function __construct(
        private readonly EventCatalog $events,
        private readonly IncidentNotificationHistory $notifications,
        private readonly UserDirectory $users,
        private readonly ApprovalExpiration $expiration,
    ) {}

    /**
     * @return list<array{key: string, status: string, at: string|null, details: object}>
     */
    public function stages(Incident $incident): array
    {
        $eventIds = DB::table('incident_events')
            ->where('incident_id', $incident->id)
            ->pluck('event_id')
            ->map(fn (mixed $id): int => (int) $id)
            ->values()
            ->all();

        $times = $this->events->times($eventIds);
        $sources = array_values(array_unique($this->events->sourceTypesByEventIds($eventIds)));
        sort($sources);

        /** @var Analysis|null $analysis */
        $analysis = $incident->analyses()->latest('id')->first();
        /** @var Approval|null $approval */
        $approval = $incident->approvals()->latest('id')->first();
        $changes = $incident->statusChanges()->get();

        $profiles = $this->users->profilesByIds(array_values(array_filter([
            $approval?->decided_by,
            ...$changes->pluck('changed_by')->all(),
        ], fn (mixed $id): bool => is_int($id))));

        return [
            $this->eventReceived($times, $sources),
            $this->extraction($times),
            $this->analysis($incident, $analysis),
            $this->humanApproval($incident, $analysis, $approval, $profiles),
            $this->notification($this->notifications->deliveries($incident->id)),
            $this->humanHandling($incident, $changes->all(), $profiles),
        ];
    }

    /**
     * @param  list<string>  $sources
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function eventReceived(?EventTimes $times, array $sources): array
    {
        if ($times === null) {
            return $this->stage(TimelineStage::EventReceived, TimelineStageStatus::NotReached);
        }

        return $this->stage(TimelineStage::EventReceived, TimelineStageStatus::Completed, $times->firstCollectedAt, [
            'events_count' => $times->count,
            'sources' => $sources,
            'first_occurred_at' => self::zulu($times->firstOccurredAt),
        ]);
    }

    /**
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function extraction(?EventTimes $times): array
    {
        if ($times === null) {
            return $this->stage(TimelineStage::Extraction, TimelineStageStatus::NotReached);
        }

        return $this->stage(TimelineStage::Extraction, TimelineStageStatus::Completed, $times->firstRecordedAt, [
            'events_count' => $times->count,
        ]);
    }

    /**
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function analysis(Incident $incident, ?Analysis $analysis): array
    {
        // L'incident existe : l'agent 2 l'a cree, son analyse peut arriver ensuite
        if ($analysis === null) {
            return $this->stage(TimelineStage::Analysis, TimelineStageStatus::Pending);
        }

        return $this->stage(TimelineStage::Analysis, TimelineStageStatus::Completed, $analysis->getAttribute('created_at'), [
            'analysis_id' => $analysis->id,
            'method' => $analysis->method->value,
            'confidence' => $analysis->confidence === null ? null : (float) $analysis->confidence,
            'llm_model' => $analysis->llm_model,
            'analyses_count' => $incident->analyses()->count(),
        ]);
    }

    /**
     * @param  array<int, UserProfile>  $profiles
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function humanApproval(Incident $incident, ?Analysis $analysis, ?Approval $approval, array $profiles): array
    {
        if ($approval === null) {
            // Analyse faite sans action sensible proposee : pas de validation necessaire
            return $this->stage(
                TimelineStage::HumanApproval,
                $analysis === null ? TimelineStageStatus::NotReached : TimelineStageStatus::Skipped,
            );
        }

        $isExpired = $this->expiration->isExpired($approval);

        [$status, $at] = match (true) {
            $isExpired => [TimelineStageStatus::Failed, $this->expiration->expiresAt($approval)],
            $approval->status === ApprovalStatus::Pending => [TimelineStageStatus::Pending, $approval->getAttribute('created_at')],
            $approval->status === ApprovalStatus::Approved => [TimelineStageStatus::Completed, $approval->decided_at],
            default => [TimelineStageStatus::Failed, $approval->decided_at],
        };

        return $this->stage(TimelineStage::HumanApproval, $status, $at, [
            'approval_id' => $approval->id,
            'action' => $approval->action,
            'risk' => $approval->risk->value,
            'approval_status' => $approval->status->value,
            'is_expired' => $isExpired,
            'requested_at' => self::zulu($approval->getAttribute('created_at')),
            'decided_by' => $this->person($approval->decided_by, $profiles),
            'approvals_count' => $incident->approvals()->count(),
        ]);
    }

    /**
     * @param  list<NotificationDelivery>  $deliveries
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function notification(array $deliveries): array
    {
        if ($deliveries === []) {
            return $this->stage(TimelineStage::Notification, TimelineStageStatus::NotReached);
        }

        $successful = array_values(array_filter(
            $deliveries,
            fn (NotificationDelivery $delivery): bool => in_array($delivery->status, self::SUCCESSFUL_DELIVERIES, true),
        ));
        $pending = array_filter($deliveries, fn (NotificationDelivery $delivery): bool => $delivery->status === 'PENDING');

        $status = match (true) {
            $successful !== [] => TimelineStageStatus::Completed,
            $pending !== [] => TimelineStageStatus::Pending,
            default => TimelineStageStatus::Failed,
        };

        // Par canal : le meilleur resultat obtenu (un envoi reussi suffit)
        $channels = [];
        foreach ($deliveries as $delivery) {
            $current = $channels[$delivery->channel] ?? null;
            if ($current === null || in_array($delivery->status, self::SUCCESSFUL_DELIVERIES, true)) {
                $channels[$delivery->channel] = $delivery->status;
            }
        }
        ksort($channels);

        $first = $successful[0] ?? $deliveries[0];

        return $this->stage(TimelineStage::Notification, $status, $first->sentAt ?? $first->recordedAt, [
            'deliveries_count' => count($deliveries),
            'failed_count' => count(array_filter($deliveries, fn (NotificationDelivery $delivery): bool => $delivery->status === 'FAILED')),
            'channels' => (object) $channels,
        ]);
    }

    /**
     * @param  list<IncidentStatusChange>  $changes
     * @param  array<int, UserProfile>  $profiles
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function humanHandling(Incident $incident, array $changes, array $profiles): array
    {
        $status = in_array($incident->status, IncidentStatus::finished(), true)
            ? TimelineStageStatus::Completed
            : TimelineStageStatus::Pending;

        $last = $changes === [] ? null : $changes[count($changes) - 1];

        return $this->stage(TimelineStage::HumanHandling, $status, $last?->changed_at, [
            'current_status' => $incident->status->value,
            'changes' => array_map(fn (IncidentStatusChange $change): array => [
                'from_status' => $change->from_status->value,
                'to_status' => $change->to_status->value,
                'changed_by' => $this->person($change->changed_by, $profiles),
                'changed_at' => self::zulu($change->changed_at),
            ], $changes),
        ]);
    }

    /**
     * Nom et role actuels d'un utilisateur ; null s'il a ete supprime depuis.
     *
     * @param  array<int, UserProfile>  $profiles
     * @return array{id: int, name: string, role: string|null}|null
     */
    private function person(?int $userId, array $profiles): ?array
    {
        if ($userId === null || ! isset($profiles[$userId])) {
            return null;
        }

        $profile = $profiles[$userId];

        return ['id' => $userId, 'name' => $profile->name, 'role' => $profile->role?->value];
    }

    /**
     * @param  array<string, mixed>  $details
     * @return array{key: string, status: string, at: string|null, details: object}
     */
    private function stage(TimelineStage $key, TimelineStageStatus $status, mixed $at = null, array $details = []): array
    {
        return [
            'key' => $key->value,
            'status' => $status->value,
            'at' => self::zulu($at),
            // Toujours un objet JSON, meme vide : {}
            'details' => (object) $details,
        ];
    }

    private static function zulu(mixed $value): ?string
    {
        return $value instanceof DateTimeInterface
            ? Carbon::instance($value)->utc()->toIso8601ZuluString()
            : null;
    }
}
