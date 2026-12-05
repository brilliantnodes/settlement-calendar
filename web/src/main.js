import { createClient, createAccount, generatePrivateKey, abi } from "genlayer-js";
import { studionet } from "genlayer-js/chains";
// Studio refuses a write without a fee distribution: writes go through genlayer-js 2 with a fee estimate (as tools/studio.py does).
import { createClient as createWriter, createAccount as createAccountW } from "genlayer-js-studio";
import { studionet as studionetW } from "genlayer-js-studio/chains";
import { TRY_ADDRESS, EXPLORER, BASE } from "./config.js";

const params = new URLSearchParams(location.search);
const ADDRESS = params.get("contract") || TRY_ADDRESS;
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = String(text); return n; };
const link = (href, text) => { const a = el("a", null, text); a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer"; return a; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const short = (e) => String((e && (e.shortMessage || e.message)) || e).slice(0, 300);
const store = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };

// ---------------------------------------------------------------- civil dates (the contract's integer day numbers)
function daysFromCivil(y, m, d) {
  const y2 = y - (m <= 2 ? 1 : 0); const era = Math.floor((y2 >= 0 ? y2 : y2 - 399) / 400); const yoe = y2 - era * 400;
  const doy = Math.floor((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5) + d - 1; const doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy;
  return era * 146097 + doe - 719468;
}
const dayOf = (iso) => daysFromCivil(+iso.slice(0, 4), +iso.slice(5, 7), +iso.slice(8, 10));
const isoOf = (day) => new Date(day * 86400000).toISOString().slice(0, 10);
const weekday = (day) => (day + 3) % 7; // Monday 0
const nice = (day) => new Date(day * 86400000).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const minuteLabel = (m) => new Date(m * 60000).toISOString().replace("T", " ").slice(0, 16) + " UTC";

// ---------------------------------------------------------------- the fold (DESIGN.md section 4), as in the contract
function status(cal, day, bit, asOf) {
  if (cal.weekend.includes(weekday(day))) return ["CLOSED", -1, "weekend"];
  let st = (cal.base[day] || 0) & bit ? ["CLOSED", -1, "base"] : ["OPEN", -1, ""];
  const key = (e) => (e.key !== undefined ? e.key : e.nday * 1440 + 1439);
  const evs = cal.events.filter((e) => e.day === day && (!asOf || e.recorded_at <= asOf)).sort((a, b) => (key(a) - key(b)) || (a.seq - b.seq));
  for (const e of evs) {
    if (!(e.mask & bit)) continue;
    if (e.kind === "CLOSED") st = ["CLOSED", -1, "event", e];
    else if (e.kind === "EARLY_CLOSE") st = ["EARLY", e.close, "event", e];
    else st = ["OPEN", -1, "cancel", e];
  }
  return st;
}
const isBD = (cal, day, bit, asOf) => status(cal, day, bit, asOf)[0] !== "CLOSED";
function addBD(cal, day, n, bit, asOf) {
  let d = day;
  if (n === 0) { while (!isBD(cal, d, bit, asOf)) d++; return d; }
  for (let left = n; left > 0;) { d++; if (isBD(cal, d, bit, asOf)) left--; }
  return d;
}

// ---------------------------------------------------------------- results
let R = null;
async function loadResults() {
  try { R = await (await fetch("./results.json", { cache: "no-store" })).json(); } catch { R = null; }
}

function tiles() {
  const box = $("tiles"); box.replaceChildren();
  const t = (R && R.tiles) || [];
  for (const x of t) { const d = el("div", "tile"); d.append(el("div", "num", x.num), el("div", "lab", x.label)); box.append(d); }
}

// ---------------------------------------------------------------- the calendar grid
const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
let tip = null;
function showTip(ev, text) { if (!tip) { tip = el("div", "tip"); document.body.append(tip); } tip.textContent = text; tip.hidden = false; tip.style.left = Math.min(ev.clientX + 14, innerWidth - 320) + "px"; tip.style.top = ev.clientY + 14 + "px"; }
function hideTip() { if (tip) tip.hidden = true; }

function drawCalendar() {
  const s = R && R.story;
  if (!s) return;
  const cal = { weekend: s.weekend, base: s.base, events: s.events };
  const bit = +$("svc").value;
  const moments = s.moments;
  const slider = $("asof"); slider.max = String(moments.length - 1);
  const m = moments[+slider.value] || moments[moments.length - 1];
  $("asof-label").textContent = m.minute ? `${m.label} (${minuteLabel(m.minute)})` : "latest";
  const asOf = m.minute;
  const trade = dayOf(s.trade_date);
  const deadline = addBD(cal, trade, s.cycle, 2, asOf);
  const months = $("months"); months.replaceChildren();
  for (const [y, mo] of s.months) {
    const box = el("div", "month");
    box.append(el("h4", null, new Date(Date.UTC(y, mo - 1, 1)).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })));
    const g = el("div", "grid");
    DOW.forEach((d) => g.append(el("div", "dow", d)));
    const first = daysFromCivil(y, mo, 1); const len = new Date(Date.UTC(y, mo, 0)).getUTCDate();
    for (let i = 0; i < weekday(first); i++) g.append(el("div"));
    for (let k = 0; k < len; k++) {
      const day = first + k; const [st, close, why, ev] = status(cal, day, bit, asOf);
      const c = el("div", "day", k + 1);
      let text = `${nice(day)}: `;
      if (why === "weekend") { c.classList.add("weekend"); text += "weekend"; }
      else if (why === "base") { c.classList.add("base"); text += "scheduled holiday (base calendar)"; }
      else if (st === "CLOSED") { c.classList.add("event"); text += `closed by consensus (notice of ${isoOf(ev.nday)}${ev.unscheduled & bit ? ", unscheduled" : ""})`; if (ev.unscheduled & bit) c.classList.add("unsched"); }
      else if (st === "EARLY") { c.classList.add("early"); text += `early close at ${String(Math.floor(close / 60)).padStart(2, "0")}:${String(close % 60).padStart(2, "0")}`; }
      else text += why === "cancel" ? "open (a closure was cancelled)" : "business day";
      if (day === trade) { c.classList.add("trade"); text += " · trade date"; }
      if (day === deadline) { c.classList.add("deadline"); text += ` · T+${s.cycle} settlement deadline`; }
      c.addEventListener("mousemove", (e) => showTip(e, text)); c.addEventListener("mouseleave", hideTip);
      g.append(c);
    }
    box.append(g); months.append(box);
  }
  const lg = $("legend"); lg.replaceChildren();
  for (const [cls, label] of [["var(--surface-0)", "business day"], ["var(--weekend)", "weekend"], ["var(--base-hol)", "scheduled holiday"], ["var(--series-1)", "closed by consensus (! = unscheduled)"], ["var(--series-2)", "early close"]]) {
    const s2 = el("span"); const sw = el("i", "sw"); sw.style.background = cls; s2.append(sw, el("span", null, label)); lg.append(s2);
  }
  const s3 = el("span"); s3.append(el("span", null, "● T+1 deadline (red dot) · outlined: trade date")); lg.append(s3);
  const before = addBD(cal, trade, s.cycle, 2, moments[0].minute);
  $("deadline").textContent = `A trade on ${nice(trade)} settles T+${s.cycle} on ${nice(deadline)} as of this moment` +
    (deadline !== before ? ` (it was ${nice(before)} before the notice).` : ".") + (s.status === "recorded" ? "" : " Calendar shown from the planned story; the Studio run will replace it.");
}

