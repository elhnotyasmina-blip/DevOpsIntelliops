<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Third Party Services
    |--------------------------------------------------------------------------
    |
    | This file is for storing the credentials for third party services such
    | as Resend, Postmark, AWS, and more. This file provides the de facto
    | location for this type of information, allowing packages to have
    | a conventional file to locate the various service credentials.
    |
    */

    'postmark' => [
        'key' => env('POSTMARK_API_KEY'),
    ],

    'resend' => [
        'key' => env('RESEND_API_KEY'),
    ],

    'ses' => [
        'key' => env('AWS_ACCESS_KEY_ID'),
        'secret' => env('AWS_SECRET_ACCESS_KEY'),
        'region' => env('AWS_DEFAULT_REGION', 'us-east-1'),
    ],

    'slack' => [
        'notifications' => [
            'bot_user_oauth_token' => env('SLACK_BOT_USER_OAUTH_TOKEN'),
            'channel' => env('SLACK_BOT_USER_DEFAULT_CHANNEL'),
        ],
    ],

    /*
    | Keycloak : verification des JWT des agents sur les routes internes (ADR 0004).
    | Sans emetteur configure, aucun agent n'est reconnu (routes internes fermees).
    */
    'keycloak' => [
        // Emetteur attendu (claim "iss"), par exemple http://keycloak:8080/realms/intelliops
        'issuer' => env('KEYCLOAK_ISSUER'),
        // Cles publiques du royaume (JWKS) ; par defaut deduite de l'emetteur
        'jwks_url' => env('KEYCLOAK_JWKS_URL'),
        // Destinataire attendu (claim "aud")
        'audience' => env('KEYCLOAK_AUDIENCE', 'intelliops-backend'),
        // Clients autorises (claim "azp") : une identite par agent, chacune avec ses seuls
        // droits (definis dans infra/keycloak/realm-intelliops.json, contrat section 4)
        'allowed_clients' => [
            'intelliops-agent-extraction',   // agent 1
            'intelliops-agent-analysis',     // agent 2
            'intelliops-agent-notification', // agent 3
            'intelliops-orchestrator',       // orchestrateur LangGraph
            'intelliops-prometheus',         // Prometheus : mesures metier (metrics:read)
        ],
        // Backend PUBLIC : seul Prometheus (lecture de ses requetes HTTP, porte 9102). Un jeton
        // d'agent y est refuse : le backend public ne reconnait aucun agent (ADR 0004).
        'public_allowed_clients' => [
            'intelliops-prometheus',
        ],
        // Tolerance d'horloge entre Keycloak et le backend, en secondes
        'leeway' => 30,
        // Cles publiques gardees en cache ; rechargement force au plus une fois par intervalle
        'jwks_cache_seconds' => 3600,
        'jwks_refresh_min_interval' => 30,
        'http_timeout' => 3,
    ],

    /*
    | Agents IA : etat lu par Parametres > IA (GET /api/v1/settings/ai), en lecture seule.
    | Les reglages (modele, seuils) appartiennent a l'equipe IA, dans la configuration des
    | agents : le backend les DEMANDE a chaque affichage, il n'en garde aucune copie.
    | Adresses fixees au deploiement (.env) : jamais envoyees par l'ecran (pas de SSRF).
    */
    'agents' => [
        // API des agents sur backend-net, par exemple http://agents-api:8080
        'api_url' => env('AGENTS_API_URL'),
        'status_path' => '/status',
        'timeout' => 2,
    ],

    'llm' => [
        // Meme adresse que celle des agents (LLM_BASE_URL du .env racine), par exemple http://ollama:11434
        'base_url' => env('LLM_BASE_URL'),
        // Route sans effet qui repond si le LLM est en marche (Ollama : /api/version)
        'health_path' => env('LLM_HEALTH_PATH', '/api/version'),
        'timeout' => 5,
    ],

];
