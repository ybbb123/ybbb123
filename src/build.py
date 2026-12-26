# /// script
# dependencies = ["fonttools", "brotli"]
# ///
"""Draws the README. Run: uv run src/build.py

The page is one SVG. Its tiles are real boxes in a small 3D scene: the script projects
them, turns each face into translate/rotate/scale/rotate (an SVD of the projection, so
nothing blows up when a face is edge-on) and writes the result as SMIL, which runs
inside <img> in every browser engine. No JavaScript, no services.
"""
from math import sin, cos, pi, radians, degrees, atan2, hypot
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
GUT = 8
EASE = "0.8 0 0.14 1"
T = 24.0              # the whole piece, in seconds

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

# ---------------------------------------------------------------- motion helpers
STILL = False
def anim(attr, vals, dur, times=None, ease=None, mode=None):
    if STILL: return ""
    t = f' keyTimes="{";".join(n(v, 4) for v in times)}"' if times else ""
    e = f' calcMode="spline" keySplines="{";".join([ease]*(len(vals)-1))}"' if ease else ""
    m = f' calcMode="{mode}"' if mode else ""
    return f'<animate attributeName="{attr}" dur="{n(dur, 2)}s" repeatCount="indefinite"{m} values="{";".join(vals)}"{t}{e}/>'

def steps(attr, states, dur, hold=.45, shift=0):
    N = len(states); vals, times = [], []
    for i, s in enumerate(states):
        vals += [s, s]; times += [(i + shift) / N, (i + hold + shift) / N]
    vals.append(states[0]); times.append(1)
    if shift: vals.insert(0, states[0]); times.insert(0, 0)
    return anim(attr, vals, dur, times, EASE)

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

# ---------------------------------------------------------------- tile faces: each draws into (0, 0, w, h)
def face_yb(w, h, ts, cs):
    pad, gap, k = w*.034, w*.02, min(w/1184, h/600); iw = w - 2*pad - gap; out = ""
    states = [((0, 1, 0), (.50,)*3), ((.33, .34, .33), (.22, .78, .22)), ((.62, .19, .19), (.70, .30, .70)),
              ((.08, .22, .70), (.86, .14, .58)), ((.20, .60, .20), (.14, .20, .86)), ((.44, .12, .44), (.36, .50, .64))]
    for row in range(3):
        for col, draw in enumerate((letter_y, letter_b)):
            ds = []
            for hs, ss in states:
                g = 0 if 0 in hs else gap; ih = h - 2*pad - 2*g
                y = pad + sum(hs[:row])*ih + row*g; a = ss[row]*iw
                ds.append(draw(pad, y, a, hs[row]*ih, k) if col == 0 else draw(pad+a+gap, y, iw-a, hs[row]*ih, k))
            out += f'<path fill="{INK}" d="{ds[0]}">{steps("d", ds, 12, .38)}</path>'
    return out

def face_originals(w, h, ts, cs):
    N, bars = 18, ""; k = min(w - 40, h - ts - 56) / 292
    for i in range(N):
        L = [n(k*(88 + 46*sin(2*pi*(q/24 + 2*i/N)) + 10*sin(2*pi*(2*q/24 + 3*i/N)))) for q in range(25)]
        bars += f'<line x1="{n(26*k)}" x2="{L[0]}" transform="rotate({i*20})">{anim("x2", L, 4.5)}</line>'
    spin = "" if STILL else '<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="36s" repeatCount="indefinite"/>'
    return text("18 Originals", 24, 22 + ts*.72, ts) + (f'<g transform="translate({n(w/2)} {n((h + ts + 18)/2)})">'
        f'<g stroke="{INK}" stroke-width="{n(13*k)}">{spin}{bars}</g></g>')

