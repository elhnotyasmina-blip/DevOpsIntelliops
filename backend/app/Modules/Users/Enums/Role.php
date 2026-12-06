<?php

namespace App\Modules\Users\Enums;

enum Role: string
{
    case Admin = 'ADMIN';
    case Backend = 'BACKEND';
    case Frontend = 'FRONTEND';
    case Devops = 'DEVOPS';
    case Security = 'SECURITY';
    case Sysadmin = 'SYSADMIN';
    case Ai = 'AI';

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
