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

function disegna(voce) {
  // Ridisegnare a ogni controllo toglierebbe il fuoco ai pulsanti.
  const firma = JSON.stringify([voce.stato, voce.fatti, voce.totale, voce.errore, voce.avvisi]);
  if (firma === voce.firma) return;
  voce.firma = firma;

  const parti = [
    crea("span", voce.file.name, "nome"),
    crea("span", ETICHETTE[voce.stato], `stato ${voce.stato}`),
  ];
  if (voce.stato === "running" && voce.totale) {
    const barra = crea("progress");
    barra.max = voce.totale;
    barra.value = voce.fatti;
    parti.push(barra, crea("span", `${voce.fatti} di ${voce.totale}`));
  }
  if (voce.stato === "done") {
    const scarica = crea("a", "Scarica", "pulsante");
    scarica.href = `/api/jobs/${voce.id}/download`;
    parti.push(pulsante("Anteprima", () => mostraAnteprima(voce)), scarica);
  }
  if (ATTIVI.includes(voce.stato)) {
    parti.push(pulsante("Annulla", () => annulla(voce)));
  } else {
    parti.push(pulsante("Rimuovi", () => rimuovi(voce)));
  }
  if (voce.errore) parti.push(crea("p", voce.errore, "dettaglio errore"));
  for (const avviso of voce.avvisi) parti.push(crea("p", `Avviso: ${avviso}`, "dettaglio"));
  voce.riga.replaceChildren(...parti);
}

function aggiornaPulsanti() {
  $("converti").disabled = !voci.some((v) => v.stato === "chosen");
  $("tutto").hidden = voci.filter((v) => v.stato === "done").length < 2;
}

function cambia(voce, dati) {
  Object.assign(voce, dati);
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
      const job = await chiedi(`/api/jobs?name=${encodeURIComponent(voce.file.name)}`, {
        method: "POST",
        body: voce.file,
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

function rimuovi(voce) {
  voci.splice(voci.indexOf(voce), 1);
  voce.riga.remove();
  aggiornaPulsanti();
}

async function mostraAnteprima(voce) {
  try {
    const dati = await chiedi(`/api/jobs/${voce.id}/preview`);
    $("anteprima-titolo").textContent = voce.file.name;
    $("anteprima-testo").textContent = dati.text;
    $("anteprima-nota").hidden = !dati.truncated;
    $("anteprima").hidden = false;
    $("anteprima").scrollIntoView({ behavior: "smooth" });
  } catch (errore) {
    cambia(voce, { errore: messaggio(errore) });
  }
}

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
  for (const voce of voci.filter((v) => v.stato === "chosen")) cambia(voce, { stato: "waiting" });
  carica();
});

$("tutto").addEventListener("click", () => {
  const pronti = voci.filter((v) => v.stato === "done").map((v) => `id=${v.id}`);
  window.location.href = `/api/download.zip?${pronti.join("&")}`;
});

$("chiudi").addEventListener("click", () => {
  $("anteprima").hidden = true;
});

chiedi("/api/formats")
  .then((dati) => {
    $("formati").textContent = dati.extensions.join("  ");
  })
  .catch(() => {});
