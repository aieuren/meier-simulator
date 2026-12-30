const $ = (id) => document.getElementById(id);

//: Samma tak som servern (MAX_MATCHES i meier/web/app.py).
const MAX_MATCHES = 2000;

// FastAPI svarar med en lista av valideringsfel i ``detail`` när ett fält är
// fel. Skrivs den ut rakt av blir meddelandet "[object Object]".
function errorText(err) {
  const detail = err && err.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => fieldError(d)).join("; ");
  }
  if (detail && typeof detail === "object") return detail.msg || JSON.stringify(detail);
  return "";
}

function fieldError(d) {
  if (typeof d === "string") return d;
  if (d && (d.msg || d.detail)) return d.msg || d.detail;
  return JSON.stringify(d);
}

let state = {
  role: "cecilia",
  ranking: [],
  active: [],
  rolesData: null,
  // Simuleringen har sitt eget bord, skilt från valet i fliken Spelarna.
  simBord: [],
  simStandard: [],
};

async function boot() {
  setupTabs();

  // Fyll tärningsval
  for (const sel of [$("die1"), $("die2")]) {
    for (let i = 1; i <= 6; i++) {
      const o = document.createElement("option");
      o.value = i;
      o.textContent = i;
      sel.appendChild(o);
    }
  }
  $("die1").value = "2";
  $("die2").value = "5";

  const res = await fetch("/api/roles");
  const data = await res.json();
  state.ranking = data.ranking;
  state.rolesData = data;
  state.active = data.active || (data.roles || []).filter((r) => r.active).map((r) => r.key);
  await laddaSimBord();

  renderPlayers(data);
  renderProfiler(data);
  renderRoleCards(data);
  laddaTaktik();

  // Tidigare påstående + motståndarens påstående. Meier går inte att höja,
  // så det erbjuds inte som tidigare påstående.
  for (const v of data.ranking) {
    if (v.value === 21) continue;  // Meier
    const o1 = document.createElement("option");
    o1.value = v.value;
    o1.textContent = v.name;
    $("previousClaim").appendChild(o1);
  }
  for (const v of data.ranking) {
    const o = document.createElement("option");
    o.value = v.value;
    o.textContent = v.name;
    $("oppClaim").appendChild(o);
  }

  // Poängordning
  const rank = $("ranking");
  data.ranking.forEach((v) => {
    const s = document.createElement("span");
    s.textContent = v.name;
    rank.appendChild(s);
  });

  updatePreview();
  $("die1").onchange = updatePreview;
  $("die2").onchange = updatePreview;
  $("announceBtn").onclick = doAnnounce;
  $("decideBtn").onclick = doDecide;
  $("newSessionBtn").onclick = newSession;
  $("okBtn").onclick = advanceSession;
  $("roundBtn").onclick = () => runSession("/api/session/round", "roundBtn", "Spelar…", "Till slut på omgång");
  $("runBtn").onclick = () => runSession("/api/session/run", "runBtn", "Spelar…", "Till syn");
  $("endBtn").onclick = () => runSession("/api/session/end", "endBtn", "Spelar klart…", "Hela matchen");
  $("matchRunBtn").onclick = runMatchSeries;
  $("kvittoCopy").onclick = (e) => copyKvitto("kvitto", e.target);
  $("matchKvittoCopy").onclick = (e) => copyKvitto("matchKvitto", e.target);
  // Kvotraden gäller bara när serien använder LLM:en i någon av
  // rollerna. Kryssar man i en ruta ska raden komma tillbaka direkt.
  const onLlmSwitch = () => {
    if (_quota) renderQuotaLine(_quota);
  };
  $("matchDecideWithLlm").onchange = onLlmSwitch;
  $("matchReadWithLlm").onchange = onLlmSwitch;

  // Om en matchserie redan kör i servern (t.ex. efter omladdning): visa och följ.
  setupMatchListSection();
  resumeMatchSeries();
  setupSim();


  setupLogRepo();
  setupQuota();
  // Kvoten tickar nedan medan en serie spelas, så raden hålls färsk även när
  // serien står stilla mellan matcherna.
  setInterval(setupQuota, 60000);
  setupAnalysis();
  setupSimAnalysis();
}

function setupTabs() {
  const tabs = document.querySelectorAll(".tab");
  tabs.forEach((tab) => {
    tab.onclick = () => {
      tabs.forEach((t) => {
        const on = t === tab;
        t.classList.toggle("active", on);
        t.setAttribute("aria-selected", on ? "true" : "false");
      });
      document.querySelectorAll(".tab-panel").forEach((p) => {
        p.hidden = p.id !== tab.dataset.tab;
      });
      if (tab.dataset.tab === "tab-spel") setupQuota();
    };
  });
}

// -- Flik 1: rollerna och deras profiler --------------------------------------

function playerCard(r) {
  const div = document.createElement("div");
  const on = state.active.includes(r.key);
  div.className = "player-card" + (on ? "" : " off");
  div.dataset.key = r.key;
  const p = r.params || {};
  const tal = [
    `försiktighet ${Math.round((p.caution ?? 0) * 100)} %`,
    `statistiktilltro ${Math.round((p.statistics_trust ?? 0) * 100)} %`,
    `oförutsägbarhet ${Math.round((p.unpredictability ?? 0) * 100)} %`,
    `motståndarprofilering ${Math.round((p.opponent_profiling ?? 0) * 100)} %`,
  ];
  // Förmågorna står bara med när de inte är standard: de hör till få spelare.
  if (p.förutseende) tal.push(`förutseende ${Math.round(p.förutseende * 100)} %`);
  if (p.minne) tal.push(`minne ${p.minne} avslöjanden`);
  const numbers = tal.join(" · ");
  const style = r.style_text || numbers;
  const kind = r.uses_llm ? "" : " · basmodell utan LLM";
  // En slumpspelare har ingen fast profil: talen nedan är mallen, inte profilen.
  const style2 = r.slump
    ? "Slumpspelare · fyra profiltal och taktikens elva tal dras om för varje match · en serie drar en gång i början"
    : style;
  div.innerHTML = `
    <div class="player-head">
      <div class="player-name">${r.name}${r.slump ? ' <span class="slump-tag">slump</span>' : ""}</div>
      <label class="player-check">
        <input type="checkbox" ${on ? "checked" : ""} />
        <span>Spelar</span>
      </label>
    </div>
    <div class="player-desc">${r.description}</div>
    <p class="player-style">${style2}${kind}</p>
  `;
  const box = div.querySelector("input");
  box.onchange = () => togglePlayer(r.key, box.checked, box);
  return div;
}

function laddaTaktik(roll) {
  const fråga = roll ? `?roll=${encodeURIComponent(roll)}` : "";
  fetch(`/api/taktik${fråga}`)
    .then((r) => r.json())
    .then(renderTaktik)
    .catch(() => {});
}

function taktikNamn(data) {
  return data.taktik === "default" ? "bastaktiken" : data.taktik;
}

function renderTaktik(data) {
  const body = $("taktikRader");
  if (!body) return;
  body.innerHTML = "";
  const grupper = { antaganden: "Antaganden om bordet", beteende: "Beteende" };
  let senaste = null;
  for (const rad of data.tal || []) {
    if (rad.block !== senaste) {
      senaste = rad.block;
      const grupp = document.createElement("tr");
      grupp.className = "taktik-grupp";
      const cell = document.createElement("th");
      cell.colSpan = 3;
      cell.scope = "rowgroup";
      cell.textContent = grupper[rad.block] || rad.block;
      grupp.appendChild(cell);
      body.appendChild(grupp);
    }
    const tr = document.createElement("tr");
    const namn = document.createElement("td");
    namn.className = "taktik-attribut";
    namn.textContent = rad.namn || rad.nyckel;
    const varde = document.createElement("td");
    varde.className = "taktik-varde";
    varde.textContent = rad.visas;
    const mening = document.createElement("td");
    mening.className = "taktik-mening";
    mening.textContent = rad.mening;
    tr.append(namn, varde, mening);
    body.appendChild(tr);
  }
  const väljare = $("taktikRoll");
  if (väljare) {
    väljare.innerHTML = "";
    for (const v of data.val || []) {
      const o = document.createElement("option");
      o.value = v.roll;
      o.textContent = v.spelare;
      väljare.appendChild(o);
    }
    väljare.value = data.roll;
    väljare.onchange = () => laddaTaktik(väljare.value);
  }
  const rubrik = $("taktikRubrik");
  if (rubrik) {
    const namn = taktikNamn(data);
    rubrik.textContent = namn[0].toUpperCase() + namn.slice(1);
  }
  const beskrivning = $("taktikBeskrivning");
  if (beskrivning) beskrivning.textContent = data.beskrivning;
  const fil = $("taktikFil");
  if (fil) {
    fil.textContent =
      `${data.spelare} spelar ${taktikNamn(data)}, som står i ${data.fil}. ` +
      `Ändrar du ett tal spelar taktiken annorlunda vid nästa serie.`;
  }
  const kliv = $("taktikBluffkliv");
  if (kliv) kliv.textContent = `Bluffhöjning (${data.bluffkliv}): ${data.bluffkliv_text}`;
  const regler = $("taktikRegler");
  if (regler) {
    const taktikregler = data.taktikregler || [];
    regler.textContent = taktikregler.length
      ? "Taktikregler: " +
        taktikregler.map((r) => `om ${r.om} → ${r.gör}`).join("; ")
      : "Inga taktikregler i filen, alltså inget svar där spelvärdet räknas på " +
        "annat sätt. En LLM-spelare väljer sina drag själv och räknar inte alls.";
  }
}

function renderProfiler(data) {
  const body = $("profilRader");
  if (!body) return;
  body.innerHTML = "";
  const pct = (v) => `${Math.round((v ?? 0) * 100)} %`;
  for (const r of data.roles || []) {
    const p = r.params || {};
    const tr = document.createElement("tr");
    for (const text of [
      r.name,
      r.profil || "",
      pct(p.caution),
      pct(p.statistics_trust),
      pct(p.unpredictability),
      pct(p.opponent_profiling),
    ]) {
      const td = document.createElement("td");
      td.textContent = text;
      tr.appendChild(td);
    }
    body.appendChild(tr);
  }
}

function renderPlayers(data) {
  const list = $("playerList");
  if (!list) return;
  state.rolesData = data;
  list.innerHTML = "";
  const roles = data.roles || [];
  roles.forEach((r) => list.appendChild(playerCard(r)));

  const active = roles.filter((r) => state.active.includes(r.key));
  const llm = active.filter((r) => r.uses_llm).length;
  const heading = $("playersHeading");
  if (heading) heading.textContent = "Spelarna";
  const intro = $("playersIntro");
  if (intro) {
    const modelText = llm === 0
      ? "Ingen av dem använder LLM"
      : llm === 1
        ? "En av dem fattar sina beslut med en LLM"
        : `${llm} av dem fattar sina beslut med en LLM`;
    intro.textContent =
      `${active.length} av ${roles.length} spelare är med. Kryssa för vilka som ska ` +
      `spela – valet gäller hela simulatorn, både sessioner och matchserier. ` +
      `${modelText}; resten är grundtaktik. Varje spelare ser bara den information ` +
      `en riktig spelare skulle ha, och repliken byggs lokalt ur draget.`;
  }
  renderActiveLine();
  renderMatchPick();
  renderSimPick();
}

// Rollistan i fliken Enskild spelare visar bara dem som är med.
function renderRoleCards(data) {
  const list = $("roleList");
  if (!list) return;
  list.innerHTML = "";
  const roles = (data.roles || []).filter((r) => state.active.includes(r.key));
  if (!roles.some((r) => r.key === state.role)) {
    state.role = roles.length ? roles[0].key : null;
  }
  roles.forEach((r) => {
    const div = document.createElement("div");
    div.className = "role" + (r.key === state.role ? " active" : "");
    div.dataset.key = r.key;
    div.innerHTML = `<span class="rname">${r.name}</span><span class="rdesc">${r.description}</span>`;
    div.onclick = () => {
      state.role = r.key;
      document.querySelectorAll(".role").forEach((el) => el.classList.toggle("active", el.dataset.key === r.key));
    };
    list.appendChild(div);
  });
}

// Raden längst ner i fliken Spelarna: vilka som är med just nu.
function renderActiveLine() {
  const line = $("activePlayersLine");
  if (!line || !state.rolesData) return;
  const names = (state.rolesData.roles || [])
    .filter((r) => state.active.includes(r.key))
    .map((r) => r.name);
  line.className = "active-line";
  if (!names.length) {
    line.textContent = "";
    return;
  }
  const head = names.slice(0, -1).join(", ");
  line.textContent = `Aktiva spelare: ${head ? `${head} och ` : ""}${names[names.length - 1]}.`;
}

// Fel om valet inte går att spara, i rutan där blicken redan är: kortens ruta i
// fliken Spelarna, krysslistans ruta i Matchserie.
function showActiveError(msg, id = "playersError") {
  const box = $(id);
  if (!box) return;
  box.hidden = !msg;
  box.textContent = msg || "";
}

async function togglePlayer(key, on, box, warnId = "playersError") {
  const next = on ? [...state.active, key] : state.active.filter((k) => k !== key);
  if (next.length < 2) {
    box.checked = true;
    showActiveError("Minst två spelare måste vara med.", warnId);
    return;
  }
  try {
    const res = await fetch("/api/players", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ roles: next }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    state.active = data.active;
  } catch (err) {
    box.checked = !on;
    showActiveError(`Kunde inte spara valet: ${err.message}`, warnId);
    return;
  }
  showActiveError("", warnId);
  renderPlayers(state.rolesData);
  renderRoleCards(state.rolesData);
}

function readDice(a, b) {
  const hi = Math.max(a, b);
  const lo = Math.min(a, b);
  return hi * 10 + lo;
}

function updatePreview() {
  const a = +$("die1").value;
  const b = +$("die2").value;
  $("dicePreview").textContent = readDice(a, b);
}

