<?php

namespace App\Modules\Notifications\Models;

use App\Modules\Notifications\Database\Factories\NotificationLogFactory;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Support\Carbon;

/**
 * Notification envoyee (historique). incident_id et user_id appartiennent a d'autres
 * modules : simples identifiants, pas de relation Eloquent entre modules.
 *
 * @property int $id
 * @property int $incident_id
 * @property int|null $user_id
 * @property Channel $channel
 * @property string $recipient
 * @property string|null $subject
 * @property string $message
 * @property NotificationStatus $status
 * @property string|null $error
 * @property Carbon|null $sent_at
 */
#[Fillable([
    'incident_id', 'user_id', 'channel', 'recipient', 'subject', 'message', 'status', 'error', 'sent_at',
])]
class NotificationLog extends Model
{
    /** @use HasFactory<NotificationLogFactory> */
    use HasFactory;

    protected static function newFactory(): NotificationLogFactory
    {
        return NotificationLogFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'channel' => Channel::class,
            'status' => NotificationStatus::class,
            'sent_at' => 'datetime',
        ];
    }
}
