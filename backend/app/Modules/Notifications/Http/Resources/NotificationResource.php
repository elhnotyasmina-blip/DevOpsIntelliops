<?php

namespace App\Modules\Notifications\Http\Resources;

use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Notifications\Services\NotificationGroup;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Gate;

class NotificationResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        /** @var NotificationGroup $group */
        $group = $this->resource;
        $notification = $group->notification;

        $user = $request->user();
        $isAdmin = $user instanceof HasRole && $user->isAdmin();

        return [
            'id' => $notification->id,
            'alert_id' => $notification->alert_id,
            'incident_id' => $notification->incident_id,
            'incident_type' => $notification->incident_type->value,
            'severity' => $notification->severity->value,
            'approval_id' => $notification->approval_id,
            'user_id' => $notification->user_id,
            'subject' => $notification->subject,
            'message' => $notification->message,
            'read_at' => $this->formatTimestamp($notification->read_at),
            'created_at' => $this->formatTimestamp($notification->created_at),
            'can_mark_read' => $notification->read_at === null
                && $user instanceof HasRole
                && Gate::forUser($user)->allows('markAsRead', $notification),
            'deliveries' => $group->deliveries
                ->map(fn (NotificationLog $delivery): array => $this->delivery($delivery, $isAdmin))
                ->values()
                ->all(),
        ];
    }

    /**
     * Details techniques de l'envoi : administrateur uniquement (supervision).
     *
     * @return array<string, mixed>
     */
    private function delivery(NotificationLog $delivery, bool $isAdmin): array
    {
        return [
            'channel' => $delivery->channel->value,
            'status' => $delivery->status->value,
            'sent_at' => $this->formatTimestamp($delivery->sent_at),
            ...($isAdmin ? [
                'recipient' => $delivery->recipient,
                'attempts' => $delivery->attempts,
                'error' => $delivery->error,
            ] : []),
        ];
    }

    private function formatTimestamp(?Carbon $value): ?string
    {
        return $value?->copy()->utc()->toIso8601ZuluString();
    }
}
