from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bing_webmaster  # noqa: E402
import backlinks_auth  # noqa: E402
import commoncrawl_graph  # noqa: E402
import provider_extension  # noqa: E402
import unlighthouse_run  # noqa: E402


def test_optional_installer_dry_run_never_handles_credentials(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setenv("AHREFS_API_TOKEN", "installer-must-not-read-this-secret")
    result = provider_extension.apply("install", "ahrefs", dry_run=True)
    artifact = json.dumps(result, sort_keys=True)
    assert result["credential_values_written"] is False
    assert "AHREFS_API_TOKEN" in artifact
    assert "installer-must-not-read-this-secret" not in artifact
    assert not (tmp_path / "codex").exists()


def test_bing_request_exception_cannot_leak_query_api_key(monkeypatch) -> None:
    secret = "bing-super-secret"

    def fail(*args, **kwargs):
        raise requests.exceptions.ConnectionError(f"failed URL apikey={secret}")

    monkeypatch.setattr(bing_webmaster.requests, "get", fail)
    result = bing_webmaster._bing_request("GetLinkDetails", secret, {"siteUrl": "https://example.com/"})
    assert result["status"] == "error"
    assert secret not in json.dumps(result)
    assert "ConnectionError" in result["error"]


def test_bing_oauth_counts_as_configured_backlink_tier(monkeypatch) -> None:
    monkeypatch.setattr(
        backlinks_auth,
        "load_config",
        lambda: {"moz_api_key": "moz-secret", "bing_api_key": None, "bing_access_token": "oauth-secret"},
    )
    assert backlinks_auth.detect_tier()["tier"] == 2


def test_commoncrawl_discovers_current_release_from_official_index(monkeypatch) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return [{"id": "cc-main-2026-may-jun-jul"}]

    monkeypatch.setattr(commoncrawl_graph.requests, "get", lambda *args, **kwargs: Response())
    assert commoncrawl_graph._get_latest_release() == "cc-main-2026-may-jun-jul"


def test_unlighthouse_is_pinned_bounded_and_redacts_query_secrets(monkeypatch, tmp_path: Path) -> None:
    secret = "site-query-secret"
    target = f"https://example.com/?token={secret}&page=home"
    monkeypatch.setattr(unlighthouse_run, "validate_url_strict", lambda value: (value, []))
    monkeypatch.setattr(unlighthouse_run, "_check_node", lambda: None)
    monkeypatch.setattr(unlighthouse_run.shutil, "which", lambda name: name)
    completed = subprocess.CompletedProcess(
        args=[], returncode=0,
        stdout=f"audited {target}", stderr=f"token={secret}",
    )
    monkeypatch.setattr(unlighthouse_run.subprocess, "run", lambda *args, **kwargs: completed)
    result = unlighthouse_run.run(target, output_dir=str(tmp_path), max_routes=25, timeout=60)
    artifact = json.dumps(result, sort_keys=True)
    assert result["ok"] is True
    assert result["package"] == "unlighthouse@0.18.0"
    assert result["measurement_type"] == "lab"
    assert result["max_routes"] == 25
    assert secret not in artifact
    assert "[REDACTED]" in artifact
    assert unlighthouse_run.run(target, max_routes=0)["ok"] is False
    assert unlighthouse_run.run(target, timeout=10)["ok"] is False
