"""Measures the light on every surface from scene.py's rendered frames, for draw.py.

  uv run --with fonttools --with brotli --with numpy --with skia-pathops --with pillow src/light.py <frames> [--tall] [--from 0 --to 18]
"""
import argparse, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import build as B, draw as D

ap = argparse.ArgumentParser(); ap.add_argument("frames"); ap.add_argument("--tall", action="store_true"); ap.add_argument("--from", dest="t0", type=float, default=0); ap.add_argument("--to", dest="t1", type=float, default=D.T); A = ap.parse_args()
# The rendered frames turn on the older, plainer curve, so the measuring has to follow that one and not the drawing's.
D.FPS = 30; D.turn = lambda p: min(1, max(0, p))**2*(3 - 2*min(1, max(0, p))); sc = D.Scene(B.TALL if A.tall else B.WIDE, A.t0, A.t1, paced=False); files = sorted(Path(A.frames).glob("*.png")); stamps = np.array([int(f.stem) for f in files])
K = len(sc.times); got = {}
def put(key, i, c): got.setdefault(key, np.full((K, len(c)), np.nan))[i] = c
def flat(p, side, name, i, t):
    ops = p.ops; pts = sc.place(name, side, p.pts(t), i); out, j, cur = [], 0, []
    for o in ops:
        if o == "M": cur = [pts[j]]; j += 1
        elif o == "L": cur.append(pts[j]); j += 1
        elif o == "C": a = cur[-1]; cur += [(1-u)**3*a + 3*(1-u)**2*u*pts[j] + 3*(1-u)*u*u*pts[j+1] + u**3*pts[j+2] for u in (.25, .5, .75, 1)]; j += 3
        else: out.append(cur)
    return out
