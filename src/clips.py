"""Turns a folder of PNG frames into a tile: gutters, an optional name label, a loop and a still.

  uv run --with-requirements src/live.py src/clips.py <frames> <tiles/name> [--label Shatter] [--gutter 12] [--fps 60] [--width 900] [--quality 60]
"""
import argparse, io
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageStat
from sculpture import INK, avif, width, write

ap = argparse.ArgumentParser(); ap.add_argument("frames"); ap.add_argument("out"); ap.add_argument("--label"); ap.add_argument("--gutter", type=int, default=0); ap.add_argument("--fps", type=float, default=60); ap.add_argument("--every", type=int, default=1, help="keep every nth frame"); ap.add_argument("--keys", type=int, default=15); ap.add_argument("--calm", type=float, default=0, help="where less than this changes per frame, drop every other frame")
ap.add_argument("--ends", type=int, help="the frames are named by their time in ms and may have gaps: the loop ends here"); ap.add_argument("--width", type=int); ap.add_argument("--below", type=int, default=0, help="clear rows added underneath"); ap.add_argument("--quality", type=int, default=60); ap.add_argument("--still", type=int, default=0); ap.add_argument("--size", type=int, default=30)
A = ap.parse_args(); files = sorted(Path(A.frames).glob("*.png")); chip = None
if A.label:
    s = A.size*2; w, h = round(width(A.label, s)) + s*2 + round(s*.55), round(s*1.9); chip = Image.new("RGB", (w, h), "#ffffff"); d = ImageDraw.Draw(chip); x = write(d, (round(s*.6), round(s*1.29)), A.label, s) + s*.28
    y = h*.5; k = s*.27; d.line([(x, y + k), (x + 2*k, y - k)], fill=INK, width=round(s*.1)); d.line([(x + k*.5, y - k), (x + 2*k, y - k), (x + 2*k, y + k*.5)], fill=INK, width=round(s*.1), joint="curve"); chip = chip.resize((w//2, h//2), Image.LANCZOS)
def tile(p):
    im = Image.open(p).convert("RGBA")
    if chip: im.paste(chip, (0, im.height - chip.height))
    if A.gutter: o = Image.new("RGBA", (im.width + 2*A.gutter, im.height + 2*A.gutter)); o.paste(im, (A.gutter, A.gutter)); im = o
    if A.below: o = Image.new("RGBA", (im.width, im.height + A.below)); o.paste(im); im = o
    return im.resize((A.width, round(im.height*A.width/im.width)), Image.LANCZOS) if A.width else im
ims = [tile(p) for p in files[::A.every]]; n = len(ims); keep = list(range(n))
if A.calm:      # full speed while things move, half speed while they hardly do
    small = [Image.alpha_composite(Image.new("RGBA", im.size, "#808080"), im).convert("RGB").resize((im.width//8, im.height//8), Image.BOX) for im in ims]
    change = [sum(ImageStat.Stat(ImageChops.difference(small[i], small[(i + 1) % n])).mean)/3 for i in range(n)]
    keep = [i for i in keep if i % 2 == 0 or max(change[(i + d) % n] for d in range(-9, 10)) > A.calm]
at = [round(i*A.every*1000/A.fps) for i in keep + [n]]; ims = [ims[i] for i in keep]; n = len(ims)
if A.ends: at = [int(p.stem) for p in files] + [A.ends]
Path(A.out + ".avif").write_bytes(avif(ims, [b - a for a, b in zip(at, at[1:])], A.quality, A.keys)); tile(files[A.still]).save(A.out + "-still.webp", quality=88, method=6)
print(A.out, n, "frames", round(Path(A.out + ".avif").stat().st_size/1e6, 2), "MB")
