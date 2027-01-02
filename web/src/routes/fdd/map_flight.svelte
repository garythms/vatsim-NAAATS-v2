<script lang="ts">
  // The flight card on the map-first screen (admin view only for now): one line about the flight, then the same action buttons as the
  // aircraft menu, trimmed to Track / Transfer / Release Tag / SELCAL / CPDLC / Contact Me / RCL REQ. It replaces the Flight Plan and natTrak boxes.
  import { createEventDispatcher } from "svelte";
  import * as dataHandler from "../../typescript/fdd/data";
  import AcMenuCard from "./ac_menu_card.svelte";
  import MapReplies from "./map_replies.svelte";

  export let callsign: string = "";
  export let tickN: number = 0;
  const dispatch = createEventDispatcher();

  $: ac = (tickN, dataHandler.getAircraft(callsign));
  $: nt = (tickN, dataHandler.natTrakData.get((callsign ?? "").toUpperCase()));

  function hhmm(min: number): string {
    if (min == null || min < 0) return "--";
    return String(Math.floor(min / 60) % 24).padStart(2, "0") + String(Math.round(min) % 60).padStart(2, "0") + "z";
  }
  $: level = ac ? (ac.AssignedLevel > 0 ? ac.AssignedLevel : (nt && Number(nt.level) > 0 ? Number(nt.level) : 0)) : 0;
  $: mach = ac ? (ac.AssignedMach > 0 ? String(ac.AssignedMach).padStart(3, "0") : (nt && Number(nt.mach) > 0 ? String(Math.round(Number(nt.mach) < 10 ? Number(nt.mach) * 100 : Number(nt.mach))).padStart(3, "0") : "")) : "";
  $: trackedBy = ac && ac.TrackedBy && ac.TrackedBy !== "NATTRAK" ? ac.TrackedBy : "";
</script>

<div class="mfc">
  {#if ac}
    <div class="mfc-sum">
      <b>{ac.Callsign}</b>
      <span>{ac.Type}</span>
      <span>{ac.Departure} &rarr; {ac.Arrival}</span>
      <span class="mfc-m">{level ? "FL" + level : "FL --"} {mach ? "M." + mach : "M --"}</span>
      <span>Entry {ac.Entry || "--"} {hhmm(ac.EntryEta)}</span>
      <span>{ac.Track ? "NAT " + ac.Track : "Random route"}</span>
      <span>{trackedBy ? "Tracked by " + trackedBy : "Not tracked"}</span>
    </div>
    {#key callsign}
      <MapReplies {callsign} {tickN} />
      <AcMenuCard {callsign} compact={true} on:close={() => dispatch("close")} />
    {/key}
  {:else}
    <div class="mfc-sum"><b>{callsign}</b><span>is not on the FDD list (it is not coming into the oceanic area, or it is outside the time window).</span>
      <button class="mfc-x" on:click={() => dispatch("close")}>Close</button></div>
  {/if}
</div>

<style>
  .mfc { display: flex; flex-direction: column; font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; }
  .mfc-sum { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 12px; padding: 6px 10px; background: #0f2236; color: #e6edf3; font-size: 13px; border: 2px solid #2d4a6b; border-bottom: 0; }
  .mfc-sum b { font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; font-size: 16px; }
  .mfc-m { font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; }
  .mfc-x { margin-left: auto; border: 1px solid #5a7aa0; background: transparent; color: inherit; border-radius: 4px; padding: 0 10px; cursor: pointer; }
</style>
