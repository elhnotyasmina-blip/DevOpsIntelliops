<?php

namespace App\Modules\Audit\Services;

use App\Modules\Users\Contracts\UserDirectory;
use App\Shared\Audit\ActorType;
use Illuminate\Database\Query\Builder;
use Illuminate\Pagination\CursorPaginator;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use stdClass;

/**
 * Lecture du journal d'audit (table audit.audit_logs), du plus recent au plus ancien.
 *
 * Pagination par curseur (par numero de ligne) : rapide meme quand le journal est
 * tres grand, et stable quand de nouvelles lignes arrivent pendant la lecture.
 */
class AuditLogReader
{
    /** Format des dates comparees a occurred_at (UTC, avec decalage explicite) */
    private const DATE_FORMAT = 'Y-m-d H:i:sP';

    public function __construct(private readonly UserDirectory $users) {}

    /**
     * @param  array<string, string>  $filters  voir ListAuditLogsRequest::FILTERS
     * @return array{data: list<array<string, mixed>>, next_cursor: string|null, prev_cursor: string|null}
     */
    public function page(array $filters, int $perPage, ?string $cursor): array
    {
        $query = $this->query();

        if (isset($filters['from'])) {
            $query->where('occurred_at', '>=', Carbon::parse($filters['from'])->utc()->format(self::DATE_FORMAT));
        }
        if (isset($filters['to'])) {
            $query->where('occurred_at', '<=', Carbon::parse($filters['to'])->utc()->format(self::DATE_FORMAT));
        }
        foreach (['action', 'actor_type', 'actor_id', 'subject_type', 'subject_id'] as $column) {
            if (isset($filters[$column])) {
                $query->where($column, $filters[$column]);
            }
        }
        if (isset($filters['trace_id'])) {
            $query->where('details->trace_id', $filters['trace_id']);
        }

        /** @var CursorPaginator<int, stdClass> $page */
        $page = $query->orderByDesc('id')->cursorPaginate($perPage, ['*'], 'cursor', $cursor);

        $rows = array_values($page->items());
        $names = $this->users->namesByIds($this->userIds($rows));

        return [
            'data' => array_map(fn (stdClass $row): array => $this->present($row, $names), $rows),
            'next_cursor' => $page->nextCursor()?->encode(),
            'prev_cursor' => $page->previousCursor()?->encode(),
        ];
    }

    /**
     * Une ligne precise, ou null si elle n'existe pas.
     *
     * @return array<string, mixed>|null
     */
    public function find(int $id): ?array
    {
        /** @var stdClass|null $row */
        $row = $this->query()->where('id', $id)->first();

        if ($row === null) {
            return null;
        }

        return $this->present($row, $this->users->namesByIds($this->userIds([$row])));
    }

    private function query(): Builder
    {
        // Colonnes de chainage (prev_hash, hash) non exposees : seule la verification compte
        return DB::table('audit.audit_logs')
            ->select(['id', 'occurred_at', 'actor_type', 'actor_id', 'action', 'subject_type', 'subject_id', 'details', 'ip']);
    }

    private function details(string $json): object
    {
        $details = json_decode($json, false, 512, JSON_THROW_ON_ERROR);

        return is_object($details) ? $details : new stdClass;
    }

    /**
     * @param  list<stdClass>  $rows
     * @return list<int>
     */
    private function userIds(array $rows): array
    {
        $ids = [];
        foreach ($rows as $row) {
            if ($row->actor_type === ActorType::User->value && ctype_digit((string) $row->actor_id)) {
                $ids[] = (int) $row->actor_id;
            }
        }

        return $ids;
    }

    /**
     * @param  array<int, string>  $names
     * @return array<string, mixed>
     */
    private function present(stdClass $row, array $names): array
    {
        $actorId = $row->actor_id === null ? null : (string) $row->actor_id;
        $isUser = $row->actor_type === ActorType::User->value && $actorId !== null && ctype_digit($actorId);

        return [
            'id' => (int) $row->id,
            'occurred_at' => Carbon::parse($row->occurred_at)->utc()->toIso8601ZuluString(),
            'actor' => [
                'type' => $row->actor_type,
                'id' => $actorId,
                // Nom de l'utilisateur ; null pour un agent, le systeme, une personne non
                // connectee ou un utilisateur supprime depuis
                'name' => $isUser ? ($names[(int) $actorId] ?? null) : null,
            ],
            'action' => $row->action,
            'subject' => $row->subject_type === null ? null : [
                'type' => $row->subject_type,
                'id' => $row->subject_id === null ? null : (string) $row->subject_id,
            ],
            // Lu en objets (pas en tableaux) : un objet vide reste {} a tous les niveaux,
            // par exemple "filters": {} d'une recherche sans filtre
            'details' => $this->details((string) $row->details),
            'ip' => $row->ip,
        ];
    }
}
