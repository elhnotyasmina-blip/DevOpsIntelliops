<?php

namespace App\Modules\Dashboard\Http\Resources;

use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

class DashboardResource extends JsonResource
{
    /**
     * @param  array<string, mixed>  $dashboard
     */
    public function __construct(
        private readonly array $dashboard,
    ) {
        parent::__construct($dashboard);
    }

    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return $this->dashboard;
    }
}
