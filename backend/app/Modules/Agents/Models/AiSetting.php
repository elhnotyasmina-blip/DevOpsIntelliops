<?php

namespace App\Modules\Agents\Models;

use App\Modules\Agents\Enums\LlmProvider;
use Illuminate\Database\Eloquent\Attributes\Fillable;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Support\Carbon;

/**
 * Reglages de l'IA choisis par l'administrateur : une seule ligne (id = 1, creee par la migration).
 *
 * @property int $id
 * @property LlmProvider $llm_provider
 * @property int|null $updated_by
 * @property Carbon|null $updated_at
 */
#[Fillable(['llm_provider', 'updated_by'])]
class AiSetting extends Model
{
    public const SINGLE_ID = 1;

    protected function casts(): array
    {
        return [
            'llm_provider' => LlmProvider::class,
        ];
    }

    /**
     * La ligne des reglages, ou null si elle a disparu (les lecteurs retombent alors sur Ollama).
     */
    public static function current(): ?self
    {
        return self::query()->find(self::SINGLE_ID);
    }

    /**
     * Fournisseur choisi ; Ollama si rien n'est enregistre (les donnees ne sortent pas).
     */
    public static function currentProvider(): LlmProvider
    {
        return self::current()->llm_provider ?? LlmProvider::Ollama;
    }
}
