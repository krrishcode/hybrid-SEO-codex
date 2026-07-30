#!/usr/bin/env python3
"""Generate deterministic JSON, HTML, and paginated PDF from one audit model.

Usage:
    python scripts/report_artifacts.py audit-report.json --output-dir output/reports/audit --json
    python scripts/report_artifacts.py --verify-only output/reports/audit --json
"""

from __future__ import annotations

import argparse
import hashlib
from html import escape, unescape
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.platypus import (
        BaseDocTemplate, Frame, HRFlowable, KeepTogether, PageTemplate,
        Paragraph, PageBreak, Spacer, Table, TableStyle,
    )
except ImportError as exc:  # pragma: no cover - exercised by environment verifier
    REPORTLAB_IMPORT_ERROR: Exception | None = exc
else:
    REPORTLAB_IMPORT_ERROR = None

try:
    from pypdf import PdfReader
except ImportError as exc:  # pragma: no cover - exercised by environment verifier
    PYPDF_IMPORT_ERROR: Exception | None = exc
    PdfReader = None
else:
    PYPDF_IMPORT_ERROR = None

SCHEMA_VERSION = "1.0"
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEVERITY_COLORS = {
    "critical": "#b91c1c", "high": "#c2410c", "medium": "#a16207",
    "low": "#0369a1", "info": "#475569",
}


