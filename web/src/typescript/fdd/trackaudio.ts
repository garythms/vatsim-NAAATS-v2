/*
 *  TrackAudio: who spoke last on your frequencies. Talks to the TrackAudio program on THIS computer only (ws://127.0.0.1:49080/ws).
 *  Only callsign, frequency, time and length are kept (in this browser, on this computer). No audio is recorded or sent anywhere.
 */
import { writable, get } from "svelte/store";

export type Talk = { who: string; mine: boolean; freq: string; ts: number; secs: number };
export type TaState = { enabled: boolean; link: "off" | "up"; rx: { who: string; freq: string; since: number } | null; tx: boolean; history: Talk[]; source?: "vatsys" };

const EN_KEY = "vnaaats.trackaudio";
const HIST_KEY = "vnaaats.taHistory";
const MAX = 200;
const KEEP_SECONDS = 24 * 3600;
const PORT = 49080;
// Safety: if TrackAudio never sends "transmit ended", the TX chip would stay on for good. After this long with no end it is cleared.
const TX_MAX_SECONDS = 30;

function loadHist(): Talk[] {
  try {
    const a = JSON.parse(localStorage.getItem(HIST_KEY) ?? "[]");
    const cut = Date.now() / 1000 - KEEP_SECONDS;
    return Array.isArray(a) ? a.filter((t: Talk) => t && t.ts > cut).slice(0, MAX) : [];
  } catch (e) { return []; }
}
function saveHist(h: Talk[]): void { try { localStorage.setItem(HIST_KEY, JSON.stringify(h.slice(0, MAX))); } catch (e) { /* not kept */ } }

export function isEnabled(): boolean { try { return localStorage.getItem(EN_KEY) === "1"; } catch (e) { return false; } }
// Highlight the aircraft that is transmitting in the flight list. On unless switched off (the choice is kept on this computer).
const HL_KEY = "vnaaats.taHighlight";
function loadHl(): boolean { try { return localStorage.getItem(HL_KEY) !== "0"; } catch (e) { return true; } }
export const highlightOn = writable<boolean>(loadHl());
export function setHighlight(on: boolean): void {
  try { localStorage.setItem(HL_KEY, on ? "1" : "0"); } catch (e) { /* not kept */ }
  highlightOn.set(on);
}
try { window.addEventListener("storage", (e) => { if (e.key === HL_KEY) highlightOn.set(loadHl()); }); } catch (e) { /* no window */ }
// Scroll the flight list to the aircraft that starts transmitting (only if its row is not already on screen). On unless switched off.
const SC_KEY = "vnaaats.taScroll";
function loadSc(): boolean { try { return localStorage.getItem(SC_KEY) !== "0"; } catch (e) { return true; } }
export const scrollOn = writable<boolean>(loadSc());
export function setScroll(on: boolean): void {
  try { localStorage.setItem(SC_KEY, on ? "1" : "0"); } catch (e) { /* not kept */ }
  scrollOn.set(on);
}
try { window.addEventListener("storage", (e) => { if (e.key === SC_KEY) scrollOn.set(loadSc()); }); } catch (e) { /* no window */ }
// Everyone who is on the air right now (live) or just was (live = false, so the box fades out). Several aircraft can be here at once:
// a second aircraft calling never takes the first one's box away. An aircraft is dropped from the list after its fade (FADE_SECONDS).
export const FADE_SECONDS = 5;
export type Talker = { live: boolean; ended: number };
export const talkers = writable<Record<string, Talker>>({});
const dropTimers: Record<string, any> = {};
function talkerLive(who: string): void {
  if (!who) return;
  clearTimeout(dropTimers[who]);
  talkers.update((m) => ({ ...m, [who]: { live: true, ended: 0 } }));
}
function talkerEnded(who: string): void {
  if (!who) return;
  talkers.update((m) => ({ ...m, [who]: { live: false, ended: Date.now() } }));
  clearTimeout(dropTimers[who]);
  dropTimers[who] = setTimeout(() => talkers.update((m) => { const n = { ...m }; if (n[who] && !n[who].live) delete n[who]; return n; }), FADE_SECONDS * 1000 + 500);
}
function allEnded(): void { for (const who of Object.keys(get(talkers))) if (get(talkers)[who].live) talkerEnded(who); }

export const ta = writable<TaState>({ enabled: false, link: "off", rx: null, tx: false, history: [] });

let ws: WebSocket | null = null;
let retry: any = null;
let running = false;
let txSince = 0;
let txGuard: any = null;
function txClear(): void { clearTimeout(txGuard); txGuard = null; }

function upd(f: (s: TaState) => void): void { ta.update((s) => { f(s); return { ...s }; }); }
function mhz(hz: any): string { const n = Number(hz); return n > 1000 ? (n / 1e6).toFixed(3) : ""; }

function addTalk(t: Talk): void {
  upd((s) => { s.history = [t, ...s.history].slice(0, MAX); saveHist(s.history); });
}

