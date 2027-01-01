# /// script
# dependencies = ["playwright==1.57.0", "pillow==12.3.0", "pillow-avif-plugin==1.6.0", "opencv-python-headless", "numpy"]
# ///
"""Films tiles/scene.svg into tiles/scene.avif, for Chrome on desktop. Run after draw.py: uv run src/film.py (about 20 minutes, needs Chrome)

Why: Chrome moves an SVG picture with a timer of its own, which drifts from the screen and misses about five beats a second, whatever the SVG holds.
It plays an animated AVIF in step with the screen. Safari and Firefox move the SVG smoothly, so they keep it.

  Size      846 x 761 at double density: the exact pixels GitHub shows on a sharp screen, so nothing is rescaled.
  Smooth    every picture needs only the one before it (low_latency), so no picture takes much longer to unpack than the next.
  Light     the soft glows are nearly see-through, so their colour is mostly rounding noise. It is smoothed, which halves the file.
  Fast      colour and transparency are stored side by side, so the first picture shows after about 70 KB and it plays while it loads.
"""
import struct, tempfile, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

TILES = Path(__file__).resolve().parent.parent / "tiles"
W, H, FPS, SECONDS, HANDS = 846, 761, 60, 20, 9

def shoot(job):
    """One browser photographs its share of the loop."""
    from playwright.sync_api import sync_playwright
    folder, first, last = job
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True); p = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        p.goto((TILES / "scene.svg").as_uri())
        p.evaluate("([w, h]) => { const r = document.documentElement; r.setAttribute('width', w); r.setAttribute('height', h); r.pauseAnimations() }", [W, H])
        for i in range(first, last):
            p.evaluate("t => { document.documentElement.setCurrentTime(t); return new Promise(r => requestAnimationFrame(() => r())) }", (i + .5)/FPS)
            p.screenshot(path=f"{folder}/{i:04d}.png", omit_background=True)
        b.close()

def spread(c, w, depth=8):
    """Colours, carried smoothly from where w is high to where it is low."""
    import cv2, numpy as np
    half = lambda a: cv2.resize(a, (max(1, a.shape[1]//2), max(1, a.shape[0]//2)), interpolation=cv2.INTER_AREA)
    steps = [(c*w[..., None], w)]
    for _ in range(depth): steps.append(tuple(half(a) for a in steps[-1]))
    mean = lambda a, k: a/np.maximum(k, 1e-4)[..., None]; out = mean(*steps[-1])
    for a, k in steps[-2:3:-1]:
        up = cv2.resize(out, k.shape[::-1], interpolation=cv2.INTER_CUBIC); sure = np.clip(k*4, 0, 1)[..., None]; out = mean(a, k)*sure + up*(1 - sure)
    return cv2.resize(out, w.shape[::-1], interpolation=cv2.INTER_CUBIC)

def calm(file):
    """A picture with its solid parts untouched and the colour of its glows smoothed."""
    import cv2, numpy as np
    p = cv2.imread(str(file), cv2.IMREAD_UNCHANGED); a = p[..., 3]; c = p[..., :3].astype(np.float32)
    solid = (cv2.dilate((a > 225).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & (a > 0); glow = ~solid
    c = np.where(solid[..., None], c, spread(c, np.where(glow, a/255, 0).astype(np.float32) if (glow & (a > 8)).any() else (a > 225).astype(np.float32)))
    return np.dstack((np.clip(c + .5, 0, 255).astype(np.uint8)[..., ::-1], a)).tobytes()

def encode(files):
    from pillow_avif import _avif
    rules = {"key_frame_interval": "120", "low_latency": "true"}     # a fresh start every 2 s, for when the tab comes back into view
    e = _avif.AvifEncoder(W*2, H*2, "4:2:0", -1, -1, 48, 4, 10, "rav1e", "full", 1, 1, False, False, b"", b"", 1, b"", tuple((k.encode(), v.encode()) for k, v in rules.items()))
    with ThreadPoolExecutor(8) as ex:
        for i in range(0, len(files), 32):
            for p in ex.map(calm, files[i:i+32]): e.add(p, 1, W*2, H*2, "RGBA", False)
    b = bytearray(e.finish())
    for clock in (b"mvhd", b"mdhd"):       # the encoder counts in thousandths of a second, where a sixtieth does not fit: count in sixtieths instead
        i = b.find(clock)
        while i > 0:
            at = i + 8 + (16 if b[i+4] else 8); assert b[at:at+4] == struct.pack(">I", 1000); b[at:at+4] = struct.pack(">I", FPS); i = b.find(clock, i + 4)
    return bytes(b)

NEST = (b"moov", b"trak", b"mdia", b"minf", b"stbl")
def u32(b, at): return struct.unpack_from(">I", b, at)[0]
def box(kind, data): return struct.pack(">I", len(data) + 8) + kind + data
def boxes(b):
    at = 0
    while at < len(b): size = u32(b, at); assert size >= 8; yield b[at+4:at+8], b[at+8:at+size]; at += size

def weave(b):
    """Stores each picture's colour next to its transparency. The encoder writes all of one, then all of the other."""
    top = dict(boxes(b)); tracks = []
    for kind, d in boxes(top[b"moov"]):
        if kind != b"trak": continue
        for k in (b"mdia", b"minf", b"stbl"): d = dict(boxes(d))[k]
        t = dict(boxes(d)); sizes = struct.unpack_from(f">{u32(t[b'stsz'], 8)}I", t[b"stsz"], 12); assert u32(t[b"stco"], 4) == 1
        at = u32(t[b"stco"], 8); track = []
        for s in sizes: track.append((at, s)); at += s
        tracks.append(track)
    colour, clear = tracks; count = len(colour); assert count == len(clear)
    def head(places, moved):
        places = iter(places)
        def write(kind, d):
            if kind not in NEST: return box(kind, d)
            out = b""
            for k, c in boxes(d):
                if k == b"stsc": c = struct.pack(">5I", 0, 1, 1, 1, 1)
                if k == b"stco": c = struct.pack(f">{count + 2}I", 0, count, *next(places))
                out += write(k, c)
            return box(kind, out)
        meta = bytearray(top[b"meta"]); i = meta.index(b"iloc") + 4; assert meta[i] == 0 and meta[i+4] == 0x44 and meta[i+5] >> 4 == 0
        for item in range(struct.unpack_from(">H", meta, i + 6)[0]): at = i + 8 + 14*item + 6; struct.pack_into(">I", meta, at, moved(u32(meta, at)))
        return box(b"ftyp", top[b"ftyp"]) + box(b"meta", bytes(meta)) + write(b"moov", top[b"moov"])
    at = len(head([[0]*count]*2, lambda old: 0)) + 8; start = at; places = ([], []); new = {}; body = []
    for i in range(count):
        for track, place in ((clear, places[1]), (colour, places[0])): old, size = track[i]; place.append(at); new[old] = at; body.append(b[old:old+size]); at += size
    out = head(places, new.__getitem__); assert len(out) == start - 8
    return out + box(b"mdat", b"".join(body))

def main():
    t = time.time(); count = FPS*SECONDS
    with tempfile.TemporaryDirectory() as folder:
        with ProcessPoolExecutor(HANDS) as ex: list(ex.map(shoot, [(folder, count*k//HANDS, count*(k+1)//HANDS) for k in range(HANDS)]))
        files = sorted(Path(folder).glob("*.png")); assert len(files) == count
        out = weave(encode(files)); (TILES / "scene.avif").write_bytes(out)
    print(f"scene.avif: {count} pictures, {len(out)/1e6:.1f} MB, {time.time() - t:.0f} s")

if __name__ == "__main__": main()
