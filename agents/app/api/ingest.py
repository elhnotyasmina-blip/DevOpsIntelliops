"""Endpoints de collecte des événements DevSecOps."""

from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/ingest", tags=["Ingestion"])


@router.post("/gitlab")
def receive_gitlab_event(payload: dict[str, Any]) -> dict[str, str]:
    return {"status": "received", "source": "gitlab"}
