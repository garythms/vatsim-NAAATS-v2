/*
 *  Who is using the FDD, which position they are working, and sending edits to the server.
 */
import { get, writable } from "svelte/store";
import * as dataHandler from "./data";
import * as app from "./app";

const apiBase: string = (import.meta as any).env?.VITE_API_BASE ?? "";

export type Session = {
  editing: boolean;   // the server has some way to log in
  password: boolean;
  vatsim: boolean;
  loggedIn: boolean;
  name: string;
  cid: string;
  position: string;
  positions: string[];
  keyExpires?: number;   // when the API key used to sign in runs out (unix seconds; 0 = not signed in with a key)
  dev?: boolean;         // development mode is on for this sign-in (unlocked with the admin password)
  preview?: boolean;     // this controller may use the new map screen while it is a preview (the server's list)
  connectPending?: boolean;   // signed in with VATSIM on this browser and waiting for a live VATSIM connection on a position
};

export const emptySession: Session = { editing: false, password: false, vatsim: false, loggedIn: false, name: "", cid: "", position: "", positions: [] };
export const session = writable<Session>(emptySession);
/** True after the controller pressed Sign out: the saved key must not sign them straight back in while they are still connected to VATSIM. */
export const heldOut = writable<boolean>(false);

export function canEdit(s: Session): boolean {
  return s.loggedIn && s.position !== "" && s.position !== "ADMIN";   // ADMIN = the read-only admin view
}

async function post(path: string, body: any): Promise<{ ok: boolean; data: any }> {
  try {
    const r = await fetch(apiBase + path, { method: "POST", headers: app.inApp() ? { "Content-Type": "application/json", "X-Vnaaats-App": "1" } : { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "same-origin" });   // the header tells the server this is FDD for Windows
    return { ok: r.ok, data: await r.json().catch(() => ({})) };
  } catch (e) {
    return { ok: false, data: { error: "cannot reach the server" } };
  }
}

export async function refreshSession(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/auth/status", { credentials: "same-origin" });
    if (r.ok) session.set(await r.json());
  } catch (e) { /* offline: keep what we have */ }
}

// Returns an error message, or "" on success
export async function loginPassword(name: string, password: string): Promise<string> {
  const r = await post("/auth/password", { name, password });
  if (r.ok) { heldOut.set(false); session.set(r.data); return ""; }
  return r.data.error ?? "login failed";
}

// ---- key sign-in: the key from vnaaats.com/get-key (or the Gander Oceanic website) identifies you; the display opens once you are
// connected to VATSIM on an oceanic position. The key is kept in this browser / app only.
export function getKey(): string { try { return localStorage.getItem("vnaaats.key") ?? ""; } catch (e) { return ""; } }
export function rememberKey(key: string): void { try { if (key) localStorage.setItem("vnaaats.key", key.trim()); else localStorage.removeItem("vnaaats.key"); } catch (e) { /* not kept */ } }

export type KeyResult = { state: "in" | "waiting" | "error"; msg: string; cid?: string };
export async function loginKey(key: string): Promise<KeyResult> {
  const r = await post("/auth/key-login", { key });
  if (r.ok && r.data.waiting) return { state: "waiting", msg: "", cid: r.data.cid };
  if (r.ok) { session.set(r.data); return { state: "in", msg: "" }; }
  return { state: "error", msg: r.data.error ?? "sign-in failed" };
}

// ---- sign in with VATSIM: the VATSIM login proves who you are and the server checks you are an oceanic controller; then the
// display opens by itself once you are connected to VATSIM on an oceanic position.
export async function loginConnect(): Promise<KeyResult> {
  const r = await post("/auth/connect-login", {});
  if (r.ok && r.data.waiting) return { state: "waiting", msg: "", cid: r.data.cid };
  if (r.ok) { session.set(r.data); return { state: "in", msg: "" }; }
  return { state: "error", msg: r.data.error ?? "sign-in failed" };
}
/** FDD for Windows only, after the VATSIM sign-in: the plugin needs its own access in vnaaats.cfg. The app asks the server for it and saves it, so nobody sees or pastes anything.
 *  Done only when it is missing, not working, or about to run out. Returns an error message, or "" when all is well. */
