<?php

namespace App\Modules\Users\Enums;

enum Role: string
{
    case Admin = 'admin';
    case Backend = 'backend';
    case Frontend = 'frontend';
    case Devops = 'devops';
    case Security = 'security';
    case Sysadmin = 'sysadmin';
    case Ai = 'ai';

    /**
     * Roles responsables d'un type d'incident (l'admin n'en fait pas partie).
     *
     * @return list<self>
     */
    public static function responsibles(): array
    {
        return array_values(array_filter(
            self::cases(),
            fn (self $role) => $role !== self::Admin,
        ));
    }
}
