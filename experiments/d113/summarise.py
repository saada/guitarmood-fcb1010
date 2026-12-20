"""D113: runs.jsonl (bench.py) -> obs-soak.csv, one row per run.

  python3 experiments/d113/summarise.py RUNS_DIR OUT_CSV
"""
import csv
import json
import sys
from pathlib import Path


def frac(text):
    """'12/18000 (0.1%)' -> (12, 18000)."""
    try:
        a, b = text.split("(")[0].strip().split("/")
        return int(a), int(b)
    except (AttributeError, ValueError):
        return None, None


def row(s):
    err, bq, cpu, gpu = s.get("err", {}), s.get("bq", {}), s.get("cpu_pct_of_one_core", {}), s.get("gpu_busy_pct", {})
    drv = "alsa_input.hw_USB_0"
    rigd_err = sum(v or 0 for k, v in err.items() if k.startswith("rigd"))
    obs_node = next((k for k in err if "OBS Studio" in k), None)
    cp = s.get("critical_path") or {}
    log = s.get("obs_log") or {}
    enc_skip, enc_tot = frac(log.get("encoding_lag_skipped"))
    lag, lag_tot = frac(log.get("render_lagged"))
    fin = (s.get("obs_final_stats") or {})
    rec = (s.get("recordings") or [{}])[0].get("probe", {}) if s.get("recordings") else {}
    vs = next((x for x in rec.get("streams", []) if x.get("codec_name") == "h264"), {})
    mins = s["window_s"] / 60
    return {
        "run": s["run"], "obs": s["obs"], "window_s": s["window_s"], "driver": s.get("driver"),
        "pc": s["switches"]["pc"], "cc": s["switches"]["cc"], "preset_loads": s.get("preset_loads_logged"),
        "driver_err": err.get(drv), "driver_xruns_per_min": round((err.get(drv) or 0) / mins, 2),
        "rigd_err": rigd_err, "rigd_err_by_node": " ".join(f"{k.split('-')[1]}={v}" for k, v in sorted(err.items()) if k.startswith("rigd")),
        "obs_node_err": err.get(obs_node) if obs_node else "",
        "crit_bq_mean": cp.get("mean"), "crit_bq_p99": cp.get("p99"), "crit_bq_max": cp.get("max"),
        "rigd_cpu_pct": cpu.get("rigd"), "obs_cpu_pct": cpu.get("obs (+CEF helpers)", ""),
        "obs_main_cpu_pct": (s.get("obs_cpu_by_process") or {}).get("obs", ""),
        "cef_cpu_pct": (s.get("obs_cpu_by_process") or {}).get("obs-browser-pag", ""),
        "sway_cpu_pct": cpu.get("sway (headless)", ""), "pipewire_cpu_pct": cpu.get("pipewire+wireplumber"),
        "gpu_render_pct": gpu.get("render"), "gpu_video_pct": gpu.get("video"),
        "obs_render_skipped": fin.get("renderSkippedFrames", ""), "obs_render_total": fin.get("renderTotalFrames", ""),
        "obs_output_skipped": fin.get("outputSkippedFrames", ""), "obs_output_total": fin.get("outputTotalFrames", ""),
        "obs_frame_ms": round(fin["averageFrameRenderTime"], 2) if fin.get("averageFrameRenderTime") else "",
        "log_encoding_lag_skipped": enc_skip if enc_skip is not None else "", "log_render_lagged": lag if lag is not None else "",
        "log_frames_total": lag_tot or enc_tot or "",
        "rec_frames": vs.get("nb_read_packets", ""), "rec_s": round(float(rec["format"]["duration"]), 1) if rec.get("format") else "",
        "rec_mbps": round(int(rec["format"]["bit_rate"]) / 1e6, 2) if rec.get("format") else "",
        "chapters": s.get("chapter_ok", ""),
        "temp_mean_c": s["thermal"]["mean_c"], "temp_max_c": s["thermal"]["max_c"], "mhz_mean": s["thermal"]["mean_mhz"],
        "load1_mean": s["thermal"]["load1_mean"], "journal_xrun_lines": s.get("journal_xrun_lines"),
    }


def main():
    runs = [json.loads(l) for l in (Path(sys.argv[1]) / "runs.jsonl").read_text().splitlines() if l.strip()]
    rows = [row(s) for s in runs]
    with open(sys.argv[2], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
