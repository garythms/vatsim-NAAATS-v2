/*
 *  The aircraft that is talking (or talked last) on the controller's frequencies, from TrackAudio: open its strip and flight plan.
 *  Used by the Last RX list and by the F3 key.
 */
import { get } from "svelte/store";
import { ta, lastRx, isAtc } from "./trackaudio";
import { showFlightPlan } from "./selectac";
import { highlightAircraft } from "./esselect";

/** Select the aircraft, outline its strip and scroll the list to it. Returns "" when done, or a message saying why not. */
export function openStripOf(who: string): string {
  if (!who || who === "You") return "";
  const onList = showFlightPlan(who);
  if (onList) highlightAircraft(who);
  return onList ? "" : who + " is not on the flight list, so there is no strip to show.";
}

/** The pilot talking now, else the pilot heard most recently (never a controller, never you). "" when nobody has been heard. */
export function talkerNow(): string {
  const s = get(ta);
  if (s.rx && !isAtc(s.rx.who)) return s.rx.who;
  return lastRx(s)?.who ?? "";
}

/** F3: open the strip of whoever is talking, or talked last. Returns "" when done, or a message to show. */
export function openTalker(): string {
  const who = talkerNow();
  if (!who) return get(ta).link === "up" ? "Nobody has been heard yet." : "TrackAudio is not connected here, so there is nobody to show.";
  return openStripOf(who);
}
