<?php

namespace App\Modules\Audit\Contracts;

use DateTimeInterface;

interface UserAccountHistory
{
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
    ): array;
}
