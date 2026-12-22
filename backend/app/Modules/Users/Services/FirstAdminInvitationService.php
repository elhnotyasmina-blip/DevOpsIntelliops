<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use RuntimeException;

/**
 * Premier administrateur : installation, ou secours si plus aucun administrateur n'est actif.
 * Lance depuis le serveur (commande users:invite-admin), jamais depuis Internet.
 * Meme circuit que l'invitation normale : la personne choisit son mot de passe par le lien
 * recu par email. Aucun mot de passe ne passe par le terminal, le .env ou les journaux.
 */
class FirstAdminInvitationService
{
    // Verrou PostgreSQL de la transaction : deux commandes lancees en meme temps
    // ne peuvent pas creer chacune un administrateur
    private const LOCK_KEY = 4_172_003;

    public function __construct(
        private readonly UserInvitationService $invitations,
        private readonly AuditTrail $audit,
    ) {}

    /**
     * @return array{user: User, token: string, renewed: bool}
     *
     * @throws RuntimeException si un administrateur actif existe, ou si l'email est deja pris
     */
    public function invite(string $name, string $email): array
    {
        return DB::transaction(function () use ($name, $email): array {
            DB::select('SELECT pg_advisory_xact_lock(?)', [self::LOCK_KEY]);

            $activeAdmin = User::query()
                ->where('role', Role::Admin)
                ->where('status', UserStatus::Active)
                ->exists();

            if ($activeAdmin) {
                throw new RuntimeException(
                    "Un administrateur actif existe deja : les invitations se font depuis l'application."
                );
            }

            $user = User::query()->where('email', $email)->lockForUpdate()->first();

            // Invitation precedente non utilisee (email perdu ou expire) : nouveau lien
            if ($user instanceof User) {
                if (! ($user->isPending() && ! $user->has_activated && $user->isAdmin())) {
                    throw new RuntimeException(
                        'Cet email appartient deja a un compte : choisir un autre email.'
                    );
                }

                $token = $this->invitations->generateInvitation($user);

                $this->audit->record(AuditRecord::system(
                    AuditAction::UserInvitationResent,
                    AuditSubject::User,
                    $user->getKey(),
                    ['origin' => 'CONSOLE'],
                ));

                return ['user' => $user, 'token' => $token, 'renewed' => true];
            }

            $user = new User;
            $user->name = $name;
            $user->email = $email;
            $user->role = Role::Admin;
            // Mot de passe aleatoire jamais communique : remplace a l'activation
            $user->password = Str::random(64);
            $user->status = UserStatus::Pending;
            $user->has_activated = false;
            $user->activated_at = null;
            $user->email_verified_at = null;
            $user->created_by = null;
            $user->save();

            $token = $this->invitations->generateInvitation($user);

            $this->audit->record(AuditRecord::system(
                AuditAction::UserCreated,
                AuditSubject::User,
                $user->getKey(),
                [
                    'email' => $user->email,
                    'role' => Role::Admin->value,
                    'status' => UserStatus::Pending->value,
                    'origin' => 'CONSOLE',
                ],
            ));

            return ['user' => $user, 'token' => $token, 'renewed' => false];
        });
    }
}
