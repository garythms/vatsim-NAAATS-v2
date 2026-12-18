/*
 *  The conflict alarm box. EuroScope (the plugin) reports the conflict alerts that involve an aircraft its controller is tracking; the server keeps
 *  them, and this page asks every 2 seconds. A new alert opens the alarm box on the FDD, whatever the FDD is showing, and plays a tone until the
 *  controller presses Acknowledge. Acknowledging only silences and hides it here: EuroScope keeps drawing the alert (and the lines) until it clears.
 *  If a warning (yellow) gets worse and becomes critical (red) it alarms again.
 */
import { writable, get } from "svelte/store";
import * as sounds from "./sounds";
import * as dataHandler from "./data";

const apiBase: string = (import.meta as any).env?.VITE_API_BASE ?? "";

export type Conflict = {
  a: string; b: string; tier: "W" | "C"; minutes: number; nm: number; levelA: number; levelB: number;
  relation: "SAME" | "OPP" | "CROSS"; lat: number; lon: number; nowNm: number; key: string; acked: boolean;
};

export const conflicts = writable<Conflict[]>([]);
let timer: any = null;
let repeat: any = null;
const sounded = new Set<string>();          // key|tier already sounded once (a warning sounds once; a critical repeats while unacknowledged)
let actx: AudioContext | null = null;

function ctx(): AudioContext | null {
  try {
    actx = actx ?? new (window.AudioContext || (window as any).webkitAudioContext)();
    if (actx.state === "suspended") void actx.resume();
    return actx.state === "running" ? actx : null;
  } catch (e) { return null; }
}
try { window.addEventListener("pointerdown", () => { ctx(); }, { once: true }); } catch (e) { /* no window */ }

/** Warning: two falling notes, once. Critical: a fast two-pitch warble, twice, repeated until acknowledged. */
export function playConflictTone(tier: "W" | "C", test: boolean = false): void {
  if (!test && !dataHandler.soundOn) return;
  const vol = sounds.gain("conflict");
  if (vol <= 0) return;
  const c = ctx();
  if (!c) return;
  const t0 = c.currentTime + 0.02;
  const note = (f: number, at: number, len: number, type: OscillatorType, level: number) => {
    const o = c.createOscillator(), g = c.createGain();
    o.type = type; o.frequency.value = f; o.connect(g); g.connect(c.destination);
    g.gain.setValueAtTime(0, t0 + at); g.gain.linearRampToValueAtTime(level * vol, t0 + at + 0.02);
    g.gain.exponentialRampToValueAtTime(0.001, t0 + at + len);
    o.start(t0 + at); o.stop(t0 + at + len + 0.02);
  };
  if (tier === "W") { note(1047, 0, 0.5, "triangle", 0.3); note(784, 0.23, 0.7, "triangle", 0.3); return; }
  for (const start of [0, 1.1]) {                              // two warbles of 0.9 s: 1000 Hz and 2000 Hz alternating six times a second
    const o = c.createOscillator(), g = c.createGain();
    o.type = "sine"; o.connect(g); g.connect(c.destination);
    for (let i = 0; i < 11; i++) o.frequency.setValueAtTime(i % 2 === 0 ? 1000 : 2000, t0 + start + i / 12);
    g.gain.setValueAtTime(0, t0 + start); g.gain.linearRampToValueAtTime(0.3 * vol, t0 + start + 0.03);
    g.gain.setValueAtTime(0.3 * vol, t0 + start + 0.85); g.gain.linearRampToValueAtTime(0, t0 + start + 0.92);
    o.start(t0 + start); o.stop(t0 + start + 0.95);
  }
}

function checkSound(list: Conflict[]): void {
  const open = list.filter((x) => !x.acked);
  const live = new Set(list.map((x) => x.key + "|" + x.tier));
  for (const k of [...sounded]) if (!live.has(k)) sounded.delete(k);        // it cleared: sound again if it comes back
  for (const x of open) {
    const id = x.key + "|" + x.tier;
    if (x.tier === "W" && !sounded.has(id)) { sounded.add(id); playConflictTone("W"); }
  }
  const crit = open.some((x) => x.tier === "C");
  if (crit && !repeat) { playConflictTone("C"); repeat = setInterval(() => playConflictTone("C"), 3500); }
  if (!crit && repeat) { clearInterval(repeat); repeat = null; }
}

export function setConflicts(list: Conflict[]): void {   // also used by the example page
  conflicts.set(list);
  checkSound(list);
}

async function poll(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/conflicts", { credentials: "same-origin" });
    if (!r.ok) return;
    const d: { conflicts: Conflict[] } = await r.json();
    setConflicts(d.conflicts ?? []);
  } catch (e) { /* offline: try again next time */ }
}

export async function acknowledge(key: string): Promise<void> {
  conflicts.update((l) => l.map((x) => (key === "ALL" || x.key === key ? { ...x, acked: true } : x)));   // silence at once; the server remembers it
  checkSound(get(conflicts));
  try {
    await fetch(apiBase + "/conflictack", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key }), credentials: "same-origin" });
  } catch (e) { /* the next poll shows the truth */ }
}

export function startConflictAlarm(): void {
  if (timer) return;
  poll();
  timer = setInterval(poll, 2000);
}
export function stopConflictAlarm(): void {
  if (timer) clearInterval(timer);
  if (repeat) clearInterval(repeat);
  timer = null; repeat = null;
  conflicts.set([]);
  sounded.clear();
}

// ---- the words in the box -------------------------------------------------------------------------------------------------------------------------
function coord(lat: number, lon: number): string {
  const f = (v: number, p: string, n: string, w: number) => String(Math.abs(Math.round(v * 10) / 10).toFixed(1)).padStart(w, "0") + (v >= 0 ? p : n);
  return f(lat, "N", "S", 4) + " " + f(lon, "E", "W", 5);
}
export function whereText(x: Conflict): string {
  return "Closest point about " + coord(x.lat, x.lon) + (x.minutes <= 0 ? ", now" : ", in " + x.minutes + " min") + ", " + x.nm + " NM apart";
}
export function whyText(x: Conflict): string {
  const fl = (n: number) => "FL" + n;
  const dv = Math.abs(x.levelA - x.levelB);
  const level = dv < 5 ? "both at " + fl(x.levelA) + " (same level)" : fl(x.levelA) + " and " + fl(x.levelB) + " (" + dv * 100 + " ft apart)";
  const closing = x.nm < x.nowNm - 1;            // the closest point is closer than they are now
  const rel = x.relation === "SAME" ? (closing ? "flying the same way and closing" : "flying the same way, not closing (the gap is steady or growing)") : x.relation === "OPP" ? "flying head-on, opposite directions" : "on crossing routes";
  return level + ", " + rel + (x.tier === "C" ? ". Below the separation minimum." : ". Close to the separation minimum, not yet below it.");
}