def face_kit(w, h, ts, cs):
    maps = ["###.###" "..#.#.." "###.###" "..#...#" "###.###", "#" * 35,
            ".#.#.#." "#.#.#.#" ".#.#.#." "#.#.#.#" ".#.#.#.", "#.#.###" "#.#..#." "#.#..#." "#.#..#." "###.###",
            "..###.." ".#...#." "#..#..#" ".#...#." "..###.."]
    out = text("35 Components", 24, 22 + ts*.72, ts); top = 22 + ts + 26
    gx = (w - 48) / 6.88; gy = min((h - top - 24) / 4.88, gx*1.04); R = min(gx, gy)*.44; y0 = h - 24 - R - 4*gy
    for r in range(5):
        for c in range(7):
            rs = [n(R if m[r*7+c] == "#" else R*.2) for m in maps]
            out += f'<circle cx="{n(24 + R + c*(w-48-2*R)/6)}" cy="{n(y0 + r*gy)}" r="{rs[0]}" fill="{INK}">{steps("r", rs, 12, .5, (c+r)*.028)}</circle>'
    return out

def face_design(w, h, ts, cs):
    rows = ["Outcraft", "Design"] if ts > 60 else ["Outcraft Design"]
    foot = h - 24 - ts*.06; base = foot - ts*len(rows) - 14; size = min((base - 22) / .56, w*1.25)
    def glyph(wt):
        f = font(wt); gs = f.getGlyphSet(); g = gs["a"]; pen = DecomposingRecordingPen(gs); g.draw(pen)
        s = size / f["head"].unitsPerEm; ox = w/2 - g.width*s/2; P = lambda p: (ox + p[0]*s, base - p[1]*s)
        d, on, off, hand, cur = "", [], [], "", None
        for op, a in pen.value:
            pts = [P(p) for p in a if p]
            if op in ("moveTo", "lineTo"): cur = pts[0]; d += f"{'M' if op == 'moveTo' else 'L'}{n(cur[0])} {n(cur[1])}"; on.append(cur)
            elif op == "qCurveTo":
                ctrl, end = pts[:-1], pts[-1]
                for i, c in enumerate(ctrl):
                    e = end if i == len(ctrl)-1 else ((c[0]+ctrl[i+1][0])/2, (c[1]+ctrl[i+1][1])/2)
                    d += f"Q{n(c[0])} {n(c[1])} {n(e[0])} {n(e[1])}"
                    hand += f"M{n(cur[0])} {n(cur[1])}L{n(c[0])} {n(c[1])}L{n(e[0])} {n(e[1])}"; off.append(c); cur = e
                on.append(end)
            else: d += "Z"
        q = size/560*5 + 1.2
        return (d, hand, "".join(f"M{n(x-q)} {n(y-q)}h{n(2*q)}v{n(2*q)}h{n(-2*q)}z" for x, y in on)
            + "".join(f"M{n(x-q*.8)} {n(y)}l{n(q*.8)} {n(-q*.8)}l{n(q*.8)} {n(q*.8)}l{n(-q*.8)} {n(q*.8)}z" for x, y in off))
    gl = [glyph(v) for v in (900, 100, 500, 200)]; f = font(400); s = size / f["head"].unitsPerEm
    out = "".join(f'<path stroke="{INK}" stroke-width="1.2" d="M0 {n(base - v*s)}H{n(w)}"/>' for v in (0, f["OS/2"].sxHeight))
    for j, style in enumerate((f'fill="{INK}"', 'fill="none" stroke="#fff" stroke-width="1.4"', 'fill="#fff"')):
        ds = [g[j] for g in gl]; out += f'<path {style} d="{ds[0]}">{steps("d", ds, 12, .34)}</path>'
    return out + "".join(text(r, 22, foot - (len(rows)-1-i)*ts, ts) for i, r in enumerate(rows))

