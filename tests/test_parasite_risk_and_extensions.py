"""Phase 3 parasite-risk analyzer tests (network-free)."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import parasite_risk  # noqa: E402


def _row(url: str, *, third=0, commerce=0, affiliate=0) -> dict:
    return {
        "url": url,
        "third_party_hits": third,
        "commerce_hits": commerce,
        "affiliate_link_hits": affiliate,
    }


def test_subfolder_extraction() -> None:
    assert parasite_risk._subfolder("https://news.example.com/reviews/x") == "/reviews/"
    assert parasite_risk._subfolder("https://news.example.com/") == "/"


def test_classify_flags_high_risk_review_section() -> None:
    rows = [
        _row("https://news.example.com/reviews/a", commerce=5, affiliate=12),
        _row("https://news.example.com/reviews/b", commerce=6, affiliate=14),
        _row("https://news.example.com/world/u"),
    ]
    report = parasite_risk._classify(rows)
    assert report["/reviews/"]["risk"] == "high"
    assert "commercial-intent-skew" in report["/reviews/"]["flags"]
    assert "affiliate-density" in report["/reviews/"]["flags"]
    assert report["/world/"]["risk"] == "low"


def test_classify_flags_high_on_third_party_authorship() -> None:
    report = parasite_risk._classify([
        _row("https://example.com/partner/a", third=2),
        _row("https://example.com/partner/b", third=3),
    ])
    assert report["/partner/"]["risk"] == "high"
    assert "third-party-authorship-density" in report["/partner/"]["flags"]


def test_classify_drift_detection() -> None:
    rows = [
        _row("https://example.com/news/a"),
        _row("https://example.com/news/b"),
        _row("https://example.com/about/x"),
        _row("https://example.com/contact/y"),
        _row("https://example.com/deals/p", commerce=1),
    ]
    report = parasite_risk._classify(rows)
    assert "commercial-intent-drift" in report["/deals/"]["flags"]
    assert report["/deals/"]["risk"] in ("medium", "high")


def test_audit_page_counts_pattern_hits() -> None:
    html = (
        "<p>Partner Content from Acme</p>"
        "<a href='https://amzn.to/3xyz?tag=aff123'>Buy Now</a>"
        "<a href='https://example.com/x?utm_source=affil'>compare prices</a>"
    )
    row = parasite_risk._audit_page("https://x.example/", html)
    assert row["third_party_hits"] >= 1
    assert row["commerce_hits"] >= 1
    assert row["affiliate_link_hits"] >= 1
