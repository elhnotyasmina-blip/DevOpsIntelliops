<?php

namespace App\Modules\Users\Console;

use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Modules\Users\Services\FirstAdminInvitationService;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Validator;
use RuntimeException;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;

/**
 * Invite le premier administrateur (production et staging, ou secours) :
 *   docker compose exec backend php artisan users:invite-admin <email> "<nom>"
 * Refuse s'il existe deja un administrateur actif. Le lien d'activation part par email et
 * n'est JAMAIS affiche (secret). Email non parti : corriger le serveur email et relancer.
 */
class InviteFirstAdminCommand extends Command
{
    protected $signature = 'users:invite-admin {email : Email du premier administrateur} {name : Son nom}';

    protected $description = "Invite le premier administrateur (refuse s'il en existe deja un actif)";

    public function handle(FirstAdminInvitationService $service): int
    {
        $email = (string) $this->argument('email');
        $name = (string) $this->argument('name');

        // Memes regles que l'invitation depuis l'application (InviteUserRequest)
        $validator = Validator::make(
            ['email' => $email, 'name' => $name],
            [
                'email' => ['required', 'string', 'email', 'max:255'],
                'name' => ['required', 'string', 'max:255'],
            ],
        );

        if ($validator->fails()) {
            foreach ($validator->errors()->all() as $message) {
                $this->error($message);
            }

            return self::FAILURE;
        }

        try {
            $result = $service->invite($name, $email);
        } catch (RuntimeException $exception) {
            $this->error($exception->getMessage());

            return self::FAILURE;
        }

        try {
            $result['user']->notify(new UserInvitationNotification($result['token']));
        } catch (TransportExceptionInterface) {
            $this->error(sprintf(
                "Compte %s en attente, mais l'email n'est pas parti : verifier le serveur email "
                .'(SMTP_HOST, docker compose logs backend), puis relancer la meme commande.',
                $email,
            ));

            return self::FAILURE;
        }

        $this->info(sprintf(
            '%s envoyee a %s : lien valable 24 heures, la personne choisit son mot de passe.',
            $result['renewed'] ? 'Nouvelle invitation' : 'Invitation',
            $email,
        ));

        return self::SUCCESS;
    }
}
