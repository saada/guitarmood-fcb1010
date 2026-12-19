"""Both tuners' raw per-hop readings on the owner's real DI (JP70): old (base checkout) vs new.
  python tuner_di.py BASE_SRC NEW_SRC WAV..."""
import importlib.util, math, sys, wave
import numpy as np

def load(src, name):
    sys.path.insert(0, src)
    import guitarmood.tuner as T
    mod = T
    for k in [k for k in sys.modules if k.startswith("guitarmood")]:
        del sys.modules[k]
    sys.path.remove(src)
    return mod

old, new = load(sys.argv[1], "old"), load(sys.argv[2], "new")
for path in sys.argv[3:]:
    sys.path.insert(0, "/home/saada/Projects/fcb1010-biasfx2/.claude/worktrees/agent-a2736ad8a0651d7c5")
    import guitar_match
    x, sr = guitar_match.read_wav(path)
    x = np.asarray(x, np.float64)
    if x.ndim > 1:
        x = x[:, 0] if x.shape[1] < x.shape[0] else x[0]
    assert sr == 48000, sr
    ro = [h for h, _ in old.Estimator().feed(x)]
    rn = [h for h, _ in new.Estimator().feed(x)]
    both = [(a, b) for a, b in zip(ro, rn) if a and b]
    d = [abs(1200 * math.log2(b / a)) for a, b in both]
    big = sum(1 for v in d if v > 50)
    only_new = sum(1 for a, b in zip(ro, rn) if b and not a)
    only_old = sum(1 for a, b in zip(ro, rn) if a and not b)
    # onsets: a hop pitched after >= 3 unpitched hops; how many hops earlier new reads than old
    lead = []
    for i in range(3, len(ro)):
        if ro[i] and not any(ro[i - 3:i]):
            j = i
            while j > 0 and rn[j - 1] and not ro[j - 1]:
                j -= 1
            lead.append((i - j) * old.HOP / sr * 1000)
    print(f"{path.split('/')[-1]}: {len(ro)} hops ({len(ro)*old.HOP/sr:.0f} s); pitched old {sum(1 for a in ro if a)}, new {sum(1 for b in rn if b)}; "
          f"both {len(both)}: |diff| median {np.median(d):.3f} c, p95 {np.percentile(d, 95):.2f} c, >50 c {big}; only new {only_new}, only old {only_old}; "
          f"onsets {len(lead)}, new earlier by median {np.median(lead) if lead else 0:.1f} ms")
    leads = 0
    octave = 0
    for i, (a, b) in enumerate(zip(ro, rn)):
        if a and b and abs(1200 * math.log2(b / a)) > 50:
            if any(ro[j] and abs(1200 * math.log2(rn[i] / ro[j])) < 50 for j in range(i + 1, min(len(ro), i + 9))):
                leads += 1
            if abs(abs(1200 * math.log2(b / a)) - 1200) < 60:
                octave += 1
    print(f"   of the >50 c hops: new reads the note old reads within 8 hops later: {leads}; an octave apart: {octave}")
