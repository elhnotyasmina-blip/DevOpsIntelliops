<?php

namespace App\Shared\Audit;

/**
 * Qui a agi (colonne "actor_type" du journal d'audit). Valeurs en MAJUSCULES, comme toutes
 * les valeurs fixes du projet (contrat d'echange, section 3), imposees par la contrainte
 * CHECK de infra/postgres/init/02-audit.sql.
 */
enum ActorType: string
{
    case User = 'USER';
    case Agent = 'AGENT';
    case System = 'SYSTEM';
}
