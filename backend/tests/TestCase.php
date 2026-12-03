<?php

namespace Tests;

use App\Shared\Audit\AuditTrail;
use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use Tests\Fakes\InMemoryAuditTrail;

abstract class TestCase extends BaseTestCase
{
    /**
     * Journal d'audit de chaque test, en memoire (SQLite n'a pas le schema "audit").
     */
    protected InMemoryAuditTrail $audit;

    /**
     * Aussi apres un redemarrage de l'application en cours de test (refreshApplication) :
     * le meme journal en memoire reste branche.
     */
    protected function refreshApplication(): void
    {
        parent::refreshApplication();

        $this->audit ??= new InMemoryAuditTrail;
        $this->app->instance(AuditTrail::class, $this->audit);
    }
}
