# SDR Connect MM decoder (1.9.2)

Decodificatore multimodo e skimmer per **SDRconnect** (SDRplay, 1.0.6 o successiva). Usa la **WebSocket API** di SDRconnect
(porta 5454) per ricevere il flusso IQ e per controllare frequenza e VFO. Richiede il **Full IQ abilitato** in SDRconnect.

> **Software gratuito.** Questo programma è e resterà gratuito; la donazione (pulsante *Buy me a coffee*) è del tutto volontaria e serve solo a incentivare lo sviluppo.
> *This software is and will always remain free; donating is voluntary and only encourages development.*

Manuale e guida in linea in **italiano e inglese** (`docs/Manuale_SDRConnect_MM_Decoder.pdf`, `docs/Manual_SDRConnect_MM_Decoder_EN.pdf`).

## Cosa fa

- Decodifica in parallelo molti segnali: **CW**, **RTTY** (45.45/50/75/100 baud, automatico o manuale), **PSK31/63**,
  **AMTOR/SITOR** (FEC e ARQ), **PACTOR-I**, con **riconoscimento automatico del modo**.
- CW: stima automatica della velocità, separazione delle parole incollate con vocabolari EN/IT e abbreviazioni
  radioamatoriali (CQDX → CQ DX, QRZDE → QRZ DE).
- Riconosce i nominativi (conferme, contesto CQ/DE/TEST, verifica dei call simili, database master) e li mostra
  in una tabella con Paese/DXCC, filtri ed esportazione CSV/ADIF.
- **Spot RBN** (Reverse Beacon Network): scheda dedicata con filtri per continente di chi spotta e di chi viene spottato
  (es. W1WW spotta IU4JNR = NA → EU), banda e dB minimi, marcatori sullo spettro.
- **RDS** (nome stazione, PI, PTY, RadioText) sulla Wide FM e **ACARS** (VHF aeronautico, AM + MSK 2400): scheda "ACARS/RDS/PACKET".
- Bande **GEN HF** (0-30 MHz) e **V/U/SHF** (30-2000 MHz): si decodifica tutta la finestra IQ attorno alla frequenza di SDRconnect; un secondo clic sul pulsante le disattiva.
- Panadapter e waterfall con zoom, **AFC** (CW, RTTY, PSK: segue segnali che derivano anche di centinaia di Hz), finestre di decodifica flottanti, bandplan CW e digitale per banda.
- Cluster telnet locale sulla porta **7301** (login con il nominativo).

## Uso

