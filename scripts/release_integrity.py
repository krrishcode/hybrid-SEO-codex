#!/usr/bin/env python3
"""Build and verify reproducible, Ed25519-signed Phase-7 release manifests."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "planning" / "release-manifest.json"
DEFAULT_PUBLIC_KEY = ROOT / "planning" / "release-public-key.pem"
EXCLUDED = {
    "planning/release-manifest.json",
}
EXCLUDED_PREFIXES = (".git/", ".pytest_cache/", ".seo-cache/", "output/", "tmp/", "__pycache__/")


class ReleaseIntegrityError(ValueError):
    """Raised when release material is unsafe or inconsistent."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_file_bytes(path: Path) -> bytes:
    """Return cross-platform release bytes while preserving binary files exactly."""
    content = path.read_bytes()
    if b"\x00" in content:
        return content
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return content
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def canonical_file_record(path: Path, relative: str) -> dict[str, Any]:
    content = canonical_file_bytes(path)
    return {
        "path": relative,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }


def _release_paths(root: Path = ROOT) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ReleaseIntegrityError(f"git file inventory failed: {result.stderr.strip()}")
    paths = []
    for raw in result.stdout.splitlines():
        relative = PurePosixPath(raw).as_posix()
        if relative in EXCLUDED or any(relative.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
            continue
        path = root / relative
        if path.is_file() and not path.is_symlink():
            paths.append(relative)
    return sorted(set(paths))


def _benchmark_summary() -> dict[str, Any]:
    import benchmark_suite

    result = benchmark_suite.run()
    if result["status"] != "PASS":
        raise ReleaseIntegrityError("benchmark suite does not pass")
    return {
        "suite_id": result["suite_id"],
        "status": result["status"],
        "metrics_sha256": hashlib.sha256(canonical_json(result["metrics"]).encode("utf-8")).hexdigest(),
    }


def _public_key_raw(path: Path) -> bytes:
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ReleaseIntegrityError("release public key is not Ed25519")
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def build(
    *,
    release_id: str,
    created_on: str,
    root: Path = ROOT,
    public_key: Path = DEFAULT_PUBLIC_KEY,
) -> dict[str, Any]:
    if not public_key.is_file():
        raise ReleaseIntegrityError(f"public key not found: {public_key}")
    locked = json.loads((root / "upstream.lock.json").read_text(encoding="utf-8"))
    files = [
        canonical_file_record(root / relative, relative)
        for relative in _release_paths(root)
    ]
    core = {
        "schema_version": "1.1",
        "release_id": release_id,
        "created_on": created_on,
        "file_hash_mode": "sha256-canonical-text-lf-v1",
        "locked_inputs": {
            name: {
                "url": item["url"],
                "commit": item["commit"],
                "version": item["version"],
            }
            for name, item in sorted(locked["repositories"].items())
        },
        "benchmark": _benchmark_summary(),
        "files": files,
        "signing": {
            "algorithm": "Ed25519",
            "public_key": base64.b64encode(_public_key_raw(public_key)).decode("ascii"),
            "signature": "",
        },
    }
    digest_material = {**core, "signing": {**core["signing"], "signature": ""}}
    core["payload_sha256"] = hashlib.sha256(canonical_json(digest_material).encode("utf-8")).hexdigest()
    return core


def generate_keypair(private_path: Path, public_path: Path) -> None:
    private = Ed25519PrivateKey.generate()
    private_bytes = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_bytes = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, private_bytes)
    finally:
        os.close(fd)
    public_path.write_bytes(public_bytes)


def sign(manifest: dict[str, Any], private_path: Path) -> dict[str, Any]:
    private = serialization.load_pem_private_key(private_path.read_bytes(), password=None)
    if not isinstance(private, Ed25519PrivateKey):
        raise ReleaseIntegrityError("release private key is not Ed25519")
    expected_public = base64.b64decode(manifest["signing"]["public_key"], validate=True)
    actual_public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    if actual_public != expected_public:
        raise ReleaseIntegrityError("private key does not match manifest public key")
    unsigned = {**manifest, "signing": {**manifest["signing"], "signature": ""}}
    signature = private.sign(canonical_json(unsigned).encode("utf-8"))
    return {
        **manifest,
        "signing": {**manifest["signing"], "signature": base64.b64encode(signature).decode("ascii")},
    }


