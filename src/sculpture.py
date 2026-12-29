"""The sculpture visitors build: its rules, and how it is drawn. No network here; see live.py."""
import io, json, re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from math import exp, pi, sin, cos
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont
import pillow_avif
from pillow_avif import AvifImagePlugin
from build import INSET, INSET_TALL
Image.register_save_all("AVIF", AvifImagePlugin._save_all)      # not Pillow's own encoder: that one writes no keyframes, and Safari crawls

HERE = Path(__file__).resolve().parent
COLOURS = ("red", "blue", "yellow", "green", "pink", "lilac")
TITLE = re.compile(r"block: (%s)" % "|".join(COLOURS))
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
WAIT = timedelta(hours=1)
INK, GREY = "#0b0b0c", "#e7e7e3"

# Each shape is built two blocks deep, from the ground up.
SHAPES = {
    "heart": [".##...##.", "####.####", "#########", "#########", ".#######.", "..#####..", "...###...", "....#...."],
    "star": ["....#....", "...###...", "#########", ".#######.", "..#####..", ".###.###.", "##.....##"],
    "bolt": ["...####", "..####.", ".####..", "######.", "..###..", ".###...", ".##...."],
}
ORDER = list(SHAPES)
# What is still missing is drawn in a pale colour of its own: front, side, top, lines.
GHOST = {"heart": ("#f7cfd6", "#efbcc6", "#fbdde2", "#d98f9e"), "star": ("#f5e6ab", "#ecd98f", "#faefc4", "#c9ae4e"), "bolt": ("#d5d9f8", "#c3c8f1", "#e2e5fb", "#959ddb")}

def cells(shape):
    """Every position, in the order blocks land: bottom row first, back layer before front."""
    rows = SHAPES[shape][::-1]
    return [(x, y, z) for z, row in enumerate(rows) for y in (1, 0) for x, c in enumerate(row) if c == "#"]

# ---------------------------------------------------------------- the rules
def fresh(): return {"round": 0, "blocks": [], "last": {}, "issues": [], "stats": {}}
def shape_of(state): return ORDER[state["round"] % len(ORDER)]

def play(state, issue, now):
    """Take one issue. Returns (result, reply); the state changes only when a block is placed."""
    number, login = issue["number"], issue["user"]["login"]
    if number in state["issues"]: return "placed", None      # placed earlier, but the reply never went out
    m = TITLE.fullmatch(issue["title"])
    if not m: return "refused", f"I can only place these: {', '.join(COLOURS)}. Pick a button on [the profile](https://github.com/ybbb123) and leave the title as it is."
    if issue["user"].get("type") != "User" or not LOGIN.fullmatch(login): return "refused", "Only people can place blocks."
    last = state["last"].get(login)
    if last and now - datetime.fromisoformat(last) < WAIT:
        left = WAIT - (now - datetime.fromisoformat(last)); return "refused", f"One block per person per hour. You can place your next one in {int(left.total_seconds()//60) + 1} min."
    if len(state["blocks"]) == len(cells(shape_of(state))): state["round"] += 1; state["blocks"] = []      # the last one was finished: start the next
    state["blocks"].append([m[1], login]); n, total = len(state["blocks"]), len(cells(shape_of(state)))
    state["last"] = {k: v for k, v in state["last"].items() if now - datetime.fromisoformat(v) < WAIT} | {login: now.isoformat()}
    state["issues"] = (state["issues"] + [number])[-300:]
    done = " That was the last one. The sculpture is finished!" if n == total else ""
    return "placed", f"Your {m[1]} block is number {n} of {total}.{done} It shows on [the profile](https://github.com/ybbb123) within about five minutes, because GitHub caches images."

# ---------------------------------------------------------------- drawing
STEP = json.loads((HERE/"blocks"/"blocks.json").read_text())["step"]
def at(x, y, z, s=1): return tuple(s*(x*STEP[0][i] + y*STEP[1][i] + z*STEP[2][i]) for i in (0, 1))
@lru_cache(None)
def sprite(name, s):
    im = Image.open(HERE/"blocks"/f"{name}.png").convert("RGBA"); k = s*(2 if name.startswith("shadow") else 1)      # shadows are stored at half size
    im = im.resize((round(im.width*k), round(im.height*k)), Image.LANCZOS)
    return im.getchannel("A").point(lambda v: int(max(0, v - 14)*.45)) if name.startswith("shadow") else im
