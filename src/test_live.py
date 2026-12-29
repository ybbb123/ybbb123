"""Run: uv run --with-requirements src/live.py src/test_live.py   (a fake GitHub and a local git remote)"""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
tmp = Path(tempfile.mkdtemp()); remote = tmp/"remote.git"; subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
os.environ.update(GITHUB_REPOSITORY="ybbb123/ybbb123", GITHUB_TOKEN="test", REMOTE=str(remote))
import live, sculpture, stats

ISSUES, LOG, BREAK = [], [], set()
def add(title, who, kind="User"): ISSUES.append(dict(number=len(ISSUES) + 1, title=title, user=dict(login=who, type=kind), state="open", said=[])); return ISSUES[-1]
def call(method, url, body=None):
    if url.startswith("issues?"): return [dict(i) for i in ISSUES if i["state"] == "open"]
    i = ISSUES[int(url.split("/")[1]) - 1]
    if "reply" in BREAK: raise OSError("GitHub is down")
    if method == "POST": i["said"].append(body["body"])
    else: i["state"], i["why"] = "closed", body["state_reason"]
live.call = call; stats.fetch = lambda call, last: last or dict(contributions=1, pulls=2, components=3, downloads=4)
drawn = []; real = sculpture.pictures
sculpture.pictures = lambda state, **kw: drawn.append(len(state["blocks"])) or {"sculpture.avif": b"x", "sculpture-still.webp": b"y"}
def state(): return json.loads(subprocess.run(["git", "-C", str(remote), "show", "live:state.json"], capture_output=True, text=True, check=True).stdout)
def commits(): return int(subprocess.run(["git", "-C", str(remote), "rev-list", "--count", "live"], capture_output=True, text=True, check=True).stdout)
def edit(change):      # put the branch in a given state
    d = Path(tempfile.mkdtemp()); subprocess.run(["git", "clone", "-q", "-b", "live", str(remote), str(d)], check=True); s = json.loads((d/"state.json").read_text()); change(s); (d/"state.json").write_text(json.dumps(s))
    subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "t"], check=True); subprocess.run(["git", "-C", str(d), "push", "-q"], check=True)

live.main(); assert state()["blocks"] == [] and drawn == [0]                                         # first run: the empty outline
a = add("block: red", "ann"); live.main(); assert state()["blocks"] == [["red", "ann"]] and a["why"] == "completed" and "number 1 of 92" in a["said"][0] and commits() == 1
b = add("block: blue", "ann"); live.main(); assert len(state()["blocks"]) == 1 and b["why"] == "not_planned" and "60 min" in b["said"][0]      # again within the hour
edit(lambda s: s["last"].update(ann=(datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat()))
c = add("block: blue", "ann"); live.main(); assert len(state()["blocks"]) == 2 and c["why"] == "completed"                                     # after the hour
bad = [add(t, f"eve{i}") for i, t in enumerate(("block: $(touch pwned)", "block: red; rm -rf /", "block: red\n", "block: `id`", "block: purple", "block: RED", "block:red", 'block: "; echo x'))]
other = add("A real question", "sam"); n = len(drawn); live.main()
assert len(state()["blocks"]) == 2 and all(i["why"] == "not_planned" for i in bad) and other["state"] == "open" and len(drawn) == n and not Path("pwned").exists()
assert all("pwned" not in s and "rm -rf" not in s for i in bad for s in i["said"])
bot = add("block: red", "some[bot]", "Bot"); live.main(); assert bot["why"] == "not_planned"
x, y = add("block: green", "bob"), add("block: pink", "cat"); live.main(); assert state()["blocks"][2:] == [["green", "bob"], ["pink", "cat"]] and x["state"] == y["state"] == "closed"      # two at once
z = add("block: lilac", "dan"); BREAK.add("reply")
try: live.main(); raise SystemExit("should have failed")
except OSError: pass
BREAK.clear(); assert len(state()["blocks"]) == 5 and z["state"] == "open"; live.main(); assert len(state()["blocks"]) == 5 and z["state"] == "closed"                                          # a lost reply does not place twice
edit(lambda s: s.update(blocks=[["red", "ann"]]*91)); last, nxt = add("block: yellow", "fay"), add("block: red", "gus"); live.main(); s = state()
assert "finished" in last["said"][0] and s["round"] == 1 and s["blocks"] == [["red", "gus"]] and f"1 of {len(sculpture.cells('star'))}" in nxt["said"][0]
files = subprocess.run(["git", "-C", str(remote), "ls-tree", "-r", "--name-only", "live"], capture_output=True, text=True).stdout.split(); assert "finished/001-heart.webp" in files, files
assert commits() == 1
for r in range(len(sculpture.ORDER)):      # every shape draws, and the loop ends where it starts
    s = sculpture.fresh(); s["round"] = r; s["blocks"] = [["red", "a"]]*5
    for tall in (0, 1): assert sculpture.frame(s, tall, 0).tobytes() == sculpture.frame(s, tall, sculpture.LOOP).tobytes()
print("all passed", files)
