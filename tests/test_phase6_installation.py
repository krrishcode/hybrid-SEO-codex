from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import install_manager  # noqa: E402
import runtime_limits  # noqa: E402


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    (source / "skills" / "seo").mkdir(parents=True)
    (source / "skills" / "seo" / "SKILL.md").write_text("# SEO\n", encoding="utf-8")
    (source / "skills" / "seo-page").mkdir(parents=True)
    (source / "skills" / "seo-page" / "SKILL.md").write_text("# Page\n", encoding="utf-8")
    (source / "agents").mkdir()
    (source / "agents" / "seo-page.toml").write_text('name = "seo-page"\n', encoding="utf-8")
    (source / "scripts").mkdir()
    (source / "scripts" / "probe.py").write_text('print("ok")\n', encoding="utf-8")
    (source / "requirements-core.txt").write_text("requests>=2\n", encoding="utf-8")
    return source


def test_transactional_install_verify_tamper_and_safe_uninstall(tmp_path: Path) -> None:
    source = _source(tmp_path)
    codex_root = tmp_path / "codex"
    sentinel = codex_root / "skills" / "user-skill" / "SKILL.md"
    sentinel.parent.mkdir(parents=True)
    sentinel.write_text("# Mine\n", encoding="utf-8")

    installed = install_manager.install(source, codex_root)
    assert installed["status"] == "installed"
    assert install_manager.verify(codex_root)["status"] == "PASS"
    assert (codex_root / "skills" / "seo" / "scripts" / "probe.py").is_file()

    owned = codex_root / "skills" / "seo-page" / "SKILL.md"
    owned.write_text("# Tampered\n", encoding="utf-8")
    verification = install_manager.verify(codex_root)
    assert verification["status"] == "FAIL"
    assert "skills/seo-page/SKILL.md" in verification["mismatched"]

    result = install_manager.uninstall(codex_root)
    assert result["status"] == "uninstalled"
    assert sentinel.read_text(encoding="utf-8") == "# Mine\n"
    assert not (codex_root / "skills" / "seo").exists()


def test_failed_or_cancelled_release_can_restore_preinstall_target(tmp_path: Path) -> None:
    source = _source(tmp_path)
    codex_root = tmp_path / "codex"
    old = codex_root / "skills" / "seo"
    old.mkdir(parents=True)
    (old / "legacy.txt").write_text("original\n", encoding="utf-8")

    installed = install_manager.install(source, codex_root)
    assert installed["backup"]
    rolled_back = install_manager.rollback(codex_root)
    assert rolled_back["status"] == "rolled-back"
    assert (old / "legacy.txt").read_text(encoding="utf-8") == "original\n"
    assert not (codex_root / ".codex-seo" / "install-manifest.json").exists()


def test_dry_run_and_symlink_rejection_are_non_mutating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    codex_root = tmp_path / "codex"
    result = install_manager.install(source, codex_root, dry_run=True)
    assert result["status"] == "dry-run"
    assert not codex_root.exists()

    link = source / "skills" / "seo" / "linked"
    link.write_text("simulated link", encoding="utf-8")
    original_is_symlink = Path.is_symlink
    monkeypatch.setattr(
        Path, "is_symlink",
        lambda path: path == link or original_is_symlink(path),
    )
    with pytest.raises(install_manager.InstallError, match="symbolic link"):
        install_manager.install(source, codex_root)


def test_performance_budgets_are_checked_in_and_enforced() -> None:
    budgets = runtime_limits.load_budgets()
    assert budgets["audit"]["default_max_pages"] == 200
    assert runtime_limits.bounded_int(
        500, section="audit", minimum_key=None, maximum_key="hard_max_pages"
    ) == 500
    with pytest.raises(runtime_limits.RuntimeLimitError):
        runtime_limits.bounded_int(
            501, section="audit", minimum_key=None, maximum_key="hard_max_pages"
        )


def test_install_manifest_contains_no_legacy_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    monkeypatch.setattr(install_manager, "_legacy_state", lambda: {
        "policy": "read-only-detection; credentials and caches are never copied",
        "detected_paths": [str(legacy)],
    })
    codex_root = tmp_path / "codex"
    install_manager.install(_source(tmp_path), codex_root)
    manifest = json.loads(
        (codex_root / ".codex-seo" / "install-manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["legacy_migration"]["detected_paths"] == [str(legacy)]
    assert "credential" not in json.dumps(manifest).lower().replace(
        "credentials and caches are never copied", ""
    )
