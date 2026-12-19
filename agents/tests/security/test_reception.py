"""Tests des webhooks des sources sans adapter."""

import base64
import hashlib
import hmac
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.reception import SOURCES_SANS_ADAPTER
from app.config import settings
from app.contracts.event import Source
from app.main import app
from app.security.webhooks import METHODES, Methode

client = TestClient(app)

CLE = b"k" * 32
SECRET = "whsec_" + base64.b64encode(CLE).decode()
CORPS = b'{"exemple": true}'


def entetes(source: Source) -> dict[str, str]:
    """En-têtes envoyés par un expéditeur qui connaît le secret."""
    if METHODES[source] is Methode.BEARER:
        return {"Authorization": f"Bearer {SECRET}"}
    if METHODES[source] is Methode.SONARQUBE:
        signature = hmac.new(SECRET.encode(), CORPS, hashlib.sha256).hexdigest()
        return {"X-Sonar-Webhook-HMAC-SHA256": signature}
    horodatage = str(int(time.time()))
    signature_brute = hmac.digest(CLE, f"msg_1.{horodatage}.".encode() + CORPS, hashlib.sha256)
    return {
        "webhook-id": "msg_1",
        "webhook-timestamp": horodatage,
        "webhook-signature": "v1," + base64.b64encode(signature_brute).decode(),
    }


@pytest.fixture
def dossier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(settings, "webhook_secrets_dir", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("source", list(Source))
def test_chaque_source_a_une_adresse_fermee_par_defaut(dossier: Path, source: Source):
    reponse = client.post(f"/ingest/{source.value.lower()}", json={})

    assert reponse.status_code == 401


@pytest.mark.parametrize("source", SOURCES_SANS_ADAPTER)
def test_expediteur_verifie(dossier: Path, source: Source):
    (dossier / source.value.lower()).write_text(SECRET, encoding="utf-8")
    adresse = f"/ingest/{source.value.lower()}"

    reponse = client.post(adresse, content=CORPS, headers=entetes(source))

    assert reponse.status_code == 202
    assert reponse.json() == {"status": "received", "processed": False}
    assert client.post(adresse, content=CORPS).status_code == 401


@pytest.mark.parametrize("source", SOURCES_SANS_ADAPTER)
def test_secret_propre_a_chaque_source(dossier: Path, source: Source):
    """Le secret d'une source n'ouvre aucune autre adresse."""
    for autre in Source:
        if autre is not source:
            (dossier / autre.value.lower()).write_text(
                "whsec_" + base64.b64encode(b"a" * 32).decode(), encoding="utf-8"
            )
    (dossier / source.value.lower()).write_text(SECRET, encoding="utf-8")

    for autre in SOURCES_SANS_ADAPTER:
        if autre is not source:
            reponse = client.post(
                f"/ingest/{autre.value.lower()}", content=CORPS, headers=entetes(autre)
            )
            assert reponse.status_code == 401
