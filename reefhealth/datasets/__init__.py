"""Dataset access layer.

Modules
-------
lamont2021            : validated reef-health ground truth (tabular).  [implemented]
coral_sound_explorer  : Bora Bora site soundscapes (audio).            [stub]
reefset               : ReefSet sound-event metadata.                  [stub]
"""

from __future__ import annotations

from reefhealth.datasets import lamont2021

__all__ = ["lamont2021"]
