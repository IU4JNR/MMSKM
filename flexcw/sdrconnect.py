"""Sorgente SDRconnect (SDRplay): IQ e controllo tramite la WebSocket API (porta 5454).

Protocollo (SDRconnect WebSocket API): messaggi JSON {event_type, property, value, device};
dati binari: tipo (uint16 little-endian) + IQ int16 little-endian intercalati (tipo 2 = dispositivo primario).
"""
import collections
import json
import threading
import time

import numpy as np

from .app import Controller
from .bands import active_plan, band_of, pan_center_for, eff_plan, EXTRA_PLAN
from .dsp import SkimmerEngine
from .vfoddc import VfoDdc, WideSpectrum, choose_decimation
from .wide import WideEngine
from .spots import ClusterServer
from .wsclient import WsClient, WsError

DEFAULT_PORT = 5454
TARGET_FS = 192000.0
WIDE_MIN_RATE = 600000.0         # da qui in su si usa il DDC sul VFO (V/U/SHF mostra tutta la banda IQ)


def parse_target(text):
    t = (text or "").strip() or "127.0.0.1"
    t = t.replace("ws://", "").split("/")[0]
    host, _, port = t.partition(":")
    return host or "127.0.0.1", int(port) if port.isdigit() else DEFAULT_PORT


