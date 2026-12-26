"""The TONE3000 client next to the old one, against a server on this machine with made-up tones, files and tokens.

    HOME=SCRATCH/home python blood/golden/presets/web.py SCRATCH PROGRAM

Both sides ask the same server for the same things; what it was asked, what they say, their caches and their sign-in files are
compared. While a request waits, the server reads every process's command line and environment, and looks for a token in them.
The real site is never asked: the old client's requests are turned to the server, and the new one is told its address.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

scratch, program = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
here = Path(__file__).resolve().parent
top = here.parents[2]
assert Path.home().is_relative_to(scratch), "HOME must be inside SCRATCH"
sys.path.insert(0, str(top))
import tone3000 as t3k  # noqa: E402

SECRETS = ["made-up-access-1", "made-up-access-2", "made-up-refresh-1", "made-up-refresh-2", "made-up-device-1"]
KEPT = ("apikey", "authorization", "content-type", "content-profile", "accept")
DRIVER = r'''
import re, sys, urllib.request
sys.path.insert(0, sys.argv.pop(1))
base = sys.argv.pop(1)
import tone3000 as t
real = urllib.request.urlopen
def turned(r, timeout=None):
    at = lambda u: re.sub(r"^https://(api|www)\.tone3000\.com/", base + "/", u)
    if isinstance(r, str):
        return real(at(r), timeout=timeout)
    r.full_url = at(r.full_url)
    return real(r, timeout=timeout)
t.urllib.request.urlopen = turned
cmd, args = sys.argv[1], sys.argv[2:]
if cmd == "connect":
    d = t.device_start(args[0])
    print(f"Open {d['verification_uri']} and type {d['user_code']}")
    while (said := t.device_poll(args[0], d["device_code"])) == "pending":
        pass
    if said != "ok":
        sys.exit(said)
    print("ok")
else:
    {"check": lambda: t.cli_check(args), "search": lambda: t.cli_search(args), "models": lambda: t.cli_models(args),
     "cached": lambda: t.cli_cached(args), "auth": t.cli_auth}[cmd]()
'''
plan, log, seen, lines = {}, [], [], set()


def spy():
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            for what in ("cmdline", "environ"):
                try:
                    data = (p / what).read_bytes().replace(b"\0", b" ").decode(errors="replace")
                except OSError:
                    continue
                if what == "cmdline" and data.startswith("curl"):
                    lines.add(data.strip())
                seen.extend((what, s) for s in SECRETS if s in data)


class Server(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0)).decode()
        spy()
        host = self.headers["host"].split(":")[0]
        heads = {k: self.headers[k] for k in KEPT if self.headers[k] and self.headers[k] != "*/*"}
        log.append((self.command, host, self.path, heads, body))
        for start, answer in plan.items():
            if self.path.startswith(start):
                if isinstance(answer, list):
                    answer = answer.pop(0) if len(answer) > 1 else answer[0]
                break
        else:
            answer = (404, "text/plain", b"no")
        status, kind, data = answer
        self.send_response(status)
        if status == 302:
            self.send_header("location", data)
            data = b""
        self.send_header("content-type", kind)
        data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
port = server.server_address[1]
base = f"http://127.0.0.1:{port}"
threading.Thread(target=server.serve_forever, daemon=True).start()
JSON = "application/json"
g = json.loads((here / "build.json").read_text())
files = {(c["tone"], c["model"]): bytes.fromhex(c["data"]) for c in g["captures"]}
rig = json.loads((min((top / "rigs").glob("*.json"))).read_text())
nam = next(k for k, v in files.items() if v[:4] != b"RIFF")
ir = next(k for k, v in files.items() if v[:4] == b"RIFF")
rig = {k: v for k, v in rig.items() if k not in ("right", "split_after", "voicing", "voicing_block", "song", "scene", "bank", "record")}
rig |= {"pc": 0, "left": [{"role": "boost", "type": "insert"}, {"role": "drive", "type": "insert"},
                          {"role": "amp", "type": "nam", "tone_id": 71, "model_id": 701}, {"role": "cab", "type": "ir", "tone_id": 72, "model_id": 702}]}
MODEL = {"tone_id": 71, "user_id": "u-1", "created_at": "2026-01-01T00:00:00+00:00", "updated_at": None, "size": "standard", "architecture_version": "2"}


def catalog():
    def tone(i, **more):
        return {"id": i, "user_id": "u-1", "title": f"Tone {i} “é” \"q\" \\ $x", "description": "one\ntwo", "gear": "amp", "platform": "nam", "created_at": "2026-01-01",
                "license": "t3k", "sizes": ["standard"], "extra": 1.5} | more
    return {
        "/rest/v1/tones?id=eq.71": (200, JSON, [tone(71)]),
        "/rest/v1/tones?id=eq.72": (200, JSON, [tone(72, description=None, gear="cab", platform="ir", images=["a.png"], links=[])]),
        "/rest/v1/models?tone_id=eq.71": (200, JSON, [MODEL | {"id": 700, "name": "none", "model_url": None}, MODEL | {"id": 701, "name": "Amp é", "model_url": "https://x.example/models/amp.nam"}]),
        "/rest/v1/models?tone_id=eq.72": (200, JSON, [MODEL | {"id": 702, "tone_id": 72, "name": "Cab", "model_url": "cab.wav", "architecture_version": None}]),
        "/rest/v1/rpc/search_tones_a2": (200, JSON, [
            {"id": 5, "gear": "amp", "platform": "nam", "a2_models_count": 3, "irs_count": 0, "downloads_count": 1234, "favorites_count": 7, "title": "Other", "makes": None, "username": "someone"},
            {"id": 71, "gear": "amp-cab", "platform": "nam", "a2_models_count": 3, "irs_count": 0, "downloads_count": 12345678, "favorites_count": 7, "title": "Tonë " * 30,
             "makes": ["Amp Co", "Ōther"], "tags": ["x"], "username": "maker", "is_verified": True, "display_name": None}]),
        "/storage/v1/object/public/models/amp.nam": (200, "application/octet-stream", files[nam]),
        "/storage/v1/object/public/models/cab.wav": (200, "audio/wav", files[ir]),
        "/api/v1/models/701": (200, "application/octet-stream", files[nam]),
        "/api/v1/models/702": (200, "audio/wav", files[ir]),
        "/api/v1/oauth/token": (200, JSON, {"access_token": SECRETS[1], "refresh_token": SECRETS[3], "expires_in": 1800, "scope": "read write"}),
        "/api/v1/oauth/device_authorization": (200, JSON, {"device_code": SECRETS[4], "user_code": "ABCD-EFGH", "verification_uri": "https://www.tone3000.com/activate", "expires_in": 60, "interval": 0}),
    }


wrong = checks = 0


def same(what, a, b):
    global wrong, checks
    checks += 1
    if a != b:
        wrong += 1
        print("DIFFERENT", what, "\n  old:", str(a)[:700], "\n  new:", str(b)[:700])


def signed_in(ahead):
    return {"client_id": "pub key/1", "access_token": SECRETS[0], "refresh_token": SECRETS[2], "expires_at": time.time() + ahead, "scope": "read"}


def run(side, args, home):
    global base
    log.clear()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TONE3000", "T3K"))} | {"HOME": str(home), "T3K_BUILD_CACHE": "0", "RIG_REPO": str(repo), "TONE3000_STAND_IN": base}
    cmd = [sys.executable, scratch / "web_driver.py", repo, base, *args] if side == "old" else [program, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=repo, timeout=50)
    err = r.stderr.strip().splitlines()[-1] if "Traceback" in r.stderr else r.stderr.strip()
    return {"code": r.returncode, "said": r.stdout, "error": err.removeprefix("urllib.error."), "asked": list(log)}


def state(home):
    cache = home / ".cache/tone3000-rig"
    kept = {f.name: f.read_bytes() for f in cache.iterdir() if f.is_file()} if cache.exists() else {}
    kept.pop("echo-scale.json", None)
    auth = home / ".config/guitarmood/tone3000.json"
    try:
        who = json.loads(auth.read_text())
    except (OSError, ValueError):
        who = {"text": auth.read_text() if auth.exists() else None}
    return kept, who, oct(auth.stat().st_mode) if auth.exists() else ""


def scenario(name, change, commands, auth=None, compare=("code", "said", "error", "asked")):
    out, ends = {}, {}
    for side in ("old", "new"):
        plan.clear()
        plan.update({k: v for k, v in {**change, **{k: v for k, v in catalog().items() if k not in change}}.items()})
        for k, v in list(plan.items()):
            plan[k] = list(v) if isinstance(v, list) else v
        home = scratch / "web" / side
        shutil.rmtree(home, ignore_errors=True)
        (home / ".config/guitarmood").mkdir(parents=True)
        if auth:
            (home / ".config/guitarmood/tone3000.json").write_text(auth if isinstance(auth, str) else json.dumps(auth))
            (home / ".config/guitarmood/tone3000.json").chmod(0o600)
        out[side] = [run(side, c, home) for c in commands]
        ends[side] = state(home)
        for r in out[side]:
            for s in SECRETS:
                if s in r["said"] + r["error"]:
                    same((name, side, "a token was printed"), "", s)
        for f in home.rglob("*"):
            if f.is_file() and f.name != "tone3000.json" and any(s.encode() in f.read_bytes() for s in SECRETS):
                same((name, side, "a token in a file"), "", str(f))
    for a, b, c in zip(out["old"], out["new"], commands):
        for k in compare:
            same((name, c[0], k), a[k], b[k])
    until = [ends[side][1].pop("expires_at", 0) for side in ends]  # the runs are seconds apart
    same((name, "the sign-in's end"), True, abs(until[0] - until[1]) < 60)
    same((name, "cache"), ends["old"][0], ends["new"][0])
    same((name, "sign-in file"), ends["old"][1:], ends["new"][1:])
    last = out["new"][-1]
    print(f"{name}: exit {last['code']}, {sum(len(r['asked']) for r in out['new'])} requests, {len(ends['new'][0])} files kept; {(last['error'] or last['said'].strip().splitlines()[-1])[:110]}", flush=True)
    return out


repo = scratch / "web/repo"
shutil.rmtree(scratch / "web", ignore_errors=True)
(repo / "rigs").mkdir(parents=True)
for f in top.glob("*.py"):
    shutil.copy(f, repo)
shutil.copytree(top / "lib", repo / "lib", ignore=shutil.ignore_patterns("__pycache__"))
(repo / "rig-host/src/fx").mkdir(parents=True)
shutil.copy(top / "rig-host/src/fx/params.rs", repo / "rig-host/src/fx")
(repo / "rigs/00-made-up.json").write_text(json.dumps(rig))
shutil.copy(top / "rigs/vocab.csv", repo / "rigs")
(repo / "rigs/tone.csv").write_text("".join(x for x in (top / "rigs/tone.csv").read_text().splitlines(True) if x.startswith(("preset,", "#", "*"))))
(scratch / "web_driver.py").write_text(DRIVER)
CHECK = ["check", "rigs/00-made-up.json"]
closed = {"/storage/": (403, "text/plain", b"closed")}
scenario("public files", {}, [CHECK, CHECK, ["cached"], ["cached", "AMP", "é"], ["cached", "nothing"]])
scenario("search and models", {}, [["search", "big", "amp"], ["search", "--gear=cab", "x\"y\\z é"], ["search", "x", "--arch=any"], ["models", "71", "72"]])
scenario("storage closed, not signed in", closed, [CHECK, ["auth"]])
scenario("storage closed, signed in", closed, [CHECK, CHECK, ["auth"]], signed_in(9000))
scenario("storage closed, token out of date", closed, [CHECK, CHECK, ["auth"]], signed_in(30))
scenario("no new refresh token", closed | {"/api/v1/oauth/token": (200, JSON, {"access_token": SECRETS[1]})}, [CHECK], signed_in(-5))
scenario("refresh refused", closed | {"/api/v1/oauth/token": (400, JSON, {"error": "invalid_grant"})}, [CHECK, ["auth"]], signed_in(-5))
scenario("refresh broken", closed | {"/api/v1/oauth/token": (502, "text/html", b"<html>")}, [CHECK, ["auth"]], signed_in(-5))
scenario("a sign-in file that's cut short", closed, [CHECK, ["auth"]], '{"access_tok')
scenario("the API answers with a record", closed | {"/api/v1/models/701/": (200, JSON, {"model_url": "https://www.tone3000.com/api/v1/models/701f"}),
                                                    "/api/v1/models/701f": (200, "application/octet-stream", files[nam])}, [CHECK], signed_in(9000))
scenario("a record that leads elsewhere", closed | {"/api/v1/models/701/": (200, JSON, {"model_url": "https://evil.example/api/v1/x"})}, [CHECK], signed_in(9000))
scenario("the API refuses", closed | {"/api/v1/models/": (401, JSON, {"error": SECRETS[0]})}, [CHECK], signed_in(9000))
for status in (400, 401, 404, 429, 500, 503):
    scenario(f"the catalog answers {status}", {"/rest/": (status, JSON, {"message": "no"})}, [CHECK, ["search", "x"], ["models", "71"]])
scenario("the storage answers 500", {"/storage/": (500, "text/plain", b"")}, [CHECK])
scenario("no such tone", {"/rest/v1/tones": (200, JSON, [])}, [CHECK, ["models", "71"]])
scenario("no such model", {"/rest/v1/models": (200, JSON, [])}, [CHECK])
scenario("a model with no file", {"/rest/v1/models?tone_id=eq.71": (200, JSON, [MODEL | {"id": 701, "name": "Lost", "model_url": None}])}, [CHECK])
scenario("the catalog's answer isn't JSON", {"/rest/": (200, JSON, b"<html>")}, [CHECK], compare=("code", "asked"))
scenario("connect", {"/api/v1/oauth/token": [(400, JSON, {"error": "authorization_pending"})] * 2 + [(200, JSON, {"access_token": SECRETS[1], "refresh_token": SECRETS[3], "expires_in": 600})]}, [["connect", "pub key/1&x"], ["auth"]])
scenario("connect refused", {"/api/v1/oauth/token": (400, JSON, {"error": "access_denied"})}, [["connect", "k"]])
scenario("connect with a bad key", {"/api/v1/oauth/device_authorization": (401, JSON, {"error": "invalid_client", "error_description": "no such key"})}, [["connect", "k"]])
moved = closed | {"/api/v1/models/701/": (302, "text/plain", f"http://localhost:{port}/cdn/amp"), "/cdn/amp": (200, "application/octet-stream", files[nam])}
out = scenario("the API moves a file to another host", moved, [CHECK], signed_in(9000), compare=("code", "said", "error"))
sent = {side: ["authorization" in a[3] for a in out[side][0]["asked"] if a[2] == "/cdn/amp"] for side in out}
print("the token goes along to the other host: old", sent["old"], "new", sent["new"])
same("the new one keeps the token to itself", [False], sent["new"])
server.shutdown()
server.server_close()
scenario("nobody answers", {}, [CHECK, ["search", "x"]], compare=("code", "asked"))
real, base = base, "http://example.com:80"
r = run("new", ["search", "x"], scratch / "web/new")
same("a stand-in elsewhere is refused", (1, "TONE3000_STAND_IN: only http://127.0.0.1:PORT"), (r["code"], r["error"]))
same("tokens in command lines and environments", [], seen)
same("every curl's command line", {"curl -q --config -"}, lines)
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)", SECRETS[0]])  # the search has to find one that is there
time.sleep(0.3)
spy()
p.kill()
p.wait()
same("a planted token is found", True, ("cmdline", SECRETS[0]) in seen)
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong != 0)
