<?php

namespace App\Modules\Notifications\Http\Controllers\Api;

use App\Modules\Notifications\Http\Requests\ListNotificationRulesRequest;
use App\Modules\Notifications\Http\Requests\StoreNotificationRuleRequest;
use App\Modules\Notifications\Http\Requests\UpdateNotificationRuleRequest;
use App\Modules\Notifications\Http\Resources\NotificationRuleResource;
use App\Modules\Notifications\Models\NotificationRule;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use BackedEnum;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;
use Illuminate\Support\Facades\DB;

/**
 * Parametres > Regles de notification : qui est prevenu, sur quel canal, a partir de quelle
 * gravite. L'administrateur decide pour tout le monde (pas de preferences personnelles).
 * Lecture pour tout utilisateur avec un role, gestion par l'administrateur
 * (NotificationRulePolicy, appliquee sur les routes). Chaque modification est tracee.
 */
class NotificationRuleController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    /**
     * Toutes les regles (quelques-unes par type d'incident : sans pagination).
     */
    public function index(ListNotificationRulesRequest $request): AnonymousResourceCollection
    {
        $filters = $request->filters();

        $rules = NotificationRule::query()
            ->when(isset($filters['incident_type']), fn ($query) => $query->where(
                fn ($query) => $query->where('incident_type', $filters['incident_type'])->orWhereNull('incident_type')))
            ->when(isset($filters['channel']), fn ($query) => $query->where('channel', $filters['channel']))
            ->when(isset($filters['is_active']), fn ($query) => $query->where('is_active', $filters['is_active']))
            ->orderByRaw('incident_type IS NOT NULL')
            ->orderBy('incident_type')
            ->orderBy('channel')
            ->get();

        return NotificationRuleResource::collection($rules);
    }

    public function store(StoreNotificationRuleRequest $request): JsonResponse
    {
        $rule = DB::transaction(function () use ($request): NotificationRule {
            $rule = NotificationRule::create([
                'incident_type' => $request->validated('incident_type'),
                'min_severity' => $request->validated('min_severity'),
                'channel' => $request->validated('channel'),
                'is_active' => $request->boolean('is_active', true),
            ]);

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(),
                AuditAction::NotificationRuleCreated, $request, AuditSubject::NotificationRule, $rule->id,
                $this->describe($rule)));

            return $rule;
        });

        return (new NotificationRuleResource($rule))->response()->setStatusCode(201);
    }

    public function update(UpdateNotificationRuleRequest $request, NotificationRule $rule): NotificationRuleResource
    {
        DB::transaction(function () use ($request, $rule): void {
            $before = $this->describe($rule);

            $rule->fill($request->safe()->only(['incident_type', 'min_severity', 'channel', 'is_active']));
            $rule->save();

            $after = $this->describe($rule);
            // Seulement ce qui a change
            $changed = array_filter($after, fn ($value, string $field) => $before[$field] !== $value, ARRAY_FILTER_USE_BOTH);

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(),
                AuditAction::NotificationRuleUpdated, $request, AuditSubject::NotificationRule, $rule->id, [
                    'before' => (object) array_intersect_key($before, $changed),
                    'after' => (object) $changed,
                ]));
        });

        return new NotificationRuleResource($rule);
    }

    /**
     * Suppression reelle : le journal d'audit garde le contenu de la regle supprimee.
     */
    public function destroy(Request $request, NotificationRule $rule): JsonResponse
    {
        DB::transaction(function () use ($request, $rule): void {
            $rule->delete();

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(),
                AuditAction::NotificationRuleDeleted, $request, AuditSubject::NotificationRule, $rule->id,
                $this->describe($rule)));
        });

        return response()->json(null, 204);
    }

    /**
     * Contenu d'une regle pour le journal d'audit (valeurs du contrat, en MAJUSCULES).
     *
     * @return array<string, bool|string|null>
     */
    private function describe(NotificationRule $rule): array
    {
        $value = fn (?BackedEnum $enum): ?string => $enum === null ? null : (string) $enum->value;

        return [
            'incident_type' => $value($rule->incident_type),
            'min_severity' => $value($rule->min_severity),
            'channel' => $value($rule->channel),
            'is_active' => $rule->is_active,
        ];
    }
}
