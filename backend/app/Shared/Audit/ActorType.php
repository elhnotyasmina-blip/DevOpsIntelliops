<?php

namespace App\Shared\Audit;

/**
 * Exception a la regle "valeurs en MAJUSCULES" du contrat d'echange :
 * format interne du journal d'audit, impose par la contrainte CHECK de
 * infra/postgres/init/02-audit.sql. Les lignes du journal ne sont jamais
 * modifiables : changer ces valeurs laisserait l'historique incoherent.
 */
enum ActorType: string
{
    case User = 'user';
    case Agent = 'agent';
    case System = 'system';
}