async function doAnnounce() {
  const btn = $("announceBtn");
  const card = $("resultCard");
  btn.disabled = true;
  card.hidden = false;
  $("verdict").textContent = "Tänker…";
  $("verdict").className = "verdict loading";
  $("say").textContent = "";
  $("facts").innerHTML = "";
  $("reasoning").textContent = "";

  const body = {
    die1: +$("die1").value,
    die2: +$("die2").value,
    role: state.role,
  };
  const prev = $("previousClaim").value;
  if (prev) body.previous_claim = +prev;

  try {
    const res = await fetch("/api/announce", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderAnnounce(data);
  } catch (err) {
    $("verdict").textContent = "Fel: " + err.message;
    $("verdict").className = "verdict error";
  } finally {
    btn.disabled = false;
  }
}

function renderAnnounce(data) {
  const a = data.announcement;
  const v = $("verdict");
  v.className = "verdict " + (a.truth ? "truth" : "bluff");
  v.textContent = a.truth ? "Sanning" : "Bluff";

  $("say").textContent = a.line ? `“${a.line}”` : "";

  const facts = $("facts");
  facts.innerHTML = "";
  if (data.previous_claim) {
    v.className = "verdict " + (a.unseen ? "bluff" : "truth");
    v.textContent = a.unseen
      ? "Slag utan att titta"
      : "Slag med titt";
  }

  const rows = [["Tärningarna visar", data.shown_name]];
  if (data.previous_claim) {
    rows.push(["Spelaren valde", a.unseen ? "att inte titta" : "att titta"]);
  }
  rows.push(["Spelaren säger", a.claim_name]);
  if (!a.unseen) rows.push(["Bluff?", a.bluff ? "Ja" : "Nej"]);
  if (data.previous_claim) rows.push(["Tidigare påstående", data.previous_claim]);
  rows.forEach(([k, val]) => {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = val;
    facts.append(dt, dd);
  });

  const why = [a.choice_reasoning, a.reasoning].filter(Boolean).join(" ");
  $("reasoning").textContent = why ? "Motivering: " + why : "";
}

async function doDecide() {
  const btn = $("decideBtn");
  const out = $("decision");
  btn.disabled = true;
  out.hidden = false;
  out.textContent = "Tänker…";
  out.className = "verdict loading";

  try {
    const res = await fetch("/api/decide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ claim: +$("oppClaim").value, role: state.role, lives: 3 }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    let text = `Spelaren väljer: ${data.action.toUpperCase()}`;
    if (data.claim_name) text += ` → ${data.claim_name}`;
    if (data.line) text += `  “${data.line}”`;
    out.textContent = text;
    out.className = "verdict";
    if (data.reasoning) {
      const r = document.createElement("div");
      r.className = "reasoning";
      r.textContent = "Motivering: " + data.reasoning;
      out.appendChild(r);
    }
    if (data.note) {
      const n = document.createElement("div");
      n.className = "reasoning";
      n.textContent = data.note;
      out.appendChild(n);
    }
  } catch (err) {
    out.textContent = "Fel: " + err.message;
    out.className = "verdict error";
  } finally {
    btn.disabled = false;
  }
}

// -- Interaktiv spelsession -------------------------------------------------

async function newSession() {
  const btn = $("newSessionBtn");
  btn.disabled = true;
  btn.textContent = "Startar…";
  try {
    const res = await fetch("/api/session/new", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        // Skicka med valet: servern nollställer det vid omstart, och då ska
        // bordet ändå bli det som står ikryssat på skärmen.
        roles: state.active,
        decide_with_llm: $("sessionDecideWithLlm").checked,
        read_with_llm: $("sessionReadWithLlm").checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderSession(data);
  } catch (err) {
    $("log").innerHTML = `<p class="error">Fel: ${err.message}</p>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Ny session";
  }
}

async function advanceSession() {
  const btn = $("okBtn");
  setSessionBusy(true);
  btn.textContent = "Spelaren svarar…";
  try {
    const res = await fetch("/api/session/advance", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderSession(data);
  } catch (err) {
    $("log").insertAdjacentHTML("afterbegin", `<p class="error">Fel: ${err.message}</p>`);
  } finally {
    setSessionBusy(false);
    btn.textContent = "Ett drag";
  }
}

// Kör flödet vidare med ett anrop: till en syn, till omgångens slut eller hela matchen.
async function runSession(path, btnId, busyLabel, idleLabel) {
  const btn = $(btnId);
  setSessionBusy(true);
  btn.textContent = busyLabel;
  try {
    const res = await fetch(path, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderSession(data);
  } catch (err) {
    $("log").insertAdjacentHTML("afterbegin", `<p class="error">Fel: ${err.message}</p>`);
  } finally {
    setSessionBusy(false);
    btn.textContent = idleLabel;
  }
}

const SESSION_BTNS = ["okBtn", "runBtn", "roundBtn", "endBtn"];

// Lås alla styrknappar medan ett anrop pågår, så inget dubbelklick hinner iväg.
function setSessionBusy(busy) {
  for (const id of SESSION_BTNS) {
    const b = $(id);
    if (b) b.disabled = busy;
  }
}

const DICE_FACE = ["", "⚀", "⚁", "⚂", "⚃", "⚄", "⚅"];

function diceFaces(dice) {
  if (!Array.isArray(dice) || dice.length < 2) return "";
  return dice
    .slice(0, 2)
    .map((d) => `<span class="die" title="tärning ${d}">${DICE_FACE[d] || d}</span>`)
    .join("");
}

function textOr(value, fallback) {
  return value === undefined || value === null || value === "" ? fallback : value;
}

// Kvittot: profilerna och resultatet som ren text, att kopiera och spara.
function renderKvitto(preId, boxId, text) {
  const box = $(boxId);
  const pre = $(preId);
  if (!box || !pre) return;
  pre.textContent = text || "";
  box.hidden = !text;
}

async function copyKvitto(preId, button) {
  const pre = $(preId);
  if (!pre || !pre.textContent) return;
  try {
    await navigator.clipboard.writeText(pre.textContent);
  } catch (e) {
    // Urklippshanteraren kräver https eller localhost. Markera texten i
    // stället, så går den att kopiera för hand.
    const urval = window.getSelection();
    const omrade = document.createRange();
    omrade.selectNodeContents(pre);
    urval.removeAllRanges();
    urval.addRange(omrade);
    button.textContent = "Markerad – tryck Ctrl+C";
    setTimeout(() => (button.textContent = "Kopiera"), 3000);
    return;
  }
  button.textContent = "Kopierat";
  setTimeout(() => (button.textContent = "Kopiera"), 1500);
}

function renderSession(data) {
  const finished = data.phase === "finished";
  const pending = data.pending || {};

  renderOrderNote(data);
  // När matchen är slut samlas bilderna i loggens sista block i stället.
  renderViews(finished ? null : data.views);
  renderLog(data.log, data.result, data.assessment);
  renderResultNote(finished ? data.winner : null);
  renderKvitto("kvitto", "kvittoBox", data.kvitto);
  placeControls(data, pending);
}

// Vinnarraden står efter loggen: den är slutsatsen, inte ingången.
function renderResultNote(winner) {
  const note = $("resultNote");
  if (!note) return;
  if (winner) {
    note.innerHTML = `Matchen är slut. <strong>${escapeHtml(winner.name)}</strong> vinner!`;
    note.hidden = false;
  } else {
    note.hidden = true;
    note.innerHTML = "";
  }
}

// Motståndarbilder: bilden spelarna hade med sig in i matchen. Den räknas bara
// om vid matchslut, så under första matchen är rutan tom — säg det i stället
// för att dölja den. Vid matchslut samlas bilderna i loggens sista block.
function renderViews(views) {
  const box = $("viewsBox");
  const list = $("viewsList");
  if (!box || !list) return;
  if (views === null) {
    box.hidden = true;
    return;
  }
  const rows = (views || []).filter((v) => (v.profiles || []).length > 0);
  box.hidden = false;
  list.innerHTML = "";
  if (rows.length === 0) {
    list.innerHTML =
      '<p class="hint">Ingen bild än. Spelarna bedömer varandra när matchen är slut.</p>';
    return;
  }
  rows.forEach((v) => {
    const card = document.createElement("div");
    card.className = "view-card";
    const items = v.profiles
      .map(
        (p) => `
        <li class="view-item">
          <span class="view-opp">${escapeHtml(p.opponent)}</span>
          <span class="view-text">${escapeHtml(p.text)}</span>
        </li>`
      )
      .join("");
    card.innerHTML = `
      <div class="view-agent">${escapeHtml(v.agent)}s bild av de andra</div>
      <ul class="view-items">${items}</ul>
    `;
    list.appendChild(card);
  });
}

// Visa spelordningen – slumpas fram vid Ny session.
function renderOrderNote(data) {
  const box = $("orderNote");
  if (!box) return;
  const order = data.order || [];
  if (order.length === 0) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const chain = order
    .map((p) => `<span class="order-player">${escapeHtml(p.name)}</span>`)
    .join('<span class="order-arrow">→</span>');
  box.innerHTML = `
    <div class="order-title">Spelordning</div>
    <div class="order-chain">${chain}</div>
  `;
}

// Flytta OK-knappen till tärningsutfallet i loggen och visa vad som väntar.
function placeControls(data, pending) {
  const ctl = $("pendingCtl");
  const log = $("log");
  const what = $("pendingWhat");

  if (data.phase === "finished") {
    ctl.hidden = true;
    what.textContent = "";
    return;
  }

  ctl.hidden = false;
  if (data.step_kind === "roll") {
    what.textContent = `${textOr((data.current || {}).name, "?")} ska säga sitt påstående`;
  } else if (data.step_kind === "lap_end") {
    what.textContent = `${textOr((data.current || {}).name, "?")} får bägaren tillbaka och väljer: syna eller höja`;
  } else {
    what.textContent = `${textOr((data.current || {}).name, "?")} ska svara på påståendet`;
  }
  log.appendChild(ctl);
  log.scrollTop = log.scrollHeight;
}

// Rangordningsindex för ett utfall (0 = högst). Använder rankninglistan.
function rankIndex(value) {
  return (state.ranking || []).findIndex((v) => v.value === value);
}

// Är utfallet ett par (två lika tärningar)?
function isPair(value) {
  const hi = Math.floor(value / 10);
  const lo = value % 10;
  return hi === lo && value !== 21;
}

// Kort förklaring till varför synen föll ut som den gjorde.
function explainCall(result) {
  const shown = result.shown;
  const claim = result.claim;
  const shownName = result.shown_name;
  const bidName = result.claim_name;
  if (shown === claim) {
    return `Tärningarna visade exakt ${bidName} – alltså förlorar den som synade.`;
  }
  if (rankIndex(shown) < rankIndex(claim)) {
    const why = shown === 21 ? "Meier är högst" : isPair(shown) ? `${shownName} är ett par` : `${shownName} är högre`;
    return `${why} och slår påståendet ${bidName} – alltså förlorar den som synade.`;
  }
  return `${shownName} är lägre än påståendet ${bidName} – alltså förlorar den som påstod.`;
}

// Sammanfattning av en syn, placerad kronologiskt i loggen (efter liv-raden).
function callResultBlock(result) {
  const box = document.createElement("div");
  box.className = "log-row is-call-result";
  const holder = result.holder || result.claimer;
  const holderLine =
    holder !== result.claimer
      ? `<div>Ansvaret för påståendet hade gått vidare från ${result.claimer} till ${holder}.</div>`
      : "";
  const why = result.reasoning
    ? `<div class="call-why">Motivering: ${escapeHtml(result.reasoning)}</div>`
    : "";
  box.innerHTML = `
    <div class="call-title">Syn!</div>
    <div>Tärningarna visade <strong>${result.shown_name}</strong> mot påståendet
      <strong>${result.claim_name}</strong>.</div>
    <div>${result.caller} synade ${holder}.</div>
    ${holderLine}
    <div class="call-why">${explainCall(result)}</div>
    ${why}
    <div class="call-loser"><strong>${result.loser}</strong> förlorar
      ${result.lives} liv${result.lives === 2 ? " (Meier kostar dubbelt)" : ""}.</div>
  `;
  return box;
}

// Slutbedömningen: vad varje spelare kommit fram till om de andra. Byggd ur
// offentligt spel, så den kan läsas som en åskådares bild av bordet.
function assessmentBlock(assessment) {
  const box = document.createElement("div");
  box.className = "log-row is-assessment";
  const cards = assessment
    .map((row) => {
      const items = (row.profiles || [])
        .map(
          (p) => `<li class="view-item">
            <span class="view-opp">${escapeHtml(p.opponent)}</span>
            <span class="view-text">${escapeHtml(p.text)}</span>
          </li>`
        )
        .join("");
      const body = items || `<li class="view-item view-empty">${escapeHtml(row.note || "Ingen bild.")}</li>`;
      return `<div class="assess-card">
        <div class="assess-agent">${escapeHtml(row.agent)}</div>
        <ul class="view-items">${body}</ul>
      </div>`;
    })
    .join("");
  box.innerHTML = `
    <div class="assess-title">Så bedömer spelarna varandra</div>
    <p class="assess-hint">Varje bild är byggd ur offentligt spel: påståenden, svar
      och de synar som avslöjats. Ingen har sett en annans tärningar. Bilden
      räknas fram när matchen tar slut, inte under spelets gång. Alla bedömer;
      bara den med en vikt över noll använder bilden när hon väljer drag.</p>
    <div class="assess-list">${cards}</div>
  `;
  return box;
}

// Sammanställning av kvarvarande liv för alla spelare – visas efter en syn.
function standingsBlock(standings) {
  const box = document.createElement("div");
  box.className = "log-row is-standings";
  const items = (standings || [])
    .map((p) => {
      const state = p.active ? `${p.lives} liv` : "ute";
      const cls = p.active ? "is-active" : "is-out";
      return `<span class="standings-item ${cls}">
        <span class="standings-name">${p.name}</span>
        <span class="standings-lives">${state}</span>
      </span>`;
    })
    .join("");
  box.innerHTML = `
    <div class="standings-title">Livsställning</div>
    <div class="standings-list">${items}</div>
  `;
  return box;
}

// Det interna i parentes under raden: tärningarna, sant/bluff, valet och
// motiveringen. Det som en åskådare ser står på raden; resten står här.
function internalBlock(notes) {
  if (!notes || notes.length === 0) return "";
  const body = notes.map((n) => escapeHtml(n)).join("<br>");
  return `<div class="log-internal">${body}</div>`;
}

function renderLog(entries, result, assessment) {
  const box = $("log");
  const ctl = $("pendingCtl");
  // Behåll OK-panelen (den ligger inuti loggen) när vi bygger om raderna.
  [...box.children].forEach((c) => {
    if (c.id !== "pendingCtl") c.remove();
  });

  if (!entries || entries.length === 0) {
    box.insertAdjacentHTML("afterbegin", '<p class="hint">Ingen logg än.</p>');
    return;
  }

  // Sista synen i loggen – resultatrutan hör hemma direkt efter dess liv-rad.
  let lastCallIdx = -1;
  entries.forEach((e, i) => {
    if (e.action === "syna") lastCallIdx = i;
  });

  const frag = document.createDocumentFragment();
  let prevRound = null;

  entries.forEach((e, i) => {
    // Ny omgång: en tydlig avdelare så att man ser var omgången börjar.
    if (prevRound !== null && e.round !== prevRound) {
      const sep = document.createElement("div");
      sep.className = "log-round";
      const starter = e.kind === "roll" && e.player_name ? ` · ${e.player_name} börjar` : "";
      sep.innerHTML = `<span class="log-round-label">Omgång ${e.round}${starter}</span>`;
      frag.appendChild(sep);
    }
    prevRound = e.round;

    const row = document.createElement("div");

    // Tärningsutfall: en egen rad med tärningarna som indata.
    if (e.kind === "roll") {
      row.className = "log-row is-roll";
      row.innerHTML = `
        <div class="log-head">
          <span class="log-action">${escapeHtml(textOr(e.public, "Tärningsslag"))}</span>
        </div>
        ${internalBlock(e.internal)}
      `;
      frag.appendChild(row);
      return;
    }

    // Förlorat liv: en egen rad direkt efter synen.
    if (e.kind === "life") {
      row.className = "log-row is-life";
      row.innerHTML = `
        <div class="log-head">
          <span class="log-action">${escapeHtml(textOr(e.public, "Liv förlorat"))}</span>
        </div>
        ${internalBlock(e.internal)}
      `;
      frag.appendChild(row);
      // Direkt efter liv-raden för den senaste synen: synens resultatruta.
      if (result && i === lastCallIdx + 1) {
        frag.appendChild(callResultBlock(result));
      }
      // Livsställningen hör till just den här synen (snapshot i loggraden).
      if (e.standings) {
        frag.appendChild(standingsBlock(e.standings));
      }
      return;
    }

    // Spelarens svar: det öppna på raden, det interna i parentes under.
    row.className =
      "log-row is-action" +
      (e.action === "syna" ? " is-call" : "") +
      (e.kind === "lap" ? " is-lap" : "") +
      (e.kind === "abort" ? " is-abort" : "");
    row.innerHTML = `
      <div class="log-head">
        <span class="log-action">${escapeHtml(textOr(e.public, "?"))}</span>
      </div>
      ${internalBlock(e.internal)}
    `;
    frag.appendChild(row);
  });
  if (assessment && assessment.length > 0) {
    frag.appendChild(assessmentBlock(assessment));
  }
  box.insertBefore(frag, ctl && ctl.parentNode === box ? ctl : null);
  box.scrollTop = box.scrollHeight;
}

// -- Flik 4: matchserie och statistik ---------------------------------------

const pct = (v) => `${((v || 0) * 100).toFixed(1)} %`;

function matchRow(rec, source) {
  const div = document.createElement("details");
  div.className = "match-row";
  const order = (rec.order || []).join(" → ");
  const stats = rec.player_stats || {};
  const lines = (rec.players || [])
    .map((p) => {
      const s = stats[p.name] || {};
      return (
        `<div class="match-stat-line">` +
        `<span class="ms-name">${p.name}</span>` +
        `<span class="ms-cell">påståenden ${s.claims || 0}</span>` +
        `<span class="ms-cell">bluff ${s.bluffs || 0}</span>` +
        `<span class="ms-cell">utan titt ${s.unseen || 0}</span>` +
        `<span class="ms-cell">syn ${s.calls || 0}</span>` +
        `<span class="ms-cell">liv −${s.lives_lost || 0}</span>` +
        `<span class="ms-cell">${s.eliminated ? "ute" : (p.name === rec.winner ? "vinnare" : "kvar")}</span>` +
        `</div>`
      );
    })
    .join("");
  div.innerHTML = `
    <summary>
      <span class="match-no">Match ${rec.game}</span>
      <span class="match-winner">${
        rec.aborted ? "Avbruten – ingen vinnare" : `Vinnare: ${rec.winner}`
      }</span>
      <span class="match-meta">${rec.rounds} omgångar</span>
    </summary>
    <div class="match-body">
      <p class="match-order"><strong>Spelordning:</strong> ${order}. <strong>Börjar:</strong> ${rec.starter}.</p>
      ${lines}
    </div>
  `;
  const body = div.querySelector(".match-body");
  attachDrill(body, rec, source);
  return div;
}

// -- Utvikning: match → omgång → händelse ------------------------------------
//
// Händelserna hämtas först när matchen fälls upp, så att en serie på 200
// matcher inte skickar 15 000 händelser till webbläsaren i onödan.
//
// Varje rad som fälls upp minns att den var öppen. Listan ritas om när en ny
// match blir klar, och då ska det man tittar på inte slås ihop.

const _openKeys = new Set();

function drillKey(kind, ...parts) {
  return [kind, ...parts].join(":");
}

// <details> som minns om den var öppen, och som laddar sitt innehåll lat.
function drillDetails(key, className, summaryHtml, onOpen) {
  const d = document.createElement("details");
  d.className = className;
  d.dataset.key = key;
  const sum = document.createElement("summary");
  sum.innerHTML = summaryHtml;
  d.appendChild(sum);
  if (_openKeys.has(key)) {
    d.open = true;
    if (onOpen) onOpen(d);
  }
  d.addEventListener("toggle", () => {
    if (d.open) {
      _openKeys.add(key);
      if (onOpen) onOpen(d);
    } else {
      // Stängningen ska också stänga det som ligger inuti, annars står
      // delträdet kvar och laddar vid nästa öppning.
      _openKeys.delete(key);
      d.querySelectorAll("details[data-key]").forEach((child) => {
        _openKeys.delete(child.dataset.key);
        if (child.open) child.open = false;
      });
    }
  });
  return d;
}

function drillBody(details) {
  let body = details.querySelector(":scope > .drill-body");
  if (!body) {
    body = document.createElement("div");
    body.className = "drill-body";
    details.appendChild(body);
  }
  return body;
}

// Hämta en gång per nyckel. Ett misslyckat försök glöms bort, så att ett
// tillfälligt nätfel går att försöka igen genom att fälla upp raden på nytt.
const _drillCache = new Map();

async function drillFetch(key, url) {
  if (_drillCache.has(key)) return _drillCache.get(key);
  const promise = (async () => {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || `HTTP ${res.status}`);
    return data;
  })();
  _drillCache.set(key, promise);
  promise.catch(() => _drillCache.delete(key));
  return promise;
}

function attachDrill(box, rec, source) {
  const key = drillKey("m", source, rec.game);
  const details = drillDetails(
    key,
    "drill-row drill-match",
    `<span class="drill-title">Omgångar</span>` +
      `<span class="drill-meta">${rec.rounds} omgångar · händelser rad för rad</span>`,
    (d) => loadMatchRounds(d, source, rec.game)
  );
  box.appendChild(details);
}

async function loadMatchRounds(details, source, game) {
  const body = drillBody(details);
  if (details.dataset.loaded === "1" || details.dataset.loading === "1") return;
  details.dataset.loading = "1";
  body.innerHTML = '<p class="hint">Hämtar omgångar …</p>';
  let data;
  try {
    const url =
      `/api/analysis/match?source=${encodeURIComponent(source)}` +
      `&game=${encodeURIComponent(game)}`;
    data = await drillFetch(drillKey("m", source, game), url);
  } catch (e) {
    delete details.dataset.loading;
    body.innerHTML = `<p class="error">Kunde inte hämta matchen: ${escapeHtml(e.message)}</p>`;
    return;
  }
  delete details.dataset.loading;
  details.dataset.loaded = "1";
  body.innerHTML = "";
  const match = data.match || {};
  body.appendChild(matchMetaLine(match));
  const reads = readsBlock(match);
  if (reads) body.appendChild(reads);
  (match.rounds_list || []).forEach((round) => {
    body.appendChild(roundRow(round, source, game));
  });
}

function matchMetaLine(match) {
  const p = document.createElement("p");
  p.className = "drill-match-meta";
  const parts = [];
  if (match.lives_per_player) parts.push(`${match.lives_per_player} liv var`);
  if (match.provider && match.provider !== "none") {
    parts.push(`${match.model} via ${match.provider}`);
  }
  if ((match.elimination_order || []).length) {
    parts.push(`utslagna i ordning: ${match.elimination_order.join(", ")}`);
  }
  if (match.legacy) parts.push("äldre logg utan spelarprofiler");
  p.textContent = parts.join(" · ");
  return p;
}

// Motståndarbilderna spelet hade byggt när matchen var slut. Bilder utan
// underlag loggas inte, så en tom lista betyder att ingen hade bedömt någon.
function readsBlock(match) {
  const rows = (match.reads || []).filter((v) => (v.profiles || []).length > 0);
  if (!rows.length) return null;
  const items = rows
    .flatMap((v) =>
      v.profiles.map(
        (p) =>
          `<li class="view-item">` +
          `<span class="view-opp">${escapeHtml(v.agent)} om ${escapeHtml(p.opponent)}</span>` +
          `<span class="view-text">${escapeHtml(p.text || "")}</span>` +
          `</li>`
      )
    )
    .join("");
  const box = document.createElement("div");
  box.className = "match-reads";
  box.innerHTML =
    `<div class="view-agent">Motståndarbilder efter matchen</div>` +
    `<ul class="view-items">${items}</ul>`;
  return box;
}

function roundRow(round, source, game) {
  const bits = [`${round.events.length} händelser`];
  if (round.shown) {
    // Vid flera slag byts tärningarna mitt i omgången. Visa då både start och
    // slut, så att rubriken inte påstår fel värde.
    bits.push(
      round.rolls > 1 && round.final_shown && round.final_shown !== round.shown
        ? `tärningar ${round.shown} → ${round.final_shown}`
        : `tärningar ${round.shown}`
    );
  }
  if (round.rolls > 1) bits.push(`${round.rolls} slag`);
  if (round.lives_lost) {
    bits.push(`${round.losers.join(", ")} −${round.lives_lost} liv`);
  }
  if (round.ended_by === "meier_varv") {
    bits.push(
      round.declined && round.declined.length
        ? `Meier utan syn (avstod: ${round.declined.join(", ")})`
        : "Meier utan syn"
    );
  }
  const key = drillKey("r", source, game, round.round);
  const details = drillDetails(
    key,
    "drill-row drill-round",
    `<span class="drill-title">Omgång ${round.round}</span>` +
      `<span class="drill-meta">${escapeHtml(bits.join(" · "))}</span>`
  );
  const body = drillBody(details);
  round.events.forEach((event, i) => {
    body.appendChild(eventRow(event, source, game, round.round, i));
  });
  return details;
}

// Vad en händelse heter i rubriken. Slag och liv har ingen egen replik, så de
// får en beskrivning i stället.
const _ACTION_LABEL = {
  slag: "slag",
  påstå: "påstår",
  // "slår 64" läses som att spelaren slog 64 med tärningarna. Att slå är att
  // skaka bägaren på nytt, så rubriken säger båda stegen.
  slå: "slår om och säger",
  höja: "höjer",
  skicka: "skickar vidare",
  syna: "synar",
  liv: "förlorar liv",
  varv: "fick inget svar på",
  slut: "matchen slut",
};

// Bara de handlingar där spelaren själv säger budet. På "syna" och "skicka"
// beskriver sant/falskt budet, inte spelaren, och får därför en annan etikett.
const _OWN_CLAIM_ACTIONS = new Set(["påstå", "slå", "höja"]);

function eventRow(event, source, game, roundNo, index) {
  const label = _ACTION_LABEL[event.action] || event.action || event.kind;
  const who = event.player_name || "";
  const claim = event.claim_name ? ` ${event.claim_name}` : "";
  const ownClaim = _OWN_CLAIM_ACTIONS.has(event.action);
  const bits = [];
  if (event.shown_name && event.kind !== "roll") bits.push(`tärningar ${event.shown_name}`);
  // claim_truth är räknat mot tärningarna på servern och gäller alla rader med
  // bud. Loggens bluff/truth gör inte det på syn och skicka.
  if (event.claim_name) {
    if (event.claim_truth === false) bits.push(ownClaim ? "bluff" : "budet falskt");
    else if (event.claim_truth === true) bits.push(ownClaim ? "sant" : "budet sant");
  }
  if (event.unseen === true) bits.push("utan att titta");
  if (event.lives_lost) bits.push(`−${event.lives_lost} liv`);
  if (event.declined && event.declined.length) {
    bits.push(`avstod: ${event.declined.join(", ")}`);
  }
  if (event.corrected) bits.push("rättat bud");

  const key = drillKey("e", source, game, roundNo, index);
  const summary =
    `<span class="drill-title">${escapeHtml(who)} ${escapeHtml(label)}${escapeHtml(claim)}</span>` +
    (bits.length ? `<span class="drill-meta">${escapeHtml(bits.join(" · "))}</span>` : "");

  const details = drillDetails(key, "drill-row drill-event", summary);
  const body = drillBody(details);
  body.appendChild(eventDetail(event));
  return details;
}

function eventDetail(event) {
  const dl = document.createElement("dl");
  dl.className = "drill-fields";
  const ownClaim = _OWN_CLAIM_ACTIONS.has(event.action);
  const add = (label, value) => {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    dl.append(dt, dd);
  };

  // Texten först: den är det man läser.
  [
    ["line", "Replik"],
    ["choice_line", "Val"],
    ["reasoning", "Motivering"],
    ["declined", "Avstod"],
    ["choice_reasoning", "Motivering till valet"],
  ].forEach(([field, label]) => {
    if (event[field]) add(label, String(event[field]));
  });

  [
    ["claim_name", "Bud"],
    ["previous_claim_name", "Föregående bud"],
    ["accepted_claim_name", "Antaget bud"],
    ["shown_name", "Tärningar"],
  ].forEach(([field, label]) => {
    if (event[field]) add(label, String(event[field]));
  });

  // Bluffflaggan hör till budet. Bara den som själv sa budet kan kallas bluffare.
  // "Bluff: falskt" läses som "bluffen är falsk", alltså tvärtom: skriv ja/nej.
  if (event.claim_name && event.claim_truth != null) {
    if (ownClaim) add("Bluff", event.claim_truth ? "nej" : "ja");
    else add("Budet mot tärningarna", event.claim_truth ? "sant" : "falskt");
  }
  if (event.unseen === true) add("Sagd utan att titta", "ja");
  if (event.corrected === true) {
    add("Rättat bud", "ja");
    if (event.proposed != null) add("Agenten föreslog", String(event.proposed));
  }
  if (event.caller_loses != null && event.action === "syna") {
    add("Synaren förlorade", event.caller_loses ? "ja" : "nej");
  }
  if (event.holder_name) add("Höll budet", event.holder_name);

  if (event.lives_lost) add("Liv förlorade", String(event.lives_lost));
  if (event.lives_left != null) add("Liv kvar", String(event.lives_left));
  if (event.actor_lives != null) add("Spelarens liv", String(event.actor_lives));
  if (event.active_players != null) add("Aktiva spelare", String(event.active_players));

  if (Array.isArray(event.standings) && event.standings.length) {
    add(
      "Livsläge",
      event.standings
        .map((s) => `${s.name} ${s.lives}${s.active ? "" : " (ute)"}`)
        .join(", ")
    );
  }
  if (dl.children.length === 0) {
    const p = document.createElement("p");
    p.className = "hint";
    p.textContent = "Händelsen har inga fler fält.";
    return p;
  }
  return dl;
}

function renderMatchSummary(summary, data) {
  const box = $("matchSummaryBody");
  const status = data || {};
  renderKvitto("matchKvitto", "matchKvittoBox", status.kvitto);
  const roles = summary.roles || {};
  const rows = Object.keys(roles)
    .map((role) => {
      const b = roles[role];
      return (
        `<tr>` +
        `<td>${b.name}</td>` +
        `<td>${b.wins}/${b.games}</td>` +
        `<td>${pct(b.win_rate)}</td>` +
        `<td>${pct(b.bluff_rate)}</td>` +
        `<td>${pct(b.unseen_rate)}</td>` +
        `<td>${pct(b.raise_rate)}</td>` +
        `<td>${pct(b.call_rate)}</td>` +
        `<td>${pct(b.call_success_rate)}</td>` +
        `<td>${b.avg_lives_lost}</td>` +
        `</tr>`
      );
    })
    .join("");
  const tok = summary.tokens;
  const modelLine =
    tok && tok.models && Object.keys(tok.models).length
      ? `<p class="hint">Modeller som svarade: ${Object.entries(tok.models)
          .map(([m, n]) => `${m} (${n})`)
          .join(", ")}.</p>`
      : "";
  const fail = summary.failed;
  // Typen ("llm") säger bara att något gick fel. Orsaken – kvot, nätverk,
  // modellfel – avgör vad man ska göra, så den måste visas.
  const failMessages = (fail && fail.messages) || [];
  const failLine =
    fail && fail.count
      ? `<p class="hint warn">${fail.count} av ${summary.attempted} matcher föll bort
         och räknas inte i statistiken (${Object.entries(fail.reasons)
           .map(([k, n]) => `${k}: ${n}`)
           .join(", ")}).</p>` +
        failMessages
          .map((m) => `<p class="hint warn fail-reason">${escapeHtml(m)}</p>`)
          .join("")
      : "";
  const tokenLine = tok
    ? `<p class="hint">
         LLM-förbrukning: i snitt ${Math.round(tok.per_game.total_tokens).toLocaleString("sv-SE")} tokens
         per match (${Math.round(tok.per_game.prompt_tokens).toLocaleString("sv-SE")} in,
         ${Math.round(tok.per_game.completion_tokens).toLocaleString("sv-SE")} ut),
         ${Math.round(tok.calls_per_game)} anrop per match.
         Hela serien: ${tok.total.total_tokens.toLocaleString("sv-SE")} tokens, ${tok.calls} anrop.
       </p>`
    : "";
  box.innerHTML = `
    ${seriesTimeLine(status)}
    <p class="hint">
      ${summary.games} matcher, i snitt ${summary.avg_rounds} omgångar per match.
      Startspelaren vinner ${pct(summary.starter_win_rate)} av matcherna.
      ${
        summary.meier_varv
          ? `Meier gick ett helt varv utan syn ${summary.meier_varv} gånger ` +
            `(${pct(summary.meier_varv_share)} av omgångarna).`
          : "Inget Meier-påstående gick ett helt varv utan syn."
      }
      ${
        summary.aborted && summary.aborted.count
          ? `${summary.aborted.count} match(er) avbröts efter tre Meier-omgångar ` +
            "i rad utan livsförlust."
          : ""
      }
    </p>
    ${failLine}
    ${setupLine(summary.setup)}
    ${fold(
      "vinster",
      "Vinster per spelare",
      `<table class="stat-table">
        <thead>
          <tr>
            <th>Spelare</th><th>Vinster</th><th>Vinst%</th>
            <th>Bluff%</th><th>Utan titt%</th><th>Höj%</th><th>Syn%</th><th>Syn lyckas</th><th>Snitt liv −</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
      ${winVerdictLine(summary.win_difference)}`,
    )}
    ${tacticsTable(summary.tactics, "Spelsätt: vad spelarna faktiskt gjorde", "spelsatt")}
    ${outcomeTable(summary.tactics_by_outcome)}
    ${abilityTables(summary.abilities)}
    ${tokenLine}
    ${modelLine}
  `;
  $("matchSummary").hidden = false;
  showMatchDownload();
}

// Utfällbara avsnitt i sammanställningen. Rubriken är summary, så tabellen
// kan fällas ihop när man bara vill se siffrorna. Läget sparas mellan
// omritningarna: serien ritas om när en match blir klar, och en tabell man
// fällt upp ska inte slå igen då.
const _foldOpen = {};

function fold(id, title, body) {
  // Ihopfällda från början: fliken ska visa siffrorna, inte fem tabeller.
  const open = _foldOpen[id] === true;
  return `<details class="stat-fold" data-fold="${id}"${open ? " open" : ""}>
      <summary>${title}</summary>
      <div class="fold-body">${body}</div>
    </details>`;
}

// "toggle" skickas på elementet utan att bubbla, men fångstfasen når hit.
document.addEventListener(
  "toggle",
  (e) => {
    const el = e.target;
    if (el instanceof HTMLDetailsElement && el.dataset.fold) {
      _foldOpen[el.dataset.fold] = el.open;
    }
  },
  true,
);

// Om skillnaden i antal vinster mest ser ut som slump eller som spelstil.
// Zonen kommer färdig från servern; färgen sitter i klassnamnet.
function winVerdictLine(v) {
  if (!v || !v.text) return "";
  return `<p class="win-verdict ${escapeHtml(v.zone || "")}">${escapeHtml(v.text)}</p>`;
}

// Uppsättningen som spelade: liver och om profilerna var desamma i hela serien.
function setupLine(setup) {
  if (!setup) return "";
  const lives = (setup.lives_per_player || []).join(", ");
  const stable = setup.stable
    ? ""
    : `<p class="hint warn">
         Samma roll spelade med olika förmågor i den här serien. Då går
         rollsiffrorna inte att läsa som en egenskap hos en profil.
       </p>`;
  return `<p class="hint">
      ${setup.player_count} spelare, ${lives} liv var.
      Förmågorna var desamma i hela serien: ${setup.stable ? "ja" : "nej"}.
    </p>${stable}`;
}

const num = (v, digits = 2) =>
  v == null || Number.isNaN(v) ? "–" : Number(v).toFixed(digits);

// Spelsättet per spelare, mätt ur händelserna. Det här är måtten som säger
// något om hur en spelare spelar, inte bara hur det gick.
function tacticsTable(tactics, title, id) {
  const keys = Object.keys(tactics || {});
  if (!keys.length) return "";
  const rows = keys
    .map((role) => {
      const t = tactics[role];
      return (
        `<tr>` +
        `<td>${role}</td>` +
        `<td>${t.claims}</td>` +
        `<td>${num(t.raise_steps)}</td>` +
        `<td>${pct(t.raise_min_share)}</td>` +
        `<td>${num(t.bluff_margin)}</td>` +
        `<td>${pct(t.understate_share)}</td>` +
        `<td>${pct(t.meier_share)}</td>` +
        `<td>${t.calls}</td>` +
        `<td>${num(t.call_height, 1)}</td>` +
        `<td>${pct(t.call_precision)}</td>` +
        `<td>${pct(t.claims_upheld)}</td>` +
        `</tr>`
      );
    })
    .join("");
  return fold(
    id,
    title,
    `<p class="hint">
      Kliv = hur många steg över förra budet ett påstående låg (stegen i
      ordningen, inte talen). Bluffmarginal = hur många steg en bluff låg över
      tärningarna. Under = andel påståenden som var lägre än de egna tärningarna.
      Synhöjd = hur långt ner i ordningen synen låg (0 = Mejer).
    </p>
    <table class="stat-table">
      <thead><tr>
        <th>Spelare</th><th>Påståenden</th><th>Kliv</th><th>Minsta kliv</th>
        <th>Bluffmarginal</th><th>Under</th><th>Mejer</th><th>Synar</th>
        <th>Synhöjd</th><th>Syn träffar</th><th>Bud höll</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table>`,
  );
}

// Vann mot förlorade: samma mått, delat på matchutfall.
function outcomeTable(split) {
  const data = split || {};
  if (!Object.keys(data).length) return "";
  return tacticsTable(data, "Vann mot förlorade matcher", "utfall");
}

// Vinstfrekvens per förmågenivå. Grupperat på nivå, inte på spelare, så att
// serien svarar på vilka förmågor som lönar sig.
const ABILITY_LABELS = {
  caution: "Försiktighet",
  statistics_trust: "Statistiktilltro",
  unpredictability: "Oförutsägbarhet",
  opponent_profiling: "Motståndarprofilering",
};

function abilityTables(abilities) {
  const keys = Object.keys(abilities || {});
  if (!keys.length) return "";
  const blocks = keys
    .map((ability) => {
      const levels = abilities[ability];
      const rows = Object.keys(levels)
        .map((level) => {
          const b = levels[level];
          return (
            `<tr>` +
            `<td>${level}</td>` +
            `<td>${b.players.join(", ")}</td>` +
            `<td>${b.games}</td>` +
            `<td>${pct(b.win_rate)}</td>` +
            `<td>${num(b.avg_lives_lost)}</td>` +
            `<td>${pct(b.bluff_rate)}</td>` +
            `<td>${pct(b.call_rate)}</td>` +
            `<td>${pct(b.call_success_rate)}</td>` +
            `</tr>`
          );
        })
        .join("");
      return `
        <table class="stat-table">
          <thead><tr>
            <th>${ABILITY_LABELS[ability] || ability}</th><th>Spelare</th><th>Matcher</th><th>Vinst%</th>
            <th>Snitt liv −</th><th>Bluff%</th><th>Syn%</th><th>Syn träffar</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>`;
    })
    .join("");
  return fold(
    "formaga",
    "Förmåga mot utfall",
    `<p class="hint">
      Varje förmåga delas i nivåer. Läs raderna mot varandra: skiljer sig
      vinstfrekvensen mellan nivåerna? Med få matcher per nivå är talen osäkra,
      så väg alltid in antalet matcher.
    </p>
    ${blocks}`,
  );
}

// Start- och sluttid för serien, när de finns i statusraden.
function seriesTimeLine(data) {
  const start = formatTime(data.started_at);
  const end = formatTime(data.finished_at);
  if (!start) return "";
  if (!end) {
    // En serie från före tidsstämplingen saknar sluttid. Säg det i stället
    // för att påstå att en avslutad serie fortfarande pågår.
    return data.running
      ? `<p class="hint">Startad ${start}. Serien pågår.</p>`
      : `<p class="hint">Startad ${start}. Sluttid saknas för den här serien.</p>`;
  }
  const secs = data.finished_at - data.started_at;
  return `<p class="hint">Startad ${start} · klar ${end} · speltid ${formatDuration(secs)}.</p>`;
}

function formatTime(ts) {
  if (!ts) return "";
  return new Date(ts * 1000).toLocaleString("sv-SE", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

// Filstorlek i klartext. En decimal under 10 MB, så att 3,4 MB syns som just
// 3,4 och inte avrundas till 3.
function formatSize(bytes) {
  if (!bytes) return "0 kB";
  const kb = bytes / 1024;
  if (kb < 1024) return `${Math.max(1, Math.round(kb))} kB`;
  const mb = kb / 1024;
  if (mb < 1000) {
    return `${mb < 10 ? mb.toFixed(1).replace(".", ",") : Math.round(mb)} MB`;
  }
  return `${(mb / 1024).toFixed(1).replace(".", ",")} GB`;
}

function formatDuration(secs) {
  const total = Math.max(0, Math.round(secs));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h) return `${h} tim ${m} min`;
  if (m) return `${m} min ${s} s`;
  return `${s} s`;
}

function showMatchDownload() {
  const box = $("matchDownload");
  if (box) box.hidden = false;
}

// Töm sammanställningen när en ny serie startar, så att siffror från förra
// serien inte står kvar och ser ut att gälla den nya.
// Ny serie: bort med allt som beskrev den förra. Kvittot hör till serien och
// stannade tidigare kvar under den nya, så gamla profiler såg ut som nya.
function clearMatchSummary() {
  $("matchSummary").hidden = true;
  $("matchSummaryBody").innerHTML = "";
  const dl = $("matchDownload");
  if (dl) dl.hidden = true;
  renderKvitto("matchKvitto", "matchKvittoBox", "");
  $("matchList").innerHTML =
    `<p class="hint">Matcherna listas här när de är klara.</p>`;
  $("matchListSection").open = false;
  _renderedGames = -1;
  _renderedSummaryKey = "";
  $("matchCountLabel").textContent = "0";
}

async function runMatchSeries() {
  const btn = $("matchRunBtn");
  const count = parseInt($("matchCount").value, 10) || 1;
  const lives = parseInt($("matchLives").value, 10) || 3;
  const decideWithLlm = $("matchDecideWithLlm").checked;
  const readWithLlm = $("matchReadWithLlm").checked;

  const status = $("matchStatus");
  if (count > MAX_MATCHES) {
    status.className = "session-status warn";
    status.hidden = false;
    status.textContent = `Högst ${MAX_MATCHES} matcher per serie.`;
    return;
  }

  btn.disabled = true;
  // Ny serie: nollställ allt från förra körningen, så inga gamla siffror
  // står kvar och ser ut att gälla den nya serien.
  clearMatchSummary();
  status.className = "session-status";
  status.hidden = false;
  status.textContent = `Startar serien (${count} matcher)…`;

  try {
    const res = await fetch("/api/matches/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        count,
        lives,
        // Samma skäl som för sessionen: valet ska följa med, inte läsas ur
        // serverns minne som en omstart kan ha nollställt.
        roles: state.active,
        decide_with_llm: decideWithLlm,
        read_with_llm: readWithLlm,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(errorText(err) || `HTTP ${res.status}`);
    }
    await pollMatchSeries();
  } catch (e) {
    status.textContent = `Fel: ${e.message}`;
    btn.disabled = false;
  }
}

// Om sidan laddas om mitt i en serie: visa det som redan är klart och fortsätt
// följa serien. Annars står fliken tom trots att jobbet kör vidare i servern.
async function resumeMatchSeries() {
  let data;
  try {
    const res = await fetch("/api/matches/status");
    if (!res.ok) return;
    data = await res.json();
  } catch (e) {
    return;
  }
  updateMatchCount(data);
  if (data.summary) {
    _renderedSummaryKey = summaryKey(data.summary);
    renderMatchSummary(data.summary, data);
  }
  if (data.running) {
    $("matchStatus").hidden = false;
    $("matchStatus").textContent = matchProgressText(data);
    $("matchRunBtn").disabled = true;
    await pollMatchSeries();
  } else if (data.file) {
    // Ingen serie kör. Rutan visar alltså den som spelades senast, och det ska
    // stå, så att gamla siffror inte tas för en pågående serie.
    $("matchStatus").className = "session-status";
    $("matchStatus").hidden = false;
    $("matchStatus").textContent =
      `Senast spelade serie (${data.file}): ${data.done} matcher.`;
  }
}

function matchProgressText(data) {
  const base = `${data.done} av ${data.count} matcher klara`;
  // En match tar minuter, så `done` står still länge. Visa omgången som spelas
  // just nu och tiden som gått, annars ser raden ut att ha fastnat.
  const live = liveMatchText(data);
  const elapsed = data.started_at ? ` · ${formatDuration(Date.now() / 1000 - data.started_at)}` : "";
  return `${base}${live}${elapsed}…`;
}

// "match 2: omgång 5, 3 spelare kvar" för de matcher som körs just nu.
function liveMatchText(data) {
  const live = data.live || [];
  if (!live.length) return "";
  const parts = live.map((m) => {
    const omgång = m.round ? `omgång ${m.round}` : "startar";
    const kvar = m.alive !== undefined ? `, ${m.alive} spelare kvar` : "";
    return `match ${m.game}: ${omgång}${kvar}`;
  });
  return ` (${parts.join(" · ")})`;
}

// Antal rader och sammanfattning som senast ritades. Statuspollningen går var
// tredje sekund, och att rita om allt då skulle stänga en rad man just fällt
// upp. Vi ritar bara när något faktiskt har ändrats.
let _renderedGames = -1;
let _renderedSummaryKey = "";

function matchListOpen() {
  const section = $("matchListSection");
  return !!section && section.open;
}

// Antalet i rubriken. Statuspollningen skickar inga matcher (records=false),
// så antalet tas från games/done. Listan hämtas för sig när den behövs.
function updateMatchCount(status) {
  const records = status.records || [];
  const count = records.length || status.games || status.done || 0;
  $("matchCountLabel").textContent = count;
}

// Listan är ihopfälld från början och byggs först när den fälls upp. Hundra
// matcher med en händelselista i varje rad är dyrt att bygga, och ihopfälld
// syns den inte.
function renderMatchList(records, source, { force = false } = {}) {
  if (!matchListOpen()) return;
  if (!force && records.length === _renderedGames) return;
  _renderedGames = records.length;
  const list = $("matchList");
  if (!records.length) {
    list.innerHTML = `<p class="hint">Matcherna listas här när de är klara.</p>`;
    return;
  }
  list.innerHTML = "";
  // Matcherna spelas parallellt och blir klara i olika ordning. Visa dem i
  // matchnummer, inte i den ordning de råkade bli färdiga.
  [...records]
    .sort((a, b) => (a.game || 0) - (b.game || 0))
    .forEach((rec) => list.appendChild(matchRow(rec, source)));
}

// Färsk lista när raden fälls upp: serien kan ha spelat klart medan listan låg
// ihopfälld, och då ska den inte visa gamla rader. Listan har inga händelser;
// de hämtas per match när man fäller upp den.
async function loadMatchList() {
  let data = null;
  try {
    const res = await fetch("/api/matches/list");
    if (res.ok) data = await res.json();
  } catch (e) {
    /* tyst: listan fylls vid nästa poll */
  }
  if (!data) return;
  updateMatchCount(data);
  renderMatchList(data.records || [], data.source, { force: true });
}

function setupMatchListSection() {
  const section = $("matchListSection");
  if (!section) return;
  section.addEventListener("toggle", () => {
    if (section.open) loadMatchList();
  });
}

function summaryKey(summary) {
  if (!summary) return "";
  const roles = summary.roles || {};
  return [
    summary.games,
    summary.avg_rounds,
    summary.starter_win_rate,
    (summary.tokens || {}).calls,
    Object.keys(roles)
      .map((r) => `${r}:${roles[r].wins}/${roles[r].games}`)
      .join(","),
  ].join("|");
}

async function pollMatchSeries() {
  const status = $("matchStatus");
  const btn = $("matchRunBtn");
  let netFails = 0;

  for (;;) {
    await new Promise((r) => setTimeout(r, 3000));
    let data;
    try {
      // Utan matchlistan: den är tung och behövs bara när raden är utfälld.
      const res = await fetch("/api/matches/status?records=0");
      if (res.status === 404) {
        // Servern känner inte igen någon serie. Loggfilen ligger kvar i
        // /workspace och syns i Analys-fliken, så säg det i stället för att
        // påstå att den är borta.
        status.className = "session-status warn";
        status.textContent =
          "Servern hittar ingen pågående serie. En avslutad serie ligger kvar " +
          "på disk och går att läsa in i Analys-fliken.";
        btn.disabled = false;
        return;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
      netFails = 0;
    } catch (e) {
      // Ett enstaka tappat anrop är normalt. Containern kan också ha startat
      // om, och då kommer inget svar alls. Försök några gånger innan vi ger upp.
      netFails += 1;
      if (netFails < 5) {
        status.textContent = `Tappade kontakten med servern, försöker igen (${netFails}/5) …`;
        continue;
      }
      status.className = "session-status warn";
      status.textContent =
        `Ingen kontakt med servern (${e.message}). ` +
        "Containern stängs av efter 20 minuters inaktivitet och startar då om. " +
        "Ladda om sidan för att starta den igen.";
      btn.disabled = false;
      return;
    }

    updateMatchCount(data);
    // Listan ritas bara om den är utfälld, och bara när antalet matcher ändrats.
    if (matchListOpen() && (data.games || 0) !== _renderedGames) loadMatchList();
    const key = summaryKey(data.summary);
    if (data.summary && key !== _renderedSummaryKey) {
      _renderedSummaryKey = key;
      renderMatchSummary(data.summary, data);
    }

    if (data.error) {
      status.textContent = `Fel: ${data.error}`;
      setupQuota();
      btn.disabled = false;
      return;
    }
    if (!data.running) {
      // Serien är klar: rita om sammanställningen så att sluttiden kommer med,
      // även om siffrorna i övrigt är desamma som vid förra pollningen.
      if (data.summary) {
        _renderedSummaryKey = summaryKey(data.summary);
        renderMatchSummary(data.summary, data);
      }
      const name = data.file ? ` (${data.file})` : "";
      status.textContent = `Klart: ${data.done} matcher spelade${name}.`;
      if (data.push_status) status.textContent += pushLine(data.push_status);
      setupQuota();
      btn.disabled = false;
      return;
    }
    status.textContent = matchProgressText(data);
    if (data.push_status) status.textContent += pushLine(data.push_status);
  }
}
async function setupLogRepo() {
  const hint = $("matchLogRepoHint");
  if (!hint) return;
  try {
    const res = await fetch("/api/matches/logrepo");
    if (!res.ok) return;
    const data = await res.json();
    hint.hidden = false;
    if (data.ready && data.push_enabled) {
      hint.textContent = `Serien checkas in i ${data.repo} när den är klar.`;
    } else {
      hint.className = "hint warn";
      hint.textContent = data.ready
        ? "Automatisk incheckning är avstängd på servern (MEIER_LOGS_PUSH=0). Serien sparas bara lokalt, men syns i Analys-fliken."
        : "Incheckning är inte konfigurerad på servern. Serien sparas bara lokalt, men syns i Analys-fliken.";
    }
  } catch (e) {
    /* tyst: tipset är bara information */
  }
}

// -- Spelarsimulering: många simuleringar, ny dragning av slumpspelarna i varje ---
//
// Servern gör jobbet: den drar om profilerna inför varje simulering och skriver en
// rad per simulering. Här ritas raderna, och statusraden följs medan jobbet går.

//: Högsta antal simuleringar per körning, samma tak som servern.
const MAX_SIMULATIONS = 200;

//: Högsta antal matcher i en körning, simuleringar × matcher. Samma tak som
//: servern (MAX_SIM_MATCHES): en match tar ungefär 30 ms utan LLM, och jobbet
//: lever bara i processen.
const MAX_SIM_MATCHES = 25000;

//: Tusentalsavgränsare som i texten i övrigt: 25 000, inte 25000.
function tusenTal(n) {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

//: Antal rader som redan är ritade. Nya simuleringar läggs till överst, så att den
//: senaste syns först och en rad man fällt upp inte ritas om varannan sekund.
let _simRendered = 0;

//: Antal rader servern redan har skickat. Pollningen frågar bara efter resten,
//: så att varje svar bär det som är nytt i stället för hela filen.
let _simSeen = 0;

// -- Bordet i Matchserie och Spelarsimulering ---------------------------------
//
// Matchserien spelar valet från fliken Spelarna. Simuleringen har ett eget bord:
// den drar om slumpspelarnas profiler och kan därför inte följa ett val som
// gäller sessioner och serier. Standardbordet är detsamma som förut,
// räknarspelaren och slumpspelarna.

async function laddaSimBord() {
  try {
    const res = await fetch("/api/sim/bord");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.simStandard = data.bord || [];
  } catch (e) {
    state.simStandard = [];
  }
  if (!state.simBord.length) state.simBord = [...state.simStandard];
}

function namnLista(keys) {
  const data = state.rolesData;
  if (!data) return "";
  return (data.roles || [])
    .filter((r) => keys.includes(r.key))
    .map((r) => r.name)
    .join(", ");
}

// Raden "Vid bordet: …" i båda flikarna.
function renderBordLines() {
  const match = $("matchPlayersList");
  if (match) match.textContent = namnLista(state.active);
  const sim = $("simPlayersList");
  if (sim) sim.textContent = namnLista(state.simBord);
}

// Krysslistan för ett bord. Samma upplägg i båda flikarna; det som skiljer är
// vilka nycklar som är valda och vad ett klick gör.
function ritaBordVal(box, keys, valj) {
  if (!box || !state.rolesData) return;
  box.innerHTML = "";
  for (const r of state.rolesData.roles || []) {
    const label = document.createElement("label");
    label.className = "bord-kryss";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = r.key;
    input.checked = keys.includes(r.key);
    input.onchange = () => valj(r.key, input);
    label.appendChild(input);
    const namn = document.createElement("span");
    namn.textContent = r.name;
    label.appendChild(namn);
    if (r.slump) {
      const mark = document.createElement("span");
      mark.className = "bord-mark";
      mark.textContent = "slump";
      label.appendChild(mark);
    }
    box.appendChild(label);
  }
}

function renderMatchPick() {
  ritaBordVal($("matchPlayerPick"), state.active, valjMatchSpelare);
  renderBordLines();
}

function renderSimPick() {
  ritaBordVal($("simPlayerPick"), state.simBord, valjSimSpelare);
  renderBordLines();
}

// Matchserien spelar valet från fliken Spelarna, så kryssen här sparar dit.
function valjMatchSpelare(key, input) {
  togglePlayer(key, input.checked, input, "matchPlayerWarn");
}

function visaSimVarn(text) {
  const box = $("simPlayerWarn");
  if (!box) return;
  box.hidden = !text;
  box.textContent = text || "";
}

function valjSimSpelare(key, input) {
  const next = input.checked
    ? [...state.simBord, key]
    : state.simBord.filter((k) => k !== key);
  if (next.length < 2) {
    input.checked = true;
    visaSimVarn("Minst två spelare måste vara med.");
    return;
  }
  visaSimVarn("");
  state.simBord = next;
  renderBordLines();
}

function setupSim() {
  const btn = $("simRunBtn");
  if (!btn) return;
  btn.onclick = runSim;
  const reset = $("simPlayersReset");
  if (reset) {
    reset.onclick = () => {
      state.simBord = [...state.simStandard];
      visaSimVarn("");
      renderSimPick();
    };
  }
  resumeSim();
}

function antal(n, en, flera) {
  return `${n} ${n === 1 ? en : flera}`;
}

//: Incheckningens statusrad som en mening, utan att punkten dubblas.
function pushLine(text) {
  return ` ${String(text).replace(/\.$/, "")}.`;
}

function simProgressText(data) {
  const elapsed = data.started_at
    ? ` · ${formatDuration(Date.now() / 1000 - data.started_at)}`
    : "";
  return `${data.done} av ${antal(data.count, "simulering", "simuleringar")}${elapsed}…`;
}

function clearSimResults() {
  $("simRows").innerHTML = "";
  $("simDownload").hidden = true;
  $("simFileHint").hidden = true;
  _simRendered = 0;
  _simSeen = 0;
}

async function runSim() {
  const btn = $("simRunBtn");
  const status = $("simStatus");
  const count = parseInt($("simCount").value, 10) || 1;
  const matches = parseInt($("simMatches").value, 10) || 1;
  const lives = parseInt($("simLives").value, 10) || 3;

  if (count > MAX_SIMULATIONS) {
    status.className = "session-status warn";
    status.hidden = false;
    status.textContent = `Högst ${MAX_SIMULATIONS} simuleringar per körning.`;
    return;
  }
  if (matches > MAX_MATCHES) {
    status.className = "session-status warn";
    status.hidden = false;
    status.textContent = `Högst ${MAX_MATCHES} matcher per simulering.`;
    return;
  }
  if (count * matches > MAX_SIM_MATCHES) {
    status.className = "session-status warn";
    status.hidden = false;
    status.textContent =
      `Högst ${tusenTal(MAX_SIM_MATCHES)} matcher per körning: ` +
      `${count} × ${matches} = ${tusenTal(count * matches)}.`;
    return;
  }
  if (state.simBord.length < 2) {
    status.className = "session-status warn";
    status.hidden = false;
    status.textContent = "Minst två spelare måste vara med.";
    return;
  }

  btn.disabled = true;
  clearSimResults();
  status.className = "session-status";
  status.hidden = false;
  status.textContent = `Startar ${antal(count, "simulering", "simuleringar")} om ${antal(matches, "match", "matcher")}…`;

  try {
    const res = await fetch("/api/sim/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        simulations: count,
        matches,
        lives,
        decide_with_llm: $("simDecideWithLlm").checked,
        read_with_llm: $("simReadWithLlm").checked,
        // Bordet följer med, inte serverns minne, som en omstart kan nollställa.
        roles: state.simBord,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(errorText(err) || `HTTP ${res.status}`);
    }
    await pollSim();
  } catch (e) {
    status.className = "session-status warn";
    status.textContent = `Fel: ${e.message}`;
    btn.disabled = false;
  }
}

async function pollSim() {
  const status = $("simStatus");
  const btn = $("simRunBtn");
  let netFails = 0;

  for (;;) {
    await new Promise((r) => setTimeout(r, 2000));
    let data;
    try {
      const res = await fetch(`/api/sim/status?${new URLSearchParams({ från: _simSeen })}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
      netFails = 0;
    } catch (e) {
      netFails += 1;
      if (netFails < 5) {
        status.textContent = `Tappade kontakten med servern, försöker igen (${netFails}/5) …`;
        continue;
      }
      status.className = "session-status warn";
      status.textContent =
        `Ingen kontakt med servern (${e.message}). ` +
        "Containern stängs av efter 20 minuters inaktivitet och startar då om. " +
        "Ladda om sidan för att starta den igen.";
      btn.disabled = false;
      return;
    }

    renderSim(data);
    _simSeen = data.done || 0;
    if (data.error) {
      status.className = "session-status warn";
      status.textContent = `Fel: ${data.error}`;
      btn.disabled = false;
      return;
    }
    if (!data.running) {
      status.className = "session-status";
      const name = data.file ? ` (${data.file})` : "";
      status.textContent = `Klart: ${antal(data.done, "simulering", "simuleringar")}${name}.`;
      if (data.push_status) status.textContent += pushLine(data.push_status);
      btn.disabled = false;
      return;
    }
    status.textContent = simProgressText(data);
  }
}

async function resumeSim() {
  let data;
  try {
    const res = await fetch("/api/sim/status");
    if (!res.ok) return;
    data = await res.json();
  } catch (e) {
    return;
  }
  renderSim(data);
  _simSeen = data.done || 0;
  if (data.running) {
    $("simStatus").hidden = false;
    $("simStatus").textContent = simProgressText(data);
    $("simRunBtn").disabled = true;
    await pollSim();
  } else if ((data.rows || []).length) {
    // Ingen körning på gång: raderna är den senaste körningen. Säg det, så att
    // gamla siffror inte tas för en pågående simulering.
    $("simStatus").className = "session-status";
    $("simStatus").hidden = false;
    $("simStatus").textContent =
      `Senast körda simuleringar${data.file ? ` (${data.file})` : ""}: ` +
      `${antal(data.done, "simulering", "simuleringar")}.` +
      (data.push_status ? pushLine(data.push_status) : "");
  }
}

function simRowElement(row) {
  const el = document.createElement("details");
  el.className = "match-fold sim-row";
  const flest = row.flest_vinster;
  const flestText = flest
    ? ` · flest vinster: ${flest.namn} (${flest.vinster} av ${row.matcher})`
    : "";
  const avvik = [];
  if (row.avbrutna) avvik.push(`${row.avbrutna} avbrutna`);
  if (row.bortfall) avvik.push(`${row.bortfall} bortfall`);
  const avvikText = avvik.length ? ` · ${avvik.join(", ")}` : "";
  const rader = (row.spelare || [])
    .map((s) => {
      const p = s.params || {};
      return (
        `<tr>` +
        `<td>${s.namn}${s.slump ? ' <span class="slump-tag">slump</span>' : ""}</td>` +
        `<td>${pct(p.caution)}</td>` +
        `<td>${pct(p.statistics_trust)}</td>` +
        `<td>${pct(p.unpredictability)}</td>` +
        `<td>${pct(p.opponent_profiling)}</td>` +
        `<td>${s.taktik || "–"}</td>` +
        `<td>${s.vinster}</td>` +
        `<td>${pct(s.vinst_andel)}</td>` +
        `<td>${pct(s.bluff_andel)}</td>` +
        `<td>${pct(s.syn_andel)}</td>` +
        `<td>${pct(s.syn_ratt)}</td>` +
        `</tr>`
      );
    })
    .join("");
  el.innerHTML = `
    <summary><span class="fold-title">Simulering ${row.simulering}: ${antal(row.matcher, "match", "matcher")}${flestText}${avvikText}</span></summary>
    <table class="stat-table">
      <thead>
        <tr>
          <th scope="col">Spelare</th>
          <th scope="col">Förs.</th>
          <th scope="col">Tilltro</th>
          <th scope="col">Oför.</th>
          <th scope="col">Motst.profil.</th>
          <th scope="col">Taktik</th>
          <th scope="col">Vinster</th>
          <th scope="col">Vinst%</th>
          <th scope="col">Bluff%</th>
          <th scope="col">Syn%</th>
          <th scope="col">Syn rätt%</th>
        </tr>
      </thead>
      <tbody>${rader}</tbody>
    </table>`;
  return el;
}

function renderSim(data) {
  const rows = data.rows || [];
  for (const row of rows) {
    if ((row.simulering || 0) <= _simRendered) continue;
    const el = simRowElement(row);
    $("simRows").prepend(el);
    _simRendered = Math.max(_simRendered, row.simulering || 0);
  }
  if (rows.length) {
    $("simDownload").hidden = false;
    if (data.file) $("simDownloadLink").setAttribute("download", data.file);
  }
  if (data.file) {
    const hint = $("simFileHint");
    hint.hidden = false;
    hint.textContent =
      `Sparat som ${data.file}, en rad per simulering, och incheckat i ` +
      `loggrepet under ${data.sim_folder}/.`;
  }
}

// -- Dagskvoten för Gemini ---------------------------------------------------
//
// Google redovisar inte kvarvarande kvot i något API. Servern räknar våra egna
// anrop per dygn (meier/quota.py) och jämför med gränsen för fri nivå, så
// siffrorna här är en uppskattning och inte ett kvitto från Google.

//: Senast hämtade kvotsvaret, så att raden kan ritas om utan nytt anrop.
let _quota = null;

async function setupQuota() {
  const line = $("quotaLine");
  if (!line) return;
  try {
    const res = await fetch("/api/quota");
    if (!res.ok) return;
    _quota = await res.json();
    renderQuotaLine(_quota);
  } catch (e) {
    /* tyst: kvotraden är en upplysning, inte ett krav för att spela */
  }
}

function renderQuotaLine(q) {
  const line = $("quotaLine");
  if (!line || !q || !q.limit) return;
  const used = Number(q.used) || 0;
  const limit = Number(q.limit) || 0;
  const left = Math.max(0, Number(q.matches_left) || 0);
  const perMatch = Number(q.calls_per_match) || 0;
  const reset = q.reset_at ? new Date(q.reset_at) : null;
  const when = reset
    ? `${reset.toLocaleString("sv-SE", {
        weekday: "long",
        hour: "2-digit",
        minute: "2-digit",
      })} (om ${formatDuration(q.reset_in_seconds)})`
    : "vid midnatt Stillahavstid";
  const leftText = left
    ? `räcker till ungefär ${left} ${left === 1 ? "match" : "matcher"} (${perMatch} anrop per match)`
    : "inget kvar i dag";
  let text =
    `Dagskvot ${q.model}: ${used} av ${limit} anrop använda, ${leftText}. ` +
    `Ny kvot ${when}.`;
  if (q.exhausted_hint) {
    text += ` Google uppgav vid 429: kvoten fylls på om ${q.exhausted_hint}.`;
  }
  // Utan LLM:en förbrukas ingen kvot, så då säger raden ingenting.
  line.hidden = !($("matchDecideWithLlm").checked || $("matchReadWithLlm").checked);
  line.className = "hint quota-line" + (left ? "" : " warn");
  line.textContent = text;
}

// -- Flik 5: analys mot insamlade matchprotokoll ---------------------------

// De två analysflikarna har samma form: källista, frågeruta, svar. Elementen
// heter <prefix>Question, <prefix>Answer och så vidare, så samma kod kan rita
// båda svaren utan att veta vilken flik den arbetar i.
function analysisEls(prefix) {
  return {
    prefix,
    question: $(`${prefix}Question`),
    button: $(`${prefix}AskBtn`),
    card: $(`${prefix}ResultCard`),
    cannot: $(`${prefix}Cannot`),
    answer: $(`${prefix}Answer`),
    chart: $(`${prefix}Chart`),
    followups: $(`${prefix}Followups`),
    usage: $(`${prefix}Usage`),
    queries: $(`${prefix}Queries`),
    queriesBox: $(`${prefix}QueriesBox`),
    queriesSummary: $(`${prefix}QueriesSummary`),
  };
}

function setupAnalysis() {
  const refresh = $("analysisRefreshBtn");
  if (!refresh) return;
  refresh.onclick = refreshAnalysisLogs;
  $("analysisAskBtn").onclick = askAnalysis;
  setupQueryTool("analysis", "/api/analysis/query");
  refreshAnalysisLogs();
  refreshAnalysisData("analysis", "/api/analysis/data");
}

function setupSimAnalysis() {
  const refresh = $("simAnalysisRefreshBtn");
  if (!refresh) return;
  refresh.onclick = refreshSimAnalysisLogs;
  $("simAnalysisAskBtn").onclick = askSimAnalysis;
  setupQueryTool("simAnalysis", "/api/simanalysis/query");
  refreshSimAnalysisLogs();
  refreshAnalysisData("simAnalysis", "/api/simanalysis/data");
}

// Hämta listan över loggar som finns incheckade i loggrepet.
async function refreshAnalysisLogs() {
  const box = $("analysisLogList");
  box.innerHTML = '<p class="hint">Hämtar loggar…</p>';
  try {
    const res = await fetch("/api/analysis/logs");
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderAnalysisLogs(data);
  } catch (e) {
    box.innerHTML = `<p class="error">Kunde inte hämta loggar: ${e.message}</p>`;
  }
}

function renderAnalysisLogs(data) {
  const box = $("analysisLogList");
  box.innerHTML = "";
  if (!data.ready) {
    box.innerHTML = '<p class="hint">Inget loggrepo är konfigurerat på servern.</p>';
    return;
  }
  if (!data.logs.length) {
    box.innerHTML =
      '<p class="hint">Inga loggar än. Spela en serie, då sparas den automatiskt.</p>';
    return;
  }
  data.logs.forEach((log) => {
    // Raden är en div, inte en label: den innehåller både kryssrutan och en
    // knapp, och en label hade skickat knappklicket vidare till kryssrutan.
    const row = document.createElement("div");
    row.className = "analysis-log" + (log.local ? " is-local" : "");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = log.name;
    cb.checked = !!log.loaded;
    cb.title = "Läs in i analysen";
    cb.onchange = syncSelectedLogs;
    const name = document.createElement("label");
    name.className = "analysis-log-name";
    // Tiden formateras i webbläsarens tidszon, så att etiketten visar samma
    // klockslag som resten av appen. Servern skickar epoch.
    name.textContent =
      log.started_at != null ? formatTime(log.started_at) : log.label || log.name;
    name.title = log.local ? `Lokal fil: ${log.name}` : log.name;
    name.onclick = () => {
      cb.checked = !cb.checked;
      cb.onchange();
    };
    const meta = document.createElement("span");
    meta.className = "analysis-log-meta";
    // Lokala serier kan inte checkas in (trasig fjärr eller nödbroms). Märk
    // dem, så att det syns varför de inte finns på GitHub.
    meta.textContent =
      `${log.games} matcher · ${formatSize(log.size)}` + (log.local ? " · lokal" : "");
    // Borttagningen är en egen liten knapp, så att ett klick för att läsa in
    // en logg aldrig kan råka radera den.
    const del = document.createElement("button");
    del.type = "button";
    del.className = "analysis-log-del";
    del.textContent = "Ta bort";
    del.title = log.local
      ? "Raderar den lokala filen från disk. Du får frågan först."
      : "Raderar loggen ur loggrepet också, alltså även på GitHub. Du får frågan först.";
    del.onclick = () => deleteLog(log, row);
    row.append(cb, name, meta, del);
    box.appendChild(row);

    // Detaljvyn ligger utanför raden, så att den inte påverkas av radens klick.
    box.appendChild(logDrill(log));
  });
}

// Simuleringskörningarna: samma lista, men en körning är en fil med en rad per
// simulering. Ingen borttagning och ingen genomgång – det finns inga matcher i
// filen att bläddra i, bara raderna.
async function refreshSimAnalysisLogs() {
  const box = $("simAnalysisLogList");
  box.innerHTML = '<p class="hint">Hämtar körningar…</p>';
  try {
    const res = await fetch("/api/simanalysis/logs");
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderSimAnalysisLogs(data);
  } catch (e) {
    box.innerHTML = `<p class="error">Kunde inte hämta körningarna: ${e.message}</p>`;
  }
}

function renderSimAnalysisLogs(data) {
  const box = $("simAnalysisLogList");
  box.innerHTML = "";
  if (!data.logs.length) {
    box.innerHTML =
      '<p class="hint">Inga körningar än. Gör en spelarsimulering, då checkas ' +
      "körningen in och dyker upp här.</p>";
    return;
  }
  data.logs.forEach((log) => {
    const row = document.createElement("div");
    row.className = "analysis-log" + (log.local ? " is-local" : "");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = log.name;
    cb.checked = !!log.loaded;
    cb.title = "Läs in i analysen";
    cb.onchange = syncSelectedSimLogs;
    const name = document.createElement("label");
    name.className = "analysis-log-name";
    name.textContent =
      log.started_at != null ? formatTime(log.started_at) : log.label || log.name;
    name.title = log.local ? `Lokal fil: ${log.name}` : log.name;
    name.onclick = () => {
      cb.checked = !cb.checked;
      cb.onchange();
    };
    const meta = document.createElement("span");
    meta.className = "analysis-log-meta";
    const antal = log.simulations;
    meta.textContent =
      `${antal} simulering${antal === 1 ? "" : "ar"} · ${formatSize(log.size)}` +
      (log.local ? " · lokal" : "");
    row.append(cb, name, meta);
    box.appendChild(row);
  });
}

async function syncSelectedSimLogs() {
  const names = Array.from(
    $("simAnalysisLogList").querySelectorAll("input[type=checkbox]:checked")
  ).map((cb) => cb.value);
  try {
    const res = await fetch("/api/simanalysis/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ names }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    await refreshAnalysisData("simAnalysis", "/api/simanalysis/data");
  } catch (e) {
    $("simAnalysisLogList").innerHTML =
      `<p class="error">Kunde inte läsa in: ${e.message}</p>`;
  }
}

// Ta bort en logg. Frågar en gång extra, eftersom filen raderas även ur
// loggrepet på GitHub och borttagningen inte går att ångra.
async function deleteLog(log, row) {
  const label = row.querySelector(".analysis-log-name").textContent;
  const games = `${log.games} match${log.games === 1 ? "" : "er"}`;
  const where = log.local
    ? "Den lokala filen raderas från disk."
    : "Filen raderas ur loggrepet och borttagningen checkas in, alltså även på GitHub.";
  const ok = window.confirm(
    `Ta bort ${label} (${games})?\n\n${where}\nDet går inte att ångra.`
  );
  if (!ok) return;
  const btn = row.querySelector("button.analysis-log-del");
  const status = $("analysisStatus");
  btn.disabled = true;
  btn.textContent = "Tar bort…";
  try {
    const res = await fetch("/api/analysis/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ names: [log.name] }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    // Servern säger hur incheckningen gick; ett push-fel ska synas, inte tystas.
    let text = `${label} borttagen`;
    if ((data.local || []).length) text += " (lokal fil)";
    status.textContent = `${text}. ${data.status || ""}`.trim();
    status.className = data.status && /misslyckades/i.test(data.status) ? "hint warn" : "hint";
  } catch (e) {
    status.textContent = `Kunde inte ta bort ${label}: ${e.message}`;
    status.className = "hint warn";
  }
  await refreshAnalysisLogs();
  await refreshAnalysisData("analysis", "/api/analysis/data");
}

// En hopfälld rad per logg: match → omgång → händelse, hämtat lat.
function logDrill(log) {
  const key = drillKey("s", log.name);
  const details = drillDetails(
    key,
    "drill-row drill-source",
    `<span class="drill-title">Visa matcher</span>` +
      `<span class="drill-meta">fäll ut för att bläddra i omgångar och händelser</span>`,
    (d) => loadSourceMatches(d, log.name)
  );
  return details;
}

async function loadSourceMatches(details, source) {
  const body = drillBody(details);
  if (details.dataset.loaded === "1" || details.dataset.loading === "1") return;
  details.dataset.loading = "1";
  body.innerHTML = '<p class="hint">Hämtar matcher …</p>';
  let data;
  try {
    const url = `/api/analysis/matches?source=${encodeURIComponent(source)}`;
    data = await drillFetch(drillKey("s", source), url);
  } catch (e) {
    delete details.dataset.loading;
    body.innerHTML = `<p class="error">Kunde inte hämta matcherna: ${escapeHtml(e.message)}</p>`;
    return;
  }
  delete details.dataset.loading;
  details.dataset.loaded = "1";
  body.innerHTML = "";
  (data.matches || []).forEach((m) => body.appendChild(sourceMatchRow(m, source)));
}

function sourceMatchRow(m, source) {
  const bits = [`${m.events} händelser`];
  if (m.legacy) bits.push("äldre logg");
  const key = drillKey("m", source, m.game);
  const details = drillDetails(
    key,
    "drill-row drill-match",
    `<span class="drill-title">Match ${m.game}</span>` +
      `<span class="drill-meta">vinnare ${escapeHtml(m.winner)} · ${m.rounds} omgångar · ` +
      `${escapeHtml(bits.join(" · "))}</span>`,
    (d) => loadMatchRounds(d, source, m.game)
  );
  return details;
}

// Markerade loggar läses in, avmarkerade tas bort. Sker direkt, utan feedback.
async function syncSelectedLogs() {
  const names = Array.from(
    $("analysisLogList").querySelectorAll("input[type=checkbox]:checked")
  ).map((cb) => cb.value);
  try {
    const res = await fetch("/api/analysis/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ names }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    await refreshAnalysisData("analysis", "/api/analysis/data");
  } catch (e) {
    $("analysisLogList").innerHTML =
      `<p class="error">Kunde inte läsa in: ${e.message}</p>`;
  }
}

async function refreshAnalysisData(prefix, url) {
  let data;
  try {
    const res = await fetch(url);
    data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
  } catch (e) {
    return;
  }
  $(`${prefix}Digest`).textContent = data.digest_text || "";
  const schema = $(`${prefix}Schema`);
  if (schema) schema.textContent = data.schema_text || "";
}

// -- Frågeverktyget: en fråga direkt mot tabellerna, utan modell -------------
//
// Modellen är ett sätt att ställa frågor, inte det enda. Verktyget kör samma
// frågespråk som modellen använder (meier/query.py) och visar tabellen med en
// gång: ingen väntetid, inga tokens, och samma fråga går att köra om och ändra.
// Frågorna sparas i webbläsaren, så de finns kvar mellan omstarter av appen.

const QUERY_EXAMPLES = {
  analysis: [
    { table: "action", group: ["action"], metrics: [{ fn: "count" }] },
    {
      table: "player_match",
      group: ["role"],
      metrics: [
        { fn: "mean", col: "bluff_rate" },
        { fn: "mean", col: "call_rate" },
      ],
    },
  ],
  simAnalysis: [
    {
      table: "sim_player",
      where: [{ col: "is_random", op: "==", value: true }],
      group: [{ col: "caution", bin: 0.1 }],
      metrics: [{ fn: "count" }],
    },
    {
      table: "sim_player",
      group: ["tactic"],
      metrics: [
        { fn: "sum", col: "wins" },
        { fn: "sum", col: "matches" },
      ],
    },
  ],
};

const QUERY_SAVED_PREFIX = "meier.queries.";

function setupQueryTool(prefix, url) {
  const spec = $(`${prefix}QuerySpec`);
  if (!spec) return;
  const els = {
    prefix,
    url,
    spec,
    run: $(`${prefix}QueryRunBtn`),
    example: $(`${prefix}QueryExampleBtn`),
    status: $(`${prefix}QueryStatus`),
    name: $(`${prefix}QueryName`),
    save: $(`${prefix}QuerySaveBtn`),
    saved: $(`${prefix}QuerySaved`),
    remove: $(`${prefix}QueryDeleteBtn`),
    error: $(`${prefix}QueryError`),
    result: $(`${prefix}QueryResult`),
    examples: QUERY_EXAMPLES[prefix] || [],
    exampleIndex: 0,
  };
  spec.value = els.examples.length ? JSON.stringify(els.examples[0]) : "";
  els.run.onclick = () => runQueryTool(els);
  els.example.onclick = () => {
    if (!els.examples.length) return;
    els.exampleIndex = (els.exampleIndex + 1) % els.examples.length;
    els.spec.value = JSON.stringify(els.examples[els.exampleIndex]);
    els.status.textContent = `Exempel ${els.exampleIndex + 1} av ${els.examples.length}`;
  };
  spec.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") runQueryTool(els);
  });
  els.save.onclick = () => saveQueryTool(els);
  els.remove.onclick = () => removeQueryTool(els);
  els.saved.onchange = () => {
    const text = savedQueries(prefix)[els.saved.value];
    if (!text) return;
    els.spec.value = text;
    runQueryTool(els);
  };
  renderSavedQueries(els);
}

// Öppna en fråga som modellen körde i verktyget, så den går att ändra och köra om.
function openInQueryTool(prefix, spec) {
  const box = $(`${prefix}QuerySpec`);
  if (!box) return;
  box.value = JSON.stringify(spec, null, 2);
  const card = $(`${prefix}QueryCard`);
  if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
  box.focus();
}

async function runQueryTool(els) {
  els.error.hidden = true;
  els.error.textContent = "";
  let spec;
  try {
    spec = JSON.parse(els.spec.value);
  } catch (e) {
    showQueryToolError(els, `Frågan är inte giltig JSON: ${e.message}`);
    return;
  }
  els.run.disabled = true;
  els.status.textContent = "Kör…";
  try {
    const res = await fetch(els.url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: spec }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Frågan kunde inte köras");
    renderQueryToolResult(els, data);
    els.status.textContent =
      `${data.matched_rows ?? 0} rader matchade, ${data.group_count ?? 0} grupper`;
  } catch (e) {
    els.result.innerHTML = "";
    els.status.textContent = "";
    showQueryToolError(els, e.message);
  } finally {
    els.run.disabled = false;
  }
}

function showQueryToolError(els, message) {
  els.error.hidden = false;
  els.error.textContent = message;
}

function renderQueryToolResult(els, data) {
  const columns = data.columns || [];
  const rows = data.rows || [];
  const box = els.result;
  box.innerHTML = "";
  if (!rows.length) {
    box.innerHTML = '<p class="hint">Frågan matchade inga rader.</p>';
    return;
  }

  const table = document.createElement("div");
  table.className = "analysis-table";
  table.innerHTML = renderMdTable([
    `| ${columns.join(" | ")} |`,
    `| ${columns.map(() => "---").join(" | ")} |`,
    ...rows.map(
      (row) => `| ${row.map((v) => (v === null ? "" : String(v))).join(" | ")} |`
    ),
  ]);
  box.appendChild(table);

  const note = document.createElement("p");
  note.className = "hint";
  note.textContent =
    `${data.matched_rows ?? 0} rader matchade, ${data.group_count ?? 0} grupper` +
    (data.truncated ? `, visar de första ${rows.length}` : "");
  box.appendChild(note);

  const chart = queryToolChart(columns, rows);
  if (chart) box.appendChild(chart);

  const text = document.createElement("details");
  text.className = "query-text";
  const summary = document.createElement("summary");
  summary.textContent = "Samma tabell som text";
  const pre = document.createElement("pre");
  pre.className = "analysis-query-spec";
  pre.textContent = data.text || "";
  text.appendChild(summary);
  text.appendChild(pre);
  box.appendChild(text);
}

// Diagrammet ritas ur resultatet som det kom: första gruppkolumnen blir
// etiketter, en vald talkolumn blir värden. Inget skickas till modellen.
function queryToolChart(columns, rows) {
  const numeric = columns.filter((name, i) => {
    const values = rows.map((row) => row[i]);
    return (
      values.some((v) => typeof v === "number") &&
      values.every((v) => v === null || typeof v === "number")
    );
  });
  if (!numeric.length) return null;
  const groups = columns.filter((name) => !numeric.includes(name));

  const wrap = document.createElement("div");
  wrap.className = "query-chart";
  const controls = document.createElement("div");
  controls.className = "query-chart-controls";

  const type = document.createElement("select");
  [
    ["", "Inget diagram"],
    ["bar", "Stapel"],
    ["line", "Linje"],
  ].forEach(([value, label]) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    type.appendChild(option);
  });
  type.value = groups.length ? "bar" : "";

  const value = document.createElement("select");
  numeric.forEach((name) => {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    value.appendChild(option);
  });

  const draw = document.createElement("div");
  draw.className = "analysis-chart";

  const paint = () => {
    draw.innerHTML = "";
    if (!type.value) return;
    const index = columns.indexOf(value.value);
    const pairs = rows
      .filter((row) => typeof row[index] === "number")
      .map((row) => [
        groups.length
          ? groups.map((name) => String(row[columns.indexOf(name)])).join(" · ")
          : String(row[index]),
        row[index],
      ]);
    if (pairs.length < 2) return;
    const labels = pairs.map(([label]) => label);
    const values = pairs.map(([, v]) => v);
    const title = groups.length
      ? `${value.value} per ${groups.join(" + ")}`
      : value.value;
    if (type.value === "bar") {
      renderChart(draw, { type: "bar", title, labels, values });
    } else {
      renderChart(draw, {
        type: "line",
        title,
        labels,
        series: [{ name: value.value, values }],
      });
    }
  };
  type.onchange = paint;
  value.onchange = paint;

  controls.appendChild(type);
  controls.appendChild(value);
  wrap.appendChild(controls);
  wrap.appendChild(draw);
  paint();
  return wrap;
}

function savedQueries(prefix) {
  try {
    const data = JSON.parse(
      localStorage.getItem(QUERY_SAVED_PREFIX + prefix) || "{}"
    );
    return data && typeof data === "object" ? data : {};
  } catch (e) {
    return {};
  }
}

function writeSavedQueries(prefix, data) {
  try {
    localStorage.setItem(QUERY_SAVED_PREFIX + prefix, JSON.stringify(data));
  } catch (e) {
    // Privat läge eller full disk: frågan fungerar ändå, den sparas bara inte.
  }
}

function renderSavedQueries(els) {
  const names = Object.keys(savedQueries(els.prefix)).sort((a, b) =>
    a.localeCompare(b, "sv")
  );
  els.saved.innerHTML = "";
  const none = document.createElement("option");
  none.value = "";
  none.textContent = names.length ? "Sparade frågor…" : "Inga sparade frågor";
  els.saved.appendChild(none);
  names.forEach((name) => {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    els.saved.appendChild(option);
  });
  els.remove.disabled = !names.length;
}

function saveQueryTool(els) {
  const name = els.name.value.trim();
  if (!name) {
    els.status.textContent = "Ge frågan ett namn först.";
    return;
  }
  const data = savedQueries(els.prefix);
  data[name] = els.spec.value;
  writeSavedQueries(els.prefix, data);
  els.name.value = "";
  renderSavedQueries(els);
  els.saved.value = name;
  els.status.textContent = `Sparad som ${name}.`;
}

function removeQueryTool(els) {
  const name = els.saved.value;
  if (!name) return;
  const data = savedQueries(els.prefix);
  delete data[name];
  writeSavedQueries(els.prefix, data);
  renderSavedQueries(els);
  els.status.textContent = `Tog bort ${name}.`;
}

function askAnalysis() {
  askFlow("analysis", "/api/analysis/ask", refreshAnalysisLogs);
}

function askSimAnalysis() {
  askFlow("simAnalysis", "/api/simanalysis/ask", refreshSimAnalysisLogs);
}

async function askFlow(prefix, url, refresh) {
  const els = analysisEls(prefix);
  const q = els.question.value.trim();
  if (!q) return;
  const ask = () => askFlow(prefix, url, refresh);
  els.button.disabled = true;
  els.button.textContent = "Analyserar…";
  els.card.hidden = false;
  els.answer.innerHTML = '<p class="hint">Tänker…</p>';
  els.cannot.hidden = true;
  els.chart.innerHTML = "";
  els.followups.innerHTML = "";
  els.usage.textContent = "";
  els.queries.innerHTML = "";
  els.queriesBox.hidden = true;

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(errorText(data) || "Fel");
    renderAskResult(data, els, ask);
  } catch (e) {
    // Listan kan visa ett annat läge än servern, t.ex. efter en omstart.
    if (refresh) refresh();
    els.answer.innerHTML = `<p class="error">Fel: ${e.message}</p>`;
  } finally {
    els.button.disabled = false;
    els.button.textContent = "Analysera";
  }
}

function renderAskResult(data, els, ask) {
  if (data.cannot_answer) {
    els.cannot.hidden = false;
    els.cannot.textContent = `Underlaget räcker inte: ${data.cannot_answer}`;
  } else {
    els.cannot.hidden = true;
    els.cannot.textContent = "";
  }
  els.answer.innerHTML = markdownLite(data.answer || "");
  els.chart.innerHTML = "";
  if (data.chart) renderChart(els.chart, data.chart);

  els.followups.innerHTML = "";
  (data.followups || []).forEach((f) => {
    const b = document.createElement("button");
    b.className = "analysis-suggest";
    b.type = "button";
    b.textContent = f;
    b.onclick = () => {
      els.question.value = f;
      ask();
    };
    els.followups.appendChild(b);
  });

  const u = data.usage || {};
  els.usage.textContent = u.total_tokens
    ? `Modellanrop: ${u.total_tokens} tokens.`
    : "";

  renderQueryBox(data.queries || [], els);
}

// Frågorna som faktiskt kördes mot materialet, med resultatet. De gör svaret
// kontrollerbart: siffrorna går att räkna om för hand ur tabellerna.
function renderQueryBox(queries, els) {
  const box = els.queries;
  const wrap = els.queriesBox;
  box.innerHTML = "";
  if (!queries.length) {
    wrap.hidden = true;
    return;
  }
  wrap.hidden = false;
  els.queriesSummary.textContent =
    `Frågor mot materialet (${queries.length}) – klicka för att se dem`;

  queries.forEach((q, i) => {
    const item = document.createElement("div");
    item.className = "analysis-query";
    const spec = document.createElement("pre");
    spec.className = "analysis-query-spec";
    spec.textContent = `${i + 1}. ${JSON.stringify(q.spec || {})}`;
    item.appendChild(spec);

    const open = document.createElement("button");
    open.type = "button";
    open.className = "analysis-suggest";
    open.textContent = "Öppna i frågeverktyget";
    open.onclick = () => openInQueryTool(els.prefix, q.spec || {});
    item.appendChild(open);

    if (q.error) {
      const err = document.createElement("p");
      err.className = "analysis-query-error";
      err.textContent = `Frågan kunde inte köras: ${q.error}`;
      item.appendChild(err);
    } else {
      const table = document.createElement("div");
      table.className = "analysis-table";
      table.innerHTML = renderMdTable([
        `| ${(q.columns || []).join(" | ")} |`,
        `| ${(q.columns || []).map(() => "---").join(" | ")} |`,
        ...(q.rows || []).map(
          (row) => `| ${row.map((v) => (v === null ? "" : String(v))).join(" | ")} |`
        ),
      ]);
      item.appendChild(table);
      const note = document.createElement("p");
      note.className = "hint";
      const shown = (q.rows || []).length;
      note.textContent =
        `${q.matched_rows ?? 0} rader matchade` +
        (q.truncated ? `, visar de första ${shown}` : "");
      item.appendChild(note);
    }
    box.appendChild(item);
  });
}

// Minimal markdown: fetstil, kursiv, radbrytningar, punktlistor och tabeller.
// Ingen HTML från modellen släpps igenom, så svaret kan inte injicera markup.
function markdownLite(text) {
  const esc = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  const lines = esc.split(/\r?\n/);
  const out = [];
  let inList = false;
  let table = [];

  const flushTable = () => {
    if (table.length) {
      out.push(renderMdTable(table));
      table = [];
    }
  };

  for (const raw of lines) {
    const line = raw.trim();

    // Tabellrad: samla ihop och rendera när tabellen tar slut.
    if (line.startsWith("|") && line.endsWith("|")) {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      table.push(line);
      continue;
    }
    flushTable();

    const bullet = /^[-*]\s+(.*)$/.exec(line);
    if (bullet) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      out.push(`<li>${inlineMd(bullet[1])}</li>`);
      continue;
    }
    if (inList) {
      out.push("</ul>");
      inList = false;
    }
    if (line === "") out.push("");
    else out.push(`<p>${inlineMd(line)}</p>`);
  }
  if (inList) out.push("</ul>");
  flushTable();
  return out.join("");
}

