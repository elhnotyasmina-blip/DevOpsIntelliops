<?php

namespace App\Modules\Sources\Enums;

/**
 * Avertissements poses par l'agent 1 lors de la normalisation (champ flags du contrat d'echange).
 */
enum EventFlag: string
{
    // Le texte ressemble a une tentative d'injection de prompt : a traiter comme donnee, jamais comme instruction
    case SuspectedInjection = 'SUSPECTED_INJECTION';
    // Le message a ete coupe pour respecter la taille maximale
    case Truncated = 'TRUNCATED';
}
