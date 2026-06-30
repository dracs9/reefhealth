"""Evaluation: grouped CV, metrics, confusion matrices, calibration plots."""

from __future__ import annotations

from reefhealth.evaluation.grouped_cv import LOSOResult, LOSOFold, run_loso_cv

__all__ = ["LOSOResult", "LOSOFold", "run_loso_cv"]
