/*
 *  Aircraft menu (click a callsign): commands for EuroScope and copy-and-paste EuroScope dot commands.
 */
import { writable } from "svelte/store";

const apiBase: string = (import.meta as any).env?.VITE_API_BASE ?? "";

// The open aircraft menus, newest first (at most 3). Empty = no menu open.
export const MAX_MENUS = 3;
export const menuStack = writable<string[]>([]);
export function openMenu(callsign: string): void {
  const cs = (callsign || "").toUpperCase();
  if (!cs) return;
  menuStack.update((l) => [cs, ...l.filter((x) => x !== cs)].slice(0, MAX_MENUS));
}
export function closeMenu(callsign: string): void { menuStack.update((l) => l.filter((x) => x !== callsign)); }
export function closeAllMenus(): void { menuStack.set([]); }

export type Controller = { callsign: string; frequency: string; name: string; facility: number };

export async function loadControllers(): Promise<Controller[]> {
  try {
    const r = await fetch(apiBase + "/GetControllers", { credentials: "same-origin" });
    return r.ok ? await r.json() : [];
  } catch (e) { return []; }
}

// Copy text to the clipboard. Returns true if it worked.
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e2) { return false; }
  }
}

export const NO_CONTACT_TEXT = "This aircraft is within my controlling area but has not responded to contact me requests";

// The standard "no contact" wallop text, with the time (UTC) the first Contact Me went out when it is known
export function noContactText(firstMs: number): string {
  if (!firstMs) return NO_CONTACT_TEXT;
  const d = new Date(firstMs);
  const z = String(d.getUTCHours()).padStart(2, "0") + String(d.getUTCMinutes()).padStart(2, "0") + "z";
  return NO_CONTACT_TEXT + ". First contact me request was sent at " + z;
}

export function selcalCommand(code: string): string { return ".selcal " + code.toUpperCase().replace(/[^A-Z0-9]/g, ""); }
// EuroScope's .contactme takes no callsign: it acts on the aircraft you click or have selected
export function contactMeCommand(_callsign: string): string { return ".contactme"; }
export function wallopCommand(callsign: string, text: string): string {
  const t = text.trim().replace(/"/g, "'");
  return ".wallop " + callsign + " " + (t.indexOf(" ") >= 0 ? '"' + t + '"' : t);
}
export function validSelcal(code: string): boolean { return /^[A-Z0-9]{4}$/.test(code.toUpperCase().replace(/[-\s]/g, "")); }   // any four letters or numbers: VATSIM pilots are not limited to the real-world SELCAL letters
// Why a SELCAL code is not valid ("" if it is). Any four letters or numbers are fine: VATSIM pilots are not limited to the real-world SELCAL letters.
export function selcalProblem(code: string): string {
  const c = code.toUpperCase().replace(/[-\s]/g, "");
  return /^[A-Z0-9]{4}$/.test(c) ? "" : "SELCAL must be exactly 4 letters or numbers, like ABCD or AB12";
}

// Send a command to the controller's EuroScope. Returns an error message, or the command id as a number.
export async function queueCommand(body: Record<string, string | number>): Promise<string | number> {
  try {
    const r = await fetch(apiBase + "/cmd/queue", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "same-origin" });
    const d = await r.json().catch(() => ({}));
    return r.ok ? d.id : (d.error ?? "could not send the command");
  } catch (e) { return "cannot reach the server"; }
}

