"""Tests de validation et de découpage Trivy."""

from typing import Any

import pytest

from app.security.trivy_sanitizer import sanitize_trivy


@pytest.fixture
def report() -> dict[str, Any]:
    return {
        "SchemaVersion": 2,
        "ArtifactName": "shop-api:1.4.0",
        "ArtifactType": "container_image",
        "Results": [
            {
                "Target": "debian",
                "Class": "os-pkgs",
                "Type": "debian",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-2099-0001",
                        "PkgName": "example",
                        "InstalledVersion": "1.0",
                        "FixedVersion": "1.1",
                        "Severity": "CRITICAL",
                        "Description": "Unnecessary content",
                    },
                ],
            },
        ],
    }


def test_single_vulnerability(report):
    items = sanitize_trivy(report)

    assert len(items) == 1
    assert items[0]["vulnerability_id"] == "CVE-2099-0001"
    assert items[0]["severity"] == "CRITICAL"
    assert items[0]["fixed_version"] == "1.1"


def test_multiple_vulnerabilities(report):
    vulnerabilities = report["Results"][0]["Vulnerabilities"]

    vulnerabilities.append({
        **vulnerabilities[0],
        "VulnerabilityID": "CVE-2099-0002",
        "Severity": "HIGH",
    })

    items = sanitize_trivy(report)

    assert len(items) == 2
    assert items[0]["vulnerability_index"] == 0
    assert items[1]["vulnerability_index"] == 1


def test_multiple_results(report):
    report["Results"].append(report["Results"][0])

    items = sanitize_trivy(report)

    assert len(items) == 2
    assert items[0]["result_index"] == 0
    assert items[1]["result_index"] == 1


def test_empty_report(report):
    report["Results"] = []

    assert sanitize_trivy(report) == []


def test_null_results(report):
    report["Results"] = None

    assert sanitize_trivy(report) == []


def test_no_vulnerabilities(report):
    report["Results"][0]["Vulnerabilities"] = None

    assert sanitize_trivy(report) == []


def test_no_fixed_version(report):
    vulnerability = report["Results"][0]["Vulnerabilities"][0]
    vulnerability.pop("FixedVersion")

    assert sanitize_trivy(report)[0]["fixed_version"] is None


def test_allowlist(report):
    item = sanitize_trivy(report)[0]

    assert "Description" not in item
    assert "kev" not in item


@pytest.mark.parametrize("version", [1, 3, True, "2", None])
def test_invalid_schema(report, version):
    report["SchemaVersion"] = version

    with pytest.raises(ValueError):
        sanitize_trivy(report)


@pytest.mark.parametrize("severity", ["INVALID", None, 5])
def test_invalid_severity(report, severity):
    report["Results"][0]["Vulnerabilities"][0]["Severity"] = severity

    with pytest.raises(ValueError):
        sanitize_trivy(report)


@pytest.mark.parametrize(
    "field",
    ["VulnerabilityID", "PkgName", "InstalledVersion"],
)
def test_missing_required_field(report, field):
    report["Results"][0]["Vulnerabilities"][0].pop(field)

    with pytest.raises(ValueError):
        sanitize_trivy(report)


def test_invalid_results(report):
    report["Results"] = {}

    with pytest.raises(ValueError):
        sanitize_trivy(report)


def test_invalid_vulnerabilities(report):
    report["Results"][0]["Vulnerabilities"] = {}

    with pytest.raises(ValueError):
        sanitize_trivy(report)


def test_invalid_artifact_type(report):
    report["ArtifactType"] = "unsupported"

    with pytest.raises(ValueError):
        sanitize_trivy(report)


def test_control_character(report):
    report["ArtifactName"] = "image\x00invalid"

    with pytest.raises(ValueError):
        sanitize_trivy(report)
