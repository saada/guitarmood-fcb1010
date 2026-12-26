"""D117's measures. All on stereo float arrays at `r` Hz; spectra are power per channel, summed (no mono fold)."""
import numpy as np, soundfile as sf
C = [50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000]
BANDS = {"60-120": (60, 120), "120-250": (120, 250), "250-500": (250, 500), "500-1k": (500, 1000), "1-2k": (1000, 2000), "2-4k": (2000, 4000), "4-6k": (4000, 6000), "6-10k": (6000, 10000)}


def cut(path, a=None, b=None):
    x, r = sf.read(str(path), always_2d=True)
    return (x if a is None else x[int(a * r):int(b * r)]), r


def psd(x, r, n=16384):
    x = x[:, None] if x.ndim == 1 else x
    w = np.hanning(n)[:, None]
    return np.fft.rfftfreq(n, 1 / r), np.mean([(np.abs(np.fft.rfft(x[i:i + n] * w, axis=0)) ** 2).sum(1) for i in range(0, len(x) - n, n // 2)], 0)


def share(f, p, lo, hi): return 10 * np.log10(p[(f >= lo) & (f < hi)].sum() / p[(f >= 100) & (f < 8000)].sum() + 1e-20)
def third(f, p): return np.array([share(f, p, c / 2 ** (1 / 6), c * 2 ** (1 / 6)) for c in C])
def bands(f, p): return {k: round(float(share(f, p, *v)), 1) for k, v in BANDS.items()}


def err(a, b, lo=100, hi=6300):
    d = a - b; s = np.array([lo <= c <= hi for c in C]); d = d - d[s].mean()
    return float(np.sqrt((d[s] ** 2).mean())), d


def dynamics(x, r):
    """crest (sample peak / rms), and the spread p95 - p50 / p95 - p10 of 50 ms rms: compression."""
    y = x if x.ndim > 1 else x[:, None]
    n = int(.05 * r); e = np.sqrt((y[:len(y) // n * n].reshape(-1, n, y.shape[1]) ** 2).mean((1, 2))); d = 20 * np.log10(e + 1e-9)
    rms = np.sqrt((y ** 2).mean())
    return dict(crest=round(20 * np.log10(abs(y).max() / rms), 1), p95_50=round(np.percentile(d, 95) - np.percentile(d, 50), 1), p95_10=round(np.percentile(d, 95) - np.percentile(d, 10), 1))


def width(x, r):
    """side/mid in dB and L/R correlation, per region."""
    f = np.fft.rfftfreq(len(x), 1 / r); L, R = np.fft.rfft(x, axis=0).T; o = {}
    for k, (lo, hi) in {"all": (100, 8000), "low": (60, 250), "mid": (250, 2000), "high": (2000, 8000)}.items():
        s = (f >= lo) & (f < hi); l, q = L[s], R[s]
        o[k] = (round(10 * np.log10((abs(l - q) ** 2).sum() / (abs(l + q) ** 2).sum()), 1), round(float((l * q.conj()).real.sum() / np.sqrt((abs(l) ** 2).sum() * (abs(q) ** 2).sum())), 2))
    return o


def flat(x, r, lo=1000, hi=5000, n=4096):
    """Harmonic density: spectral flatness (dB, 0 = noise) in lo-hi, median over loud frames."""
    m = x[:, 0] if x.ndim > 1 else x; w = np.hanning(n); f = np.fft.rfftfreq(n, 1 / r); s = (f >= lo) & (f < hi)
    P = np.array([np.abs(np.fft.rfft(m[i:i + n] * w)) ** 2 for i in range(0, len(m) - n, n)])[:, s]; e = P.sum(1); P = P[e > np.percentile(e, 40)]
    return round(float(np.median(10 * np.log10(np.exp(np.log(P + 1e-20).mean(1)) / P.mean(1)))), 1)
