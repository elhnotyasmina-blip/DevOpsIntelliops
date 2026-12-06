<?php

namespace Tests\Concerns;

/**
 * Choisit le role du conteneur simule (variable INTERNAL_API), lue au demarrage de l'application.
 */
trait ConfiguresInternalApi
{
    protected function setInternalApi(?bool $internal): void
    {
        if ($internal === null) {
            putenv('INTERNAL_API');
            unset($_ENV['INTERNAL_API'], $_SERVER['INTERNAL_API']);

            return;
        }

        $value = $internal ? 'true' : 'false';
        putenv("INTERNAL_API={$value}");
        $_ENV['INTERNAL_API'] = $value;
        $_SERVER['INTERNAL_API'] = $value;
    }
}
