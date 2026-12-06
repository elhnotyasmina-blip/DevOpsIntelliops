<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ExportUsersRequest;
use App\Modules\Users\Models\User;
use App\Modules\Users\Services\UserExportService;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
use Symfony\Component\HttpFoundation\StreamedResponse;

class UserExportController
{
    public function __construct(
        private readonly UserExportService $exports,
        private readonly AuditTrail $audit,
    ) {}

    public function index(
        ExportUsersRequest $request,
    ): StreamedResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $filters = $request->validated();

        $this->audit->record(
            AuditRecord::user(
                $admin->getKey(),
                AuditAction::UsersExported,
                $request,
                details: [
                    'format' => 'CSV',
                    'filters' => $filters,
                ],
            )
        );

        $filename = 'intelliops-users-'
            .now('UTC')->format('Y-m-d_H-i-s')
            .'.csv';

        return response()->streamDownload(
            function () use ($filters): void {
                $this->exports->stream($filters);
            },
            $filename,
            [
                'Content-Type' => 'text/csv; charset=UTF-8',
                'Cache-Control' => 'no-store, private',
                'X-Content-Type-Options' => 'nosniff',
            ],
        );
    }
}
