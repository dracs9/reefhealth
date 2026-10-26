"""Cut the emblem out of ``assets/logo.png`` for the light UI.

The source is a cyan mark + wordmark on dark navy. The light UI needs:

* ``logo-mark.png``       — emblem only, transparent background, recoloured to
                            --primary (#1478B8) because the original cyan is hard
                            to read on white;
* ``favicon.ico`` / ``icon.png`` / ``apple-icon.png`` — from the same mark;
* ``logo-original.png``   — the untouched dark logo, scaled down, used once
                            (footer).

Alpha comes from "cyan-ness" (blue minus red), so anti-aliased edges stay soft.
The emblem is separated from the wordmark at the first tall run of empty rows.

    .\\.venv\\Scripts\\python.exe web\\backend\\scripts\\extract_logo_mark.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
PRIMARY = (0x14, 0x78, 0xB8)
MIN_GAP_ROWS = 15


def cyan_alpha(rgb: np.ndarray) -> np.ndarray:
    r, b = rgb[..., 0].astype(np.float32), rgb[..., 2].astype(np.float32)
    return np.clip((b - r - 60.0) / 120.0, 0.0, 1.0)


def emblem_rows(alpha: np.ndarray) -> tuple[int, int]:
    ink = (alpha > 0.5).sum(axis=1) > 0
    start = int(np.argmax(ink))
    gap = 0
    for y in range(start, len(ink)):
        gap = gap + 1 if not ink[y] else 0
        if gap >= MIN_GAP_ROWS:
            return start, y - gap + 1
    return start, len(ink)


def crop_to_ink(img: Image.Image, alpha: np.ndarray, pad: int) -> Image.Image:
    ys, xs = np.nonzero(alpha > 0.05)
    box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0),
           min(xs.max() + pad + 1, img.width), min(ys.max() + pad + 1, img.height))
    return img.crop(box)


def square(img: Image.Image) -> Image.Image:
    side = max(img.size)
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=REPO_ROOT / "assets" / "logo.png")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "web" / "frontend" / "public")
    ap.add_argument("--app-dir", type=Path, default=REPO_ROOT / "web" / "frontend" / "app")
    args = ap.parse_args()

    src = Image.open(args.src).convert("RGB")
    rgb = np.asarray(src)
    alpha = cyan_alpha(rgb)
    top, bottom = emblem_rows(alpha)

    a = alpha[top:bottom]
    mark = np.zeros((*a.shape, 4), dtype=np.uint8)
    mark[..., :3] = PRIMARY
    mark[..., 3] = (a * 255).astype(np.uint8)
    mark_img = crop_to_ink(Image.fromarray(mark, "RGBA"), a, pad=4)
    mark_sq = square(mark_img)

    args.out.mkdir(parents=True, exist_ok=True)
    args.app_dir.mkdir(parents=True, exist_ok=True)
    mark_sq.resize((256, 256), Image.Resampling.LANCZOS).save(args.out / "logo-mark.png")
    # Next.js App Router picks these up as favicon / icons automatically.
    mark_sq.resize((64, 64), Image.Resampling.LANCZOS).save(
        args.app_dir / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    mark_sq.resize((192, 192), Image.Resampling.LANCZOS).save(args.app_dir / "icon.png")
    apple = Image.new("RGBA", (180, 180), (255, 255, 255, 255))
    apple.alpha_composite(mark_sq.resize((150, 150), Image.Resampling.LANCZOS), (15, 15))
    apple.convert("RGB").save(args.app_dir / "apple-icon.png")

    w = 560
    src.resize((w, round(src.height * w / src.width)), Image.Resampling.LANCZOS).save(
        args.out / "logo-original.png", optimize=True)
    print(f"emblem rows {top}..{bottom} of {src.height}; mark {mark_img.size} -> {args.out}")


if __name__ == "__main__":
    main()
