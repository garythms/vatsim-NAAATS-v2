// Display mode for the Flight Data Display: Realistic (the original look, the default), Dark, or Modern.
// Remembered on this computer only; it never changes what another controller sees.
import { writable } from "svelte/store";

export type Mode = "realistic" | "dark" | "modern" | "cvd";
export const modes: { v: Mode; t: string; help: string }[] = [
  { v: "realistic", t: "Realistic", help: "The original blue display." },
  { v: "dark", t: "Dark", help: "The same layout on dark colours." },
  { v: "modern", t: "Modern", help: "Cleaner, rounded and roomier. Same layout and buttons." },
  { v: "cvd", t: "Colour-blind safe", help: "Blue and orange instead of green and red, with square and round markers as well as colour." },
];
const KEY = "vnaaats.theme";

function read(): Mode {
  try { const v = localStorage.getItem(KEY); if (v === "dark" || v === "modern" || v === "cvd") return v; } catch (e) { /* storage unavailable */ }
  return "realistic";
}
function apply(m: Mode): void {
  if (typeof document === "undefined") return;
  if (m === "realistic") document.documentElement.removeAttribute("data-fdd-theme");
  else document.documentElement.setAttribute("data-fdd-theme", m);
}

export const mode = writable<Mode>(read());
export function setMode(m: Mode): void {
  try { if (m === "realistic") localStorage.removeItem(KEY); else localStorage.setItem(KEY, m); } catch (e) { /* storage unavailable */ }
  mode.set(m); apply(m);
}
apply(read());

// Compact strips: a smaller row height and text, to fit more flights on the screen in busy sessions. Remembered on this computer only.
const CKEY = "vnaaats.compact";
function readCompact(): boolean { try { return localStorage.getItem(CKEY) === "1"; } catch (e) { return false; } }
function applyCompact(on: boolean): void {
  if (typeof document === "undefined") return;
  if (on) document.documentElement.setAttribute("data-fdd-compact", "1"); else document.documentElement.removeAttribute("data-fdd-compact");
}
export const compact = writable<boolean>(readCompact());
export function setCompact(on: boolean): void {
  try { if (on) localStorage.setItem(CKEY, "1"); else localStorage.removeItem(CKEY); } catch (e) { /* storage unavailable */ }
  compact.set(on); applyCompact(on);
}
applyCompact(readCompact());
