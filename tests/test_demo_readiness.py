import json
import os
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


import demo_readiness  # noqa: E402


def test_settings_check_is_sanitized(tmp_path: Path):
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps({
            "mcpServers": {
                "dataforseo": {
                    "command": "npx",
                    "args": ["-y", "dataforseo-mcp-server"],
                    "env": {
                        "DATAFORSEO_USERNAME": "user@example.com",
                        "DATAFORSEO_PASSWORD": "super-secret-password",
                        "FIELD_CONFIG_PATH": str(tmp_path / "field-config.json"),
                    },
                },
                "nanobanana-mcp": {
                    "command": "npx",
                    "args": ["-y", "@ycse/nanobanana-mcp@latest"],
                    "env": {
                        "GOOGLE_AI_API_KEY": "super-secret-gemini-key",
                    },
                },
            },
        }),
        encoding="utf-8",
    )
    settings_path.chmod(0o600)
    (tmp_path / "field-config.json").write_text("{}", encoding="utf-8")

    settings = demo_readiness.load_settings(settings_path)
    check = demo_readiness.settings_check(settings_path, settings)

    serialized = json.dumps(check)
    assert check["mode_ok"] is True
    assert check["servers"]["dataforseo"]["configured"] is True
    assert check["servers"]["nanobanana-mcp"]["configured"] is True
    assert "super-secret-password" not in serialized
    assert "super-secret-gemini-key" not in serialized


def test_windows_permission_status_does_not_treat_posix_mode_as_acl(tmp_path: Path):
    settings_path = tmp_path / "settings.json"
    settings_path.write_text("{}", encoding="utf-8")

    check = demo_readiness.settings_permission_status(settings_path, platform_name="nt")

    assert check["mode_ok"] is True
    assert check["permission_model"] == "windows-acl"
    assert check["permission_enforced"] is False
    assert "ACLs were not evaluated" in check["permission_note"]


def test_missing_windows_settings_file_is_not_ready(tmp_path: Path):
    check = demo_readiness.settings_permission_status(
        tmp_path / "missing.json",
        platform_name="nt",
    )

    assert check["mode_ok"] is False


def test_posix_permission_status_still_rejects_group_or_other_access(tmp_path: Path):
    if os.name == "nt":
        return
    settings_path = tmp_path / "settings.json"
    settings_path.write_text("{}", encoding="utf-8")
    settings_path.chmod(0o644)

    check = demo_readiness.settings_permission_status(settings_path, platform_name="posix")

    assert check["mode_ok"] is False
    assert check["permission_enforced"] is True


def test_build_report_without_live_checks(monkeypatch, tmp_path: Path):
    settings_path = tmp_path / "settings.json"
    field_config = tmp_path / "field-config.json"
    field_config.write_text("{}", encoding="utf-8")
    settings_path.write_text(
        json.dumps({
            "mcpServers": {
                "dataforseo": {
                    "command": "npx",
                    "args": ["-y", "dataforseo-mcp-server"],
                    "env": {
                        "DATAFORSEO_USERNAME": "user@example.com",
                        "DATAFORSEO_PASSWORD": "super-secret-password",
                        "FIELD_CONFIG_PATH": str(field_config),
                    },
                },
                "nanobanana-mcp": {
                    "command": "npx",
                    "args": ["-y", "@ycse/nanobanana-mcp@latest"],
                    "env": {
                        "GOOGLE_AI_API_KEY": "super-secret-gemini-key",
                    },
                },
            },
        }),
        encoding="utf-8",
    )
    settings_path.chmod(0o600)
    monkeypatch.setattr(demo_readiness, "codex_settings_path", lambda: settings_path)

    report = demo_readiness.build_report("https://example.com", check_npm=False)

    serialized = json.dumps(report)
    assert report["ready"] is True
    assert "super-secret-password" not in serialized
    assert "super-secret-gemini-key" not in serialized
