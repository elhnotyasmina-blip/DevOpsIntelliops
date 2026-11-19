# Appels API : relais `/api` (et pas CORS)

**Règle pour le frontend :** toujours appeler `/api/...` (URL relative), jamais `http://localhost:8080`.
Le serveur qui sert le site (Vite en dev, Nginx en prod) relaie `/api` vers Laravel.

## Ce qu'on fait : le relais

```mermaid
flowchart LR
    subgraph PC["Navigateur (poste de l'utilisateur)"]
        R["Code React<br/>api.get('/v1/incidents')"]
    end

    subgraph DOCKER["Docker - réseau intelliops-net"]
        F["<b>frontend</b> :8080<br/>dev : Vite<br/>prod : Nginx"]
        B["<b>backend</b> :8080<br/>Laravel"]
    end

    R -- "1. GET /api/v1/incidents<br/>(même adresse que le site)" --> F
    F -- "2. relaie /api<br/>vers backend:8080" --> B
    B -- "3. JSON" --> F
    F -- "4. JSON" --> R
    F -. "/ , /assets/... : fichiers React" .-> R
```

- Le navigateur ne connaît **qu'une seule adresse** : celle du site.
- Le backend **n'est pas exposé** : seul le frontend l'atteint, par le réseau Docker.
- Aucune configuration CORS ; Sanctum peut utiliser des cookies sécurisés.

## Ce qu'on ne fait pas : CORS

```mermaid
flowchart LR
    subgraph PC["Navigateur"]
        R["Code React"]
    end
    F["frontend<br/>localhost:5173"]
    B["backend<br/>localhost:8080"]

    F -- "fichiers React" --> R
    R -- "GET http://localhost:8080/api/...<br/>autre adresse" --> B
    B -. "bloqué par le navigateur<br/>sauf si Laravel autorise l'origine (CORS)" .-> R
```

- Deux adresses : le navigateur bloque les appels vers la seconde, sauf autorisation CORS.
- Laravel doit tenir la liste des origines autorisées pour chaque environnement.
- Le backend doit être exposé publiquement.

## Où c'est configuré

| Environnement | Qui sert le site | Fichier | Règle |
|---|---|---|---|
| Dev | Vite | `frontend/vite.config.ts` | `server.proxy['/api']` → `http://backend:8080` |
| Prod | Nginx | `frontend/docker/nginx.conf` | `location /api/ { proxy_pass http://backend:8080; }` |
| Code React | - | `frontend/src/services/api.ts` | `axios.create({ baseURL: import.meta.env.VITE_API_URL ?? '/api' })` |