class ReportArtifactError(ValueError):
    """Raised when report input or generated artifacts violate parity."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def sha256_value(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(raw)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _clean_text(value: Any, fallback: str = "") -> str:
    text = str(value if value is not None else fallback).strip()
    return re.sub(r"\s+", " ", text)


def build_model(report: dict[str, Any], *, max_findings: int = 100) -> dict[str, Any]:
    """Build the single rendering model shared by all three formats."""
    if not isinstance(report, dict):
        raise ReportArtifactError("audit report must be an object")
    report_id = _clean_text(report.get("report_id"))
    target = report.get("target")
    health = report.get("health")
    if not report_id or not isinstance(target, dict) or not isinstance(health, dict):
        raise ReportArtifactError("audit report requires report_id, target, and health")
    if not 1 <= max_findings <= 500:
        raise ReportArtifactError("max_findings must be between 1 and 500")

    findings = []
    for raw in report.get("findings", []):
        if not isinstance(raw, dict):
            continue
        confidence = raw.get("confidence", {}) if isinstance(raw.get("confidence"), dict) else {}
        findings.append({
            "finding_id": _clean_text(raw.get("finding_id")),
            "title": _clean_text(raw.get("title"), "Untitled finding"),
            "description": _clean_text(raw.get("description"), "No description supplied."),
            "severity": _clean_text(raw.get("severity"), "info").lower(),
            "category": _clean_text(raw.get("category"), "uncategorized").lower(),
            "status": _clean_text(raw.get("status"), "unknown").lower(),
            "confidence": confidence.get("score"),
            "evidence_count": len(raw.get("evidence_ids", [])) if isinstance(raw.get("evidence_ids"), list) else 0,
        })
    findings.sort(key=lambda item: (SEVERITY_ORDER.get(item["severity"], 9), item["category"], item["title"], item["finding_id"]))
    truncated = len(findings) > max_findings
    findings = findings[:max_findings]

    categories = []
    for raw in health.get("categories", []):
        if isinstance(raw, dict):
            categories.append({
                "category": _clean_text(raw.get("category"), "unknown"),
                "state": _clean_text(raw.get("state"), "unknown"),
                "score": raw.get("score"),
                "weight": raw.get("weight"),
            })
    categories.sort(key=lambda item: item["category"])

    coverage = []
    for raw in report.get("provider_coverage", []):
        if isinstance(raw, dict):
            coverage.append({
                "provider": _clean_text(raw.get("provider"), "unknown"),
                "state": _clean_text(raw.get("state"), "not_measured"),
                "observed_states": sorted(_clean_text(item) for item in raw.get("observed_states", [])),
            })
    coverage.sort(key=lambda item: item["provider"])

    contradictions = []
    for raw in report.get("contradictions", []):
        if isinstance(raw, dict):
            contradictions.append({
                "contradiction_id": _clean_text(raw.get("contradiction_id")),
                "subject": _clean_text(raw.get("subject"), "unknown"),
                "predicate": _clean_text(raw.get("predicate"), "unknown"),
                "status": _clean_text(raw.get("status"), "unresolved"),
            })
    contradictions.sort(key=lambda item: item["contradiction_id"])

    score = health.get("health_score")
    model = {
        "schema_version": SCHEMA_VERSION,
        "report_id": report_id,
        "target": {
            "url": _clean_text(target.get("url")),
            "domain": _clean_text(target.get("domain")),
        },
        "health": {
            "score": score,
            "status": _clean_text(health.get("status"), "unknown"),
            "measurement_coverage": health.get("measurement_coverage"),
            "missing_is_zero": bool(health.get("missing_is_zero", False)),
            "categories": categories,
        },
        "provider_coverage": coverage,
        "findings": findings,
        "finding_count_total": len(report.get("findings", [])),
        "findings_truncated": truncated,
        "contradictions": contradictions,
        "limitations": sorted(_clean_text(item) for item in report.get("limitations", []) if _clean_text(item)),
    }
    model["model_sha256"] = sha256_value(model)
    return model


def render_html(model: dict[str, Any]) -> str:
    """Render a self-contained, print-safe HTML representation."""
    score = model["health"]["score"]
    score_text = "Not measured" if score is None else f"{float(score):.2f}/100"
    category_rows = "".join(
        f"<tr><td>{escape(item['category'].replace('_', ' ').title())}</td><td>{escape(item['state'])}</td>"
        f"<td>{'Not measured' if item['score'] is None else escape(str(item['score']))}</td><td>{escape(str(item['weight']))}</td></tr>"
        for item in model["health"]["categories"]
    )
    provider_rows = "".join(
        f"<tr><td>{escape(item['provider'])}</td><td>{escape(item['state'])}</td><td>{escape(', '.join(item['observed_states']))}</td></tr>"
        for item in model["provider_coverage"]
    ) or "<tr><td colspan='3'>No provider coverage records.</td></tr>"
    finding_cards = "".join(
        "<article class='finding'>"
        f"<div class='finding-head'><span class='severity {escape(item['severity'])}'>{escape(item['severity'].upper())}</span>"
        f"<span>{escape(item['category'].replace('_', ' ').title())}</span><span>{escape(item['status'])}</span></div>"
        f"<h3>{escape(item['title'])}</h3><p>{escape(item['description'])}</p>"
        f"<p class='meta'>Confidence: {escape(str(item['confidence']))} | Evidence: {item['evidence_count']} | ID: {escape(item['finding_id'])}</p>"
        "</article>"
        for item in model["findings"]
    ) or "<p>No reportable findings.</p>"
    contradiction_items = "".join(
        f"<li>{escape(item['subject'])} / {escape(item['predicate'])} - {escape(item['status'])}</li>"
        for item in model["contradictions"]
    ) or "<li>None.</li>"
    limitation_items = "".join(f"<li>{escape(item)}</li>" for item in model["limitations"]) or "<li>None recorded.</li>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="codex-seo-model-sha256" content="{model['model_sha256']}"><title>Codex SEO Audit - {escape(model['target']['domain'])}</title>
<style>
:root{{--navy:#071827;--teal:#0f766e;--cyan:#14b8a6;--ink:#172033;--muted:#64748b;--paper:#fff;--soft:#eef7f6}}
*{{box-sizing:border-box}}body{{margin:0;background:#e7eef2;color:var(--ink);font:15px/1.55 Arial,sans-serif}}main{{max-width:960px;margin:28px auto;background:var(--paper);box-shadow:0 12px 40px #0f172a24}}
header{{background:linear-gradient(135deg,var(--navy),#0b3446);color:white;padding:54px}}header h1{{font-size:38px;margin:0 0 12px}}header p{{margin:6px 0;color:#d5f5ef}}.score{{font-size:30px;font-weight:700;color:#5eead4}}
section{{padding:30px 54px;border-bottom:1px solid #dbe4ea}}h2{{color:var(--navy);font-size:25px;margin:0 0 18px}}h3{{margin:10px 0 6px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:9px 10px;border:1px solid #d8e2e8;text-align:left;vertical-align:top}}th{{background:var(--navy);color:white}}
.finding{{border-left:5px solid var(--cyan);background:var(--soft);padding:16px 18px;margin:14px 0;break-inside:avoid}}.finding-head{{display:flex;gap:14px;color:var(--muted);font-size:12px;text-transform:uppercase}}.severity{{font-weight:700}}.severity.critical{{color:#b91c1c}}.severity.high{{color:#c2410c}}.severity.medium{{color:#a16207}}.meta{{font-size:11px;color:var(--muted);overflow-wrap:anywhere}}footer{{padding:22px 54px;color:var(--muted);font-size:11px}}
@media print{{body{{background:white}}main{{margin:0;max-width:none;box-shadow:none}}@page{{size:A4;margin:14mm}}section,article,table{{break-inside:avoid}}}}
</style></head><body><main>
<header><p>HYBRID CODEX SEO - TRACEABLE AUDIT</p><h1>{escape(model['target']['domain'] or model['target']['url'])}</h1><div class="score">{score_text}</div><p>Coverage: {escape(str(model['health']['measurement_coverage']))} | Status: {escape(model['health']['status'])}</p><p>Report ID: {escape(model['report_id'])}</p></header>
<section><h2>Measurement summary</h2><table><thead><tr><th>Category</th><th>State</th><th>Score</th><th>Weight</th></tr></thead><tbody>{category_rows}</tbody></table></section>
<section><h2>Provider coverage</h2><table><thead><tr><th>Provider</th><th>State</th><th>Observed states</th></tr></thead><tbody>{provider_rows}</tbody></table></section>
<section><h2>Findings ({len(model['findings'])} shown)</h2>{finding_cards}</section>
<section><h2>Unresolved contradictions</h2><ul>{contradiction_items}</ul></section>
<section><h2>Limitations</h2><ul>{limitation_items}</ul></section>
<footer>Model SHA-256: {model['model_sha256']} | Missing measurements are never treated as zero.</footer>
</main></body></html>"""


