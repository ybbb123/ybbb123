"""One quiet row of public numbers. If a source fails, its last good number stays."""
import json, re, urllib.request
import build as B

USER, PACKAGE = "ybbb123", "outcraft"
LABELS = dict(contributions="contributions this year", pulls="pull requests", components="components", downloads="npm downloads this month")
def read(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "readme-stats"}), timeout=30) as f: return f.read().decode()

def fetch(call, last):
    def contributions():
        q = '{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions} restrictedContributionsCount}}}' % USER
        c = call("POST", "https://api.github.com/graphql", {"query": q})["data"]["user"]["contributionsCollection"]; return c["contributionCalendar"]["totalContributions"] - c["restrictedContributionsCount"]
    sources = dict(contributions=contributions,
        pulls=lambda: json.loads(read(f"https://api.github.com/search/issues?q=type:pr+author:{USER}+is:public&per_page=1"))["total_count"],      # signed out: the job's own token only finds this repo
        components=lambda: int(re.search(r"(\d+) components", read(f"https://raw.githubusercontent.com/{USER}/Outcraft-UI/main/README.md"))[1]),
        downloads=lambda: json.loads(read(f"https://api.npmjs.org/downloads/point/last-month/{PACKAGE}"))["downloads"])
    out = dict(last)
    for name, get in sources.items():
        try: v = get()
        except Exception as e: print("kept the last", name, "-", type(e).__name__); continue
        if isinstance(v, int) and v > 0: out[name] = v
    return out

def draw(values):
    """Grey text on nothing, so it sits on any of GitHub's backgrounds."""
    files = {}; items = [(f"{values[k]:,}", LABELS[k]) for k in LABELS if k in values]
    for suffix, W, H, cols, big, small in (("", 1200, 116, 4, 44, 21), ("-tall", 1200, 380, 2, 96, 46)):
        s = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"><title>{", ".join(" ".join(i) for i in items)}</title>'
        for i, (n, label) in enumerate(items):
            x, y = B.GUT + (i % cols)*W/cols, big + 8 + (i//cols)*(H/2 if cols == 2 else 0)
            s += B.text(n, x, y, big, track=-.01, fill="#808790") + B.text(label, x, y + small*1.5, small, w=500, track=-.015, fill="#808790")
        files[f"stats{suffix}.svg"] = s + "</svg>"
    return files