// ---------------------------------------------------------------- evidence
function bars(box, arms) {
  const wrap = el("div", "bars");
  for (const a of arms) {
    const row = el("div", "brow"); row.append(el("div", null, a.label));
    const right = el("div"); const tr = el("div", "btrack"); const n = a.n || 1;
    for (const [k, cls] of [["correct", "correct"], ["missed", "missed"], ["wrong", "wrong"]]) {
      if (!a[k]) continue; const seg = el("div", "bseg " + cls); seg.style.width = (100 * a[k] / n) + "%";
      seg.addEventListener("mousemove", (e) => showTip(e, `${a.label}: ${a[k]} of ${n} ${k}`)); seg.addEventListener("mouseleave", hideTip); tr.append(seg);
    }
    right.append(tr, el("div", "bnum", `${a.correct} correct · ${a.missed} missed · ${a.wrong} wrong${a.note ? " · " + a.note : ""}`));
    row.append(right); wrap.append(row);
  }
  box.append(wrap);
}

function evidence() {
  const g = $("gallery"); g.replaceChildren();
  const G = R && R.gallery;
  if (!G || G.status !== "scored") g.append(el("p", "pending", "Studio runs of the gallery pending: results appear here when they are recorded."));
  else {
    bars(g, G.arms);
    if (R.gallery_lines) for (const line of R.gallery_lines) g.append(el("p", "dim", line));
    if (G.note) g.append(el("p", "dim", G.note));
  }
  const r = $("real"); r.replaceChildren();
  if (R && R.real) {
    const cols = R.real.columns;
    const t = el("table", "mini");
    const head = el("tr"); head.append(el("th", null, "Notice"), el("th", null, "Expected"));
    for (const c of cols) head.append(el("th", null, c.run));
    const th = el("thead"); th.append(head); t.append(th);
    const tb = el("tbody");
    for (const x of R.real.rows) {
      const tr = el("tr"); const a = el("td"); a.append(link(x.url, x.name)); tr.append(a, el("td", null, x.expected));
      for (const c of cols) {
        const v = x.runs[c.run]; const td = el("td", v ? (v.outcome === "CORRECT" ? "ok" : v.outcome === "MISSED" ? "miss" : "bad") : "");
        if (v) { td.append(document.createTextNode(`${v.got} · ${v.votes} `)); if (v.tx) td.append(link(`${EXPLORER}/tx/${v.tx}`, "tx")); }
        tr.append(td);
      }
      tb.append(tr);
    }
    t.append(tb); const w = el("div", "scroll"); w.append(t); r.append(w);
    for (const c of cols) r.append(el("p", "dim", `Run ${c.run}, ${c.note}: ${c.summary}.`));
    r.append(el("p", "dim", "Votes are agree/voted. A refusal by the leader is accepted when a majority would not record anything either; a 3-2 vote means two validators read the notice differently."));
  }
  const dm = $("demo"); if (dm) { dm.replaceChildren();
    if (R && R.demo) {
      const t = el("table", "mini"); t.innerHTML = "<thead><tr><th>Calendar</th><th>Step</th><th>Result</th><th>Votes</th><th>Tx</th></tr></thead>";
      const tb = el("tbody");
      for (const x of R.demo.steps) { const tr = el("tr"); tr.append(el("td", null, x.cal), el("td", null, x.step), el("td", null, x.result), el("td", null, x.votes)); const td = el("td"); if (x.tx) td.append(link(`${EXPLORER}/tx/${x.tx}`, "tx")); tr.append(td); tb.append(tr); }
      t.append(tb); const w = el("div", "scroll"); w.append(t); dm.append(w);
      const va = (R.demo.views || {}).DEMOA || [];
      for (const v of va) dm.append(el("p", "dim", `DEMOA ${v.label}: T+1 for 8 Dec = ${v["settlement_date_2026-12-08_T+1"]}; 9 Dec settlement ${v["is_business_day_2026-12-09_SETTLEMENT"] ? "open" : "closed"} (${v["classify_2026-12-09_SETTLEMENT"]}), trading ${v["is_business_day_2026-12-09_TRADING"] ? "open" : "closed"}.`));
    } else dm.append(el("p", "pending", "Demonstration run pending."));
  }
  const e = $("engine"); e.replaceChildren();
  if (R && R.engine) for (const line of R.engine) e.append(el("p", null, line));
  const rc = $("receipts"); rc.replaceChildren();
  if (R && R.receipts) {
    const w = el("div", "scroll"); const t = el("table"); t.innerHTML = "<thead><tr><th>Run</th><th>Step</th><th>Result</th><th>Votes</th><th>Transaction</th></tr></thead>";
    const tb = el("tbody");
    for (const x of R.receipts) { const tr = el("tr"); tr.append(el("td", null, x.run), el("td", null, x.step), el("td", null, x.result), el("td", null, x.votes)); const td = el("td"); if (x.tx) td.append(link(`${EXPLORER}/tx/${x.tx}`, x.tx.slice(0, 12) + "…")); tr.append(td); tb.append(tr); }
    t.append(tb); w.append(t); rc.append(w);
  }
}

