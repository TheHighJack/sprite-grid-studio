# Sprite Grid Studio

Sprite Grid Studio genera JSON pixel-perfect da spritesheet organizzate su una griglia più grande del personaggio. Analizza tutti i frame, trova i pixel visibili e crea una cella fissa abbastanza grande da contenere ogni movimento.

La PNG originale non viene modificata. I JSON esportati mantengono esattamente il nome dei JSON sorgente, così i riferimenti della codebase di gioco restano validi.

## Funzioni principali

- rilevamento tramite alpha, incluse PNG indicizzate con trasparenza in palette;
- fallback per immagini con sfondo opaco e tolleranza colore regolabile;
- griglia sorgente dedotta anche da JSON già ritagliati;
- rettangolo comune lossless per tutti i frame;
- soglia alpha e padding separato sui quattro lati;
- scaler `meta.frame_size` modificabile senza alterare i rettangoli dei frame;
- toggle per mantenere la proporzione `W:H` durante la modifica dello scaler;
- modalità con cella, scaler e ingombro distinti per idle, walk, attack e ogni altra animazione;
- preset `Lossless` e `Come Boss`;
- allineamento sulla griglia oppure sul pivot dei piedi;
- cella comune tra idle, walk, attack e altre animazioni;
- pivot e griglia correggibili manualmente;
- riproduzione continua di una singola animazione o di tutte le animazioni caricate;
- caricamento in blocco di tutte le coppie `PNG + JSON` presenti nella cartella di un personaggio;
- cambio personaggio atomico: la lista corrente viene sostituita solo dopo aver validato la nuova cartella;
- overlay di griglia sorgente, contenuto rilevato e cella esportata;
- salvataggio di sessioni `.sgs.json`;
- esportazione atomica senza sovrascrittura involontaria;
- cartella di esportazione proposta automaticamente dalla posizione del JSON sorgente selezionato;
- GUI e CLI utilizzabili con lo stesso motore.

## Avvio rapido su macOS

È richiesto Python 3.10 o successivo con Tkinter e Pillow.

Se Pillow è già installato, fare doppio clic su:

```text
launch.command
```

L'avvio normale apre una sessione vuota: nessun esempio, progetto o file viene caricato automaticamente.

Al primo avvio macOS potrebbe richiedere di aprirlo tramite clic destro → **Apri**.

In alternativa, dal Terminale:

```bash
cd /percorso/sprite-grid-studio
python3 -m pip install -r requirements.txt
python3 run.py
```

È possibile aprire subito una o più animazioni:

```bash
python3 run.py idle.png walk.png attack.png
```

Il JSON deve avere lo stesso nome della PNG. Se non viene trovato, la GUI chiede di selezionarlo.

## Flusso consigliato per un personaggio

1. Premere **+ PNG** e selezionare insieme idle, walk, attack e le altre azioni.
2. Scegliere **Cella comune al personaggio** oppure **Cella separata per animazione**.
3. Premere **Riproduci** con l’opzione **Tutte** attiva.
4. Controllare che il personaggio non si sposti cambiando animazione.
5. Se necessario, correggere alpha, padding, griglia o pivot.
6. In **frame_size · scaler gioco**, lasciare il valore automatico oppure impostare `W × H` e premere **Applica W × H**.
7. Premere **Esporta JSON**: il navigatore parte dalla cartella del JSON sorgente dell'animazione selezionata, senza confermarla automaticamente, e consente di navigare o creare liberamente altre cartelle.

Anche **+ PNG**, **Apri progetto** e **Salva progetto** usano come punto di partenza la cartella sorgente corrente. La posizione iniziale serve soltanto a orientare il navigatore: nessun file viene preselezionato o aperto senza una scelta esplicita.

In alternativa, **Apri cartella…** carica automaticamente tutte le coppie `nome.png + nome.json` contenute direttamente nella cartella scelta. **Cambia personaggio…** esegue la stessa scansione, ma sostituisce l'intera lista corrente. Se si annulla la scelta, la cartella è vuota o l'analisi fallisce, il personaggio già caricato rimane invariato.

Quando **Cambia personaggio…** riesce, il `frame_size` manuale del personaggio precedente viene eliminato e il nuovo personaggio riparte dalla propria misura automatica. Se **Mantieni proporzione W:H** è attivo, il toggle rimane attivo ma il rapporto viene catturato nuovamente dalla misura base del nuovo personaggio. Se il cambio fallisce, misura e rapporto precedenti vengono ripristinati.

La cella comune ha la stessa larghezza e altezza per tutte le animazioni. La cella separata rimane fissa tra tutti i frame della stessa animazione, ma può avere un ingombro differente tra idle, walk e attack.

## Scegliere `frame_size` come scaler

La sezione **frame_size · scaler gioco** controlla esclusivamente `meta.frame_size`.

- inserire la larghezza in `W`;
- inserire l’altezza in `H`;
- attivare **Mantieni proporzione W:H** per aggiornare automaticamente l’altra dimensione;
- premere **Applica W × H**;
- premere **Automatico** per usare nuovamente le dimensioni del ritaglio.

Qualsiasi coppia di interi positivi è valida, anche se più piccola o più grande del ritaglio. La misura scelta viene scritta soltanto in `meta.frame_size`. Non modifica:

- `frames.*.x` o `frames.*.y`;
- `frames.*.w` o `frames.*.h`;
- griglia, bounding box, padding o pivot;
- PNG e anteprima dell’animazione.

