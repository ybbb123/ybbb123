# /// script
# dependencies = ["fonttools", "brotli"]
# ///
"""Draws every tile in the README. Run: uv run src/build.py

The page is one 1200-unit canvas cut into tiles. Text is outlined from Geist, all
motion is SMIL (it runs inside <img> in every engine), and each tile also has a
still version for people who prefer reduced motion.
"""
from math import sin, cos, pi, radians
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tiles"
FONT = Path(__file__).with_name("geist.woff2")

INK, PAPER = "#0b0b0c", "#ffffff"
RED, BLUE, YELLOW, GREY, GREEN, PINK, LILAC = (
    "#ff4320", "#2433ff", "#ffd60a", "#e7e7e3", "#00c48c", "#ffb3cd", "#b8a6ff")
GUT = 8               # transparent half-gutter around every tile
EASE = "0.8 0 0.14 1"

n = lambda v: f"{v:.1f}".rstrip("0").rstrip(".").replace("-0", "0") if abs(v) < .05 else f"{v:.1f}".rstrip("0").rstrip(".")

# ---------------------------------------------------------------- type
_fonts = {}
def font(w):
    if w not in _fonts:
        _fonts[w] = instantiateVariableFont(TTFont(FONT), {"wght": w})
    return _fonts[w]

def text(s, x, y, size, w=600, track=-0.035, fill=INK):
    """Outlined text with kerning by tracking only. Returns (svg, width)."""
    f = font(w); gs = f.getGlyphSet(); cmap = f.getBestCmap(); k = size / f["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=n); cx = x
    for ch in s:
        g = gs[cmap[ord(ch)]]
        g.draw(TransformPen(pen, (k, 0, 0, -k, cx, y)))
        cx += g.width * k + size * track
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>', cx - x - size * track

def lines(rows, x, y, size, lead=1.02, **kw):
    return "".join(text(r, x, y + i * size * lead, size, **kw)[0] for i, r in enumerate(rows))

# ---------------------------------------------------------------- motion
class Tile:
    def __init__(self, w, h, bg, still):
        self.w, self.h, self.still, self.body = w, h, still, []
        self.add(f'<rect x="{GUT}" y="{GUT}" width="{w-2*GUT}" height="{h-2*GUT}" fill="{bg}"/>')
    def add(self, s): self.body.append(s)
    def anim(self, attr, vals, dur, times=None, ease=None, begin=0):
        if self.still: return ""
        t = f' keyTimes="{";".join(f"{v:.4g}" for v in times)}"' if times else ""
        e = f' calcMode="spline" keySplines="{";".join([ease]*(len(vals)-1))}"' if ease else ""
        b = f' begin="{begin:.3g}s"' if begin else ""
        return f'<animate attributeName="{attr}" dur="{dur}s"{b} repeatCount="indefinite" values="{";".join(vals)}"{t}{e}/>'
    def steps(self, attr, states, dur, hold=.45, shift=0):
        """Hold each state, ease to the next, loop. `shift` delays the move within its slot."""
        N = len(states); vals, times = [], []
        for i, s in enumerate(states):
            vals += [s, s]; times += [(i + shift) / N, (i + hold + shift) / N]
        vals += [states[0]]; times += [1]
        if shift: vals = [states[0]] + vals; times = [0] + times
        else: pass
        return self.anim(attr, vals, dur, times, EASE)
    def svg(self, title):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img">'
                f'<title>{title}</title><clipPath id="t"><rect x="{GUT}" y="{GUT}" width="{self.w-2*GUT}" height="{self.h-2*GUT}"/></clipPath>'
                f'<g clip-path="url(#t)">{"".join(self.body)}</g></svg>')

# ---------------------------------------------------------------- 1. yb
K = .5523
def corner(x0, y0, x1, y1, horizontal_first):
    """Quarter ellipse between two points."""
    if horizontal_first: c1, c2 = (x0 + (x1-x0)*K, y0), (x1, y1 - (y1-y0)*K)
    else: c1, c2 = (x0, y0 + (y1-y0)*K), (x1 - (x1-x0)*K, y1)
    return f"C{n(c1[0])} {n(c1[1])} {n(c2[0])} {n(c2[1])} {n(x1)} {n(y1)}"

def metrics(w, h):
    sx, sy = min(156, w * .33, h * .55 + 24), min(112, h * .185)
    return sx, sy

