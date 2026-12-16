<?php

namespace App\Modules\Agents\Providers;

use App\Modules\Agents\Contracts\AgentsHealthReader;
use App\Modules\Agents\Enums\LlmProvider;
use App\Modules\Agents\Enums\ServiceStatus;
use App\Modules\Agents\Services\DashboardAgentsHealthReader;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Support\ModuleServiceProvider;

/**
 * Module Agents : ce que le tableau de bord montre des agents IA (Parametres > IA).
 *
 * Le backend demande leur etat aux agents et n'en garde aucune copie. Seul reglage de
 * l'administrateur : le fournisseur du LLM (table ai_settings), lu par l'agent 2 sur la
 * route interne settings/llm. Le reste appartient a l'equipe IA (docs/architecture/parametres.md).
 */
class AgentsServiceProvider extends ModuleServiceProvider
{
    public function register(): void
    {
        $this->app->bind(
            AgentsHealthReader::class,
            DashboardAgentsHealthReader::class,
        );
    }

    protected function gates(): array
    {
        return [
            // Parametres > IA, lecture : tout utilisateur avec un role
            'view-ai-settings' => fn (HasRole $user): bool => $user->hasAnyRole(),
            // Choix du fournisseur du LLM et test de connexion : administrateur uniquement
            'manage-ai-settings' => fn (HasRole $user): bool => $user->isAdmin(),
        ];
    }

    protected function publicEnums(): array
    {
        return [
            'llm_providers' => LlmProvider::class,
            'service_statuses' => ServiceStatus::class,
        ];
    }
}
