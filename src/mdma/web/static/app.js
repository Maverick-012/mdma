"use strict";

// I nomi dei file e i testi arrivano dai documenti: si inseriscono solo con textContent.
const $ = (id) => document.getElementById(id);
const HEADERS = { "X-MDMA": "1" };
const ATTIVI = ["waiting", "uploading", "queued", "running"];
const ETICHETTE = {
  chosen: "da convertire",
  waiting: "in attesa",
  uploading: "caricamento…",
  queued: "in attesa",
  running: "in corso…",
  done: "✓ pronto",
  error: "✗ non convertito",
  cancelled: "annullato",
};

const voci = [];
let caricando = false;
let inAnteprima = null;
const MEMORIA = "mdma-lavori";

// Si ricordano i lavori avviati, così ricaricando la pagina i risultati non si perdono.
function ricorda() {
  const lavori = voci
    .filter((v) => v.id)
    .map((v) => ({ id: v.id, nome: v.file.name, link: v.link }));
  sessionStorage.setItem(MEMORIA, JSON.stringify(lavori));
}

async function ripristina() {
  for (const { id, nome, link } of JSON.parse(sessionStorage.getItem(MEMORIA) || "[]")) {
    try {
      const job = await chiedi(`/api/jobs/${id}`);
      // Il file originale non c'è più: niente «Riprova».
      const voce = { link, file: { name: nome }, perso: !link, avvisi: [], riga: crea("li") };
      voci.push(voce);
      $("elenco").append(voce.riga);
      cambia(voce, daServer(job));
      segui(voce);
    } catch {
      // Il programma è stato riavviato: quel lavoro non esiste più.
    }
  }
  ricorda();
}

function chiudiAnteprima() {
  const voce = inAnteprima;
  const aveva = $("anteprima").contains(document.activeElement);
  inAnteprima = null;
  $("anteprima").hidden = true;
  // Chi usa la tastiera torna al pulsante da cui era partito.
  if (aveva && voce) metti(voce.riga, "Anteprima");
}

function metti(riga, testo) {
  const comandi = [...riga.querySelectorAll("button, a")];
  (comandi.find((c) => c.textContent === testo) || comandi[0])?.focus();
}

function crea(tag, testo, classe) {
  const elemento = document.createElement(tag);
  if (testo) elemento.textContent = testo;
  if (classe) elemento.className = classe;
  return elemento;
}

function pulsante(testo, azione) {
  const bottone = crea("button", testo, "secondario");
  bottone.addEventListener("click", azione);
  return bottone;
}

function aggiungi(files) {
  for (const file of files) {
    const voce = { file, stato: "chosen", avvisi: [], riga: crea("li") };
    voci.push(voce);
    $("elenco").append(voce.riga);
    disegna(voce);
  }
  aggiornaPulsanti();
}

function aggiungiLink(link) {
  // Una voce senza file: il nome è il link, il resto funziona allo stesso modo.
  const voce = { link, file: { name: link }, stato: "chosen", avvisi: [], riga: crea("li") };
  voci.push(voce);
  $("elenco").append(voce.riga);
  disegna(voce);
  aggiornaPulsanti();
}

function disegna(voce) {
  // Ridisegnare a ogni controllo toglierebbe il fuoco ai pulsanti.
  const firma = JSON.stringify([voce.stato, voce.fatti, voce.totale, voce.errore, voce.avvisi]);
  if (firma === voce.firma) return;
  voce.firma = firma;

  const parti = [
    // Per un video, a lavoro finito si mostra il titolo invece del link.
    crea("span", (voce.link && voce.risultato) || voce.file.name, "nome"),
    crea("span", ETICHETTE[voce.stato], `stato ${voce.stato}`),
  ];
  if (voce.stato === "running" && voce.totale) {
    const barra = crea("progress");
    barra.max = voce.totale;
    barra.value = voce.fatti;
    parti.push(barra, crea("span", `${voce.fatti} di ${voce.totale}${rimanente(voce)}`));
  }
  if (voce.stato === "done") {
    const scarica = crea("a", "Scarica", "pulsante");
    scarica.href = `/api/jobs/${voce.id}/download`;
    scarica.addEventListener("click", (evento) => {
      evento.preventDefault();
      scaricaSeEsiste([voce], scarica.href);
    });
    parti.push(pulsante("Anteprima", () => mostraAnteprima(voce)), scarica);
  }
  if (ATTIVI.includes(voce.stato)) {
    parti.push(pulsante("Annulla", () => annulla(voce)));
  } else {
    if (!voce.perso && (voce.stato === "cancelled" || voce.stato === "error")) {
      parti.push(pulsante("Riprova", () => riprova(voce)));
    }
    parti.push(pulsante("Rimuovi", () => rimuovi(voce)));
  }
  if (voce.errore) parti.push(crea("p", voce.errore, "dettaglio errore"));
  for (const avviso of voce.avvisi) parti.push(crea("p", `Avviso: ${avviso}`, "dettaglio"));
  // Ridisegnando la riga non si deve perdere il fuoco della tastiera.
  const attivo = voce.riga.contains(document.activeElement) && document.activeElement.textContent;
  voce.riga.replaceChildren(...parti);
  if (attivo) metti(voce.riga, attivo);
}

