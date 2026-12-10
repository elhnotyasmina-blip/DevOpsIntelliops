<?php

namespace App\Modules\Users\Http\Resources;

use App\Modules\Users\Models\User;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

/**
 * @mixin User
 */
class UserDetailResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'name' => $this->name,
            'email' => $this->email,
            'role' => $this->role?->value,
            'status' => $this->status->value,
            'has_activated' => $this->has_activated,
            'created_at' => $this->created_at?->toISOString(),
            'activated_at' => $this->activated_at?->toISOString(),
            'last_login_at' => $this->last_login_at?->toISOString(),
            'created_by' => $this->creator === null ? null : [
                'id' => $this->creator->id,
                'name' => $this->creator->name,
            ],
        ];
    }
}
