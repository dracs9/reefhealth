"""Analysis report → PDF (WeasyPrint).

The PDF carries the same honesty markers as the web report: the validation
caption, the model's status, and the out-of-domain warning. Charts are inline
SVG built here (gauge, segment strip, band bars), so no browser is needed.

WeasyPrint needs Pango/GLib. They come with the Docker image; on Windows they
need the GTK runtime. Without them ``render_pdf`` raises ``PdfUnavailable``
and the API answers 503 with that message.
"""

from __future__ import annotations

import base64
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.ml.indicators import BANDS
from app.ml.inference import VALIDATION_NOTE

TEMPLATES = Path(__file__).parent / "templates"

CLASS_COLORS = {"Healthy": "#2e9e6a", "Restored": "#4c78d6", "Degraded": "#b37509"}
CLASSES = ("Healthy", "Restored", "Degraded")

# key → (label, unit, digits, scale). Mirrors frontend lib/indicators.ts.
INDICATORS: list[tuple[str, str, str, int, float]] = [
    ("aci", "Acoustic Complexity Index", "", 1, 1.0),
    ("hf_energy_ratio", "High-frequency energy (2–20 kHz)", "%", 1, 100.0),
    ("lf_noise_dbfs", "Low-frequency noise (<500 Hz)", "dBFS", 1, 1.0),
    ("spectral_entropy", "Spectral entropy", "", 3, 1.0),
    ("spectral_centroid_hz", "Spectral centroid", "Hz", 0, 1.0),
    ("rms_dbfs", "Overall level (RMS)", "dBFS", 1, 1.0),
    ("boat_noise_fraction", "Boat-noise fraction", "%", 1, 100.0),
]


class PdfUnavailable(RuntimeError):
    pass


def _fmt(v: Any, digits: int, scale: float = 1.0) -> str:
    if not isinstance(v, (int, float)) or math.isnan(v):
        return "—"
    return f"{v * scale:,.{digits}f}".replace("-", "−")


def _gauge_svg(score: float, color: str) -> str:
    r, cx, cy = 80, 100, 96
    frac = min(max(score / 100, 0), 1)
    ang = math.pi * (1 - frac)
    x, y = cx + r * math.cos(ang), cy - r * math.sin(ang)
    value = (f'<path d="M {cx - r} {cy} A {r} {r} 0 0 1 {x:.2f} {y:.2f}" fill="none" '
             f'stroke="{color}" stroke-width="12" stroke-linecap="round"/>' if frac > 0.005 else "")
    return (f'<svg viewBox="0 0 200 110" width="180" height="99" xmlns="http://www.w3.org/2000/svg">'
            f'<path d="M {cx - r} {cy} A {r} {r} 0 0 1 {cx + r} {cy}" fill="none" stroke="#dce8f0" '
            f'stroke-width="12" stroke-linecap="round"/>{value}'
            f'<text x="100" y="92" text-anchor="middle" font-size="38" font-weight="500" '
            f'fill="#0e2433">{round(score)}</text></svg>')


def _strip_svg(segments: list[dict[str, Any]], width: int = 680, height: int = 22) -> str:
    n = len(segments)
    if not n:
        return ""
    gap = 1 if n > 120 else 2
    w = (width - gap * (n - 1)) / n
    rects = "".join(
        f'<rect x="{i * (w + gap):.2f}" y="0" width="{max(w, 0.5):.2f}" height="{height}" '
        f'fill="{CLASS_COLORS.get(s["predicted_class"], "#c3d6e3")}"/>'
        for i, s in enumerate(segments)
    )
    return f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">{rects}</svg>'


def _bands_svg(bands: dict[str, Any], reference: dict[str, Any]) -> str:
    names = [b[0] for b in BANDS if b[0] in bands]
    vals = [bands.get(n) for n in names]
    refs = [(reference.get(n) or {}).get("median") for n in names]
    known = [v for v in vals + refs if isinstance(v, (int, float))]
    if not known:
        return ""
    floor = math.floor((min(known) - 6) / 10) * 10
    top = math.ceil((max(known) - floor) / 10) * 10 or 10
    W, H, left, bottom = 340, 170, 36, 22
    plot_w, plot_h = W - left - 6, H - bottom - 6
    slot = plot_w / len(names)
    bw = slot * 0.56
    y = lambda v: 6 + plot_h * (1 - (v - floor) / top)          # noqa: E731
    parts = []
    for t in range(0, top + 1, 10):
        yy = y(floor + t)
        parts.append(f'<line x1="{left}" x2="{W - 6}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#dce8f0"/>'
                     f'<text x="{left - 4}" y="{yy + 3:.1f}" text-anchor="end" font-size="8" '
                     f'fill="#8ca0ae">{floor + t}</text>')
    for i, (n, v, r) in enumerate(zip(names, vals, refs)):
        cx = left + slot * i + slot / 2
        if isinstance(v, (int, float)):
            parts.append(f'<rect x="{cx - bw / 2:.1f}" y="{y(v):.1f}" width="{bw:.1f}" '
                         f'height="{y(floor) - y(v):.1f}" rx="3" fill="#1478b8"/>')
        if isinstance(r, (int, float)):
            parts.append(f'<line x1="{cx - bw / 2 - 3:.1f}" x2="{cx + bw / 2 + 3:.1f}" y1="{y(r):.1f}" '
                         f'y2="{y(r):.1f}" stroke="#0e2433" stroke-width="2"/>')
        short = n.replace(" kHz", "k").replace(" Hz", "")
        parts.append(f'<text x="{cx:.1f}" y="{H - 8}" text-anchor="middle" font-size="8" '
                     f'fill="#5b7385">{short}</text>')
    return f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>'


