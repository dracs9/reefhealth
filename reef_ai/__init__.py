"""reef_ai — autonomous acoustic reef-restoration platform.

This package is an *orchestration layer* over the validated ``reefhealth``
research core. It never modifies ``reefhealth``; it imports it.

The platform runs the closed loop:

    listen -> assess health -> decide -> play soundscape -> re-assess
        -> record response -> (later) learn

Scientific frame (non-negotiable): the system does NOT claim that sound
restores reefs. It tests the hypothesis that healthy-reef playback may change
fish *acoustic activity*, and reports measurable observations only. Every
playback is a logged before/during/after experiment; silent control cycles are
run so observed changes are not naively attributed to playback.
"""

from __future__ import annotations

__version__ = "0.1.0"
__all__ = ["__version__"]
