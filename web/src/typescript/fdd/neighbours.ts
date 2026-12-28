/*
 *  Neighbouring controllers: which of them are online (from our server's copy of the VATSIM feed, every 30 s), when one has just arrived,
 *  and which of them VACS can ring. Only counts are shown to the person; nothing here is sent anywhere.
 */
import { writable, get } from "svelte/store";
import { loadControllers } from "./acmenu";
import type { Controller } from "./acmenu";
import { vacs, dial } from "./vacs";
import type { Online } from "./vacs";
import { chime } from "./handoff";

export type Nb = { id: string; label: string; name: string; prefixes: string[]; strong: boolean; skip?: RegExp };
// The positions oceanic hands over to or takes over from (callsign starts as in server/handoff.py). The three "strong" ones stand out when online.
export const NEIGHBOURS: Nb[] = [
  { id: "NAT", label: "NAT", name: "NAT (Gander and Shanwick combined)", prefixes: ["NAT_"], strong: false },
  { id: "CZQO", label: "CZQO", name: "Gander Oceanic", prefixes: ["CZQO"], strong: false },
  { id: "EGGX", label: "EGGX", name: "Shanwick", prefixes: ["EGGX"], strong: false },
  { id: "KZWY", label: "NY", name: "New York", prefixes: ["KZWY", "NY_"], strong: true },
  { id: "LPPO", label: "LPPO", name: "Santa Maria", prefixes: ["LPPO"], strong: true },
  { id: "BIRD", label: "BIRD", name: "Reykjavik", prefixes: ["BIRD"], strong: true },
  { id: "EGPX", label: "SCO", name: "Scottish", prefixes: ["EGPX", "SCO_"], strong: false },
  { id: "EISN", label: "EISN", name: "Shannon", prefixes: ["EISN"], strong: false, skip: /^EISN_L_/ },   // EISN_L is low level only: it does not work NOTA or SOTA
  { id: "CZQX", label: "CZQX", name: "Gander Domestic", prefixes: ["CZQX"], strong: false },
  { id: "CZQM", label: "CZQM", name: "Moncton", prefixes: ["CZQM"], strong: false },
  { id: "CZUL", label: "MTL", name: "Montreal", prefixes: ["CZUL", "MTL_"], strong: false },
  { id: "LFRR", label: "LFRR", name: "Brest", prefixes: ["LFRR", "LFXX"], strong: false },
  { id: "CZEG", label: "CZEG", name: "Edmonton", prefixes: ["CZEG"], strong: false },
  { id: "BGGL", label: "BGGL", name: "Nuuk", prefixes: ["BGGL"], strong: false },
];

export function belongs(nb: Nb, callsign: string): boolean {
  const cs = (callsign || "").toUpperCase();
  return !!cs && nb.prefixes.some((p) => cs.startsWith(p)) && !(nb.skip && nb.skip.test(cs)) && /_(CTR|FSS)$/.test(cs);
}

export type NbState = { nb: Nb; online: Controller[]; arrived: boolean; left: boolean };
export const neighbours = writable<NbState[]>(NEIGHBOURS.map((nb) => ({ nb, online: [], arrived: false, left: false })));
/** The last change (someone came online or went offline), for the alert line in the map's top bar. */
export const neighbourNews = writable<{ id: string; label: string; kind: "on" | "off"; at: number } | null>(null);

let timer: ReturnType<typeof setInterval> | null = null;
let known: Set<string> | null = null;                    // who was online at the last look (null until the first look: nobody "arrives" at start-up)
const arrivedAt = new Map<string, number>();
const leftAt = new Map<string, number>();
const ARRIVED_MS = 12000;   // how long a chip keeps flashing after a change
/** Which map boundary groups (ids in sit-map.json) a neighbour covers. The combined NAT position covers both oceanic areas. */
export function firsFor(id: string): string[] { return id === "NAT" ? ["CZQO", "EGGX"] : [id]; }

async function look(): Promise<void> {
  const list = await loadControllers();
  const now = Date.now();
  const online = new Set<string>();
  const ids: string[] = [];
  for (const nb of NEIGHBOURS) if (list.some((c) => belongs(nb, c.callsign))) { online.add(nb.id); ids.push(nb.id); }
  if (known) {
    let fresh = false;
    for (const id of online) if (!known.has(id)) { arrivedAt.set(id, now); leftAt.delete(id); fresh = true; neighbourNews.set({ id, label: NEIGHBOURS.find((n) => n.id === id)!.label, kind: "on", at: now }); }
    for (const id of known) if (!online.has(id)) { leftAt.set(id, now); arrivedAt.delete(id); fresh = true; neighbourNews.set({ id, label: NEIGHBOURS.find((n) => n.id === id)!.label, kind: "off", at: now }); }
    if (fresh) chime();
  }
  known = online;
  neighbours.set(NEIGHBOURS.map((nb) => ({ nb, online: list.filter((c) => belongs(nb, c.callsign)), arrived: now - (arrivedAt.get(nb.id) ?? 0) < ARRIVED_MS, left: now - (leftAt.get(nb.id) ?? 0) < ARRIVED_MS })));
}

export function startNeighbours(): void { if (timer) return; void look(); timer = setInterval(() => void look(), 30000); }
export function stopNeighbours(): void { if (timer) clearInterval(timer); timer = null; known = null; }

/** The VACS client for this online controller (VACS lists people by their callsign), or null when VACS cannot reach them. */
export function vacsClient(c: Controller, online: Online[]): Online | null {
  const cs = c.callsign.toUpperCase();
  return online.find((o) => o.callsign.toUpperCase() === cs || o.position.toUpperCase() === cs) ?? null;
}

/** Click on an online bubble: ring the first of its controllers that is on VACS. Returns a message when it cannot. */
export function callNeighbour(st: NbState): string {
  const v = get(vacs);
  if (!v.enabled || v.link !== "up") return "VACS is not connected.";
  for (const c of st.online) {
    const cl = vacsClient(c, v.online);
    if (cl) { dial(cl.cid); return ""; }
  }
  return st.online.length ? "They are online but not on VACS." : "";
}

/** True while VACS is ringing with this neighbour. */
export function ringingFrom(nb: Nb, r: { from: string; callsign: string } | null): boolean {
  return !!r && (belongs(nb, r.callsign) || belongs(nb, r.from) || nb.prefixes.some((p) => (r.callsign || r.from || "").toUpperCase().startsWith(p)));
}
