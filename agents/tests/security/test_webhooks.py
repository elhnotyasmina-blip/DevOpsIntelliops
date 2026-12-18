"""Tests de la vérification de l'expéditeur des webhooks."""

import base64
import hashlib
import hmac
import json
import logging
import time
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.contracts.event import Source
from app.inbox_outbox.models import EnqueueResult
from app.main import app
from app.security.webhooks import (
    METHODES,
    Methode,
    WebhookRefuse,
    lire_secrets,
    verifier_webhook,
)

client = TestClient(app)

CLE = b"k" * 32
AUTRE_CLE = b"a" * 32
MAINTENANT = 1_800_000_000
CORPS = b'{"object_kind":"pipeline"}'
FIXTURE = Path(__file__).parents[1] / "extraction" / \
    "fixtures" / "gitlab" / "pipeline_failed.json"

SOURCES_BEARER = [source for source,
                  methode in METHODES.items() if methode is Methode.BEARER]


def secret_de(cle: bytes) -> str:
    return "whsec_" + base64.b64encode(cle).decode()


def signer(corps: bytes, horodatage: int, cle: bytes = CLE, identifiant: str = "msg_1") -> str:
    contenu = f"{identifiant}.{horodatage}.".encode() + corps
    return "v1," + base64.b64encode(hmac.digest(cle, contenu, hashlib.sha256)).decode()


def entetes_signes(
    corps: bytes = CORPS, horodatage: int = MAINTENANT, cle: bytes = CLE
) -> dict[str, str]:
    return {
        "webhook-id": "msg_1",
        "webhook-timestamp": str(horodatage),
        "webhook-signature": signer(corps, horodatage, cle),
    }


def test_chaque_source_a_une_methode():
    assert set(METHODES) == set(Source)


# --- Signature Standard Webhooks (GitLab, Jenkins, Trivy, ZAP) ---


def test_exemple_officiel_standard_webhooks():
    """Vecteur publié par la spécification : indépendant de notre propre calcul."""
    verifier_webhook(
        Source.GITLAB,
        {
            "webhook-id": "msg_p5jXN8AQM9LWM0D4loKWxJek",
            "webhook-timestamp": "1614265330",
            "webhook-signature": "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE=",
        },
        b'{"test": 2432232314}',
        ["whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"],
        1614265330,
    )


def test_signature_correcte_parmi_plusieurs():
    entetes = entetes_signes()
    entetes["webhook-signature"] = "v1,autre " + entetes["webhook-signature"]

    verifier_webhook(Source.GITLAB, entetes, CORPS,
                     [secret_de(CLE)], MAINTENANT)


def test_remplacement_ancien_et_nouveau_secret_acceptes():
    secrets = [secret_de(AUTRE_CLE), secret_de(CLE)]

    for cle in (CLE, AUTRE_CLE):
        verifier_webhook(Source.GITLAB, entetes_signes(
            cle=cle), CORPS, secrets, MAINTENANT)


@pytest.mark.parametrize("ecart", [-300, 300])
def test_horodatage_a_la_limite_accepte(ecart: int):
    entetes = entetes_signes(horodatage=MAINTENANT + ecart)

    verifier_webhook(Source.GITLAB, entetes, CORPS,
                     [secret_de(CLE)], MAINTENANT)


@pytest.mark.parametrize("ecart", [-301, 301])
def test_message_expire_refuse(ecart: int):
    entetes = entetes_signes(horodatage=MAINTENANT + ecart)

    with pytest.raises(WebhookRefuse, match="trop ancien"):
        verifier_webhook(Source.GITLAB, entetes, CORPS,
                         [secret_de(CLE)], MAINTENANT)


def test_corps_modifie_refuse():
    with pytest.raises(WebhookRefuse, match="incorrecte"):
        verifier_webhook(
            Source.GITLAB, entetes_signes(), CORPS +
            b" ", [secret_de(CLE)], MAINTENANT
        )


@pytest.mark.parametrize(
    ("entete", "valeur"),
    [
        ("webhook-id", "msg_2"),
        ("webhook-timestamp", str(MAINTENANT + 1)),
        ("webhook-timestamp", "demain"),
        ("webhook-timestamp", "9" * 5000),
        ("webhook-signature", "v1,é"),
        ("webhook-signature", "v1,"),
    ],
)
def test_entete_modifie_refuse(entete: str, valeur: str):
    entetes = entetes_signes() | {entete: valeur}

    with pytest.raises(WebhookRefuse):
        verifier_webhook(Source.GITLAB, entetes, CORPS,
                         [secret_de(CLE)], MAINTENANT)


@pytest.mark.parametrize("entete", ["webhook-id", "webhook-timestamp", "webhook-signature"])
def test_entete_absent_refuse(entete: str):
    entetes = entetes_signes()
    del entetes[entete]

    with pytest.raises(WebhookRefuse, match="absente"):
        verifier_webhook(Source.GITLAB, entetes, CORPS,
                         [secret_de(CLE)], MAINTENANT)


@pytest.mark.parametrize(
    "secrets", [[], ["sans-prefixe"], ["whsec_pas du base64"],
                ["whsec_"], [secret_de(b"court")]]
)
def test_secret_absent_ou_invalide_refuse(secrets: list[str]):
    with pytest.raises(WebhookRefuse, match="aucun secret"):
        verifier_webhook(Source.GITLAB, entetes_signes(),
                         CORPS, secrets, MAINTENANT)


# --- SonarQube ---


