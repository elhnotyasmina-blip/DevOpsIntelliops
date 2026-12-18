"""Normalisation des vulnérabilités issues de Trivy."""

from hashlib import sha256
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.agents.extraction.adapters.base import (
    CollectionContext,
    EventAdapter,
)
from app.contracts.event import (
    Environment,
    Event,
    EventType,
    Flag,
    Severity,
    Source,
    SourceStatus,
)
from app.contracts.validation import valider_evenement
from app.security.trivy_sanitizer import require_text


class TrivyAdapter(EventAdapter):
    """Transforme une vulnérabilité assainie en événement."""

    @property
    def source(self) -> Source:
        return Source.TRIVY

    @staticmethod
    def _extract_component(image: str) -> str:
        repository = image.split("@", 1)[0]
        name = repository.rsplit("/", 1)[-1]
        name = name.split(":", 1)[0]

        if not name.strip():
            raise ValueError("Invalid Trivy image name")

        if len(name) > 100:
            suffix = sha256(name.encode()).hexdigest()[:16]
            name = f"{name[:83]}-{suffix}"

        return name

    def normalize(
        self,
        payload: dict[str, Any],
        context: CollectionContext,
    ) -> list[Event]:
        delivery_key = require_text(
            payload.get("delivery_key"), 256,
        )

        image = require_text(
            payload.get("artifact_name"), 1024,
        )

        vulnerability_id = require_text(
            payload.get("vulnerability_id"), 256,
        )

        package_name = require_text(
            payload.get("package_name"), 512,
        )

        installed_version = require_text(
            payload.get("installed_version"), 256,
        )

        severity = Severity(require_text(payload.get("severity"), 20))

        component = self._extract_component(image)

        identity = sha256(delivery_key.encode()).hexdigest()
        origin_id = f"trivy:{identity}"

        flags = [Flag.TIMESTAMP_ESTIMATED]

        if context.secret_redacted:
            flags.append(Flag.SECRET_REDACTED)

        details = {
            "cve_id": vulnerability_id,
            "package_name": package_name,
            "installed_version": installed_version,
            "fixed_version": payload.get("fixed_version"),
            "image": image,
            "target": payload.get("target"),
            "class": payload.get("class"),
            "type": payload.get("type"),
        }

        return [
            valider_evenement({
                "schema_version": "1.0",
                "id": uuid5(
                    NAMESPACE_URL,
                    f"intelliops:{origin_id}",
                ),
                "origin_id": origin_id,
                "timestamp": context.collected_at,
                "collected_at": context.collected_at,
                "source": self.source,
                "component": component,
                "environment": Environment.UNKNOWN,
                "event_type": EventType.VULNERABILITY,
                "severity": severity,
                "message": (
                    f"{vulnerability_id} detected "
                    f"in package {package_name}"
                ),
                "payload": details,
                "log_level": None,
                "source_status": SourceStatus.NEW,
                "flags": flags,
                "raw_ref": context.raw_ref,
                "trace_id": context.trace_id,
            })
        ]
