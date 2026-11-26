"""Render two small-multiple raster maps: where residents are within 500 m of an Amazon-owned
locker, and of a DHL Group machine. One pixel = 1 km x 1 km (EPSG:3035). Transparent background
so the page can sit on a light or dark surface.
"""
import pathlib
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from build import RADII, load_grid, load_lockers  # noqa: E402
from siting import covered_mask  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "img"
PX = 1000
COLORS = {"amazon": (42, 120, 214), "dhl_group": (194, 71, 122)}
BASE = (128, 134, 140)


def main():
    lockers, _ = load_lockers()
    grid, _ = load_grid()
    xy = grid[["x", "y"]].values
    pop = grid["pop"].values.astype(float)
    x0, y1 = xy[:, 0].min(), xy[:, 1].max()
    col = ((xy[:, 0] - x0) // PX).astype(int)
    row = ((y1 - xy[:, 1]) // PX).astype(int)
    w, h = col.max() + 1, row.max() + 1
    total = np.zeros((h, w))
    np.add.at(total, (row, col), pop)
    OUT.mkdir(parents=True, exist_ok=True)
    for key, owner in (("amazon", "Amazon"), ("dhl_group", "DHL Group")):
        pts = lockers[lockers.owner == owner][["x", "y"]].values
        m = covered_mask(xy, pts, 500)
        cov = np.zeros((h, w))
        np.add.at(cov, (row, col), pop * m)
        img = np.zeros((h, w, 4), dtype=np.uint8)
        has = total > 0
        img[has, :3] = BASE
        img[has, 3] = 60
        share = np.divide(cov, total, out=np.zeros_like(cov), where=has)
        c = share > 0
        img[c, :3] = COLORS[key]
        img[c, 3] = (175 + 80 * share[c]).astype(np.uint8)
        im = Image.fromarray(img)
        im.save(OUT / f"reach-{key}.png", optimize=True)
        print(key, im.size)


if __name__ == "__main__":
    main()
