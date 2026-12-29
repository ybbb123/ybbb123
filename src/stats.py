"""One quiet row of public numbers. If a source fails, its last good number stays."""
import json, re, urllib.request
import build as B

USER, PACKAGE = "ybbb123", "outcraft"
LABELS = dict(contributions="contributions this year", pulls="pull requests", sections="website sections", downloads="npm downloads this month")
def read(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "readme-stats"}), timeout=30) as f: return f.read().decode()

def fetch(call, last):
    def contributions():
        q = '{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions} restrictedContributionsCount}}}' % USER
        c = call("POST", "https://api.github.com/graphql", {"query": q})["data"]["user"]["contributionsCollection"]; return c["contributionCalendar"]["totalContributions"] - c["restrictedContributionsCount"]
    sources = dict(contributions=contributions,
        pulls=lambda: json.loads(read(f"https://api.github.com/search/issues?q=type:pr+author:{USER}+is:public&per_page=1"))["total_count"],      # signed out: the job's own token only finds this repo
        sections=lambda: len(set(re.findall(r"outcraft-ui\.vercel\.app/sections/([\w-]+)", read(f"https://raw.githubusercontent.com/{USER}/Outcraft-UI/main/README.md")))) or 1/0,      # none found means the page changed, so the last count stands
        downloads=lambda: json.loads(read(f"https://api.npmjs.org/downloads/point/last-month/{PACKAGE}"))["downloads"])
    out = {k: v for k, v in last.items() if k in sources}
    for name, get in sources.items():
        try: v = get()
        except Exception as e: print("kept the last", name, "-", type(e).__name__); continue
        if isinstance(v, int) and v > 0: out[name] = v
    return out

def draw(values):
    """Grey text on nothing, so it sits on any of GitHub's backgrounds: one line that runs from edge to edge, or two by two on phones."""
    items = [(f"{values[k]:,}", LABELS[k]) for k in LABELS if k in values]; grey = dict(fill="#808790")
    size = 22; mid = size*.32; long = [B.wide(n, size, track=-.01) + mid + B.wide(label, size, 500, -.015) for n, label in items]; gap = (1200 - sum(long))/max(1, len(items) - 1)
    line = pairs = ""; x = 0
    for i, ((n, label), w) in enumerate(zip(items, long)):
        line += B.text(n, x, 52, size, track=-.01, **grey) + B.text(label, x + B.wide(n, size, track=-.01) + mid, 52, size, w=500, track=-.015, **grey); x += w + gap
        a, b = i % 2*600, 112 + i//2*158; pairs += B.text(n, a, b, 54, track=-.01, **grey) + B.text(label, a, b + 56, 42, w=500, track=-.015, **grey)
    return {f"stats{suffix}.svg": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {h}" width="1200" height="{h}" role="img"><title>{", ".join(" ".join(i) for i in items)}</title>{body}</svg>' for suffix, h, body in (("", 72, line), ("-tall", 346, pairs))}
