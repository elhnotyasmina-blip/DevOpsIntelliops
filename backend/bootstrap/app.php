<?php

use App\Modules\Users\Http\Middleware\EnsureUserIsActive;
use App\Shared\Http\Middleware\EnsureMetricsPort;
use App\Shared\Http\Middleware\RecordHttpMetrics;
use App\Shared\Http\Middleware\RecordUnauditedRequests;
use App\Shared\Http\Middleware\VerifyAgentJwt;
use Illuminate\Contracts\Auth\Middleware\AuthenticatesRequests;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Illuminate\Http\Request;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        // Les routes API sont déclarées par chaque module (app/Modules/*/Routes/api.php)
        commands: __DIR__.'/../routes/console.php',
        health: '/up',
    )
    ->withMiddleware(function (Middleware $middleware): void {
        $middleware->statefulApi();

        // Verifier le statut du compte apres authentification et avant le RBAC.
        $middleware->appendToPriorityList(
            AuthenticatesRequests::class,
            EnsureUserIsActive::class,
        );

        // Authentification des agents sur les routes internes (Routes/internal.php)
        $middleware->alias([
            'agent.jwt' => VerifyAgentJwt::class,
            'metrics.port' => EnsureMetricsPort::class,
            'user.active' => EnsureUserIsActive::class,
        ]);

        // Mesures des requetes HTTP (nombre, duree, statut) : en premier, pour mesurer toute la requete
        $middleware->prepend(RecordHttpMetrics::class);

        // Journal d'audit : toute modification sans ligne d'audit propre est tracee (HTTP_REQUEST)
        $middleware->appendToGroup('api', RecordUnauditedRequests::class);

        // Vraie IP de l'utilisateur : proxys de confiance fixes dans AppServiceProvider (config app.trusted_proxies)
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        $exceptions->shouldRenderJsonWhen(
            fn (Request $request) => $request->is('api/*') || $request->expectsJson(),
        );
    })->create();
