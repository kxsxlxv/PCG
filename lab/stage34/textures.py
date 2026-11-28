"""Synthetic diagnostic textures for the native lab (PIL, no external assets).

checker_1m: 1 UV unit = 1 m, 0.125 m cells, asymmetric corner markers to
detect UV flips. normal_probe: tangent-space (DirectX Y-) ridges + embossed
asymmetric mark. cutout_rails: alpha bars with real holes for alpha-test.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 256


def checker() -> Image.Image:
    img = np.zeros((SIZE, SIZE, 4), np.uint8)
    cell = SIZE // 8
    for iy in range(8):
        for ix in range(8):
            base = 200 if (ix + iy) % 2 == 0 else 90
            img[iy * cell:(iy + 1) * cell, ix * cell:(ix + 1) * cell, :3] = base
            img[iy * cell:(iy + 1) * cell, ix * cell:(ix + 1) * cell, 3] = 255
    # corner markers: UV (0,0) red, (1,0) green, (0,1) blue (image row 0 = V0)
    img[0:cell, 0:cell, :3] = (220, 40, 40)
    img[0:cell, SIZE - cell:SIZE, :3] = (40, 200, 60)
    img[SIZE - cell:SIZE, 0:cell, :3] = (50, 80, 220)
    # grid lines every cell for seam inspection
    img[::cell, :, :3] = np.minimum(img[::cell, :, :3], 30)
    img[:, ::cell, :3] = np.minimum(img[:, ::cell, :3], 30)
    return Image.fromarray(img, "RGBA")


def normal_probe() -> Image.Image:
    """Diagonal ridges (45 deg) plus an embossed L-mark; DirectX convention Y-."""
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(float)
    # height field: diagonal ridges period 32 px + L emboss
    h = 0.5 + 0.5 * np.sin((x + y) * (2 * np.pi / 32.0))
    lx = (x > 40) & (x < 80) & (y > 150) & (y < 230)
    ly = (x > 40) & (x < 130) & (y > 200) & (y < 230)
    h = np.where(lx | ly, 1.0, h)
    # smooth emboss edges a little
    gx = np.gradient(h, axis=1)
    gy = np.gradient(h, axis=0)
    strength = 6.0
    nx = -gx * strength
    ny = gy * strength   # DirectX: green = -Y slope
    nz = np.ones_like(h)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx / norm, ny / norm, nz / norm], axis=-1)
    out = np.clip((rgb * 0.5 + 0.5) * 255, 0, 255).astype(np.uint8)
    img = np.dstack([out, np.full((SIZE, SIZE), 255, np.uint8)])
    return Image.fromarray(img, "RGBA")


def cutout_rails() -> Image.Image:
    """Vertical guard bars: opaque bars, transparent gaps (alpha test)."""
    img = np.zeros((SIZE, SIZE, 4), np.uint8)
    img[:, :, :3] = (120, 126, 134)
    bar = SIZE // 8
    for i in range(8):
        x0 = i * bar + bar // 4
        x1 = i * bar + 3 * bar // 4
        img[:, x0:x1, 3] = 255
    # top and bottom rails solid
    img[0:bar // 2, :, 3] = 255
    img[SIZE - bar // 2:SIZE, :, 3] = 255
    return Image.fromarray(img, "RGBA")


def write_all(dest_dir: Path) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, img in (("checker_1m.png", checker()),
                      ("normal_probe.png", normal_probe()),
                      ("cutout_rails.png", cutout_rails())):
        p = dest_dir / name
        img.save(p)
        paths[name] = str(p)
    return paths


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    print(write_all(Path(args.out)))
