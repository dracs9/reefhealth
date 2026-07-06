"""Sound library — a metadata-indexed catalog of soundscapes to play.

Backed by the ``sound_library`` table. Provides selection by category / target
species so the decision engine can request e.g. a "Healthy Reef" soundscape
without knowing file paths.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from reef_ai.db.repository import Repository

# Canonical categories (Module 3 spec). Free-form strings are allowed too.
CATEGORIES = (
    "Healthy Reef",
    "Morning Reef",
    "Night Reef",
    "Shrimp-rich",
    "Fish-rich",
    "Species-specific",
    "Low-frequency",
    "High-frequency",
)


class SoundLibrary:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def add(
        self,
        name: str,
        path: str | Path,
        category: str,
        duration_s: Optional[float] = None,
        sample_rate: Optional[int] = None,
        dominant_freqs: Optional[list[float]] = None,
        target_species: Optional[str] = None,
        location: Optional[str] = None,
        quality: Optional[str] = None,
    ) -> int:
        return self.repo.add_sound(
            name=name,
            path=str(path),
            category=category,
            duration_s=duration_s,
            sample_rate=sample_rate,
            dominant_freqs=dominant_freqs,
            target_species=target_species,
            location=location,
            quality=quality,
        )

    def all(self) -> list[dict[str, Any]]:
        return self.repo.list_sounds()

    def by_category(self, category: str) -> list[dict[str, Any]]:
        return self.repo.list_sounds(category=category)

    def get(self, sound_id: int) -> Optional[dict[str, Any]]:
        return self.repo.get_sound(sound_id)

    def count(self) -> int:
        return self.repo.count_sounds()

    def select(
        self,
        category: Optional[str] = None,
        target_species: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Pick one sound matching the criteria (first match, deterministic).

        Falls back to "Healthy Reef", then to any sound, so a valid deployment
        always has something to play. Returns None only if the library is empty.
        """
        pool = self.repo.list_sounds(category=category) if category else self.all()
        if target_species:
            pool = [s for s in pool if (s.get("target_species") or "") == target_species]
        if not pool and category:
            pool = self.repo.list_sounds(category="Healthy Reef")
        if not pool:
            pool = self.all()
        return pool[0] if pool else None
