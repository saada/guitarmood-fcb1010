# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "websockets>=12"]
# ///
"""D113 bench: is OBS safe beside the rig? D109's soak (rigd --silent at 512, the JP70 DI looped in, a
Program Change every 10 s and an effect CC between, the Scarlett clocking the graph) with a real OBS
recording to a local file, driven over obs-websocket the way GuitarMood would drive it.

  uv run experiments/d113/bench.py OUT_DIR SECONDS --obs none|1080p30|720p60 [--tag NAME]

1. Refuses if anything of the owner's (or a sibling's rigd) runs. rigd: as D109 (own user unit `rigd-d113`,
   --silent, a copy of ~/Music/fcb-rig/rigd/config.json, which is only read; the launcher's binary, only run).
2. --obs MODE: a headless sway (its own Wayland socket on the iGPU: nothing shows on the owner's screen)
   hosts OBS 33 with its own config dir (XDG_CONFIG_HOME under OUT_DIR: the owner's ~/.config/obs-studio
   is never read or written). The scene collection is generated here as code (scenes()): two cameras as
   test files (no camera is opened: an MJPEG 1080p30 file for the BRIO, whose V4L2 MJPEG OBS decodes on the
   CPU, and an H.264 1080p30 file for the iPhone's SRT stream, decoded on the GPU), the overlay as a
   browser source (overlay.html: a now-playing card and a note strip redrawn every frame), the rig's audio
   as a JACK source linked from rigd-bus:out_l/r (D36: never a PulseAudio capture). Recording: VAAPI H.264
   CBR 7 Mbps to hybrid MP4 under OUT_DIR. Each Program Change also switches OBS's scene (PLAYING <->
   PERFORMANCE) and each CC drops a chapter marker (CreateRecordChapter): what the pedal would do.
   Every 5 s: OBS's GetStats (render / output skipped frames, CPU, frame time).
3. pw-top -b ERR per minute and B/Q per rigd node, the driver and OBS's JACK node; CPU of rigd, OBS, sway
   and PipeWire from /proc; the iGPU's busy share per engine from every DRM client's fdinfo (what
   intel_gpu_top shows); package temperature. The recording is probed (frames, duration) then deleted.
   Everything started is stopped at the end.
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/d97"))
import bench as d97  # noqa: E402
import qtractor_rig as qr  # noqa: E402

d97.UNIT = "rigd-d113"
RATE = 48000
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]
LOG = Path.home() / ".config/TONE3000/TONE3000.log"
PCS = [34, 33, 36, 35, 37, 0, 1, 3, 5, 18]  # rig.py show: banks 0-3's presets (D109's)
CCS = [(30, 127), (30, 0), (31, 127), (31, 0)]  # delay / chorus on and off, CCs alone
MODES = {"1080p30": (1920, 1080, 30), "720p60": (1280, 720, 60)}
WS_PORT = 4466
KBPS = 7000


# ---------------------------------------------------------------- measuring
class Top(d97.Top):
    """D97's pw-top reader, keeping OBS's node and this bench's nodes too."""

    def run(self):
        for line in self.proc.stdout:
            p = line.split()
            if p[:2] == ["S", "ID"]:
                with self.lock:
                    if self.table:
                        self.rows.append((time.monotonic() - self.t0, self.table))
                    self.table = {}
                continue
            if len(p) < 10 or not p[1].isdigit():
                continue
            name = line[line.index("OBS Studio"):].strip() if "OBS Studio" in line else p[-1]
            if not (name.startswith(("rigd", "d113-", "alsa_input.hw_USB", "alsa_output.usb-Focusrite"))
                    or "OBS" in name or "obs" in name):
                continue

            def num(s, f=float):
                try:
                    return f(s)
                except ValueError:
                    return float("nan") if f is float else 0
            with self.lock:
                self.table[name] = {"err": num(p[8], int), "bq": num(p[7]), "wq": num(p[6]), "q": num(p[2], int)}


def cpu_s(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError, TypeError):
        return None


def tree_cpu_s(pid):
    """CPU seconds of a process and every descendant still running (OBS's CEF helpers, sway's Xwayland)."""
    total, todo, seen = 0.0, [int(pid)], set()
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        total += cpu_s(p) or 0.0
        try:
            todo += [int(c) for t in Path(f"/proc/{p}/task").iterdir()
                     for c in (t / "children").read_text().split()]
        except OSError:
            pass
    return total


