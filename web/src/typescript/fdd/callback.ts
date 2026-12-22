/*
 *  Call-back flags: "remember to call this aircraft back", in the order they were flagged.
 *  Flag from the Last RX list; the flight strip shows the place in the queue as a red number (1 = call first).
 *  Clear a flag when the call is handled and the others move up. Kept on this computer only.
 */
import { writable } from "svelte/store";

const KEY = "vnaaats.callbacks";

function load(): string[] {
  try { const a = JSON.parse(localStorage.getItem(KEY) ?? "[]"); return Array.isArray(a) ? a.filter((x) => typeof x === "string") : []; } catch (e) { return []; }
}

export const callbacks = writable<string[]>(load());
callbacks.subscribe((v) => { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) { /* storage blocked: kept until the page is reloaded */ } });
try { window.addEventListener("storage", (e) => { if (e.key === KEY) callbacks.set(load()); }); } catch (e) { /* no window */ }

/** Flag the aircraft for a call back, or clear its flag. */
export function toggleCallback(callsign: string): void {
  const cs = (callsign ?? "").trim().toUpperCase();
  if (!cs || cs === "YOU") return;
  callbacks.update((l) => (l.includes(cs) ? l.filter((x) => x !== cs) : [...l, cs]));
}

export function clearCallbacks(): void { callbacks.set([]); }

/** 1 = call first. 0 = not flagged. */
export function callbackNumber(list: string[], callsign: string): number { return list.indexOf((callsign ?? "").toUpperCase()) + 1; }
