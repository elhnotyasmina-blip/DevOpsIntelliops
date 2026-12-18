"""Fixtures communes aux tests des agents."""

from pathlib import Path

import pytest

from app.config import settings
from tests.webhook_helpers import secret_de


@pytest.fixture
def gitlab_secret_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Configure un secret GitLab fictif et isolé."""
    (tmp_path / "gitlab").write_text(
        secret_de(),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        settings,
        "webhook_secrets_dir",
        str(tmp_path),
    )

    return tmp_path
