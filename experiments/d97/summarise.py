"""D97's tables from the bench's raw files: runs.jsonl (bench.py), pc-*.csv (pc_bench.py), knob-path.csv
(knob_bench.py) -> xruns.csv, guitar-port.csv, preset-switch.csv, knob-path-summary.csv, round-trip.csv.

  python3 experiments/d97/summarise.py
"""
import csv
import json
import statistics as st
from pathlib import Path

HERE = Path(__file__).parent
NODES = ("rigd-front", "rigd-heavy", "rigd-clean", "rigd-harmony", "rigd-bus", "alsa_input.hw_USB_0")


def write(name, rows):
    with open(HERE / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {name} ({len(rows)} rows)")


runs = [json.loads(l) for l in open(HERE / "runs.jsonl")]
xr, gp = [], []
for r in runs:
    mins = (r.get("steady_s") or 0) / 60
    row = {"run": r["run"], "started": r["started"], "quantum": r["q"], "window_s": r.get("steady_s"),
           "recording_load": r["load"], "load1_mean": r["thermal"]["load1_mean"], "temp_mean_c": r["thermal"]["mean_c"],
           "temp_max_c": r["thermal"]["max_c"], "mhz_mean": r["thermal"]["mean_mhz"],
           "obs_take_s": r.get("obs_take_s"), "obs_take_peak_dbfs": r.get("obs_take_peak_dbfs")}
    for n in NODES:
        e = (r.get("err") or {}).get(n)
        row[f"xruns_{n}"] = e
    worst = max((v for k, v in (r.get("err") or {}).items() if k.startswith("rigd")), default=0)
    row["xruns_per_min_worst_rigd_node"] = round(worst / mins, 1) if mins else None
    for n in NODES[:5]:
        b = (r.get("bq") or {}).get(n)
        row[f"bq_{n}_mean"], row[f"bq_{n}_p99"], row[f"bq_{n}_max"] = b if b else (None, None, None)
    xr.append(row)
    lat = (r.get("latency_reported") or {}).get("rigd-front:in") or []
    out = next((x for x in lat if x["direction"] == "Output"), {})
    gp.append({"run": r["run"], "quantum": r["q"], "config_guitar_ports": " | ".join(r["guitar_ports"]),
               "linked": " | ".join(r.get("guitar_links", [])), "rigd_says": (r.get("journal") or [""])[-1],  # older runs also caught the run before's lines
               "split_behind_raw_samples": r["split_behind_raw"]["samples"], "corr": r["split_behind_raw"]["corr"],
               "level_split_minus_raw_db": r["split_behind_raw"]["level_diff_db"],
               "reported_capture_at_rigd_front_in": f"{out.get('maxQuantum')} Q + {out.get('maxRate')} samples" if out else None,
               "front_lag_samples_minus_1q_bench": (r["stage_lags"]["rigd-front:out_l"]["median"] - r["q"])
               if r.get("stage_lags") else None,
               "limiter_samples": (r["stage_lags"]["rigd-bus:out_l"]["median"] - r["stage_lags"]["rigd-heavy:out_l"]["median"])
               if r.get("stage_lags") else None})
write("xruns.csv", xr)
write("guitar-port.csv", gp)

pc = []
for f in ("pc-ab-1.csv", "pc-abc-2.csv"):
    rows = list(csv.DictReader(open(HERE / f)))
    for mode in dict.fromkeys(r["mode"] for r in rows):
        for kind in ("switch", "same"):
            sel = [r for r in rows if r["mode"] == mode and r["kind"] == kind]
            row = {"file": f, "loop": mode, "kind": kind, "n": len(sel)}
            for k in ("first_log_ms", "loaded_ms", "last_model_prepared_ms"):
                v = sorted(float(r[k]) for r in sel if r.get(k))
                if v:
                    row[f"{k}_median"], row[f"{k}_p90"] = round(st.median(v), 1), v[int(0.9 * (len(v) - 1))]
            idle = [r for r in rows if r["mode"] == mode and r["kind"] == "idle-cpu"]
            row["main_thread_cpu_pct"] = " / ".join(r.get("main_cpu_pct") or "" for r in idle) or None
            row["main_wakeups_per_s"] = " / ".join(r["main_wakeups_per_s"] for r in idle)
            row["load1"] = " / ".join(str(round(float(r["load1"]), 1)) for r in idle)
            pc.append(row)
write("preset-switch.csv", pc)

kp = list(csv.DictReader(open(HERE / "knob-path.csv")))
ks = []
for path in ("before", "after", "reload"):
    sel = [r for r in kp if r["path"] == path]
    row = {"path": path, "n": len(sel)}
    for k in ("first_heard_after_first_move_ms", "release_to_kept_ms", "write_ms", "previews_heard"):
        v = sorted(float(r[k]) for r in sel if r.get(k))
        if v:
            row[f"{k}_median"], row[f"{k}_max"] = round(st.median(v), 1), v[-1]
    ks.append(row)
write("knob-path-summary.csv", ks)

# Guitar in -> speakers out, PipeWire's model (1.5 Q each way, measured on the ports) + the rig's measured
# lag (front 14, whammy 96, limiter 64 samples) + 1 ms converters (assumed), with the split's extra quantum.
rt = []
for q in (512, 256):
    for guitar, whammy in (("JP70", 0), ("Boden (whammy at rest)", 96)):
        for src, extra in (("split (before)", q), ("raw (D97)", 0)):
            ms = (1.5 * q + extra + 14 + whammy + 64 + 1.5 * q) / 48 + 1.0
            rt.append({"quantum": q, "guitar": guitar, "input": src, "round_trip_ms": round(ms, 1)})
write("round-trip.csv", rt)
