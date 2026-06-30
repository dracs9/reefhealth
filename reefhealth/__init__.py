"""reefhealth — coral-reef ecological health estimation from underwater bioacoustics.

The package is organised around the *index -> health bridge* design (see ROADMAP.md):

    audio
      -> preprocessing            (load / resample / segment)
      -> backbone embeddings      (SurfPerch, frozen) + ecoacoustic indices
      -> sound-event detection    (fish calls, snapping shrimp, boat noise)
      -> ecological features      (diversity, activity, anthropogenic noise, ...)
      -> health model             (validated against Lamont 2021 ground truth)
      -> Reef Health Score / class

Honest-supervision note: validated reef-health labels exist only in the Lamont
2021 tabular dataset (`reefhealth.datasets.lamont2021`). Recording-site labels
(CoralSoundExplorer naturel/passe/touriste) are NOT health labels and must not
be reported as such.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