1. In SDRconnect: avvia il dispositivo (Start), abilita la WebSocket API e il **Full IQ**.
2. Avvia SDR Connect MM decoder, lascia `127.0.0.1:5454` (o l'indirizzo di un altro PC) e premi **Connetti**.
3. In **Impostazioni** inserisci il tuo nominativo e scegli i modi dal menu **Modi**.

Il manuale completo è nel menu **Aiuto** e in `docs/`.

## Novità

- **1.9.2**: tolta la scritta «Fuori bandplan: nessuna decodifica» dal panadapter.
- **1.9.1**: tabella Spot DX: il **Modo** segue la frequenza; nuova colonna **Dir °** dopo il Paese con la direzione azimutale (cerchio massimo) dal tuo locatore (Impostazioni → Generale → *Il tuo locatore*, default JN55) verso il centro del paese del nominativo.
- **1.9**: decodifica **WSPR** (menu delle bande con i dial esatti, scheda WSPR); **Packet HF 300 baud**; **NAVTEX** (SITOR-B) con menu Marittimo; **riconoscimento automatico del modo attivo di default**; **importazione ADIF** ripristinata; **guida in linea in stile Windows** (sommario, indice, ricerca) e **manuale PDF installato** con il programma. Non ancora disponibili: GMDSS/DSC, Olivia, Contestia, DominoEX, Thor; non decodificabili: VARA HF, Winlink (se non su packet AX.25), DV/DMR/C4FM/D-STAR. WSPR, Packet HF e NAVTEX sono provati solo con segnali sintetici.
- **1.8.2**: i nominativi tornano sul panadapter sopra il triangolino: verde se decodificati almeno 2 volte e presenti nel master, o almeno 3 volte se non nel master; bianco se almeno 2 volte e non nel master; fuori dalle bande radioamatoriali verde dopo 3 decodifiche; icona PayPal ufficiale; rimossa l'importazione del log ADIF (resta l'esportazione).
- **1.8.1**: pulsante **Buy me a coffee** (icona PayPal) nella barra superiore: apre il tuo conto PayPal.Me.
- **1.8**: funziona anche con le connessioni **IQ Lite** (canale fino a 192 kHz centrato sul VFO) e **Compact** (solo audio demodulato: CW/RTTY/PSK in USB, LSB o CW), riconosciute da sole o scelte in Impostazioni > Flusso SDRconnect; finestre di decodifica con carattere, dimensione, colore del testo e dello sfondo a scelta (pulsante Aspetto); tabella Spot DX: etichette allineate alle colonne, bandiera del paese, etichette Stato/dB/Q%/Modo/WPM centrate, colonne ridimensionabili, spostabili (trascinando l'intestazione) e con allineamento dell'etichetta a scelta (tasto destro sull'intestazione); manuale illustrato con note e suggerimenti (`docs/Manuale_SDRConnect_MM_Decoder.pdf` e `.html`, allegati alla release).
- **1.7.3**: finestra di decodifica (tasto destro sul panadapter) disponibile anche dove non c'e' un segnale decodificato: il canale resta aperto finche' la finestra e' aperta; nuova regolazione **Filtro** nella barra degli strumenti (50, 150, 250, 350, 500 Hz) per la larghezza del filtro di decodifica CW.
- **1.7.2**: linea del VFO di nuovo sottile e molto trasparente (la fascia era troppo invasiva); le caselle AFC e Autotune restano visibili anche a finestra stretta.
- **1.7.1** (comprende le novita della 1.7): casella **Autotune**: il doppio clic sul panadapter si aggancia alla frequenza esatta del segnale CW/RTTY piu vicino (entro 300 Hz); filtro anti-spurie: portanti fisse (mai manipolate, oltre 3 s) e rumore a larga banda non vengono decodificati; al posto della striscia rossa del VFO linea VFO sottile e molto trasparente al posto della striscia rossa; con due call simili sulla stessa frequenza vince quello presente nel master (MASTER.DTA), anche se l altro e piu ripetuto; triangolino verde sui segnali con call o testo decodificato bene (bianco negli altri); call e linea degli spot RBN in verde sullo spettro; **AFC molto piu' veloce** (CW, RTTY, PSK: aggiornamento a ogni blocco da 100 ms, guadagno piu' alto, inseguimento dei toni RTTY piu' pronto; un salto di 90 Hz viene riagganciato in circa mezzo secondo invece di 1,4 s); larghezza di banda IQ per pulsante (bande radioamatoriali 125 kS/s, GEN HF e V/U/SHF 250 kS/s, ACARS e VDL2 1 MS/s, RDS 10 MS/s); elaborazione su thread separato con scarto dei dati in ritardo; filtro anti-impulsi (fulmini e disturbi) e conferma del segnale prima di creare un canale; triangolino bianco con il livello in dBm al posto delle strisce sullo spettro; tab ACARS/RDS/PACKET.
- **1.6**: scelta della banda radioamatoriale: SDRconnect in CW; GEN HF: USB; nessuna scritta «Fuori bandplan» da 30 MHz in su; decoder **Packet** AX.25/APRS 1200 baud (da 30 MHz); sotto i 30 MHz solo CW/RTTY/PACTOR/AMTOR/PSK, sopra solo ACARS/VDL2/RDS/Packet, con abilitazione automatica dei modi alla scelta della banda; bande radioamatoriali in lista a tendina, un solo pulsante verde (GEN HF, V/U/SHF a 144.500 MHz, ACARS, VDL2, RDS); decoder **VDL Mode 2** (D8PSK, sperimentale) con pulsante **VDL2** (136.975 MHz AM); pulsanti **ACARS** (131.725 MHz AM) e **RDS** (100 MHz WFM) accanto a V/U/SHF; tutti i modi attivi di default; in **V/U/SHF** panadapter e waterfall mostrano tutta la banda IQ di SDRconnect (es. 10 MHz) e i decoder (RDS, ACARS, CW, RTTY) seguono il cursore VFO su tutta la banda; prima: bande **GEN HF** (0-30 MHz) e **V/U/SHF** (30-2000 MHz) selezionabili e deselezionabili; decoder **RDS** (Wide FM) e **ACARS**; cursore del VFO di SDRconnect con frequenza esatta sul waterfall; **AFC** valido per CW, RTTY e PSK (casella AFC) con la deriva in Hz mostrata in "Canali attivi".
- **1.1.0 beta**: spot RBN con filtri per continente.
- **1.0.1 beta**: avviso all'avvio sul Full IQ; disconnessione più robusta; nuova icona (sfondo bianco, sinusoide nera, MMDEC).
- **1.0.0 beta**: prima versione per SDRconnect.

## Installer Windows

Con GitHub Actions: **Actions → Build SDR Connect MM decoder → Run workflow** (tag `sdrconnect-v1.9.2`).
Il workflow esegue i collaudi, compila con PyInstaller, crea l'installer Inno Setup
`SDRConnectMMDecoder-Setup-1.9.2.exe` e lo allega alla release **SDRConnect MM Decoder V1.9.2**.

In locale: Python 3.10+ con tkinter, `pip install -r requirements.txt websockets`, poi
`python SDRConnectMMDecoder.py`.

## Struttura

```
SDRConnectMMDecoder.py  avvio
flexcw/sdrconnect.py    client WebSocket SDRconnect + controller
flexcw/dsp.py           rilevamento segnali + decodifica multicanale
flexcw/digital.py       RTTY, PSK, AMTOR, PACTOR
flexcw/morse.py         decodificatore Morse adattivo
flexcw/lexicon.py       separazione parole (EN/IT/radioamatori)
flexcw/spots.py         validazione nominativi + cluster telnet
flexcw/rbn.py           client Reverse Beacon Network
flexcw/wide.py          decoder RDS (Wide FM) e ACARS
flexcw/gui.py           interfaccia Tk
tests/                  collaudi con segnali sintetici
installer/              script Inno Setup
```

## Note

- Beta basata sulla documentazione pubblica dell'API; verificata con SDRconnect 1.0.12 e con un finto server. I decoder
  digitali sono verificati con segnali sintetici.
- I file di configurazione sono in `%APPDATA%\FlexCWSkimmer` (cartella condivisa con Flex CW Skimmer per compatibilità).
