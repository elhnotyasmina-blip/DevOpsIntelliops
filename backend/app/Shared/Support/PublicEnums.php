<?php

namespace App\Shared\Support;

use BackedEnum;
use InvalidArgumentException;

/**
 * Listes officielles de valeurs fixes (roles, gravites, canaux...) que le frontend affiche
 * dans ses formulaires : GET /api/v1/meta/enums. Le frontend ne les ecrit pas en dur, le
 * backend reste la seule source de verite.
 *
 * Chaque module declare ses propres listes (ModuleServiceProvider::publicEnums()) : le noyau
 * partage ne depend d'aucun module (Deptrac). Seules les listes declarees ici sont publiees.
 */
final class PublicEnums
{
    /** @var array<string, class-string<BackedEnum>> */
    private array $enums = [];

    /**
     * @param  class-string<BackedEnum>  $enum
     */
    public function register(string $name, string $enum): void
    {
        if (isset($this->enums[$name]) && $this->enums[$name] !== $enum) {
            throw new InvalidArgumentException("Liste \"{$name}\" deja declaree par {$this->enums[$name]}.");
        }

        $this->enums[$name] = $enum;
    }

    /**
     * Les listes, par nom (ordre alphabetique), chacune dans l'ordre de son enum.
     *
     * @return array<string, list<int|string>>
     */
    public function toArray(): array
    {
        $lists = array_map(
            fn (string $enum): array => array_map(fn (BackedEnum $case): int|string => $case->value, $enum::cases()),
            $this->enums,
        );
        ksort($lists);

        return $lists;
    }
}
