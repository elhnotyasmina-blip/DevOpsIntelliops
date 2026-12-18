"""Tests de la projection des rapports Trivy."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from project_trivy_report import (
    count_findings,
    project_report,
)


def make_report():
    return {
        "SchemaVersion": 2,
        "ArtifactName": "registry.example/backend:latest",
        "ArtifactType": "container_image",
        "CreatedAt": "2026-12-18T22:00:00Z",
        "Metadata": {"ImageID": "sha256:example"},
        "Results": [
            {
                "Target": "backend (debian 13)",
                "Class": "os-pkgs",
                "Type": "debian",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": f"CVE-2099-{i:04d}",
                        "PkgName": f"package-{i}",
                        "InstalledVersion": "1.0",
                        "FixedVersion": "1.1",
                        "Severity": severity,
                        "Description": "Unused description",
                        "References": ["https://example.com"],
                    }
                    for i, severity in enumerate(
                        [
                            "UNKNOWN",
                            "LOW",
                            "MEDIUM",
                            "HIGH",
                            "CRITICAL",
                        ],
                        start=1,
                    )
                ],
            }
        ],
    }


class TestTrivyProjection(unittest.TestCase):

    def test_all_severities_preserved(self):
        report = make_report()
        projected = project_report(report)

        self.assertEqual(count_findings(projected), 5)

        self.assertEqual(
            [
                v["Severity"]
                for v in projected["Results"][0]["Vulnerabilities"]
            ],
            ["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"],
        )

    def test_useful_fields_and_order_preserved(self):
        report = make_report()
        projected = project_report(report)

        fields = (
            "VulnerabilityID",
            "PkgName",
            "InstalledVersion",
            "FixedVersion",
            "Severity",
        )

        original = report["Results"][0]["Vulnerabilities"]
        expected = [
            {key: vuln[key] for key in fields}
            for vuln in original
        ]

        self.assertEqual(
            projected["Results"][0]["Vulnerabilities"],
            expected,
        )

    def test_unused_fields_removed(self):
        projected = project_report(make_report())

        self.assertNotIn("Metadata", projected)

        vulnerability = (
            projected["Results"][0]["Vulnerabilities"][0]
        )

        self.assertNotIn("Description", vulnerability)
        self.assertNotIn("References", vulnerability)

    def test_original_not_modified(self):
        report = make_report()
        original = copy.deepcopy(report)

        project_report(report)

        self.assertEqual(report, original)

    def test_multiple_results_preserved(self):
        report = make_report()
        second = copy.deepcopy(report["Results"][0])
        second["Target"] = "composer.lock"
        report["Results"].append(second)

        projected = project_report(report)

        self.assertEqual(count_findings(projected), 10)
        self.assertEqual(
            projected["Results"][1]["Target"],
            "composer.lock",
        )

    def test_empty_report(self):
        report = make_report()
        report["Results"] = []

        self.assertEqual(
            count_findings(project_report(report)),
            0,
        )

    def test_null_vulnerabilities(self):
        report = make_report()
        report["Results"][0]["Vulnerabilities"] = None

        self.assertEqual(
            count_findings(project_report(report)),
            0,
        )

    def test_missing_fixed_version(self):
        report = make_report()
        del report["Results"][0]["Vulnerabilities"][0][
            "FixedVersion"
        ]

        projected = project_report(report)

        self.assertEqual(count_findings(projected), 5)
        self.assertNotIn(
            "FixedVersion",
            projected["Results"][0]["Vulnerabilities"][0],
        )

    def test_invalid_schema_rejected(self):
        report = make_report()
        report["SchemaVersion"] = 1

        with self.assertRaises(ValueError):
            project_report(report)

    def test_invalid_artifact_rejected(self):
        report = make_report()
        report["ArtifactType"] = "filesystem"

        with self.assertRaises(ValueError):
            project_report(report)

    def test_invalid_vulnerabilities_rejected(self):
        report = make_report()
        report["Results"][0]["Vulnerabilities"] = "invalid"

        with self.assertRaises(ValueError):
            project_report(report)

    def test_cli_rejects_oversized_projection(self):
        script = Path(__file__).with_name(
            "project_trivy_report.py"
        )

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.json"
            output = Path(directory) / "minimal.json"

            source.write_text(
                json.dumps(make_report()),
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    str(source),
                    str(output),
                    "--max-bytes",
                    "10",
                ],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            self.assertIn(
                "exceeds limit",
                result.stderr,
            )

    def test_cli_preserves_original_file(self):
        script = Path(__file__).with_name(
            "project_trivy_report.py"
        )

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.json"

            original = json.dumps(make_report())
            source.write_text(original, encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    str(source),
                    str(source),
                ],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                source.read_text(encoding="utf-8"),
                original,
            )


if __name__ == "__main__":
    unittest.main()
