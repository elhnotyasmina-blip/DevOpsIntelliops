<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\UserActivityRequest;
use App\Modules\Users\Models\User;
use App\Modules\Users\Services\UserActivityService;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\JsonResponse;

class UserActivityController
{
    public function __construct(
        private readonly UserActivityService $activity,
        private readonly AuditTrail $audit,
    ) {}

    public function show(
        UserActivityRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $target = User::query()->findOrFail((int) $user);

        $period = (string) $request->validated('period', '30d');
        $perPage = (int) $request->validated('per_page', 20);
        $cursor = $request->validated('cursor');

        $result = $this->activity->forUser(
            $target,
            $period,
            $perPage,
            $cursor,
        );

        $this->audit->record(
            AuditRecord::user(
                $admin->getKey(),
                AuditAction::UserActivityViewed,
                $request,
                AuditSubject::User,
                $target->getKey(),
                details: [
                    'period' => $period,
                ],
            )
        );

        return response()->json([
            'data' => $result,
        ]);
    }
}
