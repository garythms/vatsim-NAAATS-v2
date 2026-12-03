/*
 *  Instructor session, student side.
 *  The student types the instructor's join code (Position > Instructor session). From then on this FDD sends a recording of its own screen to
 *  the server, and the instructor watches it live. The instructor can point at things (a dot that follows their mouse and a highlight ring) and
 *  send a short note. All of that is drawn on top of this screen; the instructor cannot click, type or hand anything over for the student.
 *  A bar at the top always says who is watching, with a Stop button. Closing or reloading the FDD stops the sharing (a reload picks it up again
 *  while the code is still valid).
 */
import { get, writable } from "svelte/store";
import { api, loadRrweb, sleep } from "../coach_lib";

export type Ping = { x: number; y: number; at: number };
export type CoachState = {
  active: boolean;
  instructor: string;
  watching: boolean;          // the instructor's page is open right now
  note: string;               // the latest note from the instructor ("" = none showing)
  ended: string;              // why it stopped, for the student to read
  expires: number;
};
const idle: CoachState = { active: false, instructor: "", watching: false, note: "", ended: "", expires: 0 };

export const coachState = writable<CoachState>({ ...idle });
export const coachOpen = writable<boolean>(false);            // the join window
export const coachOn = writable<boolean>(false);              // the server has instructor sessions switched on
export const coachPrefill = writable<string>("");             // a code from ?join=CODE in the address

// what the overlay canvas draws; the overlay reads these every frame, so pointer moves cost nothing in the page itself
export const overlay: { ptr: { x: number; y: number; at: number } | null; pings: Ping[] } = { ptr: null, pings: [] };

const KEY = "fdd.coachCode";
let sid = "";
let code = "";
let stopRec: (() => void) | null = null;
let rr: any = null;
let queue: any[] = [];
let abort: AbortController | null = null;
let flushing = false;
let gen = 0;                               // bumps on every start/stop so a late reply from an old session is ignored
let timer: ReturnType<typeof setInterval> | null = null;

export async function refreshEnabled(): Promise<void> {
  const r = await api("GET", "/coach/status");
  coachOn.set(r.status === 200 && r.data.enabled === true);
}

function saved(): string { try { return sessionStorage.getItem(KEY) ?? ""; } catch (e) { return ""; } }
function save(c: string): void { try { if (c) sessionStorage.setItem(KEY, c); else sessionStorage.removeItem(KEY); } catch (e) { /* not kept */ } }

/** Returns an error message, or "" when joined. */
export async function join(rawCode: string): Promise<string> {
  const c = rawCode.trim().toUpperCase().replace(/[\s-]/g, "");
  if (c.length < 4) return "type the code the instructor gave you";
  const r = await api("POST", "/coach/join", { code: c });
  if (r.status !== 200) return r.data.error ?? "could not join";
  try { rr = await loadRrweb(); } catch (e) { return (e as Error).message; }
  stopLocal();
  sid = r.data.id;
  code = c;
  save(c);
  const my = ++gen;
  coachState.set({ ...idle, active: true, instructor: r.data.instructor, expires: r.data.expires });
  startRecording(my);
  void commandLoop(my);
  timer = setInterval(() => { void flush(my); }, 600);
  return "";
}

/** The student stops sharing. */
export async function leave(): Promise<void> {
  const was = sid;
  stopLocal();
  save("");
  coachState.set({ ...idle, ended: was ? "You stopped sharing your screen." : "" });
  if (was) await api("POST", "/coach/leave", { id: was });
}

/** After a reload: go back into the session if the code is still good. */
export async function resume(): Promise<void> {
  const c = saved();
  if (!c || sid) return;
  const err = await join(c);
  if (err) save("");
}

function stopLocal(): void {
  gen++;
  if (stopRec) { try { stopRec(); } catch (e) { /* already stopped */ } stopRec = null; }
  if (abort) { abort.abort(); abort = null; }
  if (timer) { clearInterval(timer); timer = null; }
  queue = [];
  sid = "";
  code = "";
  overlay.ptr = null;
  overlay.pings = [];
}

function startRecording(my: number): void {
  stopRec = rr.record({
    emit: (ev: any) => { if (my === gen) queue.push(ev); },
    checkoutEveryNms: 30000,                       // a fresh full picture now and then, so a late watcher never needs old history
    maskInputOptions: { password: true },
    blockClass: "rr-block",
    sampling: { scroll: 150, input: "last" },
  }) ?? null;
}

async function flush(my: number): Promise<void> {
  if (flushing || my !== gen || queue.length === 0) return;
  flushing = true;
  try {
    while (queue.length && my === gen) {
      const batch: any[] = [];
      let bytes = 0;
      while (queue.length && batch.length < 1500 && (bytes < 1_200_000 || batch.length === 0)) {
        const e = queue.shift();
        batch.push(e);
        bytes += JSON.stringify(e).length;
      }
      const r = await api("POST", "/coach/push", { id: sid, events: batch });
      if (my !== gen) return;
      if (r.status === 200) {
        if (r.data.ended) { finished(r.data.ended); return; }
        if (r.data.snapshot) rr.record.takeFullSnapshot(true);
      } else if (r.status === 403 || r.status === 401) {
        finished("gone");
        return;
      } else if (r.status === 413) {
        // a single picture too big to send: carry on with what is small, the next full snapshot may be lighter
      } else if (r.status === 0) {
        queue.unshift(...batch);                   // the connection dropped: try the same batch again
        return;
      }
    }
  } finally { flushing = false; }
}

function finished(why: string): void {
  const instr = get(coachState).instructor;
  stopLocal();
  save("");
  coachState.set({ ...idle, ended: why === "expired" ? "The instructor session has finished (time limit)." : why === "instructor" ? (instr || "The instructor") + " ended the session." : "The instructor session is no longer running." });
}

async function commandLoop(my: number): Promise<void> {
  let since = 0;
  let watching = false;
  while (my === gen) {
    abort = new AbortController();
    // the server answers early when the instructor starts or stops watching (w = what we last knew), so the bar at the top is never stale
    const r = await api("GET", "/coach/cmds?id=" + encodeURIComponent(sid) + "&since=" + since + "&wait=20&w=" + (watching ? 1 : 0), undefined, "", abort.signal);
    if (my !== gen) return;
    if (r.status === 0) { await sleep(2000); continue; }
    if (r.status !== 200) { finished("gone"); return; }
    since = r.data.next ?? since;
    watching = !!r.data.watching;
    coachState.update((s) => ({ ...s, watching, instructor: r.data.instructor || s.instructor, expires: r.data.expires || s.expires }));
    for (const c of r.data.cmds ?? []) handle(c);
    if (r.data.ended) { finished(r.data.ended); return; }
  }
}

function handle(c: any): void {
  const now = performance.now();
  if (c.t === "ptr") overlay.ptr = { x: c.x, y: c.y, at: now };
  else if (c.t === "ping") overlay.pings.push({ x: c.x, y: c.y, at: now });
  else if (c.t === "clear") { overlay.pings = []; coachState.update((s) => ({ ...s, note: "" })); }
  else if (c.t === "note") coachState.update((s) => ({ ...s, note: String(c.text ?? "") }));
  else if (c.t === "snap" && rr) rr.record.takeFullSnapshot(true);
}