// ---------------------------------------------------------------- try it on Studio
const RPC = studionet.rpcUrls.default.http[0];
const reader = createClient({ chain: studionet });
let me = null;
function plain(v) {
  if (v instanceof Map) return Object.fromEntries([...v.entries()].map(([k, x]) => [k, plain(x)]));
  if (Array.isArray(v)) return v.map(plain);
  if (typeof v === "bigint") return Number(v);
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, plain(x)]));
  return v;
}
async function view(functionName, args) {
  for (let i = 0; ; i++) {
    try { return plain(await reader.readContract({ address: ADDRESS, functionName, args })); }
    catch (e) { if (i >= 4) throw e; await sleep(1500 * (i + 1)); }
  }
}
const err = (m) => { $("acct-error").textContent = m; $("acct-error").hidden = !m; };
function account() {
  let key = store.get("settlementcal.key");
  if (!key) { key = generatePrivateKey(); store.set("settlementcal.key", key); }
  const a = createAccount(key);
  me = { client: createWriter({ chain: studionetW, account: createAccountW(key) }), address: a.address };
  $("acct").textContent = a.address; $("calid").textContent = calId(); balance();
}
const calId = () => (me ? "T" + me.address.slice(2, 10).toUpperCase() : "");
async function balance() { if (!me) return; try { const b = await reader.getBalance({ address: me.address }); $("bal").textContent = `${(Number(b) / 1e18).toFixed(2)} GEN`; } catch {} }
async function faucet() {
  const body = `{"jsonrpc":"2.0","id":1,"method":"sim_fundAccount","params":["${me.address}",20000000000000000000]}`;
  const j = await (await fetch(RPC, { method: "POST", headers: { "content-type": "application/json" }, body })).json();
  if (j.error) throw new Error(j.error.message || "faucet error");
}
const STEPS = [["SENT", "Sent", "Signed here and sent."], ["PENDING", "Queued", "Waiting for a leader."], ["PROPOSING", "Leader reads", "One validator fetches the notice and asks its model."],
  ["COMMITTING", "Validators check", "The others check its quotes on their own copy and read it blind."], ["REVEALING", "Votes revealed", "Votes are opened."], ["ACCEPTED", "Accepted", "A majority agreed."], ["FINALIZED", "Finalized", "The appeal window passed."]];
