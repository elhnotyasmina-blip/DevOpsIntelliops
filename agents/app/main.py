"""Point d'entree API des agents."""

from fastapi import FastAPI
from prometheus_client import make_asgi_app

from app.api.ingest import router as ingest_router
from app.api.reception import router as reception_router

app = FastAPI(title="IntelliOps Agents", version="0.1.0")
app.mount("/metrics", make_asgi_app())
app.include_router(ingest_router)
app.include_router(reception_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
