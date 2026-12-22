<?php

namespace App\Modules\Notifications\Services;

use App\Modules\Notifications\Contracts\IncidentNotificationHistory;
use App\Modules\Notifications\Contracts\NotificationDelivery;
use App\Modules\Notifications\Models\NotificationLog;
use DateTimeInterface;
use LogicException;

class EloquentIncidentNotificationHistory implements IncidentNotificationHistory
{
    public function deliveries(int $incidentId): array
    {
        return NotificationLog::query()
            ->where('incident_id', $incidentId)
            ->orderBy('created_at')
            ->orderBy('id')
            ->get(['id', 'channel', 'status', 'attempts', 'sent_at', 'created_at'])
            ->map(function (NotificationLog $log): NotificationDelivery {
                $recordedAt = $log->created_at;

                if (! $recordedAt instanceof DateTimeInterface) {
                    throw new LogicException('Notification log creation timestamp is missing.');
                }

                return new NotificationDelivery(
                    channel: $log->channel->value,
                    status: $log->status->value,
                    attempts: $log->attempts,
                    sentAt: $log->sent_at,
                    recordedAt: $recordedAt,
                );
            })
            ->values()
            ->all();
    }
}
