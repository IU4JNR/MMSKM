"""AFC: CW e RTTY che derivano in frequenza (10 Hz/s = 500 Hz in 50 s). Con AFC acceso si decodifica, spento si perde."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np

from digi_synth import rtty_iq
from test_dsp import keying
from flexcw.bands import all_ranges
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine


def run(kind, rate, afc, secs=50, fs=192000, center=14_085_000):
    cfg = Config()
    cfg.min_spot_snr = 3.0
    cfg.mode_cw, cfg.mode_rtty, cfg.afc = kind == "cw", kind == "rtty", afc
    cfg.bandplan["20m"] = [14000, 14099]
    cfg.bandplan_dig["20m"] = [14070, 14099]
    words, drift = [], []
    eng = SkimmerEngine(fs, center, cfg, lambda ch, w: words.append(w))
    cw, dig, _ = all_ranges(cfg, center, fs)
    eng.set_center(center, cw, dig)
    rng = np.random.default_rng(5)
    n = int(fs * secs)
    t = np.arange(n) / fs
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.3 / np.sqrt(2)
    txt = "CQ CQ DE IU4JNR IU4JNR K "
    y = (rtty_iq(txt * 20, 45.45, fs, 0.0) if kind == "rtty" else keying(txt * 40, 22, fs))[:n]
    t2 = t[:len(y)]
    y = y * np.exp(2j * np.pi * (-5000.0 * t2 + 0.5 * rate * t2 ** 2))
    x[:len(y)] += y
    x = (x * 1e-4).astype(np.complex64)
    for i in range(0, len(x), 4800):
        eng.feed(x[i:i + 4800])
        eng.process_pending()
    snap = eng.snapshot()
    drift = [c["drift"] for c in snap["channels"]]
    return sum(1 for w in words if "IU4JNR" in w), drift


def test_afc_follows_drift():
    for kind, need in (("cw", 6), ("rtty", 15)):
        on, d_on = run(kind, 10.0, True)
        off, d_off = run(kind, 10.0, False)
        print(f"{kind}: AFC acceso {on} decodifiche (deriva {[round(x) for x in d_on]}), spento {off}")
        assert on >= need, (kind, on)
        assert on > off, (kind, on, off)
        assert any(abs(x) > 300 for x in d_on), d_on           # l'AFC ha davvero seguito il segnale (~500 Hz)
        assert all(abs(x) < 80 for x in d_off), d_off          # a AFC spento il canale resta fermo


TESTS = [test_afc_follows_drift]
if __name__ == "__main__":
    for t in TESTS:
        t0 = time.time()
        t()
        print(f"ok  {t.__name__} ({time.time() - t0:.1f}s)")
    print("OK")
