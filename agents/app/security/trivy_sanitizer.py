"""Validation, sélection et découpage des rapports Trivy."""

from typing import Any

from app.contracts.event import Severity


def require_text(value: Any, max_length: int) -> str:
    """Valide un champ textuel obligatoire."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > max_length
        or any(ord(char) < 32 for char in value)
    ):
        raise ValueError("Invalid Trivy text field")

    return value.strip()


def optional_text(value: Any, max_length: int) -> str | None:
    """Valide un champ textuel facultatif."""
    if value is None or value == "":
        return None

    return require_text(value, max_length)


def sanitize_trivy(
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Produit un document assaini par vulnérabilité."""

    if type(payload.get("SchemaVersion")) is not int:
        raise ValueError("Invalid Trivy schema version")

    if payload["SchemaVersion"] != 2:
        raise ValueError("Unsupported Trivy schema version")

    artifact_name = require_text(
        payload.get("ArtifactName"), 1024,
    )

    artifact_type = require_text(
        payload.get("ArtifactType"), 50,
    )

    if artifact_type != "container_image":
        raise ValueError("Unsupported Trivy artifact type")

    results = payload.get("Results")

    if results is None:
        results = []

    if not isinstance(results, list):
        raise ValueError("Invalid Trivy results")

    selected: list[dict[str, Any]] = []

    for result_index, result in enumerate(results):
        if not isinstance(result, dict):
            raise ValueError("Invalid Trivy result")

        target = require_text(result.get("Target"), 1024)

        result_class = optional_text(
            result.get("Class"), 100,
        )

        result_type = optional_text(
            result.get("Type"), 100,
        )

        vulnerabilities = result.get("Vulnerabilities")

        if vulnerabilities is None:
            continue

        if not isinstance(vulnerabilities, list):
            raise ValueError("Invalid Trivy vulnerabilities")

        for vulnerability_index, vulnerability in enumerate(
            vulnerabilities,
        ):
            if not isinstance(vulnerability, dict):
                raise ValueError("Invalid Trivy vulnerability")

            severity = vulnerability.get("Severity")

            if not isinstance(severity, str):
                raise ValueError("Invalid Trivy severity")

            severity = Severity(severity)

            selected.append({
                "artifact_name": artifact_name,
                "artifact_type": artifact_type,
                "target": target,
                "class": result_class,
                "type": result_type,
                "result_index": result_index,
                "vulnerability_index": vulnerability_index,
                "vulnerability_id": require_text(
                    vulnerability.get("VulnerabilityID"), 256,
                ),
                "package_name": require_text(
                    vulnerability.get("PkgName"), 512,
                ),
                "installed_version": require_text(
                    vulnerability.get("InstalledVersion"), 256,
                ),
                "fixed_version": optional_text(
                    vulnerability.get("FixedVersion"), 256,
                ),
                "severity": severity.value,
            })

    return selected
