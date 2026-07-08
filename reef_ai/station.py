"""Composition root — assemble a running station from a PlatformConfig.

Wires the repository, hardware drivers, assessor, decision policy, playback
controller, sound library and experiment runner together. Used by both the
FastAPI app and the test suite so they exercise the same object graph.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from reef_ai.config import PlatformConfig
from reef_ai.db.repository import Repository
from reef_ai.decision_engine.rule_based import RuleBasedPolicy
from reef_ai.experiments.runner import ExperimentRunner
from reef_ai.hardware.interfaces import Hydrophone, SensorArray, Speaker
from reef_ai.hardware.mock import MockHydrophone, MockSensorArray, MockSpeaker
from reef_ai.health_model.assessor import ReefAssessor
from reef_ai.monitoring.recorder import Recorder
from reef_ai.playback.controller import PlaybackController
from reef_ai.playback.library import SoundLibrary
from reef_ai.playback.seed import seed_sound_library


@dataclass
class Station:
    cfg: PlatformConfig
    repo: Repository
    deployment_id: int
    recorder: Recorder
    assessor: ReefAssessor
    policy: RuleBasedPolicy
    controller: PlaybackController
    library: SoundLibrary
    runner: ExperimentRunner


def build_station(
    cfg: Optional[PlatformConfig] = None,
    *,
    hydrophone: Optional[Hydrophone] = None,
    speaker: Optional[Speaker] = None,
    sensors: Optional[SensorArray] = None,
    assessor: Optional[ReefAssessor] = None,
    seed_sounds: bool = True,
) -> Station:
    """Build a fully-wired Station. Defaults to simulation (mock hardware)."""
    cfg = cfg or PlatformConfig()

    repo = Repository(cfg.db_url)
    deployment_id = repo.get_or_create_deployment(
        cfg.deployment_id, site_name=cfg.site_name, hardware_profile="mock"
    )

    hydrophone = hydrophone or MockHydrophone(cfg.capture_pool_dir, seed=cfg.seed)
    speaker = speaker or _build_speaker(cfg)
    sensors = sensors if sensors is not None else MockSensorArray(seed=cfg.seed)
    assessor = assessor or ReefAssessor.from_config(cfg)

    library = SoundLibrary(repo)
    if seed_sounds and library.count() == 0:
        seed_sound_library(library, cfg.capture_pool_dir)

    recorder = Recorder(
        hydrophone=hydrophone,
        repo=repo,
        deployment_id=deployment_id,
        sensors=sensors,
        sample_rate=cfg.capture.sample_rate,
    )
    policy = RuleBasedPolicy(
        thresholds=cfg.thresholds,
        caps=cfg.playback,
        rng=random.Random(cfg.seed),
    )
    controller = PlaybackController(speaker=speaker, repo=repo, caps=cfg.playback)

    runner = ExperimentRunner(
        repo=repo,
        deployment_id=deployment_id,
        recorder=recorder,
        assessor=assessor,
        policy=policy,
        controller=controller,
        library=library,
        baseline_seconds=cfg.capture.baseline_seconds,
        post_seconds=cfg.capture.post_seconds,
    )

    return Station(
        cfg=cfg,
        repo=repo,
        deployment_id=deployment_id,
        recorder=recorder,
        assessor=assessor,
        policy=policy,
        controller=controller,
        library=library,
        runner=runner,
    )


def _build_speaker(cfg: PlatformConfig) -> Speaker:
    """Select a speaker driver from config. Defaults to the silent mock.

    ``speaker_backend="laptop"`` emits audibly through the host's default output
    device; if the audio backend is unavailable we fall back to the mock so the
    station still runs (in simulation nothing depends on real sound being heard).
    """
    if cfg.speaker_backend == "laptop":
        try:
            from reef_ai.hardware.local_speaker import LaptopSpeaker

            return LaptopSpeaker(blocking=cfg.speaker_blocking)
        except Exception as exc:  # no PortAudio / no output device
            import logging

            logging.getLogger("reef_ai.station").warning(
                "speaker_backend='laptop' unavailable (%s); using silent MockSpeaker", exc
            )
            return MockSpeaker(audible=False)
    return MockSpeaker(audible=False)
