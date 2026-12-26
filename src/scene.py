"""Renders the 3D scene. Run inside Blender 5.3:

  uv pip install --target <deps> --python-version 3.13 --only-binary :all: fonttools brotli skia-pathops
  PYTHONPATH=<deps> blender -b --python-use-system-env --python src/scene.py -- \
      --out <folder> [--tall | --solo design|muscle] [--fps 60] [--from 0 --to 18 | --at 4.3,10.7 | --check] [--width 1200] [--samples 48]

Every frame is posed from a time t, so nothing is keyframed and any moment can be rendered alone.
"""
import sys, re, argparse
from math import sin, cos, pi, radians, hypot, exp
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy, bmesh
from mathutils import Matrix, Vector
import build as B

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--tall", action="store_true")
ap.add_argument("--fps", type=float, default=60); ap.add_argument("--from", dest="t0", type=float, default=0)
ap.add_argument("--to", dest="t1", type=float); ap.add_argument("--at"); ap.add_argument("--width", type=int, default=1200)
ap.add_argument("--solo", choices=("design", "muscle"), help="one project on its own instead of the whole scene"); ap.add_argument("--samples", type=int, default=48); ap.add_argument("--check", action="store_true")
A = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])

L = B.TALL if A.tall else B.WIDE
W, H, U = (876, 606, 100) if A.solo else (1200, L["H"], 100)          # design units, and design units per Blender unit
T = 8.0 if A.solo else 18.0
A.t1 = A.t1 or T
TH = .36                              # slab thickness
UP, DOWN, TUMBLE, POSTER = (1.5, 4.3), (9.7, 12.0), (5.7, .85, 2.6), (12.0, 13.0)
FLIP = (13.9, .62, 1.8)               # the poster turns back into the tiles, one after another
ramp, smooth = B.ramp, B.smooth
def up(t): return ramp(t, *UP) * (1 - ramp(t, *DOWN))
def tumble(t, delay): a, k, d = TUMBLE; return pi*ramp(t, a + delay*k, a + delay*k + d)
def unflip(t, delay): a, k, d = FLIP; return pi*ramp(t, a + delay*k, a + delay*k + d)

TURNED = FLIP[0] + 1.3*FLIP[1] + FLIP[2]      # the last tile is home

# ---------------------------------------------------------------- materials
def srgb(h): return tuple(((v/12.92) if v <= .04045 else ((v + .055)/1.055)**2.4) for v in (int(h[i:i+2], 16)/255 for i in (1, 3, 5)))
_m = {}
def mat(c, rough=.5, coat=.55, name=""):
    key = c + name
    if key not in _m:
        m = _m[key] = bpy.data.materials.new(key); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*srgb(c), 1); b.inputs["Roughness"].default_value = max(rough, .5)
        b.inputs["Coat Weight"].default_value = coat*.3; b.inputs["Coat Roughness"].default_value = .34
        v = m.node_tree.nodes.new("ShaderNodeOutputAOV"); v.aov_name = "solid"; v.inputs["Value"].default_value = 1      # which pixels are object, not shadow
    return _m[key]
INK = lambda: mat(B.INK, .30, .5)

# ---------------------------------------------------------------- outlines to geometry
def parse(d, w, h):
    """An SVG path as cubic splines, in units centred on the tile."""
    P = lambda x, y: ((x - w/2)/U, (h/2 - y)/U)
    out, cur, start, op, seg = [], None, None, None, None
    tok = re.findall(r"[MLHVCQZ]|-?\d*\.?\d+", d); i = 0
    def take(k):
        nonlocal i; v = [float(x) for x in tok[i:i+k]]; i += k; return v
    def cubic(a, b, e): seg.append((cur, a, b, e))
    while i < len(tok):
        if tok[i].isalpha(): op = tok[i]; i += 1
        if op == "M":
            cur = start = tuple(take(2)); seg = []; op = "L"
        elif op == "Z":
            if hypot(cur[0]-start[0], cur[1]-start[1]) > .05: seg.append((cur, None, None, start))
            if seg: out.append([tuple(P(*q) if q else None for q in s) for s in seg])
            cur = start; op = None
        else:
            if op == "L": e = tuple(take(2)); seg.append((cur, None, None, e))
            elif op == "H": e = (take(1)[0], cur[1]); seg.append((cur, None, None, e))
            elif op == "V": e = (cur[0], take(1)[0]); seg.append((cur, None, None, e))
            elif op == "C": v = take(6); e = (v[4], v[5]); cubic((v[0], v[1]), (v[2], v[3]), e)
            elif op == "Q":
                v = take(4); q, e = v[:2], (v[2], v[3])
                cubic(*[tuple(o[k] + (q[k]-o[k])*2/3 for k in (0, 1)) for o in (cur, e)], e)
            cur = e
    return out

def fill(cu, paths):
    fresh = len(cu.splines) != len(paths) or any(len(s.bezier_points) != len(p) for s, p in zip(cu.splines, paths))
    if fresh:
        cu.splines.clear()
        for p in paths:
            s = cu.splines.new("BEZIER"); s.bezier_points.add(len(p) - 1); s.use_cyclic_u = True
            for q in s.bezier_points: q.handle_left_type = q.handle_right_type = "FREE"
    for s, p in zip(cu.splines, paths):
        for k, q in enumerate(s.bezier_points):
            a, h1, _, e = p[k]; prev = p[k-1]; h0 = prev[2]
            q.co = (*a, 0)
            q.handle_right = (*(h1 or (a[0] + (e[0]-a[0])/3, a[1] + (e[1]-a[1])/3)), 0)
            q.handle_left = (*(h0 or (a[0] + (prev[0][0]-a[0])/3, a[1] + (prev[0][1]-a[1])/3)), 0)

