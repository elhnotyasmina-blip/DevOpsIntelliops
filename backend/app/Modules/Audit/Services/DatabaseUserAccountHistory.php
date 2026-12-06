<?php

namespace App\Modules\Audit\Services;

use App\Modules\Audit\Contracts\UserAccountHistory;
use App\Modules\Users\Contracts\UserDirectory;
use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use DateTimeInterface;
use Illuminate\Database\Query\Builder;
use Illuminate\Pagination\CursorPaginator;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use stdClass;

class DatabaseUserAccountHistory implements UserAccountHistory
{
    public function __construct(
        private readonly UserDirectory $users,
    ) {}

    /**
     * @return array{
     *     data: list<array<string, mixed>>,
     *     next_cursor: string|null,
     *     prev_cursor: string|null
     * }
     */
    public function forUser(
        int $userId,
        ?DateTimeInterface $from,
        ?DateTimeInterface $to,
        int $perPage = 20,
        ?string $cursor = null,
    ): array {
        $actorActions = [
            AuditAction::UserLoginSucceeded->value,
            AuditAction::UserLogout->value,
            AuditAction::PasswordResetCompleted->value,
            AuditAction::ProfileUpdated->value,
            AuditAction::PasswordChanged->value,
        ];

        $subjectActions = [
            AuditAction::UserCreated->value,
            AuditAction::UserActivated->value,
            AuditAction::UserInvitationResent->value,
            AuditAction::UserInvitationCancelled->value,
            AuditAction::UserUpdated->value,
            AuditAction::UserRoleChanged->value,
            AuditAction::UserDeactivated->value,
            AuditAction::UserReactivated->value,
            AuditAction::UserPasswordResetRequested->value,
        ];

        $query = DB::table('audit.audit_logs')
            ->select([
                'id',
                'occurred_at',
                'actor_type',
                'actor_id',
                'action',
            ])
            ->where(function (Builder $query) use (
                $userId,
                $actorActions,
                $subjectActions,
            ): void {
                $query->where(function (Builder $query) use (
                    $userId,
                    $actorActions,
                ): void {
                    $query
                        ->where('actor_type', ActorType::User->value)
                        ->where('actor_id', (string) $userId)
                        ->whereIn('action', $actorActions);
                })->orWhere(function (Builder $query) use (
                    $userId,
                    $subjectActions,
                ): void {
                    $query
                        ->where('subject_type', AuditSubject::User->value)
                        ->where('subject_id', (string) $userId)
                        ->whereIn('action', $subjectActions);
                });
            });

        if ($from !== null) {
            $query->where(
                'occurred_at',
                '>=',
                Carbon::instance($from)->utc()->format('Y-m-d H:i:s.uP'),
            );
        }

        if ($to !== null) {
            $query->where(
                'occurred_at',
                '<=',
                Carbon::instance($to)->utc()->format('Y-m-d H:i:s.uP'),
            );
        }

        /** @var CursorPaginator<int, stdClass> $page */
        $page = $query
            ->orderByDesc('id')
            ->cursorPaginate($perPage, ['*'], 'cursor', $cursor);

        $rows = array_values($page->items());

        $actorIds = [];

        foreach ($rows as $row) {
            if (
                $row->actor_type === ActorType::User->value
                && ctype_digit((string) $row->actor_id)
            ) {
                $actorIds[] = (int) $row->actor_id;
            }
        }

        $names = $this->users->namesByIds(
            array_values(array_unique($actorIds))
        );

        return [
            'data' => array_map(
                function (stdClass $row) use ($names): array {
                    $actorId = $row->actor_id === null
                        ? null
                        : (string) $row->actor_id;

                    $isUser = $row->actor_type === ActorType::User->value
                        && $actorId !== null
                        && ctype_digit($actorId);

                    return [
                        'id' => (int) $row->id,
                        'occurred_at' => Carbon::parse($row->occurred_at)
                            ->utc()
                            ->toIso8601ZuluString(),
                        'action' => $row->action,
                        'actor' => [
                            'type' => $row->actor_type,
                            'id' => $actorId,
                            'name' => $isUser
                                ? ($names[(int) $actorId] ?? null)
                                : null,
                        ],
                    ];
                },
                $rows,
            ),
            'next_cursor' => $page->nextCursor()?->encode(),
            'prev_cursor' => $page->previousCursor()?->encode(),
        ];
    }
}
