<?php

namespace App\Modules\Agents\Enums;

/**
 * Ou l'agent 2 envoie ses analyses : le seul reglage de l'IA choisi par l'administrateur.
 * Liste fermee : aucune adresse n'est saisie dans l'ecran (adresse, modele et cle : .env).
 */
enum LlmProvider: string
{
    // LLM local (conteneur ollama) : les donnees ne quittent pas notre reseau. Valeur par defaut.
    case Ollama = 'OLLAMA';

    // API OpenAI : les logs et les incidents partent sur Internet
    case OpenAi = 'OPENAI';
}
