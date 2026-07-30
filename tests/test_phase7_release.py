from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_integrity  # noqa: E402
import upstream_lag  # noqa: E402


def test_release_hashes_are_cross_platform_and_binary_exact(tmp_path: Path) -> None:
    lf = tmp_path / "lf.txt"
    crlf = tmp_path / "crlf.txt"
    mixed = tmp_path / "mixed.txt"
    binary = tmp_path / "payload.bin"
    lf.write_bytes(b"alpha\nbeta\n")
    crlf.write_bytes(b"alpha\r\nbeta\r\n")
    mixed.write_bytes(b"alpha\r\nbeta\rbeta\n")
    binary.write_bytes(b"\x00alpha\r\n")

    expected_text = hashlib.sha256(b"alpha\nbeta\n").hexdigest()
    assert release_integrity.canonical_file_record(lf, "lf.txt")["sha256"] == expected_text
    assert release_integrity.canonical_file_record(crlf, "crlf.txt")["sha256"] == expected_text
    assert release_integrity.canonical_file_bytes(mixed) == b"alpha\nbeta\nbeta\n"
    assert release_integrity.canonical_file_bytes(binary) == b"\x00alpha\r\n"


def test_locked_upstreams_are_current_in_offline_refs() -> None:
    result = upstream_lag.inspect(refresh=False)
    assert result["status"] == "current", result["errors"]
    assert result["automatic_merge"] is False
    assert all(
        record["latest_commit"] == record["locked_commit"]
        for record in result["repositories"].values()
    )


def test_release_manifest_build_and_signature_are_deterministic(tmp_path: Path) -> None:
    private = tmp_path / "private.pem"
    public = tmp_path / "public.pem"
    release_integrity.generate_keypair(private, public)
    first = release_integrity.build(
        release_id="phase7-test", created_on="2026-07-31", public_key=public
    )
    second = release_integrity.build(
        release_id="phase7-test", created_on="2026-07-31", public_key=public
    )
    assert first == second
    signed_first = release_integrity.sign(first, private)
    signed_second = release_integrity.sign(second, private)
    assert signed_first == signed_second
    path = tmp_path / "release.json"
    path.write_text(json.dumps(signed_first), encoding="utf-8")
    assert release_integrity.verify(path, trusted_public_key=public)["status"] == "PASS"


def test_release_signature_tampering_fails(tmp_path: Path) -> None:
    private = tmp_path / "private.pem"
    public = tmp_path / "public.pem"
    release_integrity.generate_keypair(private, public)
    manifest = release_integrity.sign(
        release_integrity.build(
            release_id="phase7-tamper", created_on="2026-07-31", public_key=public
        ),
        private,
    )
    manifest["release_id"] = "tampered"
    path = tmp_path / "release.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    result = release_integrity.verify(path, trusted_public_key=public)
    assert result["status"] == "FAIL"
    assert any("payload SHA-256" in error for error in result["errors"])
    assert any("signature verification" in error for error in result["errors"])


def test_release_paths_reject_parent_traversal(tmp_path: Path) -> None:
    private = tmp_path / "private.pem"
    public = tmp_path / "public.pem"
    release_integrity.generate_keypair(private, public)
    manifest = release_integrity.sign(
        release_integrity.build(
            release_id="phase7-path", created_on="2026-07-31", public_key=public
        ),
        private,
    )
    manifest["files"].append({"path": "../escape", "sha256": "0" * 64, "bytes": 1})
    unsigned = {**manifest, "signing": {**manifest["signing"], "signature": ""}}
    digest_material = {key: value for key, value in unsigned.items() if key != "payload_sha256"}
    manifest["payload_sha256"] = __import__("hashlib").sha256(
        release_integrity.canonical_json(digest_material).encode()
    ).hexdigest()
    manifest = release_integrity.sign(manifest, private)
    path = tmp_path / "release.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    result = release_integrity.verify(path, trusted_public_key=public)
    assert result["status"] == "FAIL"
    assert any("unsafe manifest path" in error for error in result["errors"])