// Se il programma è stato riavviato il risultato non c'è più: meglio dirlo sulla riga che
// lasciare il browser su una pagina di errore.
async function scaricaSeEsiste(daScaricare, indirizzo) {
  let mancanti = 0;
  for (const voce of daScaricare) {
    try {
      await chiedi(`/api/jobs/${voce.id}`);
    } catch (errore) {
      mancanti += 1;
      if (!(errore instanceof TypeError)) cambia(voce, { stato: "error", errore: errore.message });
    }
  }
  if (!mancanti) window.location.href = indirizzo;
}

function rimanente(voce) {
  // Stima sul ritmo delle pagine lette da quando si guarda, non su quelle già salvate.
  voce.primo ??= { istante: Date.now(), fatti: voce.fatti };
  const letti = voce.fatti - voce.primo.fatti;
  const trascorsi = (Date.now() - voce.primo.istante) / 1000;
  if (letti <= 0 || trascorsi < 3 || voce.fatti >= voce.totale) return "";
  const secondi = (trascorsi / letti) * (voce.totale - voce.fatti);
  const durata = secondi < 90 ? `${Math.round(secondi)} secondi` : `${Math.round(secondi / 60)} minuti`;
  return ` · circa ${durata} rimanenti`;
}

function aggiornaPulsanti() {
  $("converti").disabled = !voci.some((v) => v.stato === "chosen");
  $("tutto").hidden = voci.filter((v) => v.stato === "done").length < 2;
}

function cambia(voce, dati) {
  const prima = voce.stato;
  Object.assign(voce, dati);
  // Ai lettori di schermo si annunciano solo gli esiti, non ogni passo dell'avanzamento.
  if (voce.stato !== prima && ["done", "error", "cancelled"].includes(voce.stato)) {
    const esito = ETICHETTE[voce.stato].replace(/^[✓✗] /, "");
    $("annunci").textContent = `${voce.file.name}: ${esito}. ${voce.errore || ""}`;
  }
  if (voci.includes(voce)) ricorda();
  disegna(voce);
  aggiornaPulsanti();
}

function daServer(job) {
  return {
    id: job.id,
    stato: job.state,
    fatti: job.done,
    totale: job.total,
    errore: job.error,
    risultato: job.output,
    avvisi: job.warnings,
  };
}

async function chiedi(url, opzioni = {}) {
  let risposta;
  try {
    risposta = await fetch(url, { ...opzioni, headers: HEADERS });
  } catch (errore) {
    if (errore.name !== "AbortError") $("avviso-server").hidden = false;
    throw errore;
  }
  $("avviso-server").hidden = true;
  const dati = await risposta.json().catch(() => ({}));
  if (!risposta.ok) {
    throw new Error(typeof dati.detail === "string" ? dati.detail : "Richiesta non riuscita.");
  }
  return dati;
}

async function carica() {
  if (caricando) return;
  caricando = true;
  let voce;
  // Un file alla volta, per non riempire il disco di copie temporanee tutte insieme.
  while ((voce = voci.find((v) => v.stato === "waiting"))) {
    voce.interruttore = new AbortController();
    cambia(voce, { stato: "uploading" });
    try {
      const parametri = new URLSearchParams(
        voce.link ? { url: voce.link, ...voce.opzioni } : { name: voce.file.name, ...voce.opzioni },
      );
      const job = await chiedi(`/api/${voce.link ? "youtube" : "jobs"}?${parametri}`, {
        method: "POST",
        body: voce.link ? undefined : voce.file,
        signal: voce.interruttore.signal,
      });
      cambia(voce, daServer(job));
      // «Annulla» premuto mentre la risposta stava arrivando.
      if (voce.interruttore.signal.aborted) await annulla(voce);
      else segui(voce);
    } catch (errore) {
      if (errore.name === "AbortError") cambia(voce, { stato: "cancelled" });
      else cambia(voce, { stato: "error", errore: messaggio(errore) });
    }
  }
  caricando = false;
}

