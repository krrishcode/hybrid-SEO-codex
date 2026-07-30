from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

jsonschema = pytest.importorskip("jsonschema")
report_artifacts = pytest.importorskip("report_artifacts")
pytest.importorskip("reportlab")
pytest.importorskip("pypdf")

import seo_orchestrate  # noqa: E402


def _report() -> dict:
    fixture = json.loads(
        (ROOT / "tests" / "fixtures" / "phase4" / "multi-specialist-audit.json").read_text(
            encoding="utf-8"
        )
    )
    return seo_orchestrate.orchestrate(fixture)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_json_html_pdf_share_one_verified_model(tmp_path: Path) -> None:
    result = report_artifacts.generate(_report(), tmp_path / "artifacts")
    assert result["status"] == "PASS"
    assert result["verification"]["page_count"] >= 2
    assert report_artifacts.verify_artifacts(tmp_path / "artifacts")["status"] == "PASS"

    manifest = json.loads((tmp_path / "artifacts" / "artifact-manifest.json").read_text())
    schema = json.loads(
        (ROOT / "contracts" / "report-artifact-manifest.schema.json").read_text()
    )
    jsonschema.validate(manifest, schema)


def test_all_report_formats_are_deterministic(tmp_path: Path) -> None:
    report = _report()
    first = tmp_path / "first"
    second = tmp_path / "second"
    report_artifacts.generate(report, first)
    report_artifacts.generate(report, second)
    for name in ("report.json", "report.html", "report.pdf"):
        assert _sha(first / name) == _sha(second / name)


def test_parity_verifier_detects_mutation(tmp_path: Path) -> None:
    output = tmp_path / "artifacts"
    report_artifacts.generate(_report(), output)
    with (output / "report.html").open("a", encoding="utf-8") as stream:
        stream.write("tamper")
    result = report_artifacts.verify_artifacts(output)
    assert result["status"] == "FAIL"
    assert "hash mismatch: report.html" in result["errors"]


def test_report_finding_budget_is_explicit() -> None:
    report = _report()
    model = report_artifacts.build_model(report, max_findings=1)
    assert len(model["findings"]) == 1
    assert model["findings_truncated"] is (len(report["findings"]) > 1)
    with pytest.raises(report_artifacts.ReportArtifactError):
        report_artifacts.build_model(report, max_findings=501)
