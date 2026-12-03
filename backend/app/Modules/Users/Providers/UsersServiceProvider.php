<?php

namespace App\Modules\Users\Providers;

use App\Modules\Users\Contracts\HasRole;
use App\Modules\Users\Contracts\UserDirectory;
use App\Modules\Users\Models\User;
use App\Modules\Users\Policies\UserPolicy;
use App\Modules\Users\Services\EloquentUserDirectory;
use App\Shared\Support\ModuleServiceProvider;
use Illuminate\Auth\Notifications\ResetPassword;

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
        $this->app->bind(UserDirectory::class, EloquentUserDirectory::class);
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
