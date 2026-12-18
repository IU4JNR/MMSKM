# SDR Connect MM decoder (V1.8) - note di sviluppo e passaggio

Documento per riprendere il lavoro in una nuova chat. Repository: `IU4JNR/MMSKM` (pubblico, ramo `main`).
Progetto separato per FlexRadio: `IU4JNR/FlexCWSkimmer` (privato, SmartSDR API, versione 1.5.0): non toccarlo da qui.

## Cos'e'
Programma Windows (Python + numpy + Tk, pacchetto `flexcw`, exe PyInstaller `SDRConnectMMDecoder.exe`, installer Inno Setup) che si
collega alla WebSocket API di SDRconnect (SDRplay, porta 5454, richiede **Full IQ**) e decodifica: CW (skimmer), RTTY, PSK31/63,
AMTOR/SITOR, PACTOR-I, e da 30 MHz in su ACARS, VDL Mode 2, RDS (Wide FM) e Packet AX.25/APRS 1200 baud. Spot su cluster telnet
(porta 7301) e RBN (filtri per continente). Lingua dell'interfaccia e della documentazione: italiano. Utente: IU4JNR (Verona).

## Versione e rilascio
- **Numerazione (richiesta dell'utente):** release maggiore = numero superiore (1.7 -> 1.8); piccole modifiche = terzo numero (1.7 -> 1.8 -> 1.8). Dal 17/12/2026 l utente chiede che ogni variante successiva abbia il numero 1.7.x (1.8, 1.8, ...), salvo indicazione diversa.
  Il tag e' `sdrconnect-v<versione>` (es. `sdrconnect-v1.8`), l'installer `SDRConnectMMDecoder-Setup-<versione>.exe`, il titolo della release
  «SDRConnect MM Decoder V<versione>». Quando l'utente chiede di rinominare/aggiornare, scegliere tra maggiore e minore secondo queste regole.
- Versione corrente nel codice: `SDRC_VERSION = "1.8"` (`flexcw/__init__.py`); il nome del programma e' `SDRC_NAME = "SDR Connect MM decoder"`.
- Per cambiare versione vanno aggiornati: `flexcw/__init__.py`, `installer/SDRConnectMMDecoder.iss` (MyAppVersion), README, `docs/MANUALE_SDRCONNECT.txt`,
  `.github/workflows/build-sdrconnect.yml` (tag predefinito e titolo della release), `tests/gui_smoke_sdrconnect.py` (titolo atteso) e
  rigenerare `flexcw/manual.py` da `docs/MANUALE.txt` e `docs/MANUALE_SDRCONNECT.txt`.
- Rilascio: GitHub Actions, workflow "Build SDR Connect MM decoder" (Run workflow su `main`, tag `sdrconnect-v1.8`). Esegue i test, compila l'exe e
  l'installer e crea/aggiorna la release con `SDRConnectMMDecoder-Setup-<versione>.exe`. Da questo ambiente non si possono spingere tag (proxy 403) e `gh` non e' autenticato.
- La cartella di configurazione resta `%APPDATA%\FlexCWSkimmer` (file `config_sdrconnect.json`) per compatibilita'.

## Architettura (flexcw/)
- `sdrconnect.py`: `SdrConnectController`. WebSocket, proprieta' (`device_center_frequency`, `device_vfo_frequency`, `device_sample_rate`, `demodulator`),
  flusso IQ binario (int16 interleaved). Misura la frequenza IQ; sotto 0,6 MS/s usa un `Decimator` a ~192 kHz, da 0,6 MS/s in su usa `VfoDdc`
  (decimazione a ~250-333 kHz centrata sul centro, o sul VFO in V/U/SHF). Preset: `preset_wide` (V/U/SHF 144.500 MHz, ACARS 131.725 AM, VDL2 136.975 AM, RDS 100 MHz WFM).
  `go_band`: bande radioamatoriali -> demodulatore CW, GEN HF -> USB.
- `vfoddc.py`: `VfoDdc` (mixer + boxcar + FIR) e `WideSpectrum` (spettro a banda piena per panadapter/waterfall in V/U/SHF).
- `dsp.py`: `SkimmerEngine` (filterbank FFT, canali CW/RTTY/PSK, AFC), `wide.py`: `WideEngine` (RDS, ACARS, e delega a VDL2 e Packet), `vdl2.py`, `packet.py`.
- `bands.py`: bandplan, `EXTRA_PLAN` (GEN HF 0-30 MHz, V/U/SHF 30-2000 MHz), `all_ranges`: da 30 MHz in su nessuna decodifica CW/RTTY/PSK.
- `gui.py`: finestra Tk; lista a tendina delle bande, pulsanti GEN HF / V/U/SHF / ACARS / VDL2 / RDS (un solo verde), menu Modi (`_set_modes`:
  scegliendo la banda restano attivi solo i modi previsti), schede Spot, Canali, ACARS/RDS, RBN.
- `rbn.py`, `spots.py` (cluster telnet), `config.py` (`Config`, migrazione `modes_v`).

## Regole di comportamento richieste dall'utente
- Bande 160-10 m e GEN HF: abilitati solo CW, RTTY, PACTOR, AMTOR/SITOR, PSK31, PSK63. V/U/SHF: solo Packet. Pulsanti ACARS/VDL2/RDS: solo quel decoder.
- V/U/SHF mostra tutta la banda IQ di SDRconnect (es. 10 MHz) e i decoder seguono il cursore VFO. RDS: una stazione alla volta (quella sotto il VFO).
- Nessuna scritta "Fuori bandplan" ne' messaggi nel Log da 30 MHz in su.
- GEN HF e V/U/SHF sono deselezionabili con un secondo clic. Tutto in italiano.

## Cosa e' verificato e cosa no
- Test sintetici (tutti passano): `tests/test_dsp.py`, `test_digital.py`, `test_sdrconnect.py`, `test_rbn.py`, `test_bands_wide.py`, `test_wide.py`, `test_afc.py`,
  `test_vfo_wide.py`, `test_vdl2.py`, `test_packet.py`, `test_wspr.py`, `test_hfpacket.py`, `test_navtex.py`; GUI: `tests/gui_smoke_sdrconnect.py`, `tests/gui_rbn.py` (con `xvfb-run` e Tk).
  Eseguire i test da `/tmp` senza PYTHONPATH (come in CI): ogni test inserisce la radice del repo in `sys.path`.
- **Provato su segnali reali dall'utente:** collegamento, CW/spot, RDS (tre stazioni decodificate spostando il VFO con flusso IQ da 5 e 10 MS/s), vista larga.
- **Solo sintetici, non verificati su segnali reali:** VDL2 (parametri ricostruiti dal sorgente di dumpvdl2: preambolo, scrambler 0x6959, layout dell'interleaver,
  RS GF 0x187 fcr 120, parita' accorciata), ACARS (variante CRC), Packet 1200 baud. L'utente non ha ancora riferito esiti per VDL2, ACARS e Packet.
- **Solo sintetici (1.9):** WSPR (verificato solo il vettore di sincronismo; messaggio/convoluzione/interleave dalla specifica nota a memoria, non confrontati con trasmissioni reali), Packet HF 300 baud, NAVTEX. Guida interna generata da `tools/make_help.py` dall'HTML del manuale (rieseguirlo dopo ogni modifica del manuale).
- Non implementato: GMDSS/DSC, Olivia, Contestia, DominoEX, Thor, VARA HF, DV/DMR/C4FM/D-STAR; RDS di piu' stazioni insieme, Packet 9600, decodifica dei contenuti ACARS-su-AVLC/CPDLC, invio degli spot sul panadapter di SDRconnect (l'API non lo prevede).

## Convenzioni di lavoro
- Commit con `git -c user.name="IU4JNR" -c user.email="iu4jnr@users.noreply.github.com" commit ...` e `git -c push.negotiate=true push origin main`.
- Spingere solo con i test verdi. Dopo ogni modifica di funzione: aggiornare `docs/MANUALE_SDRCONNECT.txt` e rigenerare `flexcw/manual.py`, poi README.
- Rispondere all'utente sempre in italiano e ricordargli di rilanciare il workflow per ottenere l'exe.