// Dela en tabellrad "| a | b |" i celler.
function mdCells(row) {
  return row
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
}

function renderMdTable(rows) {
  if (rows.length === 0) return "";
  const header = mdCells(rows[0]);
  // Rad 2 är en avgränsare (---|---) om den bara består av streck och kolon.
  const isSep = (r) => /^[\s|:-]+$/.test(r);
  const bodyRows = rows.slice(isSep(rows[1] || "") ? 2 : 1);
  const head = header.map((c) => `<th>${inlineMd(c)}</th>`).join("");
  const body = bodyRows
    .map((r) => `<tr>${mdCells(r).map((c) => `<td>${inlineMd(c)}</td>`).join("")}</tr>`)
    .join("");
  return (
    `<table class="stat-table analysis-table"><thead><tr>${head}</tr></thead>` +
    `<tbody>${body}</tbody></table>`
  );
}

function inlineMd(s) {
  return s
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

// Diagram ritas som ren SVG – inga externa bibliotek behövs.
function renderChart(box, chart) {
  const type = chart.type;
  if (type === "table") {
    renderChartTable(box, chart);
    return;
  }
  if (type === "bar") {
    renderChartBar(box, chart);
    return;
  }
  if (type === "line") {
    renderChartLine(box, chart);
    return;
  }
}

function chartTitle(chart) {
  return chart.title ? `<div class="chart-title">${escapeHtml(chart.title)}</div>` : "";
}

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderChartTable(box, chart) {
  const cols = chart.columns || [];
  const rows = chart.rows || [];
  const head = cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("");
  const body = rows
    .map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`)
    .join("");
  box.innerHTML =
    chartTitle(chart) +
    `<table class="stat-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

const CHART_W = 640;
const CHART_H = 300;
const PAD = { top: 20, right: 16, bottom: 64, left: 48 };

function chartScaffold(chart, maxVal) {
  const plotW = CHART_W - PAD.left - PAD.right;
  const plotH = CHART_H - PAD.top - PAD.bottom;
  return { plotW, plotH, maxVal: maxVal > 0 ? maxVal : 1 };
}

function svgOpen() {
  return `<svg viewBox="0 0 ${CHART_W} ${CHART_H}" class="chart-svg" role="img" preserveAspectRatio="xMidYMid meet">`;
}

function renderChartBar(box, chart) {
  const labels = chart.labels || [];
  const values = (chart.values || []).map((v) => Number(v) || 0);
  const maxVal = Math.max(1, ...values);
  const { plotW, plotH } = chartScaffold(chart, maxVal);
  const n = Math.max(1, labels.length);
  const slot = plotW / n;
  const barW = Math.min(56, slot * 0.6);
  const baseY = PAD.top + plotH;

  let bars = "";
  labels.forEach((lab, i) => {
    const v = values[i] || 0;
    const h = (v / maxVal) * plotH;
    const x = PAD.left + slot * i + (slot - barW) / 2;
    const y = baseY - h;
    bars +=
      `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3" class="chart-bar"></rect>` +
      `<text x="${(x + barW / 2).toFixed(1)}" y="${(y - 4).toFixed(1)}" class="chart-val" text-anchor="middle">${escapeHtml(v)}</text>` +
      `<text x="${(PAD.left + slot * i + slot / 2).toFixed(1)}" y="${baseY + 16}" class="chart-lbl" text-anchor="middle">${escapeHtml(lab)}</text>`;
  });

  const axis = `<line x1="${PAD.left}" y1="${baseY}" x2="${CHART_W - PAD.right}" y2="${baseY}" class="chart-axis"></line>`;
  box.innerHTML = chartTitle(chart) + svgOpen() + axis + bars + "</svg>";
}

function renderChartLine(box, chart) {
  const labels = chart.labels || [];
  const series = chart.series || [];
  const allVals = series.flatMap((s) => (s.values || []).map((v) => Number(v) || 0));
  const maxVal = Math.max(1, ...allVals);
  const { plotW, plotH } = chartScaffold(chart, maxVal);
  const baseY = PAD.top + plotH;
  const n = Math.max(1, labels.length);
  const stepX = n > 1 ? plotW / (n - 1) : 0;
  const xAt = (i) => PAD.left + stepX * i;
  const yAt = (v) => baseY - (v / maxVal) * plotH;

  let paths = "";
  const palette = ["#9aa4b8", "#6fae8a", "#cf8378", "#c9b98f", "#8fa9cf"];
  series.forEach((s, si) => {
    const vals = (s.values || []).map((v) => Number(v) || 0);
    const pts = vals.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(" ");
    const color = palette[si % palette.length];
    paths += `<polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2" class="chart-line"></polyline>`;
    vals.forEach((v, i) => {
      paths += `<circle cx="${xAt(i).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="3" fill="${color}"></circle>`;
    });
  });

  const axis = `<line x1="${PAD.left}" y1="${baseY}" x2="${CHART_W - PAD.right}" y2="${baseY}" class="chart-axis"></line>`;
  let xl = "";
  labels.forEach((lab, i) => {
    xl += `<text x="${xAt(i).toFixed(1)}" y="${baseY + 16}" class="chart-lbl" text-anchor="middle">${escapeHtml(lab)}</text>`;
  });
  let legend = "";
  series.forEach((s, si) => {
    const color = palette[si % palette.length];
    legend += `<span class="chart-legend-item"><i style="background:${color}"></i>${escapeHtml(s.name || "")}</span>`;
  });

  box.innerHTML =
    chartTitle(chart) +
    svgOpen() +
    axis +
    paths +
    xl +
    "</svg>" +
    (legend ? `<div class="chart-legend">${legend}</div>` : "");
}

boot();
