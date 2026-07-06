"""Decision-engine interface.

A ``DecisionPolicy`` maps a ``DecisionContext`` (current reef state + history) to
a ``Decision``. The rule-based policy is the MVP; a contextual-bandit / RL policy
can later implement the same Protocol and learn from accumulated experiments.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass
class DecisionContext:
    """Inputs available to the policy at decision time."""

    health_score: float
    boat_noise_fraction: float
    fish_activity_total: float
    hour: int                                   # local hour 0..23
    seconds_since_last_playback: Optional[float]  # None if never played


@dataclass
class Decision:
    """What the policy decided. A control cycle has should_play=False + is_control=True."""

    should_play: bool
    is_control: bool
    category: str            # soundscape category to request from the library
    volume: float
    duration_s: float
    reason: str


class DecisionPolicy(Protocol):
    def decide(self, ctx: DecisionContext) -> Decision: ...
