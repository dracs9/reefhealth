"""End-to-end inference: hydrophone audio -> Reef Health Score."""

from __future__ import annotations

from reefhealth.inference.pipeline import ReefHealthPipeline, RecordingResult, SegmentResult

__all__ = ["ReefHealthPipeline", "RecordingResult", "SegmentResult"]
