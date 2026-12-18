<?php

namespace App\Shared\Http\Middleware;

use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
use App\Shared\Security\AgentIdentity;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Filet de securite du journal d'audit : "rien ne passe sans trace".
 *
 * Pour toute requete qui modifie quelque chose (POST, PUT, PATCH, DELETE), routes publiques
 * ET routes internes des agents : si la route n'a ecrit aucune ligne d'audit elle-meme,
 * une ligne HTTP_REQUEST est ecrite ici (qui, quelle route, quel resultat).
 *
 * - Jamais le contenu de la requete (mots de passe, jetons, donnees) : seulement la route.
 * - Appels anonymes ignores (formulaire de connexion incomplet, jeton absent ou invalide) :
 *   n'importe qui peut en envoyer des milliers. Les actions anonymes utiles (connexion,
 *   mot de passe oublie) ecrivent deja leur propre ligne.
 * - Exceptions (EXEMPT_ROUTES) : seulement quand la requete reussit. Un refus reste trace.
 * - Une ligne HTTP_REQUEST dans le journal = une route qui devrait ecrire sa ligne precise.
 *
 * Applique a tout le groupe "api" (bootstrap/app.php).
 */
class RecordUnauditedRequests
{
    private const MODIFYING_METHODS = ['POST', 'PUT', 'PATCH', 'DELETE'];

    /**
     * Marquer une notification comme lue : action sans risque, repetee des centaines de fois,
     * deja datee dans notification_logs.read_at. Elle noierait les vraies actions du journal.
     */
    private const EXEMPT_ROUTES = ['notifications.read', 'notifications.read-all'];

    public function __construct(private readonly AuditTrail $audit) {}

    public function handle(Request $request, Closure $next): Response
    {
        $this->audit->startRequest();

        $response = $next($request);

        if (in_array($request->method(), self::MODIFYING_METHODS, true)
            && ! $this->audit->hasRecordedInRequest()
            && ! $this->isExempt($request, $response)) {
            $this->recordFallback($request, $response);
        }

        return $response;
    }

    private function isExempt(Request $request, Response $response): bool
    {
        return $response->isSuccessful()
            && in_array($request->route()?->getName(), self::EXEMPT_ROUTES, true);
    }

    private function recordFallback(Request $request, Response $response): void
    {
        $details = [
            'method' => $request->method(),
            'path' => '/'.$request->path(),
            'route' => $request->route()?->getName(),
            'status' => $response->getStatusCode(),
        ];

        $agent = $request->attributes->get(AgentIdentity::class);

        if ($agent instanceof AgentIdentity) {
            $this->audit->record(AuditRecord::forAgent($agent, $request, AuditAction::HttpRequest, details: $details));

            return;
        }

        $userId = $request->user()?->getAuthIdentifier();

        if ($userId !== null) {
            $this->audit->record(AuditRecord::user($userId, AuditAction::HttpRequest, $request, details: $details));
        }
    }
}
