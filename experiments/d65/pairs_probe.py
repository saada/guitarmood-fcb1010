# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""The DI's close onset pairs (< 65 ms): strength, RMS rise and pitch of each side. A real second note
rises in level and often changes pitch; a double trigger is weak, doesn't rise, same pitch."""
import sys

import numpy as np

sys.path.insert(0, sys.argv[1])
import coach  # noqa: E402
import librosa  # noqa: E402

y = coach.load_audio(sys.argv[2])
n = coach.notes_of(y, coach.DI_MIN_GAP)
t, s, m = n["times"], n["strength"], n["midi"]
rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=coach.HOP)[0]
db = 20 * np.log10(rms + 1e-9)
fr = lambda x: int(round(x * coach.SR / coach.HOP))  # noqa: E731
b = fr(0.03)
rise = np.array([db[fr(x): fr(x) + fr(0.06) + 1].max() - db[max(0, fr(x) - b): max(1, fr(x) - 1)].mean() for x in t])
ioi = np.diff(t)
close = np.where(ioi < 0.065)[0]
print("onsets", len(t), "close pairs", len(close), "secs", round(len(y) / coach.SR, 1))
first_strength = s[close]
second_strength = s[close + 1]
print("strength 1st/2nd medians", np.median(first_strength).round(2), np.median(second_strength).round(2))
print("which side is weaker: 1st", int((first_strength < second_strength).sum()), "2nd", int((second_strength < first_strength).sum()))
weak = np.where(first_strength < second_strength, close, close + 1)
strong = np.where(first_strength < second_strength, close + 1, close)
print("rise dB weak side quartiles", np.percentile(rise[weak], [25, 50, 75]).round(1).tolist(),
      "strong side", np.percentile(rise[strong], [25, 50, 75]).round(1).tolist())
print("rise dB of lone onsets", np.percentile(np.delete(rise, np.union1d(close, close + 1)), [25, 50, 75]).round(1).tolist())
print("same pitch class in pair", round(float(np.mean(m[close] % 12 == m[close + 1] % 12)), 2))
print("weak/strong strength ratio quartiles", np.percentile(s[weak] / s[strong], [25, 50, 75]).round(2).tolist())
print("pair gap ms quartiles", np.percentile(ioi[close] * 1000, [25, 50, 75]).round(1).tolist())
