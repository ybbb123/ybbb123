# /// script
# dependencies = ["fonttools", "brotli", "numpy", "skia-pathops", "pillow"]
# ///
"""Draws the 3D scene as an animated SVG. Run: uv run src/draw.py [--tall] [--from 5.9 --to 8.9] [--out file.svg]

Everything is posed in 3D from a time t, seen through a real perspective camera, and written as outlines that move.
Nothing is a picture, so it is sharp on any screen and the browser draws it at the screen's own speed.
"""
import argparse, json, re
from math import sin, cos, pi, radians, degrees, hypot, exp
from pathlib import Path
import numpy as np
import build as B

T, U, TH = 18.0, 100, .36              # loop length, design units per 3D unit, slab thickness
UP, DOWN, TUMBLE, POSTER, FLIP = (1.5, 4.3), (9.7, 12.0), (5.7, .85, 2.6), (12.0, 13.0), (13.9, .62, 1.8)
REST = 2                               # how far the far side's letters may stand out unseen while everything lies flat
MORPH = POSTER[0] - .1, POSTER[1] + .1   # when the big letters change width
TURNED = FLIP[0] + 1.3*FLIP[1] + FLIP[2]
FPS = 62.5; TOL = .28                    # times looked at per second (1250 a loop, so that each is a round share of it), and how far (in picture units) a shape may stray between keys
ramp, smooth = B.ramp, B.smooth
def up(t): return ramp(t, *UP)*(1 - ramp(t, *DOWN))
def turn(p, r=.3):
    """How far a tile has turned: it gathers speed, turns evenly, and slows down, so its fastest moment is only 1.4 times its average speed."""
    if p <= 0 or p >= 1: return float(p >= 1)
    if p > .5: return 1 - turn(1 - p, r)
    x = p/r; return (r*x**4*(x*x - 3*x + 2.5) if p < r else p - r/2)/(1 - r)
def tumble(t, delay): a, k, d = TUMBLE; return pi*turn((t - a - delay*k)/d)
def unflip(t, delay): a, k, d = FLIP; return pi*turn((t - a - delay*k)/d)
_p = np.linspace(0, 1, 2001); _q = np.array([smooth(v) for v in _p])
def filmed(t, delay):
    """When the render, which turned the tiles along another curve, shows the tile leaning as it does at time t: its light is taken from there."""
    for a, k, d in (TUMBLE, FLIP):
        p = (t - a - delay*k)/d
        if 0 < p < 1: return a + delay*k + d*float(np.interp(turn(p), _q, _p))
    return t
def depth(t): return -7*ramp(t, FLIP[0] - .25, FLIP[0] + .55)*(1 - ramp(t, TURNED - .6, TURNED + .3))
def lerp(a, b, k): return a + (b - a)*k
# The pace: how many times longer each half second of the scene lasts on screen, found by search so that no edge moves fast or changes speed suddenly.
PACE = (0.96, 0.96, 0.95, 0.98, 1.14, 1.43, 1.66, 1.48, 1.18, 0.99, 0.97, 0.93, 0.85, 1.04, 1.37, 1.31, 1.34, 1.08, 0.87, 0.93, 1.17, 1.29, 1.17, 1.01, 0.96, 0.96, 1.0, 0.97, 0.91, 1.29, 2.06, 1.81, 1.15, 0.9, 0.97, 0.96)
def _pace(t):
    """A smooth curve through the values above, round and round."""
    x = np.asarray(t)*2; i = np.floor(x).astype(int); f = x - i; a, b, c, e = (np.log(PACE)[(i + m) % len(PACE)] for m in (-1, 0, 1, 2)); return np.exp(b + f/2*(c - a + f*(2*a - 5*b + 4*c - e + f*(3*(b - c) + e - a))))
_t = np.linspace(0, T, 18001); _r = np.concatenate(([0], np.cumsum(_pace(_t[:-1] + T/36000)*T/18000)))
LOOP = float(round(_r[-1])); _r *= LOOP/_r[-1]      # how long the loop lasts on screen
def shown_at(t): return np.interp(t, _t, _r)      # when the scene's time t is on screen
def scene_at(r): return np.interp(r, _r, _t)
def rot(a, axis):
    c, s = cos(a), sin(a)
    return np.array({"X": [[1, 0, 0], [0, c, -s], [0, s, c]], "Y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "Z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])

# ---------------------------------------------------------------- colour
def lin(h): c = np.array([int(h[i:i+2], 16)/255 for i in (1, 3, 5)]) if isinstance(h, str) else np.asarray(h, float)/255; return np.where(c <= .04045, c/12.92, ((c + .055)/1.055)**2.4)
def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= .0031308, c*12.92, 1.055*c**(1/2.4) - .055)*255
def smooth_all(x): x = np.clip(x, 0, 1); return x*x*(3 - 2*x)
def hexed(c): return "#" + "".join(f"{int(round(min(255, max(0, v)))):02x}" for v in c)

# ---------------------------------------------------------------- outlines: a string of commands and an array of points
def parse(d, w=0, h=0):
    """An SVG path as (commands, points) in 3D units, centred on the tile."""
    ops, pts, cur, op = "", [], None, None; tok = re.findall(r"[MLHVCQZ]|-?\d*\.?\d+", d); i = 0
    while i < len(tok):
        if tok[i].isalpha(): op = tok[i]; i += 1
        if op == "Z": ops += "Z"; op = None; continue
        k = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4}[op]; v = [float(x) for x in tok[i:i+k]]; i += k
        if op == "H": v = [v[0], cur[1]]
        if op == "V": v = [cur[0], v[0]]
        if op == "Q": q, e = v[:2], v[2:]; v = [cur[0] + (q[0]-cur[0])*2/3, cur[1] + (q[1]-cur[1])*2/3, e[0] + (q[0]-e[0])*2/3, e[1] + (q[1]-e[1])*2/3, *e]
        ops += "M" if op == "M" else "C" if op in "CQ" else "L"; pts += [v[j:j+2] for j in range(0, len(v), 2)]; cur = v[-2:]
        if op == "M": op = "L"
    p = np.array(pts, float).reshape(-1, 2); return ops, np.column_stack(((p[:, 0] - w/2)/U, (h/2 - p[:, 1])/U))
def segments(ops):
    """Every edge as the indices of its points, closing edges included."""
    out, i, start, cur = [], 0, 0, 0
    for o in ops:
        if o == "M": start = cur = i; i += 1
        elif o == "L": out.append((cur, i)); cur = i; i += 1
        elif o == "C": out.append((cur, i, i+1, i+2)); cur = i + 2; i += 3
        elif o == "Z" and cur != start: out.append((cur, start))
    return out
def at(p, z): return np.column_stack((p, np.full(len(p), z)))
def quad(x0, y0, x1, y1): return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
G = 5                                  # steps of the grid per picture unit: a point is never more than a tenth of a unit from its true place
RECT = "MLLLZ"; K = B.K                 # K: how far a curve's handles reach to make a quarter circle

# ---------------------------------------------------------------- what is on each front
class Part:
    """kind: fill (ops, points in 3D), wall (ops, flat outline, its bottom and top), discs, tubes (standing discs), line, words."""
    def __init__(s, kind, colour, **kw): s.kind, s.colour, s.op, s.gain, s.flat = kind, colour, kw.pop("op", None), kw.pop("gain", 1), kw.pop("away", True); s.__dict__.update(kw)
def between(states, t, dur, hold, shift=0):
    n = len(states); p = ((t/dur)*n - shift) % n; i = int(p); return i, (i + 1) % n, smooth(max(0, (p - i - hold)/(1 - hold)))
def joined(parts):
    """Ties a raised shape's shadow and sides to its face, so that they can follow it instead of each being written down in full."""
    face = parts[-1]; face.wall = parts[-2]; parts[-2].face = face
    if len(parts) > 2: parts[0].of = face
    return parts
SUN = np.array((.55, -.5))             # which way small shadows fall, per unit of height
def raised(ops, outline, z0, z1, colour, shade=.20, edge=True):
    f = lambda v: v if callable(v) else (lambda t: v); z0, z1 = f(z0), f(z1)
    out = [Part("fill", "#000000", ops=ops, pts=lambda t: at(outline(t) + SUN*z1(t), .001), op=shade, away=False)] if shade else []
    return joined(out + [Part("wall", colour, ops=ops, pts=outline, z0=z0, z1=z1, gain=.55), Part("fill", colour, ops=ops, pts=lambda t: at(outline(t), z1(t)), edge=edge)])
def merged(shapes, colour, shade=0, edge=True):
    """Raised shapes of one colour that never cross, as one: shapes are (ops, outline, bottom, top)."""
    f = lambda v: v if callable(v) else (lambda t: v); shapes = [(o, l, f(a), f(b)) for o, l, a, b in shapes]; ops = "".join(q[0] for q in shapes); cat = lambda g: lambda t: np.concatenate([g(q, t) for q in shapes]); n = [len(q[1](0.)) for q in shapes]
    out = [Part("fill", "#000000", ops=ops, pts=cat(lambda q, t: at(q[1](t) + SUN*q[3](t), .001)), op=shade, away=False)] if shade else []
    level = lambda m: lambda t: np.concatenate([np.full(k, q[m](t), float) for q, k in zip(shapes, n)])
    return joined(out + [Part("wall", colour, ops=ops, pts=cat(lambda q, t: q[1](t)), z0=level(2), z1=level(3), gain=.55), Part("fill", colour, ops=ops, pts=cat(lambda q, t: at(q[1](t), q[3](t))), edge=edge)])
def words(s, x, y, size, tw, th, colour=B.INK, w=600, track=-.035):
    f = B.font(w); gs = f.getGlyphSet(); cmap = f.getBestCmap(); k = size/f["head"].unitsPerEm; out = []; cx = x
    bits = []
    for word in s.split(" "):
        if bits and len(bits[-1]) + len(word) < 11*36/size: bits[-1] += " " + word
        else: bits.append(word)
    for word in bits:
        wide = sum(gs[cmap[ord(c)]].width*k + size*track for c in word); mx, my = cx + wide/2, y - size*.35
        d = re.search(r' d="([^"]*)"', B.text(word, -wide/2, size*.35, size, w=w, track=track))[1]
        out.append(Part("words", colour, d=d, mid=np.array(((mx - tw/2)/U, (th/2 - my)/U, .016)), away=False)); cx += wide + gs["space"].width*k + size*track
    return out

def face_yb(w, h, ts, cs):
    pad, gap, k = w*.034, w*.02, min(w/1184, h/600); iw = w - 2*pad - gap; out = []
    S = [((0, 1, 0), (.50,)*3), ((.33, .34, .33), (.22, .78, .22)), ((.62, .19, .19), (.70, .30, .70)),
         ((.08, .22, .70), (.86, .14, .58)), ((.20, .60, .20), (.14, .20, .86)), ((.44, .12, .44), (.36, .50, .64))]
    for row in range(3):
        for col, draw in enumerate((B.letter_y, B.letter_b)):
            ds = []
            for hs, ss in S:
                gp = 0 if 0 in hs else gap; ih = h - 2*pad - 2*gp; y = pad + sum(hs[:row])*ih + row*gp; a = ss[row]*iw; hh = max(hs[row]*ih, .4)
                ops, p = parse(draw(pad, y, a, hh, k) if col == 0 else draw(pad+a+gap, y, iw-a, hh, k), w, h); ds.append((p, hs[row]))
            def outline(t, ds=ds):
                i, j, q = between(S, t, T, .38); p = lerp(ds[i][0], ds[j][0], q); return p if lerp(ds[i][1], ds[j][1], q) > .002 else np.repeat(p[:1], len(p), 0)
            def high(t, ds=ds): i, j, q = between(S, t, T, .38); return .086*smooth(lerp(ds[i][1], ds[j][1], q)/.07)      # a row that closes sinks into the tile
            out.append((ops, outline, 0, high))
    return merged(out, "ink", .16)

def face_originals(w, h, ts, cs):
    n = 8; k = min(w - 40, h - ts - 56)/292; hub = np.array((0, -((h + ts + 18)/2 - h/2)/U)); hw = 20*k/U/2; out = words("8 Effects", 24, 22 + ts*.72, ts, w, h)
    def bar(t, i):
        q = (t/(T/3)) % 1; l = k*(100 + 40*sin(2*pi*(q + i/2))); e = -radians(i*360/n) - 2*pi*t/T
        return quad(26*k/U, -hw, l/U, hw) @ np.array([(cos(e), sin(e)), (-sin(e), cos(e))]) + hub, .06 + .26*(l/k - 32)/112
    B_ = lambda t: [bar(t, i) for i in range(n)]
    one = lambda t: (hub[None], np.array([19*k/U])); hub_, cap = [Part("tubes", B.PAPER, discs=one, z0=lambda t: 0., z1=lambda t: .2, gain=.62)], [Part("discs", B.PAPER, discs=one, z1=lambda t: .2)]
    out.append(Part("fill", "#000000", ops=RECT*n, pts=lambda t: np.concatenate([at(f + SUN*z, .001) for f, z in B_(t)]), op=.2, away=False)); out += hub_
    out.append(Part("wall", B.INK, ops=RECT*n, pts=lambda t: np.concatenate([f for f, _ in B_(t)]), z0=lambda t: 0., z1=lambda t: np.repeat([z for _, z in B_(t)], 4), gain=.55))
    out.append(Part("fill", B.INK, ops=RECT*n, pts=lambda t: np.concatenate([at(f, z) for f, z in B_(t)]), edge=True)); joined(out[-2:])
    # The bars nearest the camera stand in front of the hub, so their inner ends are laid over it once more; each grows in and out along itself, unseen.
    def near(t, i):
        e = -radians(i*360/n) - 2*pi*t/T; f, z = bar(t, i); f = f.copy(); g = smooth((-sin(e) - .1)/.35)*.45; f[1], f[2] = f[0] + (f[1] - f[0])*g, f[3] + (f[2] - f[3])*g; return at(f, z)
    return out + cap + [Part("fill", B.INK, ops=RECT*n, pts=lambda t: np.concatenate([near(t, i) for i in range(n)]), away=False)]

