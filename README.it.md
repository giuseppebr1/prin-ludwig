<p align="center">
  <img src="docs/logo_MUR_PRIN.png" alt="Ministero dell'Università e della Ricerca – PRIN, Progetti di ricerca di rilevante interesse nazionale" width="720">
</p>
<p align="center">
  <img src="docs/logo_Conservatorio_Briccialdi_Terni.png" alt="Conservatorio Statale di Musica G. Briccialdi di Terni" height="56">
  &nbsp;&nbsp;
  <img src="docs/logo_Conservatorio_Scarlatti_Palermo.png" alt="Conservatorio di Musica Alessandro Scarlatti di Palermo" height="56">
</p>

# LUDWIG – prototipo per la traduzione della musica in segno visivo

[English](README.md) · **Italiano**

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25584515.svg)](https://doi.org/10.5281/zenodo.25584515)

Prototipo, versione alpha, del progetto **PRIN AFAM 2024 "LUDWIG"** (CUP B53C25003540001), sviluppato dal Conservatorio Statale di Musica "G. Briccialdi" di Terni in collaborazione con il Conservatorio di Musica "A. Scarlatti" di Palermo.

Il progetto studia come trasformare il linguaggio musicale in rappresentazioni visive con l'intelligenza artificiale generativa, pensando prima di tutto a chi è sordo o ipoacusico. Questo deposito contiene il dimostratore, versione 0.10.2: un progetto TouchDesigner, gli script che lo costruiscono e i workflow ComfyUI che generano le immagini.

> Il software è stato realizzato con il finanziamento del Ministero dell'Università e della Ricerca nell'ambito del Bando PRIN AFAM 2024.

## Come funziona

Il prototipo ha due strati con velocità diverse.

| Strato | Che cosa fa | Ritmo |
|---|---|---|
| Rapido | Un segno che risponde subito alla musica: una figura di particelle ispirata alle figure di Chladni, la cui forma dipende da timbro, tonalità, energia e tensione del brano | 60 immagini al secondo |
| Lento | Un'immagine generata da un modello di IA, che veste di materia la figura | Una nuova immagine ogni 3 secondi circa |

Il percorso dei dati:

1. un motore di analisi audio esterno pubblica i descrittori del suono via OSC (porta 9000, un pacchetto ogni 20 ms);
2. TouchDesigner li riceve (`analysis_fast`) e li riporta a tre grandezze, Energia, Piacevolezza e Tensione, più nove schede emotive (`emotion_model`);
3. le tre grandezze guidano il segno (`layer_sign`) e la richiesta a ComfyUI (`layer_semantic_b`);
4. ComfyUI, sulla stessa macchina, restituisce l'immagine, che entra nella scena (`comp`).

Nessuna informazione è affidata al solo colore: ogni scheda emotiva ha colore, forma e movimento propri. Gli impulsi luminosi sono limitati a tre al secondo.

## Contenuto

| Cartella o file | Contenuto |
|---|---|
| `TouchDesigner/LUDWIG_PRIN_0.10_public.toe` | Il progetto TouchDesigner, senza gli strumenti di sviluppo e senza la riproduzione dei brani registrati; invariato dalla versione 0.10 |
| `script/ludwig_build_schema_a.py` | Crea la rete di base e lo strato ComfyUI della prima versione (Schema A) |
| `script/ludwig_build_rhythm.py` | Strato ritmico della prima versione: partitura di prova e particelle su GPU |
| `script/ludwig_build_prin.py` | Ricevitore OSC del motore audio |
| `script/ludwig_build_segno.py` | Modello emotivo, segno, strato generato (Schemi B e C); contiene anche il testo dei due file seguenti |
| `script/ludwig_figura.py` | La figura: dai descrittori alla figura di vibrazione e ai colori delle nove schede |
| `script/ludwig_generazione.py` | La regia: dallo stato emotivo alla richiesta per ComfyUI |
| `script/workflow_schema_b.py`, `script/workflow_schema_c.py` | Generatori dei workflow ComfyUI degli Schemi B e C |
| `script/prin_emulatore.py` | Emulatore del formato OSC del motore audio, per provare il ricevitore senza il motore |
| `script/prin_prova_ritardi_e_falsi_attacchi.py` | Prova su ritardi e falsi attacchi; richiede il motore audio |
| `workflow/` | I tre workflow ComfyUI, nel formato dell'interfaccia e nel formato API |
| `README.md` | La documentazione in inglese, con un glossario dei nomi italiani usati nel progetto |
| `versions.txt` | Versioni dell'ambiente di lavoro e impronte dei file |

## Requisiti

Versioni con cui il prototipo è stato sviluppato e provato (dettagli in `versions.txt`):

- Windows 10, scheda grafica NVIDIA GeForce RTX 2080 Ti da 11 GB;
- TouchDesigner 2025.33230;
- ComfyUI 0.46.3 in locale, con i nodi ComfyUI-TD 1.1.12;
- per lo Schema B il modello SD-Turbo (`sd_turbo.safetensors`); per lo Schema C FLUX.2 [klein] 4B (`flux-2-klein-4b-fp8.safetensors`, `qwen_3_4b.safetensors`, `flux2-vae.safetensors`);
- il motore di analisi audio di Mattia Amato, *LUDWIG Music Features Extraction (Live)* v1.1.0 (https://github.com/mattiaamato-hub/ludwig), chiamato PRIN negli script; non fa parte di questo deposito.

La scena è a 1920×1080. La licenza gratuita Non-Commercial di TouchDesigner limita la risoluzione a 1280×1280: il progetto si apre, ma con quel limite.

## Uso

1. Avviare ComfyUI su `127.0.0.1:8188`. Durante lo sviluppo è stato avviato con `--disable-partner-nodes --reserve-vram 3`.
2. Aprire `TouchDesigner/LUDWIG_PRIN_0.10_public.toe`.
3. Avviare il motore audio, che pubblica su `127.0.0.1:9000`. Senza il motore si può provare il ricevitore con pacchetti sintetici:

   ```
   python script/prin_emulatore.py --seconds 20 --publish-ms 20 --port 9000
   ```

   oppure accendere "Usa la partitura di prova" nel componente `analysis_fast`.
4. Il modello di generazione si sceglie nel parametro "Modello" di `layer_semantic_b`.

Per ricostruire la rete da zero si eseguono dentro TouchDesigner, in quest'ordine, `ludwig_build_schema_a.py`, `ludwig_build_rhythm.py`, `ludwig_build_prin.py` e `ludwig_build_segno.py`; le istruzioni sono nell'intestazione di ciascun file. `ludwig_build_segno.py` crea anche `prin_replay`, uno strumento che riproduce descrittori registrati: i file dei descrittori non sono inclusi, e nel progetto pubblicato il componente è stato tolto.

## Che cosa non è incluso

- Il motore di analisi audio.
- I pesi dei modelli, che si scaricano dalle rispettive pagine e hanno licenze proprie.
- Le registrazioni musicali e i descrittori calcolati sui brani.
- I dati dei test con i partecipanti.

## Stato e limiti

È un dimostratore, non un prodotto finito.

- Su una RTX 2080 Ti la scena resta a 60 immagini al secondo mentre l'IA genera; con FLUX.2 [klein] 4B il tempo mediano di generazione è di 2,5 secondi.
- La mappatura tra suono e segno è calibrata su due soli brani (Wagner, Preludio del "Tristano e Isotta"; Beethoven, Quartetto op. 132, finale): va intesa come una calibrazione, non come un modello verificato.
- Il prototipo non è ancora stato provato con persone sorde o ipoacusiche e non ha regolazioni per il singolo spettatore.
- La Tensione, con i descrittori disponibili, coincide in buona parte con l'ambiguità tonale.
- Lo strato lento produce immagini fisse in sequenza, non video.
- `ludwig_build_segno.py` è prodotto da uno strumento di assemblaggio non incluso; il file è completo così com'è.

## Versioni

| Versione | Modifiche |
|---|---|
| 0.10.2 | Citazione, DOI e nuovo indirizzo del motore di analisi audio. Il progetto TouchDesigner e i workflow sono identici alla versione 0.10; negli script cambia solo il commento iniziale di `ludwig_build_prin.py` |
| 0.10.1 | Documentazione e dati di citazione in inglese, con traduzione italiana. Il progetto TouchDesigner, gli script e i workflow sono identici alla versione 0.10 |
| 0.10 | Prima versione pubblica, documentata in italiano |

## Uso dell'intelligenza artificiale

Le immagini nascono da modelli a pesi aperti eseguiti in locale dentro ComfyUI; il prototipo non usa servizi a pagamento né nodi in cloud. Il codice è stato sviluppato con l'assistenza di Claude (Anthropic).

## Crediti

- Sviluppo del prototipo: Giuseppe Bruno, incarico di ricerca sull'intelligenza artificiale generativa.
- Responsabile scientifica del progetto: Lucrezia Proietti.
- La mappatura tra descrittori, emozioni e segno applica la tabella di lavoro del progetto (Tabella_LUDWIG_v2), di Matteo Marucci.
- Motore di analisi audio: Mattia Amato, *LUDWIG Music Features Extraction (Live)*, https://doi.org/10.5281/zenodo.25753391 (tutte le versioni).

## Licenza

- Codice, workflow e progetto TouchDesigner: licenza MIT, © 2026 Giuseppe Bruno, vedi `LICENSE`.
- Testi di questa documentazione: Creative Commons Attribuzione 4.0 (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/deed.it
- I loghi nella cartella `docs` appartengono ai rispettivi enti e non rientrano in queste licenze.

## Come citare

I dati per la citazione sono nel file `CITATION.cff`. Il codice è pubblicato su https://github.com/giuseppebr1/prin-ludwig; ogni versione è depositata su Zenodo.

> Bruno, G. (2026). *LUDWIG: a prototype for translating music into a real-time visual sign* [Software]. Zenodo. https://doi.org/10.5281/zenodo.25584515

Questo DOI vale per tutte le versioni e porta sempre alla più recente. Ogni versione ha anche un DOI proprio, elencato alla voce "Versions" della pagina Zenodo: per riferirsi a una versione precisa si aggiunge il suo numero alla citazione e si usa quel DOI.

Il motore di analisi audio è un'opera distinta, con una citazione propria. Il prototipo è stato sviluppato con il codice della versione v1.1.0:

> Amato, M. (2026). *LUDWIG Music Features Extraction (Live)* (Version v1.1.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25759468

## Finanziamento

Il software è stato realizzato con il finanziamento del Ministero dell'Università e della Ricerca nell'ambito del Bando PRIN AFAM 2024 (D.D. n. 2214 del 24 dicembre 2024) – progetto "LUDWIG", CUP B53C25003540001.
