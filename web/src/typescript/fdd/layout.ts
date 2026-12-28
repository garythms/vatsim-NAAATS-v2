/*
 *  Which screen layout this person uses: the traditional list or the new layout.
 *  Chosen when the FDD opens, remembered on this computer, and changeable from the list header.
 *  PREVIEW: the choice is only offered when the FDD was opened once with ?modern=1 on the address
 *  (?modern=0 switches it off again). Everyone else keeps the traditional layout and sees no change.
 *  To offer it to everybody, set PREVIEW_ONLY to false.
 */
import { writable } from "svelte/store";

export const NEW_LAYOUT_NAME: string = "New layout";       // the name shown on screen: change it here
const PREVIEW_ONLY: boolean = true;

function previewOn(): boolean {
  try {
    const q = new URLSearchParams(location.search).get("modern");
    if (q === "1") localStorage.setItem("vnaaats.modern", "1");
    else if (q === "0") { localStorage.removeItem("vnaaats.modern"); localStorage.removeItem("vnaaats.layout"); }
    return localStorage.getItem("vnaaats.modern") === "1";
  } catch (e) { return false; }
}

export const layoutOffered: boolean = !PREVIEW_ONLY || previewOn();

function load(): string {
  if (!layoutOffered) return "CLASSIC";
  try { const v = localStorage.getItem("vnaaats.layout"); return v === "NEW" || v === "CLASSIC" ? v : ""; } catch (e) { return ""; }
}

// "" = not chosen yet (the chooser is shown), "CLASSIC" or "NEW"
export const layout = writable<string>(load());

export function chooseLayout(v: string): void {
  layout.set(v);
  try { localStorage.setItem("vnaaats.layout", v); } catch (e) { /* storage blocked: it lasts until the page is reloaded */ }
}

/** Development mode (unlocked with the admin password) offers the new layout without the ?modern=1 address, for this sign-in only. */
export function syncDev(on: boolean): void {
  if (layoutOffered) return;                                   // the preview address is already on: nothing to do
  if (!on) { layout.set("CLASSIC"); return; }
  try { const v = localStorage.getItem("vnaaats.layout"); layout.set(v === "NEW" || v === "CLASSIC" ? v : ""); } catch (e) { layout.set(""); }
}

// True while the map-first screen is showing (admin view only for now): the header above the list is squeezed into a slim bar so the map gets the room.
export const mapFirst = writable<boolean>(false);
export const serverVersion = writable<string>("");   // filled in by the page layout from /health, shown in the slim header
