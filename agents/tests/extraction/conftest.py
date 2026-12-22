"""Les tests de collecte portent sur la normalisation : expéditeur supposé vérifié.

La vérification elle-même est testée dans tests/security/.
"""

from collections.abc import Iterator

import pytest

from app.api.ingest import verifier_gitlab
from app.main import app


@pytest.fixture(autouse=True)
def expediteur_verifie() -> Iterator[None]:
    app.dependency_overrides[verifier_gitlab] = lambda: None
    yield
    app.dependency_overrides.pop(verifier_gitlab, None)