function messaggio(errore) {
  return errore instanceof TypeError
    ? "Caricamento non riuscito: il programma non risponde o il file non è leggibile."
    : errore.message;
}

async function segui(voce) {
  while (ATTIVI.includes(voce.stato)) {
    await new Promise((fine) => setTimeout(fine, 500));
    try {
      cambia(voce, daServer(await chiedi(`/api/jobs/${voce.id}`)));
    } catch (errore) {
      // Se il programma non risponde si riprova; se risponde con un errore ci si ferma.
      if (!(errore instanceof TypeError)) cambia(voce, { stato: "error", errore: errore.message });
    }
  }
}

async function annulla(voce) {
  if (voce.interruttore) voce.interruttore.abort();
  if (!voce.id) {
    cambia(voce, { stato: "cancelled" });
    return;
  }
  try {
    cambia(voce, daServer(await chiedi(`/api/jobs/${voce.id}/cancel`, { method: "POST" })));
  } catch (errore) {
    cambia(voce, { errore: messaggio(errore) });
  }
}

function riprova(voce) {
  if (inAnteprima === voce) chiudiAnteprima();
  Object.assign(voce, { id: undefined, primo: undefined, errore: null, avvisi: [], totale: null });
  cambia(voce, { stato: "waiting", opzioni: leggiOpzioni() });
  metti(voce.riga, "Annulla");
  carica();
}

function leggiOpzioni() {
  return {
    language: $("lingua").value,
    ocr: $("ocr").value,
    pages: $("pagine").value,
    split: $("dividi").checked,
    images: $("immagini").checked,
    tokens: $("blocchi").checked ? $("token").value || "6000" : "",
  };
}

function rimuovi(voce) {
  voci.splice(voci.indexOf(voce), 1);
  voce.riga.remove();
  if (inAnteprima === voce) chiudiAnteprima();
  ricorda();
  aggiornaPulsanti();
}

async function mostraAnteprima(voce) {
  try {
    const dati = await chiedi(`/api/jobs/${voce.id}/preview`);
    $("anteprima-titolo").textContent = voce.file.name;
    $("anteprima-testo").textContent = dati.text;
    $("anteprima-nota").hidden = !dati.truncated;
    $("anteprima").hidden = false;
    inAnteprima = voce;
    $("anteprima").scrollIntoView({ behavior: "smooth" });
    $("anteprima-titolo").focus({ preventScroll: true });
  } catch (errore) {
    cambia(voce, { errore: messaggio(errore) });
  }
}

$("modulo-link").addEventListener("submit", (evento) => {
  evento.preventDefault();
  const link = $("link").value.trim();
  if (link) aggiungiLink(link);
  $("link").value = "";
});

$("file").addEventListener("change", (evento) => {
  aggiungi(evento.target.files);
  evento.target.value = "";
});

// Senza questo, un file lasciato fuori dalla zona verrebbe aperto dal browser.
for (const tipo of ["dragover", "drop"]) {
  document.addEventListener(tipo, (evento) => evento.preventDefault());
}
$("zona").addEventListener("dragover", () => $("zona").classList.add("sopra"));
$("zona").addEventListener("dragleave", () => $("zona").classList.remove("sopra"));
$("zona").addEventListener("drop", (evento) => {
  $("zona").classList.remove("sopra");
  aggiungi(evento.dataTransfer.files);
});

$("converti").addEventListener("click", () => {
  const opzioni = leggiOpzioni();
  for (const voce of voci.filter((v) => v.stato === "chosen")) {
    cambia(voce, { stato: "waiting", opzioni });
  }
  carica();
});

$("tutto").addEventListener("click", () => {
  const pronti = voci.filter((v) => v.stato === "done");
  scaricaSeEsiste(pronti, `/api/download.zip?${pronti.map((v) => `id=${v.id}`).join("&")}`);
});

// Chi cambia il numero di token vuole dividere in blocchi.
$("token").addEventListener("input", () => {
  $("blocchi").checked = true;
});

$("chiudi").addEventListener("click", chiudiAnteprima);

// Un caricamento in corso andrebbe perso: il browser chiede conferma.
window.addEventListener("beforeunload", (evento) => {
  if (voci.some((v) => ["waiting", "uploading"].includes(v.stato))) evento.preventDefault();
});

ripristina();

chiedi("/api/formats")
  .then((dati) => {
    $("formati").textContent = dati.extensions.join("  ");
  })
  .catch(() => {});