def _context(report: dict[str, Any], spectrogram_png: bytes | None, share_url: str | None) -> dict[str, Any]:
    rec = report["recording"]
    refs = (report.get("reference_ranges") or {}).get("indicators") or {}
    ind = report.get("indicators") or {}
    rows = []
    for key, label, unit, digits, scale in INDICATORS:
        if ind.get(key) is None:
            continue
        r = refs.get(key)
        position = ""
        if r:
            v = ind[key]
            position = "below" if v < r["p25"] else "above" if v > r["p75"] else "within"
        rows.append({"label": label, "unit": unit, "value": _fmt(ind[key], digits, scale),
                     "range": f'{_fmt(r["p25"], digits, scale)} to {_fmt(r["p75"], digits, scale)}' if r else "—",
                     "position": position,
                     "note": ("Sound-event detector" if ind.get("boat_noise_source") == "reefset_probe"
                              else "Energy proxy, not a detection") if key == "boat_noise_fraction" else ""})
    meta = report.get("spectrogram_meta") or {}
    domain = report.get("domain_check") or {}
    cls = report.get("predicted_class") or "Restored"
    duration = rec.get("duration_s") or meta.get("duration_s") or 0
    return {
        "r": report,
        "rec": rec,
        "generated": datetime.now().strftime("%d %b %Y, %H:%M"),
        "model_label": ("Full model · experimental" if report["model"] == "full"
                        else "Fast model · heuristic, not validated"),
        "caption": VALIDATION_NOTE,
        "gauge": _gauge_svg(report.get("health_score") or 0, CLASS_COLORS.get(cls, "#1478b8")),
        "classes": [{"name": c, "p": (report.get("probabilities") or {}).get(c, 0.0),
                     "color": CLASS_COLORS[c]} for c in CLASSES],
        "class_color": CLASS_COLORS.get(cls, "#1478b8"),
        "out_of_domain": domain and domain.get("in_domain") is False,
        "domain_features": domain.get("out_of_range", [])[:2] if domain else [],
        "spectrogram": base64.b64encode(spectrogram_png).decode() if spectrogram_png else None,
        "freq_ticks": [t for t in meta.get("freq_ticks", []) if t["y_frac"] <= 0.9],
        "duration_label": f"{int(duration // 60)}:{int(duration % 60):02d}",
        "strip": _strip_svg(report.get("segments") or []),
        "counts": {c: sum(1 for s in report.get("segments") or [] if s["predicted_class"] == c) for c in CLASSES},
        "indicators": rows,
        "reference": report.get("reference_ranges") or {},
        "bands": _bands_svg(report.get("band_energy") or {},
                            (report.get("reference_ranges") or {}).get("bands") or {}),
        "soundscape": report.get("soundscape"),
        "share_url": share_url,
        "fmt": _fmt,
    }


def render_html(report: dict[str, Any], spectrogram_png: bytes | None = None,
                share_url: str | None = None) -> str:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    return env.get_template("report.html").render(**_context(report, spectrogram_png, share_url))


def render_pdf(report: dict[str, Any], spectrogram_png: bytes | None = None,
               share_url: str | None = None) -> bytes:
    try:
        from weasyprint import HTML  # lazy: needs Pango/GLib at import time
    except (OSError, ImportError) as exc:
        raise PdfUnavailable(
            "PDF export isn't available on this server: WeasyPrint needs the Pango/GTK libraries. "
            "They are included in the Docker image; on Windows install the GTK runtime "
            "(see web/README.md)."
        ) from exc
    html = render_html(report, spectrogram_png, share_url)
    return HTML(string=html, base_url=str(TEMPLATES)).write_pdf()
