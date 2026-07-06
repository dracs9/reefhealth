"""Experiment reporting — OBSERVATION LANGUAGE ONLY.

The report layer is where the project's scientific-honesty rule is enforced in
code. It emits *measurable observations* ("fish acoustic activity increased by
32%") and never *conclusions* ("the reef recovered / was restored"). A guard
(:func:`assert_observation_only`) rejects any conclusion phrasing, and the test
suite asserts generated reports pass it.

It also refuses to attribute change to playback unless the experiment set
contains silent controls — a single before/after pair cannot separate a playback
effect from diel/tidal drift.
"""

from __future__ import annotations

from typing import Any, Iterable

# Phrases that assert a causal/recovery conclusion. Banned from generated text.
BANNED_CONCLUSION_PHRASES = (
    "reef recovered",
    "reef was restored",
    "restored the reef",
    "restored the coral",
    "coral recovered",
    "sound restored",
    "playback restored",
    "reef is healthy again",
    "successfully restored",
    "proves",
    "cured",
)


class ConclusionLanguageError(AssertionError):
    """Raised when report text contains a forbidden scientific conclusion."""


def assert_observation_only(text: str) -> str:
    """Return ``text`` unchanged if it contains no banned conclusion phrasing."""
    low = text.lower()
    for phrase in BANNED_CONCLUSION_PHRASES:
        if phrase in low:
            raise ConclusionLanguageError(
                f"Report contains conclusion language {phrase!r}; "
                "only measurable observations are permitted."
            )
    return text


def _fmt_pct(pct: float | None) -> str:
    if pct is None:
        return "n/a"
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct:.1f}%"


def build_report(
    experiment: dict[str, Any],
    responses: Iterable[dict[str, Any]],
    have_controls: bool,
) -> str:
    """Build an observation-only text report for one experiment.

    Parameters
    ----------
    experiment:
        The experiment row (dict) — uses ``is_control``, ``hypothesis``.
    responses:
        Iterable of response rows (metric/value_before/value_after/pct_change).
    have_controls:
        Whether the surrounding study contains silent control cycles. Gates the
        attribution caveat wording.
    """
    is_control = bool(experiment.get("is_control"))
    played = experiment.get("playback_session_id") is not None
    if played:
        cycle_type = "PLAYBACK"
    elif is_control:
        cycle_type = "SILENT CONTROL (no playback)"
    else:
        cycle_type = "NO PLAYBACK (skipped — ineligible this cycle)"

    lines: list[str] = []
    lines.append("EXPERIMENT REPORT (observations only)")
    lines.append("=" * 40)
    lines.append(f"Cycle type   : {cycle_type}")
    if experiment.get("hypothesis"):
        lines.append(f"Hypothesis   : {experiment['hypothesis']}")
    lines.append("")
    lines.append("Measured changes (after - before):")

    for r in responses:
        metric = r.get("metric", "?")
        vb = r.get("value_before")
        va = r.get("value_after")
        pct = r.get("pct_change")
        direction = r.get("effect_direction", "")
        vb_s = f"{vb:.3f}" if isinstance(vb, (int, float)) else "n/a"
        va_s = f"{va:.3f}" if isinstance(va, (int, float)) else "n/a"
        lines.append(
            f"  - {metric:18s} {vb_s} -> {va_s}  ({_fmt_pct(pct)}, {direction})"
        )

    lines.append("")
    lines.append("Interpretation guardrails:")
    lines.append(
        "  * These are OBSERVATIONS of acoustic activity, not measures of "
        "coral or fish population recovery."
    )
    if not played:
        if is_control:
            lines.append(
                "  * This was a silent control: no playback occurred. Changes "
                "reflect background variability (diel/tidal/other)."
            )
        else:
            lines.append(
                "  * No playback occurred this cycle (reef ineligible). Changes "
                "reflect background variability, not any stimulus."
            )
    elif have_controls:
        lines.append(
            "  * Attribution to playback requires comparison against the silent "
            "control cycles in this study; a single cycle is not conclusive."
        )
    else:
        lines.append(
            "  * No silent control cycles exist yet — observed changes CANNOT be "
            "attributed to playback (could be diel/tidal drift). Run controls."
        )

    return assert_observation_only("\n".join(lines))
