<?php

namespace App\Modules\Users\Database\Seeders;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Illuminate\Database\Seeder;

/**
 * Comptes de developpement partages par l'equipe : un par role.
 * Email : <role>@intelliops.local, mot de passe : "password" (dev uniquement).
 */
class UsersSeeder extends Seeder
{
    public function run(): void
    {
        foreach (Role::cases() as $role) {
            User::updateOrCreate(
                ['email' => $role->value.'@intelliops.local'],
                ['name' => ucfirst($role->value), 'role' => $role, 'password' => 'password'],
            );
        }
    }
}