def test_sonarqube():
    secret = secret_de(CLE)
    signature = hmac.new(secret.encode(), CORPS, hashlib.sha256).hexdigest()
    entetes = {"x-sonar-webhook-hmac-sha256": signature}

    verifier_webhook(Source.SONARQUBE, entetes, CORPS, [secret], MAINTENANT)

    with pytest.raises(WebhookRefuse, match="incorrecte"):
        verifier_webhook(Source.SONARQUBE, entetes,
                         CORPS + b" ", [secret], MAINTENANT)
    with pytest.raises(WebhookRefuse, match="absente"):
        verifier_webhook(Source.SONARQUBE, {}, CORPS, [secret], MAINTENANT)
    with pytest.raises(WebhookRefuse, match="aucun secret"):
        verifier_webhook(Source.SONARQUBE, entetes, CORPS,
                         ["trop-court"], MAINTENANT)


# --- Jeton (Alertmanager, logs) ---


@pytest.mark.parametrize("source", SOURCES_BEARER)
def test_jeton(source: Source):
    secret = secret_de(CLE)

    verifier_webhook(source, {"authorization": f"Bearer {secret}"}, CORPS, [
                     secret], MAINTENANT)

    for entetes, raison in [
        ({}, "absent"),
        ({"authorization": f"Basic {secret}"}, "absent"),
        ({"authorization": "Bearer "}, "absent"),
        ({"authorization": f"Bearer {secret_de(AUTRE_CLE)}"}, "incorrect"),
    ]:
        with pytest.raises(WebhookRefuse, match=raison):
            verifier_webhook(source, entetes, CORPS, [secret], MAINTENANT)

    with pytest.raises(WebhookRefuse, match="aucun secret"):
        verifier_webhook(
            source, {"authorization": "Bearer x"}, CORPS, [], MAINTENANT)


# --- Fichiers de secrets ---


def test_lecture_des_secrets(tmp_path: Path):
    assert lire_secrets(Source.LINUX_LOGS, tmp_path) == []

    (tmp_path / "linux_logs").write_bytes(b"nouveau\r\n\r\nancien\r\ntrop\r\n")
    assert lire_secrets(Source.LINUX_LOGS, tmp_path) == ["nouveau", "ancien"]

    (tmp_path / "linux_logs").write_bytes(b"\xff\xfe")
    assert lire_secrets(Source.LINUX_LOGS, tmp_path) == []


def test_fichier_illisible_refuse(tmp_path: Path):
    (tmp_path / "gitlab").mkdir()

    assert lire_secrets(Source.GITLAB, tmp_path) == []


# --- Route GitLab de bout en bout ---


@pytest.fixture
def corps_gitlab() -> bytes:
    return json.dumps(json.loads(FIXTURE.read_text(encoding="utf-8"))["payload"]).encode()


@pytest.fixture
def dossier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr("app.api.ingest.enqueue", Mock(return_value=EnqueueResult(
        id=uuid4(), trace_id=uuid4(), created=True,
    )))
    monkeypatch.setattr(settings, "webhook_secrets_dir", str(tmp_path))
    return tmp_path


def envoyer(corps: bytes, cle: bytes = CLE):
    entetes = entetes_signes(corps, int(time.time()), cle)
    return client.post(
        "/ingest/gitlab", content=corps, headers=entetes | {"Content-Type": "application/json"}
    )


def test_route_gitlab_signee_acceptee(dossier: Path, corps_gitlab: bytes):
    (dossier / "gitlab").write_text(secret_de(CLE), encoding="utf-8")

    assert envoyer(corps_gitlab).status_code == 202


def test_route_gitlab_sans_signature_refusee(dossier: Path, corps_gitlab: bytes):
    (dossier / "gitlab").write_text(secret_de(CLE), encoding="utf-8")

    reponse = client.post("/ingest/gitlab", content=corps_gitlab)

    assert reponse.status_code == 415
    assert "events" not in reponse.json()

    reponse = client.post("/ingest/gitlab", json=json.loads(corps_gitlab))

    assert reponse.status_code == 401
    assert reponse.json() == {"detail": "Webhook refused"}


def test_route_gitlab_fermee_sans_secret_puis_ouverte_sans_redemarrage(
    dossier: Path, corps_gitlab: bytes
):
    assert envoyer(corps_gitlab).status_code == 401

    (dossier / "gitlab").write_text(secret_de(CLE), encoding="utf-8")
    assert envoyer(corps_gitlab).status_code == 202

    (dossier / "gitlab").unlink()
    assert envoyer(corps_gitlab).status_code == 401


def test_secret_d_une_autre_source_refuse(dossier: Path, corps_gitlab: bytes):
    (dossier / "gitlab").write_text(secret_de(CLE), encoding="utf-8")
    (dossier / "trivy").write_text(secret_de(AUTRE_CLE), encoding="utf-8")

    assert envoyer(corps_gitlab, AUTRE_CLE).status_code == 401


def test_refus_sans_fuite_dans_les_logs(
    dossier: Path, corps_gitlab: bytes, caplog: pytest.LogCaptureFixture
):
    (dossier / "gitlab").write_text(secret_de(CLE), encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="app.api.ingest"):
        envoyer(corps_gitlab, AUTRE_CLE)

    assert "signature incorrecte" in caplog.text
    assert "whsec_" not in caplog.text
    assert "v1," not in caplog.text
    assert "intelliops-devsecops-lab" not in caplog.text