for i, t in enumerate(sc.times):
    f = files[np.abs(stamps - (t % D.T)*1000).argmin()]; im = np.asarray(Image.open(f).convert("RGBA").resize((sc.W, sc.H), Image.BILINEAR)).astype(float); ids = Image.new("L", (sc.W, sc.H), 0); dr = ImageDraw.Draw(ids); keys = [None]
    before = sc.order(i); left = list(sc.tiles); seq = []
    while left: n = next((x for x in left if not (before[x] & set(left))), left[0]); left.remove(n); seq.append(n)
    for n in seq:
        for k, (see, col, P) in sc.body(n, i).items():
            if see: keys.append(f"{n}.{k}"); dr.polygon([tuple(p) for p in sc.project(P, i)], fill=len(keys) - 1, outline=0)
        side = 1 if sc.lean(n, t) > 0 else -1; ink = [p for p in sc.parts(n, side, t) if p.colour == "ink" and p.kind == "fill" and p.op is None]
        for p in sc.parts(n, side, t):
            if p.kind != "discs" or p.op is not None: continue
            c, r = p.discs(t); z = np.broadcast_to(np.asarray(p.z1(t), float), (len(c),))
            for (x, y), rr, zz in zip(c, r, z):
                a = np.linspace(0, 6.28, 12); rim = np.column_stack((x + rr*1.1*np.cos(a), y + rr*1.1*np.sin(a), np.full(12, zz))); foot = rim*(1, 1, 0)
                for ring in (rim, foot): dr.polygon([tuple(q) for q in sc.place(n, side, ring, i)], fill=0)
        rest = [p for p in sc.parts(n, side, t) if p not in ink and p.kind in ("fill", "wall") and p.op is None and p.kind == "fill"]
        for p in rest:
            for c in flat(p, side, n, i, t): dr.polygon([tuple(v) for v in c], fill=0)
        keys.append(f"{n}.ink{side}")
        for p in ink:
            cs = flat(p, side, n, i, t); area = lambda c: sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(c, c[1:] + c[:1])); main = np.sign(max((area(c) for c in cs), key=abs, default=1))
            for c in cs: dr.polygon([tuple(v) for v in c], fill=len(keys) - 1 if np.sign(area(c)) == main else 0, outline=0)
    I = np.asarray(ids)
    for k in range(1, len(keys)):
        n, piece = keys[k].split("."); y, x = np.nonzero(I == k)
        if len(x) < 60: continue
        c = im[y, x, :3]; ok = im[y, x, 3] > 250; med = np.median(c[ok], 0) if ok.any() else None
        if med is None: continue
        if piece in ("top", "under"):      # what lies on it is not it
            base = np.array([int(sc.tiles[n]["front" if piece == "top" else "back"][j:j+2], 16) for j in (1, 3, 5)], float); q = c/np.maximum(c.max(1), 1)[:, None]; ok &= (np.abs(q - base/base.max()).max(1) < .28) & (c.max(1) > 70)
            if ok.sum() < 60: continue
            med = np.median(c[ok], 0)
        if piece in ("top", "under") or piece[:3] == "ink":      # how the light falls away across it: colours at its four corners
            near = ok & (np.abs(c - med).max(1) < 75)
            if near.sum() < 60: continue
            side = 1 if (piece in ("top", "ink1")) else -1; q = sc.tiles[n]; loc = D.at(D.quad(-1, -1, 1, 1)*(q["hw"], q["hh"]), 0); xy = sc.place(n, side, loc, i)
            # from the picture back to the tile: where each pixel lies on it, -1 to 1 both ways
            G = np.zeros((8, 8)); r = np.zeros(8)
            for m, ((X, Y), (u, v)) in enumerate(zip(xy, D.quad(-1, -1, 1, 1))): G[2*m] = [X, Y, 1, 0, 0, 0, -u*X, -u*Y]; G[2*m+1] = [0, 0, 0, X, Y, 1, -v*X, -v*Y]; r[2*m:2*m+2] = u, v
            h = np.append(np.linalg.solve(G, r), 1).reshape(3, 3); w = np.column_stack((x[near], y[near], np.ones(near.sum()))) @ h.T; uv = w[:, :2]/w[:, 2:]; prof = []
            for ax in (0, 1):      # how the light changes along it and across it, at five places
                row = np.full((5, 3), np.nan)
                for m in range(5):
                    inside = np.abs(uv[:, ax] - (m*.4 - .8)) < .2
                    if inside.sum() > 25: row[m] = np.median(c[near][inside], 0)
                g = np.nonzero(~np.isnan(row[:, 0]))[0]
                prof.append(np.column_stack([np.interp(np.arange(5), g, row[g, j]) for j in range(3)]) if len(g) else np.tile(med, (5, 1)))
            put(keys[k], i, np.array(prof).ravel())
        else: put(keys[k], i, med)
out = {}; whole = A.t0 == 0 and A.t1 == D.T      # the whole loop has no ends: what is unseen there lies between its last and its first sight
def around(good, v): return np.interp(np.arange(K), good, v, period=K - 1) if whole else np.interp(np.arange(K), good, v)
def wrap(w): return np.concatenate((w[-r-1:-1], w, w[1:r+1])) if whole else np.pad(w, ((r, r), (0, 0)), "edge")
for k, v in got.items():
    good = np.nonzero(~np.isnan(v[:, 0]))[0]
    if len(good) < 2: continue
    w = np.column_stack([around(good, v[good, j]) for j in range(v.shape[1])]); r = 4; pad = wrap(w)
    med = np.stack([np.median(pad[i:i+2*r+1], 0) for i in range(K)]); pad = wrap(med); g = np.exp(-(np.arange(-r, r+1)/2.2)**2); g /= g.sum()
    out[k] = dict(seen=[int(good[0]), int(good[-1])], c=np.stack([(pad[i:i+2*r+1]*g[:, None]).sum(0) for i in range(K)]).round().astype(int).tolist())
dst = Path(__file__).with_name("light-tall.json" if A.tall else "light.json"); dst.write_text(json.dumps(dict(t=[round(float(t), 4) for t in sc.times], c=out), separators=(",", ":"))); print(dst.name, len(out), "surfaces", dst.stat().st_size//1000, "KB; closest call in overlap", round(sc.close, 3), sc.where)
