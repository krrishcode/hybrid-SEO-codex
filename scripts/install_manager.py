#!/usr/bin/env python3
"""Transactional Codex SEO install, verification, rollback, and uninstall manager.

The manager deploys a local, already-reviewed source tree. Network acquisition and
Python dependency bootstrap stay in the platform shell installers. Every copied
file is recorded by SHA-256 and every replaced target is backed up first.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_DIR_NAME = ".codex-seo"
MANIFEST_NAME = "install-manifest.json"
SUPPLEMENTAL_DIRS = (
    "scripts", "schema", "pdf", "hooks", "extensions",
    "contracts", "planning", "data", "docs", ".codex-plugin",
)
SUPPLEMENTAL_FILES = ("CHANGELOG.md", "README.md", "upstream.lock.json")


class InstallError(RuntimeError):
    """Raised when a safe installation operation cannot be completed."""


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _safe_remove(path: Path, root: Path) -> None:
    if not _inside(path, root) or path.resolve() == root.resolve():
        raise InstallError(f"refusing to remove path outside install root: {path}")
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(raw_temp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _load_manifest(codex_root: Path) -> dict[str, Any] | None:
    path = codex_root / STATE_DIR_NAME / MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallError(f"invalid installation manifest: {exc}") from exc
    if not isinstance(value, dict):
        raise InstallError("installation manifest must be an object")
    return value


def _reject_symlinks(source: Path) -> None:
    for path in source.rglob("*"):
        if path.is_symlink():
            raise InstallError(f"source tree contains a symbolic link: {path.relative_to(source)}")


def _source_commit(source: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return value if result.returncode == 0 and len(value) == 40 else None


def _copy_source_to_stage(source: Path, stage: Path) -> list[str]:
    skills_source = source / "skills"
    agents_source = source / "agents"
    if not (skills_source / "seo" / "SKILL.md").is_file():
        raise InstallError("source is missing skills/seo/SKILL.md")
    if not agents_source.is_dir():
        raise InstallError("source is missing agents/")
    for selected in (skills_source, agents_source, *(source / name for name in SUPPLEMENTAL_DIRS)):
        if selected.exists():
            _reject_symlinks(selected)

    targets: list[str] = []
    staged_skills = stage / "skills"
    for skill_source in sorted(path for path in skills_source.iterdir() if path.is_dir()):
        relative = Path("skills") / skill_source.name
        shutil.copytree(skill_source, stage / relative, copy_function=shutil.copy2)
        targets.append(relative.as_posix())

    core = staged_skills / "seo"
    for name in SUPPLEMENTAL_DIRS:
        path = source / name
        if path.is_dir():
            shutil.copytree(path, core / name, copy_function=shutil.copy2)
    for requirement in sorted(source.glob("requirements*.txt")):
        shutil.copy2(requirement, core / requirement.name)
    for name in SUPPLEMENTAL_FILES:
        path = source / name
        if path.is_file():
            shutil.copy2(path, core / name)

    staged_agents = stage / "agents"
    staged_agents.mkdir(parents=True, exist_ok=True)
    for agent in sorted(agents_source.glob("seo-*.toml")):
        shutil.copy2(agent, staged_agents / agent.name)
        targets.append((Path("agents") / agent.name).as_posix())
    if not list(staged_agents.glob("seo-*.toml")):
        raise InstallError("source contains no Codex TOML agents")
    return sorted(set(targets))


def _legacy_state() -> dict[str, Any]:
    candidates = [
        Path.home() / ".config" / "claude-seo",
        Path.home() / ".cache" / "claude-seo",
        Path.home() / ".claude" / "skills" / "seo",
    ]
    return {
        "policy": "read-only-detection; credentials and caches are never copied",
        "detected_paths": [str(path) for path in candidates if path.exists()],
    }


def install(source: Path, codex_root: Path, *, dry_run: bool = False) -> dict[str, Any]:
    """Transactionally install a local source tree into one Codex root."""
    source = source.resolve()
    codex_root = codex_root.expanduser().resolve()
    if not source.is_dir():
        raise InstallError(f"source directory not found: {source}")
    previous = _load_manifest(codex_root)
    if dry_run:
        skills = sorted(path.name for path in (source / "skills").iterdir() if path.is_dir())
        agents = sorted(path.name for path in (source / "agents").glob("seo-*.toml"))
        return {
            "status": "dry-run", "source": str(source), "codex_root": str(codex_root),
            "skill_count": len(skills), "agent_count": len(agents),
            "would_backup_existing": previous is not None,
        }

    state_root = codex_root / STATE_DIR_NAME
    stage = state_root / "staging" / uuid.uuid4().hex
    backup: Path | None = None
    installed_targets: list[Path] = []
    moved_targets: list[tuple[Path, Path]] = []
    codex_root.mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=False)
    try:
        targets = _copy_source_to_stage(source, stage)
        if previous:
            targets = sorted(set(targets) | {str(item) for item in previous.get("targets", [])})
        existing = [codex_root / relative for relative in targets if (codex_root / relative).exists()]
        if existing:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup = state_root / "backups" / f"{stamp}-{uuid.uuid4().hex[:8]}"
            backup.mkdir(parents=True, exist_ok=False)
            for target in existing:
                if not _inside(target, codex_root):
                    raise InstallError(f"target escapes Codex root: {target}")
                relative = target.relative_to(codex_root)
                destination = backup / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, destination)
                moved_targets.append((target, destination))

        staged_target_set = {
            relative for relative in targets if (stage / relative).exists()
        }
        for relative in sorted(staged_target_set):
            staged = stage / relative
            target = codex_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged, target)
            installed_targets.append(target)

        hashes = {
            relative: _sha256(codex_root / relative)
            for relative in _file_hashes_for_targets(codex_root, staged_target_set)
        }
        digest = hashlib.sha256(
            json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        manifest = {
            "schema_version": "1.0",
            "product": "codex-seo",
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "source_commit": _source_commit(source),
            "codex_root": str(codex_root),
            "targets": sorted(staged_target_set),
            "backup_targets": [
                target.relative_to(codex_root).as_posix() for target, _ in moved_targets
            ],
            "files": hashes,
            "payload_sha256": digest,
            "backup": str(backup) if backup else None,
            "legacy_migration": _legacy_state(),
        }
        _atomic_json(state_root / MANIFEST_NAME, manifest)
        return {
            "status": "installed", "manifest": str(state_root / MANIFEST_NAME),
            "payload_sha256": digest, "file_count": len(hashes),
            "target_count": len(staged_target_set), "backup": str(backup) if backup else None,
        }
    except Exception:
        for target in reversed(installed_targets):
            if target.exists():
                _safe_remove(target, codex_root)
        for target, saved in reversed(moved_targets):
            if saved.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(saved, target)
        raise
    finally:
        if stage.exists():
            _safe_remove(stage, state_root)


def _file_hashes_for_targets(root: Path, targets: set[str]) -> dict[str, str]:
    files: dict[str, str] = {}
    for relative in sorted(targets):
        target = root / relative
        if target.is_file():
            files[relative] = ""
        elif target.is_dir():
            for path in sorted(target.rglob("*")):
                if path.is_file():
                    files[path.relative_to(root).as_posix()] = ""
    return files


def verify(codex_root: Path) -> dict[str, Any]:
    """Verify every manifest-owned artifact by SHA-256."""
    codex_root = codex_root.expanduser().resolve()
    manifest = _load_manifest(codex_root)
    if not manifest:
        raise InstallError("Codex SEO installation manifest not found")
    missing: list[str] = []
    mismatched: list[str] = []
    for relative, expected in sorted(manifest.get("files", {}).items()):
        path = codex_root / relative
        if not _inside(path, codex_root):
            raise InstallError(f"manifest path escapes Codex root: {relative}")
        if not path.is_file():
            missing.append(relative)
        elif _sha256(path) != expected:
            mismatched.append(relative)
    return {
        "status": "PASS" if not missing and not mismatched else "FAIL",
        "file_count": len(manifest.get("files", {})),
        "missing": missing, "mismatched": mismatched,
        "payload_sha256": manifest.get("payload_sha256"),
    }


def uninstall(codex_root: Path) -> dict[str, Any]:
    """Remove only manifest-owned top-level targets; preserve migration backups."""
    codex_root = codex_root.expanduser().resolve()
    manifest = _load_manifest(codex_root)
    if not manifest:
        raise InstallError("Codex SEO installation manifest not found")
    removed: list[str] = []
    for relative in sorted((str(item) for item in manifest.get("targets", [])), reverse=True):
        target = codex_root / relative
        if target.exists():
            _safe_remove(target, codex_root)
            removed.append(relative)
    manifest_path = codex_root / STATE_DIR_NAME / MANIFEST_NAME
    manifest_path.unlink()
    state_root = codex_root / STATE_DIR_NAME
    staging = state_root / "staging"
    if staging.exists():
        _safe_remove(staging, state_root)
    try:
        state_root.rmdir()
    except OSError:
        pass
    return {"status": "uninstalled", "removed": sorted(removed), "backup_preserved": manifest.get("backup")}


def rollback(codex_root: Path) -> dict[str, Any]:
    """Restore the exact pre-install targets from the latest manifest backup."""
    codex_root = codex_root.expanduser().resolve()
    manifest = _load_manifest(codex_root)
    if not manifest or not manifest.get("backup"):
        raise InstallError("no rollback backup is recorded")
    backup = Path(str(manifest["backup"])).resolve()
    state_root = codex_root / STATE_DIR_NAME
    if not _inside(backup, state_root) or not backup.is_dir():
        raise InstallError("rollback backup is missing or outside the state root")
    for relative in sorted((str(item) for item in manifest.get("targets", [])), reverse=True):
        target = codex_root / relative
        if target.exists():
            _safe_remove(target, codex_root)
    restored: list[str] = []
    for relative in sorted(str(item) for item in manifest.get("backup_targets", [])):
        saved = backup / relative
        if not saved.exists():
            continue
        target = codex_root / relative
        if not _inside(target, codex_root):
            raise InstallError(f"rollback target escapes Codex root: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(saved, target)
        restored.append(relative)
    (state_root / MANIFEST_NAME).unlink()
    _safe_remove(backup, state_root)
    return {"status": "rolled-back", "restored_targets": restored}


def _write_result(path: Path | None, result: dict[str, Any]) -> None:
    if path:
        _atomic_json(path.expanduser().resolve(), result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("install", "verify", "uninstall", "rollback"))
    parser.add_argument("--source", type=Path, help="local reviewed repository source")
    parser.add_argument("--codex-root", type=Path, default=Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "install":
            if not args.source:
                raise InstallError("install requires --source")
            result = install(args.source, args.codex_root, dry_run=args.dry_run)
        elif args.action == "verify":
            result = verify(args.codex_root)
        elif args.action == "uninstall":
            result = uninstall(args.codex_root)
        else:
            result = rollback(args.codex_root)
        _write_result(args.json_output, result)
        if args.json or not args.json_output:
            print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("status") not in {"FAIL", "error"} else 1
    except (InstallError, OSError) as exc:
        result = {"status": "error", "error": str(exc)}
        _write_result(args.json_output, result)
        print(json.dumps(result), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
