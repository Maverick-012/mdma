# MDMA

**MarkDown Made for Ai**

MDMA trasforma documenti e video in file di testo **Markdown** (`.md`), ordinati e facili da
leggere per un programma di intelligenza artificiale.

Funziona con **PDF** (anche scansionati), **ePub**, **Word**, **PowerPoint**, **Excel**, file
di **testo** e **video di YouTube**, in italiano, inglese, francese e tedesco.

**I tuoi file restano sul tuo computer.** Non servono account né chiavi, e non si paga nulla.
Internet serve solo la prima volta, per l'installazione, e per i video di YouTube.

![La pagina di MDMA nel browser](docs/immagini/pagina.png)

---

## Installazione

Si fa una volta sola. Servono tre cose: Python, Tesseract (solo per le scansioni) e MDMA.

### 1. Installa Python (versione 3.11 o più recente)

- **Windows:** vai su [python.org/downloads](https://www.python.org/downloads/), scarica
  l'installatore e aprilo. **Nella prima schermata spunta "Add python.exe to PATH"**, poi
  scegli "Install Now".
- **Mac:** scarica l'installatore dallo stesso sito e segui i passaggi.
- **Linux:** Python c'è quasi sempre. Su Ubuntu o Debian serve anche:
  `sudo apt install python3-venv`

### 2. Installa Tesseract (per leggere le scansioni)

Se i tuoi PDF contengono testo vero (lo riesci a selezionare con il mouse), puoi saltare
questo passo e farlo in seguito.

- **Windows:** il modo più semplice è lasciar fare a MDMA. Se al primo avvio Tesseract manca,
  ti chiede **"Vuoi installarlo ora?"**: rispondi `s` e Invio.

  Se hai risposto di no, o la domanda non compare, apri il menu Start, scrivi `powershell`,
  premi Invio e incolla:

  ```
  winget install -i UB-Mannheim.TesseractOCR --source winget
  ```

  Durante l'installazione, nella schermata dei componenti, apri **"Additional language data"**
  e spunta **Italian**, **French** e **German** (l'inglese c'è già).

- **Mac:** con [Homebrew](https://brew.sh/index_it): `brew install tesseract tesseract-lang`
- **Linux (Ubuntu o Debian):**
  `sudo apt install tesseract-ocr tesseract-ocr-ita tesseract-ocr-fra tesseract-ocr-deu`

### 3. Scarica MDMA

Vai all'[ultima versione](https://github.com/Maverick-012/mdma/releases/latest) e, in fondo
alla pagina, scarica il file **MDMA-….zip** (non quello chiamato "Source code").

**Estrai tutto lo ZIP** in una cartella a tua scelta, per esempio in Documenti. Su Windows:
tasto destro sul file, poi **Estrai tutto**. Aprire i file direttamente dentro lo ZIP non
funziona.

> Il progetto per ora è privato: per vedere la pagina devi avere un account GitHub ed essere
> stato invitato da chi lo gestisce.

---

## Avvio

Apri la cartella di MDMA e:

| Sistema | Cosa fare |
|---|---|
| **Windows** | doppio clic su `avvia.bat` |
| **Mac** | doppio clic su `avvia.command` |
| **Linux** | nel terminale: `sh avvia.sh` |

**La prima volta** MDMA si prepara da solo: ci vuole qualche minuto e serve internet. Dalle
volte successive parte subito. Alla fine si apre il browser sulla pagina del programma.

**Lascia aperta la finestra nera** mentre usi MDMA. Per chiuderlo, chiudi quella finestra o
premi `Ctrl+C` al suo interno.

### Se il sistema ti blocca il file

Succede con i programmi scaricati da internet. Procedi solo se hai ricevuto MDMA da una
persona di cui ti fidi.

- **Windows** ("Windows ha protetto il PC"): premi **Ulteriori informazioni**, poi
  **Esegui comunque**.
- **Mac** ("non è possibile aprire"): apri **Impostazioni di Sistema → Privacy e sicurezza**
  e premi **Apri comunque**. Se il doppio clic non fa nulla, apri il Terminale nella cartella
  e scrivi `sh avvia.sh`.

Su un computer gestito da un'azienda o da una scuola il blocco può non essere superabile:
in quel caso chiedi a chi lo amministra.

---

## Come si usa

1. **Trascina** uno o più file nel riquadro, oppure incolla il link di un video YouTube e
   premi **Aggiungi**.
2. Scegli le opzioni, se ti servono (di solito vanno bene così).
3. Premi **Converti**.
4. Premi **Anteprima** per dare un'occhiata, o **Scarica** per salvare il file `.md`.

![Tre documenti convertiti](docs/immagini/risultato.png)

### Le opzioni

| Opzione | A cosa serve |
|---|---|
| **Lingua del documento** | Di norma la capisce da solo. Impostala se sbaglia. |
| **Lettura delle scansioni (OCR)** | *Solo dove serve* va quasi sempre bene. |
| **Pagine del PDF** | Per convertirne solo alcune, per esempio `1-10`. Utile per provare. |
| **Un file per capitolo** | Divide un libro in più file, con un indice. |
| **Estrai le immagini** | Salva le immagini dei documenti e legge il testo che contengono. Toglila se ti serve solo il testo. |
| **Dividi in blocchi per AI** | Più file di dimensione adatta a un assistente AI. La dimensione è in *token* ed è una stima. |

### Libri grandi e scansioni

La lettura di un libro scansionato richiede qualche minuto: vedi l'avanzamento e il tempo che
manca. Se premi **Annulla** e poi **Riprova**, MDMA riprende dalle pagine già lette.

### Cosa aspettarsi

- Nelle scansioni, **figure, grafici e formule** possono produrre righe senza senso.
- I **grafici** di Excel, PowerPoint e Word diventano una tabella con i loro valori. Se il file
  non li contiene (succede con alcuni file generati da programmi), MDMA lo segnala con un avviso:
  aprilo con Excel e salvalo di nuovo.
- Le **immagini** di Word, PowerPoint, ePub e PDF vengono salvate in una cartella accanto al
  file `.md` (per esempio `rapporto_immagini`, oppure `rapporto_immagini-2` se esiste già una
  cartella con quel nome: non la tocca), con un collegamento nel testo. Se contengono
  scritte, MDMA le legge e le riporta sotto l'immagine, come citazione. Per questo serve
  Tesseract: se manca, le immagini si salvano lo stesso e ricevi un avviso. Nella pagina web
  il risultato si scarica in un file ZIP che contiene il `.md` e la cartella delle immagini.
  Le icone piccole e le immagini ripetute (come un logo su ogni pagina) vengono ignorate. Nei
  PDF le immagini compaiono dopo il testo della loro pagina, non nel punto esatto.
- Una scansione storta o sbiadita dà un risultato peggiore.
- I PDF protetti da password e gli ePub con protezione DRM non si possono convertire.
- Per YouTube servono i sottotitoli del video. Quelli automatici contengono errori, e le
  traduzioni a volte vengono rifiutate da YouTube.

Controlla sempre il risultato prima di fidarti di numeri, nomi o formule.

---

## Aggiornare

Scarica lo ZIP dell'[ultima versione](https://github.com/Maverick-012/mdma/releases/latest) ed
estrailo in una cartella nuova, poi avvia da lì (la prima volta si
prepara di nuovo). Chi usa git può fare `git pull`: lo script di avvio installa da solo ciò
che è cambiato.

Per **disinstallare** MDMA basta cancellare la sua cartella.

---

## Da terminale

Dopo il primo avvio puoi usare MDMA anche senza browser. Nella cartella del progetto:

```
.venv\Scripts\python -m mdma.cli documento.pdf          (Windows)
.venv/bin/python -m mdma.cli documento.pdf              (Mac e Linux)
```

Scrivi `--help` al posto del nome del file per vedere tutte le opzioni. Con
`--senza-immagini` le immagini non vengono estratte. Il link di un video va
messo tra virgolette.

---

## Dove finiscono i dati

- I file caricati nella pagina vengono copiati in una cartella temporanea e **cancellati dopo
  la conversione**; i risultati si cancellano quando chiudi MDMA con `Ctrl+C`. Se invece
  chiudi la finestra, vengono cancellati a un avvio successivo (almeno 10 minuti dopo).
- Se interrompi la lettura di un PDF, le pagine già lette restano salvate per poter riprendere
  (`%LOCALAPPDATA%\mdma\cache` su Windows, `~/.cache/mdma` altrove). Si cancellano a lavoro
  finito, e comunque dopo una settimana, alla conversione successiva di un PDF.

## Licenza

[MIT](LICENSE)