let provisioning: boolean = false;
export async function provisionAccess(): Promise<string> {
  if (!app.inApp() || provisioning) return "";
  provisioning = true;
  try {
    const st = await app.status();
    const days = app.keyDaysLeft(st.key_expires);
    if (st.cfg_has_key && st.key_status === "ok" && (days === null || days >= 14)) return "";
    const r = await post("/auth/plugin-key", {});
    if (!r.ok) return r.data.error ?? "could not set up access";
    await app.saveKey(r.data.key);
    return "";
  } catch (e) {
    return "could not set up access";
  } finally {
    provisioning = false;
  }
}
export async function connectForget(): Promise<void> {
  const r = await post("/auth/connect-forget", {});
  if (r.ok) session.set(r.data); else session.update((s) => ({ ...s, connectPending: false }));
}

// Development mode: opens the preview screens for this sign-in. Needs the admin password. Returns an error message or "".
export const devOpen = writable<boolean>(false);
export async function devUnlock(password: string): Promise<string> {
  const r = await post("/dev/unlock", { password });
  if (r.ok) { session.set(r.data); return ""; }
  return r.data.error ?? "could not switch it on";
}
export async function devLock(): Promise<void> {
  const r = await post("/dev/lock", {});
  if (r.ok) session.set(r.data);
}

export async function choosePosition(position: string): Promise<string> {
  const r = await post("/auth/position", { position });
  if (r.ok) { session.set(r.data); if (position === "") dataHandler.clearData(); else dataHandler.populateAllAircraft(); return ""; }
  return r.data.error ?? "could not set the position";
}

export async function logout(): Promise<void> {
  heldOut.set(true);
  await post("/auth/logout", {});
  dataHandler.clearData();                          // nothing stays on the screen once you sign out
  await refreshSession();
}

export function vatsimLogin(): void {
  window.location.href = apiBase + "/auth/login";
}

// changes: any of level, mach, track, selcal. Returns an error message, or "" on success.
// Concorde position report: est / act are four digits ("" clears). Returns an error message or "".
export async function setPositionReport(callsign: string, pos: string, act: string, est: string): Promise<string> {
  const r = await post("/SetPositionReport", { callsign, pos, act, est });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not save";
  }
  await dataHandler.populateAllAircraft();
  dataHandler.reselect(callsign);
  return "";
}

export async function editPosReport(callsign: string, fix: string, est: string, act: string): Promise<string> {
  const r = await post("/EditPosReport", { callsign, fix, est, act });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not save";
  }
  await dataHandler.populateAllAircraft();
  dataHandler.reselect(callsign);
  return "";
}

// Set how a pilot communicates: "text" (/T/), "receive" (/R/), "voice", or "" to go back to what the flight plan says. Returns an error message or "".
export async function setVoiceMode(callsign: string, mode: string): Promise<string> {
  const r = await post("/SetVoiceMode", { callsign, mode });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not change it";
  }
  await dataHandler.populateAllAircraft();
  dataHandler.reselect(callsign);
  return "";
}

// Switch voice position reports on or off for one flight (Concorde always has them). Returns an error message or "".
export async function setVoiceReports(callsign: string, on: boolean): Promise<string> {
  const r = await post("/SetVoiceReports", { callsign, on });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not change it";
  }
  await dataHandler.populateAllAircraft();
  dataHandler.reselect(callsign);
  return "";
}

export async function editFlight(callsign: string, changes: Record<string, string | number>): Promise<string> {
  const r = await post("/EditFlight", Object.assign({ callsign }, changes));
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "edit failed";
  }
  await dataHandler.populateAllAircraft();        // show it straight away
  dataHandler.reselect(callsign);
  return "";
}

