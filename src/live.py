# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==12.3.0", "pillow-avif-plugin==1.6.0", "fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""The bot. Takes every open "block: colour" issue, oldest first, and refreshes the stats row.

Everything it makes goes on the `live` branch, always as one commit, so the repository does not
grow and `main` is never touched. It reads issues through the API, so no visitor text ever
reaches a shell. Only a colour from a fixed list and a GitHub username are ever used.
"""
import json, os, re, subprocess, sys, tempfile, urllib.request
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sculpture, stats

REPO, TOKEN = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
API = "https://api.github.com"
def call(method, url, body=None):
    r = urllib.request.Request(url if url.startswith("http") else f"{API}/repos/{REPO}/{url}", method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "sculpture-bot"})
    with urllib.request.urlopen(r, timeout=30) as f: return json.load(f)
def git(folder, *args, **kw): return subprocess.run(["git", "-C", str(folder), *args], check=True, text=True, **kw)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        live = Path(tmp)/"live"; auth = os.environ.get("REMOTE") or f"https://x-access-token:{TOKEN}@github.com/{REPO}.git"
        exists = subprocess.run(["git", "ls-remote", "--exit-code", "--heads", auth, "live"], capture_output=True)
        if exists.returncode not in (0, 2): sys.exit("could not reach the repository")      # 2 means there is no such branch
        if exists.returncode == 0:
            git(tmp, "clone", "-q", "--depth", "1", "--branch", "live", auth, "live"); state = json.loads((live/"state.json").read_text())
        else: live.mkdir(); state = sculpture.fresh()

        issues = [i for i in call("GET", "issues?state=open&sort=created&direction=asc&per_page=100") if "pull_request" not in i and i["title"].startswith("block:")]
        now = datetime.now(timezone.utc); results = []; before = (state["round"], len(state["blocks"]))
        for issue in issues:
            result, reply = sculpture.play(state, issue, now); results.append((issue["number"], result, reply))
            if result == "placed" and reply and len(state["blocks"]) == len(sculpture.cells(sculpture.shape_of(state))):
                (live/"finished").mkdir(exist_ok=True); (live/"finished"/f"{state['round'] + 1:03d}-{sculpture.shape_of(state)}.webp").write_bytes(sculpture.pictures(state, still=True)["sculpture-still.webp"])
        if (state["round"], len(state["blocks"])) != before or not (live/"sculpture.avif").exists() or os.environ.get("REDRAW") == "true":
            for name, data in sculpture.pictures(state).items(): (live/name).write_bytes(data)
        state["stats"] = stats.fetch(call, state["stats"])
        for name, svg in stats.draw(state["stats"]).items(): (live/name).write_text(svg)
        (live/"state.json").write_text(json.dumps(state, indent=1))

        # one fresh commit, replacing the branch
        if (live/".git").exists(): git(live, "checkout", "-q", "--orphan", "next")
        else: git(live, "init", "-q", "-b", "next")
        git(live, "add", "-A"); git(live, "-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-q", "-m", "Redraw")
        git(live, "push", "-q", "--force", auth, "next:refs/heads/live")

    for number, result, reply in results:      # only once the block is really there
        if reply: call("POST", f"issues/{number}/comments", {"body": reply})
        call("PATCH", f"issues/{number}", {"state": "closed", "state_reason": "completed" if result == "placed" else "not_planned"}); print(number, result)
    print(len(state["blocks"]), "blocks;", state["stats"])

if __name__ == "__main__": main()
