<?php

namespace App\Modules\Users\Providers;

use App\Modules\Users\Contracts\HasRole;
use App\Modules\Users\Models\User;
use App\Modules\Users\Policies\UserPolicy;
use App\Shared\Support\ModuleServiceProvider;

class UsersServiceProvider extends ModuleServiceProvider
{
    protected function policies(): array
    {
        return [
            User::class => UserPolicy::class,
        ];
    }

    protected function gates(): array
    {
        return [
            // Journal d'audit : administrateur uniquement
            'view-audit' => fn (HasRole $user): bool => $user->isAdmin(),
        ];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
    }
}