class _InvariantCanvas(canvas.Canvas if REPORTLAB_IMPORT_ERROR is None else object):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["invariant"] = 1
        super().__init__(*args, **kwargs)
        self.setTitle("Hybrid Codex SEO Audit")
        self.setAuthor("Codex SEO")
        self.setCreator("Codex SEO report_artifacts.py")


def _pdf_styles() -> dict[str, Any]:
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("TitleX", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=27, leading=32, textColor=colors.HexColor("#071827"), spaceAfter=12),
        "subtitle": ParagraphStyle("Sub", parent=styles["Normal"], fontSize=11, leading=16, textColor=colors.HexColor("#475569"), spaceAfter=8),
        "h1": ParagraphStyle("H1X", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.HexColor("#0f4c5c"), spaceBefore=12, spaceAfter=9),
        "h2": ParagraphStyle("H2X", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.HexColor("#071827"), spaceAfter=5),
        "body": ParagraphStyle("BodyX", parent=styles["BodyText"], fontSize=9.5, leading=14, textColor=colors.HexColor("#172033"), spaceAfter=6),
        "meta": ParagraphStyle("MetaX", parent=styles["BodyText"], fontSize=7.5, leading=10, textColor=colors.HexColor("#64748b")),
        "center": ParagraphStyle("CenterX", parent=styles["BodyText"], alignment=TA_CENTER, fontSize=10, leading=14, textColor=colors.HexColor("#475569")),
        "table_header": ParagraphStyle(
            "TableHeaderX", parent=styles["BodyText"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=colors.white,
        ),
    }


