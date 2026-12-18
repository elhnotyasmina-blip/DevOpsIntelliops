#!/usr/bin/env python3
"""Prépare un rapport Trivy minimal pour IntelliOps."""

import argparse
import json
from pathlib import Path
from typing import Any

MAX_BODY_BYTES = 2 * 1024 * 1024

REPORT_FIELDS = (
    "SchemaVersion",
    "ArtifactName",
    "ArtifactType",
    "CreatedAt",
)

RESULT_FIELDS = (
    "Target",
    "Class",
    "Type",
)

VULNERABILITY_FIELDS = (
    "VulnerabilityID",
    "PkgName",
    "InstalledVersion",
    "FixedVersion",
    "Severity",
)


def select_fields(
    document: dict[str, Any],
    fields: tuple[str, ...],
) -> dict[str, Any]:
    """Conserve uniquement les champs sélectionnés."""
    return {
        key: document[key]
        for key in fields
        if key in document
    }


def project_report(
    report: dict[str, Any],
) -> dict[str, Any]:
    """Réduit le rapport sans filtrer les vulnérabilités."""

    if not isinstance(report, dict):
        raise ValueError("Invalid Trivy report")

    if (
        type(report.get("SchemaVersion")) is not int
        or report["SchemaVersion"] != 2
    ):
        raise ValueError("Unsupported Trivy schema version")

    if report.get("ArtifactType") != "container_image":
        raise ValueError("Unsupported Trivy artifact type")

    projected = select_fields(report, REPORT_FIELDS)

    results = report.get("Results")

    if results is None:
        results = []

    if not isinstance(results, list):
        raise ValueError("Invalid Trivy results")

    projected["Results"] = []

    for result in results:
        if not isinstance(result, dict):
            raise ValueError("Invalid Trivy result")

        item = select_fields(result, RESULT_FIELDS)

        vulnerabilities = result.get("Vulnerabilities")

        if vulnerabilities is None:
            vulnerabilities = []

        if not isinstance(vulnerabilities, list):
            raise ValueError("Invalid Trivy vulnerabilities")

        item["Vulnerabilities"] = []

        for vulnerability in vulnerabilities:
            if not isinstance(vulnerability, dict):
                raise ValueError("Invalid Trivy vulnerability")

            item["Vulnerabilities"].append(
                select_fields(
                    vulnerability,
                    VULNERABILITY_FIELDS,
                )
            )

        projected["Results"].append(item)

    return projected


def count_findings(report: dict[str, Any]) -> int:
    """Compte les détections présentes dans le rapport."""
    return sum(
        len(result.get("Vulnerabilities") or [])
        for result in report.get("Results") or []
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)

    parser.add_argument(
        "--max-bytes",
        type=int,
        default=MAX_BODY_BYTES,
    )

    args = parser.parse_args()

    if args.max_bytes <= 0:
        parser.error("max-bytes must be positive")

    if args.input.resolve() == args.output.resolve():
        parser.error("Input and output must be different")

    try:
        original = args.input.read_bytes()
        report = json.loads(original)

        projected = project_report(report)

        before = count_findings(report)
        after = count_findings(projected)

        if before != after:
            raise ValueError("Vulnerability count mismatch")

        body = json.dumps(
            projected,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")

        if len(body) > args.max_bytes:
            raise ValueError(
                f"Projected report exceeds limit: "
                f"{len(body)} > {args.max_bytes} bytes"
            )

        args.output.write_bytes(body)

    except (OSError, ValueError) as error:
        parser.exit(1, f"Projection failed: {error}\n")

    print(f"Findings preserved: {after}/{before}")
    print(f"Original bytes: {len(original)}")
    print(f"Projected bytes: {len(body)}")
    print(
        f"Reduction: "
        f"{100 * (1 - len(body) / len(original)):.2f}%"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
