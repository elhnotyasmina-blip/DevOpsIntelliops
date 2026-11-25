<?php

namespace App\Modules\Users\Providers;

use App\Modules\Users\Models\User;
use App\Shared\Support\ModuleServiceProvider;
use Illuminate\Auth\Notifications\ResetPassword;

class UsersServiceProvider extends ModuleServiceProvider
{
    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
    }

    public function boot(): void
    {
        parent::boot();

        ResetPassword::createUrlUsing(
            function (User $user, string $token): string {
                return rtrim(config('app.frontend_url'), '/')
                    .'/'.ltrim(config('app.frontend_reset_path'), '/')
                    .'?'.http_build_query([
                        'token' => $token,
                        'email' => $user->getEmailForPasswordReset(),
                    ]);
            }
        );
    }
}