def outline(paths, height, material, parent, bevel=.012, z=0):
    cu = bpy.data.curves.new("o", "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.resolution_u = 12
    cu.extrude = max(height - bevel, .001); cu.bevel_depth = bevel; cu.bevel_resolution = 2; cu.offset = -bevel
    fill(cu, paths); cu.materials.append(material); o = bpy.data.objects.new("o", cu); link(o, parent); o.location.z = z; return o

def d_of(svg): return "".join(re.findall(r' d="([^"]*)"', svg))
def link(o, parent):
    bpy.context.scene.collection.objects.link(o); o.parent = parent; return o
def empty(parent=None): return link(bpy.data.objects.new("e", None), parent)
def smooth_mesh(me, angle=35): me.shade_smooth(); me.set_sharp_from_angle(angle=radians(angle))

def block_mesh(w, h, d, bevel=.03, seg=3):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=(w, h, d), verts=bm.verts)
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, d*.45, w*.45, h*.45), segments=seg, profile=.5, affect="EDGES")
    me = bpy.data.meshes.new("b"); bm.to_mesh(me); bm.free(); smooth_mesh(me); return me
def block(w, h, d, material, parent, at=(0, 0, 0), bevel=.03):
    me = block_mesh(w, h, d, bevel); me.materials.append(material)
    o = link(bpy.data.objects.new("b", me), parent); o.location = at; return o
def puck_mesh(r, d, bevel, k=48):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=k, radius1=r, radius2=r, depth=d)
    rims = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
    bmesh.ops.bevel(bm, geom=rims, offset=bevel, segments=4, profile=.5, affect="EDGES")
    me = bpy.data.meshes.new("p"); bm.to_mesh(me); bm.free(); smooth_mesh(me); return me

# ---------------------------------------------------------------- moving through states, as the SVG did
from bisect import bisect_right
def between(states, t, dur, hold, shift=0):
    """(i, j, k): state i blends into j by k."""
    n = len(states); p = ((t/dur) * n - shift) % n; i = int(p); f = p - i
    return i, (i + 1) % n, B.smooth(max(0, (f - hold)/(1 - hold)))
def lerp(a, b, k): return a + (b - a)*k
def mix(P, Q, k): return [[tuple(None if a is None or b is None else (lerp(a[0], b[0], k), lerp(a[1], b[1], k)) for a, b in zip(s, r)) for s, r in zip(p, q)] for p, q in zip(P, Q)]