@lru_cache(None)
def type_(size, weight): return ImageFont.truetype(str(HERE/"blocks"/f"geist-{weight}.ttf"), size)
def write(d, xy, text, size, weight=600, fill=INK, track=-.035):
    x, y = xy; f = type_(size, weight)
    for c in text: d.text((x, y), c, font=f, fill=fill, anchor="ls"); x += f.getlength(c) + size*track
    return x
def width(text, size, weight=600, track=-.035): f = type_(size, weight); return sum(f.getlength(c) + size*track for c in text)

def smooth(v): v = max(0, min(1, v)); return v*v*v*(v*(6*v - 15) + 10)
LOOP = 6.0
def lift(t):
    """The newest block rises, hovers, drops and bounces. In block heights."""
    if t > 5.4: return 0
    if t < 1.5: return 1.7*smooth(t/1.3)
    if t < 1.95: return 1.7 + .06*sin(pi*(t - 1.5)/.45)
    fall = .36; u = t - 1.95
    if u < fall: return 1.7*(1 - (u/fall)**2)
    u -= fall
    for high, long in ((.34, .34), (.10, .19), (.025, .10)):
        if u < long: v = 2*u/long - 1; return high*(1 - v*v)
        u -= long
    return 0
def wave(t, x, n):
    """After the landing, a ripple runs through the sculpture."""
    u = t - 2.9 - 1.5*x/max(1, n - 1); return .42*sin(pi*u/.95)**2 if 0 < u < .95 else 0

LAYOUT = {"": (1200, 660), "-tall": (1200, 1500)}
SS = 2      # drawn at twice the size, so motion is smoother than whole pixels
def place(state, tall):
    """Where the shape sits: its scale, and a function from block position to pixel."""
    shape = shape_of(state); cols, rows = len(SHAPES[shape][0]), len(SHAPES[shape]); box = (60, 520, 1140, 1270) if tall else (500, 40, 1160, 620)
    xs, ys = zip(*[at(x, y, z) for x in (-.5, cols - .5) for y in (-.5, 1.5) for z in (0, rows + .5)])
    s = round(min((box[2]-box[0])/(max(xs)-min(xs)), (box[3]-box[1])/(max(ys)-min(ys)))*SS, 3)
    ox = (box[0]+box[2])/2*SS - s*(max(xs)+min(xs))/2; oy = (box[1]+box[3])/2*SS - s*(max(ys)+min(ys))/2
    return s, lambda x, y, z: (ox + at(x, y, z, s)[0], oy + at(x, y, z, s)[1])
def back_to_front(c): return -c[1], -c[0], c[2]

