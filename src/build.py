# /// script
# dependencies = ["fonttools", "brotli"]
# ///
"""Writes README.md and the buttons. Run: uv run src/build.py

What else is on the page, and what makes it:
  tiles/scene*              scene.py (Blender), then clips.py
  tiles/outcraft-design*    scene.py --solo design, then clips.py
  tiles/muscle-recovery*    scene.py --solo muscle, then clips.py
  tiles/shatter*, spiral*   recorded from the real Outcraft UI components, then clips.py
  the sculpture and stats   live.py, run by GitHub Actions, on the `live` branch

This file also holds the page's shared drawing: letters, type, colours and the tile layout.
"""
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tiles"
FONT = Path(__file__).with_name("geist.woff2")

INK, PAPER = "#0b0b0c", "#ffffff"
RED, BLUE, YELLOW, GREY, GREEN, PINK, LILAC = (
    "#ff4320", "#2433ff", "#ffd60a", "#e7e7e3", "#00c48c", "#ffb3cd", "#b8a6ff")
GUT = 8

def n(v, p=1):
    s = f"{v:.{p}f}"
    if "." in s: s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s

def smooth(v): v = max(0, min(1, v)); return v*v*v*(v*(6*v-15)+10)
def ramp(t, a, b): return smooth((t - a) / (b - a))
def shade(c, k): return "#" + "".join(f"{int(int(c[i:i+2], 16)*k):02x}" for i in (1, 3, 5))

# ---------------------------------------------------------------- type
_fonts = {}
def font(w):
    if w not in _fonts: _fonts[w] = instantiateVariableFont(TTFont(FONT), {"wght": w})
    return _fonts[w]

