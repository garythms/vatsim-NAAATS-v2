/*
 *  Which radar client this controller uses with the FDD for Windows: EuroScope or vatSys.
 *  Chosen on the first screen of the app, remembered on this computer. vatSys is not open to everyone yet (see client_chooser.svelte).
 */
import { writable } from "svelte/store";

export type FddClient = "" | "euroscope" | "vatsys";
const KEY = "vnaaats.client";

function load(): FddClient {
  try { const v = localStorage.getItem(KEY); return v === "euroscope" || v === "vatsys" ? v : ""; } catch (e) { return ""; }
}

export const fddClient = writable<FddClient>(load());

export function setFddClient(c: FddClient): void {
  fddClient.set(c);
  try { if (c) localStorage.setItem(KEY, c); else localStorage.removeItem(KEY); } catch (e) { /* not kept */ }
}

// The chooser tells the screens after it (the systems check) when it has finished
let clientResolve: () => void = () => {};
export const clientDone: Promise<void> = new Promise<void>((r) => { clientResolve = r; });
export function finishClient(): void { clientResolve(); }