def frame(state, tall, t, moving=True):
    shape = shape_of(state); placed = state["blocks"]; todo = cells(shape)[:len(placed)]; cols = len(SHAPES[shape][0]); s, P = place(state, tall); im = base(state, tall).copy()
    ups = [(lift(t) if i == len(placed) - 1 else 0) + wave(t, x, cols) if moving else 0 for i, (x, y, z) in enumerate(todo)]
    dark = Image.new("L", im.size, 0)      # shadows: the darkest one wins, so neighbours don't add up
    for (x, y, z), u in zip(todo, ups):
        a = sprite(f"shadow{int(min(7, z + u))}", s); px, py = P(x, y, 0); q = (round(px - a.width/2), round(py - a.height/2))
        here = (max(0, q[0]), max(0, q[1]), min(im.width, q[0]+a.width), min(im.height, q[1]+a.height))
        dark.paste(ImageChops.lighter(dark.crop(here), a.crop((here[0]-q[0], here[1]-q[1], here[2]-q[0], here[3]-q[1]))), here[:2])
    im.paste(Image.new("RGB", im.size, INK), (0, 0), dark)
    for i in sorted(range(len(todo)), key=lambda i: back_to_front(todo[i])):
        x, y, z = todo[i]; a = sprite(placed[i][0], s); px, py = P(x, y, z + .5 + ups[i]); im.paste(a, (round(px - a.width/2), round(py - a.height/2)), a)
    return im.resize((im.width//SS, im.height//SS), Image.LANCZOS)

def outline(state, tall, im):
    """What is still missing, as a faint drawing behind the blocks."""
    todo = cells(shape_of(state)); whole = set(todo); front, side, top, lines = GHOST[shape_of(state)]; s, P = place(state, tall); d = ImageDraw.Draw(im)
    for x, y, z in sorted(todo[len(state["blocks"]):], key=back_to_front):
        a, b, c = x - .5, y - .5, z; faces = []
        if (x, y-1, z) not in whole: faces.append((front, [(a, b, c), (a+1, b, c), (a+1, b, c+1), (a, b, c+1)]))
        if (x-1, y, z) not in whole: faces.append((side, [(a, b, c), (a, b+1, c), (a, b+1, c+1), (a, b, c+1)]))
        if (x, y, z+1) not in whole: faces.append((top, [(a, b, c+1), (a+1, b, c+1), (a+1, b+1, c+1), (a, b+1, c+1)]))
        for colour, f in faces: p = [P(*v) for v in f]; d.polygon(p, fill=colour); d.line(p + p[:1], fill=lines, width=3, joint="curve")

_base = {}
def base(state, tall):
    """Everything that does not move."""
    key = (json.dumps(state["blocks"]), state["round"], tall)
    if key in _base: return _base[key]
    W, H = LAYOUT["-tall" if tall else ""]; im = Image.new("RGB", (W*SS, H*SS), GREY); d = ImageDraw.Draw(im); q = lambda *v: tuple(x*SS for x in v)
    n, total = len(state["blocks"]), len(cells(shape_of(state))); names = []
    for _, who in state["blocks"][::-1]:
        if who not in names: names.append(who)
    if tall: big, small, x, y, lead = 128, 54, INSET_TALL, 160, 122
    else: big, small, x, y, lead = 82, 27, INSET, 106, 78
    for i, line in enumerate(("Build this", "with me")): write(d, q(x, y + i*lead), line, big*SS)
    lines = ("Pick a colour below.", "Your block drops in here.") if n < total else ("Finished. The next block", "starts a new shape.")
    for i, line in enumerate(lines): write(d, q(x, y + lead + small*(1.9 + 1.28*i)), line, small*SS, 500, track=-.02)
    foot = H - (60 if tall else 44); names = names[:5]
    def clip(s, room):
        if width(s, small*SS, 500, -.02) <= room*SS: return s
        while width(s + "…", small*SS, 500, -.02) > room*SS: s = s[:-1]
        return s + "…"
    if tall:
        write(d, q(x, foot), clip(", ".join(names) or "No blocks yet. Be the first.", W - 2*x), small*SS, 500, track=-.02)
        write(d, q(x, foot - small*1.35), f"{n} of {total} blocks" + (". Latest:" if names else ""), small*SS, 600, track=-.02)
    else:
        for i, who in enumerate(names[::-1]): write(d, q(x, foot - small*1.28*i), clip(who, 400), small*SS, 500, track=-.02)
        write(d, q(x, foot - small*1.28*max(1, len(names)) - (6 if names else 0)), f"{n} of {total} blocks", small*SS, 600, track=-.02)
        if not names: write(d, q(x, foot), "No blocks yet. Be the first.", small*SS, 500, track=-.02)
    outline(state, tall, im)
    _base.clear(); _base[key] = im; return im

def avif(frames, times, quality=62, keys=15):
    """Encode a loop. Identical neighbours become one longer frame. A keyframe every few frames keeps Safari at full speed."""
    kept, spans = [], []
    for im, ms in zip(frames, times):
        if kept and im.tobytes() == kept[-1].tobytes(): spans[-1] += ms
        else: kept.append(im); spans.append(ms)
    if len(kept) == 1: kept *= 2; spans = [1000, 1000]
    f = io.BytesIO(); kept[0].save(f, "AVIF", save_all=True, append_images=kept[1:], duration=spans, quality=quality, speed=9, codec="rav1e", advanced={"key_frame_interval": str(keys)}); return f.getvalue()

def pictures(state, fps=60, still=False):
    """File name to bytes: a loop and a still, for desktop and phone."""
    out = {}
    for tall in (False, True):
        name = "sculpture" + ("-tall" if tall else ""); fit = (lambda im: im.resize((900, im.height*3//4), Image.LANCZOS)) if tall else (lambda im: im)
        f = io.BytesIO(); fit(frame(state, tall, 0, False)).save(f, "WEBP", quality=88, method=6); out[f"{name}-still.webp"] = f.getvalue()
        if still: continue
        n = round(LOOP*fps) if state["blocks"] else 1; times = [round((i+1)*1000/fps) - round(i*1000/fps) for i in range(n)]
        out[f"{name}.avif"] = avif([fit(frame(state, tall, i/fps)) for i in range(n)], times)
    return out