// Add a flight by callsign (looked up on VATSIM). Returns an error message, or "" on success.
// If the filed route does not enter Gander or Shanwick the server first answers with a warning (needsConfirm) and nothing is added;
// call again with force=true to add it anyway. The warning is returned as "WARN:" and the text.
export async function addFlight(callsign: string, force: boolean = false): Promise<string> {
  const r = await post("/AddFlight", { callsign, force });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not add the flight";
  }
  if (r.data.needsConfirm) return "WARN:" + (r.data.warning ?? "This flight's route may not be for this airspace.");
  await dataHandler.populateAllAircraft();
  dataHandler.reselect(callsign.toUpperCase());
  return "";
}

// Hide a strip from the display. Returns an error message, or "" on success.
export async function removeFlight(callsign: string): Promise<string> {
  const r = await post("/RemoveFlight", { callsign });
  if (!r.ok) {
    if (r.data.error && /log in/.test(r.data.error)) await refreshSession();
    return r.data.error ?? "could not remove the flight";
  }
  await dataHandler.populateAllAircraft();
  return "";
}

// ---- automatic RCL REQ reminder (switch on the server, shown in the controls bar)
export type RclAuto = {
  contactAtEntry?: boolean;
  on: boolean; sender: string; inflight: number; error: string;
  voice?: { callsign: string; minutes: number | null }[];   // under 30 minutes from entry with no request: the warning, until a controller acknowledges it
  nextCheckSeconds?: number | null;       // until the next 10-minute check
  startingInSeconds?: number | null;      // set in the last 10 seconds before reminders start typing (only when something will be sent)
  startingCount?: number;                 // how many messages that batch holds
  startingSeconds?: number;               // about how long EuroScope will be busy typing them
  contactLeft?: number;                   // Contact Me messages still to be typed
  sending: number;                        // collected and not yet typed
  batch: { total: number; done: number; failed: string[] };
  startup?: { ask: boolean; rcl?: string[]; contact?: string[]; seconds?: number; previews?: Record<string, string> };   // the first-round box: what will be sent and roughly how long it takes
  paused?: boolean;                       // postponed by the controller
  pausedSeconds?: number | null;          // until it starts again (null = until Run now is pressed)
  radioBusy?: boolean;                    // the sender's TrackAudio shows someone talking: typing waits
  typing?: { state: number; done: number; total: number; seconds: number; me: string } | null;   // the plugin's typing run: state 1 = waiting for the controller to stop using the mouse and keyboard, 2 = typing
  history?: { ts: number; callsign: string; kind: string; detail: string }[];   // newest first
};
export const rclAuto = writable<RclAuto>({ on: false, sender: "", inflight: 0, error: "", sending: 0, batch: { total: 0, done: 0, failed: [] }, history: [], voice: [] });
export const rclPanelOpen = writable<boolean>(false);

// Closing a position with no relief: Close position > 10 second countdown > CPDLC messages and UNICOM, then the all-stations text on the frequency
export type ClosePos = { state: string; startingInSeconds?: number; total?: number; sent?: number; failed?: string[]; typing?: string };
export const closePos = writable<ClosePos>({ state: "idle" });
export const closeAsk = writable<boolean>(false);
export async function refreshClose(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/close", { credentials: "same-origin" });
    if (r.ok) closePos.set(await r.json());
  } catch (e) { /* keep the last answer */ }
}
export async function closeAction(action: "start" | "postpone" | "cancel"): Promise<string> {
  const r = await post("/close", { action });
  if (r.ok) { closePos.set(r.data); return ""; }
  return r.data.error ?? "could not do that";
}