def face_muscle(w, h, ts, cs):
    N, F, dur = 36, 32, 6; rows = ["Muscle Recovery", "Engine"] if ts > 60 else ["Muscle Recovery Engine"]
    caps = ["How muscles recover,", "simulated. In research."] if ts > 60 else ["How muscles recover, simulated. In research."]
    top, bot = 22 + ts*len(rows) + 12, h - 28 - cs*1.1*len(caps); cy = (top+bot)/2; amp = (bot-top)/2 - 4
    squeeze = lambda f: smooth(f/.22) * (1 - smooth((f-.34)/.56))
    def fibre(i, f):
        q = squeeze(f); a = 2*pi*(i/N) + 2*pi*(4/N)*f; belly, ten = amp*(.42 + .58*q)*sin(a), amp*(.10 - .015*q)*sin(a)
        x0, x1 = w*(.13 + .135*q), w*(.87 - .135*q); mid = (x0+x1)/2 - w*.02; reach = (x1-x0)*(.20 + .06*q); lean = w*.037*cos(a)
        return (f"M0 {n(cy+ten)}L{n(x0-w*.07)} {n(cy+ten)}C{n(x0+reach*.55)} {n(cy+ten)} {n(mid-reach+lean)} {n(cy+belly)} {n(mid+lean)} {n(cy+belly)}"
                f"C{n(mid+reach+lean)} {n(cy+belly)} {n(x1-reach*.55)} {n(cy+ten)} {n(x1+w*.07)} {n(cy+ten)}L{n(w)} {n(cy+ten)}")
    out = (f'<g fill="none" stroke="{"#d4001a" if STILL else RED}" stroke-width="{n(max(2.2, amp*.024))}">'
        + anim("stroke", [RED, "#d4001a", "#d4001a", RED, RED], dur, [0, .2, .36, .85, 1]))
    for i in range(N): out += f'<path d="{fibre(i, .28 if STILL else 0)}">{anim("d", [fibre(i, q/F) for q in range(F+1)], dur)}</path>'
    out += "</g>" + "".join(text(r, 23, 22 + ts*.72 + i*ts, ts) for i, r in enumerate(rows))
    return out + "".join(text(r, 24, h - 26 - (len(caps)-1-i)*cs*1.1, cs, w=500, track=-.02) for i, r in enumerate(caps))

def face_ui(w, h, ts, cs):
    """A page in the page. It opens while the README itself is lying flat."""
    cx, cy, S = w/2, (ts + h - cs)/2 + 2, min(w*.325, h*.30); out = []
    times = [0, 18.6] + [18.6 + .14*i for i in range(1, 38)] + [T]
    def up_(t): return ramp(t, 18.6, 20.4) * (1 - ramp(t, 22.0, 23.7))
    def project(u, v, z, t):
        up = up_(t); pitch = radians(60)*up; yaw = radians(-38 + 14*ramp(t, 19.5, 23))*up**2.2
        z = z*.30*up - .28*up; x, y = u*cos(yaw) - v*sin(yaw), u*sin(yaw) + v*cos(yaw)
        y, d = y*cos(pitch) - z*sin(pitch), y*sin(pitch) + z*cos(pitch); p = 1/(1 - d*.17)
        return cx + x*p*S, cy + y*p*S - S*(.14*sin(pi*up) + .06*up)
    rest = 21.2 if STILL else 0
    def draw(frame, style):
        out.append(f'<path {style} d="{frame(rest)}">{anim("d", [frame(t) for t in times], T, [t/T for t in times])}</path>')
    def poly(pts, z, fill): draw(lambda t: "M" + "L".join(f"{n(a)} {n(b)}" for a, b in (project(u, v, z, t) for u, v in pts)) + "Z", f'fill="{fill}"')
    def posts(pts, z0, z1): draw(lambda t: "".join("M%s %sL%s %s" % tuple(map(n, (*project(u, v, z0, t), *project(u, v, z1, t)))) for u, v in pts), 'fill="none" stroke="#fff" stroke-width="1.6"')
    rect = lambda x, y, a, b: [(x, y), (x+a, y), (x+a, y+b), (x, y+b)]
    disc = lambda x, y, r, k: [(x + r*cos(2*pi*i/k), y + r*sin(2*pi*i/k)) for i in range(k)]
    def pill(x, y, a, b, k=7):
        r = b/2; return ([(x+a-r + r*sin(pi*i/k), y+r - r*cos(pi*i/k)) for i in range(k+1)] + [(x+r - r*sin(pi*i/k), y+r + r*cos(pi*i/k)) for i in range(k+1)])
    poly(rect(-1.12, -.92, 2.24, 1.84), 0, PAPER)
    for x, a in ((-1.02, .34), (.46, .16), (.68, .16), (.90, .12)): poly(rect(x, -.83, a, .045), .25, INK)
    top = rect(-1.02, -.70, 2.04, .82); posts(top, 0, .9); poly(top, .9, RED)
    for x, y, a in ((-.92, -.58, 1.16), (-.92, -.40, .82)): posts([(x, y+.12), (x+a, y+.12)], .9, 1.5); poly(rect(x, y, a, .12), 1.5, PAPER)
    posts([(-.84, -.06), (-.54, -.06)], .9, 1.6); poly(pill(-.92, -.14, .46, .16), 1.6, INK)
    posts([(.36, -.29), (.88, -.29), (.62, -.03)], .9, 2.1); poly(disc(.62, -.29, .27, 22), 2.1, YELLOW)
    for x, c in ((-1.02, YELLOW), (-.32, PINK), (.38, GREEN)): r = rect(x, .20, .64, .62); posts(r, 0, 1.15); poly(r, 1.15, c)
    poly(pill(-.92, .30, .30, .15), 1.55, INK); poly(pill(-.755, .315, .12, .12), 1.66, PAPER)
    for y, a in ((.60, .42), (.69, .28)): poly(rect(-.92, y, a, .045), 1.4, INK)
    poly(rect(-.22, .50, .44, .03), 1.5, INK); poly(disc(.06, .515, .06, 16), 1.62, RED)
    for i, b in enumerate((.18, .30, .24, .40)): poly(rect(.48 + i*.115, .74-b, .08, b), 1.45, INK)
    low = max(project(u, v, 0, 18.6 + i*.03)[1] for i in range(180) for u, v in rect(-1.12, -.92, 2.24, 1.84))
    assert low < h - 26 - cs, f"mini page reaches the caption ({low:.0f} of {h - 26 - cs:.0f})"
    return "".join(out) + text("Outcraft UI", 23, 22 + ts*.74, ts, fill=PAPER) + text("Interfaces worth stopping for.", 25, h - 26, cs, w=500, track=-.02, fill=PAPER)

