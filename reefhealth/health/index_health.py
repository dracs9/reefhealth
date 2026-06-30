"""Index -> health model (ROADMAP step 4).

Fits/validates a health classifier (and optional 0-100 score) on ecoacoustic
indices, using the Lamont 2021 ground truth. Because there are only ~92 labelled
recordings across 3 sites, evaluation MUST use site-grouped cross-validation
(reefhealth.config.HealthConfig.cv_group_key) to avoid site leakage inflating
the score.

The same model is later applied to indices computed from CoralSoundExplorer /
field audio to produce a Reef Health Score, closing the index -> health bridge.
"""

from __future__ import annotations

from reefhealth.datasets import lamont2021


def fit_index_health_model():
    """Train + grouped-CV-evaluate the index->health model on Lamont 2021.

    Skeleton: pulls features via ``lamont2021.feature_matrix()``, then fits a
    calibrated classifier with GroupKFold over Site. Implemented in step 4.
    """
    x, y, groups, feature_names = lamont2021.feature_matrix()  # noqa: F841
    raise NotImplementedError("Index->health fitting — ROADMAP step 4.")