def text(s, x, y, size, w=600, track=-0.035, fill=INK):
    f = font(w); gs = f.getGlyphSet(); cmap = f.getBestCmap(); k = size / f["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=n); cx = x
    for ch in s:
        g = gs[cmap[ord(ch)]]; g.draw(TransformPen(pen, (k, 0, 0, -k, cx, y)))
        cx += g.width * k + size * track
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>'

# ---------------------------------------------------------------- the letters y and b, fitted to any box
K = .5523
def corner(x0, y0, x1, y1, horizontal_first):
    if horizontal_first: a, b = (x0 + (x1-x0)*K, y0), (x1, y1 - (y1-y0)*K)
    else: a, b = (x0, y0 + (y1-y0)*K), (x1 - (x1-x0)*K, y1)
    return f"C{n(a[0])} {n(a[1])} {n(b[0])} {n(b[1])} {n(x1)} {n(y1)}"

def metrics(w, h, k): return min(156*k, w*.33, h*.55 + 24*k), min(112*k, h*.185)

def letter_b(x, y, w, h, k=1):
    sx, sy = metrics(w, h, k); t = y + h*.33; r, b = x + w, y + h
    R = min(w*.5, (b-t)*.5, 210*k); i0, i1, j0, j1 = x+sx, r-sx, t+sy, b-sy
    ri = max(R-sx, 64*k); rx, ry = min(ri, (i1-i0)*.5), min(ri, (j1-j0)*.5)
    return (f"M{n(x)} {n(y)}L{n(i0)} {n(y)}L{n(i0)} {n(t)}L{n(r-R)} {n(t)}" + corner(r-R, t, r, t+R, True)
        + f"L{n(r)} {n(b-R)}" + corner(r, b-R, r-R, b, False) + f"L{n(x)} {n(b)}Z"
        + f"M{n(i0)} {n(j0)}L{n(i0)} {n(j1)}L{n(i1-rx)} {n(j1)}" + corner(i1-rx, j1, i1, j1-ry, True)
        + f"L{n(i1)} {n(j0+ry)}" + corner(i1, j0+ry, i1-rx, j0, False) + "Z")

def letter_y(x, y, w, h, k=1):
    sx, sy = metrics(w, h, k); xh = y + h*.67; r, b = x + w, y + h
    R = min(w*.5, h*.335, 210*k); i0, i1 = x+sx, r-sx; ri = max(R-sx, 64*k)
    rx, ry = min(ri, (i1-i0)*.5), min(ri, h*.23)
    R2 = min(R, b-xh); ry2 = max(min(ri, b-sy-xh), 0); rx2 = min(ry2, (i1-i0)*.5); tail = x + w*.07
    return (f"M{n(x)} {n(y)}L{n(i0)} {n(y)}L{n(i0)} {n(xh-sy-ry)}" + corner(i0, xh-sy-ry, i0+rx, xh-sy, False)
        + f"L{n(i1)} {n(xh-sy)}L{n(i1)} {n(y)}L{n(r)} {n(y)}L{n(r)} {n(b-R2)}" + corner(r, b-R2, r-R2, b, False)
        + f"L{n(tail)} {n(b)}L{n(tail)} {n(b-sy)}L{n(i1-rx2)} {n(b-sy)}" + corner(i1-rx2, b-sy, i1, b-sy-ry2, True)
        + f"L{n(i1)} {n(xh)}L{n(x+R)} {n(xh)}" + corner(x+R, xh, x, xh-R, True) + "Z")

# ---------------------------------------------------------------- the 3D scene's tiles, for scene.py
# name: front colour, back colour, axis it tumbles around, delay of its tumble, lift
CAST = {
    "yb":        (RED, YELLOW, "x", .0, 150),
    "originals": (YELLOW, PINK, "y", .3, 250),
    "ui":        (BLUE, RED, "y", .55, 90),
    "muscle":    (PINK, GREEN, "x", .8, 200),
    "design":    (GREEN, LILAC, "y", 1.05, 70),
    "kit":       (GREY, YELLOW, "x", 1.3, 140),
}
WIDE = dict(H=1080, pitch=57, yaw=-46, ts={"ui": 58, "yb": 0, "originals": 36, "muscle": 38, "design": 32, "kit": 32}, cs=25, at={
    "yb": (0, 0, 780, 440), "originals": (780, 0, 420, 440), "ui": (0, 440, 620, 640),
    "muscle": (620, 440, 580, 340), "design": (620, 780, 290, 300), "kit": (910, 780, 290, 300)})
TALL = dict(H=1640, pitch=43, yaw=-38, ts={"ui": 84, "yb": 0, "originals": 54, "muscle": 72, "design": 72, "kit": 54}, cs=43, at={
    "yb": (0, 0, 1200, 460), "ui": (0, 460, 720, 680), "originals": (720, 460, 480, 340), "kit": (720, 800, 480, 340),
    "design": (0, 1140, 480, 500), "muscle": (480, 1140, 720, 500)})


# ---------------------------------------------------------------- the page
SITE, GH = "https://outcraft-ui.vercel.app", "https://github.com/ybbb123"
REPO, LIVE = f"{GH}/ybbb123", "https://raw.githubusercontent.com/ybbb123/ybbb123/live"
COLOURS = [("red", RED, INK), ("blue", BLUE, PAPER), ("yellow", YELLOW, INK), ("green", GREEN, INK), ("pink", PINK, INK), ("lilac", LILAC, INK)]
LINKS = [("outcraft-ui", "Outcraft UI", GREY, INK, SITE), ("npm", "npm", GREY, INK, "https://www.npmjs.com/package/outcraft"), ("email", "Email", GREY, INK, "mailto:yuebo.dev@gmail.com")]
PHONE, STILL = "(max-width: 1011px)", "(prefers-reduced-motion: reduce)"

def svg(name, w, h, title, body):
    (OUT / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img"><title>{title}</title>{body}</svg>')
def box(w, h, colour): return f'<rect x="{GUT}" y="{GUT}" width="{w-2*GUT}" height="{h-2*GUT}" fill="{colour}"/>'
def lower(body): return f'<g transform="translate(0 {GUT})">{body}</g>'      # room above: the sculpture has no clear edge of its own
def arrow(x, y, s, colour): return f'<path fill="none" stroke="{colour}" stroke-width="{n(s*.18)}" d="M{n(x)} {n(y)}l{n(s)} {n(-s)}M{n(x+s*.2)} {n(y-s)}h{n(s*.8)}v{n(s*.8)}"/>'
def plus(x, y, s, colour): return f'<path fill="none" stroke="{colour}" stroke-width="{n(s*.18)}" d="M{n(x-s/2)} {n(y)}h{n(s)}M{n(x)} {n(y-s/2)}v{n(s)}"/>'

def buttons():
    for slug, colour, ink in COLOURS:
        label = slug.title(); svg(f"block-{slug}", 200, 96 + GUT, f"Place a {slug} block", lower(box(200, 96, colour) + text(label, 28, 59, 31, fill=ink) + plus(166, 48, 20, ink)))
        svg(f"block-{slug}-tall", 200, 200 + GUT, f"Place a {slug} block", lower(box(200, 200, colour) + text(label, 24, 168, 50, fill=ink) + plus(48, 56, 40, ink)))
    for slug, label, colour, ink, _ in LINKS:
        svg(slug, 400, 96, label, box(400, 96, colour) + text(label, 30, 59, 31, fill=ink) + arrow(350, 58, 20, ink)); svg(f"{slug}-tall", 400, 128, label, box(400, 128, colour) + text(label, 28, 79, 44, fill=ink))

def link(href, inner): return f'<a href="{href}">{inner}</a>'
def moving(name, width, alt, at="tiles"):
    """AVIF loops. Browsers without AVIF, and people who prefer less motion, get a still."""
    s = lambda media, file, kind: f'<source media="{media}" type="image/{kind}" srcset="{at}/{file}">'
    phone = s(f"{PHONE} and {STILL}", f"{name}-tall-still.webp", "webp"); loop = s(PHONE, f"{name}-tall.avif", "avif")
    return f'<picture>{phone}{s(STILL, f"{name}-still.webp", "webp")}{loop}<source type="image/avif" srcset="{at}/{name}.avif"><img align="top" width="{width}" src="{at}/{name}-still.webp" alt="{alt}"></picture>'
def fixed(name, width, alt, at="tiles"): return f'<picture><source media="{PHONE}" srcset="{at}/{name}-tall.svg"><img align="top" width="{width}" src="{at}/{name}.svg" alt="{alt}"></picture>'

def readme():
    rows = [
        link(SITE, moving("scene", "100%", "yb. A grid of six 3D tiles lifts off the page, turns in space and lands as one giant yb, then flips back. Outcraft UI: interfaces worth stopping for.")),
        link(f"{REPO}/issues?q=is%3Aissue+block", moving("sculpture", "98.67%", "Build this with me. A sculpture made of coloured blocks, placed one by one by visitors.", LIVE)),
        "".join(link(f"{REPO}/issues/new?title=block%3A%20{c}&body=Press%20the%20green%20button%20to%20drop%20your%20{c}%20block.", fixed(f"block-{c}", "16.66%", f"Place a {c} block")) for c, _, _ in COLOURS),
        "".join(link(href, fixed(slug, "33.33%", label)) for slug, label, _, _, href in LINKS),
        link(f"{SITE}/originals/shatter", moving("shatter", "50%", "Shatter, an Outcraft UI Original: glass breaks into shards and a new picture forms behind it.")) + link(f"{SITE}/originals/spiral-gallery", moving("spiral-gallery", "50%", "Spiral Gallery, an Outcraft UI Original: pictures wind around a slowly turning spiral.")),
        link(f"{GH}/Outcraft-Design", moving("outcraft-design", "50%", "Outcraft Design: a glass letter a, reshaped by its curve handles.")) + link(f"{GH}/Muscle-recovery-engine", moving("muscle-recovery", "50%", "Muscle Recovery, in research: a bundle of muscle fibres contracts and relaxes.")),
        fixed("stats", "100%", "Public contributions this year, pull requests, components, and npm downloads this month.", LIVE),
    ]
    (ROOT / "README.md").write_text("<p align=\"center\">" + "".join(rows) + "</p>\n")

def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"): old.unlink()
    buttons(); readme()

if __name__ == "__main__": main()