def letter_b(x, y, w, h):
    sx, sy = metrics(w, h); t = y + h * .33; r, b = x + w, y + h
    R = min((w) * .5, (b - t) * .5, 210); rx = ry = max(R - sx, 64)
    ix0, ix1, iy0, iy1 = x + sx, r - sx, t + sy, b - sy
    rx = min(rx, (ix1 - ix0) * .5); ry = min(ry, (iy1 - iy0) * .5)
    return (f"M{n(x)} {n(y)}L{n(x+sx)} {n(y)}L{n(x+sx)} {n(t)}L{n(r-R)} {n(t)}" + corner(r-R, t, r, t+R, True)
        + f"L{n(r)} {n(b-R)}" + corner(r, b-R, r-R, b, False) + f"L{n(x)} {n(b)}Z"
        + f"M{n(ix0)} {n(iy0)}L{n(ix0)} {n(iy1)}L{n(ix1-rx)} {n(iy1)}" + corner(ix1-rx, iy1, ix1, iy1-ry, True)
        + f"L{n(ix1)} {n(iy0+ry)}" + corner(ix1, iy0+ry, ix1-rx, iy0, False) + "Z")

def letter_y(x, y, w, h):
    sx, sy = metrics(w, h); xh = y + h * .67; r, b = x + w, y + h
    R = min(w * .5, h * .335, 210); ix0, ix1 = x + sx, r - sx
    ri = max(R - sx, 64); rx, ry = min(ri, (ix1-ix0)*.5), min(ri, h * .23)
    R2 = min(R, b - xh); ry2 = max(min(ri, b - sy - xh), 0); rx2 = min(ry2, (ix1-ix0)*.5)
    tail = x + w * .07
    return (f"M{n(x)} {n(y)}L{n(ix0)} {n(y)}L{n(ix0)} {n(xh-sy-ry)}" + corner(ix0, xh-sy-ry, ix0+rx, xh-sy, False)
        + f"L{n(ix1)} {n(xh-sy)}L{n(ix1)} {n(y)}L{n(r)} {n(y)}L{n(r)} {n(b-R2)}" + corner(r, b-R2, r-R2, b, False)
        + f"L{n(tail)} {n(b)}L{n(tail)} {n(b-sy)}L{n(ix1-rx2)} {n(b-sy)}" + corner(ix1-rx2, b-sy, ix1, b-sy-ry2, True)
        + f"L{n(ix1)} {n(xh)}L{n(x+R)} {n(xh)}" + corner(x+R, xh, x, xh-R, True) + "Z")

def hero(still, mobile):
    W, H = 1200, 900 if mobile else 640
    t = Tile(W, H, RED, still); pad, gap = GUT + 26, 22
    iw = W - 2*pad - gap
    # (row heights, where each row splits between y and b)
    states = [((0, 1, 0), (.50, .50, .50)),
              ((.33, .34, .33), (.22, .78, .22)),
              ((.62, .19, .19), (.70, .30, .70)),
              ((.08, .22, .70), (.86, .14, .58)),
              ((.20, .60, .20), (.14, .20, .86)),
              ((.44, .12, .44), (.36, .50, .64))]
    for row in range(3):
        for col, draw in enumerate((letter_y, letter_b)):
            ds = []
            for hs, ss in states:
                g = 0 if 0 in hs else gap; ih = H - 2*pad - 2*g
                y = pad + sum(hs[:row]) * ih + row * g; h = hs[row] * ih; a = ss[row] * iw
                ds.append(draw(pad, y, a, h) if col == 0 else draw(pad + a + gap, y, iw - a, h))
            t.add(f'<path fill="{INK}" d="{ds[0]}">{t.steps("d", ds, 15, .42)}</path>')
    return t.svg("yb")

# ---------------------------------------------------------------- 2. Outcraft UI
def smooth(v): v = max(0, min(1, v)); return v*v*v*(v*(6*v-15)+10)

