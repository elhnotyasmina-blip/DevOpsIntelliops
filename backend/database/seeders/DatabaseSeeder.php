<?php

namespace Database\Seeders;

use App\Modules\Notifications\Database\Seeders\NotificationRulesSeeder;
use App\Modules\Sources\Database\Seeders\SourcesSeeder;
use App\Modules\Users\Database\Seeders\UsersSeeder;
use Illuminate\Database\Console\Seeds\WithoutModelEvents;
use Illuminate\Database\Seeder;
use RuntimeException;

/**
 * Contenu de developpement partage par l'equipe. Idempotent : relance sans doublon.
 */
class DatabaseSeeder extends Seeder
{
    use WithoutModelEvents;

    public function run(): void
    {
        // Comptes avec le mot de passe "password" : jamais en production
        if (app()->isProduction()) {
            throw new RuntimeException('Seeders de developpement interdits en production.');
        }

        // Comptes et configuration uniquement : aucune donnee de demonstration (evenements, incidents)
        $this->call([
            UsersSeeder::class,
            SourcesSeeder::class,
            NotificationRulesSeeder::class,
        ]);
    }
}
