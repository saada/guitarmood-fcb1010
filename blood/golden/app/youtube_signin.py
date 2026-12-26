"""The sign-in to YouTube (`guitarmood youtube`) against a made-up Google on 127.0.0.1: made-up client, codes and tokens, a scratch
folder, and a stand-in for the browser. Nothing is asked of the real one.

    python blood/golden/app/youtube_signin.py APP SCRATCH
"""

import base64
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
SECRETS = ("made-up-secret", "made-up-code", "made-up-access", "made-up-refresh")
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[:900], flush=True)


class Google(BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def say(self, status, body, **headers):
        b = json.dumps(body).encode()
        self.send_response(status)
        for k, v in {"Content-Length": len(b), "Content-Type": "application/json", **headers}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(b)

    def seen(self, body=""):
        lines = [p.read_bytes().replace(b"\0", b" ").decode(errors="replace") for p in Path("/proc").glob("[0-9]*/cmdline") if mine(p)]
        world["log"].append((self.command, self.path, body, self.headers.get("Authorization")))
        world["leaks"] += [w for w in SECRETS for x in lines if w in x]

    def do_GET(self):
        self.seen()
        u = urlsplit(self.path)
        if u.path == "/o/oauth2/auth":
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            world["asked"] = q
            back = {"no": {"error": "access_denied"}, "stranger": {"code": "someone-else", "state": "not-yours"}}.get(world["owner"], {"code": "made-up-code/é 1", "scope": SCOPE})
            self.send_response(302)
            self.send_header("Location", q["redirect_uri"] + "?" + urlencode({"state": q["state"], **back}))
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.headers.get("Authorization") != "Bearer " + world["token"]:
            self.say(401, {"error": {"code": 401, "message": f"bad {self.headers.get('Authorization')}", "errors": [{"reason": "authError"}]}})
        elif world.get("quota"):
            self.say(403, {"error": {"code": 403, "message": "no", "errors": [{"reason": "quotaExceeded"}]}})
        else:
            self.say(200, {"items": [{"snippet": {"title": "Made Up “Guitar”"}}] if world["channel"] else []})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.seen(body)
        f = dict(parse_qsl(body))
        if world.get("refuse"):
            return self.say(400, {"error": world["refuse"], "error_description": f"bad {body}"})
        world["n"] += 1
        world["token"] = f"made-up-access-{world['n']}"
        self.say(200, {"access_token": world["token"], "expires_in": 3599, "token_type": "Bearer", "scope": world.get("scope", SCOPE), **({"refresh_token": "made-up-refresh"} if f["grant_type"] == "authorization_code" else {})})


def mine(p):
    try:
        return p.stat().st_uid == os.getuid() and str(SCRATCH).encode() in (p.parent / "environ").read_bytes()
    except OSError:
        return False


world = {}
server = HTTPServer(("127.0.0.1", 0), Google)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"
BIN = SCRATCH / "bin"
BIN.mkdir(parents=True)
# a browser: it says nothing on a first connection, asks for an icon, and then goes where the page sends it
(BIN / "xdg-open").write_text(f"""#!{sys.executable}
import re, socket, sys, time, urllib.request, urllib.parse, os
to = urllib.parse.parse_qs(urllib.parse.urlsplit(sys.argv[1]).query)["redirect_uri"][0]
port = int(re.search(r":(\\d+)/$", to)[1])
quiet = socket.create_connection(("127.0.0.1", port))
try: urllib.request.urlopen(to + "favicon.ico", timeout=5)
except Exception as e: print("icon", e, file=open({str(SCRATCH / 'browser')!r}, "a"))
try: print("page", urllib.request.urlopen(sys.argv[1], timeout=5).read().decode(), file=open({str(SCRATCH / 'browser')!r}, "a"))
except Exception as e: print("page", e, file=open({str(SCRATCH / 'browser')!r}, "a"))
""")
(BIN / "xdg-open").chmod(0o755)
CLIENT = {"installed": {"client_id": "made-up.apps.example.com", "project_id": "x", "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token", "client_secret": "made-up-secret", "redirect_uris": ["http://localhost"]}}


def case(name, client=CLIENT, token=None, **w):
    world.clear()
    world.update({"log": [], "leaks": [], "n": 0, "token": "made-up-access-0", "channel": True, "owner": "yes", "asked": {}, **w})
    d = SCRATCH / name
    d.mkdir()
    (SCRATCH / "browser").unlink(missing_ok=True)
    if client:
        (d / "client_secret.json").write_text(client if isinstance(client, str) else json.dumps(client))
    if token:
        (d / "token.json").write_text(json.dumps(token))
    return d


said_all = ""


def run(d, verb, **env):
    global said_all
    r = subprocess.run([APP, "youtube", *([verb] if verb else [])], env={"HOME": str(SCRATCH), "PATH": f"{BIN}:/usr/bin", "LANG": "C.UTF-8", "GUITARMOOD_YOUTUBE": str(d), "GUITARMOOD_YOUTUBE_STAND_IN": BASE, "GUITARMOOD_YOUTUBE_WAIT_S": "3", **env}, capture_output=True, text=True, timeout=20)
    said_all += r.stdout + r.stderr
    return r.returncode, r.stdout, r.stderr


saved = lambda d: json.loads((d / "token.json").read_text())
stamp = lambda s: (datetime.now(timezone.utc) + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S.123456Z")
TOKEN = {"token": "made-up-access-0", "refresh_token": "made-up-refresh", "token_uri": "https://oauth2.googleapis.com/token", "client_id": "made-up.apps.example.com", "client_secret": "made-up-secret", "scopes": [SCOPE], "universe_domain": "googleapis.com", "account": "", "expiry": stamp(3000)}

d = case("sign-in")
code, out, err = run(d, "auth")
ok("signs in", code == 0 and out.endswith("Signed in to YouTube: Made Up “Guitar”\n"), (code, out, err))
q = world["asked"]
ok("asks for the one permission, offline, with consent", {k: q.get(k) for k in ("response_type", "client_id", "scope", "prompt", "access_type", "code_challenge_method")} == {"response_type": "code", "client_id": "made-up.apps.example.com", "scope": SCOPE, "prompt": "consent", "access_type": "offline", "code_challenge_method": "S256"}, q)
ok("comes back to this machine", re.fullmatch(r"http://localhost:\d+/", q.get("redirect_uri", "")), q)
f = dict(parse_qsl(next((x[2] for x in world["log"] if x[0] == "POST"), "")))
ok("sends the code whole", f.get("code") == "made-up-code/é 1" and f.get("redirect_uri") == q.get("redirect_uri") and f.get("grant_type") == "authorization_code" and f.get("client_secret") == "made-up-secret", f)
ok("the verifier fits its challenge", base64.urlsafe_b64encode(hashlib.sha256(f.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode() == q.get("code_challenge") and len(f["code_verifier"]) == 43)
t = saved(d)
ok("token.json as google-auth has it", {**t, "expiry": ""} == {**TOKEN, "token": "made-up-access-1", "expiry": ""}, t)
left = (datetime.strptime(t["expiry"].rstrip("Z").split(".")[0], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds()
ok("its end is right", 3560 < left < 3600, left)
ok("only its owner can read it", stat.S_IMODE((d / "token.json").stat().st_mode) == 0o600 and stat.S_IMODE(d.stat().st_mode) == 0o700 and sorted(p.name for p in d.iterdir()) == ["client_secret.json", "token.json"])
time.sleep(0.3)
b = (SCRATCH / "browser").read_text()
ok("the browser is told", "icon HTTP Error 404" in b and "page Signed in: you can close this tab" in b, b)
first = q.get("state"), q.get("code_challenge")
code, out, _ = run(d, "status")
ok("status names the channel, with the saved token", (code, out) == (0, "Signed in: Made Up “Guitar”\n") and world["n"] == 1, out)
run(d, "auth")
ok("every sign-in has a state and a challenge of its own", world["asked"]["state"] != first[0] and world["asked"]["code_challenge"] != first[1])

for name, w, says in (("no", {"owner": "no"}, "Google says access_denied"), ("stranger", {"owner": "stranger"}, "nobody signed in within 3 s"), ("refused", {"refuse": "invalid_grant"}, "Google refused the sign-in: 400 invalid_grant"),
                      ("unticked", {"scope": "openid"}, "the box for YouTube wasn't ticked: sign in again and tick it")):
    d = case(name, token=TOKEN, **w)
    code, out, err = run(d, "auth")
    ok(f"{name}: says so", code == 1 and err == f"youtube: {says}\n", (code, err))
    ok(f"{name}: the old sign-in stays", saved(d) == TOKEN)
d = case("no channel", channel=False)
ok("no channel", run(d, "auth")[1].endswith("Signed in to YouTube: no channel on this account\n"))
evil = json.loads(json.dumps(CLIENT))
evil["installed"]["token_uri"] = "https://oauth2.googleapis.com.example.com/token"
for name, c, says in (("nothing", None, "no client secret at"), ("bad", "{", "isn't a client secret"), ("elsewhere", evil, "a site that isn't Google's")):
    d = case(name, client=c)
    code, _, err = run(d, "auth")
    ok(f"{name}: refused before anything is asked", code == 1 and says in err and not world["log"], err)
d = case("other stand-in")
ok("a stand-in is only this machine", run(d, "auth", GUITARMOOD_YOUTUBE_STAND_IN="http://example.com:80")[0] == 1 and not world["log"])

ok("status, never signed in", run(case("empty", client=None), "status")[:2] == (1, "Not signed in: not signed in to YouTube: run `guitarmood youtube auth` (first `guitarmood youtube setup-help`)\n"))
d = case("over", token={**TOKEN, "expiry": stamp(100)}, token_was=1)
code, out, _ = run(d, "status")
ok("a token that's nearly over is renewed", code == 0 and saved(d)["token"] == "made-up-access-1" and saved(d)["refresh_token"] == "made-up-refresh", out)
d = case("revoked", token={**TOKEN, "expiry": stamp(-9)}, refuse="invalid_grant")
ok("a sign-in taken back", run(d, "status")[:2] == (1, "Not signed in: the saved sign-in no longer works (400 invalid_grant): run `guitarmood youtube auth`\n") and saved(d)["token"] == "made-up-access-0")
ok("over quota", run(case("quota", token=TOKEN, quota=1), "status")[:2] == (1, "Not signed in: 403 quotaExceeded\n"))
quiet = socket.socket()
quiet.bind(("127.0.0.1", 0))
ok("offline", "Google can't be reached (curl 7: connection refused)" in run(case("offline", token=TOKEN), "status", GUITARMOOD_YOUTUBE_STAND_IN=f"http://127.0.0.1:{quiet.getsockname()[1]}")[1])
ok("a word it doesn't know", run(d, "")[0] == 2)
code, out, _ = run(d, "setup-help")
source = (Path(__file__).resolve().parents[3] / "youtube.py").read_text()
ok("setup-help is Python's", out == re.search(r'SETUP_HELP = """\\\n(.*?)"""', source, re.S)[1].replace("uv run youtube.py", "guitarmood youtube"), out)
ok("no secret on a command line", not world["leaks"])
ok("no secret is ever said", not [w for w in SECRETS if w in said_all], said_all)
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
