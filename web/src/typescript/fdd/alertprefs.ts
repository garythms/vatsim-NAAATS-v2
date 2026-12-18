/*
 *  Settings for three automatic features and their alert tones. Each has its own switch for the feature and one for its tone.
 *  Kept in this browser only (localStorage), like the volume sliders. The Auto RCL switch itself lives on the server (it is shared), so it is not here.
 *    Auto RCL tone   - the chime before Auto RCL starts typing
 *    Handoff         - the handoff pop-up cards (and with them the auto handoff); its tone is the existing "handoff sound"
 *    Overdue         - the "N overdue" count and flashing strips for flights overdue a position report, and a tone when a flight becomes overdue
 */
import { writable, get } from "svelte/store";
import * as dataHandler from "./data";
import * as sounds from "./sounds";

function flag(key: string): boolean { try { return localStorage.getItem(key) !== "off"; } catch (e) { return true; } }
function keep(key: string, on: boolean): void { try { localStorage.setItem(key, on ? "on" : "off"); } catch (e) { /* not saved */ } }

export const rclToneOn = writable<boolean>(flag("vnaaats.rclTone"));
export function setRclTone(on: boolean): void { rclToneOn.set(on); keep("vnaaats.rclTone", on); }

export const handoffOn = writable<boolean>(flag("vnaaats.handoffOn"));
export function setHandoffOn(on: boolean): void { handoffOn.set(on); keep("vnaaats.handoffOn", on); }

export const overdueOn = writable<boolean>(flag("vnaaats.overdueOn"));
export function setOverdueOn(on: boolean): void { overdueOn.set(on); keep("vnaaats.overdueOn", on); }
export const overdueToneOn = writable<boolean>(flag("vnaaats.overdueTone"));
export function setOverdueTone(on: boolean): void { overdueToneOn.set(on); keep("vnaaats.overdueTone", on); }

// Three short low beeps, unlike the other alert sounds. Made with the browser's audio, so there is no file.
let ctx: AudioContext | null = null;
export function playOverdueTone(test: boolean = false): void {
  if (!test && (!dataHandler.soundOn || !get(overdueToneOn) || !get(overdueOn))) return;
  const vol: number = sounds.gain("overdue");
  if (vol <= 0) return;
  try {
    const AC: any = (window as any).AudioContext || (window as any).webkitAudioContext;
    if (!AC) return;
    ctx = ctx ?? new AC();
    const c: AudioContext = ctx!;
    if (c.state === "suspended") void c.resume();
    if (c.state !== "running") return;
    const t0 = c.currentTime + 0.02;
    [0, 0.22, 0.44].forEach((d) => {
      const o = c.createOscillator(), g = c.createGain();
      o.type = "square"; o.frequency.value = 330; o.connect(g); g.connect(c.destination);
      g.gain.setValueAtTime(0, t0 + d); g.gain.linearRampToValueAtTime(0.12 * vol, t0 + d + 0.01); g.gain.linearRampToValueAtTime(0, t0 + d + 0.14);
      o.start(t0 + d); o.stop(t0 + d + 0.16);
    });
  } catch (e) { /* no audio */ }
}
