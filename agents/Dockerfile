# syntax=docker/dockerfile:1
# =============================================================================
# IntelliOps - agents (Python 3.12 / FastAPI / LangGraph)
# Cibles : development | test | production (defaut)
# Etapes internes : dependencies, build
# Conventions communes aux Dockerfiles du projet : voir README.md (racine)
# =============================================================================

# Modele d'embeddings du RAG (sens). Meme valeur que rag_embedding_model (app/config.py).
ARG RAG_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B-Q

# ============================================================ base (commun)
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app
EXPOSE 8080

# ============================================================ dependencies (interne)
# Dependances d'execution dans un environnement virtuel (/opt/venv), depuis le
# fichier verrouille : versions exactes + empreintes (hash) verifiees.
# Couche en cache tant que requirements.lock ne change pas.
FROM base AS dependencies
RUN python -m venv /opt/venv
COPY requirements.lock ./
RUN pip install --require-hashes --no-deps -r requirements.lock

# ============================================================ development
# + outils de dev (pytest, ruff, mypy...) et rechargement a chaud.
# En local, le code est monte par Compose.
FROM dependencies AS development
COPY requirements-dev.lock ./
RUN pip install --require-hashes --no-deps -r requirements-dev.lock
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--reload"]

# ============================================================ test (CI)
# Chaine qualite complete ; s'arrete au premier controle en erreur.
# Rapports dans /reports (recuperes par la CI).
FROM development AS test
RUN mkdir -p /reports
CMD ["sh", "-c", "ruff check app tests && mypy app && pytest --cov-report=xml:/reports/coverage.xml"]

# ============================================================ build (interne)
# Prepare tout ce que la production recopie : rien d'autre n'en sortira.
FROM dependencies AS build
# Modeles du RAG telecharges ici, une fois pour toutes
# (en production : systeme de fichiers en lecture seule, pas d'acces internet requis) :
# le modele de sens (RAG_EMBEDDING_MODEL) ET celui des mots exacts (Qdrant/bm25).
# Changer de modele = reconstruire l'image avec --build-arg RAG_EMBEDDING_MODEL=...
ARG RAG_EMBEDDING_MODEL
ENV FASTEMBED_CACHE_PATH=/opt/models
RUN python -c "import sys; from fastembed import SparseTextEmbedding, TextEmbedding; TextEmbedding(model_name=sys.argv[1]); SparseTextEmbedding(model_name='Qdrant/bm25')" "$RAG_EMBEDDING_MODEL"
COPY app ./app
COPY knowledge ./knowledge
# Bytecode precompile (le conteneur de prod ne peut pas l'ecrire) ;
# pip n'est pas utile a l'execution : retire de l'environnement livre.
RUN python -m compileall -q app \
    && pip uninstall -y pip

# ============================================================ production (image livree)
# Uniquement : l'environnement virtuel, le modele, le code. Ni pip, ni tests, ni outils de dev.
FROM base AS production
LABEL org.opencontainers.image.title="intelliops-agents" \
      org.opencontainers.image.source="https://gitlab.com/yasmina-elhnot/intelliops"
# Correctifs de securite de Debian sortis depuis l'image de base
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*
# pip du Python systeme retire aussi (celui du venv l'est deja dans "build")
RUN /usr/local/bin/python -m pip uninstall -y pip \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=build /opt/venv /opt/venv
COPY --from=build /opt/models /opt/models
COPY --from=build /app/app ./app
COPY --from=build /app/knowledge ./knowledge
# Les modeles sont deja dans l'image : interdiction de les retelecharger.
# RAG_EMBEDDING_MODEL par defaut = celui de l'image (une autre valeur echouerait hors ligne).
ARG RAG_EMBEDDING_MODEL
ENV FASTEMBED_CACHE_PATH=/opt/models \
    HF_HUB_OFFLINE=1 \
    RAG_EMBEDDING_MODEL=${RAG_EMBEDDING_MODEL}
USER app
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
