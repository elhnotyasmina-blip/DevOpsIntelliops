<?php

namespace App\Modules\Agents\Contracts;

interface AgentsHealthReader
{
    /**
     * @return array{
     *     status: string,
     *     version: string|null,
     *     llm: array{provider: string, model: string}|null
     * }
     */
    public function read(): array;
}
