<?php

namespace App\Modules\Incidents\Models;

use App\Modules\Incidents\Database\Factories\ApprovalFactory;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;
use Illuminate\Support\Carbon;

/**
 * Demande de validation humaine d'une action sensible.
 * decided_by : id de l'utilisateur (module Users, pas de relation Eloquent entre modules).
 *
 * @property int $id
 * @property int $incident_id
 * @property string $action
 * @property Severity $risk
 * @property string $evidence
 * @property ApprovalStatus $status
 * @property int|null $decided_by
 * @property Carbon|null $decided_at
 * @property string|null $comment
 */
#[Fillable([
    'incident_id', 'action', 'risk', 'evidence', 'status', 'decided_by', 'decided_at', 'comment',
])]
class Approval extends Model
{
    /** @use HasFactory<ApprovalFactory> */
    use HasFactory;

    protected static function newFactory(): ApprovalFactory
    {
        return ApprovalFactory::new();
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'risk' => Severity::class,
            'status' => ApprovalStatus::class,
            'decided_at' => 'datetime',
        ];
    }

    /**
     * @return BelongsTo<Incident, $this>
     */
    public function incident(): BelongsTo
    {
        return $this->belongsTo(Incident::class);
    }

    public function isPending(): bool
    {
        return $this->status === ApprovalStatus::Pending;
    }

    /**
     * En attente d'une decision et pas encore expiree (meme regle que ApprovalExpiration).
     *
     * @param  Builder<self>  $query
     */
    public function scopeAwaitingDecision(Builder $query): void
    {
        $query->where('status', ApprovalStatus::Pending)
            ->where('created_at', '>', now()->subMinutes((int) config('incidents.approval_ttl_minutes')));
    }

    /**
     * Demandes visibles par l'utilisateur : celles des incidents de son espace.
     *
     * @param  Builder<self>  $query
     */
    public function scopeVisibleTo(Builder $query, HasRole $user): void
    {
        $query->whereHas('incident', fn (Builder $incident) => $incident->visibleTo($user));
    }
}