# ---------------------------------------------------------------- the fronts: each returns update(t)
_plain = B.font
def instance(w): return B.instantiateVariableFont(B.TTFont(B.FONT), {"wght": w})      # untouched, so weights can morph
def solid_font(w, _done={}):
    if w not in _done:
        from fontTools.ttLib.removeOverlaps import removeOverlaps
        f = _done[w] = _plain(w); names = {f.getBestCmap()[ord(c)] for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,"}
        removeOverlaps(f, sorted(names))
    return _done[w]
B.font = solid_font
def tile_text(svg, w, h, g, colour=None): return outline(parse(d_of(svg), w, h), .014, mat(colour, .4, .2, "t") if colour else INK(), g, .002)

def face_yb(w, h, ts, cs, g):
    pad, gap, k = w*.034, w*.02, min(w/1184, h/600); iw = w - 2*pad - gap; tracks = []
    S = [((0, 1, 0), (.50,)*3), ((.33, .34, .33), (.22, .78, .22)), ((.62, .19, .19), (.70, .30, .70)),
         ((.08, .22, .70), (.86, .14, .58)), ((.20, .60, .20), (.14, .20, .86)), ((.44, .12, .44), (.36, .50, .64))]
    for row in range(3):
        for col, draw in enumerate((B.letter_y, B.letter_b)):
            ds = []
            for hs, ss in S:
                gp = 0 if 0 in hs else gap; ih = h - 2*pad - 2*gp; y = pad + sum(hs[:row])*ih + row*gp; a = ss[row]*iw
                ds.append((parse(draw(pad, y, a, max(hs[row]*ih, .4), k) if col == 0 else draw(pad+a+gap, y, iw-a, max(hs[row]*ih, .4), k), w, h), hs[row]))
            tracks.append((outline(ds[0][0], .07, INK(), g, .016), ds))
    def update(t):
        i, j, k_ = between(S, t, T, .38)
        for o, ds in tracks:
            size = lerp(ds[i][1], ds[j][1], k_); o.hide_render = o.hide_viewport = size < .002
            if not o.hide_render: fill(o.data, mix(ds[i][0], ds[j][0], k_)); o.data.bevel_depth = b = min(.016, size*.12); o.data.offset = -b; o.data.extrude = .07 - b
    return update

def face_originals(w, h, ts, cs, g):
    n = 18; k = min(w - 40, h - ts - 56)/292; tile_text(B.text("18 Originals", 24, 22 + ts*.72, ts), w, h, g)
    hub = empty(g); hub.location = (0, -((h + ts + 18)/2 - h/2)/U, 0); me = block_mesh(1, 13*k/U, 1, .02); me.materials.append(INK()); bars = []
    for i in range(n):
        o = link(bpy.data.objects.new("bar", me), hub); o.rotation_euler.z = -radians(i*20); bars.append(o)
    ring = link(bpy.data.objects.new("hub", puck_mesh(19*k/U, .2, .04)), hub); ring.data.materials.append(mat(B.PAPER, .25, .7)); ring.location.z = .1
    def update(t):
        hub.rotation_euler.z = -2*pi*t/T; q = (t/(T/3)) % 1
        for i, o in enumerate(bars):
            l = k*(88 + 46*sin(2*pi*(q + 2*i/n)) + 10*sin(2*pi*(2*q + 3*i/n))); a = 26*k; high = .06 + .26*(l/k - 32)/112
            o.scale = ((l - a)/U, 1, high); r = (a + l)/2/U; e = o.rotation_euler.z; o.location = (r*cos(e), r*sin(e), high/2)
    return update

def face_kit(w, h, ts, cs, g):
    maps = ["###.###" "..#.#.." "###.###" "..#...#" "###.###", "#"*35, ".#.#.#." "#.#.#.#" ".#.#.#." "#.#.#.#" ".#.#.#.",
            "#.#.###" "#.#..#." "#.#..#." "#.#..#." "###.###", "..###.." ".#...#." "#..#..#" ".#...#." "..###.."]
    tile_text(B.text("35 Components", 24, 22 + ts*.72, ts), w, h, g); top = 22 + ts + 26
    gx = (w - 48)/6.88; gy = min((h - top - 24)/4.88, gx*1.04); R = min(gx, gy)*.44; y0 = h - 24 - R - 4*gy; dots = []
    me = puck_mesh(R/U, 1, .035); me.materials.append(INK())
    for r in range(5):
        for c in range(7):
            o = link(bpy.data.objects.new("dot", me), g); dots.append((o, c + r, [m[r*7+c] == "#" for m in maps]))
            o.location = ((24 + R + c*(w-48-2*R)/6 - w/2)/U, (h/2 - y0 - r*gy)/U, 0)
    def update(t):
        for o, s, on in dots:
            i, j, k = between(maps, t, T, .5, s*.028); v = lerp(1. if on[i] else .2, 1. if on[j] else .2, k)
            o.scale = (v, v, .03 + .19*v); o.location.z = o.scale.z/2 - .01
    return update

def glyph(wt, size, w, h, base):
    """The letter a at one weight: its outline, its points and its curve handles."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    f = instance(wt); gs = f.getGlyphSet(); gl = gs["a"]; pen = DecomposingRecordingPen(gs); gl.draw(pen)
    s = size/f["head"].unitsPerEm; ox = w/2 - gl.width*s/2; P = lambda p: (ox + p[0]*s, base - p[1]*s); d, on, hand, cur = "", [], [], None
    for op, a in pen.value:
        pts = [P(p) for p in a if p]
        if op in ("moveTo", "lineTo"): cur = pts[0]; d += f"{'M' if op == 'moveTo' else 'L'}{cur[0]:.3f} {cur[1]:.3f}"; on.append(cur)
        elif op == "qCurveTo":
            ctrl, end = pts[:-1], pts[-1]
            for i, c in enumerate(ctrl):
                e = end if i == len(ctrl)-1 else ((c[0]+ctrl[i+1][0])/2, (c[1]+ctrl[i+1][1])/2)
                d += f"Q{c[0]:.3f} {c[1]:.3f} {e[0]:.3f} {e[1]:.3f}"; hand += [(cur, c), (c, e)]; cur = e
            on.append(end)
        else: d += "Z"
    L_ = lambda p: ((p[0]-w/2)/U, (h/2-p[1])/U)
    return parse(d, w, h), [L_(p) for p in on], [(L_(a), L_(b)) for a, b in hand]

def face_design(w, h, ts, cs, g):
    rows = ["Outcraft", "Design"] if ts > 60 else ["Outcraft Design"]; foot = h - 24 - ts*.06; base = foot - ts*len(rows) - 14
    size = min((base - 22)/.56, w*1.25)
    gl = [glyph(v, size, w, h, base) for v in (900, 100, 500, 200)]; letter = outline(gl[0][0], .17, INK(), g, .02); white = mat(B.PAPER, .25, .6)
    knob = block_mesh(.085, .085, .085, .012); knob.materials.append(white); knobs = [link(bpy.data.objects.new("k", knob), g) for _ in gl[0][1]]
    wire = bpy.data.curves.new("w", "CURVE"); wire.dimensions = "3D"; wire.bevel_depth = .009; wire.bevel_resolution = 2; wire.materials.append(white); link(bpy.data.objects.new("w", wire), g)
    for _ in gl[0][2]: s = wire.splines.new("POLY"); s.points.add(1)
    for i, r in enumerate(rows): tile_text(B.text(r, 22, foot - (len(rows)-1-i)*ts, ts), w, h, g)
    def update(t):
        i, j, k = between(gl, t, T, .34); a, b = gl[i], gl[j]; fill(letter.data, mix(a[0], b[0], k)); m = lambda p, q: (lerp(p[0], q[0], k), lerp(p[1], q[1], k))
        for o, p, q in zip(knobs, a[1], b[1]): o.location = (*m(p, q), .2)
        for s, p, q in zip(wire.splines, a[2], b[2]):
            for pt, u, v in zip(s.points, p, q): pt.co = (*m(u, v), .2, 1)
    return update

def face_muscle(w, h, ts, cs, g):
    n, dur = 21, T/2; rows = ["Muscle Recovery", "Engine"] if ts > 60 else ["Muscle Recovery Engine"]
    caps = ["How muscles recover,", "simulated. In research."] if ts > 60 else ["How muscles recover, simulated. In research."]
    top, bot = 22 + ts*len(rows) + 12, h - 28 - cs*1.1*len(caps); cy = (top+bot)/2; amp = (bot-top)/2 - 6
    for i, r in enumerate(rows): tile_text(B.text(r, 23, 22 + ts*.72 + i*ts, ts), w, h, g)
    for i, r in enumerate(caps): tile_text(B.text(r, 24, h - 26 - (len(caps)-1-i)*cs*1.1, cs, w=500, track=-.02), w, h, g)
    cu = bpy.data.curves.new("m", "CURVE"); cu.dimensions = "3D"; cu.bevel_resolution = 3; cu.use_fill_caps = True; [cu.materials.append(mat(c, .3, .6, "fibre")) for c in (B.RED, "#c8102e", "#ff6a3d")]
    o = link(bpy.data.objects.new("m", cu), g); K = 40
    for i in range(n): s = cu.splines.new("POLY"); s.points.add(K); s.material_index = (0, 1, 0, 2, 1)[i % 5]
    def update(t):
        f = (t/dur) % 1; q = smooth(f/.22)*(1 - smooth((f-.34)/.56)); cu.bevel_depth = amp*(.030 + .012*q)/U; x0, x1 = w*(.10 + .10*q), w*(.90 - .10*q)
        for i, s in enumerate(cu.splines):
            a = pi*(i + .5)/n; twist = .5*sin(2*pi*f)
            for j, p in enumerate(s.points):
                x = 2 + (w - 4)*j/K; v = max(0, min(1, (x - x0)/(x1 - x0))); belly = sin(pi*v)**1.6
                r = amp*(.12 + (.34 + .50*q)*belly); b = a + twist*(v - .5)*belly
                p.co = ((x - w/2)/U, (h/2 - cy + r*cos(b))/U, max(.0, r*.62*sin(b))/U + .01, 1)
    return update

def face_ui(w, h, ts, cs, g):
    cx, cy, S = w/2, (ts + h - cs)/2 + 2, min(w*.36, h*.33); s = S/U; layers = []
    page = empty(g); page.location = (0, (h/2 - cy)/U, 0)
    def add(o, z, d): layers.append((o, z, d)); return o
    def box(x, y, a, b, z, colour, d=.035, r=.012): return add(block(a*s, b*s, d, mat(colour) if colour != B.INK else INK(), page, ((x + a/2)*s, -(y + b/2)*s, 0), r), z, d)
    def disc(x, y, r, z, colour, d=.06): o = link(bpy.data.objects.new("d", puck_mesh(r*s, d, .015)), page); o.data.materials.append(mat(colour)); o.location = (x*s, -y*s, 0); return add(o, z, d)
    def pill(x, y, a, b, z, colour, d=.05):
        r, K = b/2, B.K; P = lambda *v: " ".join(f"{q*1000:.3f}" for q in v)
        d_ = (f"M{P(x+r, y)}L{P(x+a-r, y)}C{P(x+a-r+r*K, y, x+a, y+r-r*K, x+a, y+r)}C{P(x+a, y+r+r*K, x+a-r+r*K, y+b, x+a-r, y+b)}L{P(x+r, y+b)}"
              f"C{P(x+r-r*K, y+b, x, y+r+r*K, x, y+r)}C{P(x, y+r-r*K, x+r-r*K, y, x+r, y)}Z")
        paths = [[tuple(None if p is None else (p[0]*U/1000*s, p[1]*U/1000*s) for p in sg) for sg in path] for path in parse(d_, 0, 0)]
        return add(outline(paths, d, mat(colour) if colour != B.INK else INK(), page, .01), z, 0)
    box(-1.12, -.92, 2.24, 1.84, 0, B.PAPER, .05)
    for x, a in ((-1.02, .34), (.46, .16), (.68, .16), (.90, .12)): box(x, -.83, a, .045, .18, B.INK, .02, .005)
    box(-1.02, -.70, 2.04, .82, .75, B.RED)
    for x, y, a in ((-.92, -.58, 1.16), (-.92, -.40, .82)): box(x, y, a, .12, 1.25, B.PAPER)
    pill(-.92, -.14, .46, .16, 1.35, B.INK); disc(.62, -.29, .27, 1.8, B.YELLOW, .09)
    for x, c in ((-1.02, B.YELLOW), (-.32, B.PINK), (.38, B.GREEN)): box(x, .20, .64, .62, .95, c)
    pill(-.92, .30, .30, .15, 1.3, B.INK); disc(-.695, .375, .055, 1.5, B.PAPER, .10)
    for y, a in ((.60, .42), (.69, .28)): box(-.92, y, a, .045, 1.2, B.INK, .025, .005)
    box(-.22, .50, .44, .03, 1.25, B.INK, .02, .004); disc(.06, .515, .06, 1.4, B.RED, .06)
    for i, b in enumerate((.18, .30, .24, .40)): box(.48 + i*.115, .74 - b, .08, b, 1.2, B.INK, .04, .006)
    tile_text(B.text("Outcraft UI", 23, 22 + ts*.74, ts), w, h, g, B.PAPER); tile_text(B.text("Interfaces worth stopping for.", 25, h - 26, cs, w=500, track=-.02), w, h, g, B.PAPER)
    def update(t):
        o_ = ramp(t, 2.6, 4.5)*(1 - ramp(t, 5.1, 6.8)); page.rotation_euler.z = .20*o_
        for o, z, d in layers: o.location.z = .04 + z*.05 + d/2 + z*1.05*o_*s/2.2 + ({.18: .034, 1.25: .018}[z]*(1 - smooth(o_*4)) if d == .02 else 0)      # thin lines sit just proud of what they lie on
    return update

FACES = {"yb": face_yb, "originals": face_originals, "ui": face_ui, "muscle": face_muscle, "design": face_design, "kit": face_kit}

# ---------------------------------------------------------------- cutting meshes
def evaluated(objs, frame):
    """The objects as one bmesh per material, in the coordinates of `frame`."""
    dg = bpy.context.evaluated_depsgraph_get(); inv = frame.matrix_world.inverted(); out = {}
    for o in objs:
        if o.type == "EMPTY" or o.hide_render: continue
        e = o.evaluated_get(dg); me = e.to_mesh(); me.transform(inv @ o.matrix_world); slots = [x.material for x in o.material_slots]
        for i in sorted({f.material_index for f in me.polygons}):
            part = bmesh.new(); part.from_mesh(me); bmesh.ops.delete(part, geom=[f for f in part.faces if f.material_index != i], context="FACES"); tmp = bpy.data.meshes.new("t"); part.to_mesh(tmp); part.free()
            m = slots[i]
            if m not in out: out[m] = bmesh.new()
            out[m].from_mesh(tmp); bpy.data.meshes.remove(tmp)
        e.to_mesh_clear()
    for bm in out.values(): bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    return out
def tree(o): return [o] + [x for c in o.children for x in tree(c)]
def cut(bm, poly):
    """Keep what is inside a convex outline and close the cuts."""
    bm = bm.copy(); n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i+1) % n]; no = Vector((b[1]-a[1], a[0]-b[0], 0)).normalized()
        g = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6, plane_co=(*a, 0), plane_no=no, clear_outer=True)
        edges = [e for e in g["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if edges: bmesh.ops.triangle_fill(bm, edges=edges, normal=no, use_beauty=True)
        if not bm.faces: break
    return bm
def rect(hw, hh): return [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]

# ---------------------------------------------------------------- build
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
TILES = {}; HOLD = B.GUT
pad = 46; big = min(W/1184, H/900)*1.12; iw, ih = W - 2*pad - 44, H - 2*pad
def poster_paths(split): return [parse(B.letter_y(pad, pad, split*iw, ih, big), W, H), parse(B.letter_b(pad + split*iw + 44, pad, (1-split)*iw, ih, big), W, H)]
SPLITS = [(0, .30), (POSTER[0] - .1, .30), (POSTER[1] + .1, .5), (T, .5)]
def split_at(t):
    for (a, x), (b, y) in zip(SPLITS, SPLITS[1:]):
        if a <= t <= b: return lerp(x, y, ramp(t, a, b))
lay = empty()       # the poster lies here, whole, and is cut into the backs
poster = [outline(p, .07, INK(), lay, .016) for p in poster_paths(.5)]
for name, (front, back, axis, delay, lift) in ({} if A.solo else B.CAST).items():
    x, y, w, h = L["at"][name]; fw, fh = w - 2*B.GUT, h - 2*B.GUT; root = empty(); body = empty(root)
    top = block(fw/U, fh/U, TH/2, mat(front), body, (0, 0, TH/4)); low = block(fw/U, fh/U, TH/2, mat(back), body, (0, 0, -TH/4))
    g = empty(body); g.location.z = TH/2; update = FACES[name](fw, fh, L["ts"][name], L["cs"], g)
    rear = empty(body); rear.matrix_local = Matrix.Rotation(pi, 4, axis.upper()) @ Matrix.Translation((0, 0, TH/2))
    me = bpy.data.meshes.new("rear"); me.materials.append(INK()); ro = link(bpy.data.objects.new("rear", me), rear)
    TILES[name] = dict(root=root, body=body, g=g, rear=ro, update=update, axis=axis.upper(), delay=delay, lift=lift/U, back=back, slabs=(top, low),
                       at=Vector(((x + w/2 - W/2)/U, (H/2 - y - h/2)/U, 0)), hw=fw/2/U, hh=fh/2/U)

def lay_poster(t):
    for o, p in zip(poster, poster_paths(split_at(t))): fill(o.data, p); o.hide_render = False
    bpy.context.view_layer.update(); src = evaluated(poster, lay)[INK()]
    for q in TILES.values():
        c = src.copy(); bmesh.ops.translate(c, vec=-q["at"], verts=c.verts); r = cut(c, rect(q["hw"] - .002, q["hh"] - .002)); c.free()
        r.to_mesh(q["rear"].data); r.free(); smooth_mesh(q["rear"].data)
    src.free()
    for o in poster: o.hide_render = True

def pose(q, t):
    """Where a tile is: a rigid transform."""
    u = up(t); a = tumble(t, q["delay"]) + unflip(t, q["delay"]); reach = q["hw"] if q["axis"] == "Y" else q["hh"]
    # flat tiles sink as they turn, so their near edge never leaves the picture
    z = TH/2 + u*(.55 + q["lift"]*1.15 + .30*sin(2*pi*(t - 3)/5 + q["delay"]*4)) + abs(sin(a))*reach*(.55 if t < DOWN[1] else -1)
    return Matrix.Translation(q["at"] + Vector((0, 0, z))) @ Matrix.Rotation(a, 4, q["axis"])

# ---------------------------------------------------------------- camera: orbit, and always frame the whole scene
D = 34.0; cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); link(cam, None); sc.camera = cam
cam.data.sensor_width = 36; cam.data.sensor_fit = "HORIZONTAL"; LENS = 36*D/(W/U); cam.data.clip_end = 200; aspect = H/W
def orbit(t):
    u = up(t); return Matrix.Rotation(radians(L["yaw"] + 34*ramp(t, 3.2, 10.9))*u**1.4, 4, "Z") @ Matrix.Rotation(radians(L["pitch"]*.93)*u, 4, "X")
def view(t): R = orbit(t); return Matrix.Translation(Vector((0, 0, TH)) + R @ Vector((0, 0, D))) @ R
def points(t):
    for q in TILES.values():
        M = pose(q, t)
        yield from (M @ Vector((i*q["hw"], j*q["hh"], k*TH/2)) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1))
FRAME = []
def frame_camera():
    raw = []; step = .05
    for i in range(int(T/step) + 1):
        t = i*step; V = view(t).inverted(); xs, ys = [], []
        for p in points(t): v = V @ p; f = LENS/36/-v.z; xs.append(v.x*f); ys.append(v.y*f)
        k = min(1, .985/(max(xs) - min(xs)), .985*aspect/(max(ys) - min(ys))); raw.append((k, (max(xs)+min(xs))/2, (max(ys)+min(ys))/2))
    still = lambda t: up(t) < 1e-4
    raw = [(1, 0, 0) if still(i*step) else r for i, r in enumerate(raw)]; n = len(raw); at = lambda i: raw[max(0, min(n-1, i))]
    low = [min(at(j)[0] for j in range(i-10, i+11)) for i in range(n)]; w = [exp(-(j/7)**2) for j in range(-17, 18)]; tot = sum(w)
    for i in range(n):
        # the zoom looks ahead, so tiles never leave the picture
        k = sum(q*low[max(0, min(n-1, i+j))] for q, j in zip(w, range(-17, 18)))/tot; cx, cy = (sum(q*at(i+j)[m] for q, j in zip(w, range(-17, 18)))/tot for m in (1, 2))
        FRAME.append((k, cx, cy))
def aim(t):
    i = min(len(FRAME) - 2, int(t/.05)); f = t/.05 - i; k, cx, cy = (lerp(a, b, f) for a, b in zip(FRAME[i], FRAME[i+1]))
    if t < .1 or DOWN[1] + 1.4 < t: k, cx, cy = 1, 0, 0
    cam.matrix_world = view(t); cam.data.lens = LENS*k; cam.data.shift_x = cx*k; cam.data.shift_y = cy*k

# ---------------------------------------------------------------- light
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True; nt = world.node_tree; bg = nt.nodes["Background"]
bg.inputs["Color"].default_value = (1, 1, 1, 1); bg.inputs["Strength"].default_value = .80
lp = nt.nodes.new("ShaderNodeLightPath"); dim = nt.nodes.new("ShaderNodeMapRange"); dim.inputs["To Min"].default_value = .80; dim.inputs["To Max"].default_value = .10    # what gloss sees is a dark studio
nt.links.new(lp.outputs["Is Glossy Ray"], dim.inputs["Value"]); nt.links.new(dim.outputs["Result"], bg.inputs["Strength"])
def area(at, size, power, target=(0, 0, 0), sy=None):
    d = bpy.data.lights.new("a", "AREA"); d.energy = power; d.size = size; o = link(bpy.data.objects.new("a", d), None); o.location = at
    if sy: d.shape = "RECTANGLE"; d.size_y = sy
    o.rotation_euler = (Vector(target) - Vector(at)).to_track_quat("-Z", "Y").to_euler(); return o
area((-14, 13, 14), 8, 2300); area((13, 9, 5), 2.2, 500, sy=12); area((-14, -4, 4), 2, 260, sy=12)
me = bpy.data.meshes.new("floor"); me.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)]); floor = link(bpy.data.objects.new("floor", me), None); floor.is_shadow_catcher = True
def depth(t): return -7*ramp(t, FLIP[0] - .25, FLIP[0] + .55)*(1 - ramp(t, TURNED - .6, TURNED + .3))      # the floor makes room for the turning tiles

# ---------------------------------------------------------------- one project on its own
def glass():
    m = bpy.data.materials.new("glass"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]; out = nt.nodes["Material Output"]
    b.inputs["Base Color"].default_value = (.93, 1, .97, 1); b.inputs["Roughness"].default_value = .03; b.inputs["Transmission Weight"].default_value = 1; b.inputs["IOR"].default_value = 1.42
    see = nt.nodes.new("ShaderNodeBsdfTransparent"); see.inputs["Color"].default_value = (.62, .84, .76, 1); lp = nt.nodes.new("ShaderNodeLightPath"); mx = nt.nodes.new("ShaderNodeMixShader")      # light passes through, so its shadow is tinted, not black
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0]); nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(see.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"]); return m

def merged(paths):
    """One outline without overlaps. The font draws its a from overlapping pieces, and glass shows every hidden wall."""
    import pathops
    from fontTools.pens.recordingPen import RecordingPen
    k = 1000; P = pathops.Path(); pen = P.getPen(); v = lambda q: (q[0]*k, q[1]*k); u = lambda q: (q[0]/k, q[1]/k)
    for p in paths:
        pen.moveTo(v(p[0][0]))
        for a, h, g, e in p: pen.lineTo(v(e)) if h is None else pen.curveTo(v(h), v(g), v(e))
        pen.closePath()
    P.simplify(fix_winding=True); rec = RecordingPen(); P.draw(rec); out, cur, start = [], None, None
    for op, a in rec.value:
        if op == "moveTo": cur = start = a[0]; out.append([])
        elif op == "lineTo": out[-1].append((cur, None, None, a[0])); cur = a[0]
        elif op == "curveTo": out[-1].append((cur, *a)); cur = a[2]
        elif op == "qCurveTo":
            for i, c in enumerate(a[:-1]):
                e = a[-1] if i == len(a) - 2 else ((c[0]+a[i+1][0])/2, (c[1]+a[i+1][1])/2); w = lambda q: (q[0] + (c[0]-q[0])*2/3, q[1] + (c[1]-q[1])*2/3)
                out[-1].append((cur, w(cur), w(e), e)); cur = e
        elif op == "closePath" and hypot(cur[0]-start[0], cur[1]-start[1]) > .5: out[-1].append((cur, None, None, start))
    return [[tuple(None if q is None else u(q) for q in sg) for sg in p if hypot(sg[0][0]-sg[3][0], sg[0][1]-sg[3][1]) > .5] for p in out if len(p) > 1]

def solid_letter(me, paths, height, round_=.05, steps=4):
    """A sealed slab from outlines: rings of the same points, joined up the side, and caps that use only those points."""
    from mathutils.geometry import tessellate_polygon
    loops = []
    for p in paths:
        pts = []
        for a, h, g, e in p:
            m = 1 if h is None else 14
            for j in range(m): q = j/m; pts.append(a if h is None else tuple((1-q)**3*a[d] + 3*(1-q)**2*q*h[d] + 3*(1-q)*q*q*g[d] + q**3*e[d] for d in (0, 1)))
        pts = [q for q, before in zip(pts, pts[-1:] + pts[:-1]) if hypot(q[0]-before[0], q[1]-before[1]) > .004]
        if len(pts) > 2: loops.append(pts)
    area = lambda l: sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(l, l[1:] + l[:1]))
    if area(max(loops, key=lambda l: abs(area(l)))) < 0: loops = [l[::-1] for l in loops]      # outside runs counter-clockwise, holes clockwise
    inward = []
    for l in loops:
        for a, b, c in zip(l[-1:] + l[:-1], l, l[1:] + l[:1]):
            u, v = Vector((b[0]-a[0], b[1]-a[1])).normalized(), Vector((c[0]-b[0], c[1]-b[1])).normalized(); m = Vector((-u.y - v.y, u.x + v.x)); m = m.normalized() if m.length > 1e-4 else Vector((-u.y, u.x))
            inward.append(m/max(.55, m.dot(Vector((-u.y, u.x)))))
    flat = [q for l in loops for q in l]; n = len(flat); quarter = [(round_*(1 - sin(pi/2*j/steps)), round_*(1 - cos(pi/2*j/steps))) for j in range(steps + 1)]      # how far in, how far up
    rings = [(d, z) for d, z in quarter] + [(d, height - z) for d, z in quarter[::-1]]
    verts = [(q[0] + m.x*d, q[1] + m.y*d, z) for d, z in rings for q, m in zip(flat, inward)]; faces = []
    for k in range(len(rings) - 1):
        o = 0
        for l in loops:
            for j in range(len(l)): a, b = o + j, o + (j + 1) % len(l); faces.append((k*n + a, k*n + b, (k+1)*n + b, (k+1)*n + a))
            o += len(l)
    top = (len(rings) - 1)*n
    for a, b, c in tessellate_polygon([[Vector((*q, 0)) for q in l] for l in loops]):
        if (flat[b][0]-flat[a][0])*(flat[c][1]-flat[a][1]) - (flat[c][0]-flat[a][0])*(flat[b][1]-flat[a][1]) < 0: b, c = c, b
        faces += [(top + a, top + b, top + c), (a, c, b)]
    me.clear_geometry(); me.from_pydata(verts, [], faces); smooth_mesh(me, 40)

def solo_design():
    g = empty(); gl = [glyph(v, 760, W, H, 505) for v in (900, 100, 500, 200)]; letter = link(bpy.data.objects.new("letter", bpy.data.meshes.new("letter")), g); letter.data.materials.append(glass()); letter.location.z = .5
    white, ink = mat(B.PAPER), INK(); knob = block_mesh(.14, .14, .14, .018); knob.materials.append(white); tip = puck_mesh(.045, .10, .015); tip.materials.append(ink)
    knobs = [link(bpy.data.objects.new("k", knob), g) for _ in gl[0][1]]; tips = [link(bpy.data.objects.new("t", tip), g) for _ in gl[0][2]]
    wire = bpy.data.curves.new("w", "CURVE"); wire.dimensions = "3D"; wire.bevel_depth = .018; wire.bevel_resolution = 3; wire.materials.append(white); link(bpy.data.objects.new("w", wire), g)
    for _ in gl[0][2]: q = wire.splines.new("POLY"); q.points.add(1)
    under = [link(bpy.data.objects.new("u", puck_mesh(r, .12, .03, 96)), g) for r in (1.15, .62, .8)]
    for o, c in zip(under, (B.YELLOW, B.RED, B.BLUE)): o.data.materials.append(mat(c))
    def update(t):
        i, j, k = between(gl, t, T, .2); a, b = gl[i], gl[j]; solid_letter(letter.data, merged(mix(a[0], b[0], k)), 1.1); m = lambda p, q: (lerp(p[0], q[0], k), lerp(p[1], q[1], k)); z = 1.78
        for o, p, q in zip(knobs, a[1], b[1]): o.location = (*m(p, q), z)
        for q, o, p, e in zip(wire.splines, tips, a[2], b[2]):
            for pt, u, v in zip(q.points, p, e): pt.co = (*m(u, v), z, 1)
            o.location = (*m(p[1], e[1]), z)
        for o, r, f, s0 in zip(under, (1.25, 1.75, 1.9), (0, 2.2, 4.4), (1, -1, 1)): x = s0*2*pi*t/T + f; o.location = (r*1.25*cos(x), r*sin(x) - .1, .06 + .13*under.index(o))
    return update, B.GREEN, 31, 12, 4.1
def solo_muscle():
    n, K, R_ = 61, 96, 1.55; cu = bpy.data.curves.new("m", "CURVE"); cu.dimensions = "3D"; cu.bevel_resolution = 5; cu.use_fill_caps = True; [cu.materials.append(mat(c, name="fibre")) for c in (B.RED, "#c8102e", "#ff6a3d")]
    link(bpy.data.objects.new("m", cu), None); L_ = 15.0
    for i in range(n): q = cu.splines.new("NURBS"); q.points.add(K); q.use_endpoint_u = True; q.material_index = (0, 1, 2, 0, 2, 1, 0)[i*i % 7]
    def update(t):
        f = (t/(T/2)) % 1; c = smooth(f/.30)*(1 - smooth((f - .42)/.58)); cu.bevel_depth = .118 + .045*c
        for i, q in enumerate(cu.splines):
            r0 = ((i + .5)/n)**.5; a0 = i*2.39996
            for j, p in enumerate(q.points):
                x = L_*(j/K - .5); belly = exp(-(x/(3.1 - .75*c))**2); r = R_*r0*(.36 + (.40 + .34*c)*belly); a = a0 + 2*pi*t/T + (.55 + .5*c)*x*.22
                p.co = (x, r*cos(a), 1.95 + r*sin(a), 1)
    return update, B.PINK, 50, 9, 4.9
if A.solo:
    solo, ground, tip_, swing, wide = {"design": solo_design, "muscle": solo_muscle}[A.solo]()
    for o in poster: o.hide_render = True
    floor.is_shadow_catcher = False; floor.data.materials.append(mat(ground, .7, 0, "floor")); cam.data.lens = 36*D/(wide*2)

# ---------------------------------------------------------------- render
sc.render.engine = "CYCLES"; pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "METAL"; pr.get_devices()
for d in pr.devices: d.use = d.type == "METAL"
cy = sc.cycles; cy.device = "GPU"; cy.samples = A.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .02; cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_use_gpu = True
cy.max_bounces = 5; cy.diffuse_bounces = 2; cy.glossy_bounces = 3; cy.caustics_reflective = cy.caustics_refractive = False; cy.seed = 7
sc.render.use_persistent_data = True; sc.render.film_transparent = True; sc.view_settings.view_transform = "Khronos PBR Neutral"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"; sc.render.resolution_x = A.width; sc.render.resolution_y = round(A.width*H/W); sc.render.resolution_percentage = 100

aov = bpy.context.view_layer.aovs.add(); aov.name = "solid"; aov.type = "VALUE"
g = bpy.data.node_groups.new("comp", "CompositorNodeTree"); sc.compositing_node_group = g; g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = g.nodes.new("CompositorNodeRLayers"); go = g.nodes.new("NodeGroupOutput"); fo = g.nodes.new("CompositorNodeOutputFile"); g.links.new(rl.outputs["Image"], go.inputs[0])
fo.format.media_type = "IMAGE"; fo.format.file_format = "PNG"; fo.format.color_mode = "BW"; fo.format.color_depth = "8"; fo.save_as_render = False
fo.file_output_items.new("FLOAT", "solid"); g.links.new(rl.outputs["solid"], fo.inputs["solid"]); fo.directory = str(Path(A.out)/"solid")

def set_time(t):
    if A.solo:
        solo(t); a = 2*pi*t/T; R = Matrix.Rotation(radians(-8 + swing*sin(a)), 4, "Z") @ Matrix.Rotation(radians(tip_ + 3*cos(a)), 4, "X")
        cam.matrix_world = Matrix.Translation(Vector((0, 0, 1.2)) + R @ Vector((0, 0, D))) @ R; return
    for q in TILES.values(): q["root"].matrix_world = pose(q, t); q["update"](t)
    if TUMBLE[0] - .1 < t < TURNED: lay_poster(t)
    floor.location.z = depth(t); aim(t)

def check(fps=60):
    """No jumps, nothing off the canvas, nothing under the floor, and the end meets the start."""
    prev = None; worst = (0, 0); out = (0, 0); low = (9, 0); jerk = (0, 0); before = None
    for i in range(round(T*fps) + 1):
        t = i/fps; aim(t); V = cam.matrix_world.inverted(); now = []
        for p in points(t):
            v = V @ p; f = cam.data.lens/36/-v.z; now.append(((v.x*f - cam.data.shift_x)*W, (v.y*f - cam.data.shift_y)*W)); low = min(low, (p.z - depth(t), t))
        out = max(out, (max(max(abs(x) - W/2, abs(y) - H/2) for x, y in now), t))
        if prev:
            d = [(a[0]-b[0], a[1]-b[1]) for a, b in zip(now, prev)]; worst = max(worst, (max(hypot(*v) for v in d), t))
            if before: jerk = max(jerk, (max(hypot(a[0]-b[0], a[1]-b[1]) for a, b in zip(d, before)), t))
            before = d
        else: first = now
        prev = now
    gap = max(min(hypot(a[0]-b[0], a[1]-b[1]) for b in first) for a in now)
    print("CHECK px per 1/60 s: biggest step %.1f at %.2f, biggest change of step %.1f at %.2f | off canvas %.1f px at %.2f | floor clearance %.3f at %.2f | loop gap %.3f px" % (*worst, *jerk, *out, *low, gap))

import time
if not A.solo: lay_poster(TUMBLE[0]); frame_camera()      # before they tumble, the backs only show from the side
if A.check and A.solo == "design":      # the glass must be sealed in every frame, or its refraction flickers
    bad = []; letter = bpy.data.objects["letter"]
    for i in range(round(T*A.fps)):
        set_time(i/A.fps); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); e = letter.evaluated_get(dg); bm = bmesh.new(); bm.from_mesh(e.to_mesh()); bm.edges.ensure_lookup_table()
        bad.append((sum(len(x.link_faces) != 2 for x in bm.edges), round(bm.calc_volume(), 2))); bm.free(); e.to_mesh_clear()
    print("CHECK frames with open edges", sum(b[0] > 0 for b in bad), "worst", max(b[0] for b in bad), "volume", min(b[1] for b in bad), max(b[1] for b in bad), "biggest step", round(max(abs(p[1] - q[1]) for p, q in zip(bad, bad[1:] + bad[:1])), 2)); sys.exit()
if A.check: check(); sys.exit()
Path(A.out).mkdir(parents=True, exist_ok=True); t00 = time.time()
times = [float(v) for v in A.at.split(",")] if A.at else [i/A.fps for i in range(round(A.t0*A.fps), round(A.t1*A.fps))]
for t in times:
    name = f"{round(t*1000):05d}"
    if not A.at and (Path(A.out)/"solid"/f"{name}_solid.png").exists() and (Path(A.out)/f"{name}.png").exists(): continue      # carry on where a stopped render left off
    set_time(t); sc.render.filepath = str(Path(A.out)/f"{name}.png"); fo.file_name = name + "_"; s = time.time(); bpy.ops.render.render(write_still=True); print(f"FRAME {t:.3f} {time.time()-s:.1f}s", flush=True)
print("DONE", len(times), f"{time.time()-t00:.0f}s")
