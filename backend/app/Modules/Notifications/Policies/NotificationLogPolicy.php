<?php

namespace App\Modules\Notifications\Policies;

use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Contracts\HasRole;

/**
 * Historique des notifications : l'administrateur voit tout ;
 * un membre du groupe IT voit les notifications qui lui ont ete envoyees.
 * Les listes sont filtrees par NotificationLog::visibleTo($user).
 * Il est ecrit par l'agent 3 ; un utilisateur ne peut que marquer comme lu ce qu'il a recu.
 */
class NotificationLogPolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function view(HasRole $user, NotificationLog $log): bool
    {
        return $log->isVisibleTo($user);
    }

    /**
     * Seul le destinataire : si l'administrateur le faisait a sa place, l'alerte passerait
     * en "lue" alors que la personne concernee ne l'a jamais vue.
     */
    public function markAsRead(HasRole $user, NotificationLog $log): bool
    {
        return $user->hasAnyRole() && $log->user_id === $user->getId();
    }
}