class Decimator:
    """Decimazione intera a media mobile (boxcar) di un flusso complesso continuo."""

    def __init__(self, d):
        self.d = max(1, int(d))
        self.carry = np.zeros(0, np.complex64)

    def feed(self, x):
        if self.d == 1:
            return x
        if len(self.carry):
            x = np.concatenate([self.carry, x])
        m = (len(x) // self.d) * self.d
        self.carry = x[m:]
        if m == 0:
            return np.zeros(0, np.complex64)
        return x[:m].reshape(-1, self.d).mean(axis=1).astype(np.complex64)


class SdrConnectController(Controller):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.ws = None
        self.props = {}
        self.pkts = 0
        self.dec = None
        self.rate_in = 0.0
        self._m0 = None
        self._mn = 0
        self._stop = False
        self.wait_s = 3.0
        self.wide = None
        self.ddc = None                 # IQ a banda piena -> ~250 kHz attorno al VFO (solo flussi larghi)
        self.wspec = None               # spettro a banda piena (V/U/SHF)
        self._ddc_off = 0.0
        self._q = collections.deque()            # pacchetti IQ in attesa (il thread di lettura non elabora: solo accoda)
        self._qn = 0
        self._qlock = threading.Lock()
        self._evt = threading.Event()
        self._dropped = 0
        self._settle_until = 0.0
        self._remeasured = False
        self.on_wide = None             # callback(dict) per le voci ACARS/RDS (impostata dalla GUI)

    @property
    def connected(self):
        return bool(self.ws and self.ws.alive)

    # ------------------------------------------------------------------ connessione
    def connect(self, target):
        cfg, log = self.cfg, self.log
        self.disconnect()
        host, port = parse_target(target)
        ws = WsClient(host, port, "/?application=FlexCWSkimmer")
        try:
            ws.connect()
        except Exception:
            ws = WsClient(host, port, "/")           # alcune versioni non gradiscono la query
            ws.connect()
        self.ws = ws
        self._stop = False
        self.props, self.pkts, self.engine, self.dec = {}, 0, None, None
        self._m0, self._mn = None, 0
        with self._qlock:
            self._q.clear()
            self._qn = 0
        self._dropped, self._remeasured, self._settle_until = 0, False, time.time() + 0.3
        threading.Thread(target=self._work, args=(ws,), daemon=True).start()
        log(f"Connesso a SDRconnect {host}:{port}")
        threading.Thread(target=self._reader, args=(ws,), daemon=True).start()
        for p in ("device_center_frequency", "device_vfo_frequency", "device_sample_rate", "api_version"):
            self._get(p)
        self._event("iq_stream_enable", "true")
        self._event("device_stream_enable", "true")
        threading.Thread(target=self._poll, args=(ws,), daemon=True).start()
        if cfg.telnet_port:
            try:
                self.cluster = ClusterServer(cfg.telnet_port, cfg.my_call, log)
                self.cluster.start()
            except OSError as e:
                log(f"Cluster telnet non avviato: {e}")
        threading.Timer(self.wait_s + 8.0, self._watchdog).start()

    def disconnect(self):
        if self.ws and self.ws.alive:
            try:
                self._event("iq_stream_enable", "false")
                time.sleep(0.25)          # lascia partire il frame prima della chiusura
            except Exception:
                pass
        self._stop = True
        if self.wide:
            self.wide.stop()
            self.wide = None
        for o in (self.engine, self.cluster, self.ws):
            try:
                if o:
                    (o.close if o is self.ws else o.stop)()
            except Exception:
                pass
        self.ws = self.engine = self.cluster = self.rx = self.radio = None

    # ------------------------------------------------------------------ messaggi
    def _send(self, d):
        ws = self.ws
        if ws is None or self._stop:
            return
        try:
            ws.send_text(json.dumps(d))
        except Exception as e:
            self.log(f"Invio a SDRconnect fallito: {e}")

    def _get(self, prop):
        self._send({"event_type": "get_property", "property": prop, "device": "primary", "value": ""})

    def _set(self, prop, value):
        self._send({"event_type": "set_property", "property": prop, "device": "primary", "value": str(value)})

    def _event(self, name, value):
        self._send({"event_type": name, "property": "", "value": value})

    def _reader(self, ws):
        try:
            while ws.alive and not self._stop:
                op, data = ws.recv()
                if op == 1:
                    self._on_text(data)
                elif op == 2:
                    self._on_binary(data)
        except (WsError, OSError) as e:
            if not self._stop:
                self.log(f"Connessione a SDRconnect chiusa: {e}")
        finally:
            ws.alive = False

    def _on_text(self, data):
        try:
            m = json.loads(data.decode("utf-8", "replace"))
        except ValueError:
            return
        if m.get("event_type") not in ("property_changed", "get_property_response"):
            return
        p, v = m.get("property"), m.get("value")
        if p is None or (m.get("device") not in (None, "primary")):
            return
        old = self.props.get(p)
        self.props[p] = v
        if old == v:
            return
        try:
            if p == "device_center_frequency":
                self._center_changed(float(v))
            elif p == "device_vfo_frequency":
                if self._wide_on():
                    self._sync_center()
                elif self.cfg.decode_mode == "slice":
                    self.update_ranges()
            elif p == "device_sample_rate" and self.engine is not None \
                    and abs(float(v) - self.rate_in) > 0.02 * self.rate_in:
                self.log(f"SDRconnect: nuova frequenza di campionamento {float(v) / 1e6:.3f} MHz")
                self._restart_engine()
        except ValueError:
            pass

    def _center_changed(self, c):
        if self.engine is not None:
            if abs(c - self._pan_logged) > 500.0:
                self._pan_logged = c
                self.log(f"SDRconnect: centro {c / 1e6:.4f} MHz")
            self._sync_center()

    def _on_binary(self, data):
        """Thread di lettura: solo conteggio e accodamento (la lentezza dell'elaborazione non rallenta SDRconnect)."""
        if len(data) < 6 or data[0] | data[1] << 8 != 2:       # solo IQ del dispositivo primario
            return
        n = (len(data) - 2) // 4
        self.pkts += 1
        now = time.time()
        if self.engine is None:
            if now < self._settle_until:                        # dopo un cambio di frequenza: scarta i pacchetti vecchi
                return
            if self._m0 is None:
                self._m0, self._mn = now, 0
            self._mn += n
            if now - self._m0 >= self.wait_s:
                self._start_engine(self._mn / (now - self._m0))
            return
        with self._qlock:
            self._q.append((n, data))
            self._qn += n
            lim = max(self.rate_in * 0.6, 60000.0)               # al massimo ~0.6 s di arretrato: il resto si scarta
            while self._qn > lim and len(self._q) > 1:
                m, _ = self._q.popleft()
                self._qn -= m
                self._dropped += m
        self._evt.set()

    def _work(self, ws):
        last = 0.0
        while self.ws is ws and not self._stop:
            if not self._evt.wait(0.3):
                continue
            self._evt.clear()
            while not self._stop:
                with self._qlock:
                    if not self._q:
                        break
                    n, data = self._q.popleft()
                    self._qn -= n
                try:
                    self._process(n, data)
                except Exception as e:
                    self.log(f"Elaborazione IQ: {type(e).__name__}: {e}")
            now = time.time()
            if self._dropped and now - last > 5.0:
                last = now
                self.log(f"IQ: elaborazione in ritardo, scartati {self._dropped / 1e6:.2f} milioni di campioni "
                         f"(riduci la banda IQ in SDRconnect se succede spesso)")
                self._dropped = 0

    def _process(self, n, data):
        x = np.frombuffer(data, "<i2", count=2 * n, offset=2).astype(np.float32)
        x *= 1.0 / 32768.0
        iq = x.view(np.complex64)
        ddc, dec, ws = self.ddc, self.dec, self.wspec          # copie locali: disconnect/restart possono azzerarli
        if ddc is not None:
            if ws is not None and self.cfg.wide_band == "V/U/SHF":
                ws.feed(iq)
            out = ddc.feed(iq, self._ddc_off)
        elif dec is not None:
            out = dec.feed(iq)
        else:
            return
        eng, w = self.engine, self.wide
        if len(out) and eng is not None:
            eng.feed(out)
            if w:
                w.feed(out)

    # ------------------------------------------------------------------ motore
    def _start_engine(self, measured):
        nominal = 0.0
        try:
            nominal = float(self.props.get("device_sample_rate", 0))
        except ValueError:
            pass
        if nominal > 0 and abs(measured - nominal) < 0.08 * nominal:
            rate = nominal
        elif nominal > 0 and not self._remeasured:               # misura dubbia (es. pacchetti vecchi): riprova una volta
            self._remeasured = True
            self._m0, self._mn = None, 0
            self._settle_until = time.time() + 0.5
            return
        else:
            rate = round(measured / 1000.0) * 1000.0
            self.log(f"Frequenza IQ misurata {measured / 1e3:.1f} kHz (SDRconnect dichiara {nominal / 1e3:.1f} kHz)")
        self.rate_in = rate
        self._remeasured = False
        self.ddc = self.wspec = None
        if rate >= WIDE_MIN_RATE:
            d = choose_decimation(rate)
            fs = int(round(rate / d))
            self.dec = None
            self.ddc = VfoDdc(rate, d)
        else:
            d = 1 if rate <= 250000 else int(round(rate / TARGET_FS))
            fs = int(round(rate / d))
            self.dec = Decimator(d)
        try:
            center = float(self.props.get("device_center_frequency"))
        except (TypeError, ValueError):
            center = 14_050_000.0
            self.log("Frequenza centrale non comunicata da SDRconnect: uso 14.050 MHz")
        if self.wide:
            self.wide.stop()
        self.wide = WideEngine(fs, self.cfg, self._stream_tuning, lambda it: self.on_wide and self.on_wide(it), self.log)
        self.wide.start()
        if self.ddc is not None:
            self.wspec = WideSpectrum(rate, center)
            self._ddc_off = 0.0
        self.engine = SkimmerEngine(fs, center, self.cfg, self.spots.on_word)
        self.engine.on_info = self.log
        self._pan_logged = center
        self._sync_center()
        self.engine.start()
        self.log(f"Flusso IQ: {rate / 1e6:.3f} MHz, decimazione {d} -> {fs} Hz, centro {center / 1e6:.4f} MHz")

    def _wide_on(self):
        """True se e' attivo V/U/SHF con un flusso IQ largo: spettro a banda piena e DDC sul VFO."""
        return self.ddc is not None and self.cfg.wide_band == "V/U/SHF"

    def _sync_center(self):
        """Allinea centro del motore e offset del DDC: VFO in V/U/SHF (flusso largo), altrimenti centro SDRconnect."""
        eng = self.engine
        if eng is None:
            return
        c, v = self._tuning()
        if c is None:
            c = eng.center
        target, off = c, 0.0
        if self._wide_on() and v is not None and abs(v - c) < 0.5 * self.rate_in - 0.5 * eng.fs:
            target, off = v, v - c
        if self.wspec is not None:
            self.wspec.center = c
        self._ddc_off = off
        eng.center_pending = target
        self.update_ranges()

    def view_snapshot(self, esnap):
        """(snapshot, righe) per il panadapter: in V/U/SHF lo spettro a banda piena come SDRconnect."""
        ws = self.wspec
        if ws is not None and self._wide_on():
            s = ws.snapshot()
            if s:
                s["ranges"], s["channels"], s["wide"] = (esnap["ranges"] or None), esnap["channels"], True
                return s, ws.drain_rows()
        return esnap, None

    def _stream_tuning(self):
        """(centro del flusso che arriva ai decoder, VFO): col DDC il centro e' il VFO."""
        c, v = self._tuning()
        return (c + self._ddc_off if c is not None else None), v

    def _tuning(self):
        """(centro, VFO) in Hz dalle proprieta' di SDRconnect."""
        def f(k):
            try:
                return float(self.props[k])
            except (KeyError, TypeError, ValueError):
                return None
        return f("device_center_frequency"), f("device_vfo_frequency")

    def _restart_engine(self):
        if self.wide:
            self.wide.stop()
            self.wide = None
        eng, self.engine = self.engine, None
        self.ddc = self.wspec = None
        with self._qlock:
            self._q.clear()
            self._qn = 0
        self._remeasured = False
        self._settle_until = time.time() + 0.8
        if eng:
            eng.stop()
        self._m0, self._mn = None, 0

    def _poll(self, ws):
        while self.ws is ws and ws.alive:
            time.sleep(2.0)
            self._get("device_center_frequency")
            self._get("device_vfo_frequency")
            if self.engine is not None:
                self._sync_center()

    def _watchdog(self):
        if not self.connected:
            return
        if self.pkts == 0:
            self.log("Diagnostica: NESSUN dato IQ ricevuto da SDRconnect. Controlla che il dispositivo sia "
                     "avviato (Start) e che la WebSocket API sia attiva (SDRconnect 1.0.6 o successivo).")
        else:
            d = self.engine.debug() if self.engine else None
            self.log(f"Diagnostica: {self.pkts} messaggi IQ; "
                     + (f"blocchi {d['blocks']}, canali {d['channels']}" if d and d.get('peak_db') is not None
                        else "motore in avvio"))

    # ------------------------------------------------------------------ comandi
    def slice_freqs_hz(self):
        try:
            return [float(self.props["device_vfo_frequency"])]
        except (KeyError, TypeError, ValueError):
            return []

    DEFAULT_BW = {"CW": 500.0, "USB": 2800.0, "LSB": 2800.0, "AM": 6000.0, "SAM": 6000.0,
                  "NFM": 12500.0, "WFM": 200000.0}

    def vfo_band_hz(self):
        """(f_basso, f_alto) in Hz del filtro del modo selezionato attorno al VFO, o None."""
        try:
            vfo = float(self.props["device_vfo_frequency"])
        except (KeyError, TypeError, ValueError):
            return None
        mode = str(self.props.get("demodulator", "")).upper()
        try:
            bw = float(self.props.get("filter_bandwidth"))
        except (TypeError, ValueError):
            bw = 0.0
        if bw <= 0:
            bw = self.DEFAULT_BW.get(mode, 3000.0)
        if mode == "USB":
            return vfo, vfo + bw
        if mode == "LSB":
            return vfo - bw, vfo
        return vfo - bw / 2.0, vfo + bw / 2.0

    def add_manual_channel(self, freq_hz):
        eng = self.engine
        return eng.add_manual(freq_hz) if eng else None

    def unpin_channel(self, cid):
        eng = self.engine
        if eng:
            eng.unpin(cid)

    def go_band(self, name):
        plan = active_plan(self.cfg)
        if not self.connected or name not in plan:
            return
        self.cfg.wide_band = name if name in EXTRA_PLAN else ""      # GEN HF / V/U/SHF attivi solo se scelti
        rate = self.GENHF_RATE if name == "GEN HF" else self.HAM_RATE
        center = pan_center_for(name, plan, self.engine.fs if self.engine else float(rate))
        if name in EXTRA_PLAN and self.last_freq.get(name):
            center = self.last_freq[name] * 1000.0
        self._set("device_center_frequency", int(center))
        self._pan_logged = center
        self.props["device_center_frequency"] = str(int(center))
        mode = "USB" if name == "GEN HF" else "CW"            # bande radioamatoriali -> CW, GEN HF -> USB
        self._set_rate(rate)                                  # GEN HF: banda IQ 250 kS/s; bande radioamatoriali: 125 kS/s
        self._set("demodulator", mode)
        self.props["demodulator"] = mode
        self._sync_center()
        if self.cfg.band_moves_slice:
            lo, hi = plan[name]
            f = self.last_freq.get(name) or (center / 1000.0 if name in EXTRA_PLAN else min(lo + 10.0, 0.5 * (lo + hi)))
            self.tune(f)

    # pulsante -> (frequenza Hz, modo SDRconnect, frequenza di campionamento IQ = "larghezza di banda" in S/s)
    PRESETS = {"V/U/SHF": (144_800_000, "NFM", 250_000), "ACARS": (131_725_000, "AM", 1_000_000),
               "VDL2": (136_975_000, "AM", 1_000_000), "RDS": (100_000_000, "WFM", 10_000_000)}
    GENHF_RATE = 250_000
    HAM_RATE = 125_000

    def _set_rate(self, rate):
        """Imposta la frequenza di campionamento IQ di SDRconnect (se diversa); il motore riparte da solo."""
        try:
            cur = float(self.props.get("device_sample_rate", 0))
        except (TypeError, ValueError):
            cur = 0.0
        if abs(cur - rate) > 1.0:
            self._set("device_sample_rate", int(rate))

    def preset_wide(self, kind):
        """Pulsanti V/U/SHF (NFM, 250 kS/s, 144.800 MHz), ACARS (AM, 1 MS/s), VDL2 (AM, 1 MS/s), RDS (WFM, 10 MS/s):
        V/U/SHF, frequenza di campionamento, centro, VFO e modo. Dopo il preset il modo non viene piu' toccato."""
        if not self.connected or kind not in self.PRESETS:
            return False
        hz, mode, rate = self.PRESETS[kind]
        self.cfg.wide_band = "V/U/SHF"
        self.last_freq["V/U/SHF"] = hz / 1000.0
        self._set_rate(rate)
        self._set("device_center_frequency", hz)
        self.props["device_center_frequency"] = str(hz)
        if mode:
            self._set("demodulator", mode)
            self.props["demodulator"] = mode
        self._set("device_vfo_frequency", hz)
        self.props["device_vfo_frequency"] = str(hz)
        self._pan_logged = float(hz)
        self._sync_center()
        self.log(f"{kind}: ricevitore a {hz / 1e6:.3f} MHz, modo {mode}, banda IQ {rate / 1e6:g} MHz")
        return True

    def tune(self, freq_khz):
        from .bands import in_plan
        if not self.connected:
            return False
        if not (in_plan(freq_khz, eff_plan(self.cfg, self.cfg.bandplan))
                or in_plan(freq_khz, eff_plan(self.cfg, self.cfg.bandplan_dig))):
            self.log(f"Sintonia rifiutata: {freq_khz:.1f} kHz e' fuori dal bandplan")
            return False
        b = (band_of(freq_khz, eff_plan(self.cfg, self.cfg.bandplan))
             or band_of(freq_khz, eff_plan(self.cfg, self.cfg.bandplan_dig)))
        if b:
            self.last_freq[b] = freq_khz
        if self.cfg.wide_band:
            self.last_freq[self.cfg.wide_band] = freq_khz
        hz = int(round(freq_khz * 1000))
        eng = self.engine
        wide = self._wide_on()
        c, _ = self._tuning()
        if wide and c is not None and abs(hz - c) < 0.5 * self.rate_in - 0.5 * eng.fs:
            pass                                                      # dentro la banda IQ: il centro non si muove
        elif eng and abs(hz - eng.center) > 0.45 * eng.fs:            # fuori dalla banda vista: sposta anche il centro
            self._set("device_center_frequency", hz)
            self.props["device_center_frequency"] = str(hz)
        self._set("device_vfo_frequency", hz)
        self.props["device_vfo_frequency"] = str(hz)
        self._sync_center()
        return True

    # niente spot sul "panadapter" (SDRconnect non li accetta) ne' ritiro dalla radio
    def _radio_spot(self, sp):
        sp["_sent"] = sp["heard"]

    def clear_spots(self):
        self.spots.seen.clear()
        eng = self.engine
        if eng:
            with eng.lock:
                for ch in eng.channels.values():
                    ch.votes, ch.call, ch.ctx_calls = {}, "", set()

    def _unspot(self, sp, winner):
        self.log(f"Verifica call: {sp['call']} scartato, consolidato {winner}")
        if self.on_remove:
            self.on_remove(sp)

    def stats(self):
        return dict(pkts=self.pkts, lost=0, spots=self.n_spots)