def tree_by_name(pid):
    """{process name: CPU seconds} over a process tree: OBS's own process against its CEF helpers."""
    out, todo, seen = {}, [int(pid)], set()
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        try:
            name = Path(f"/proc/{p}/comm").read_text().strip()
        except OSError:
            continue
        out[name] = out.get(name, 0.0) + (cpu_s(p) or 0.0)
        try:
            todo += [int(c) for t in Path(f"/proc/{p}/task").iterdir() for c in (t / "children").read_text().split()]
        except OSError:
            pass
    return out


def gpu_ns():
    """{engine: ns} summed over every DRM client (deduplicated by client id), and {pid: {engine: ns}}."""
    tot, per, seen = {}, {}, set()
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            fds = list((proc / "fdinfo").iterdir())
        except OSError:
            continue
        for fd in fds:
            try:
                text = fd.read_text()
            except OSError:
                continue
            if "drm-client-id" not in text:
                continue
            kv = dict(l.split(":", 1) for l in text.splitlines() if ":" in l)
            cid = kv.get("drm-client-id", "").strip()
            if cid in seen:
                continue
            seen.add(cid)
            for k, v in kv.items():
                if k.startswith("drm-engine-") and not k.startswith("drm-engine-capacity") and v.strip().endswith("ns"):
                    e = k[len("drm-engine-"):]
                    ns = int(v.split()[0])
                    tot[e] = tot.get(e, 0) + ns
                    per.setdefault(int(proc.name), {})[e] = per.get(int(proc.name), {}).get(e, 0) + ns
    return tot, per


def driver_of(node="rigd-front"):
    """Which driver node runs `node`, from one pw-top -b table (D109's: followers print after their driver)."""
    try:
        out = subprocess.run(["pw-top", "-b", "-n", "2"], capture_output=True, text=True, timeout=8).stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    drv, found = None, None
    for line in out.splitlines():
        p = line.split()
        if len(p) < 10 or not p[1].isdigit():
            continue
        if p[-2] not in ("+", "="):
            drv = p[-1]
        elif p[-1] == node:
            found = drv
    return found


def pipewire_pids():
    return [int(x) for x in d97.sh("pgrep", "-x", "pipewire").split()] + [int(x) for x in d97.sh("pgrep", "-x", "wireplumber").split()]


# ---------------------------------------------------------------- OBS as code
def media(path, name, hw=False):
    return {"id": "ffmpeg_source", "name": name, "settings": {"local_file": str(path), "looping": True,
            "hw_decode": hw, "restart_on_activate": False, "close_when_inactive": False, "clear_on_media_end": False}}


def scenes(w, h, fps, files):
    """The scene collection (obs-studio/basic/scenes/D113.json) from a scenes spec: what GuitarMood would
    generate from angles.json. Positions are in canvas pixels; the PiP and the overlay scale with the canvas."""
    k = w / 1920

    def item(i, name, x=0, y=0, bw=None, bh=None):
        return {"name": name, "id": i, "visible": True, "locked": False, "pos": {"x": x, "y": y}, "rot": 0.0,
                "scale": {"x": 1.0, "y": 1.0}, "align": 5, "bounds_type": 2, "bounds_align": 0,
                "bounds": {"x": float(bw or w), "y": float(bh or h)}, "crop_left": 0, "crop_top": 0,
                "crop_right": 0, "crop_bottom": 0}
    sources = [
        media(files["wide"], "CAMERA WIDE (BRIO stand-in: MJPEG file)"),
        media(files["fret"], "CAMERA FRETBOARD (iPhone stand-in: H.264 file)", hw=True),
        {"id": "browser_source", "name": "OVERLAY (GuitarMood page)",
         "settings": {"is_local_file": True, "local_file": str(files["overlay"]), "width": 1920, "height": 1080,
                      "fps_custom": False, "reroute_audio": False, "shutdown": False, "restart_when_active": False}},
        {"id": "jack_output_capture", "name": "D113 Rig", "settings": {"startjack": False, "channels": 2}},
        {"id": "text_ft2_source_v2", "name": "LOWER THIRD",
         "settings": {"text": "THIS DYING SOUL\nDream Theater · JP70 seven-string · rig: Train of Thought",
                      "font": {"face": "Monospace", "size": int(56 * k), "style": "Bold", "flags": 1},
                      "drop_shadow": True, "outline": False}},
    ]
    playing = {"id": "scene", "name": "PLAYING", "settings": {"items": [
        item(1, sources[0]["name"]),
        item(2, sources[1]["name"], x=w - 476 * k, y=36 * k, bw=440 * k, bh=248 * k),
        item(3, sources[2]["name"]),
        item(4, sources[3]["name"])]}}
    performance = {"id": "scene", "name": "PERFORMANCE", "settings": {"items": [
        item(1, sources[0]["name"]),
        item(2, sources[4]["name"], x=72 * k, y=h - 220 * k, bw=1100 * k, bh=150 * k),
        item(3, sources[3]["name"])]}}
    return {"name": "D113", "current_scene": "PLAYING", "current_program_scene": "PLAYING",
            "scene_order": [{"name": "PLAYING"}, {"name": "PERFORMANCE"}], "sources": sources + [playing, performance],
            "groups": [], "transitions": [], "current_transition": "Cut", "transition_duration": 0,
            "quick_transitions": [], "saved_projectors": [], "preview_locked": False, "scaling_enabled": False}


