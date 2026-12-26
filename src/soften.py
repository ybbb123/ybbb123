"""Softens the floor shadow of scene.py's frames and fades it out before the edge. The tiles stay exactly as rendered.

  uv run --with numpy --with pillow src/soften.py <frames> <out>
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

src, out = map(Path, sys.argv[1:3]); out.mkdir(parents=True, exist_ok=True)
for f in sorted(src.glob("*.png")):
    a = np.asarray(Image.open(f).convert("RGBA")).astype(np.float32)/255; h, w = a.shape[:2]
    solid = np.asarray(Image.open(src/"solid"/f"{f.stem}_solid.png").convert("L")).astype(np.float32)/255
    alpha = np.maximum(a[..., 3], solid); colour = a[..., :3]*a[..., 3:]
    shadow = np.where(solid < .996, (alpha - solid)/np.maximum(1 - solid, .004), 0).clip(0, 1)
    x, y = (np.minimum(np.arange(k), np.arange(k)[::-1])/(w*.10) for k in (w, h)); edge = np.clip(np.minimum.outer(y, x), 0, 1); edge = edge*edge*(3 - 2*edge)
    new = solid + (1 - solid)*np.clip(shadow - .03, 0, 1)*.62*edge
    rgb = np.where(new[..., None] > .002, colour/np.maximum(new, .002)[..., None], 0).clip(0, 1)*(solid > .002)[..., None]
    Image.fromarray((np.dstack([rgb, new])*255).round().astype(np.uint8)).save(out/f.name)