// Auto contact me: asked once, after the first connection to CPDLC
export type ContactAllAircraft = { callsign: string; fromEntryNm: number | null; toExitNm: number | null; toNsNm: number; ns: string };
export type ContactAllAsk = { ask: boolean; count?: number; callsigns?: string[]; aircraft?: ContactAllAircraft[] };
export const contactAll = writable<ContactAllAsk>({ ask: false });
export async function refreshContactAll(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/contactall", { credentials: "same-origin" });
    if (r.ok) contactAll.set(await r.json());
  } catch (e) { /* keep the last answer */ }
}
export async function contactAllAnswer(send: boolean, callsigns: string[] = []): Promise<string> {
  const r = await post("/contactall", { action: send ? "send" : "skip", callsigns });
  contactAll.set({ ask: false });
  if (r.ok) return send ? "Contact Me queued for " + (r.data.sent ?? 0) + " aircraft. Your EuroScope sends them one after another. Wait about 2 minutes before checking anyone in: pilots may call while it is still sending." : "";
  return r.data.error ?? "could not do that";
}

export async function refreshRclAuto(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/rcl/auto", { credentials: "same-origin" });
    if (r.ok) { const d = await r.json(); rclAuto.update((old) => ({ ...old, ...d })); }
  } catch (e) { /* keep the last answer */ }
}

// Stop typing the reminders that are queued
export async function rclAnswer(action: "stop" | "postpone"): Promise<string> {
  const r = await post("/rcl/auto", { action });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? (action === "postpone" ? "could not postpone it" : "could not stop it");
}

// Postpone Auto RCL (minutes, or null = until Run now), end that, or run the check now
export async function rclControl(action: "pause" | "resume" | "run", minutes: number | null = null): Promise<string> {
  const r = await post("/rcl/auto", action === "pause" ? { action, minutes } : { action });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? "could not do that";
}
// The first-round box: go ahead (true) or ask again in 5 minutes (false)
export async function rclStartup(go: boolean): Promise<string> {
  const r = await post("/rcl/auto", { action: go ? "startup_yes" : "startup_later" });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? "could not do that";
}
// Tell the server whether TrackAudio shows someone talking on this controller's radio (it holds the typing meanwhile)
export async function rclRadio(busy: boolean): Promise<void> {
  try { await post("/rcl/auto", { action: "voice", busy }); } catch (e) { /* the server stops waiting by itself after a few seconds */ }
}

// Acknowledge the "under 30 minutes, no RCL" warning for one flight (clears it for every controller)
export async function rclAck(callsign: string | null): Promise<string> {
  const r = await post("/rcl/auto", callsign ? { action: "ack", callsign } : { action: "ackall" });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? "could not acknowledge";
}

export async function setContactAtEntry(on: boolean): Promise<string> {
  const r = await post("/rcl/auto", { action: "contact_entry", on });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? "could not change the setting";
}

export async function setRclAuto(on: boolean): Promise<string> {
  const r = await post("/rcl/auto", { on });
  if (r.ok) { rclAuto.update((old) => ({ ...old, ...r.data })); return ""; }
  return r.data.error ?? "could not change the setting";
}


// The "no RCL" warning waits 5 minutes after a controller signs in on a position, so the flights that were already close when they
// arrived (everything is "new" at that moment) do not flash straight away. The time is kept for the browser tab, so a reload keeps it.
export const rclWarnLive = writable<boolean>(false);
const RCL_WARN_DELAY_MS = 5 * 60 * 1000;
function warnSince(pos: string): number {
  const key = "vnaaats.warnSince." + pos;
  try {
    const old = Number(sessionStorage.getItem(key));
    if (old > 0) return old;
    const now = Date.now();
    sessionStorage.setItem(key, String(now));
    return now;
  } catch { return warnMemory[pos] ?? (warnMemory[pos] = Date.now()); }
}
const warnMemory: Record<string, number> = {};
if (typeof window !== "undefined") {
  const tick = () => {
    const pos = (get(session).position ?? "").toUpperCase();
    if (pos === "" || pos === "OBSERVER") { rclWarnLive.set(false); return; }
    rclWarnLive.set(Date.now() - warnSince(pos) >= RCL_WARN_DELAY_MS);
  };
  setInterval(tick, 5000);
  tick();
}
