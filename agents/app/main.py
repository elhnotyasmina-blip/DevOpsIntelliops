"""Point d'entree API des agents (squelette : health + metrics uniquement)."""
from fastapi import FastAPI
from prometheus_client import make_asgi_app

app = FastAPI(title="IntelliOps Agents", version="0.1.0")
app.mount("/metrics", make_asgi_app())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
