<?php

namespace App\Modules\Notifications\Models;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Database\Factories\NotificationLogFactory;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Query\Builder as QueryBuilder;
use Illuminate\Support\Carbon;
use Illuminate\Support\Str;

/**
 * Notification envoyee (historique). incident_id et user_id appartiennent a d'autres
 * modules : simples identifiants, pas de relation Eloquent entre modules.
 *
 * Une ligne = un envoi, par un canal, a un destinataire. Les envois d'une meme alerte
 * partagent alert_id : l'API les regroupe en une seule notification par destinataire.
 *
 * @property int $id
 * @property string $alert_id
 * @property int $incident_id
 * @property IncidentType $incident_type
 * @property Severity $severity
 * @property int|null $approval_id
 * @property int|null $user_id
 * @property Channel $channel
 * @property string $recipient
 * @property string|null $subject
 * @property string $message
 * @property NotificationStatus $status
 * @property int $attempts
 * @property string|null $error
 * @property Carbon|null $sent_at
 * @property Carbon|null $read_at
 * @property Carbon|null $created_at
 */
#[Fillable([
    'alert_id', 'incident_id', 'incident_type', 'severity', 'approval_id', 'user_id', 'channel', 'recipient',
    'subject', 'message', 'status', 'attempts', 'error', 'sent_at', 'read_at',
])]
class NotificationLog extends Model
{
    /** @use HasFactory<NotificationLogFactory> */
    use HasFactory;

    /**
     * Sans alert_id, l'envoi est une alerte a lui seul.
     */
    protected static function booted(): void
    {
        static::creating(function (self $log): void {
            if ($log->getAttribute('alert_id') === null) {
                $log->alert_id = (string) Str::uuid();
            }
        });
    }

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
            'incident_type' => IncidentType::class,
            'severity' => Severity::class,
            'attempts' => 'integer',
            'sent_at' => 'datetime',
            'read_at' => 'datetime',
        ];
    }

    /**
     * L'administrateur voit tout ; un membre du groupe IT, ce qui lui a ete envoye.
     */
    public function isVisibleTo(HasRole $user): bool
    {
        return $user->isAdmin() || $this->user_id === $user->getId();
    }

    /**
     * Meme regle que isVisibleTo(), appliquee a une liste.
     *
     * @param  Builder<self>  $query
     */
    public function scopeVisibleTo(Builder $query, HasRole $user): void
    {
        if (! $user->isAdmin()) {
            $query->where('user_id', $user->getId());
        }
    }

    /**
     * Garde le premier envoi de chaque alerte, pour chaque destinataire : une ligne par notification.
     *
     * @param  Builder<self>  $query
     */
    public function scopeFirstOfAlert(Builder $query): void
    {
        $query->whereNotExists(function (QueryBuilder $earlier): void {
            $earlier->from('notification_logs as earlier')
                ->whereColumn('earlier.alert_id', 'notification_logs.alert_id')
                ->whereRaw('earlier.user_id IS NOT DISTINCT FROM notification_logs.user_id')
                ->whereColumn('earlier.id', '<', 'notification_logs.id');
        });
    }

    /**
     * Tous les envois de la meme alerte au meme destinataire.
     *
     * @param  Builder<self>  $query
     */
    public function scopeSameAlertAs(Builder $query, self $log): void
    {
        $query->where('alert_id', $log->alert_id)->where('user_id', $log->user_id);
    }
}