export function handle(raw: string): void {
  let m: any;
  try { m = JSON.parse(raw); } catch (e) { return; }
  const type = String(m?.type ?? "");
  const v = m?.value ?? m ?? {};
  const now = Date.now() / 1000;
  if (type === "kRxBegin") {
    upd((s) => { s.rx = { who: String(v.callsign ?? "?").toUpperCase(), freq: mhz(v.pFrequencyHz), since: now }; });
    talkerLive(String(v.callsign ?? "").toUpperCase());
  } else if (type === "kRxEnd") {
    const cur = get(ta).rx;
    const who = String(v.callsign ?? cur?.who ?? "?").toUpperCase();
    const freq = mhz(v.pFrequencyHz) || cur?.freq || "";
    const since = cur && cur.who === who ? cur.since : now;
    upd((s) => { s.rx = null; });
    talkerEnded(who);
    addTalk({ who, mine: false, freq, ts: since, secs: Math.max(1, Math.round(now - since)) });
  } else if (type === "kTxBegin") {
    txSince = now;
    upd((s) => { s.tx = true; });
    txClear();
    // a missed kTxEnd must not leave TX showing: clear it (not recorded in the history, as its length is not known)
    txGuard = setTimeout(() => { txGuard = null; txSince = 0; upd((s) => { s.tx = false; }); }, TX_MAX_SECONDS * 1000);
  } else if (type === "kTxEnd") {
    txClear();
    upd((s) => { s.tx = false; });
    if (txSince) addTalk({ who: "You", mine: true, freq: "", ts: txSince, secs: Math.max(1, Math.round(now - txSince)) });
    txSince = 0;
  }
}

function connect(): void {
  if (!running) return;
  try {
    ws = new WebSocket("ws://127.0.0.1:" + PORT + "/ws");
  } catch (e) { schedule(); return; }
  ws.onopen = () => { txClear(); txSince = 0; upd((s) => { s.link = "up"; s.tx = false; }); };
  ws.onmessage = (e) => { if (typeof e.data === "string") handle(e.data); };
  ws.onclose = () => { txClear(); txSince = 0; upd((s) => { s.link = "off"; s.rx = null; s.tx = false; }); allEnded(); schedule(); };
  ws.onerror = () => { try { ws?.close(); } catch (e) { /* closing */ } };
}
function schedule(): void { if (running) { clearTimeout(retry); retry = setTimeout(connect, 5000); } }

export function start(): void {
  upd((s) => { s.enabled = isEnabled(); s.history = loadHist(); });
  startVatsys();
  if (!isEnabled() || running) return;
  running = true;
  connect();
}
export function stop(): void {
  running = false;
  clearTimeout(retry);
  try { ws?.close(); } catch (e) { /* closing */ }
  ws = null;
  txClear(); txSince = 0;
  upd((s) => { s.link = "off"; s.rx = null; s.tx = false; });
}
export function setEnabled(on: boolean): void {
  try { localStorage.setItem(EN_KEY, on ? "1" : "0"); } catch (e) { /* not kept */ }
  stop();
  upd((s) => { s.enabled = on; });
  if (on) start();
}
export function clearHistory(): void { upd((s) => { s.history = []; }); saveHist([]); }

/** A controller callsign (NAT_FSS, EGGX_CTR, ...). What a controller transmits is not "received" by you, so it is never the last RX; it still shows in the history. */
export function isAtc(who: string): boolean { return /_(CTR|FSS|TWR|APP|DEP|GND|DEL|ATIS|RMP|OBS|SUP|INS)$/.test(String(who ?? "").toUpperCase()); }
/** The last call received from a pilot. */
export function lastRx(s: TaState): Talk | null { return s.history.find((t) => !t.mine && !isAtc(t.who)) ?? null; }
export function hhmmss(ts: number): string {
  const d = new Date(ts * 1000);
  return [d.getUTCHours(), d.getUTCMinutes(), d.getUTCSeconds()].map((n) => String(n).padStart(2, "0")).join(":") + "Z";
}


/*
 *  vatSys: a controller who uses vatSys's own voice has no TrackAudio. The vNAAATS bridge in vatSys tells the server who it hears
 *  and the server hands that on (/rx/status). It feeds the same state as TrackAudio, so the talker box, Last RX list and F3 work.
 *  It is used only while the bridge is reporting; TrackAudio, if it is connected, is left alone.
 */
const VATSYS_POLL_MS = 1500;
let vTimer: any = null;
let vLive: Record<string, string> = {};            // callsign -> frequency, those the bridge says are talking now

export type VatsysRx = { active?: boolean; talking?: { who: string; freq: string; since: number }[] };

/** Apply one /rx/status answer. Exported so it can be tested without a server. */
export function feedVatsys(st: VatsysRx | null | undefined): void {
  const talking = st && st.active && Array.isArray(st.talking) ? st.talking : [];
  const active = !!(st && st.active);
  if (active && get(ta).link !== "up") upd((s) => { s.enabled = true; s.link = "up"; s.source = "vatsys"; });
  if (!active && get(ta).source === "vatsys") upd((s) => { s.enabled = isEnabled(); s.link = "off"; s.rx = null; s.source = undefined; });
  if (!active && Object.keys(vLive).length === 0) return;
  const now: Record<string, string> = {};
  for (const t of talking) now[String(t.who).toUpperCase()] = String(t.freq ?? "");
  for (const who of Object.keys(vLive)) {
    if (!(who in now)) handle(JSON.stringify({ type: "kRxEnd", value: { callsign: who, pFrequencyHz: Number(vLive[who]) * 1e6 } }));
  }
  for (const who of Object.keys(now)) {
    if (!(who in vLive)) handle(JSON.stringify({ type: "kRxBegin", value: { callsign: who, pFrequencyHz: Number(now[who]) * 1e6 } }));
  }
  vLive = now;
}

async function pollVatsys(): Promise<void> {
  try {
    const r = await fetch(((import.meta as any).env?.VITE_API_BASE ?? "") + "/rx/status", { credentials: "same-origin" });
    feedVatsys(r.ok ? await r.json() : null);
  } catch (e) { feedVatsys(null); }
}
export function startVatsys(): void {
  if (vTimer) return;
  pollVatsys();
  vTimer = setInterval(pollVatsys, VATSYS_POLL_MS);
}
export function stopVatsys(): void {
  clearInterval(vTimer); vTimer = null; feedVatsys(null);
}