# ---------------------------------------------------------------- the scene
# name: front, front colour, back colour, axis it tumbles around, delay of its tumble, lift
CAST = {
    "yb":        (face_yb, RED, YELLOW, "x", .0, 150),
    "originals": (face_originals, YELLOW, PINK, "y", .3, 250),
    "ui":        (face_ui, BLUE, RED, "y", .55, 90),
    "muscle":    (face_muscle, PINK, GREEN, "x", .8, 200),
    "design":    (face_design, GREEN, LILAC, "y", 1.05, 70),
    "kit":       (face_kit, GREY, YELLOW, "x", 1.3, 140),
}
WIDE = dict(H=1080, pitch=57, yaw=-46, ts={"ui": 58, "yb": 0, "originals": 36, "muscle": 38, "design": 32, "kit": 32}, cs=25, at={
    "yb": (0, 0, 780, 440), "originals": (780, 0, 420, 440), "ui": (0, 440, 620, 640),
    "muscle": (620, 440, 580, 340), "design": (620, 780, 290, 300), "kit": (910, 780, 290, 300)})
TALL = dict(H=1640, pitch=43, yaw=-38, ts={"ui": 84, "yb": 0, "originals": 54, "muscle": 72, "design": 72, "kit": 54}, cs=43, at={
    "yb": (0, 0, 1200, 460), "ui": (0, 460, 720, 680), "originals": (720, 460, 480, 340), "kit": (720, 800, 480, 340),
    "design": (0, 1140, 480, 500), "muscle": (480, 1140, 720, 500)})

LIFT, LAND, FLAT = 2.2, (10.9, 12.7), (16.4, 18.4)     # tip up, touch down, flip back
def up(t): return ramp(t, LIFT, LIFT + 1.7) * (1 - ramp(t, *LAND))
def flip(t, delay): return pi*ramp(t, 7.3 + delay, 9.3 + delay) + pi*ramp(t, FLAT[0] + delay*.55, FLAT[0] + 1.15 + delay*.55)
KEYS = [0] + [LIFT - .8 + .08*i for i in range(int((LAND[1] - LIFT + 1.6)/.08) + 2)] + [FLAT[0] + .06*i for i in range(33)] + [T]
KEYS = sorted(set(round(k, 3) for k in KEYS))