def face_kit(w, h, ts, cs):
    maps = ["..###.." ".#...#." "..###.." ".#...#." "..###..", "#"*35, ".#.#.#." "#.#.#.#" ".#.#.#." "#.#.#.#" ".#.#.#.",
            "#.#.###" "#.#..#." "#.#..#." "#.#..#." "###.###", "..###.." ".#...#." "#..#..#" ".#...#." "..###.."]
    top = 22 + ts + 26; gx = (w - 48)/6.88; gy = min((h - top - 24)/4.88, gx*1.04); R = min(gx, gy)*.44; y0 = h - 24 - R - 4*gy; mid, order, on = [], [], []
    for r in range(5):
        for c in range(7): mid.append(((24 + R + c*(w-48-2*R)/6 - w/2)/U, (h/2 - y0 - r*gy)/U)); order.append(c + r); on.append([m[r*7+c] == "#" for m in maps])
    mid = np.array(mid)
    def size(t):
        v = []
        for s, o in zip(order, on): i, j, q = between(maps, t, T, .5, s*.028); v.append(lerp(1. if o[i] else .2, 1. if o[j] else .2, q))
        return np.array(v)
    high = lambda t: .02 + .19*size(t); discs = lambda t: (mid, R/U*size(t))
    return words("8 Sections", 24, 22 + ts*.72, ts, w, h) + [Part("discs", "#000000", discs=lambda t: (mid + SUN*high(t)[:, None], R/U*size(t)), z1=lambda t: .001, op=.2, away=False),
        Part("tubes", B.INK, discs=discs, z0=lambda t: 0., z1=high, gain=.55), Part("discs", B.INK, discs=discs, z1=high, edge=True)]

def glyph(wt, size, w, h, base):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    f = B.instantiateVariableFont(B.TTFont(B.FONT), {"wght": wt}); gs = f.getGlyphSet(); gl = gs["a"]; pen = DecomposingRecordingPen(gs); gl.draw(pen)
    s = size/f["head"].unitsPerEm; ox = w/2 - gl.width*s/2; P = lambda p: (ox + p[0]*s, base - p[1]*s); d, on, hand, cur = "", [], [], None
    for op, a in pen.value:
        pts = [P(p) for p in a if p]
        if op in ("moveTo", "lineTo"): cur = pts[0]; d += f"{'M' if op == 'moveTo' else 'L'}{cur[0]:.3f} {cur[1]:.3f}"; on.append(cur)
        elif op == "qCurveTo":
            ctrl, end = pts[:-1], pts[-1]
            for i, c in enumerate(ctrl):
                e = end if i == len(ctrl)-1 else ((c[0]+ctrl[i+1][0])/2, (c[1]+ctrl[i+1][1])/2)
                d += f"Q{c[0]:.3f} {c[1]:.3f} {e[0]:.3f} {e[1]:.3f}"; hand += [cur, c, e]; cur = e
            on.append(end)
        else: d += "Z"
    L_ = lambda ps: np.array([((p[0]-w/2)/U, (h/2-p[1])/U) for p in ps]); ops, p = parse(d, w, h); return ops, p, L_(on), L_(hand)
def face_design(w, h, ts, cs):
    rows = ["Outcraft", "Design"] if ts > 60 else ["Outcraft Design"]; foot = h - 24 - ts*.06; base = foot - ts*len(rows) - 14; size = min((base - 22)/.56, w*1.25)
    gl = [glyph(v, size, w, h, base) for v in (900, 100, 500, 200)]; n, e = len(gl[0][2]), len(gl[0][3])//3; r = .0425; sq = quad(-r, -r, r, r)
    def m(t, k): i, j, q = between(gl, t, T, .34); return lerp(gl[i][k], gl[j][k], q)
    out = raised(gl[0][0], lambda t: m(t, 1), 0, .19, B.INK, shade=.18)
    out.append(Part("line", B.PAPER, ops="MLL"*e, pts=lambda t: at(m(t, 3), .2), width=lambda t: 1.8))
    out += raised(RECT*n, lambda t: np.concatenate([sq + p for p in m(t, 2)]), .157, .2425, B.PAPER, shade=0, edge=False)
    for i, q in enumerate(rows): out += words(q, 22, foot - (len(rows)-1-i)*ts, ts, w, h)
    return out

def face_muscle(w, h, ts, cs):
    n, dur = 21, T/2; rows = ["Muscle Recovery", "Engine"] if ts > 60 else ["Muscle Recovery Engine"]; out = []
    caps = ["How muscles recover,", "simulated. In research."] if ts > 60 else ["How muscles recover, simulated. In research."]
    top, bot = 22 + ts*len(rows) + 12, h - 28 - cs*1.1*len(caps); cy = (top+bot)/2; amp = (bot-top)/2 - 6
    for i, r in enumerate(rows): out += words(r, 23, 22 + ts*.72 + i*ts, ts, w, h)
    for i, r in enumerate(caps): out += words(r, 24, h - 26 - (len(caps)-1-i)*cs*1.1, cs, w, h, w=500, track=-.02)
    N = 10; xs = 2 + (w - 4)*np.linspace(0, 1, N)
    def beat(t): f = (t/dur) % 1; return f, smooth(f/.22)*(1 - smooth((f-.34)/.56))
    def line(t, i, side=0., rise=0.):
        f, q = beat(t); x0, x1 = w*(.10 + .10*q), w*(.90 - .10*q); a = pi*(i + .5)/n; twist = .5*sin(2*pi*f); thick = amp*(.030 + .012*q)
        def y(x): v = max(0, min(1, (x - x0)/(x1 - x0))); belly = sin(pi*v)**1.6; r = amp*(.12 + (.34 + .50*q)*belly); b = a + twist*(v - .5)*belly; return np.array(((x - w/2)/U, (h/2 - cy + r*cos(b) + side*thick)/U, (max(.0, r*.62*sin(b)) + rise*thick)/U + .012))
        p = [y(x) for x in xs]; dx = (xs[1] - xs[0])/3; g = [(y(x + 2) - y(x - 2))/4*dx for x in xs]; c = [p[0], p[0] + g[0]]
        for j in range(1, N): c += [p[j] - g[j], p[j]] if j > 1 else [p[j] - g[j], p[j]]
        return np.array(c)
    thick = lambda t, k: 2*amp*(.030 + .012*beat(t)[1])*k
    ops = "MC" + "S"*(N - 2); kinds = {}; REDS = ("#c01428", "#e0321f", "#f04a2a")
    for i in range(n): kinds.setdefault(REDS[(1, 0, 1, 2, 0)[i % 5]], []).append(i)
    strands = [Part("line", c, ops=ops*len(kinds[c]), pts=lambda t, k=kinds[c]: np.concatenate([line(t, i, .1, .3) for i in k]), width=lambda t: thick(t, .86)) for c in REDS]
    out.append(Part("threads", "#8e1212", strands=strands, pts=lambda t: np.concatenate([line(t, i) for i in range(n)]), width=lambda t: thick(t, 1.6), shift=lambda t: np.array((0, -.1, -.3))*thick(t, 1/2)/U)); return out

def face_ui(w, h, ts, cs):
    cx, cy, S = w/2, (ts + h - cs)/2 + 2, min(w*.36, h*.33); s = S/U; mid = np.array((0, (h/2 - cy)/U)); out = []; opened = lambda t: ramp(t, 2.6, 4.5)*(1 - ramp(t, 5.1, 6.8))
    def turn(p, t): a = .20*opened(t); return p @ np.array([(cos(a), sin(a)), (-sin(a), cos(a))]) + mid
    def levels(z, d, deep):
        c = lambda t: .04 + z*.05 + d/2 + z*1.05*opened(t)*s/2.2 + ({.18: .034, 1.25: .018}[z]*(1 - smooth(opened(t)*4)) if d == .02 else 0)
        return (lambda t: c(t) - deep), (lambda t: c(t) + deep)
    def slab(ops, p, z, d, deep): p = p*np.array((s, -s)); lo, hi = levels(z, d, deep); return ops, (lambda t: turn(p, t)), lo, hi
    def box(x, y, a, b, z, d=.035): return slab(RECT, quad(x, y, x + a, y + b), z, d, d/2)
    def pill(x, y, a, b, z, d=.05):
        r = b/2; k = r*(1 - B.K); p = [(x+r, y), (x+a-r, y), (x+a-k, y), (x+a, y+k), (x+a, y+r), (x+a, y+b-k), (x+a-k, y+b), (x+a-r, y+b), (x+r, y+b), (x+k, y+b), (x, y+b-k), (x, y+r), (x, y+k), (x+k, y), (x+r, y)]
        return slab("MLCCLCCZ", np.array(p), z, 0, d)
    def disc(x, y, r, z, colour, d):
        lo, hi = levels(z, d, d/2); f = lambda t: (turn(np.array([(x*s, -y*s)]), t), np.array([r*s])); return [Part("tubes", colour, discs=f, z0=lo, z1=hi, gain=.55), Part("discs", colour, discs=f, z1=hi)]
    def soft(boxes, z, op, on):
        """A blurred shadow under panels: three sheets, each wider than the last."""
        fall = lambda t: SUN*(.03 + z*1.05*opened(t)*s/2.2*.6); wide = lambda t: .02 + .30*z*opened(t)*s; q = [quad(x, y, x + a, y + b)*(s, -s) for x, y, a, b in boxes]
        return [Part("fill", "#000000", ops=RECT*len(q), pts=lambda t, j=j: np.concatenate([at(turn(p + np.sign(p - p.mean(0))*wide(t)*(j*.9 - .9), t) + fall(t), on) for p in q]), op=op/2.4, away=False) for j in range(3)]
    cards = ((-1.02, .20, .64, .62), (-.32, .20, .64, .62), (.38, .20, .64, .62)); red = (-1.02, -.70, 2.04, .82)
    out = soft([(-1.12, -.92, 2.24, 1.84)], .2, .18, .001) + merged([box(-1.12, -.92, 2.24, 1.84, 0, .05)], B.PAPER) + merged([box(x, -.83, a, .045, .18, .02) for x, a in ((-1.02, .34), (.46, .16), (.68, .16), (.90, .12))], B.INK, edge=False)
    out += soft([red, *cards], .85, .15, .07) + merged([box(*red, .75)], B.RED)
    for c, k in zip((B.YELLOW, B.PINK, B.GREEN), cards): out += merged([box(*k, .95)], c)
    out += merged([box(-.92, -.58, 1.16, .12, 1.25), box(-.92, -.40, .82, .12, 1.25)], B.PAPER)
    out += merged([pill(-.92, -.14, .46, .16, 1.35), pill(-.92, .30, .30, .15, 1.3), box(-.92, .60, .42, .045, 1.2, .025), box(-.92, .69, .28, .045, 1.2, .025), box(-.22, .50, .44, .03, 1.25, .02)]
                  + [box(.48 + i*.115, .74 - b, .08, b, 1.2, .04) for i, b in enumerate((.18, .30, .24, .40))], B.INK)
    out += disc(.62, -.29, .27, 1.8, B.YELLOW, .09) + disc(-.695, .375, .055, 1.5, B.PAPER, .10) + disc(.06, .515, .06, 1.4, B.RED, .06)
    return words("Outcraft UI", 23, 22 + ts*.74, ts, w, h, B.PAPER) + words("Interfaces worth stopping for.", 25, h - 26, cs, w, h, B.PAPER, w=500, track=-.02) + out
FACES = {"yb": face_yb, "originals": face_originals, "ui": face_ui, "muscle": face_muscle, "design": face_design, "kit": face_kit}

# ---------------------------------------------------------------- the scene: where everything is, and what the camera sees
def apart(A, B_, room=1.):
    """Whether two boxes, eight corners each, miss each other on the picture."""
    for P in (A, B_):
        for i, j in ((0, 4), (0, 2), (0, 1), (3, 7), (5, 7), (6, 7), (1, 5), (2, 6), (4, 6), (1, 3), (2, 3), (4, 5)):
            v = P[j] - P[i]; m = hypot(*v)
            if m < 1e-6: continue
            n = np.array((-v[1], v[0]))/m; a, b = A @ n, B_ @ n
            if a.max() < b.min() + room or b.max() < a.min() + room: return True
    return False
