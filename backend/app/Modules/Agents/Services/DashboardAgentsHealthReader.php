<?php

namespace App\Modules\Agents\Services;

use App\Modules\Agents\Contracts\AgentsHealthReader;

class DashboardAgentsHealthReader implements AgentsHealthReader
{
    public function __construct(
        private readonly AgentsStatusReader $statusReader,
    ) {}

    public function read(): array
    {
        $result = $this->statusReader->read();
        $report = $result['report'];

        return [
            'status' => $result['status']->value,
            'version' => $report['version'] ?? null,
            'llm' => $report['llm'] ?? null,
        ];
    }
}
