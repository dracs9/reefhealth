"""Embedding backbones.

surfperch : reef-specific TF SavedModel, frozen feature extractor.  [stub]
panns     : PyTorch CNN14 fallback (general AudioSet).              [future]
"""

from __future__ import annotations

from reefhealth.models.backbones import surfperch

__all__ = ["surfperch"]
