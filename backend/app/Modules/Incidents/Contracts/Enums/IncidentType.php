<?php

namespace App\Modules\Incidents\Contracts\Enums;

use App\Modules\Users\Enums\Role;

/**
 * Les 6 types d'incident, chacun sous la responsabilite d'un role.
 * Public (Contracts) : utilise aussi par les notifications.
 */
enum IncidentType: string
{
    case Backend = 'backend';
    case Frontend = 'frontend';
    case Pipeline = 'pipeline';
    case Vulnerability = 'vulnerability';
    case Infrastructure = 'infrastructure';
    case Ai = 'ai';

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
}