def write_obs_config(cfg, out, mode, files, password):
    w, h, fps = MODES[mode]
    o = cfg / "obs-studio"
    (o / "basic/profiles/D113").mkdir(parents=True, exist_ok=True)
    (o / "basic/scenes").mkdir(parents=True, exist_ok=True)
    (o / "plugin_config/obs-websocket").mkdir(parents=True, exist_ok=True)
    (o / "global.ini").write_text(f"[General]\nMaxLogs=10\nEnableAutoUpdates=false\nBrowserHWAccel=true\n\n[Video]\nRenderer=OpenGL\n\n"
                                  f"[Locations]\nConfiguration={cfg}\nSceneCollections={cfg}\nProfiles={cfg}\nPluginManagerSettings={cfg}\n")
    (o / "user.ini").write_text("[General]\nPre19Defaults=false\nPre21Defaults=false\nPre23Defaults=false\nPre24.1Defaults=false\n"
                                "ConfirmOnExit=false\nFirstRun=true\n\n[BasicWindow]\nPreviewEnabled=true\nSysTrayEnabled=false\n\n"
                                "[Basic]\nProfile=D113\nProfileDir=D113\nSceneCollection=D113\nSceneCollectionFile=D113.json\n"
                                "ConfigOnNewProfile=false\n")
    rec = out / "rec"
    rec.mkdir(exist_ok=True)
    (o / "basic/profiles/D113/basic.ini").write_text(
        f"[General]\nName=D113\n\n[Video]\nBaseCX={w}\nBaseCY={h}\nOutputCX={w}\nOutputCY={h}\nFPSType=1\nFPSInt={fps}\n"
        f"ScaleType=bicubic\nColorFormat=NV12\nColorSpace=709\nColorRange=Partial\n\n[Audio]\nSampleRate=48000\nChannelSetup=Stereo\n\n"
        f"[Output]\nMode=Advanced\n\n[AdvOut]\nRecType=Standard\nRecFilePath={rec}\nRecFormat2=hybrid_mp4\n"
        f"RecEncoder=ffmpeg_vaapi_tex\nRecTracks=1\nTrackIndex=1\nEncoder=obs_x264\nRecAudioEncoder=ffmpeg_aac\n"
        f"Track1Bitrate=160\n")
    (o / "basic/profiles/D113/recordEncoder.json").write_text(json.dumps(
        {"vaapi_device": "/dev/dri/renderD128", "rate_control": "CBR", "bitrate": KBPS, "keyint_sec": 2, "profile": 100, "bf": 0}))
    (o / "basic/scenes/D113.json").write_text(json.dumps(scenes(w, h, fps, files), indent=1))
    (o / "plugin_config/obs-websocket/config.json").write_text(json.dumps(
        {"alerts_enabled": False, "auth_required": True, "first_load": False, "server_enabled": True,
         "server_password": password, "server_port": WS_PORT}))


