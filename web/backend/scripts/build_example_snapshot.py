"""Write the landing-page report snippet from a REAL analysis.

The hero shows a small spectrogram, the class badge and three indicators.
They come from running the actual model on the demo sample, not from invented
numbers: whatever the model says is what the page shows.

    .\\.venv\\Scripts\\python.exe web\\backend\\scripts\\build_example_snapshot.py [--model fast|full]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.ml.inference import ModelRegistry, analyze  # noqa: E402
from app.settings import get_settings  # noqa: E402

OUT = BACKEND.parents[0] / "frontend" / "public" / "example"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=["fast", "full"], default="fast")
    ap.add_argument("--wav", type=Path, default=get_settings().demo_sample_path)
    args = ap.parse_args()

    res = analyze(args.wav, args.model, ModelRegistry(get_settings().health_estimator_name))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "spectrogram.png").write_bytes(res.spectrogram_png)
    snapshot = {
        "source": args.wav.name,
        "source_note": "Healthy-reef plot, Sulawesi (Williams et al. 2025)",
        "generated": date.today().isoformat(),
        "model": res.model,
        "model_version": res.model_version,
        "validated": res.validated,
        "health_score": round(res.health_score, 1),
        "predicted_class": res.predicted_class,
        "probabilities": {k: round(v, 3) for k, v in res.probabilities.items()},
        "duration_s": round(res.duration_s, 1),
        "indicators": {k: (round(v, 4) if isinstance(v, float) else v)
                       for k, v in res.indicators.items()},
        "spectrogram_meta": res.spectrogram_meta,
    }
    (OUT / "report.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"{res.predicted_class} {res.health_score:.1f}/100 ({res.model_version}) -> {OUT}")


if __name__ == "__main__":
    main()
