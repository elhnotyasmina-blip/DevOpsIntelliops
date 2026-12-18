<?php

namespace App\Modules\Users\Providers;

use App\Modules\Users\Console\InviteFirstAdminCommand;
use App\Modules\Users\Contracts\ActiveUserLock;
use App\Modules\Users\Contracts\HasRole;
use App\Modules\Users\Contracts\UserDirectory;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Metrics\UserMetrics;
use App\Modules\Users\Models\User;
use App\Modules\Users\Policies\UserPolicy;
use App\Modules\Users\Services\EloquentActiveUserLock;
use App\Modules\Users\Services\EloquentUserDirectory;
use App\Shared\Support\ModuleServiceProvider;
use Illuminate\Auth\Notifications\ResetPassword;
use Illuminate\Validation\Rules\Password;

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

    protected function publicEnums(): array
    {
        return [
            'roles' => Role::class,
        ];
    }

    protected function metricsCollectors(): array
    {
        return [UserMetrics::class];
    }

    public function register(): void
    {
        // Bindings des Contracts/ du module vers leurs implémentations.
        $this->app->bind(UserDirectory::class, EloquentUserDirectory::class);
        $this->app->bind(ActiveUserLock::class, EloquentActiveUserLock::class);
    }

    public function boot(): void
    {
        parent::boot();

        // Premier administrateur, depuis le serveur seulement (docs/architecture/premier-admin.md)
        if ($this->app->runningInConsole()) {
            $this->commands([InviteFirstAdminCommand::class]);
        }

        // Regle unique des mots de passe (reinitialisation et changement dans "Mon compte") :
        // 12 caracteres minimum, avec des lettres et des chiffres
        Password::defaults(fn () => Password::min(12)->letters()->numbers());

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
