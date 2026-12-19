<?php

namespace App\Modules\Incidents\Models;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Database\Factories\IncidentFactory;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Support\Carbon;
use InvalidArgumentException;

/**
 * Incident : evenements lies regroupes par l'agent 2. Les evenements sont relies
 * par la table incident_events (pas de relation Eloquent : ils appartiennent au module Sources).
 *
 * @property int $id
 * @property string $title
 * @property IncidentType $type
 * @property Severity $severity
 * @property IncidentStatus $status
 * @property string $component
 * @property Environment $environment
 * @property Carbon $first_seen_at
 * @property Carbon $last_seen_at
 * @property Carbon|null $resolved_at
 * @property Carbon|null $created_at
 * @property Carbon|null $updated_at
 */
#[Fillable([
    'title', 'type', 'severity', 'status', 'component', 'environment',
    'first_seen_at', 'last_seen_at', 'resolved_at',
])]
class Incident extends Model
{
    /** @use HasFactory<IncidentFactory> */
    use HasFactory;

    protected static function newFactory(): IncidentFactory
    {
        return IncidentFactory::new();
    }

    /**
     * Garde-fou du contrat : un incident n'est jamais INFO (voir Severity::forIncident()).
     */
    protected static function booted(): void
    {
        static::saving(function (self $incident): void {
            if (! in_array($incident->severity, Severity::forIncident(), true)) {
                throw new InvalidArgumentException('Un incident ne peut pas avoir la criticite INFO.');
            }
        });
    }

    /**
     * @return array<string, string>
     */
    protected function casts(): array
    {
        return [
            'type' => IncidentType::class,
            'severity' => Severity::class,
            'status' => IncidentStatus::class,
            'environment' => Environment::class,
            'first_seen_at' => 'datetime',
            'last_seen_at' => 'datetime',
            'resolved_at' => 'datetime',
        ];
    }

    /**
     * @return HasMany<Analysis, $this>
     */
    public function analyses(): HasMany
    {
        return $this->hasMany(Analysis::class);
    }

    /**
     * Historique des statuts, du plus ancien au plus recent.
     *
     * @return HasMany<IncidentStatusChange, $this>
     */
    public function statusChanges(): HasMany
    {
        return $this->hasMany(IncidentStatusChange::class)->orderBy('changed_at')->orderBy('id');
    }

    /**
     * @return HasMany<Approval, $this>
     */
    public function approvals(): HasMany
    {
        return $this->hasMany(Approval::class);
    }

    /**
     * Une demande de validation attend une decision humaine (en attente et pas expiree).
     *
     * @param  Builder<self>  $query
     */
    public function scopeAwaitingApproval(Builder $query): void
    {
        $query->whereHas('approvals', fn (Builder $approvals) => $approvals->awaitingDecision());
    }

    /**
     * Espace de l'utilisateur : l'administrateur voit tout,
     * un membre du groupe IT uniquement le type dont son role est responsable.
     */
    public function isVisibleTo(HasRole $user): bool
    {
        return $user->isAdmin()
            || $user->getRole() === $this->type->responsibleRole();
    }

    /**
     * Meme regle que isVisibleTo(), appliquee a une liste : Incident::visibleTo($user)->get().
     * Sans role : liste vide.
     *
     * @param  Builder<self>  $query
     */
    public function scopeVisibleTo(Builder $query, HasRole $user): void
    {
        if ($user->isAdmin()) {
            return;
        }

        $role = $user->getRole();
        $types = $role === null ? [] : IncidentType::forRole($role);

        $query->whereIn('type', array_map(fn (IncidentType $type) => $type->value, $types));
    }
}
