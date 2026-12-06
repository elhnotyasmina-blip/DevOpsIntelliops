<?php

namespace App\Shared\Audit;

use App\Shared\Security\AgentIdentity;
use Illuminate\Http\Request;

/**
 * Une ligne du journal d'audit, avant son ecriture.
 *
 * Le numero, la date et l'empreinte sont fixes par PostgreSQL (infra/postgres/init/02-audit.sql).
 * Les details dont le nom evoque un secret (password, token, secret...) sont remplaces
 * par "***", a tous les niveaux : garde-fou "Masquer les secrets". Ne jamais compter
 * uniquement dessus : ne pas mettre de secret dans les details.
 *
 *     $audit->record(AuditRecord::user($user->id, AuditAction::UserLogout, $request));
 *     $audit->record(AuditRecord::agent($request, AuditAction::..., AuditSubject::Event, $event->id));
 */
final readonly class AuditRecord
{
    public const MASK = '***';

    private const SECRET_KEY = '/pass(word|wd|phrase)?|secret|token|authori[sz]ation|cookie|api[_-]?key|private[_-]?key|credential/i';

    /** @var array<array-key, mixed> */
    public array $details;

    /**
     * @param  array<array-key, mixed>  $details
     */
    public function __construct(
        public ActorType $actorType,
        public ?string $actorId,
        public AuditAction $action,
        public ?AuditSubject $subjectType = null,
        public ?string $subjectId = null,
        array $details = [],
        public ?string $ip = null,
    ) {
        $this->details = self::mask($details);
    }

    /**
     * Action d'un utilisateur ($userId null : personne non connectee, par exemple
     * une connexion echouee ou un mot de passe oublie).
     *
     * @param  array<array-key, mixed>  $details
     */
    public static function user(
        int|string|null $userId,
        AuditAction $action,
        Request $request,
        ?AuditSubject $subjectType = null,
        int|string|null $subjectId = null,
        array $details = [],
    ): self {
        return new self(
            ActorType::User,
            $userId === null ? null : (string) $userId,
            $action,
            $subjectType,
            $subjectId === null ? null : (string) $subjectId,
            $details,
            $request->ip(),
        );
    }

    /**
     * Message d'un agent, sur une route deja passee par le middleware "agent.jwt" :
     * l'acteur est l'identite Keycloak authentifiee (jamais une valeur envoyee par l'agent),
     * et le trace_id du message est ajoute aux details (suivi de bout en bout).
     *
     * @param  array<array-key, mixed>  $details
     */
    public static function agent(
        Request $request,
        AuditAction $action,
        ?AuditSubject $subjectType = null,
        int|string|null $subjectId = null,
        array $details = [],
    ): self {
        return self::forAgent(AgentIdentity::fromRequest($request), $request, $action, $subjectType, $subjectId, $details);
    }

    /**
     * Comme agent(), avec une identite connue mais pas encore placee dans la requete
     * (middleware "agent.jwt" lui-meme).
     *
     * @param  array<array-key, mixed>  $details
     */
    public static function forAgent(
        AgentIdentity $identity,
        Request $request,
        AuditAction $action,
        ?AuditSubject $subjectType = null,
        int|string|null $subjectId = null,
        array $details = [],
    ): self {
        $traceId = $request->input('trace_id');

        if (is_string($traceId) && $traceId !== '' && mb_strlen($traceId) <= 100) {
            $details['trace_id'] = $traceId;
        }

        return new self(
            ActorType::Agent,
            $identity->clientId,
            $action,
            $subjectType,
            $subjectId === null ? null : (string) $subjectId,
            $details,
            $request->ip(),
        );
    }

    /**
     * Action automatique de la plateforme (tache planifiee, commande).
     *
     * @param  array<array-key, mixed>  $details
     */
    public static function system(
        AuditAction $action,
        ?AuditSubject $subjectType = null,
        int|string|null $subjectId = null,
        array $details = [],
    ): self {
        return new self(
            ActorType::System,
            null,
            $action,
            $subjectType,
            $subjectId === null ? null : (string) $subjectId,
            $details,
        );
    }

    /**
     * @param  array<array-key, mixed>  $details
     * @return array<array-key, mixed>
     */
    private static function mask(array $details): array
    {
        foreach ($details as $key => $value) {
            if (is_string($key) && preg_match(self::SECRET_KEY, $key) === 1) {
                $details[$key] = self::MASK;
            } elseif (is_array($value)) {
                $details[$key] = self::mask($value);
            }
        }

        return $details;
    }
}
