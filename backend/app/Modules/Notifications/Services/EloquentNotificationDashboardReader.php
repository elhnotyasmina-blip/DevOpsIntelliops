<?php

namespace App\Modules\Notifications\Services;

use App\Modules\Notifications\Contracts\NotificationDashboardReader;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Support\Carbon;

class EloquentNotificationDashboardReader implements NotificationDashboardReader
{
    public function recent(HasRole $user): array
    {
        if (! $user->hasAnyRole()) {
            return [];
        }

        return NotificationLog::query()
            ->visibleTo($user)
            ->select([
                'id',
                'incident_id',
                'channel',
                'subject',
                'status',
                'sent_at',
                'created_at',
            ])
            ->orderByDesc('created_at')
            ->orderByDesc('id')
            ->limit(5)
            ->get()
            ->map(fn (NotificationLog $notification): array => [
                'id' => $notification->id,
                'incident_id' => $notification->incident_id,
                'channel' => $notification->channel->value,
                'subject' => $notification->subject,
                'status' => $notification->status->value,
                'sent_at' => $notification->sent_at?->toISOString(),
                'created_at' => $this->createdAt($notification)?->toISOString(),
            ])
            ->values()
            ->all();
    }

    private function createdAt(NotificationLog $notification): ?Carbon
    {
        $createdAt = $notification->getAttribute('created_at');

        return $createdAt instanceof Carbon ? $createdAt : null;
    }
}