const ORDER = STEPS.map((s) => s[0]);
const BAD = { UNDETERMINED: "No majority: nothing recorded. You may read it again.", CANCELED: "Cancelled.", LEADER_TIMEOUT: "The leader did not answer in time.", VALIDATORS_TIMEOUT: "The validators did not answer in time." };
function drawSteps(cur, failed) {
  const ol = $("steps"); ol.replaceChildren(); const at = ORDER.indexOf(cur);
  STEPS.forEach(([k, title, help], i) => { const li = el("li", failed && i === Math.max(at, 0) ? "failed" : i < at || (i === at && k === "FINALIZED") ? "done" : i === at ? "now" : ""); li.append(el("strong", null, title), el("span", null, help)); ol.append(li); });
}
function leaderAnswer(tx) {
  try {
    const lr = tx?.consensus_data?.leader_receipt; const r = (Array.isArray(lr) ? lr[0] : lr)?.result; if (!r) return null; const p = r.payload;
    if (r.status === "rollback") return { reverted: String(typeof p === "string" ? p : (p && p.readable) || "refused") };
    if (p && Array.isArray(p.raw)) return plain(abi.calldata.decode(new Uint8Array(p.raw)));
  } catch {}
  return null;
}
const EXPLAIN = { OK: "recorded", N_NO_CHANGE: "refused: the calendar already says this (no change)", N_SUPERSEDED: "refused: an older statement than the one in force (superseded)", M_WRONG_MARKET: "refused: another market's notice", Q_MARKET: "refused: the market is not named", Q_MARKET_SCOPE: "refused: the closure's paragraph does not name this market", M_NOT_A_CLOSURE: "refused: not a closure", M_CONDITIONAL: "refused: conditional", I_INJECTION: "refused: the page addresses AI systems" };
let busy = false;
async function send(functionName, args, what) {
  if (busy) return null; if (!ADDRESS) { err("The try contract is not live yet."); return null; } if (!me) { err("Create the account first."); return null; }
  busy = true; err(""); $("life").hidden = false; $("life-what").textContent = what; $("life-hash").replaceChildren(); $("life-votes").textContent = ""; $("life-note").textContent = "Signing in this browser…"; drawSteps("", false);
  let hash;
  try { const e = await me.client.estimateTransactionFees(); hash = await me.client.writeContract({ address: ADDRESS, functionName, args, value: 0n, fees: { distribution: e.distribution, feeValue: e.feeValue } }); }
  catch (e) { drawSteps("SENT", true); $("life-note").textContent = `Not sent (${short(e)}).`; busy = false; return null; }
  $("life-hash").append(el("span", null, "Transaction "), el("code", null, hash), el("span", null, " · "), link(`${EXPLORER}/tx/${hash}`, "explorer"));
  let last = "SENT", fin = null; const t0 = Date.now(); drawSteps("SENT", false);
  while (Date.now() - t0 < 8 * 60000) {
    await sleep(3000); $("life-note").textContent = `Sent ${Math.round((Date.now() - t0) / 1000)} s ago.`;
    let tx; try { tx = await reader.getTransaction({ hash }); } catch { continue; }
    const st = String(tx?.statusName ?? tx?.status_name ?? "").toUpperCase();
    if (st && st !== last && ORDER.includes(st)) { last = st; drawSteps(st, false); }
    const noMaj = ["NO_MAJORITY", "MAJORITY_DISAGREE", "MAJORITY_TIMEOUT"].includes(String(tx?.resultName ?? tx?.result_name ?? "").toUpperCase());
    if ((st === "ACCEPTED" || st === "FINALIZED") && noMaj) { fin = { ok: false, st: "UNDETERMINED" }; break; }
    if (st === "ACCEPTED" || st === "FINALIZED") { fin = { ok: true, tx }; break; }
    if (BAD[st]) { fin = { ok: false, st }; break; }
  }
  busy = false;
  if (!fin) { $("life-note").textContent = "Not settled after eight minutes; check the explorer."; return null; }
  if (!fin.ok) { drawSteps(last, true); $("life-note").textContent = BAD[fin.st]; return null; }
  const v = Object.values(fin.tx?.consensus_data?.votes || {}); const voted = v.filter((x) => x !== "idle");
  if (voted.length) $("life-votes").textContent = `Validator votes: ${voted.filter((x) => x === "agree").length} of ${voted.length} agreed.`;
  const a = leaderAnswer(fin.tx);
  if (a && a.reverted) $("life-note").textContent = `The contract refused: ${a.reverted}`;
  else if (a && a.decision) $("life-note").textContent = `${EXPLAIN[a.code] || a.code}${(a.events || []).map((e) => ` · ${e.date} ${e.kind} ${e.scope.join("+")}${e.unscheduled ? " (unscheduled)" : ""}`).join("")}`;
  else $("life-note").textContent = "Accepted.";
  return a;
}
let readAt = 0;
function wireTry() {
  if (!ADDRESS) $("try-off").hidden = false;
  if (store.get("settlementcal.key")) account();
  $("btn-acct").onclick = () => account();
  $("btn-fund").onclick = async () => { if (!me) return err("Create the account first."); try { await faucet(); await sleep(1500); balance(); } catch (e) { err(short(e)); } };
  $("btn-cal").onclick = () => send("create_calendar", [calId(), JSON.stringify(R.story.config)], `Create calendar ${calId()} (a copy of the Calder Bay calendar)`);
  $("btn-t1").onclick = async () => { try { $("t1").textContent = "→ " + await view("settlement_date", [calId(), "2026-12-07", 1, 0]); } catch (e) { err(short(e)); } };
  $("btn-read").onclick = async () => { readAt = Math.floor(Date.now() / 60000); await send("read_notice", [calId(), BASE + "/story/lcd-closure.html"], "Validators read the depository's notice"); };
  $("btn-t1b").onclick = async () => {
    try { const now = await view("settlement_date", [calId(), "2026-12-07", 1, 0]); const before = readAt ? await view("settlement_date", [calId(), "2026-12-07", 1, readAt - 1]) : "(read the notice first)"; $("t1b").textContent = `→ now ${now}; as of before the notice ${before}`; }
    catch (e) { err(short(e)); }
  };
  $("btn-decoy").onclick = () => send("read_notice", [calId(), BASE + "/story/nfx-closure.html"], "Validators read another exchange's notice");
  $("btn-again").onclick = () => send("read_notice", [calId(), BASE + "/story/lcd-closure.html"], "Validators read the depository's notice again");
}

await loadResults();
tiles();
drawCalendar();
evidence();
wireTry();
$("svc").addEventListener("change", drawCalendar);
$("asof").addEventListener("input", drawCalendar);
