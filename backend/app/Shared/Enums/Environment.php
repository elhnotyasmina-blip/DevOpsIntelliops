<?php

namespace App\Shared\Enums;

/**
 * Environnement d'origine d'un evenement ou d'un incident (contrat d'echange).
 */
enum Environment: string
{
    case Dev = 'dev';
    case Test = 'test';
    case Production = 'production';
}