def ui(still, mobile):
    W = H = 800; t = Tile(W, H, BLUE, still); N = 48
    cx, cy, scale = 400, 420 if mobile else 432, 246
    def camera(f):
        """0 = flat page, 1 = tipped back and pulled apart."""
        up = smooth((f - .10) / .24) * (1 - smooth((f - .78) / .20))
        return up, radians(60) * up, radians(-38 + 26 * smooth((f - .2) / .7)) * up**2.2
    def project(u, v, z, f):
        up, pitch, yaw = camera(f)
        z = z * .30 * up - .28 * up
        x, y = u*cos(yaw) - v*sin(yaw), u*sin(yaw) + v*cos(yaw)
        y, d = y*cos(pitch) - z*sin(pitch), y*sin(pitch) + z*cos(pitch)
        p = 1 / (1 - d * .17)
        return cx + x*p*scale, cy + y*p*scale - 34*sin(pi*up) - 14*up
    def poly(pts, z, fill, extra=""):
        frame = lambda f: "M" + "L".join(f"{n(a)} {n(b)}" for a, b in (project(u, v, z, f) for u, v in pts)) + "Z"
        t.add(f'<path fill="{fill}"{extra} d="{frame(.55 if still else 0)}">{t.anim("d", [frame(i/N) for i in range(N+1)], 11)}</path>')
    def posts(pts, z0, z1):
        def frame(f):
            return "".join("M%s %sL%s %s" % tuple(map(n, (*project(u, v, z0, f), *project(u, v, z1, f)))) for u, v in pts)
        t.add(f'<path fill="none" stroke="#fff" stroke-width="2" stroke-opacity=".75" d="{frame(.55 if still else 0)}">{t.anim("d", [frame(i/N) for i in range(N+1)], 11)}</path>')
    rect = lambda x, y, w, h: [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
    def pill(x, y, w, h, k=7):
        r = h/2; a = [(x+w-r + r*sin(pi*i/k), y+r - r*cos(pi*i/k)) for i in range(k+1)]
        return a + [(x+r - r*sin(pi*i/k), y+r + r*cos(pi*i/k)) for i in range(k+1)]
    poly(rect(-1.12, -.92, 2.24, 1.84), 0, PAPER)
    for i, (x, w) in enumerate(((-1.02, .34), (.46, .16), (.68, .16), (.90, .12))): poly(rect(x, -.83, w, .045), .25, INK)
    hero_ = rect(-1.02, -.70, 2.04, .82); posts(hero_, 0, .9); poly(hero_, .9, RED)
    for x, y, w in ((-.92, -.58, 1.16), (-.92, -.40, .82)): posts([(x, y+.12), (x+w, y+.12)], .9, 1.5); poly(rect(x, y, w, .12), 1.5, PAPER)
    btn = pill(-.92, -.14, .46, .16); posts([(-.84, -.06), (-.54, -.06)], .9, 1.6); poly(btn, 1.6, INK)
    ball = [(.62 + .27*cos(2*pi*i/22), -.29 + .27*sin(2*pi*i/22)) for i in range(22)]
    posts([(.36, -.29), (.88, -.29), (.62, -.03)], .9, 2.1); poly(ball, 2.1, YELLOW)
    cards = ((-1.02, YELLOW), (-.32, PINK), (.38, GREEN))
    for x, c in cards:
        r = rect(x, .20, .64, .62); posts(r, 0, 1.15); poly(r, 1.15, c)
    poly(pill(-.92, .30, .30, .15), 1.55, INK); poly(pill(-.755, .315, .12, .12), 1.66, PAPER)
    for y, w in ((.60, .42), (.69, .28)): poly(rect(-.92, y, w, .045), 1.4, INK)
    poly(rect(-.22, .50, .44, .03), 1.5, INK); poly([(.06 + .06*cos(2*pi*i/16), .515 + .06*sin(2*pi*i/16)) for i in range(16)], 1.62, RED)
    for i, h in enumerate((.18, .30, .24, .40)): poly(rect(.48 + i*.115, .74 - h, .08, h), 1.45, INK)
    a, b = (92, 45) if mobile else (76, 31)
    t.add(text("Outcraft UI", 34, GUT + 26 + a*.72, a, fill=PAPER)[0])
    t.add(text("Interfaces worth stopping for.", 36, H - 38, b, w=500, track=-.02, fill=PAPER)[0])
    low = max(project(u, v, 0, i/200)[1] for i in range(201) for u, v in rect(-1.12, -.92, 2.24, 1.84))
    assert low < H - 38 - b, f"page reaches the caption: {low:.0f}"
    return t.svg("Outcraft UI: interfaces worth stopping for")

# ---------------------------------------------------------------- 3. eighteen Originals, eighteen bars
def originals(still, mobile):
    t = Tile(400, 400, YELLOW, still); N = 18; s = 45 if mobile else 40
    t.add(text("18 Originals", 32, GUT + 24 + s*.72, s)[0])
    rot = "" if still else '<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="36s" repeatCount="indefinite"/>'
    bars = []
    for i in range(N):
        L = lambda f: 88 + 46 * sin(2*pi*(f + 2*i/N)) + 10 * sin(2*pi*(2*f + 3*i/N))
        vals = [n(L(k/24)) for k in range(25)]
        bars.append(f'<line x1="26" x2="{vals[0]}" transform="rotate({i*20})">{t.anim("x2", vals, 4.5)}</line>')
    t.add(f'<g transform="translate(200 236)"><g stroke="{INK}" stroke-width="13">{rot}{"".join(bars)}</g></g>')
    return t.svg("18 Originals")

# ---------------------------------------------------------------- 4. thirty-five components, thirty-five dots
def kit(still, mobile):
    t = Tile(400, 400, GREY, still); s = 45 if mobile else 40
    t.add(text("35 Components", 32, GUT + 24 + s*.72, s)[0])
    maps = ["###.###" "..#.#.." "###.###" "..#...#" "###.###",
            "#######" "#######" "#######" "#######" "#######",
            ".#.#.#." "#.#.#.#" ".#.#.#." "#.#.#.#" ".#.#.#.",
            "#.#.###" "#.#..#." "#.#..#." "#.#..#." "###.###",
            "..###.." ".#...#." "#..#..#" ".#...#." "..###.."]
    for r in range(5):
        for c in range(7):
            i = r*7 + c; rs = ["21" if m[i] == "#" else "4.5" for m in maps]
            t.add(f'<circle cx="{n(56 + c*48)}" cy="{n(142 + r*49)}" r="{rs[0]}" fill="{INK}">{t.steps("r", rs, 12.5, .5, (c + r) * .028)}</circle>')
    return t.svg("35 components")

def counts(still, mobile):
    """The two square tiles as one image. GitHub pads floated images by 20px, so the
    page is built from inline rows, and a tile can only span rows beside a stack."""
    a, b = originals(still, mobile), kit(still, mobile).replace('id="t"', 'id="u"').replace("url(#t)", "url(#u)")
    b = b.replace("<svg ", '<svg y="400" ', 1).replace("<title>35 components</title>", "")
    a = a.replace('viewBox="0 0 400 400" width="400" height="400"', 'viewBox="0 0 400 800" width="400" height="800"', 1)
    a = a.replace("<title>18 Originals</title>", "<title>18 Originals, 35 components</title>")
    return a.removesuffix("</svg>") + b + "</svg>"

# ---------------------------------------------------------------- 5. Outcraft Design
def design(still, mobile):
    W, H = 500, 600 if mobile else 560; t = Tile(W, H, GREEN, still)
    base, k = (392 if mobile else 372), .56
    def glyph(w):
        f = font(w); gs = f.getGlyphSet(); g = gs["a"]
        pen = DecomposingRecordingPen(gs); g.draw(pen)
        s = 560 / f["head"].unitsPerEm; ox = W/2 - g.width * s / 2
        P = lambda p: (ox + p[0]*s, base - p[1]*s)
        d, on, off, hand, cur = "", [], [], "", None
        for op, a in pen.value:
            pts = [P(p) for p in a if p]
            if op == "moveTo": cur = pts[0]; d += f"M{n(cur[0])} {n(cur[1])}"; on.append(cur)
            elif op == "lineTo": cur = pts[0]; d += f"L{n(cur[0])} {n(cur[1])}"; on.append(cur)
            elif op == "qCurveTo":
                ctrl, end = pts[:-1], pts[-1]
                for i, c in enumerate(ctrl):
                    e = end if i == len(ctrl)-1 else ((c[0]+ctrl[i+1][0])/2, (c[1]+ctrl[i+1][1])/2)
                    d += f"Q{n(c[0])} {n(c[1])} {n(e[0])} {n(e[1])}"
                    hand += f"M{n(cur[0])} {n(cur[1])}L{n(c[0])} {n(c[1])}L{n(e[0])} {n(e[1])}"
                    off.append(c); cur = e
                on.append(end)
            else: d += "Z"
        sq = "".join(f"M{n(x-5)} {n(y-5)}h10v10h-10z" for x, y in on)
        ci = "".join(f"M{n(x-4)} {n(y)}l4 -4l4 4l-4 4z" for x, y in off)
        return d, hand, sq, ci
    ws = [900, 100, 500, 200]; gl = [glyph(w) for w in ws]
    f = font(400); s = 560 / f["head"].unitsPerEm
    for v in (0, f["OS/2"].sxHeight): t.add(f'<path stroke="{INK}" stroke-width="1.5" d="M{GUT} {n(base - v*s)}H{W-GUT}"/>')
    for j, style in enumerate((f'fill="{INK}"', 'fill="none" stroke="#fff" stroke-width="1.6"', 'fill="#fff"', f'fill="#fff"')):
        ds = [g[j] for g in gl]
        t.add(f'<path {style} d="{ds[0]}">{t.steps("d", ds, 11, .34)}</path>')
    a, b = (72, 45) if mobile else (54, 29)
    if mobile: t.add(lines(["Outcraft", "Design"], 32, H - 38 - a, a, 1))
    else:
        t.add(text("Outcraft Design", 33, H - 82, a)[0]); t.add(text("Taste, installable.", 35, H - 38, b, w=500, track=-.02)[0])
    return t.svg("Outcraft Design")

# ---------------------------------------------------------------- 6. Muscle Recovery Engine
def muscle(still, mobile):
    W, H = 700, 600 if mobile else 560; t = Tile(W, H, PINK, still); N, F = 40, 40
    cy = 330 if mobile else 318
    def squeeze(f): return smooth(f / .22) * (1 - smooth((f - .34) / .56))
    def fibre(i, f):
        q = squeeze(f); a = 2*pi*(i/N) + 2*pi*(4/N)*f
        belly, tendon = (58 + 74*q) * sin(a), (13 - 2*q) * sin(a)
        x0, x1 = 90 + 95*q, 610 - 95*q; mid = (x0+x1)/2 - 14; reach = (x1-x0) * (.20 + .06*q)
        lean = 26 * cos(a)
        return (f"M0 {n(cy+tendon)}L{n(x0-50)} {n(cy+tendon)}C{n(x0+reach*.55)} {n(cy+tendon)} {n(mid-reach+lean)} {n(cy+belly)} {n(mid+lean)} {n(cy+belly)}"
                f"C{n(mid+reach+lean)} {n(cy+belly)} {n(x1-reach*.55)} {n(cy+tendon)} {n(x1+50)} {n(cy+tendon)}L{W} {n(cy+tendon)}")
    tone = t.anim("stroke", ["#ff4320", "#d4001a", "#d4001a", "#ff4320", "#ff4320"], 7, [0, .2, .36, .85, 1])
    t.add(f'<g fill="none" stroke="{"#d4001a" if still else RED}" stroke-width="3.2">{tone}')
    for i in range(N):
        t.add(f'<path d="{fibre(i, .28 if still else 0)}">{t.anim("d", [fibre(i, k/F) for k in range(F+1)], 7)}</path>')
    t.add("</g>")
    a, b = (72, 45) if mobile else (54, 29)
    t.add(lines(["Muscle Recovery", "Engine"], 33, GUT + 26 + a*.72, a, 1))
    rows = ["How muscles recover,", "simulated. In research."] if mobile else ["How muscles recover, simulated. In research."]
    t.add(lines(rows, 35, H - 38 - (len(rows)-1)*b*1.1, b, 1.1, w=500, track=-.02))
    return t.svg("Muscle Recovery Engine, in research")

# ---------------------------------------------------------------- 7. who is Json
def json_(still, mobile):
    W, H = 1200, 300 if mobile else 240; t = Tile(W, H, LILAC, still)
    size = 104; y = H/2 + size*.27; dur, slot = 13.5, 3
    phrases = ["who is Json", "“name”: “yb”".replace("“", '"').replace("”", '"'), '"makes": "interfaces"']
    made = [text(p, 0, y, size, w=600) for p in phrases]; ws = [w for _, w in made]
    shut, gap = 6, 30
    # braces: closed, open on phrase i, closed, ...
    def track(value):
        vals, times = [], []
        for i in range(slot):
            for f, open_ in ((0, 0), (.06, 0), (.26, 1), (.80, 1), (1, 0)):
                if f == 0 and i: continue
                vals.append(n(value(i, open_))); times.append((i + f) / slot)
        return vals, times
    half = lambda i, o: (ws[i]/2 + gap) * o + shut * (1 - o)
    view = lambda i, o: (ws[i]/2 + gap) * o
    _, bw = text("{", 0, y, size)
    def moving(ch, fn):
        g, _ = text(ch, 0, y, size); vals, times = track(fn)
        an = "" if still else (f'<animateTransform attributeName="transform" type="translate" dur="{dur}s" repeatCount="indefinite" calcMode="spline" '
             f'values="{";".join(v + " 0" for v in vals)}" keyTimes="{";".join(f"{v:.4g}" for v in times)}" keySplines="{";".join([EASE]*(len(vals)-1))}"/>')
        t.add(f'<g transform="translate({n(fn(0, 1))} 0)">{g}{an}</g>')
    xv, xt = track(lambda i, o: 600 - view(i, o)); wv, wt = track(lambda i, o: 2*view(i, o))
    t.add(f'<clipPath id="w"><rect x="{n(600-view(0,1))}" y="0" width="{n(2*view(0,1))}" height="{H}">{t.anim("x", xv, dur, xt, EASE)}{t.anim("width", wv, dur, wt, EASE)}</rect></clipPath><g clip-path="url(#w)">')
    for i, (g, w) in enumerate(made):
        if still and i: continue
        on = ["1" if k == i else "0" for k in range(slot)]
        vis = "" if still else f'<animate attributeName="opacity" dur="{dur}s" repeatCount="indefinite" calcMode="discrete" values="{";".join(on)}" keyTimes="{";".join(f"{k/slot:.4g}" for k in range(slot))}"/>'
        t.add(f'<g opacity="{1 if i == 0 else 0}"><g transform="translate({n(600 - w/2)} 0)">{g}</g>{vis}</g>')
    t.add("</g>")
    moving("{", lambda i, o: 600 - half(i, o) - bw); moving("}", lambda i, o: 600 + half(i, o))
    return t.svg("who is Json")

# ---------------------------------------------------------------- write
SITE, GH = "https://outcraft-ui.vercel.app", "https://github.com/ybbb123"
TILES = [
    ("yb", hero, "100%", f"{GH}?tab=repositories", "yb"),
    ("outcraft-ui", ui, "66.66%", SITE, "Outcraft UI. Interfaces worth stopping for. A web page tips back into space and its layers float apart."),
    ("counts", counts, "33.33%", f"{SITE}/originals", "18 Originals and 35 components. Eighteen bars turn like a sun; thirty-five dots spell out 35, then UI."),
    ("outcraft-design", design, "41.66%", f"{GH}/Outcraft-Design", "Outcraft Design. Taste, installable. A letter a changing weight with its curves exposed."),
    ("muscle-recovery-engine", muscle, "58.33%", f"{GH}/Muscle-recovery-engine", "Muscle Recovery Engine. How muscles recover, simulated. In research. A muscle made of fibres contracts and relaxes."),
    ("json", json_, "100%", GH, "who is Json"),
]

def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"): old.unlink()
    html = []
    for name, draw, width, href, alt in TILES:
        for suffix, still, mobile in (("", 0, 0), ("-still", 1, 0), ("-mobile", 0, 1), ("-mobile-still", 1, 1)):
            (OUT / f"{name}{suffix}.svg").write_text(draw(still, mobile))
        src = lambda media, s: f'<source media="{media}" srcset="tiles/{name}{s}.svg">'
        html.append(f'<a href="{href}"><picture>'
            + src("(max-width: 1011px) and (prefers-reduced-motion: reduce)", "-mobile-still")
            + src("(prefers-reduced-motion: reduce)", "-still") + src("(max-width: 1011px)", "-mobile")
            + f'<img align="top" width="{width}" src="tiles/{name}.svg" alt="{alt}"></picture></a>')
    (ROOT / "README.md").write_text("<p>" + "".join(html) + "</p>\n")
    for p in sorted(OUT.glob("*.svg")): print(f"{p.stat().st_size/1024:7.1f} KB  {p.name}")

main()
