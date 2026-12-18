#!/usr/bin/env python3
"""Verifie l'entree des webhooks de chaque source (make webhooks-check).

    python check_webhooks.py <adresse de l'entree> <dossier des secrets> [source...]

Pour chaque source : un message d'exemple (samples/webhooks/) envoye avec son secret doit etre
accepte, et le meme message avec un mauvais secret doit etre refuse. Python seul.
"""

import base64
import hashlib
import hmac
import sys
import urllib.error
import urllib.request
from pathlib import Path

from send_webhook import SansRedirection, entetes_signes

# Meme repartition que agents/app/security/webhooks.py
SIGNATURE = ("gitlab", "jenkins", "trivy", "zap")
JETON = ("prometheus", "docker", "kubernetes", "linux_logs")
SOURCES = (*SIGNATURE, "sonarqube", *JETON)
EXEMPLES = Path(__file__).parent / "samples" / "webhooks"
MAUVAIS_SECRET = "whsec_" + base64.b64encode(b"mauvais secret, mauvais secret !").decode()


def entetes(source: str, corps: bytes, secret: str) -> dict[str, str]:
    if source in SIGNATURE:
        return entetes_signes(corps, secret)
    if source == "sonarqube":
        signature = hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()
        preuve = {"X-Sonar-Webhook-HMAC-SHA256": signature}
    else:
        preuve = {"Authorization": f"Bearer {secret}"}
    return {"Content-Type": "application/json"} | preuve


def envoyer(base: str, source: str, secret: str) -> int | str:
    corps = (EXEMPLES / f"{source}.json").read_bytes()
    requete = urllib.request.Request(
        f"{base}/ingest/{source}", corps, entetes(source, corps, secret), method="POST"
    )
    try:
        with urllib.request.build_opener(SansRedirection).open(requete, timeout=15) as reponse:
            return reponse.status
    except urllib.error.HTTPError as erreur:
        return erreur.code
    except OSError:
        return "injoignable"


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    base, dossier = sys.argv[1].rstrip("/"), Path(sys.argv[2])
    echecs = 0
    for source in sys.argv[3:] or SOURCES:
        fichier = dossier / source
        if not fichier.is_file():
            print(f"  ECHEC  {source:<12} aucun secret (make webhooks-dev-secrets)")
            echecs += 1
            continue
        bon = envoyer(base, source, fichier.read_text(encoding="utf-8").split()[0])
        mauvais = envoyer(base, source, MAUVAIS_SECRET)
        reussi = bon in (200, 202) and mauvais == 401
        echecs += not reussi
        note = "" if bon != 202 else "  (recu, pas encore traite)"
        print(
            f"  {'ok   ' if reussi else 'ECHEC'}  {source:<12} "
            f"bon secret : {bon}, mauvais secret : {mauvais}{note}"
        )
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
