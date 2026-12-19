<?php

namespace App\Shared\Enums;

/**
 * Environnement d'origine d'un evenement ou d'un incident (contrat d'echange).
 * Valeurs en MAJUSCULES et en mots complets, comme toutes les valeurs du contrat.
 */
enum Environment: string
{
    case Development = 'DEVELOPMENT';
    case Test = 'TEST';
    case Staging = 'STAGING';
    case Production = 'PRODUCTION';
    // La source ne permet pas de connaitre l'environnement : envoye tel quel, jamais devine
    case Unknown = 'UNKNOWN';
}