def verify(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    root: Path = ROOT,
    trusted_public_key: Path | None = DEFAULT_PUBLIC_KEY,
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    unsigned = {**manifest, "signing": {**manifest["signing"], "signature": ""}}
    digest_material = {key: value for key, value in unsigned.items() if key != "payload_sha256"}
    expected_digest = hashlib.sha256(canonical_json(digest_material).encode("utf-8")).hexdigest()
    errors: list[str] = []
    if manifest.get("payload_sha256") != expected_digest:
        errors.append("payload SHA-256 mismatch")
    try:
        embedded_public = base64.b64decode(manifest["signing"]["public_key"], validate=True)
        if trusted_public_key is not None and embedded_public != _public_key_raw(trusted_public_key):
            errors.append("embedded signing key does not match trusted release public key")
        public = Ed25519PublicKey.from_public_bytes(embedded_public)
        public.verify(
            base64.b64decode(manifest["signing"]["signature"], validate=True),
            canonical_json(unsigned).encode("utf-8"),
        )
    except Exception as exc:
        errors.append(f"signature verification failed: {exc}")
    missing: list[str] = []
    mismatched: list[str] = []
    for record in manifest.get("files", []):
        relative = str(record.get("path", ""))
        parts = PurePosixPath(relative).parts
        if not relative or ".." in parts or PurePosixPath(relative).is_absolute():
            errors.append(f"unsafe manifest path: {relative}")
            continue
        path = (root / relative).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError:
            errors.append(f"manifest path escapes root: {relative}")
            continue
        if not path.is_file():
            missing.append(relative)
        else:
            actual = canonical_file_record(path, relative)
            if (
                actual["sha256"] != record.get("sha256")
                or actual["bytes"] != record.get("bytes")
            ):
                mismatched.append(relative)
    if missing:
        errors.append(f"missing release files: {missing}")
    if mismatched:
        errors.append(f"release file mismatches: {mismatched}")
    manifest_paths = {
        str(record.get("path", "")) for record in manifest.get("files", [])
        if isinstance(record, dict)
    }
    current_paths = set(_release_paths(root))
    if manifest_paths != current_paths:
        errors.append(
            "release inventory is incomplete or contains extras: "
            f"missing={sorted(current_paths - manifest_paths)}, "
            f"extra={sorted(manifest_paths - current_paths)}"
        )
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "release_id": manifest.get("release_id"),
        "file_count": len(manifest.get("files", [])),
        "payload_sha256": manifest.get("payload_sha256"),
        "signature_algorithm": manifest.get("signing", {}).get("algorithm"),
    }


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(raw)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    keys = sub.add_parser("keygen")
    keys.add_argument("--private-key", type=Path, required=True)
    keys.add_argument("--public-key", type=Path, default=DEFAULT_PUBLIC_KEY)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--release-id", required=True)
    build_parser.add_argument("--created-on", required=True)
    build_parser.add_argument("--public-key", type=Path, default=DEFAULT_PUBLIC_KEY)
    build_parser.add_argument("--private-key", type=Path, required=True)
    build_parser.add_argument("--output", type=Path, default=DEFAULT_MANIFEST)
    verify_parser = sub.add_parser("verify")
    verify_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    for item in (keys, build_parser, verify_parser):
        item.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "keygen":
            generate_keypair(args.private_key, args.public_key)
            result = {"status": "PASS", "private_key": str(args.private_key), "public_key": str(args.public_key)}
        elif args.action == "build":
            result_manifest = sign(
                build(
                    release_id=args.release_id,
                    created_on=args.created_on,
                    public_key=args.public_key,
                ),
                args.private_key,
            )
            _atomic_json(args.output, result_manifest)
            result = verify(args.output)
        else:
            result = verify(args.manifest)
    except (OSError, json.JSONDecodeError, ReleaseIntegrityError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else result["status"])
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