def make_test_files(dir_):
    """Two cameras as files: the BRIO's 1080p30 MJPEG (what its V4L2 node gives OBS) and the iPhone's 1080p30
    H.264 (what Moblin sends over SRT), 60 s of moving test pattern each, looped by OBS."""
    files = {"wide": dir_ / "cam-wide-mjpeg.mkv", "fret": dir_ / "cam-fret-h264.mp4", "overlay": HERE / "overlay.html"}
    if not files["wide"].exists():
        subprocess.run(["nice", "-n", "19", "ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=1920x1080:rate=30:duration=60", "-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj422p",
                        str(files["wide"])], check=True)
    if not files["fret"].exists():
        subprocess.run(["nice", "-n", "19", "ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "mandelbrot=size=1920x1080:rate=30", "-t", "60", "-c:v", "libx264", "-preset", "veryfast",
                        "-b:v", "8M", "-pix_fmt", "yuv420p", "-g", "60", str(files["fret"])], check=True)
    return files


class Obs:
    """obs-websocket v5, the requests GuitarMood would send."""

    def __init__(self, password):
        from websockets.sync.client import connect
        for _ in range(120):
            try:
                self.ws = connect(f"ws://127.0.0.1:{WS_PORT}", subprotocols=["obswebsocket.json"], open_timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("obs-websocket never answered")
        hello = json.loads(self.ws.recv())["d"]
        a = hello["authentication"]
        secret = base64.b64encode(hashlib.sha256((password + a["salt"]).encode()).digest()).decode()
        auth = base64.b64encode(hashlib.sha256((secret + a["challenge"]).encode()).digest()).decode()
        self.ws.send(json.dumps({"op": 1, "d": {"rpcVersion": 1, "authentication": auth, "eventSubscriptions": 0}}))
        assert json.loads(self.ws.recv())["op"] == 2
        self.n, self.lock = 0, threading.Lock()

    def req(self, kind, data=None):
        with self.lock:
            self.n += 1
            rid = str(self.n)
            self.ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": rid, "requestData": data or {}}}))
            while True:
                m = json.loads(self.ws.recv())
                if m["op"] == 7 and m["d"]["requestId"] == rid:
                    st = m["d"]["requestStatus"]
                    return m["d"].get("responseData") or {}, st

    def close(self):
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass


def start_sway(out):
    before = set(os.listdir(os.environ["XDG_RUNTIME_DIR"]))
    conf = out / "sway.conf"
    conf.write_text("output HEADLESS-1 resolution 1920x1080@60Hz\ndefault_border none\n")
    env = dict(os.environ, WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1", WLR_RENDERER="gles2")
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("DISPLAY", None)
    p = subprocess.Popen(["sway", "-c", str(conf)], env=env, stdout=open(out / "sway.log", "w"), stderr=subprocess.STDOUT,
                         start_new_session=True)
    for _ in range(50):
        new = [n for n in set(os.listdir(os.environ["XDG_RUNTIME_DIR"])) - before if n.startswith("wayland-") and not n.endswith(".lock")]
        if new:
            return p, new[0]
        time.sleep(0.2)
    p.terminate()
    raise RuntimeError("headless sway gave no socket")


def stop(p, sig=signal.SIGTERM, wait=15):
    if p is None or p.poll() is not None:
        return
    try:
        os.killpg(p.pid, sig)
    except (ProcessLookupError, PermissionError):
        p.send_signal(sig)
    try:
        p.wait(wait)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait(5)


def obs_log_stats(text):
    out = {}
    for line in text.splitlines():
        l = line.split(": ", 1)[-1] if ": " in line else line
        if "skipped frames due to encoding lag" in l:
            out["encoding_lag_skipped"] = l.split(":")[-1].strip()
        elif "lagged frames due to rendering lag/stalls" in l:
            out["render_lagged"] = l.split(":")[-1].strip()
        elif "Total frames output" in l:
            out["total_frames_output"] = l.split(":")[-1].strip()
        elif "Total drawn frames" in l:
            out["total_drawn_frames"] = l.split(":")[-1].strip()
        elif "[FFmpeg VAAPI encoder" in l or "ffmpeg_vaapi" in l.lower() and "init" in l.lower():
            out.setdefault("encoder_lines", []).append(l.strip()[:160])
        elif "error" in l.lower() or "failed" in l.lower():
            out.setdefault("errors", []).append(l.strip()[:200])
    if "errors" in out:
        out["errors"] = out["errors"][:30]
    return out


# ---------------------------------------------------------------- the run
def main():
    args = sys.argv[1:]
    every = 10.0
    mode = args[args.index("--obs") + 1] if "--obs" in args else "none"
    tag = args[args.index("--tag") + 1] if "--tag" in args else ""
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--obs", "--tag"))]
    out, seconds = Path(pos[0]), int(pos[1])
    q = qr.QUANTUM
    out.mkdir(parents=True, exist_ok=True)
    me = {str(os.getpid()), str(os.getppid())}
    busy = {k: "\n".join(l for l in v.splitlines() if l.split(maxsplit=1)[0] not in me)
            for k, v in d97.owner_busy().items()}
    busy = {k: v for k, v in busy.items() if v}
    if d97.sh("pgrep", "-x", "obs").strip():
        busy["obs"] = d97.sh("pgrep", "-a", "obs")
    if busy:
        sys.exit(f"something else runs the rig or OBS, not starting: {busy}")
    run = f"q{q}-{seconds}s-obs-{mode}" + (f"-{tag}" if tag else "")
    di = np.concatenate([d97.read_wav(p)[0][:, 0] for p in DIS]).astype(np.float32)
    wav = out / f"loop-{run}.wav"
    total = seconds + 90
    d97.write_wav(wav, np.tile(di, int(total * RATE / len(di)) + 1)[: int(total * RATE)])
    rigd = Path.home() / "Projects/fcb1010-biasfx2/.claude/worktrees/linux-wine-support/rig-host/target/release/rigd"
    cfg = json.loads(d97.LIVE_CFG.read_text())
    cfg["record_dir"] = str(out / "takes")
    (out / "rigd").mkdir(exist_ok=True)
    cfg_path = out / "rigd/config.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    summary = {"run": run, "q": q, "seconds": seconds, "obs": mode, "pc_every_s": every, "rigd": str(rigd),
               "temp_start": d97.temp(), "load1_start": os.getloadavg()[0], "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    procs, sway, obs_p, obs = [], None, None, None
    top = Top()
    top.start()
    samples, obs_stats, stop_s = [], [], threading.Event()
    sent = []
    obs_cfg = out / "obscfg"
    try:
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={d97.UNIT}",
                        f"--setenv=PIPEWIRE_QUANTUM={q}/48000", str(rigd), "run", str(cfg_path), "--silent"], check=True)
        d97.wait_port("rigd-bus:out_l")
        d97.wait_port("rigd-harmony:out_l")
        time.sleep(6)
        for a, b in d97.links():
            if b in ("rigd-front:in", "rigd-bus:di"):
                d97.sh("pw-link", "-d", a, b)
        port = None
        for _ in range(40):
            if port := qr.qtractor_port():
                break
            time.sleep(0.25)
        summary["fcb_port"] = port
        lat = f"{q}/48000"
        clock = subprocess.Popen(["pw-record", "--channels", "2", "--channel-map", "AUX0,AUX1", "--format", "f32",
                                  "--latency", lat, "--raw", "-P", "{ node.name = d113-clock node.autoconnect = false }", "-"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(clock)
        d97.wait_port("d113-clock:input_AUX0", "-i")
        d97.sh("pw-link", "alsa_input.hw_USB_0:capture_AUX0", "d113-clock:input_AUX0")
        d97.sh("pw-link", "rigd-bus:out_l", "d113-clock:input_AUX1")
        if mode != "none":
            files = make_test_files(out.parent if out.parent.name else out)
            password = secrets.token_urlsafe(18)
            if obs_cfg.exists():
                shutil.rmtree(obs_cfg)
            write_obs_config(obs_cfg, out, mode, files, password)
            sway, sock = start_sway(out)
            summary["sway_socket"] = sock
            env = dict(os.environ, XDG_CONFIG_HOME=str(obs_cfg), WAYLAND_DISPLAY=sock, QT_QPA_PLATFORM="wayland",
                       PIPEWIRE_QUANTUM=f"{q}/48000", PIPEWIRE_LATENCY=f"{q}/48000")
            env.pop("DISPLAY", None)
            obs_p = subprocess.Popen(["obs", "--disable-shutdown-check", "--disable-updater", "--multi",
                                      "--profile", "D113", "--collection", "D113", "--scene", "PLAYING"],
                                     env=env, stdout=open(out / f"obs-stdout-{run}.log", "w"), stderr=subprocess.STDOUT,
                                     start_new_session=True)
            obs = Obs(password)
            time.sleep(3)
            ver, _ = obs.req("GetVersion")
            summary["obs_version"] = {k: ver.get(k) for k in ("obsVersion", "obsWebSocketVersion", "rpcVersion", "platform")}
            summary["obs_ws_listen"] = [l.split()[3] for l in d97.sh("ss", "-ltn").splitlines() if f":{WS_PORT}" in l]
            # OBS's JACK client: link the rig's bus into it (OBS never links its JACK ports itself, D36)
            jack_in = []
            for _ in range(40):
                jack_in = sorted(l for l in d97.sh("pw-link", "-i").splitlines() if "D113 Rig" in l)
                if len(jack_in) >= 2:
                    break
                time.sleep(0.25)
            summary["obs_jack_ports"] = jack_in
            if len(jack_in) >= 2:
                d97.sh("pw-link", "rigd-bus:out_l", jack_in[0])
                d97.sh("pw-link", "rigd-bus:out_r", jack_in[1])
            items, st = obs.req("GetSceneItemList", {"sceneName": "PLAYING"})
            summary["obs_scene_items"] = [i.get("sourceName") for i in items.get("sceneItems", [])]
            time.sleep(4)
            for name in ("PLAYING", "PERFORMANCE"):
                obs.req("SetCurrentProgramScene", {"sceneName": name})
                time.sleep(1.5)
                shot, st = obs.req("GetSourceScreenshot", {"sourceName": name, "imageFormat": "png", "imageWidth": 1280})
                if shot.get("imageData"):
                    (out / f"obs-{name.lower()}-{mode}.png").write_bytes(base64.b64decode(shot["imageData"].split(",", 1)[1]))
            obs.req("SetCurrentProgramScene", {"sceneName": "PLAYING"})
            r, st = obs.req("StartRecord")
            summary["start_record"] = st
            time.sleep(3)
        play = subprocess.Popen(["pw-play", "--latency", lat, "-P", "{ node.name = d113-play node.autoconnect = false }",
                                 str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(play)
        d97.wait_port("d113-play:output_MONO")
        for dst in ("rigd-front:in", "rigd-bus:di"):
            d97.sh("pw-link", "d113-play:output_MONO", dst)
        time.sleep(4)
        summary["driver"] = driver_of()
        rigd_pid = d97.sh("systemctl", "--user", "show", "-p", "MainPID", "--value", d97.UNIT).strip()
        pw = pipewire_pids()
        watched = {"rigd": [rigd_pid], "pipewire+wireplumber": pw}
        if obs_p:
            watched["obs (+CEF helpers)"] = [obs_p.pid]
            watched["sway (headless)"] = [sway.pid]

        def cpu_now():
            return {k: sum(tree_cpu_s(p) if k.startswith(("obs", "sway")) else (cpu_s(p) or 0.0) for p in v)
                    for k, v in watched.items()}

        def sampler():
            t0 = time.monotonic()
            while not stop_s.wait(5):
                samples.append((round(time.monotonic() - t0, 1), d97.temp(), round(d97.mhz()), os.getloadavg()[0]))
                if obs:
                    try:
                        s, _ = obs.req("GetStats")
                        rs, _ = obs.req("GetRecordStatus")
                        obs_stats.append({"t": round(time.monotonic() - t0, 1), **{k: s.get(k) for k in (
                            "cpuUsage", "memoryUsage", "activeFps", "averageFrameRenderTime", "renderSkippedFrames",
                            "renderTotalFrames", "outputSkippedFrames", "outputTotalFrames")},
                            "recording": rs.get("outputActive"), "rec_bytes": rs.get("outputBytes")})
                    except Exception as e:  # noqa: BLE001
                        obs_stats.append({"t": round(time.monotonic() - t0, 1), "error": str(e)[:120]})
        log = open(LOG, errors="replace")
        log.seek(0, 2)
        loaded = 0
        T0, c0, g0, m0 = top.now(), cpu_now(), gpu_ns(), time.monotonic()
        n0 = tree_by_name(obs_p.pid) if obs_p else {}
        threading.Thread(target=sampler, daemon=True).start()
        k = 0
        scene_i = 0
        nxt = time.monotonic() + every / 2
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if time.monotonic() >= nxt and port:
                if k % 2 == 0:
                    pc = PCS[(k // 2) % len(PCS)]
                    subprocess.run(["aseqsend", "-p", port, "C0", f"{pc:02X}"], check=True)
                    sent.append((round(top.now() - T0, 2), "pc", pc))
                    if obs:  # a song's preset change also cuts the scene, as the pedal would
                        scene_i += 1
                        obs.req("SetCurrentProgramScene", {"sceneName": ("PLAYING", "PERFORMANCE")[scene_i % 2]})
                else:
                    cc, v = CCS[(k // 2) % len(CCS)]
                    subprocess.run(["aseqsend", "-p", port, "B0", f"{cc:02X}", f"{v:02X}"], check=True)
                    sent.append((round(top.now() - T0, 2), "cc", f"{cc}={v}"))
                    if obs:  # a highlight marker
                        _, st = obs.req("CreateRecordChapter", {"chapterName": f"mark {k}"})
                        summary.setdefault("chapter_ok", 0)
                        summary["chapter_ok"] += bool(st.get("result"))
                k += 1
                nxt += every / 2
            for line in iter(log.readline, ""):
                loaded += "Loaded preset:" in line
            if play.poll() is not None:
                summary["player_ended_early"] = True
                break
            if obs_p and obs_p.poll() is not None:
                summary["obs_exited_early"] = obs_p.returncode
                break
            time.sleep(0.05)
        T1, c1, g1, m1 = top.now(), cpu_now(), gpu_ns(), time.monotonic()
        n1 = tree_by_name(obs_p.pid) if obs_p else {}
        stop_s.set()
        wall = m1 - m0
        if obs_p:
            summary["obs_cpu_by_process"] = {k: round(100 * (n1[k] - n0.get(k, 0.0)) / wall, 1) for k in n1}
        summary["cpu_pct_of_one_core"] = {k: round(100 * (c1[k] - c0[k]) / wall, 1) for k in c0}
        summary["gpu_busy_pct"] = {e: round(100 * (g1[0].get(e, 0) - g0[0].get(e, 0)) / 1e9 / wall, 1) for e in g1[0]}
        if obs_p:
            mine = [obs_p.pid]
            pg = [int(x) for x in d97.sh("pgrep", "-g", str(obs_p.pid)).split()]
            per0, per1 = g0[1], g1[1]
            summary["gpu_busy_pct_obs"] = {e: round(100 * sum(per1.get(p, {}).get(e, 0) - per0.get(p, {}).get(e, 0)
                                                            for p in set(pg + mine)) / 1e9 / wall, 1)
                                           for e in g1[0]}
        time.sleep(0.5)
        for line in iter(log.readline, ""):
            loaded += "Loaded preset:" in line
        log.close()
        summary["preset_loads_logged"] = loaded
        rows = top.since(T0, T1)
        names = sorted({n for _, t in rows for n in t})

        def err_delta(n):
            v = [t[n]["err"] for _, t in rows if n in t]
            return (v[-1] - v[0]) if len(v) > 1 else None

        def bq(n):
            v = [t[n]["bq"] for _, t in rows if n in t and t[n]["bq"] == t[n]["bq"]]
            return {"mean": round(float(np.mean(v)), 3), "p99": round(float(np.percentile(v, 99)), 3),
                    "max": round(float(np.max(v)), 3)} if v else None
        crit = []
        for _, t in rows:
            try:
                c = t["rigd-front"]["bq"] + max(t[i]["bq"] for i in ("rigd-heavy", "rigd-clean", "rigd-harmony")) \
                    + t["rigd-bus"]["bq"]
            except KeyError:
                continue
            if c == c:
                crit.append(c)
        with open(out / f"pwtop-{run}.csv", "w") as f:
            f.write("t_s,node,err,bq\n" + "".join(f"{tt - T0:.1f},\"{n}\",{v['err']},{v['bq']}\n"
                                                  for tt, t in rows for n, v in sorted(t.items())))
        minutes = (T1 - T0) / 60
        summary["window_s"] = round(T1 - T0, 1)
        summary["err"] = {n: err_delta(n) for n in names}
        summary["xruns_per_min"] = {n: round(v / minutes, 3) for n, v in summary["err"].items() if v is not None}
        summary["bq"] = {n: bq(n) for n in names}
        summary["critical_path"] = {"mean": round(float(np.mean(crit)), 3), "p99": round(float(np.percentile(crit, 99)), 3),
                                    "max": round(float(np.max(crit)), 3), "n": len(crit)} if crit else None
        summary["quant_seen"] = sorted({t[n]["q"] for _, t in rows for n in t if n.startswith("rigd")})
        per_min = {}
        for n in names:
            v = [(tt, t[n]["err"]) for tt, t in rows if n in t]
            if len(v) > 1:
                per_min[n] = [int(b[1] - a[1]) for a, b in zip(v[::60], v[60::60])]
        summary["err_per_minute"] = per_min
        summary["switches"] = {"pc": sum(1 for s in sent if s[1] == "pc"), "cc": sum(1 for s in sent if s[1] == "cc")}
        summary["driver_end"] = driver_of()
        if obs:
            s, _ = obs.req("GetStats")
            summary["obs_final_stats"] = s
            r, st = obs.req("StopRecord")
            summary["rec_file"] = r.get("outputPath")
            time.sleep(2)
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        if obs:
            obs.close()
        stop(obs_p, signal.SIGINT, 20)  # OBS saves and writes its shutdown stats on SIGINT
        stop(sway)
        d97.stop_unit()
        stop_s.set()
        top.proc.terminate()
        shutil.rmtree(out / "takes", ignore_errors=True)
        wav.unlink(missing_ok=True)
    if mode != "none":
        logs = sorted((obs_cfg / "obs-studio/logs").glob("*.txt"))
        if logs:
            text = logs[-1].read_text(errors="replace")
            (out / f"obs-log-{run}.txt").write_text(text)
            summary["obs_log"] = obs_log_stats(text)
        recs = sorted((out / "rec").glob("*"))
        summary["recordings"] = []
        for r in recs:
            pr = d97.sh("ffprobe", "-v", "error", "-count_packets", "-show_entries",
                        "stream=codec_name,width,height,avg_frame_rate,nb_read_packets:format=duration,bit_rate",
                        "-of", "json", str(r), timeout=120)
            try:
                summary["recordings"].append({"file": r.name, "mb": round(r.stat().st_size / 1e6, 1), "probe": json.loads(pr)})
            except ValueError:
                summary["recordings"].append({"file": r.name, "mb": round(r.stat().st_size / 1e6, 1)})
            r.unlink()  # the recording is deleted: only its numbers stay
        shutil.rmtree(obs_cfg, ignore_errors=True)  # holds the bench's one-time websocket password
    journal = d97.sh("journalctl", "--user", "-u", d97.UNIT, "--since", summary["started"], "--no-pager", "-o", "cat")
    (out / f"journal-{run}.txt").write_text(journal)
    summary["journal_lines"] = len(journal.splitlines())
    summary["journal_xrun_lines"] = sum(1 for l in journal.splitlines() if "xrun" in l.lower())
    summary["sent"] = sent
    summary["temp_end"] = d97.temp()
    summary["thermal"] = {"max_c": max((s[1] for s in samples), default=None),
                          "mean_c": round(float(np.mean([s[1] for s in samples])), 1) if samples else None,
                          "mean_mhz": round(float(np.mean([s[2] for s in samples]))) if samples else None,
                          "load1_mean": round(float(np.mean([s[3] for s in samples])), 2) if samples else None}
    with open(out / f"thermal-{run}.csv", "w") as f:
        f.write("t_s,temp_c,mean_mhz,load1\n" + "".join(f"{a},{b},{c},{d}\n" for a, b, c, d in samples))
    if obs_stats:
        keys = sorted({k for s in obs_stats for k in s})
        with open(out / f"obsstats-{run}.csv", "w") as f:
            f.write(",".join(keys) + "\n" + "".join(",".join(str(s.get(k, "")) for k in keys) + "\n" for s in obs_stats))
    with open(out / "runs.jsonl", "a") as f:
        f.write(json.dumps(summary) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("sent", "obs_final_stats")}, indent=1), flush=True)


if __name__ == "__main__":
    main()
