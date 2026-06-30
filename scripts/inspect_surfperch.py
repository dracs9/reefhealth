"""Inspect the SurfPerch TF2 SavedModel: signatures, shapes, output names.

Run from the TF venv:
    .venv-tf/Scripts/python.exe scripts/inspect_surfperch.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make project importable without installing
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

MODEL_DIR = str(ROOT / "surfperch-tensorflow2-1-v1")
REEF_LABELS_CSV = ROOT / "surfperch-tensorflow2-1-v1" / "assets" / "reef_label.csv"
SAMPLE_RATE = 32_000  # SurfPerch expects 32 kHz
SEGMENT_SECONDS = 5.0


def main() -> None:
    import tensorflow as tf

    print(f"TensorFlow {tf.__version__}")
    print(f"Loading: {MODEL_DIR}\n")

    model = tf.saved_model.load(MODEL_DIR)

    # --- signatures --------------------------------------------------------
    print("=== Concrete functions / signatures ===")
    for name in dir(model):
        if name.startswith("_"):
            continue
        attr = getattr(model, name)
        if callable(attr):
            print(f"  {name}")

    for sig_name, sig in model.signatures.items():
        print(f"\n=== signature: {sig_name!r} ===")
        print("  inputs:")
        for k, v in sig.structured_input_signature[1].items():
            print(f"    {k}: shape={v.shape}  dtype={v.dtype}")
        print("  outputs:")
        for k, v in sig.structured_outputs.items():
            print(f"    {k}: shape={v.shape}  dtype={v.dtype}")

    # --- forward pass with synthetic audio ---------------------------------
    print("\n=== Forward pass (5s @ 32 kHz, batch=1) ===")
    waveform = np.zeros((1, int(SAMPLE_RATE * SEGMENT_SECONDS)), dtype=np.float32)
    waveform[0, 1000:1100] = 0.1  # tiny pulse so it's not silent

    # Try the serving_default signature
    if "serving_default" in model.signatures:
        infer = model.signatures["serving_default"]
        input_key = list(infer.structured_input_signature[1].keys())[0]
        result = infer(**{input_key: tf.constant(waveform)})
        print(f"  input key: {input_key!r}")
        for k, v in result.items():
            arr = v.numpy()
            print(f"  output {k!r}: shape={arr.shape}  min={arr.min():.4f}  max={arr.max():.4f}")
    else:
        print("  No serving_default — calling model directly...")
        result = model(tf.constant(waveform))
        if isinstance(result, dict):
            for k, v in result.items():
                arr = v.numpy()
                print(f"  output {k!r}: shape={arr.shape}")
        else:
            arr = result.numpy()
            print(f"  output shape={arr.shape}")

    # --- reef labels -------------------------------------------------------
    labels = [ln.strip() for ln in REEF_LABELS_CSV.read_text().splitlines() if ln.strip()]
    print(f"\n=== reef labels ({len(labels)}) ===")
    for i, label in enumerate(labels):
        print(f"  [{i:2d}] {label}")


if __name__ == "__main__":
    main()
