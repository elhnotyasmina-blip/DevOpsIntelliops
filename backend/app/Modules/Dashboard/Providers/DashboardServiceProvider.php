<?php

namespace App\Modules\Dashboard\Providers;

use App\Modules\Users\Contracts\HasRole;
use App\Shared\Support\ModuleServiceProvider;

class DashboardServiceProvider extends ModuleServiceProvider
{
    protected function gates(): array
    {
        return [
            'view-dashboard' => fn (HasRole $user): bool => $user->hasAnyRole(),
            'view-dashboard-health' => fn (HasRole $user): bool => $user->isAdmin(),
        ];
    }
}