Questo permette al gioco di interpretare `meta.frame_size` come scaler indipendente.

Con **Cella comune al personaggio**, quando **Mantieni proporzione W:H** è attivo viene memorizzato il rapporto comune. Per esempio, partendo da `105×180`, inserendo `152` in `H` il programma imposta automaticamente `89` in `W`.

Con **Cella separata per animazione**, il campo modificato diventa la dimensione guida. Impostando `H=152`, ogni animazione mantiene quell'altezza ma riceve una larghezza calcolata dal proprio ritaglio stabile:

```text
idle    70×180  →  59×152
walk   105×180  →  89×152
attack 114×180  →  96×152
```

La lista mostra `ritaglio → frame_size` per ogni animazione. Se il gioco usa il quad visuale anche per il touch, il suo ingombro seguirà la singola animazione; per l'usabilità è comunque consigliabile applicare nel gioco una tolleranza minima alla hitbox.

## Preset

### Lossless

- alpha: `0`;
- nessun padding;
- conserva ogni pixel con alpha maggiore di zero.

### Come Boss

- alpha: `64`;
- padding superiore: `2`;
- padding inferiore: `1`.

Con `boss_L1_idle.png` questo preset produce esattamente:

```text
x locale = 89
y locale = 51
w = 82
h = 152
```

## Privacy dei progetti

I file di progetto `.sgs.json` possono contenere percorsi assoluti verso sprite locali. Per questo i progetti personali nella cartella `examples` sono esclusi dal repository tramite `.gitignore`. Il codice, i test e la documentazione non richiedono quegli asset.

## Significato degli overlay

- blu: griglia sorgente;
- ciano: bounding box dei pixel rilevati in ogni frame;
- ambra: rettangolo uniforme che verrà scritto nel JSON;
- bianco: cella selezionata;
- linea ambra nell’anteprima: piano di appoggio del pivot;
- croce bianca: pivot usato per confrontare le animazioni.

## Modalità CLI

Una singola animazione:

```bash
python3 -m sprite_grid_studio.cli idle.png \
  --output-dir ./json-ottimizzati
```

Più animazioni dello stesso personaggio:

```bash
python3 -m sprite_grid_studio.cli idle.png walk.png attack.png \
  --output-dir ./json-ottimizzati \
  --anchor feet
```

Preset Boss:

```bash
python3 -m sprite_grid_studio.cli boss_L1_idle.png \
  --json boss_L1_idle.json \
  --output-dir ./json-ottimizzati \
  --preset boss \
  --anchor grid
```

Opzioni utili:

```text
--preset lossless|boss|custom
--threshold 0..254
--padding LEFT TOP RIGHT BOTTOM
--anchor grid|feet
--separate
--square
--frame-size WIDTH HEIGHT
--frame-size-by-height HEIGHT
--frame-size-by-width WIDTH
--overwrite
```

`--frame-size-by-height` e `--frame-size-by-width` attivano automaticamente le celle separate e calcolano un `frame_size` proporzionale diverso per ogni animazione.

## Formato di esportazione

Il programma preserva `duration` e gli eventuali campi non riconosciuti di ogni frame. Aggiorna soltanto:

```json
{
  "x": 97,
  "y": 41,
  "w": 70,
  "h": 171
}
```

L’opzione manuale `frame_size` non modifica il blocco precedente. Cambia esclusivamente:

```json
{
  "meta": {
    "image": "nome.png",
    "size": { "w": 1280, "h": 1280 },
    "frame_size": { "w": 120, "h": 190 }
  }
}
```

## Sicurezza dei file

- le PNG non vengono mai riscritte;
- i JSON esportati mantengono il nome dei sorgenti, senza aggiungere suffissi;
- esportando nella cartella sorgente, la GUI chiede conferma prima di sostituire i JSON esistenti;
- la scrittura avviene prima su un file temporaneo e poi con sostituzione atomica;
- la GUI chiede conferma prima di sovrascrivere un output esistente;
- gli avvisi indicano frame vuoti o contenuto che tocca il bordo della cella sorgente.

Se il contenuto tocca il bordo, alcuni pixel potrebbero essere già stati tagliati nella PNG e non possono essere recuperati dal JSON.

## Test

La suite non richiede pytest:

```bash
python3 -m unittest discover -v
```

Copre rilevamento trasparente e opaco, deduzione della griglia, gruppi multi-animazione, pivot, celle quadrate, scaler comune e per animazione, esportazione e salvataggio dei progetti.

## Struttura

```text
sprite_grid_studio/
  analysis.py     rilevamento e layout comune
  exporter.py     generazione e scrittura dei JSON
  frame_size.py   scaler comune e proporzionale per animazione
  models.py       rettangoli, griglie e impostazioni
  project.py      sessioni multi-animazione
  cli.py          interfaccia da terminale
  gui.py          applicazione desktop
tests/            test unitari e di integrazione
run.py            avvio della GUI
launch.command    avvio con doppio clic su macOS
```

## Risoluzione dei problemi

`ModuleNotFoundError: No module named 'PIL'`:

```bash
python3 -m pip install -r requirements.txt
```

`No module named tkinter`: installare una distribuzione Python per macOS che includa Tcl/Tk, oppure il relativo pacchetto Tk della propria distribuzione.

Quando la griglia automatica non coincide con quella sorgente, usare i quattro controlli **Colonne**, **Righe**, **Larghezza** e **Altezza**, quindi premere **Applica griglia**.
