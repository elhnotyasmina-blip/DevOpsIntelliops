#!/usr/bin/env python3
"""Envoie un fichier JSON signe a IntelliOps (Jenkins, Trivy, ZAP : outils sans webhook signe).

    WEBHOOK_SECRET=whsec_... python send_webhook.py https://<domaine>/ingest/<source> rapport.json

Signature Standard Webhooks, la meme que GitLab. Python seul, aucune dependance.
WEBHOOK_SECRET : variable masquee et protegee de la CI, jamais en argument (visible dans "ps").
"""

import base64
import hashlib
import hmac
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

PREFIXE = "whsec_"


class SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection pourrait envoyer le rapport ailleurs : traitee comme une erreur."""

    def redirect_request(self, *args, **kwargs):
        return None


def entetes_signes(corps: bytes, secret: str) -> dict[str, str]:
    if not secret.startswith(PREFIXE):
        raise ValueError("WEBHOOK_SECRET absent ou sans prefixe whsec_")
    cle = base64.b64decode(secret[len(PREFIXE) :], validate=True)
    identifiant = f"msg_{uuid.uuid4().hex}"
    horodatage = str(int(time.time()))
    contenu = f"{identifiant}.{horodatage}.".encode() + corps
    signature = base64.b64encode(hmac.new(cle, contenu, hashlib.sha256).digest()).decode()
    return {
        "Content-Type": "application/json",
        "webhook-id": identifiant,
        "webhook-timestamp": horodatage,
        "webhook-signature": f"v1,{signature}",
    }


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    url, fichier = sys.argv[1:]
    adresse = urlsplit(url)
    local = adresse.hostname in ("localhost", "127.0.0.1")
    if adresse.scheme != "https" and not (adresse.scheme == "http" and local):
        print("Adresse refusee : https obligatoire", file=sys.stderr)
        return 2

    corps = Path(fichier).read_bytes()
    try:
        entetes = entetes_signes(corps, os.environ.get("WEBHOOK_SECRET", "").strip())
    except ValueError as erreur:
        # binascii.Error est une ValueError : son message ne contient pas le secret
        print(f"Secret invalide : {erreur}", file=sys.stderr)
        return 2

    requete = urllib.request.Request(url, data=corps, headers=entetes, method="POST")
    try:
        with urllib.request.build_opener(SansRedirection).open(requete, timeout=15) as reponse:
            print(f"Envoye : {reponse.status}")
            return 0
    except urllib.error.HTTPError as erreur:
        print(f"Refuse par IntelliOps : {erreur.code}", file=sys.stderr)
    except OSError as erreur:
        print(f"Envoi impossible : {erreur}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
