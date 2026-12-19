<?php

namespace App\Modules\Audit\Http\Controllers\Api;

use App\Modules\Audit\Http\Requests\ListAuditLogsRequest;
use App\Modules\Audit\Services\AuditLogReader;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

/**
 * Consultation du journal d'audit par l'administrateur. Lecture seule.
 *
 * L'administrateur est trace lui aussi (AUDIT_VIEWED) : une ligne par recherche (premiere
 * page, avec les filtres) et une par ligne ouverte en detail. Les pages suivantes d'une
 * meme recherche ne sont pas tracees. Si la trace ne peut pas etre ecrite : 500, rien
 * n'est montre (pas de consultation sans trace).
 *
 * Ces traces de consultation sont montrees a part (access-logs), pour ne pas noyer les
 * traces de l'application (logs).
 */
class AuditLogController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    /**
     * Traces de l'application (tout sauf les consultations du journal), filtrees,
     * du plus recent au plus ancien, par pages (curseur).
     */
    public function index(ListAuditLogsRequest $request, AuditLogReader $reader): JsonResponse
    {
        return $this->list($request, $reader, accessLogs: false);
    }

    /**
     * Consultations du journal par l'administrateur (AUDIT_VIEWED), memes filtres.
     */
    public function accessLogs(ListAuditLogsRequest $request, AuditLogReader $reader): JsonResponse
    {
        return $this->list($request, $reader, accessLogs: true);
    }

    private function list(ListAuditLogsRequest $request, AuditLogReader $reader, bool $accessLogs): JsonResponse
    {
        $page = $reader->page($request->filters(), $request->perPage(), $request->validated('cursor'), $accessLogs);

        if ($request->isNewSearch()) {
            $details = ['filters' => (object) $request->filters()];
            if ($accessLogs) {
                $details = ['view' => 'access_logs'] + $details;
            }

            $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::AuditViewed,
                $request, details: $details));
        }

        return response()->json([
            'data' => $page['data'],
            'meta' => [
                'per_page' => $request->perPage(),
                'next_cursor' => $page['next_cursor'],
                'prev_cursor' => $page['prev_cursor'],
            ],
        ]);
    }

    /**
     * Une ligne precise du journal.
     */
    public function show(Request $request, AuditLogReader $reader, int $id): JsonResponse
    {
        $log = $reader->find($id);

        abort_if($log === null, 404, 'Audit log not found.');

        $this->audit->record(AuditRecord::user($request->user()?->getAuthIdentifier(), AuditAction::AuditViewed,
            $request, details: ['log_id' => $id]));

        return response()->json(['data' => $log]);
    }

    /**
     * Le journal est-il intact ? Verification faite par PostgreSQL (audit.verify_chain()) :
     * une ligne modifiee ou supprimee apres son ecriture est signalee.
     */
    public function verify(AuditChain $chain): JsonResponse
    {
        $problems = $chain->problems();

        return response()->json([
            'status' => $problems === [] ? 'INTACT' : 'ALTERED',
            'checked_rows' => $chain->count(),
            'checked_at' => now()->utc()->toIso8601ZuluString(),
            'problems' => array_map(
                fn (array $problem): array => ['id' => $problem['id'], 'problem' => $problem['problem']->value],
                $problems,
            ),
        ]);
    }
}
