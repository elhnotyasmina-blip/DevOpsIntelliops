<?php

namespace App\Modules\Users\Services;

use RuntimeException;

class UserExportService
{
    public function __construct(
        private readonly UserListService $users,
    ) {}

    /**
     * @param  array<string, mixed>  $filters
     */
    public function stream(array $filters): void
    {
        $output = fopen('php://output', 'wb');

        if ($output === false) {
            throw new RuntimeException(
                'Unable to open CSV output.'
            );
        }

        try {
            // UTF-8 BOM for compatibility with Microsoft Excel.
            fwrite($output, "\xEF\xBB\xBF");

            fputcsv($output, [
                'ID',
                'Full name',
                'Email',
                'Role',
                'Status',
                'Created at',
                'Activated at',
                'Last login',
            ], ',', '"', '', "\r\n");

            $query = $this->users->query($filters)
                ->select([
                    'id',
                    'name',
                    'email',
                    'role',
                    'status',
                    'created_at',
                    'activated_at',
                    'last_login_at',
                ]);

            foreach ($query->cursor() as $user) {
                $written = fputcsv($output, [
                    $user->id,
                    $this->safeCell($user->name),
                    $this->safeCell($user->email),
                    ($user->role === null ? null : $user->role->value) ?? '',
                    $user->status->value,
                    $user->created_at?->toISOString() ?? '',
                    $user->activated_at?->toISOString() ?? '',
                    $user->last_login_at?->toISOString() ?? '',
                ], ',', '"', '', "\r\n");

                if ($written === false) {
                    throw new RuntimeException(
                        'Unable to write CSV row.'
                    );
                }
            }
        } finally {
            fclose($output);
        }
    }

    private function safeCell(string $value): string
    {
        $dangerous = preg_match(
            '/^(?:[\t\r\n]|[\s\p{Z}\p{Cf}]*[=+\-@＝＋－＠])/u',
            $value,
        );

        if ($dangerous !== 0) {
            return "'".$value;
        }

        return $value;
    }
}
