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
        ],
        // Tolerance d'horloge entre Keycloak et le backend, en secondes
        'leeway' => 30,
        // Cles publiques gardees en cache ; rechargement force au plus une fois par intervalle
        'jwks_cache_seconds' => 3600,
        'jwks_refresh_min_interval' => 30,
        'http_timeout' => 3,
    ],

];