class Scene:
    D = 34.0
    def __init__(s, L, t0=0., t1=T, light=None, paced=True):
        s.L, s.W, s.H = L, 1200, L["H"]; s.LENS = 36*s.D/(s.W/U); s.tiles = {}; s.t0, s.t1, s.paced = t0, t1, paced; s.light = light
        for name, (front, back, axis, delay, lift) in B.CAST.items():
            x, y, w, h = L["at"][name]; fw, fh = w - 2*B.GUT, h - 2*B.GUT
            s.tiles[name] = dict(front=front, back=back, axis=axis.upper(), delay=delay, lift=lift/U, hw=fw/2/U, hh=fh/2/U, w=fw, h=fh, x=x, y=y, at=np.array(((x + w/2 - s.W/2)/U, (s.H/2 - y - h/2)/U, 0)))
        s.frame(); s.times = s.moments(); s.clock = shown_at(s.times) if paced else s.times; s.film = {n: np.array([filmed(t, q["delay"]) for t in s.times]) for n, q in s.tiles.items()}; s.cams = [s.camera(t) for t in s.times]; s.poses = {q: [s.pose(s.tiles[q], t) for t in s.times] for q in s.tiles}
        for name, q in s.tiles.items(): q["front_parts"] = FACES[name](q["w"], q["h"], L["ts"][name], L["cs"]); q["back_parts"] = [(MORPH[0], s.poster(q, .30)), (MORPH[1], s.morph(q)), (T + 1, s.poster(q, .5))]
    def parts(s, name, side, t):
        """What stands on this side of the tile at time t."""
        q = s.tiles[name]; return q["front_parts"] if side == 1 else next(p for end, p in q["back_parts"] if t < end)
    def lean(s, name, t):
        """Above 0 while the tile's front faces the camera, below 0 while its back does."""
        M, c = s.pose(s.tiles[name], t); return float(((s.camera(t)[1] - c) @ M)[2])
    def moments(s):
        """Even steps, plus the exact instants at which something changes over."""
        r0, r1 = (float(shown_at(t)) for t in (s.t0, s.t1)); even = scene_at(np.linspace(r0, r1, round((r1 - r0)*FPS) + 1)) if s.paced else np.linspace(s.t0, s.t1, round((s.t1 - s.t0)*FPS) + 1); even[0], even[-1] = s.t0, s.t1; extra = [t for t in MORPH if s.t0 < t < s.t1]; s.flips = {n: [] for n in s.tiles}
        for n in s.tiles:
            v = [s.lean(n, t) for t in even]
            for a, b, x, y in zip(even, even[1:], v, v[1:]):
                if (x > 0) == (y > 0): continue
                for _ in range(40): m = (a + b)/2; a, b = (m, b) if (s.lean(n, m) > 0) == (x > 0) else (a, m)
                s.flips[n].append(a); extra.append(a)
        keep = [t for t in even if all(abs(t - e) > .004 for e in extra) or t in (even[0], even[-1])]; return np.array(sorted(set(keep) | set(extra)))
    def side(s, name, k):
        """Which side shows from moment k to the next."""
        k = min(k, len(s.times) - 2); return 1 if s.lean(name, (s.times[k] + s.times[k+1])/2) > 0 else -1
    def poster(s, q, split):
        """This tile's piece of the big yb, seen on its back."""
        import pathops
        pad = 46; big = min(s.W/1184, s.H/900)*1.12; iw, ih = s.W - 2*pad - 44, s.H - 2*pad; whole = B.letter_y(pad, pad, split*iw, ih, big) + B.letter_b(pad + split*iw + 44, pad, (1-split)*iw, ih, big)
        P = pathops.Path(); pen = P.getPen(); ops, p = parse(whole); p = p*np.array((U, -U)); i = 0
        for o in ops:
            if o == "M": pen.moveTo(p[i]); i += 1
            elif o == "L": pen.lineTo(p[i]); i += 1
            elif o == "C": pen.curveTo(*p[i:i+3]); i += 3
            else: pen.closePath()
        R = pathops.Path(); pen = R.getPen(); x, y = q["x"] + B.GUT, q["y"] + B.GUT; pen.moveTo((x, y)); pen.lineTo((x + q["w"], y)); pen.lineTo((x + q["w"], y + q["h"])); pen.lineTo((x, y + q["h"])); pen.closePath()
        from fontTools.pens.svgPathPen import SVGPathPen
        out = SVGPathPen(None, ntos=lambda v: f"{v:.3f}"); pathops.op(P, R, pathops.PathOp.INTERSECTION).draw(out); d = re.sub(r"([\d.])-", r"\1 -", out.getCommands())
        if not d: return []
        ops, p = parse(d); p = p*np.array((U, -U)); p = np.column_stack(((p[:, 0] - x - q["w"]/2)/U, (y + q["h"]/2 - p[:, 1])/U))
        return raised(ops, lambda t: p, 0, .086, "ink", shade=0, edge=False)
    def morph(s, q):
        """The same piece while the big letters change width. The outline keeps its points: each is held to the tile's edge, which cuts the
        shape exactly, because a curve that crosses an edge is first broken into short straight steps."""
        pad = 46; big = min(s.W/1184, s.H/900)*1.12; iw, ih = s.W - 2*pad - 44, s.H - 2*pad; x, y = q["x"] + B.GUT, q["y"] + B.GUT; hw, hh = q["hw"], q["hh"]
        def whole(v): ops, p = parse(B.letter_y(pad, pad, v*iw, ih, big) + B.letter_b(pad + v*iw + 44, pad, (1-v)*iw, ih, big)); p = p*np.array((U, -U)); return ops, np.column_stack(((p[:, 0] - x - q["w"]/2)/U, (y + q["h"]/2 - p[:, 1])/U))
        ops = whole(.3)[0]; look = np.stack([whole(v)[1] for v in np.linspace(.30, .5, 41)]); new, plan, i, cur = "", [], 0, 0; N = 24
        def easy(ix):
            P = look[:, ix]; X, Y = P[..., 0], P[..., 1]; return (abs(X) <= hw).all() and (abs(Y) <= hh).all() or any((c > 0).all() for c in (X - hw, -hw - X, Y - hh, -hh - Y))
        for o in ops:
            if o == "M": new += o; plan.append((i,)); start = cur = i; i += 1
            elif o == "L":
                P = look[:, [cur, i]]; assert (np.abs(np.diff(P, axis=1)).min(-1) < 1e-6).all(); new += o; plan.append((i,)); cur = i; i += 1
            elif o == "C":
                ix = [cur, i, i + 1, i + 2]
                if easy(ix): new += o; plan += [(j,) for j in ix[1:]]
                else: new += "L"*N; plan += [(*ix, (j + 1)/N) for j in range(N)]
                cur = i + 2; i += 3
            else: new += o
        def pts(t):
            p = whole(lerp(.30, .5, ramp(t, *MORPH)))[1]; out = np.array([p[g[0]] if len(g) == 1 else (1-g[4])**3*p[g[0]] + 3*(1-g[4])**2*g[4]*p[g[1]] + 3*(1-g[4])*g[4]**2*p[g[2]] + g[4]**3*p[g[3]] for g in plan]); return np.clip(out, (-hw, -hh), (hw, hh))
        if all(easy([j]) and (np.abs(look[:, j]) > (hw, hh)).any() for j in range(look.shape[1])) and not s.poster(q, .30): return []
        made = raised(new, pts, 0, .086, "ink", shade=0, edge=False); made[0].cut = (hw, hh); return made
    def pose(s, q, t):
        u = up(t); a = tumble(t, q["delay"]) + unflip(t, q["delay"]); reach = q["hw"] if q["axis"] == "Y" else q["hh"]
        z = TH/2 + u*(.55 + q["lift"]*1.15 + .30*sin(2*pi*(t - 3)/5 + q["delay"]*4)) + abs(sin(a))*reach*(.55 if t < DOWN[1] else -1)
        return rot(a, q["axis"]), q["at"] + (0, 0, z)
    def orbit(s, t): u = up(t); return rot(radians(s.L["yaw"] + 34*ramp(t, 3.2, 10.9))*u**1.4, "Z") @ rot(radians(s.L["pitch"]*.93)*u, "X")
    def frame(s):
        raw, step = [], .05; aspect = s.H/s.W; box = np.array([(i, j, k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], float)
        for i in range(int(T/step) + 1):
            t = i*step; R = s.orbit(t); eye = np.array((0, 0, TH)) + R @ (0, 0, s.D); P = np.concatenate([box*(q["hw"], q["hh"], TH/2) @ M.T + c for q in s.tiles.values() for M, c in [s.pose(q, t)]])
            v = (P - eye) @ R; f = s.LENS/36/-v[:, 2]; x, y = v[:, 0]*f, v[:, 1]*f; k = min(1, .985/np.ptp(x), .985*aspect/np.ptp(y)); raw.append((k, (x.max() + x.min())/2, (y.max() + y.min())/2))
        raw = [(1, 0, 0) if up(i*step) < 1e-4 else r for i, r in enumerate(raw)]; n = len(raw); at_ = lambda i: raw[max(0, min(n-1, i))]
        low = [min(at_(j)[0] for j in range(i-10, i+11)) for i in range(n)]; w = [exp(-(j/7)**2) for j in range(-17, 18)]; tot = sum(w); s.F = []
        for i in range(n):
            k = sum(q*low[max(0, min(n-1, i+j))] for q, j in zip(w, range(-17, 18)))/tot; s.F.append((k, *(sum(q*at_(i+j)[m] for q, j in zip(w, range(-17, 18)))/tot for m in (1, 2))))
    def camera(s, t):
        i = min(len(s.F) - 2, int(t/.05)); f = t/.05 - i; A, B_, C, E = (s.F[max(0, min(len(s.F) - 1, i + j))] for j in (-1, 0, 1, 2))
        k, cx, cy = (b + f*((c - a)/2 + f*(a - 2.5*b + 2*c - e/2 + f*(1.5*(b - c) + (e - a)/2))) for a, b, c, e in zip(A, B_, C, E))      # through the framed moments without a corner in the speed
        if t < .1 or DOWN[1] + 1.4 < t: k, cx, cy = 1, 0, 0
        R = s.orbit(t); return R, np.array((0, 0, TH)) + R @ (0, 0, s.D), s.LENS*k/36, cx*k, cy*k
    def project(s, P, i):
        R, eye, f, cx, cy = s.cams[i]; v = (P - eye) @ R; q = f/-v[:, 2]; return np.column_stack(((v[:, 0]*q - cx)*s.W + s.W/2, s.H/2 - (v[:, 1]*q - cy)*s.W))
    def place(s, name, side, P, i):
        """Points on a tile's front (1) or back (-1), z up from its surface, on the picture."""
        M, c = s.poses[name][i]; q = s.tiles[name]
        if side == 1: Q = P + (0, 0, TH/2)
        else: Q = P*((-1, 1, -1) if q["axis"] == "Y" else (1, -1, -1)) - (0, 0, TH/2)
        return s.project(Q @ M.T + c, i)
    def body(s, name, i):
        """The slab's flat pieces that face the camera: name of the piece, colour, corners in 3D."""
        q = s.tiles[name]; M, c = s.poses[name][i]; eye = (s.cams[i][1] - c) @ M; a, b, z = q["hw"], q["hh"], TH/2; out = {}
        for k, (ax, sg) in enumerate(((0, -1), (0, 1), (1, -1), (1, 1))):
            e = (a, b)[ax]; o = (b, a)[ax]; see = sg*eye[ax] > e
            for half, (z0, z1), col in (("b", (-z, 0), q["back"]), ("f", (0, z), q["front"])):
                p = [(sg*e, -o, z0), (sg*e, o, z0), (sg*e, o, z1), (sg*e, -o, z1)] if ax == 0 else [(-o, sg*e, z0), (o, sg*e, z0), (o, sg*e, z1), (-o, sg*e, z1)]
                out[f"{k}{half}"] = (see, col, np.array(p, float) @ M.T + c)
        for side, col in ((1, q["front"]), (-1, q["back"])): out["top" if side == 1 else "under"] = (side*eye[2] > z, col, np.array([(-a, -b, side*z), (a, -b, side*z), (a, b, side*z), (-a, b, side*z)]) @ M.T + c)
        return out
    def faces(s, name, i): return s.body(name, i)["top"][0]
    def height(s, name, side, t):
        z = 0
        for p in s.parts(name, side, t):
            if p.kind == "fill" and p.op is None: z = max(z, p.pts(t)[:, 2].max())
            if p.kind == "discs" and p.op is None: z = max(z, np.max(p.z1(t)))
        return z
    def order(s, i):
        """Back to front: a goes behind b when a plane of one of them parts the two with the camera on b's side."""
        t = s.times[i]; eye = s.cams[i][1]; names = list(s.tiles); box = {}
        for n in names:
            q = s.tiles[n]; M, c = s.poses[n][i]; hi, lo = TH/2 + s.height(n, 1, t), -TH/2 - (.086 if s.parts(n, -1, t) else 0)
            C = np.array([(x*q["hw"], y*q["hh"], z) for x in (-1, 1) for y in (-1, 1) for z in (lo, hi)]); box[n] = (M, c, C @ M.T + c, [(ax, sg, (q["hw"], q["hh"])[ax] if ax < 2 else (hi if sg > 0 else -lo)) for ax in range(3) for sg in (-1, 1)])
        def over(a, b):
            """Does a hide b?"""
            best = -9
            for (M, c, _, planes), other, mine in ((box[a], box[b][2], True), (box[b], box[a][2], False)):
                L_, e = (other - c) @ M, (eye - c) @ M
                for ax, sg, d in planes:
                    gap = (sg*L_[:, ax]).min() - d; seen = sg*e[ax] > d      # the other lies wholly beyond this plane by gap
                    if (mine and not seen) or (not mine and seen): best = max(best, gap)
            return best
        xy = {n: s.project(box[n][2], i) for n in names}; before = {n: set() for n in names}; s.close = getattr(s, "close", 9)
        for k, a in enumerate(names):
            for b in names[k+1:]:
                A, B_ = xy[a], xy[b]
                if apart(A, B_): continue
                x, y = over(a, b), over(b, a)
                if max(x, y) < s.close: s.close, s.where = max(x, y), (round(float(t), 2), a, b, round(x, 2), round(y, 2))
                before[a if x > y else b].add(b if x > y else a)
        return before

# ---------------------------------------------------------------- writing it down
def num(v, p=1):
    s = f"{v:.{p}f}".rstrip("0").rstrip(".") if p else f"{v:.0f}"
    return "0" if s in ("-0", "") else s.replace("0.", ".", 1) if s.startswith("0.") else s.replace("-0.", "-.", 1) if s.startswith("-0.") else s
def join(vals):
    out = ""
    for s in vals: out += s if (not out or s[0] == "-" or out[-1].isalpha()) else " " + s
    return out
def path(ops, p):
    """Points as a compact path, on a grid of G steps to a picture unit (the whole scene is scaled back by as much): each step relative to the last, rounded without drifting."""
    q = np.round(p*G + 1e-3).astype(int); out, i, cur, start = [], 0, (0, 0), (0, 0); last = ""
    for o in ops:
        if o == "Z": out.append("z"); cur = start; last = "Z"; continue
        k = {"M": 1, "L": 1, "C": 3, "S": 2}[o]; v = []
        for a, b in q[i:i+k].tolist(): v += [str(a - cur[0]), str(b - cur[1])]
        cur = tuple(q[i+k-1].tolist()); i += k
        if o == "M": start = cur
        if o == last and o != "M": body = join(v); out.append(body if body[0] == "-" else " " + body)
        else: out.append(({"M": "m", "L": "l", "C": "c", "S": "s"}[o] if out else "M") + join(v))
        last = o
    return "".join(out)
class Outline:
    """Turns a row of numbers into a path. A curve's handles pull it less than half as far as they move, so they may stray further than its points: give."""
    def __init__(s, ops): s.ops = ops; s.give = np.repeat([g for o in ops for g in {"M": (1,), "L": (1,), "C": (1.5, 1.5, 1), "S": (1.5, 1), "Z": ()}[o]], 2)
    def __call__(s, r): return path(s.ops, r.reshape(-1, 2))
class Keys(list):
    """Moments, and how the movement speeds up or slows down on the way from each to the next."""
    def __init__(s, ks, bend=None): super().__init__(ks); s.bend = bend or {}
    def plus(s, a): return Keys([a + k for k in s], {(a + i, a + j): v for (i, j), v in s.bend.items()})
def keys_for(A, tol, T_):
    """The fewest moments that rebuild A, a row of numbers per moment, when each step between two of them may speed up or slow down."""
    n = len(A); keep = [0]; i = 0; bend = {}; tol = np.broadcast_to(tol, (n,))
    def fit(j):
        """How to get from i to j: the two heights of the easing curve, or None if it strays too far."""
        u = (T_[i:j+1] - T_[i])/(T_[j] - T_[i]); D = A[j] - A[i]; R = A[i:j+1] - A[i]; far = float(D @ D); y = (1/3, 2/3); p, q = 3*(1 - u)**2*u, 3*(1 - u)*u*u
        if far > 1e-9 and j - i > 2:
            M = np.column_stack((p, q))[1:-1]; y = np.linalg.lstsq(M, ((R @ D)/far - u**3)[1:-1], rcond=None)[0]; y = tuple(np.clip(y, 0, 1).round(3).tolist())
        return y if (np.abs(R - D*(p*y[0] + q*y[1] + u**3)[:, None]).max(1) <= tol[i:j+1]).all() else None
    while i < n - 1:
        good, how = i + 1, (1/3, 2/3); step = 2; bad = n
        while good < n - 1:      # reach further while it still fits, then close in on the last moment that does
            j = min(n - 1, i + step); y = fit(j)
            if y is None: bad = j; break
            good, how = j, y; step *= 2
        while bad < n and bad - good > 1:
            mid = (good + bad)//2; y = fit(mid)
            if y is None: bad = mid
            else: good, how = mid, y
        if how != (1/3, 2/3): bend[i, good] = how
        keep.append(good); i = good
    return Keys(keep, bend)

def unseen(A, T_, per=.6, most=5):
    """How many times further a shape may stray at each moment: the more pixels it crosses in a sixtieth of a second, the less an eye can place it.
    Where it is slow or still, and just before and after, this is 1."""
    P = A.reshape(len(A), -1, 2); v = np.median(np.hypot(*np.moveaxis(np.diff(P, axis=0), -1, 0)), 1)/np.maximum(np.diff(T_), 1e-4)/60; v = np.minimum(np.append(v, v[-1]), np.insert(v, 0, v[0]))
    return np.clip(1 + per*np.min([np.pad(v, 3, "edge")[k:k+len(v)] for k in range(7)], 0), 1, most)*near_restart(T_)
def near_restart(T_):
    """Where the loop starts over the scene is almost still, so there a shape keeps four times closer to its path: nothing may settle with a nudge."""
    return np.clip(np.minimum(T_ - _r[0], LOOP - T_)/.5, .2, 1)
def arcs_for(A, tol, T_, loose=None):
    """The fewest moments that rebuild A when each step between two of them may also swing out to one side and back: P = line + bend*4u(1 - u).
    Turning things move along curves, so these steps are longer than straight ones and meet without corners. Both the line and the bend may
    also be run through at an uneven speed, which is how a turn looks from the side: two small numbers that make steps longer still.
    Returns moments and, for each step, its bend and the two."""
    n = len(A); keep, bends, i = [0], [], 0; loose = np.ones(n) if loose is None else loose; loose = np.repeat(loose, 2)[:-1]; tol = (tol*np.minimum(loose, np.append(loose[1:], loose[-1])))[:, None]
    A = np.repeat(A, 2, 0)[:-1].astype(float); A[1::2] = (A[:-1:2] + A[2::2])/2; T_ = np.repeat(T_, 2)[:-1].astype(float); T_[1::2] = (T_[:-1:2] + T_[2::2])/2      # looked at halfway between moments too, so a step never swings past a sudden change
    def fit(j):
        i2, j = 2*i, 2*j; return _fit(i2, j)
    def _fit(i, j):
        
        u = (T_[i:j+1] - T_[i])/(T_[j] - T_[i]); b = 4*u*(1 - u); D = A[j] - A[i]; R = A[i:j+1] - A[i] - D*u[:, None]
        if j - i < 2: return np.zeros(A.shape[1]), 0., 0.
        if j - i < 8: c = b @ R/(b @ b); return (c, 0., 0.) if (np.abs(R - b[:, None]*c) <= tol[i:j+1]).all() else None
        s = 3*u*(1 - u)*(1 - 2*u); far = float(D @ D); g = round(float(np.clip((s @ R) @ D/max(far*(s @ s), 1e-9), -1/3, 2/3)), 3); R = R - D*(s*g)[:, None]
        v = 1 - np.abs(1 - 2*u); w = 3*(1 - v)**2*v; e = 0.; c = b @ R/(b @ b)
        for _ in range(3):
            e = float(np.clip(e + (w @ (R - (b + e*w)[:, None]*c)) @ c/max(float(c @ c)*(w @ w), 1e-9), -2/3, 1/3)); f = b + e*w; c = f @ R/(f @ f)
        e = round(e, 3); f = b + e*w; c = f @ R/(f @ f); return (c, g, e) if (np.abs(R - f[:, None]*c) <= tol[i:j+1]).all() else None
    while i < n - 1:
        good, how, step, bad = i + 1, (np.zeros(A.shape[1]), 0., 0.), 2, n
        while good < n - 1:
            j = min(n - 1, i + step); c = fit(j)
            if c is None: bad = j; break
            good, how = j, c; step *= 2
        while bad < n and bad - good > 1:
            mid = (good + bad)//2; c = fit(mid)
            if c is None: bad = mid
            else: good, how = mid, c
        keep.append(good); bends.append(how); i = good
    return keep, bends

class Draw:
    def __init__(d, scene, still=None):
        d.s = scene; d.K = len(scene.times); d.dur = float(scene.clock[-1] - scene.clock[0]); d.still = still; d.defs, d.n, d.strips = [], 0, {}
        d.span = (0, d.K - 1)
    hold = awake = None
    TAIL, TIMES = .03, 100      # how long a shape's animation outlasts its last moment in view; how often the loop plays before it rests on its first picture
    def clocked(d):
        """When a shape's animation runs: only while the shape is in view, so hidden ones cost nothing. Returns its first and last moment, its
        tail and its timing. Every shape carries its own start times: if one followed another, Safari and Firefox would lose step whenever
        time skips ahead, as it does after a while in another tab."""
        a, b = d.awake or d.span
        if b - a > .8*(d.K - 1): return 0, d.K - 1, 0, d.always()
        t = d.s.clock - d.s.clock[0]; x = round(float(t[a]), 3); return a, b, d.TAIL, f' begin="{";".join(num(x + i*d.dur, 3) + "s" for i in range(d.TIMES))}" dur="{num(d.lasts(a, b, d.TAIL), 3)}s"'
    def early(d, k): a = d.span[0]; return max(a, k//25*25)      # shapes that wake at nearly the same time do so together, sharing one list of start times
    def always(d): return f' dur="{num(d.dur, 3)}s" repeatCount="{d.TIMES}"'
    def at(d, k): return float((d.s.clock[k] - d.s.clock[0])/d.dur)
    def keys(d, A, tol):
        """The moments to write down, always including those at which the shape wakes and goes back to sleep."""
        a, b = d.span; cuts = sorted({0, b - a} | {k - a for k in d.awake or ()}); out = Keys([0])
        tol = np.broadcast_to(tol, (len(A),))
        for x, y in zip(cuts, cuts[1:]): g = keys_for(A[x:y+1], tol[x:y+1], d.s.clock[a+x:a+y+1]).plus(x); out.extend(g[1:]); out.bend.update(g.bend)
        return out
    def lasts(d, a, b, tail=0): t = d.s.clock - d.s.clock[0]; return round(float(t[b]) + tail, 3) - round(float(t[a]), 3)      # in whole milliseconds, because Firefox counts in those
    def when(d, ks, tail=0): t = d.s.clock - d.s.clock[0]; x = round(float(t[ks[0]]), 3); n = d.lasts(ks[0], ks[-1], tail); return ";".join(["0"] + [num(min(1, float((t[k] - x)/n)), 5 if n > 3 else 4) for k in ks[1:-1 if not tail else None]] + ["1"])
    def tag(d, attr, vals, ks, kind="animate", extra="", discrete=False):
        """One moving attribute. ks are moments in the whole loop; outside them the value rests."""
        if len(set(vals)) < 2: return ""
        bend = getattr(ks, 'bend', {}); ks, vals = list(ks), list(vals)
        a, b, tail, clock = d.clocked(); inside = [(k, v) for k, v in zip(ks, vals) if a <= k <= b]; before = [v for k, v in zip(ks, vals) if k < a]
        if inside[0][0] > a: inside = [(a, before[-1] if before else inside[0][1])] + inside
        if inside[-1][0] < b: inside.append((b, inside[-1][1]))
        ks, vals = [list(x) for x in zip(*inside)]
        if len(set(vals)) < 2 and not extra: return ""
        # drop repeats in the middle of a rest
        k2, v2 = [], []
        for i, (k, v) in enumerate(zip(ks, vals)):
            if 0 < i < len(vals) - 1 and vals[i-1] == v == vals[i+1]: continue
            k2.append(k); v2.append(v)
        mode = ' calcMode="discrete"' if discrete else ""; how = [bend.get(g) for g in zip(k2, k2[1:])] + [None]*(tail > 0)
        if any(how): mode = ' calcMode="spline" keySplines="' + ";".join(f".333 {num(y[0], 3)} .667 {num(y[1], 3)}" if y else "0 0 1 1" for y in how) + '"'
        return f'<{kind} attributeName="{attr}"{extra}{mode}{clock} keyTimes="{d.when(k2, tail)}" values="{";".join(v2 + v2[-1:]*(tail > 0))}"/>'
    def shape(d, A, text, tol=None, over=False, most=5):
        """A: numbers per moment in the current span; text(row): how they read as a path; over: added to the movement before it."""
        if d.hold is not None: A = A[d.hold]
        return d.write(A, text, *d.fit(A, tol or TOL, getattr(text, "give", 1.), d.awake or (), most), over)
    def fit(d, A, tol, give=1., awake=(), most=5):
        """The moments to write down, and what happens between them."""
        a, b = d.span; cuts = sorted({0, b - a} | {k - a for k in awake}); ks, bends = [0], []; loose = unseen(A, d.s.clock[a:b+1], most=most)
        for x, y in zip(cuts, cuts[1:]): g, c = arcs_for(A[x:y+1]/give, tol, d.s.clock[a+x:a+y+1], loose[x:y+1]); ks += [x + k for k in g[1:]]; bends += [(v*give, *q) for v, *q in c]
        return ks, bends
    def write(d, A, text, ks, bends, over=False, on=None):
        """A movement as animation; on: the moments at which it is seen, if it is not always."""
        a, b = d.span
        if on is not None:      # between two moments out of sight it need not move
            used = [on[x:y+1].any() for x, y in zip(ks, ks[1:])]; A = A.copy(); last = None
            for m, k in enumerate(ks):
                if any(used[max(0, m-1):m+1]): last = A[k].copy()
                elif last is not None: A[k] = last
            bends = [q if u else None for q, u in zip(bends, used)]
        first = text(A[0]); wa, wb, tail, clock = d.clocked(); T_ = d.s.clock; inside = [i for i, k in enumerate(ks) if wa <= k + a <= wb]; steps = [(ks[i], ks[j], bends[i]) for i, j in zip(inside, inside[1:])]
        if wa < a: steps = [(wa - a, 0, None)] + steps      # awake for the whole loop, but in this stretch only for part of it: it rests before and after
        if wb > b: steps.append((b - a, wb - a, None))
        t0 = round(float(T_[wa] - T_[0]), 3); n = d.lasts(wa, wb, tail); when = lambda x: num(min(1, max(0, (x - float(T_[0]) - t0)/n)), 5 if n > 3 else 4); row = lambda k: text(A[max(0, min(b - a, k))]); zero = text(A[0]*0)
        base, swing = [("0", row(steps[0][0]), "")], [("0", zero, "")]; ease = lambda g: f".333 {num(1/3 + g, 2)} .667 {num(2/3 - g, 2)}" if abs(g) > .004 else "0 0 1 1"
        for k, m, c in steps:
            v = row(m); x, y = float(T_[k + a]), float(T_[m + a])
            c, g, e = c or (None, 0, 0)
            if len(base) > 1 and base[-1][1] == base[-2][1] == v: base[-1] = (when(y), v, "0 0 1 1")
            else: base.append((when(y), v, ease(g if base[-1][1] != v else 0)))
            w = zero if c is None else text(c)
            if w != zero: swing += [(when((x + y)/2), w, f".333 {num(2/3 + e, 2)} .667 1"), (when(y), zero, f".333 0 .667 {num(1/3 - e, 2)}")]
            elif swing[-1][2] == "0 0 1 1" : swing[-1] = (when(y), zero, "0 0 1 1")
            else: swing.append((when(y), zero, "0 0 1 1"))
        if tail:
            base.append(("1", base[-1][1], "0 0 1 1")); swing.append(("1", zero, "0 0 1 1"))
        base[-1] = ("1", *base[-1][1:]); swing[-1] = ("1", *swing[-1][1:])
        if len({q[1] for q in base}) < 2 and len({q[1] for q in swing}) < 2 and not (over and base[0][1] != zero): return first, ""
        how = f' calcMode="spline" keySplines="{";".join(q[2] for q in base[1:])}"' if any(q[2] != "0 0 1 1" for q in base[1:]) else ""
        out = "" if over and len({q[1] for q in base} | {zero}) < 2 else f'<animate attributeName="d"{" additive=" + chr(34) + "sum" + chr(34) if over else ""}{how} values="{";".join(q[1] for q in base)}" keyTimes="{";".join(q[0] for q in base)}"{clock}/>'
        if len({q[1] for q in swing}) > 1: out += f'<animate attributeName="d"{clock} additive="sum" calcMode="spline" keyTimes="{";".join(q[0] for q in swing)}" keySplines="{";".join(q[2] for q in swing[1:])}" values="{";".join(q[1] for q in swing)}"/>'
        return first, out
    LONG = 4000000
    def paint(d, C, attr="fill", tol=4):
        """A colour that changes over time. Browsers redo their styles for every animated colour, so none is animated: each is a very long
        gradient holding the whole loop's colours side by side, and one shared animation slides them all past the picture."""
        a, b = d.span; ks = d.keys(C, tol); vals = [hexed(C[k]) for k in ks]
        if len(set(vals)) == 1: return f' {attr}="{vals[0]}"', ""
        key = tuple((a + k, v) for k, v in zip(ks, vals))
        if key not in d.strips: d.strips[key] = f"c{len(d.strips)}"; d.defs.append(f'<linearGradient id="{d.strips[key]}" href="#t">' + "".join(f'<stop offset="{num(d.at(k), 5)}" stop-color="{v}"/>' for k, v in key) + "</linearGradient>")
        return f' {attr}="url(#{d.strips[key]})"', ""
    def clock(d): return f'<linearGradient id="t" gradientUnits="userSpaceOnUse" x1="6000" y1="0" x2="{d.LONG + 6000}" y2="0"><animateTransform attributeName="gradientTransform" type="translate"{d.always()} values="0;-{d.LONG}"/></linearGradient>'
    def shown(d, on):
        """Shown only while on, a list of moments in the span."""
        a, b = d.span; full = np.zeros(d.K, bool); full[a:b+1] = on
        if full.all(): return "", ""
        ks = [0] + [i for i in range(1, d.K) if full[i] != full[i-1]]; vals = ["inline" if full[k] else "none" for k in ks]
        if len(ks) == 1: return f' display="{vals[0]}"', ""
        return f' display="{vals[0]}"', f'<animate attributeName="display" calcMode="discrete"{d.always()} keyTimes="{";".join(num(d.at(k), 5) for k in ks)}" values="{";".join(vals)}"/>'

    # ---- light
    def seen(d, key):
        L = d.s.light["c"].get(key)
        if L is None: return None
        a, b = d.span; C = np.array(L["c"], float); t = np.array(d.s.light["t"]); x = d.s.film[key.split(".")[0]][a:b+1]; i = np.clip(np.searchsorted(t, x) - 1, 0, len(t) - 2); f = np.clip((x - t[i])/(t[i+1] - t[i]), 0, 1)[:, None]; return C[i]*(1 - f) + C[i+1]*f
    def face(d, name, side):
        c = d.seen(f"{name}.{'top' if side == 1 else 'under'}"); base = d.s.tiles[name]["front" if side == 1 else "back"]
        return c if c is not None else np.tile(np.array([int(base[i:i+2], 16) for i in (1, 3, 5)]*10, float), (d.span[1] - d.span[0] + 1, 1))*.8
    # How the light is graded: the render says how light and dark move, the palette says what the colours are.
    # Shade turns towards a richer neighbouring colour, never towards black, so a leaning tile stays as vivid as a flat one.
    DEEP = {B.RED: "#e0104a", B.BLUE: "#5a1ee8", B.YELLOW: "#ff9d00", B.GREY: "#b9c0e8", B.GREEN: "#00a5a8", B.PINK: "#ff6fb0", B.LILAC: "#8a5cff"}
    SIDE = {B.RED: "#d8003c", B.BLUE: "#4a12d8", B.YELLOW: "#ff8a00", B.GREY: "#98a2dc", B.GREEN: "#008f9c", B.PINK: "#ff4f9e", B.LILAC: "#7440ff"}
    CAST = {B.RED: "#ff3a3a", B.BLUE: "#2f35ff", B.YELLOW: "#ffae00", B.GREY: "#7c86d8", B.GREEN: "#00b890", B.PINK: "#ff5fa8", B.LILAC: "#8a5cff"}      # the colour of the light a tile lets fall
    LUM = np.array((.2126, .7152, .0722))
    def base(d, name, side): return d.s.tiles[name]["front" if side == 1 else "back"]
    def lit(d, C, base, lift=1.36, side=False):
        """The palette colour under the light the render shows."""
        b = lin(base); m = np.clip((lin(C) @ d.LUM)/(b @ d.LUM)*lift, 0, 2)**.8; k = smooth_all((1 - m)/.75)[:, None]*(.85 if side else .42); return srgb(b*(1 - k) + lin((d.SIDE if side else d.DEEP).get(base, base))*k)
    def gain(d, name, side):
        """How bright this side of the tile is, from what the render shows of it."""
        b = lin(d.base(name, side)); return np.clip(((lin(d.face(name, side).reshape(-1, 10, 3).mean(1)) @ d.LUM)/(b @ d.LUM)*1.36)**.8, .9, 1.06)
    def coloured(d, p, name, side, wall=False, away=False):
        n = d.span[1] - d.span[0] + 1
        if away and p.colour in ("ink", B.INK): return np.tile([13., 13, 14], (n, 1))
        if p.colour in ("ink", B.INK):
            c = d.seen(f"{name}.ink{side}") if p.colour == "ink" else None
            c = np.tile([19., 19, 20], (n, 1)) if c is None else 10 + np.clip(c.reshape(-1, 10, 3).mean(1) - 11, 0, 100)*.2
            return np.clip(c*.45, 4, 30) if wall else c
        return srgb(np.clip(lin(p.colour)[None]*d.gain(name, side)[:, None]*p.gain*(1.12 if p.colour == B.PAPER else 1), 0, 1))
    def slope(d, name, side, key, dim=None, least=8, deep=None):
        """A gradient that lies on the tile, along or across it, with the light the render shows there. Its colours are set once for the whole
        time this side is in view; how strongly it shows is how short it is, so it can fade to nothing without a second animation."""
        s = d.s; q = s.tiles[name]; a, b = span = d.span; C = []
        for d.span in d.view: C.append(d.seen(key))      # the loop's start and end are one view, so they share one gradient
        d.span = span
        if C[0] is None: return None
        now = len(C[0]); C = np.concatenate(C); C = np.clip(C, *dim) if dim else C; C = C.reshape(-1, 2, 5, 3); ax = int(np.ptp(C[:, 1], axis=1).sum() > np.ptp(C[:, 0], axis=1).sum()); C = C[:, ax]; C = np.stack((C[:, 0], C[:, 2], C[:, 4]), 1)
        if np.ptp(C, axis=1).max() < least: return None
        lean = (C[:, 2] - C[:, 0]).mean(1); w = np.abs(lean) + 1e-6; mid = ((C[:, 1] - (C[:, 0] + C[:, 2])/2).mean(1)*w*np.sign(lean)).sum()/w.sum(); top = np.abs(lean).max(); way = np.sign((lean*np.abs(lean)).sum()) or 1
        rel = np.array((-.5*top*way, mid*way, .5*top*way)); rel = rel*(1.15 if deep else .7); level = C.mean(); show = np.clip(lean*way/top, .04, 1)[:now][a - d.view[0][0]:b - d.view[0][0] + 1]
        e = np.zeros((2, 2)); e[:, ax] = (-.8, .8); P = np.stack([s.place(name, side, at(e*(q["hw"], q["hh"]), 0), k).ravel() for k in range(a, b + 1)])
        across = np.zeros((2, 2)); across[:, 1 - ax] = (-.5, .5); V = np.stack([s.place(name, side, at(across*(q["hw"], q["hh"]), 0), k).ravel() for k in range(a, b + 1)])
        # lines of equal light run across the tile, however it leans
        v = V[:, 2:] - V[:, :2]; v = v/np.maximum(np.linalg.norm(v, axis=1), 1e-6)[:, None]; w = P[:, 2:] - P[:, :2]; w = (w - (w*v).sum(1)[:, None]*v)/show[:, None]; m = (P[:, 2:] + P[:, :2])/2; P = np.column_stack((m - w/2, m + w/2))
        ks = d.keys(P, 5*unseen(m, s.clock[a:b+1])*np.maximum(1, np.hypot(P[:, 2] - P[:, 0], P[:, 3] - P[:, 1])/400)); d.n += 1; g = f"g{d.n}"; names = ("x1", "y1", "x2", "y2")
        row = "".join(d.tag(n, [num(P[k, m], 0) for k in ks], ks.plus(a)) for m, n in enumerate(names)); stops = ""
        for m in range(3): v = rel[m]; stops += f'<stop offset="{num(m/2, 2)}" stop-color="{"#fff" if v > 0 else deep or "#000"}" stop-opacity="{num(min(.13 if deep else .5, v/(255 - level)) if v > 0 else min(.7, -v/max(level, 20)*(2.4 if deep else 1)), 3)}"/>'
        d.defs.append(f'<linearGradient id="{g}" gradientUnits="userSpaceOnUse" gradientTransform="scale(' + str(G) + ')" ' + " ".join(f'{n}="{num(P[0, m], 0)}"' for m, n in enumerate(names)) + f'>{row}{stops}</linearGradient>'); return f' fill="url(#{g})"'

    # ---- shapes
    def ellipse(d, name, side, c, r, z, k):
        """A disc on the tile, seen in perspective: centre, and the picture of its two radii."""
        e = .05; m = len(c); P = np.concatenate([at(c, 0), at(c + (e, 0), 0), at(c + (0, e), 0)]); P[:, 2] = np.tile(z, 3)
        q = d.s.place(name, side, P, k); o = q[:m]; return o, (q[m:2*m] - o)/e*r[:, None], (q[2*m:] - o)/e*r[:, None]
    def discs(d, p, name, side, k, t):
        c, r = p.discs(t); z = np.broadcast_to(np.asarray(p.z1(t), float), (len(c),)); o, u, v = d.ellipse(name, side, c, r, z, k)
        return np.column_stack((o, u, v)).ravel()
    # A round edge is three curves through fixed directions of the disc, so nothing swings round when it looks nearly circular.
    ROUND = np.array([(cos(a) - h*.7693*sin(a), sin(a) + h*.7693*cos(a)) for a, h in ((0, 0), (0, 1), (2*pi/3, -1), (2*pi/3, 0), (4*pi/3, -1), (4*pi/3, 0), (2*pi, -1), (2*pi, 0))])
    @staticmethod
    def disc_text(row): q = row.reshape(-1, 3, 2); return path("MCSSZ"*len(q), np.concatenate([o + Draw.ROUND @ np.array((u, v)) for o, u, v in q]))
    def tubes(d, p, name, side, k, t):
        c, r = p.discs(t); z0, z1 = (np.broadcast_to(np.asarray(z(t), float), (len(c),)) for z in (p.z0, p.z1)); b, u, v = d.ellipse(name, side, c, r, z0, k); o, _, _ = d.ellipse(name, side, c, r, z1, k); e = o - b; rows = []
        for m in range(len(c)):      # which way the disc leans, in its own plane; still sound when it is seen exactly edge-on
            J = np.column_stack((u[m], v[m])); w = np.array((v[m][1]*e[m][0] - v[m][0]*e[m][1], u[m][0]*e[m][1] - u[m][1]*e[m][0]))*p.turn; size = hypot(*w); w = w/size if size > 1e-9 else np.array((1., 0))
            rows.append((*b[m], *(J @ np.array((-w[1], w[0]))), *(J @ w), *e[m]))      # the foot, where the side leaves the rim, the way it leans, the rise
        return np.array(rows).ravel()
    @staticmethod
    def tube_text(row):      # the near half of the foot and the two sides; the top lies under the disc
        q = row.reshape(-1, 4, 2); return path("MCSLLZ"*len(q), np.concatenate([b + np.array((n, n - K*m, K*n - m, -m, -n - K*m, -n, e - n, e + n)) for b, n, m, e in q]))
    def wall(d, p, segs, name, side, k, t):
        """A raised shape and its sides as one outline: every edge that faces the camera is taken at its foot, every other at its top. What the
        top covers is drawn over it, so only the sides show."""
        f = p.pts(t); lo, hi = p.z0(t), p.z1(t); mk = lambda z: np.column_stack((f, np.broadcast_to(np.asarray(z, float), (len(f),)))); b, a = d.s.place(name, side, mk(lo), k), d.s.place(name, side, mk(hi), k); out = []; sign = p.sign
        cut = None
        if getattr(p, "cut", None):      # held to the tile's edge: a stretch along it has a side only where the letter reaches it
            rim = np.array(p.cut); cut = (np.abs(np.abs(f) - rim) < 1e-6).any(1); E = np.array([(f[g[0]], f[g[-1]]) for g in segs])
            def real(g):
                m = (f[g[0]] + f[g[-1]])/2; m = m - np.sign(m)*(np.abs(np.abs(m) - rim) < 1e-6)*1e-4; (x0, y0), (x1, y1) = E[:, 0].T, E[:, 1].T; up = (y0 <= m[1]) & (y1 > m[1]); dn = (y1 <= m[1]) & (y0 > m[1]); left = (x1 - x0)*(m[1] - y0) - (y1 - y0)*(m[0] - x0); return int((up & (left > 0)).sum()) != int((dn & (left < 0)).sum())
        for g in segs:
            top, low = a[list(g)], b[list(g)]; drop = low - top; tall = np.linalg.norm(drop, axis=1)[:, None]; tuck = top + drop/np.maximum(tall, 1e-6)*np.minimum(tall, .6)      # just inside the top, so nothing shows round it
            if cut is not None and cut[g[0]] and cut[g[-1]] and not real(g): out.append(top); continue
            if len(g) == 2:
                (x, y), u = low, top[0] - low[0]; out.append(tuck if ((y[0] - x[0])*u[1] - (y[1] - x[1])*u[0])*sign > 0 else low)
            else:      # a curve turns away bit by bit: its side narrows to nothing where it does
                w = []
                for v, u in ((top[1] - top[0], top[0] - low[0]), (top[3] - top[2], top[3] - low[3])):
                    if hypot(*v) < 1e-3: v = top[3] - top[0]
                    w.append(smooth(max(0, min(1, -(v[0]*u[1] - v[1]*u[0])*sign/max(hypot(*v)*hypot(*u), 1e-6)/.22))))
                w = np.array((w[0], w[0], w[1], w[1]))[:, None]; out.append(tuck + (low - tuck)*w)
        return np.concatenate(out).ravel()
    def sides(d, p, segs, name, side, k, t):
        """The side of a raised shape: one patch per edge, and only the edges that face the camera."""
        f = p.pts(t); lo, hi = p.z0(t), p.z1(t); mk = lambda z: np.column_stack((f, np.broadcast_to(np.asarray(z, float), (len(f),)))); b, a = d.s.place(name, side, mk(lo), k), d.s.place(name, side, mk(hi), k); out = []
        cut = None
        if getattr(p, "cut", None):      # held to the tile's edge: a stretch along it has a side only where the letter reaches it
            rim = np.array(p.cut); cut = (np.abs(np.abs(f) - rim) < 1e-6).any(1); E = np.array([(f[g[0]], f[g[-1]]) for g in segs])
            def real(g):
                m = (f[g[0]] + f[g[-1]])/2; m = m - np.sign(m)*(np.abs(np.abs(m) - rim) < 1e-6)*1e-4; (x0, y0), (x1, y1) = E[:, 0].T, E[:, 1].T; up = (y0 <= m[1]) & (y1 > m[1]); dn = (y1 <= m[1]) & (y0 > m[1]); left = (x1 - x0)*(m[1] - y0) - (y1 - y0)*(m[0] - x0); return int((up & (left > 0)).sum()) != int((dn & (left < 0)).sum())
        for g in segs:
            top, low = a[list(g)], b[list(g)]
            if len(g) == 2:
                (x, y), u = low, top[0] - low[0]
                if ((y[0] - x[0])*u[1] - (y[1] - x[1])*u[0])*p.sign > 0: low = top      # turned away: folded flat onto its top edge
            else:      # a curve turns away bit by bit: its wall narrows to nothing where it does
                w = []
                for v, u in ((top[1] - top[0], top[0] - low[0]), (top[3] - top[2], top[3] - low[3])):
                    if hypot(*v) < 1e-3: v = top[3] - top[0]
                    w.append(smooth(max(0, min(1, -(v[0]*u[1] - v[1]*u[0])*p.sign/max(hypot(*v)*hypot(*u), 1e-6)/.22))))
                low = top + (low - top)*np.array((w[0], w[0], w[1], w[1]))[:, None]
            if cut is not None and cut[g[0]] and cut[g[-1]] and not real(g): low = top
            rise = top - low; tall = np.linalg.norm(rise, axis=1)[:, None]; out.append(np.concatenate((low, (top + rise/np.maximum(tall, 1e-6)*np.minimum(tall, .6))[::-1])))      # tucked just under the top face, so no hairline shows between them
        return np.concatenate(out).ravel()
    @staticmethod
    def edgewise(ops):
        """The outline again, each edge with both its ends, so that the sides' outline has the same commands. Returns edges and commands."""
        segs = segments(ops); loops, i = [], 0
        for run in ops.split("Z")[:-1]: m = sum({"M": 1, "L": 1, "C": 3}[o] for o in run); loops.append((i, i + m)); i += m
        return segs, "".join("".join(("L" if m else "M") + ("L" if len(g) == 2 else "C") for m, g in enumerate(q for q in segs if i <= q[0] < j)) + "Z" for i, j in loops)
    def front(d, p, name, side):
        """Where the face is at every moment, edge by edge."""
        ix = [i for g in d.edgewise(p.ops)[0] for i in g]; a, b = d.span; return np.stack([d.s.place(name, side, p.pts(d.s.times[k]), k)[ix].ravel() for k in range(a, b + 1)])
    def drop(d, p, segs, name, side):
        """How far each point of the sides' outline lies from the same point of the face. Points of one height share one drop: they differ by a
        fraction of a pixel, and equal numbers pack to nothing."""
        a, b = d.span; F = d.front(p.face, name, side).reshape(b - a + 1, -1, 2); W = np.stack([d.wall(p, segs, name, side, k, d.s.times[k]) for k in range(a, b + 1)]).reshape(F.shape); O = W - F; ix = [i for g in segs for i in g]; n = len(p.pts(d.s.times[a]))
        for m, k in enumerate(range(a, b + 1)):
            t = d.s.times[k]; z = np.stack([np.broadcast_to(np.asarray(f(t), float), (n,))[ix] for f in (p.z0, p.z1)], 1).round(4); far = np.hypot(*O[m].T)
            for q in np.unique(z, axis=0):
                on = (z == q).all(1); top = far[on].max()
                for lo, hi in ((top*.9, 9e9), (.5, .7)):      # at the foot, or tucked just under the face
                    at_ = on & (far >= lo) & (far <= hi)
                    if at_.any() and np.abs(O[m][at_] - O[m][at_].mean(0)).max() < .5: O[m][at_] = O[m][at_].mean(0)
        return F, O.reshape(b - a + 1, -1)
    GRAZE = .12      # this close to edge-on (about seven degrees), one end of a shape can turn away before the other
    def raised(d, p, name, side):
        """The sides of a raised shape: one light outline while the tile is clearly tilted, and every side on its own for the few hundredths of a
        second in which the tile passes edge-on, where one outline could not be right."""
        a, b = d.span; s = d.s; graze = np.zeros(b - a + 1, bool)
        for i, k in enumerate(range(a, b + 1)): M, c = s.poses[name][k]; v = s.cams[k][1] - c; graze[i] = abs(v @ M[:, 2])/np.linalg.norm(v) < d.GRAZE
        out = ""
        for on, each in ((~graze, False), (graze, True)):
            if not on.any(): continue
            if on.all(): out += d.part(p, name, side, each=each); continue
            ready = np.convolve(on, np.ones(5), "same") > 0; seen = np.flatnonzero(ready); d.hold = seen[np.maximum(np.searchsorted(seen, np.arange(len(on)), "right") - 1, 0)]
            d.awake = (d.early(a + int(seen[0]) - 1), min(b, a + int(seen[-1]) + 1)); vis, va = d.shown(on); out += f'<g{vis}>{va}{d.part(p, name, side, each=each)}</g>'; d.hold = d.awake = None
        return out
    def name(d): d.ids = getattr(d, "ids", 0) + 1; return f"p{d.ids}"
    def stroke(d, p, name, side):
        """How thick a line looks: a round thread stays as thick however the tile leans."""
        a, b = d.span; R = range(a, b + 1); M = np.array([np.linalg.svd(np.diff(d.s.place(name, side, np.array([(0, 0, 0), (0, 0, 0), (.1, 0, 0), (.1, 0, 0), (.1, .1, 0)], float), k), axis=0)[[1, 3]], compute_uv=False)[0] for k in R])/.1/U
        w = np.array([p.width(d.s.times[k]) for k in R])*M; ks = d.keys(w[:, None], .06); v = [num(w[k]*G, 1) for k in ks]; return v[0], d.tag("stroke-width", v, ks.plus(a))
    def part(d, p, name, side, away=False, each=False):
        a, b = d.span; s = d.s; R = range(a, b + 1); T_ = s.times; pts = lambda A, ops: d.shape(A, Outline(ops))
        size_of = lambda run: sum({"M": 1, "L": 1, "C": 3, "S": 2}[o] for o in run)
        if p.kind == "words":
            rows = []
            for k in R:
                e = .05; q = s.place(name, side, p.mid + np.array([(0, 0, 0), (e, 0, 0), (0, -e, 0)]), k); u, v = (q[1] - q[0])/e/U, (q[2] - q[0])/e/U; sx = hypot(*u); th = np.arctan2(u[1], u[0]); m = (u @ v)/sx; sy = (u[0]*v[1] - u[1]*v[0])/sx
                rows.append((*q[0], th, m/max(sy, 1e-5), sx, sy))
            A = np.array(rows); A[:, 2] = np.unwrap(A[:, 2]); sk = np.arctan(A[:, 3]); W_ = np.array((1, 1, 60, 60, 60, 60.)); S_ = np.column_stack((A[:, 0], A[:, 1], A[:, 2], sk, A[:, 4], A[:, 5])); ks = d.keys(S_*W_, TOL*unseen(A[:, :2], s.clock[a:b+1]))
            f = [("translate", [f"{num(S_[k, 0]*G, 1)} {num(S_[k, 1]*G, 1)}" for k in ks]), ("rotate", [num(degrees(S_[k, 2]), 2) for k in ks]), ("skewX", [num(degrees(S_[k, 3]), 1) for k in ks]), ("scale", [f"{num(S_[k, 4]*G, 2)} {num(S_[k, 5]*G, 2)}" for k in ks])]
            head = "".join(f"{n}({v[0]})" for n, v in f); fill, an = d.paint(d.coloured(p, name, side)); moving = any(len(set(v)) > 1 for _, v in f)
            tr = "" if not moving else "".join(d.tag("transform", v if len(set(v)) > 1 else v, ks.plus(a), "animateTransform", f' type="{n}"' + (' additive="sum"' if m else "")) or f'<animateTransform attributeName="transform" type="{n}"{" additive=" + chr(34) + "sum" + chr(34) if m else ""}{d.clocked()[3]} values="{v[0]};{v[0]}"/>' for m, (n, v) in enumerate(f))
            return f'<path{fill} transform="{head}" d="{p.d}">{an}{tr}</path>'
        if p.kind == "threads":      # the same strands twice: dark, wide and a little lower, then in colour
            C = np.array((0, 0, .05)); V = np.stack([np.subtract(*s.place(name, side, np.stack((C + p.shift(T_[k]), C)), k)) for k in R]); ks = d.keys(V, .04); v = [f"{num(V[k, 0]*G, 1)} {num(V[k, 1]*G, 1)}" for k in ks]; dark, da = d.paint(d.coloured(p, name, side), "stroke"); w, wa = d.stroke(p, name, side); body = over = ""
            for q in p.strands:
                A, ops = np.stack([s.place(name, side, q.pts(T_[k]), k).ravel() for k in R]), q.ops
                if away: runs = ["M" + r for r in ops.split("M")[1:]]; n_ = [size_of(r) for r in runs]; use = d.needed(A, n_, name, True); ops = "".join(r for r, u in zip(runs, use) if u); A = A[:, np.repeat(use, np.array(n_)*2)]
                if not ops: continue
                D0, an = d.shape(A, Outline(ops), .7 if away else TOL); i = d.name(); body += f'<path id="{i}" d="{D0}">{an}</path>'; c, ca = d.paint(d.coloured(q, name, side), "stroke"); qw, qa = d.stroke(q, name, side); over += f'<use href="#{i}"{c} stroke-width="{qw}">{ca}{qa}</use>'
            return f'<g fill="none"><g{dark} stroke-width="{w}" transform="translate({v[0]})">{da}{wa}{d.tag("transform", v, ks.plus(a), "animateTransform", ' type="translate"')}{body}</g>{over}</g>'
        if p.kind == "discs": A = np.stack([d.discs(p, name, side, k, T_[k]) for k in R]); A = d.round_far(A, 6, name) if away else A; D0, an = d.shape(A, d.disc_text, TOL if p.op is None and not away else .7 if away else 1.5)
        elif p.kind == "tubes":
            m = (a + b)//2; _, u, v = d.ellipse(name, side, *[np.asarray(x)[:1] for x in p.discs(T_[m])], np.zeros(1), m); p.turn = 1 if u[0][0]*v[0][1] - u[0][1]*v[0][0] > 0 else -1; A = np.stack([d.tubes(p, name, side, k, T_[k]) for k in R]); A = d.round_far(A, 8, name) if away else A; D0, an = d.shape(A, d.tube_text, .7 if away else TOL*1.4)
        elif p.kind == "wall":
            segs = segments(p.ops); f = p.pts(T_[a]); outs = []; i = 0      # which way round the outline runs decides which patches face us
            x = f[:, 0]; y = f[:, 1]; first = p.ops.index("Z"); n0 = sum({"M": 1, "L": 1, "C": 3}[o] for o in p.ops[:first])
            loops, i = [], 0
            for run in p.ops.split("Z")[:-1]: m = sum({"M": 1, "L": 1, "C": 3}[o] for o in run); loops.append((i, i + m)); i += m
            best = 0
            for k in (R[0], R[len(R)//2], R[-1]):
                f = p.pts(T_[k]); ar = [np.sum(f[i:j, 0]*np.roll(f[i:j, 1], -1) - np.roll(f[i:j, 0], -1)*f[i:j, 1]) for i, j in loops]; m = max(ar, key=abs)
                if abs(m) > abs(best): best = m
            p.sign = np.sign(best)
            if away or each:
                A = np.stack([d.sides(p, segs, name, side, k, T_[k]) for k in R]); n_ = [2*len(g) for g in segs]; use = d.needed(A, n_, name, away, fold=True); segs = [g for g, u in zip(segs, use) if u]
                if not segs: return ""
                ops = "".join("M" + ("L" if len(g) == 2 else "C") + "L" + ("L" if len(g) == 2 else "C") + "Z" for g in segs); D0, an = d.shape(A[:, np.repeat(use, np.array(n_)*2)], Outline(ops), .5 if away else .3, most=2 if away else 1.5)
            else:
                _, ops = d.edgewise(p.ops); text = Outline(ops); F, O = d.drop(p, segs, name, side); F = F.reshape(len(F), -1); first = text(F[0] + O[0]) if a == 0 else text(F[0]); held = d.hold, d.awake; d.hold = d.awake = None; D0, an = d.shape(F, text); d.hold, d.awake = held
                an = an or f'<animate attributeName="d"{d.always()} values="{D0};{D0}"/>'; an += d.shape(O, text, .4, over=True)[1]; D0 = first
        elif getattr(p, "of", None) and (slide := d.slid(p, name, side)) is not None:
            ks = d.keys(slide, .3); v = [f"{num(slide[k, 0]*G, 0)} {num(slide[k, 1]*G, 0)}" for k in ks]; p.of.id = d.name(); deep = d.DEEP.get(d.base(name, side)) if name != "ui" else None
            return f'<use href="#{p.of.id}" fill="{deep or "#000"}" fill-opacity="{num(min(.85, p.op*3.2) if deep else p.op, 2)}" transform="translate({v[0]})">{d.tag("transform", v, ks.plus(a), "animateTransform", ' type="translate"')}</use>'
        elif getattr(p, "wall", None) and not away: ops = d.edgewise(p.ops)[1]; D0, an = d.shape(d.front(p, name, side), Outline(ops))
        else:
            A, ops = np.stack([s.place(name, side, p.pts(T_[k]), k).ravel() for k in R]), p.ops
            if away:
                mark = "Z" if "Z" in ops else ""; runs = [q + mark for q in (ops.split("Z")[:-1] if mark else ["M" + q for q in ops.split("M")[1:]])]; n_ = [size_of(q.strip("Z")) for q in runs]; use = d.needed(A, n_, name, True); ops = "".join(q for q, u in zip(runs, use) if u); A = A[:, np.repeat(use, np.array(n_)*2)]
            D0, an = d.shape(A, Outline(ops), .7 if away else TOL if p.op is None else 2 if name == "ui" else 1)
        if p.kind == "line":
            S0, sa = d.paint(d.coloured(p, name, side), "stroke"); w, wa = d.stroke(p, name, side); return f'<path fill="none"{S0} stroke-width="{w}" d="{D0}">{an}{sa}{wa}</path>'
        if p.op is not None:
            deep = d.DEEP.get(d.base(name, side)) if name != "ui" else None; return f'<path fill="{deep or "#000"}" fill-opacity="{num(min(.85, p.op*3.2) if deep else p.op, 2)}" d="{D0}">{an}</path>'
        C = d.coloured(p, name, side, p.kind in ("wall", "tubes"), away); fill, fa = d.paint(C); grad = None
        if p.colour == "ink" and p.kind == "fill" and not away:
            grad = d.slope(name, side, f"{name}.ink{side}", (8, 28))
        rim = f' stroke="#fff" stroke-opacity="{".1" if p.colour in ("ink", B.INK) else ".32"}" stroke-width="{num(.7*G)}"' if getattr(p, "edge", False) and not away else ""
        mine = getattr(p, "id", None)
        if mine and not away: p.id = None
        if grad or mine and not away: i = mine if mine and not away else d.name(); return f'<g{fill}{rim}><path id="{i}" d="{D0}">{an}</path></g>' + (f'<use href="#{i}"{grad}/>' if grad else "")
        return f'<path{fill}{rim} d="{D0}">{an}{fa}</path>'

    def slid(d, p, name, side):
        """How far a shadow lies from the face that casts it, if the face is all of one height; else None. Parts that are just sinking into the tile don't count."""
        s = d.s; a, b = d.span; out = []
        for k in range(a, b + 1):
            t = s.times[k]; f = p.of.pts(t); gap = s.place(name, side, p.pts(t), k) - s.place(name, side, f, k); high = f[:, 2] >= f[:, 2].max()*.95; m = gap[high].mean(0)
            if np.abs(gap[high] - m).max() > 1: return None
            out.append(m)
        return np.array(out)
    def covered(d, name, k, q, room):
        """Which of these points on the picture lie within the tile's outline at moment k."""
        s = d.s; inside = np.zeros(len(q), bool)
        for see, _, C in s.body(name, k).values():
            if not see: continue
            c = s.project(C, k); e = np.roll(c, -1, 0) - c; e = e/np.maximum(np.linalg.norm(e, axis=1), 1e-6)[:, None]; side_ = np.stack([e[m, 0]*(q[:, 1] - c[m, 1]) - e[m, 1]*(q[:, 0] - c[m, 0]) for m in range(4)]); inside |= (side_ > -room).all(0) | (side_ < room).all(0)
        return inside
    def needed(d, A, sizes, name, away, fold=False):
        """Which pieces of a shape, sizes giving the points of each, ever show: not folded flat, and if on the far side, not always behind the tile."""
        a, b = d.span; s = d.s; rows = sorted(set(d.hold.tolist())) if d.hold is not None else range(b - a + 1); ends = np.cumsum(sizes); use = np.zeros(len(sizes), bool); Q = A.reshape(len(A), -1, 2)
        for m in rows:
            q = Q[m]; t = s.times[a + m]; hid = d.covered(name, a + m, q, REST if t < UP[0] or t > TURNED else .8) if away else np.zeros(len(q), bool)
            for i, (e, n) in enumerate(zip(ends, sizes)):
                if use[i] or hid[e-n:e].all(): continue
                w = q[e-n:e]; use[i] = not fold or np.abs(w[:n//2] - w[n//2:][::-1]).max() > .05
        return use
    def round_far(d, A, n, name):
        """The same for discs and tubes, n numbers each: a box round every one of them."""
        q = A.reshape(len(A), -1, n//2, 2); o, r = q[:, :, 0], np.abs(q[:, :, 1:3]).sum(2); e = q[:, :, 3] if n == 8 else o*0; box = np.stack([o + r*c for c in ((1, 1), (1, -1), (-1, -1), (-1, 1))] + [o + e + r*c for c in ((1, 1), (1, -1), (-1, -1), (-1, 1))], 2)
        return A[:, np.repeat(d.needed(box.reshape(len(A), -1), [8]*q.shape[1], name, True), n)]
    def peeks(d, p, name, side):
        """The moments at which something on the far side shows past the tile's outline."""
        s = d.s; a, b = d.span; out = np.zeros(b - a + 1, bool)
        for k in range(a, b + 1):
            t = s.times[k]; room = REST if t < UP[0] or t > TURNED else .8
            if p.kind in ("discs", "tubes"): c, r = p.discs(t); z = np.broadcast_to(np.asarray(p.z1(t), float), (len(c),)); q = np.concatenate([np.column_stack((c + v*r[:, None], z)) for v in np.array([(1, 0), (0, 1), (-1, 0), (0, -1)])])
            elif p.kind == "wall": q = np.column_stack((p.pts(t), np.broadcast_to(np.asarray(p.z1(t), float), (len(p.pts(t)),))))
            else: q = p.pts(t)
            if p.kind in ("line", "threads"): room = 5 if p.kind == "threads" else .8 - p.width(t)/2
            inside = d.covered(name, k, s.place(name, side, q, k), room)
            out[k - a] = not inside.all()
        return np.convolve(out, np.ones(5), "same") > 0
    def tile(d, name, side, a, b):
        """One tile while one side of it faces the camera, from moment a to b."""
        d.span = (a, b); s = d.s; q = s.tiles[name]; R = range(a, b + 1); out = ""; bodies = [s.body(name, k) for k in R]; face = "top" if side == 1 else "under"
        # what stands on the far side and peeks out past the edge
        t_ = (s.times[a] + s.times[b])/2; far = [p for p in s.parts(name, -side, t_) if p.flat and p.kind in ("wall", "fill", "discs", "tubes", "line", "threads") and p.op is None]
        for p in far:
            on = d.peeks(p, name, -side); veil = va = ""
            if not on.any(): continue
            if p.kind == "threads":      # a sliver of the muscle beside a tile at rest would read as a mistake, so it fades as the tile finishes turning
                t = s.clock[a:b+1]; o = 1 - np.clip(np.abs(t[:, None] - t[on]).min(1)/.2, 0, 1); on = o > 0; ks = d.keys(o[:, None], .02); v = [num(o[k], 2) for k in ks]; veil = f' opacity="{v[0]}"'; va = d.tag("opacity", v, ks.plus(a))
            seen = np.flatnonzero(on); d.hold = seen[np.maximum(np.searchsorted(seen, np.arange(len(on)), "right") - 1, 0)]      # it rests while the tile hides it
            d.awake = (d.early(a + int(seen[0]) - 1), min(b, a + int(seen[-1]) + 1)); vis, sa = d.shown(on); out += f'<g{vis}{veil}>{sa}{va}{d.part(p, name, -side, away=True)}</g>'; d.hold = d.awake = None
        # the sides that face us and the face itself: fitted as one, so that corners they share are the same numbers and never part
        quads = []
        for k in ("0", "1", "2", "3"):
            for half in ("bf" if side == 1 else "fb"):
                key = k + half; on = np.array([bd[key][0] for bd in bodies])
                if not on.any(): continue
                near = (half == "f") == (side == 1); P = []; other = k + ("b" if half == "f" else "f")
                for bd, i in zip(bodies, R):
                    C = bd[key][2]; xy = s.project(C, i)
                    if near:      # it reaches a little way under the face, so nothing shows through where they meet
                        C = C.copy(); C[[2, 3] if half == "f" else [0, 1]] -= (-1, 1)[int(k) % 2]*.04*s.poses[name][i][0][:, int(k)//2]; P.append(s.project(C, i))
                    else: o = s.project(bd[other][2], i); mid = (o + xy)/2; P.append(np.stack((xy[0], xy[1], mid[2], mid[3])) if half == "b" else np.stack((mid[0], mid[1], xy[2], xy[3])))
                seen = np.flatnonzero(on); quads.append((key, on, np.stack(P).reshape(len(P), -1), None if on.all() else (d.early(a + int(seen[0]) - 1), min(b, a + int(seen[-1]) + 1))))
        P = np.stack([s.project(bd[face][2], i).ravel() for bd, i in zip(bodies, R)]); ks, bends = d.fit(np.hstack([P] + [q[2] for q in quads]), TOL, awake={k for q in quads for k in q[3] or ()}); part_of = lambda m: [(c[8*m:8*m+8], *e) for c, *e in bends]
        for m, (key, on, Q, awake) in enumerate(quads):
            c = d.seen(f"{name}.{key}"); base = bodies[0][key][1]
            if c is None: c = np.tile(np.array([int(d.SIDE.get(base, base)[j:j+2], 16) for j in (1, 3, 5)], float), (len(R), 1))
            else: c = d.lit(c, base, 1.0, True)
            d.awake = awake; D0, an = d.write(Q, Outline(RECT), ks, part_of(m + 1), on=on); d.awake = None; vis, va = d.shown(on); fill, fa = d.paint(c, tol=6); out += f'<path{vis}{fill} d="{D0}">{an}{va}{fa}</path>'
        C = d.face(name, side); D0, an = d.write(P, Outline(RECT), ks, part_of(0)); base = d.base(name, side); g = d.slope(name, side, f"{name}.{face}", deep=d.DEEP.get(base)); m = d.lit(C.reshape(-1, 10, 3).mean(1), base)
        fill, fa = d.paint(m); i = d.name(); out += f'<g{fill} stroke="#fff" stroke-opacity=".5" stroke-width="{num(1.1*G)}" stroke-linejoin="round"><path id="{i}" d="{D0}">{an}</path></g><use href="#{i}"{g}/>' if g else f'<path{fill} stroke="#fff" stroke-opacity=".5" stroke-width="{num(1.1*G)}" stroke-linejoin="round" d="{D0}">{an}</path>'
        for p in s.parts(name, side, t_): out += d.raised(p, name, side) if p.kind == "wall" else d.part(p, name, side)
        return out

    def shadows(d):
        """Soft shadows on the floor: round patches that fade out, set close enough to read as one shape."""
        s = d.s; d.span = (0, d.K - 1); out = ""; N = 9; R_ = 2.5
        stops = "".join(f'<stop offset="{num(j/N, 3)}" stop-color="COLOUR" stop-opacity="{num((exp(-(j/N*R_)**2/2) - exp(-R_**2/2))/(1 - exp(-R_**2/2)), 3)}"/>' for j in range(N + 1))
        for name, q in s.tiles.items(): d.defs.append(f'<radialGradient id="soft-{name}">{stops.replace("COLOUR", d.CAST[q["front"]])}</radialGradient>')
        fade = [ramp(t, UP[0], UP[1])*(1 - ramp(t, DOWN[1] - .9, DOWN[1])) + ramp(t, FLIP[0], FLIP[0] + .5)*(1 - ramp(t, TURNED - .5, TURNED)) for t in s.times]
        for name, q in s.tiles.items():
            patches, power = "", []
            nx, ny = max(2, round(q["hw"]*2/1.9)), max(2, round(q["hh"]*2/1.9))
            for u in (np.arange(nx) + .5)/nx*2 - 1:
                for v in (np.arange(ny) + .5)/ny*2 - 1:
                    rows = []
                    for i, t in enumerate(s.times):
                        M, c = s.poses[name][i]; f = depth(t); p = M @ (u*q["hw"], v*q["hh"], 0) + c; z = max(.02, p[2] - f); e = R_*(.62 + .30*z)*(.35 + .65*min(1, up(t)*1.3 + (f < 0)))
                        g = np.array((p[0] + .44*z, p[1] - .42*z, f)); xy = s.project(np.array([g, g + s.cams[i][0][:, 0]*e]), i); R, eye, *_ = s.cams[i]; sight = (eye - g)/np.linalg.norm(eye - g); rx = hypot(*(xy[1] - xy[0])); ry = rx*max(.05, sight[2]); x, y = xy[0]; room = min(1, x/rx/.9, (s.W - x)/rx/.9, y/ry/.9, (s.H - y)/ry/.9); sg = e/R_; full = q['hw']*q['hh']*4*max(.55, abs(M[2, 2]))/(nx*ny)/(2*pi*sg*sg); rows.append((x, y, rx, ry, 1.)); rows[-1] = (x, y, rx, ry, smooth(max(0., (min(1, x/rx, (s.W - x)/rx, y/ry, (s.H - y)/ry) - .62)/.38))); power.append(min(.66, .80*full/(1 + .10*z))*fade[i])
                    A = np.array(rows); ring = lambda r: f"M{join([num(r[0] - r[2], 0), num(r[1], 0)])}a{num(r[2], 0)} {num(r[3], 0)} 0 1 1 {num(2*round(r[2]), 0)} 0a{num(r[2], 0)} {num(r[3], 0)} 0 1 1 {num(-2*round(r[2]), 0)} 0"
                    ks = d.keys(A[:, :4], 3); D0 = ring(A[0]); an = d.tag("d", [ring(A[k, :4]) for k in ks], ks); o = A[:, 4]
                    if o.max() < .04: continue
                    ko = d.keys(o[:, None], .04) if np.ptp(o) > .06 else Keys([0]); vo = [num(o[k] if len(ko) > 1 else o.mean(), 2) for k in ko]; patches += f'<path opacity="{vo[0]}" d="{D0}">{an}{d.tag("opacity", vo, ko) if len(ko) > 1 else ""}</path>'
            power = np.array(power).reshape(-1, d.K).mean(0)[:, None]; ks = d.keys(power, .012); vals = [num(power[k, 0], 2) for k in ks]; out += f'<g fill="url(#soft-{name})" fill-opacity="{vals[0]}">{d.tag("fill-opacity", vals, ks)}{patches}</g>'
        return out

    # Chrome books an animated picture's next frame when the first of its timed blocks is done, and takes the blocks in any order. Empty blocks
    # beside the scene make that moment come before the scene is worked out, not after, so frames come evenly.
    BEAT = '<svg width="1" height="1"><rect><animate attributeName="x" dur="1s" repeatCount="indefinite" values="0;1"/></rect></svg>'*40
    def svg(d):
        s = d.s; sides = {n: [s.side(n, i) for i in range(d.K)] for n in s.tiles}; before = [s.order(i) for i in range(d.K)]
        # stretches of time in which one stacking order holds
        def sort(rules):
            left, out = list(s.tiles), []
            while left:
                n = next((x for x in left if not (rules[x] & set(left))), None)
                if n is None: return None
                left.remove(n); out.append(n)
            return out
        runs, a, rules = [], 0, {n: set() for n in s.tiles}
        for i in range(d.K):
            new = {n: rules[n] | before[i][n] for n in s.tiles}
            if sort(new) is None: runs.append((a, i, sort(rules))); a = i; new = before[i]
            rules = new
        runs.append((a, d.K - 1, sort(rules))); d.runs = runs; body = d.shadows() + f'<g transform="scale({num(1/G, 3)})">'; d.sizes = {"shadows": len(body)}
        view = {}      # how long each side stays in view, whatever else changes meanwhile
        for n in s.tiles:
            i = 0
            while i < d.K - 1:
                j = i + 1
                while j < d.K - 1 and sides[n][j] == sides[n][i]: j += 1
                for k in range(i, j): view[n, k] = (i, j)
                i = j
        breaks = [int(np.abs(s.times - m).argmin()) for m in MORPH if s.t0 < m < s.t1]
        for a, b, order in runs:
            for n in order:
                i = a
                while i < b:
                    j = min([b, view[n, i][1]] + [m for m in breaks if m > i]); d.view = [view[n, i]]; first, last = view[n, 0], view[n, d.K - 2]; mate = {first: last, last: first}.get(view[n, i]) if s.t0 == 0 and s.t1 == T and first != last and sides[n][0] == sides[n][-1] else None; d.view += [mate] if mate else []; g = d.tile(n, sides[n][i], i, j); on = np.ones(j - i + 1, bool); d.span = (i, j)
                    if j < d.K - 1: on[-1] = False
                    vis, va = d.shown(on); body += f'<g{vis}>{va}{g}</g>'; d.sizes[n] = d.sizes.get(n, 0) + len(g); i = j
        W, H = s.W, s.H; return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"><title>yb</title><defs>{d.clock()}{"".join(d.defs)}</defs>{d.BEAT}{body}</g></svg>'

def once(v):
    """Strings that come back again and again, such as start times, a face's movement that its sides follow, and outlines of nothing but zeros,
    are named once at the top and then only called."""
    v = re.sub(r'(<path(?: id="p\d+")?[^>]*?) d="[^"]*">(?=<animate attributeName="d"(?! additive)(?![^>]*additive))', r'\1 d="M0 0">', v)      # its own movement draws it from the first moment on
    names, whole = {}, re.compile(r'(?<==")[^"&]{40,}(?=")'); part = re.compile(r'(?<=[";])M0 0[a-z0 ]{12,}(?=[";])|\.333 \.667 \.667 1;\.333 0 \.667 \.333|(?:0 0 1 1;){3}0 0 1 1')
    def name(text): n = len(names); return f"&{names.setdefault(text, chr(97 + n%26) + (str(n//26) if n > 25 else ''))};"
    for found in (whole, part):
        count = {}
        for m in found.findall(v): count[m] = count.get(m, 0) + 1
        v = found.sub(lambda m: name(m[0]) if count[m[0]] > 1 else m[0], v)
        if found is whole: kept = dict(names)
    for text, n in kept.items(): names[part.sub(lambda m: f"&{names[m[0]]};" if m[0] in names else m[0], text)] = names.pop(text)
    return "<!DOCTYPE svg [" + "".join(f'<!ENTITY {n} "{t}">' for t, n in names.items()) + "]>" + v
def at_rest(v):
    """The first picture alone, for people who prefer less motion: every shape already holds its first position, so the movement and whatever is hidden go."""
    import xml.etree.ElementTree as E
    ns = "http://www.w3.org/2000/svg"; E.register_namespace("", ns); root = E.fromstring(v); tag = lambda e: e.tag.rsplit("}", 1)[-1]
    def trim(e):
        for c in list(e):
            if tag(c).startswith("animate") or tag(c) == "svg" or c.get("display") == "none" or c.get("opacity") == "0": e.remove(c); continue
            trim(c)
            if tag(c) == "g" and not len(c): e.remove(c)
    trim(root); defs = root.find(f"{{{ns}}}defs")
    while True:      # colours nothing uses any more, and then those only they used
        text = E.tostring(root, "unicode"); gone = [c for c in defs if c.get("id") and f"#{c.get('id')})" not in text and f'"#{c.get("id")}"' not in text]
        if not gone: return text
        for c in gone: defs.remove(c)

if __name__ == "__main__":
    import gzip
    ap = argparse.ArgumentParser(); ap.add_argument("--tall", action="store_true"); ap.add_argument("--from", dest="t0", type=float, default=0); ap.add_argument("--to", dest="t1", type=float, default=T); ap.add_argument("--out"); A = ap.parse_args()
    if A.tall: TOL = .3      # phones show this one at a third of the size, so it can stray further unseen
    here = Path(__file__).resolve().parent; name = "-tall" if A.tall else ""; d = Draw(Scene(B.TALL if A.tall else B.WIDE, A.t0, A.t1, json.loads((here/f"light{name}.json").read_text()))); v = d.svg(); still = at_rest(v); v = once(v); out = Path(A.out) if A.out else B.OUT/f"scene{name}.svg"; out.write_text(v); out.with_name(out.stem + "-still.svg").write_text(still)
    print(out.name, len(v)//1000, "KB,", len(gzip.compress(v.encode(), 6))//1000, "KB sent;", v.count("<path"), "shapes;", len(d.runs), "stacking orders at", [round(float(d.s.times[a]), 2) for a, _, _ in d.runs]); print({k: v//1000 for k, v in d.sizes.items()})
