<?php

namespace App\Modules\Incidents\Contracts\Enums;

use App\Modules\Users\Enums\Role;

/**
 * Les 6 types d'incident, chacun sous la responsabilite d'un role.
 * Public (Contracts) : utilise aussi par les notifications.
 */
enum IncidentType: string
{
    case Backend = 'BACKEND';
    case Frontend = 'FRONTEND';
    case Pipeline = 'PIPELINE';
    case Vulnerability = 'VULNERABILITY';
    case Infrastructure = 'INFRASTRUCTURE';
    case Ai = 'AI';

    /**
     * Role dont les membres recoivent l'incident et approuvent ses actions sensibles.
     */
    public function responsibleRole(): Role
    {
        return match ($this) {
            self::Backend => Role::Backend,
            self::Frontend => Role::Frontend,
            self::Pipeline => Role::Devops,
            self::Vulnerability => Role::Security,
            self::Infrastructure => Role::Sysadmin,
            self::Ai => Role::Ai,
        };
    }

    /**
     * Types d'incident dont un role est responsable (ceux de son espace).
     *
     * @return list<self>
     */
    public static function forRole(Role $role): array
    {
        return array_values(array_filter(
            self::cases(),
            fn (self $type) => $type->responsibleRole() === $role,
        ));
    }
}