// Clicking an aircraft on the FDD circles it in white in EuroScope for a few seconds (switch it off with "Circle" on the FDD).
function readCircle(): boolean { try { return localStorage.getItem("vnaaats.circle") !== "off"; } catch (e) { return true; } }
export let circleOn: boolean = readCircle();
export function setCircle(on: boolean): void {
  circleOn = on;
  try { localStorage.setItem("vnaaats.circle", on ? "on" : "off"); } catch (e) { /* not saved, still works for this visit */ }
}
export const circleNote = writable<string>("");     // why the circle did not appear ("" = nothing to say)
let circleNoteTimer: any = null;
function noteCircle(text: string): void {
  circleNote.set(text);
  if (circleNoteTimer) clearTimeout(circleNoteTimer);
  if (text) circleNoteTimer = setTimeout(() => circleNote.set(""), 10000);
}
export async function circleInEs(callsign: string, force: boolean = false): Promise<void> {
  if ((!circleOn && !force) || !callsign) return;               // force: the Highlight button in the aircraft window works even when clicking an aircraft does not circle it
  try {
    const id = await queueCommand({ type: "highlight", callsign });
    if (typeof id === "string") { noteCircle("Highlight: " + id); return; }
    // wait up to 8 seconds for EuroScope to answer
    for (let i = 0; i < 8; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      const s = await commandState(id);
      if (s.state === "ok") { if (s.msg.indexOf("switched off") >= 0) noteCircle("Circle: " + s.msg); return; }
      if (s.state === "failed") { noteCircle("Circle: " + s.msg); return; }
    }
    noteCircle("Circle: your EuroScope did not answer. It needs the vNAAATS plugin 2.5.0 or newer, running with the vNAAATS display open. Turn the Circle off here if you do not want it.");
  } catch (e) { /* the circle is a nicety: never break a click */ }
}

// Which plugin version this controller's EuroScope is running, as far as the server can tell (null when it cannot be asked).
export async function pluginRunning(): Promise<{ seen: boolean; version: string; required: string; outdated: boolean } | null> {
  try {
    const r = await fetch(apiBase + "/plugin/running", { credentials: "same-origin" });
    return r.ok ? await r.json() : null;
  } catch (e) { return null; }
}

// The words for "EuroScope did not answer", saying why when the server knows.
export async function noAnswerReason(position: string): Promise<string> {
  const p = await pluginRunning();
  if (p && p.outdated) return "Your EuroScope is running vNAAATS plugin " + p.version + ", and " + p.required + " is required. Close EuroScope and press Update now in FDD for Windows: it replaces every old copy.";
  if (p && !p.seen) return "No vNAAATS plugin has reported in as " + position + ". Is EuroScope open with the plugin loaded? An old or missing plugin looks like this: open FDD for Windows and press Update now.";
  return "Waiting - is your EuroScope running with the vNAAATS plugin and signed in as " + position + "?";
}

// Wait for EuroScope's answer. state: ok | failed | waiting | pending | delivered
export async function commandState(id: number): Promise<{ state: string; msg: string }> {
  try {
    const r = await fetch(apiBase + "/cmd/status?id=" + id, { credentials: "same-origin" });
    if (!r.ok) return { state: "failed", msg: "lost track of the command" };
    return await r.json();
  } catch (e) { return { state: "pending", msg: "" }; }
}

export function natTrakCommand(callsign: string): string {
  return ".msg " + callsign + " *THIS IS AN AUTOMATED MESSAGE* - Your flight plan has you entering the NAT Oceanic Airspace. You are required to send a request for oceanic clearance (RCL), between 90 and 30 minutes before your oceanic entry point. Include in this request the highest flight level you can accept (MAX FL). This can be sent via CPDLC, or via nattrak.vatsim.net. Set Squawk 2000 within 10 mins after the oceanic entry point. If you are on UNICOM, contact the oceanic controller at the oceanic entry point with your Callsign only on first contact. If you are with a domestic controller, remain with them and wait until they hand you over before contacting oceanic. Further details and assistance can be found at https://ganderoceanic.ca/";
}

// Remember (sent = true) or forget (false) that the natTrak reminder was sent. Returns an error message or "".
export async function markNatTrakSent(callsign: string, sent: boolean): Promise<string> {
  try {
    const r = await fetch(apiBase + "/NatTrakSent", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ callsign, sent }), credentials: "same-origin" });
    const d = await r.json().catch(() => ({}));
    return r.ok ? "" : (d.error ?? "could not save");
  } catch (e) { return "cannot reach the server"; }
}
