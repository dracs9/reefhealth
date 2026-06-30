"""Device selection."""

from __future__ import annotations


def resolve_device(preference: str = "auto") -> str:
    """Resolve a device string. ``"auto"`` picks CUDA when available, else CPU."""
    if preference != "auto":
        return preference
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"
