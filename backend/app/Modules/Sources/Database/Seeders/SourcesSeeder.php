<?php

namespace App\Modules\Sources\Database\Seeders;

use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Source;
use Illuminate\Database\Seeder;

/**
 * Une source active par outil supervise.
 */
class SourcesSeeder extends Seeder
{
    public function run(): void
    {
        foreach (SourceType::cases() as $type) {
            Source::updateOrCreate(
                ['name' => $type->value],
                ['type' => $type, 'is_active' => true],
            );
        }
    }
}
