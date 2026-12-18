"""Finestra di decodifica anche senza segnale rilevato + larghezza del filtro CW regolabile."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np

from test_dsp import keying
from flexcw.bands import all_ranges
from flexcw.config import Config
from flexcw.dsp import SkimmerEngine


def make(bw=150.0, fs=192000, center=14_040_000, secs=30, sig=True, fsig=8000.0):
    cfg = Config()
    cfg.min_spot_snr = 3.0
    cfg.mode_cw, cfg.mode_rtty = True, False
    cfg.cw_bw = bw
    cfg.bandplan["20m"] = [14000, 14099]
    cfg.channel_timeout = 5.0
    words = []
    eng = SkimmerEngine(fs, center, cfg, lambda ch, w: words.append(w))
    cw, dig, _ = all_ranges(cfg, center, fs)
    eng.set_center(center, cw, dig)
    rng = np.random.default_rng(2)
    n = int(fs * secs)
    t = np.arange(n) / fs
    x = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.3 / np.sqrt(2)
    if sig:
        y = keying("CQ CQ DE IU4JNR IU4JNR K " * 40, 22, fs)[:n]
        x[:len(y)] += 0.6 * y * np.exp(2j * np.pi * fsig * t[:len(y)])
    return eng, (x * 1e-4).astype(np.complex64), words, center, fs


def feed(eng, x, a, b, step=4800):
    for i in range(a, b, step):
        eng.feed(x[i:i + step])
        eng.process_pending()


def test_manual_channel_without_signal():
    eng, x, words, center, fs = make(sig=False, secs=30)
    feed(eng, x, 0, int(fs * 6))
    f = center + 12345.0
    r = eng.add_manual(f)
    assert r is not None
    cid, fr = r
    assert abs(fr - f) <= eng.df
    feed(eng, x, int(fs * 6), int(fs * 20))                  # molto oltre channel_timeout (5 s)
    assert cid in eng.channels, "il canale aperto a mano non deve scadere"
    assert any(c["id"] == cid for c in eng.snapshot()["channels"])
    eng.unpin(cid)
    feed(eng, x, int(fs * 20), int(fs * 29))
    assert cid not in eng.channels, "dopo la chiusura della finestra il canale scade"
    print("canale manuale OK")


def test_manual_then_signal_decodes():
    eng, x, words, center, fs = make(secs=30)
    feed(eng, x, 0, int(fs * 3))
    r = eng.add_manual(center + 8000.0)                       # sul segnale, prima che sia rilevato
    cid, _ = r
    feed(eng, x, int(fs * 3), len(x))
    assert any("IU4JNR" in w for w in words), words[-10:]
    print("decodifica su canale manuale OK")


def test_filter_widths():
    for bw in (50, 150, 250, 350, 500):
        eng, x, words, center, fs = make(bw=bw, secs=25)
        feed(eng, x, 0, len(x))
        ok = sum("IU4JNR" in w for w in words)
        print(f"filtro {bw} Hz: bin {2 * eng.filter_half() + 1}, decodifiche {ok}")
        assert ok >= 2, (bw, ok)


TESTS = [test_manual_channel_without_signal, test_manual_then_signal_decodes, test_filter_widths]
if __name__ == "__main__":
    for t in TESTS:
        t()
        print("ok ", t.__name__)
    print("OK")