def _page_frame(canvas_obj: Any, doc: Any) -> None:
    canvas_obj.saveState()
    width, height = A4
    canvas_obj.setFillColor(colors.HexColor("#071827"))
    canvas_obj.rect(0, height - 12 * mm, width, 12 * mm, fill=1, stroke=0)
    canvas_obj.setFillColor(colors.white)
    canvas_obj.setFont("Helvetica-Bold", 8)
    canvas_obj.drawString(18 * mm, height - 7.5 * mm, "HYBRID CODEX SEO")
    canvas_obj.setFillColor(colors.HexColor("#64748b"))
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawRightString(width - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas_obj.restoreState()


def render_pdf(model: dict[str, Any], path: Path) -> None:
    """Render a deterministic multi-page A4 PDF using ReportLab."""
    if REPORTLAB_IMPORT_ERROR is not None:
        raise ReportArtifactError(f"ReportLab unavailable: {REPORTLAB_IMPORT_ERROR}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid_token()}.tmp")
    styles = _pdf_styles()
    doc = BaseDocTemplate(
        str(temp), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=20 * mm, bottomMargin=17 * mm,
        title="Hybrid Codex SEO Audit", author="Codex SEO",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="content")
    doc.addPageTemplates([PageTemplate(id="audit", frames=[frame], onPage=_page_frame)])
    story: list[Any] = []
    domain = model["target"]["domain"] or model["target"]["url"]
    score = model["health"]["score"]
    score_text = "Not measured" if score is None else f"{float(score):.2f}/100"
    story.extend([
        Spacer(1, 18 * mm),
        Paragraph("TRACEABLE SEO AUDIT", styles["center"]),
        Paragraph(escape(domain), styles["title"]),
        Paragraph(f"SEO health: <b>{escape(score_text)}</b>", styles["center"]),
        Spacer(1, 7 * mm),
        Table([
            ["Report status", model["health"]["status"]],
            ["Measurement coverage", str(model["health"]["measurement_coverage"])],
            ["Findings shown", f"{len(model['findings'])} of {model['finding_count_total']}"],
            ["Report ID", model["report_id"]],
        ], colWidths=[42 * mm, 118 * mm], style=TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#0f766e")),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.white),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ])),
        Spacer(1, 10 * mm),
        Paragraph("Missing measurements are never treated as zero.", styles["center"]),
        PageBreak(),
        Spacer(1, 14 * mm),
        Paragraph("Measurement summary", styles["h1"]),
    ])
    category_data = [["Category", "State", "Score", "Weight"]] + [
        [item["category"].replace("_", " ").title(), item["state"], "Not measured" if item["score"] is None else str(item["score"]), str(item["weight"])]
        for item in model["health"]["categories"]
    ]
    story.append(_pdf_table(category_data, [57 * mm, 38 * mm, 36 * mm, 29 * mm]))
    story.extend([Spacer(1, 6 * mm), Paragraph("Provider coverage", styles["h1"])])
    provider_data = [["Provider", "State", "Observed states"]] + [
        [item["provider"], item["state"], ", ".join(item["observed_states"])] for item in model["provider_coverage"]
    ]
    if len(provider_data) == 1:
        provider_data.append(["None", "not_measured", "No provider coverage records"])
    story.append(_pdf_table(provider_data, [58 * mm, 40 * mm, 62 * mm]))
    story.extend([
        PageBreak(), Spacer(1, 14 * mm),
        Paragraph(f"Findings ({len(model['findings'])} shown)", styles["h1"]),
    ])
    if not model["findings"]:
        story.append(Paragraph("No reportable findings.", styles["body"]))
    for index, item in enumerate(model["findings"], 1):
        severity_color = colors.HexColor(SEVERITY_COLORS.get(item["severity"], "#475569"))
        head = Table(
            [[Paragraph(f"<b>{index}. {escape(item['title'])}</b>", styles["h2"]), item["severity"].upper()]],
            colWidths=[139 * mm, 21 * mm],
            style=TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#edf7f5")),
                ("BACKGROUND", (1, 0), (1, 0), severity_color),
                ("TEXTCOLOR", (1, 0), (1, 0), colors.white),
                ("FONTNAME", (1, 0), (1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (1, 0), (1, 0), 7),
                ("ALIGN", (1, 0), (1, 0), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#b9d8d2")),
                ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]),
        )
        block = [
            head,
            Paragraph(escape(item["description"]), styles["body"]),
            Paragraph(
                f"Category: {escape(item['category'])} | Status: {escape(item['status'])} | "
                f"Confidence: {escape(str(item['confidence']))} | Evidence: {item['evidence_count']}",
                styles["meta"],
            ),
            Spacer(1, 4 * mm),
        ]
        story.append(KeepTogether(block))
    story.extend([
        PageBreak(), Spacer(1, 14 * mm),
        Paragraph("Evidence constraints", styles["h1"]),
    ])
    story.append(Paragraph("Contradictions", styles["h2"]))
    if model["contradictions"]:
        for item in model["contradictions"]:
            story.append(Paragraph(
                f"<b>{escape(item['subject'])}</b> / {escape(item['predicate'])} - {escape(item['status'])}", styles["body"]
            ))
    else:
        story.append(Paragraph("None recorded.", styles["body"]))
    story.append(Paragraph("Limitations", styles["h2"]))
    for item in model["limitations"] or ["None recorded."]:
        story.append(Paragraph(f"- {escape(item)}", styles["body"]))
    story.extend([
        Spacer(1, 5 * mm), HRFlowable(color=colors.HexColor("#94a3b8"), width="100%"),
        Spacer(1, 3 * mm), Paragraph(f"Model SHA-256: {model['model_sha256']}", styles["meta"]),
    ])
    try:
        doc.build(story, canvasmaker=_InvariantCanvas)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _pdf_table(data: list[list[Any]], widths: list[float]) -> Any:
    styles = _pdf_styles()
    wrapped = [
        [
            cell if hasattr(cell, "wrap") else Paragraph(
                escape(str(cell)), styles["table_header"] if row_index == 0 else styles["body"]
            )
            for cell in row
        ]
        for row_index, row in enumerate(data)
    ]
    return Table(wrapped, colWidths=widths, repeatRows=1, style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#071827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))


def uuid_token() -> str:
    return hashlib.sha256(os.urandom(16)).hexdigest()[:12]


def _normalized_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def verify_artifacts(output_dir: Path) -> dict[str, Any]:
    """Verify hashes and essential content parity across JSON, HTML, and PDF."""
    output_dir = output_dir.resolve()
    manifest_path = output_dir / "artifact-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        model = json.loads((output_dir / "report.json").read_text(encoding="utf-8"))
        html_text = (output_dir / "report.html").read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        raise ReportArtifactError(f"unable to read report artifacts: {exc}") from exc
    errors: list[str] = []
    for name, record in manifest.get("artifacts", {}).items():
        path = output_dir / name
        if not path.is_file():
            errors.append(f"missing artifact: {name}")
        elif sha256_file(path) != record.get("sha256"):
            errors.append(f"hash mismatch: {name}")
    if model.get("model_sha256") != manifest.get("model_sha256"):
        errors.append("JSON model hash does not match manifest")
    if f'content="{model.get("model_sha256")}"' not in html_text:
        errors.append("HTML model hash is missing")
    if PdfReader is None:
        errors.append(f"pypdf unavailable: {PYPDF_IMPORT_ERROR}")
        pdf_text = ""
        page_count = 0
    else:
        reader = PdfReader(str(output_dir / "report.pdf"))
        page_count = len(reader.pages)
        pdf_text = " ".join(page.extract_text() or "" for page in reader.pages)
    html_normalized = _normalized_text(unescape(re.sub(r"<[^>]+>", " ", html_text)))
    pdf_normalized = _normalized_text(pdf_text)
    tokens = [model.get("report_id", ""), model.get("target", {}).get("domain", "")]
    tokens.extend(item["title"] for item in model.get("findings", []))
    def contains(haystack: str, token: str) -> bool:
        normalized = _normalized_text(token)
        return normalized in haystack or re.sub(r"\s+", "", normalized) in re.sub(r"\s+", "", haystack)

    missing_html = [token for token in tokens if token and not contains(html_normalized, token)]
    missing_pdf = [token for token in tokens if token and not contains(pdf_normalized, token)]
    if missing_html:
        errors.append(f"HTML parity tokens missing: {missing_html}")
    if missing_pdf:
        errors.append(f"PDF parity tokens missing: {missing_pdf}")
    if page_count < 2:
        errors.append("PDF must be a paginated report with at least two pages")
    return {
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "model_sha256": model.get("model_sha256"),
        "page_count": page_count,
        "finding_count": len(model.get("findings", [])),
    }


def generate(report: dict[str, Any], output_dir: Path, *, max_findings: int = 100) -> dict[str, Any]:
    """Generate and verify all report formats from one immutable model."""
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    model = build_model(report, max_findings=max_findings)
    _atomic_text(output_dir / "report.json", json.dumps(model, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    _atomic_text(output_dir / "report.html", render_html(model))
    render_pdf(model, output_dir / "report.pdf")
    artifacts = {}
    for name in ("report.json", "report.html", "report.pdf"):
        path = output_dir / name
        artifacts[name] = {"sha256": sha256_file(path), "bytes": path.stat().st_size}
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "report_id": model["report_id"],
        "model_sha256": model["model_sha256"],
        "artifacts": artifacts,
    }
    _atomic_text(output_dir / "artifact-manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    verification = verify_artifacts(output_dir)
    if verification["status"] != "PASS":
        raise ReportArtifactError(f"artifact parity verification failed: {verification['errors']}")
    return {"status": "PASS", "output_dir": str(output_dir), "manifest": manifest, "verification": verification}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report", nargs="?", type=Path, help="Phase-4 audit report JSON")
    parser.add_argument("--output-dir", type=Path, help="artifact output directory")
    parser.add_argument("--max-findings", type=int, default=100)
    parser.add_argument("--verify-only", type=Path, metavar="OUTPUT_DIR")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.verify_only:
            result = verify_artifacts(args.verify_only)
        else:
            if not args.report or not args.output_dir:
                raise ReportArtifactError("generation requires REPORT and --output-dir")
            report = json.loads(args.report.read_text(encoding="utf-8"))
            result = generate(report, args.output_dir, max_findings=args.max_findings)
        print(json.dumps(result, indent=2, sort_keys=True) if args.json else json.dumps(result))
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, json.JSONDecodeError, ReportArtifactError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
