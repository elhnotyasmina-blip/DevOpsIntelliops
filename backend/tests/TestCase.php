<?php

namespace Tests;

use App\Shared\Audit\AuditTrail;
use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use RuntimeException;
use Tests\Fakes\InMemoryAuditTrail;

abstract class TestCase extends BaseTestCase
{
    /**
     * Journal d'audit en memoire pour isoler les tests metier.
     */
    protected InMemoryAuditTrail $audit;

    /**
     * Aussi apres un redemarrage de l'application en cours de test (refreshApplication) :
     * le meme journal en memoire reste branche.
     */
    protected function refreshApplication(): void
    {
        parent::refreshApplication();

        $config = $this->app['config'];

        if (
            ! $this->app->environment('testing')
            || $config->get('database.default') !== 'pgsql'
            || $config->get('database.connections.pgsql.database') !== 'intelliops_test'
            || $config->get('database.connections.pgsql.host') !== 'intelliops-postgres-test'
            || $config->get('database.connections.pgsql.username') !== 'backend'
            || $config->get('database.connections.pgsql.search_path') !== 'backend'
            || ! empty($config->get('database.connections.pgsql.url'))
        ) {
            throw new RuntimeException(
                'Tests must run on the isolated PostgreSQL test database.'
            );
        }

        $this->audit ??= new InMemoryAuditTrail;
        $this->app->instance(AuditTrail::class, $this->audit);
    }
}
