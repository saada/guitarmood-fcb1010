# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile", "matplotlib"]
# ///
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, sys.argv[1])
import coach  # noqa: E402

y = coach.load_audio(sys.argv[2])
n = coach.notes_of(y, coach.DI_MIN_GAP)
t, env_t, env = n["times"], n["env_t"], n["env"]
close = np.where(np.diff(t) < 0.065)[0]
pick = close[np.linspace(0, len(close) - 1, 6).astype(int)]
fig, axes = plt.subplots(len(pick), 1, figsize=(11, 2.0 * len(pick)))
for ax, k in zip(axes, pick):
    a, b = t[k] - 0.12, t[k] + 0.25
    i0, i1 = int(a * coach.SR), int(b * coach.SR)
    tt = np.arange(i0, i1) / coach.SR
    ax.plot(tt, y[i0:i1], lw=0.5, color="#555")
    sel = (env_t >= a) & (env_t <= b)
    ax2 = ax.twinx()
    ax2.plot(env_t[sel], env[sel], color="#d33", lw=1)
    for x in t[(t >= a) & (t <= b)]:
        ax.axvline(x, color="#06c", lw=1)
    ax.set_title(f"pair at {t[k]:.2f}s  gap {1000 * (t[k + 1] - t[k]):.0f} ms  midi {n['midi'][k]}/{n['midi'][k + 1]}", fontsize=8)
fig.tight_layout()
fig.savefig(sys.argv[3], dpi=80)