def scene(L):
    W, H = 1200, L["H"]; frame = [(1, 0, 0)] * 241
    def camera(t):
        u = up(t); q = min(t/.1, 239.999); i = int(q); q -= i; a, b = frame[i], frame[i+1]
        return radians(L["pitch"])*u, radians(L["yaw"] + 32*ramp(t, 3, 11.4))*u**1.5, [a[j] + (b[j]-a[j])*q for j in range(3)]
    def project(p, t):
        pitch, yaw, (S, mx, my) = camera(t); x, y, z = p[0] - W/2, p[1] - H/2, p[2]; D = 3600
        x, y = x*cos(yaw) - y*sin(yaw), x*sin(yaw) + y*cos(yaw)
        y, d = y*cos(pitch) - z*sin(pitch), y*sin(pitch) + z*cos(pitch); s = S*D/(D - d)
        return W/2 + x*s + mx, H/2 + y*s + my
    def pose(name, t):
        """Screen centre and the screen vectors of the box's three half-axes."""
        _, _, _, axis, delay, lift = CAST[name]; x, y, w, h = L["at"][name]; u = up(t); a = flip(t, delay)
        c = (x + w/2, y + h/2, u*(lift + 34*sin(2*pi*(t - 3)/3.2 + delay*4)) + (1-u)*-160*abs(sin(a)))
        if axis == "y": U, V, N = (cos(a), 0, -sin(a)), (0, 1, 0), (sin(a), 0, cos(a))
        else: U, V, N = (1, 0, 0), (0, cos(a), sin(a)), (0, -sin(a), cos(a))
        o = project(c, t)
        def arm(v, k): e = .5; q = project(tuple(c[i] + v[i]*e for i in range(3)), t); return ((q[0]-o[0])/e*k, (q[1]-o[1])/e*k)
        return o, arm(U, 1), arm(V, 1), arm(N, 32*u), (w/2 - GUT, h/2 - GUT)
    # Auto-framing: keep every corner on the canvas, as large as it will go, without jitter.
    fits = []
    for i in range(241):
        pts = []
        for name in L["at"]:
            o, U, V, N, (hw, hh) = pose(name, i*.1)
            pts += [(o[0] + a*U[0]*hw + b*V[0]*hh, o[1] + a*U[1]*hw + b*V[1]*hh) for a in (-1, 1) for b in (-1, 1)]
        x0, x1 = min(q[0] for q in pts), max(q[0] for q in pts); y0, y1 = min(q[1] for q in pts), max(q[1] for q in pts)
        k = min(1, (W - 16)/(x1 - x0), (H - 16)/(y1 - y0)); fits.append((k, (W/2 - (x0+x1)/2)*k, (H/2 - (y0+y1)/2)*k))
    lo, hi = int((LIFT - .8)*10), int((LAND[1] + .8)*10)
    for i in range(lo, hi):
        near = lambda j: (min(fits[max(lo, min(hi, m))][0] for m in range(j-4, j+5)), *fits[max(lo, min(hi, j))][1:])
        ws = [(2.718 ** -((j/3.2)**2), near(i+j)) for j in range(-8, 9)]; tot = sum(w for w, _ in ws)
        edge = min(1, (i-lo)/5, (hi-i)/5); v = [sum(w*q[m] for w, q in ws)/tot for m in range(3)]
        frame[i] = (1 + (v[0]-1)*edge, v[1]*edge, v[2]*edge)
    det = lambda a, b: a[0]*b[1] - a[1]*b[0]

    kt = [k/T for k in KEYS]
    dense = [i*T/2400 for i in range(2401)]
    def shown(fn):
        """Visibility track for a face: it flips only when the face is edge-on."""
        vis = [fn(t) > 1e-6 for t in dense]; tr = [(0, vis[0])] + [(dense[i]/T, v) for i, v in enumerate(vis) if i and v != vis[i-1]]
        word = lambda v: "visible" if v else "hidden"
        if len(tr) == 1: return f' visibility="{word(tr[0][1])}"', "", tr[0][1]
        return f' visibility="{word(vis[0])}"', anim("visibility", [word(v) for _, v in tr], T, [t for t, _ in tr], mode="discrete"), True
    def placed(name, back, body):
        """Wrap a face in translate/rotate/scale/rotate tracks from the SVD of its projection."""
        axis = CAST[name][3]; rows, prev = [], None
        for t in KEYS:
            o, U, V, N, (hw, hh) = pose(name, t); s = -1 if back else 1
            o = (o[0] + s*N[0]/2, o[1] + s*N[1]/2)
            if back: U, V = ((-U[0], -U[1]), V) if axis == "y" else (U, (-V[0], -V[1]))
            a, b, c, d = U[0], U[1], V[0], V[1]
            E, F, G, Hh = (a+d)/2, (a-d)/2, (b+c)/2, (b-c)/2; Q, R = hypot(E, Hh), hypot(F, G)
            a1, a2 = atan2(G, F) if R > 1e-7 else 0, atan2(Hh, E) if Q > 1e-7 else 0
            be, al = (a2 - a1)/2, (a2 + a1)/2; s1, s2 = Q + R, Q - R
            opts = [(al + i*pi/2 + 0, s1, s2, be - i*pi/2) if i % 2 == 0 else (al + i*pi/2, s2, s1, be - i*pi/2) for i in range(-4, 5)]
            opts += [(x + pi, p, q, y + pi) for x, p, q, y in opts] + [(x + pi, p, q, y - pi) for x, p, q, y in opts]
            if min(Q, R) < 1e-6:      # flat to the camera: the first angle is free, so keep the neighbour's
                x = prev[0] if prev else radians(-90)
                opts = [(x, Q, Q, a2 - x), (x, -Q, -Q, a2 - x + pi)] if R < Q else [(x, R, -R, x - a1), (x, -R, R, x - a1 + pi)]
                opts = [(x, p, q, y + j*2*pi) for x, p, q, y in opts for j in (0, -1, 1, -2, 2, -3, 3)]
            if prev: opts.sort(key=lambda q: abs(q[0]-prev[0]) + abs(q[3]-prev[3]) + abs(q[1]-prev[1]) + abs(q[2]-prev[2]))
            prev = opts[0]; rows.append((o, prev))
            x, p, q, y = prev; M = (cos(x)*p*cos(y) - sin(x)*q*sin(y), sin(x)*p*cos(y) + cos(x)*q*sin(y), -cos(x)*p*sin(y) - sin(x)*q*cos(y), -sin(x)*p*sin(y) + cos(x)*q*cos(y))
            assert max(abs(i - j) for i, j in zip(M, (a, b, c, d))) < 1e-6, (name, t)
        # carry the first real angle back to frame 0, where the choice was free
        k = next((i for i, (_, r) in enumerate(rows) if abs(abs(r[1]) - abs(r[2])) > 1e-6), None)
        if k: 
            for i in range(k):
                o, (x, s1, s2, y) = rows[i]; rows[i] = (o, (rows[k][1][0], s1, s2, x + y - rows[k][1][0]))
        tr = lambda kind, vals: "" if STILL else f'<animateTransform attributeName="transform" type="{kind}" dur="{n(T)}s" repeatCount="indefinite" values="{";".join(vals)}" keyTimes="{";".join(n(k, 4) for k in kt)}"/>'
        t_ = [f"{n(o[0])} {n(o[1])}" for o, _ in rows]; r1 = [n(degrees(r[0]), 2) for _, r in rows]
        s_ = [f"{n(r[1], 4)} {n(r[2], 4)}" for _, r in rows]; r2 = [n(degrees(r[3]), 2) for _, r in rows]
        return (f'<g transform="translate({t_[0]})">{tr("translate", t_)}<g transform="rotate({r1[0]})">{tr("rotate", r1)}'
                f'<g transform="scale({s_[0]})">{tr("scale", s_)}<g transform="rotate({r2[0]})">{tr("rotate", r2)}{body}</g></g></g></g>')

    # back to front for a camera that sits front-left: north first, then east
    names, order = list(L["at"]), []
    def behind(a, b):
        ax, ay, aw, ah = L["at"][a]; bx, by, bw, bh = L["at"][b]
        return (ay + ah <= by and ax < bx + bw and bx < ax + aw) or (ax >= bx + bw and ay < by + bh and by < ay + ah)
    while names:
        k = next(x for x in names if not any(behind(y, x) for y in names if y != x)); names.remove(k); order.append(k)

    # the poster on the backs: one yb across every tile
    pad = 46; big = min(W/1184, H/900)*1.12; iw, ih = W - 2*pad - 44, H - 2*pad
    splits = [(.5, 1), (.5, 1), (.76, 1), (.24, 1), (.5, 1), (.5, 1)]; pt = [0, 12.7/T, 13.7/T, 14.9/T, 16.0/T, 1]
    ys = [letter_y(pad, pad, s*iw, ih, big) for s, _ in splits]; bs = [letter_b(pad + s*iw + 44, pad, (1-s)*iw, ih, big) for s, _ in splits]
    poster = "" if STILL else (f'<g id="p" fill="{INK}">' + "".join(f'<path d="{d[0]}">{anim("d", d, T, pt, "0.7 0 0.2 1")}</path>' for d in (ys, bs)) + "</g>")

    defs, ground, solid = poster, "", ""
    for name in order:
        draw, front, back, axis, delay, lift = CAST[name]; x, y, w, h = L["at"][name]; hw, hh = w/2 - GUT, h/2 - GUT
        defs += f'<clipPath id="{name}"><rect width="{n(2*hw)}" height="{n(2*hh)}"/></clipPath>'
        # the empty slot it leaves in the page
        def slot(t): return "M" + "L".join("%s %s" % tuple(map(n, project((x + w/2 + i*hw, y + h/2 + j*hh, 0), t))) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))) + "Z"
        if not STILL:
            ground += f'<path d="{slot(0)}">{anim("d", [slot(t) for t in KEYS], T, kt)}</path>'
            def side(axis_, s):
                def d(t):
                    o, U, V, N, _ = pose(name, t); pts = []
                    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        a, b = (s*hw, i*hh) if axis_ == "u" else (i*hw, s*hh)
                        pts.append((o[0] + U[0]*a + V[0]*b + N[0]*j/2, o[1] + U[1]*a + V[1]*b + N[1]*j/2))
                    return "M" + "L".join(f"{n(p)} {n(q)}" for p, q in pts) + "Z"
                return d
            for ax, s, k in (("v", -1, .5), ("u", 1, .5), ("u", -1, .5), ("v", 1, .74)):
                def facing(t, ax=ax, s=s):
                    _, U, V, N, _ = pose(name, t)
                    return s*(det(V, N) if ax == "u" else det(N, U))
                attr, track, ever = shown(facing)
                if ever:
                    d = side(ax, s); solid += f'<path fill="{shade(front, k)}"{attr} d="{d(0)}">{track}{anim("d", [d(t) for t in KEYS], T, kt)}</path>'
            attr, track, _ = shown(lambda t: -det(*pose(name, t)[1:3]))
            crop = f'<g transform="translate({n(-hw)} {n(-hh)})"><g clip-path="url(#{name})"><rect width="{n(2*hw)}" height="{n(2*hh)}" fill="{back}"/><use href="#p" x="{n(-x - GUT)}" y="{n(-y - GUT)}"/></g></g>'
            solid += f'<g{attr}>{track}{placed(name, True, crop)}</g>'
        ts = L["ts"][name]
        body = f'<g transform="translate({n(-hw)} {n(-hh)})"><g clip-path="url(#{name})"><rect width="{n(2*hw)}" height="{n(2*hh)}" fill="{front}"/>{draw(2*hw, 2*hh, ts, L["cs"])}</g></g>'
        if STILL: solid += f'<g transform="translate({n(x + w/2)} {n(y + h/2)})">{body}</g>'
        else:
            attr, track, _ = shown(lambda t: det(*pose(name, t)[1:3])); solid += f'<g{attr}>{track}{placed(name, False, body)}</g>'
    if not STILL:
        op = [n(up(t), 2) for t in KEYS]
        ground = f'<g fill="#808080" fill-opacity=".16" stroke="#808080" stroke-width="1.5" opacity="0">{anim("opacity", op, T, kt)}{ground}</g>'
        for t in KEYS:
            for name in order:
                o, U, V, N, (hw, hh) = pose(name, t)
                for i in (-1, 1):
                    for j in (-1, 1):
                        px, py = o[0] + i*U[0]*hw + j*V[0]*hh, o[1] + i*U[1]*hw + j*V[1]*hh
                        if not (-60 < px < W + 60 and -4 < py < H + 4): OUTSIDE.append((n(t), name, n(px), n(py)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"><title>yb</title><defs>{defs}</defs>{ground}{solid}</svg>')
OUTSIDE = []

# ---------------------------------------------------------------- the links
def button(label, colour, fill, tall):
    W, H, s = 400, 116 if tall else 96, 42 if tall else 31
    out = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"><title>{label}</title><rect x="{GUT}" y="{GUT}" width="{W-2*GUT}" height="{H-2*GUT}" fill="{colour}"/>'
    out += text(label, 30, H/2 + s*.35, s, fill=fill)
    if not tall:
        go = "" if STILL else '<animateTransform attributeName="transform" type="translate" dur="4s" repeatCount="indefinite" calcMode="spline" keyTimes="0;.7;1" values="0 0;0 0;40 -40" keySplines="0 0 1 1;.7 0 .2 1"/>'
        arrow = "M0 20L20 0M4 0H20V16"
        out += (f'<clipPath id="a"><rect x="346" y="34" width="28" height="28"/></clipPath><g clip-path="url(#a)" fill="none" stroke="{fill}" stroke-width="3.6"><g>{go}'
                f'<path transform="translate(350 38)" d="{arrow}"/><path transform="translate(310 78)" d="{arrow}"/></g></g>')
    return out + "</svg>"

SITE, GH = "https://outcraft-ui.vercel.app", "https://github.com/ybbb123"
LINKS = [("outcraft-ui", "Outcraft UI", BLUE, PAPER, SITE), ("outcraft-design", "Outcraft Design", GREEN, INK, f"{GH}/Outcraft-Design"),
         ("muscle-recovery", "Muscle Recovery", PINK, INK, f"{GH}/Muscle-recovery-engine")]
ALT = ("yb. A grid of six tiles lifts off the page, turns in space, lands as one giant yb and flips back. Outcraft UI: interfaces worth stopping for, "
       "with 18 Originals and 35 components. Outcraft Design. Muscle Recovery Engine: how muscles recover, simulated, in research.")

def main():
    global STILL
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.svg"): old.unlink()
    for suffix, still, tall in (("", 0, 0), ("-still", 1, 0), ("-tall", 0, 1), ("-tall-still", 1, 1)):
        STILL = bool(still); OUTSIDE.clear()
        (OUT / f"yb{suffix}.svg").write_text(scene(TALL if tall else WIDE))
        if OUTSIDE: print(f"yb{suffix} leaves the canvas:", OUTSIDE[::max(1, len(OUTSIDE)//8)])
        for slug, label, colour, fill, _ in LINKS: (OUT / f"{slug}{suffix}.svg").write_text(button(label, colour, fill, tall))
    def picture(name, width, href, alt):
        src = lambda media, s: f'<source media="{media}" srcset="tiles/{name}{s}.svg">'
        return (f'<a href="{href}"><picture>' + src("(max-width: 1011px) and (prefers-reduced-motion: reduce)", "-tall-still")
            + src("(prefers-reduced-motion: reduce)", "-still") + src("(max-width: 1011px)", "-tall")
            + f'<img align="top" width="{width}" src="tiles/{name}.svg" alt="{alt}"></picture></a>')
    (ROOT / "README.md").write_text("<p>" + picture("yb", "100%", SITE, ALT)
        + "".join(picture(slug, "33.33%", href, label) for slug, label, _, _, href in LINKS) + "</p>\n")
    for p in sorted(OUT.glob("*.svg")): print(f"{p.stat().st_size/1024:7.1f} KB  {p.name}")

main()
