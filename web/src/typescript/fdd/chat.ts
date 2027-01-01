/*
 *  Pilot chat on the FDD: what pilots send to the controller's vatSys (private messages and frequency text), what we have sent
 *  them (Auto RCL, Contact Me, replies), one conversation per callsign. The strip shows a badge and flashes while a pilot's
 *  message is unread; the chat panel opens the conversation, with quick replies and a box for your own wording.
 *  Sending goes out as a "chatmsg" command to the controller's plugin (vatSys sends it directly; EuroScope types .msg).
 *  Only the vatSys bridge can receive pilot messages: with EuroScope the history holds only what we sent.
 */
import { writable, get } from "svelte/store";
import * as dataHandler from "./data";
import { queueCommand, commandState, loadControllers } from "./acmenu";
import { session } from "./session";

const apiBase: string = (import.meta as any).env?.VITE_API_BASE ?? "";

export type ChatMsg = { callsign?: string; id: number; ts: number; dir: "IN" | "OUT"; kind: "PM" | "RADIO"; text: string; by: string; station: string; seen: boolean };
export type ChatStatus = { unread: Record<string, number>; unreadSince: Record<string, number>; newest: number; total: number; history: Record<string, number> };

export const chatStatus = writable<ChatStatus>({ unread: {}, unreadSince: {}, newest: 0, total: 0, history: {} });
export const chatOpen = writable<string>("");            // the callsign whose conversation is open ("" = closed)
export const chatMessages = writable<ChatMsg[]>([]);

let timer: ReturnType<typeof setInterval> | null = null;
let lastNewest: number | null = null;        // null until the first answer, so messages already waiting do not ping at page load

export function startChatPolling(): void {
  if (timer) return;
  void refresh();
  timer = setInterval(() => void refresh(), 4000);
}
export function stopChatPolling(): void { if (timer) clearInterval(timer); timer = null; }

export async function refresh(): Promise<void> {
  try {
    const r = await fetch(apiBase + "/chat/status", { credentials: "same-origin" });
    if (!r.ok) return;
    const s: ChatStatus = await r.json();
    if (lastNewest !== null && s.newest > lastNewest && dataHandler.soundOn) dataHandler.playPing();     // a pilot has written
    lastNewest = s.newest;
    chatStatus.set(s);
    const open = get(chatOpen);
    if (open) await load(open);
  } catch (e) { /* the next look will do */ }
}

export async function load(callsign: string): Promise<void> {
  try {
    const r = await fetch(apiBase + "/chat/messages?callsign=" + encodeURIComponent(callsign), { credentials: "same-origin" });
    if (r.ok && get(chatOpen) === callsign) {
      const m: ChatMsg[] = await r.json();
      chatMessages.set(m);
      if (callsign !== "FREQ" && m.some((x) => x.dir === "IN" && !x.seen)) await markSeen(callsign);
    }
  } catch (e) { /* ignore */ }
}

export async function markSeen(callsign: string): Promise<void> {
  try {
    await fetch(apiBase + "/chat/seen", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ callsign }), credentials: "same-origin" });
    chatStatus.update((s) => { const u = { ...s.unread }; const t = s.total - (u[callsign] ?? 0); delete u[callsign]; return { ...s, unread: u, total: Math.max(0, t) }; });
  } catch (e) { /* ignore */ }
}

/** The whole frequency: what you broadcast, and what pilots write on it. */
export const FREQ = "FREQ";

export function open(callsign: string): void {
  chatMessages.set([]);
  chatOpen.set(callsign);
  void load(callsign);
}
export function close(): void { chatOpen.set(""); chatMessages.set([]); }

/** The callsign of the pilot who has been waiting longest for an answer ("" if none): the header chip opens this one. */
export function oldestUnread(s: ChatStatus): string {
  let best = "", t = Infinity;
  for (const cs of Object.keys(s.unread)) { const since = s.unreadSince?.[cs] ?? 0; if (since < t) { t = since; best = cs; } }
  return best;
}

/** "Please contact me on 131.900" for this controller's position ("" when the frequency cannot be found). */
export async function contactMeText(): Promise<string> {
  const pos = (get(session).position ?? "").toUpperCase();
  const me = (await loadControllers()).find((c) => c.callsign.toUpperCase() === pos);
  const f = me?.frequency ?? "";
  return /^1[0-3]\d\.\d{1,3}$/.test(f) && f !== "199.998" ? "Please contact me on " + f : "";
}

export const QUICK: { label: string; text: string }[] = [
  { label: "Roger", text: "Roger." },
  { label: "Negative", text: "Negative." },
  { label: "Standby", text: "Standby." },
];

/** Send a message to the pilot. Returns "" when the controller's plugin carried it out, else why not. */
export async function send(callsign: string, text: string, via: "pm" | "radio" = "pm"): Promise<string> {
  const t = text.trim();
  if (!t) return "Type a message first.";
  const id = await queueCommand({ type: "chatmsg", callsign, text: t, via });
  if (typeof id === "string") return id;
  for (let i = 0; i < 12; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    const s = await commandState(id);
    if (s.state === "ok") { void load(callsign); void refresh(); return ""; }
    if (s.state === "failed") return s.msg || "The plugin could not send it.";
  }
  return "Your plugin did not answer. Is vatSys (with the vNAAATS bridge, 0.9 or newer) or EuroScope open and signed in on your position?";
}
