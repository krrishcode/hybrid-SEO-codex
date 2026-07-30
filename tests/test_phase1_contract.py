from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_phase1  # noqa: E402


def test_phase1_verifier_passes() -> None:
    result = verify_phase1.verify()
    assert result["status"] == "PASS", result["errors"]


def test_phase1_uses_locked_claude_commit() -> None:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "planning" / "phase1-manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"]["commit"] == lock["repositories"]["claude"]["commit"]


def test_phase1_records_clean_historical_phase2_boundary() -> None:
    manifest = json.loads((ROOT / "planning" / "phase1-manifest.json").read_text(encoding="utf-8"))
    assert manifest["phase2_entry_gate"]["phase2_features_present"] is False
    assert (ROOT / "contracts").is_dir()
    assert not (ROOT / "knowledge").exists()
    assert not (ROOT / "providers").exists()


def test_fetch_cli_preserves_json_and_adds_render_mode() -> None:
    text = (ROOT / "scripts" / "fetch_page.py").read_text(encoding="utf-8")
    assert '"--json"' in text
    assert '"--render"' in text
    assert 'default="never"' in text


def test_google_report_help_does_not_require_native_pdf_runtime() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "google_report.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--format" in result.stdout


def test_ci_runner_checks_are_shell_neutral() -> None:
    workflow = (ROOT / ".github" / "workflows" / "runners-ci.yml").read_text(encoding="utf-8")
    assert "python - <<" not in workflow
    assert "python scripts/verify_runners.py --check compile" in workflow
    assert "python scripts/verify_runners.py --check help" in workflow


def test_repository_contains_no_pytest_skip_markers() -> None:
    test_text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests").glob("test_*.py"))
    )
    assert "pytest.mark." + "skip" not in test_text
    assert "pytest." + "skip(" not in test_text
