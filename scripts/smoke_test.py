"""Smoke test for the package skeleton.

Verifies that the package imports, the config system round-trips, and the
Lamont 2021 ground-truth loader produces a sane feature matrix. Run:

    python scripts/smoke_test.py
"""

from __future__ import annotations

import numpy as np

from reefhealth import __version__
from reefhealth.config import Config
from reefhealth.datasets import lamont2021
from reefhealth.utils import seed_everything, get_logger, resolve_device

log = get_logger("smoke")


def main() -> None:
    log.info("reefhealth version: %s", __version__)

    # 1) reproducibility + device
    seed_everything(1337)
    log.info("device: %s", resolve_device("auto"))

    # 2) config: defaults -> override -> round-trip
    cfg = Config.load()
    assert cfg.audio.sample_rate == 32_000
    cfg2 = cfg.merge({"train": {"epochs": 3}, "audio": {"sample_rate": 16_000}})
    assert cfg2.train.epochs == 3 and cfg2.audio.sample_rate == 16_000
    assert cfg.train.epochs == 50, "merge must not mutate the original"
    try:
        cfg.merge({"nonexistent_key": 1})
    except KeyError:
        pass
    else:
        raise AssertionError("merge should reject unknown keys")
    log.info("config system OK (defaults, override, validation)")

    # 3) Lamont ground-truth loader
    x, y, groups, names = lamont2021.feature_matrix()
    log.info("Lamont feature matrix: X=%s  classes=%s  sites=%s",
             x.shape, sorted(set(y.tolist())), sorted(set(groups.tolist())))
    log.info("features: %s", names)
    assert x.ndim == 2 and x.shape[0] == y.shape[0] == groups.shape[0]
    assert np.isfinite(x).all(), "feature matrix has non-finite values"
    assert set(y.tolist()).issubset({0, 1, 2})

    log.info("SMOKE TEST PASSED ✓")


if __name__ == "__main__":
    main()
