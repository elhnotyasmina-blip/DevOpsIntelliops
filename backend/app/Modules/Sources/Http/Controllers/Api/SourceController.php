<?php

namespace App\Modules\Sources\Http\Controllers\Api;

use App\Modules\Sources\Http\Requests\ListSourcesRequest;
use App\Modules\Sources\Http\Requests\StoreSourceRequest;
use App\Modules\Sources\Http\Requests\UpdateSourceRequest;
use App\Modules\Sources\Http\Resources\SourceResource;
use App\Modules\Sources\Models\Source;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\AnonymousResourceCollection;
use Illuminate\Support\Facades\DB;

/**
 * Parametres > Sources : les outils dont la plateforme recoit les evenements.
 * Lecture pour tout utilisateur avec un role, gestion par l'administrateur (SourcePolicy,
 * appliquee sur les routes). Chaque modification est tracee dans la meme transaction.
 */
class SourceController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    /**
     * Toutes les sources (une par type d'outil : la liste reste courte, sans pagination).
     */
    public function index(ListSourcesRequest $request): AnonymousResourceCollection
    {
        $filters = $request->filters();

        $sources = Source::query()
            ->when(isset($filters['type']), fn ($query) => $query->where('type', $filters['type']))
            ->when(isset($filters['is_active']), fn ($query) => $query->where('is_active', $filters['is_active']))
            ->orderBy('name')
            ->get();

        return SourceResource::collection($sources);
    }

    public function show(Source $source): SourceResource
    {
        return new SourceResource($source);
    }

    public function store(StoreSourceRequest $request): JsonResponse
    {
        $source = DB::transaction(function () use ($request): Source {
            $source = Source::create([
                'name' => $request->validated('name'),
                'type' => $request->validated('type'),
                'is_active' => $request->boolean('is_active'),
            ]);

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::SourceCreated,
                $request, AuditSubject::Source, $source->id, [
                    'name' => $source->name,
                    'type' => $source->type->value,
                    'is_active' => $source->is_active,
                ]));

            return $source;
        });

        return (new SourceResource($source))->response()->setStatusCode(201);
    }

    public function update(UpdateSourceRequest $request, Source $source): SourceResource
    {
        DB::transaction(function () use ($request, $source): void {
            $source->fill($request->safe()->only(['name', 'is_active']));
            $before = array_intersect_key($source->getOriginal(), $source->getDirty());
            $after = $source->getDirty();

            $source->save();

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::SourceUpdated,
                $request, AuditSubject::Source, $source->id, [
                    'before' => (object) $before,
                    'after' => (object) $after,
                ]));
        });

        return new SourceResource($source);
    }

    /**
     * Une source qui a deja recu des evenements n'est jamais supprimee : son historique
     * (evenements, incidents) en depend. L'administrateur la desactive a la place.
     */
    public function destroy(Request $request, Source $source): JsonResponse
    {
        $deleted = DB::transaction(function () use ($request, $source): bool {
            if ($source->events()->exists()) {
                return false;
            }

            $source->delete();

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::SourceDeleted,
                $request, AuditSubject::Source, $source->id, [
                    'name' => $source->name,
                    'type' => $source->type->value,
                ]));

            return true;
        });

        if (! $deleted) {
            return response()->json([
                'message' => 'This source has already received events: deactivate it instead.',
            ], 409);
        }

        return response()->json(null, 204);
    }
}
