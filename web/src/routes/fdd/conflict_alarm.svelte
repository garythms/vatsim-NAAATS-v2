<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { fly } from "svelte/transition";
  import { ms } from "../../typescript/fdd/motion";
  import * as ca from "../../typescript/fdd/conflict_alarm";
  import { highlightAircraft } from "../../typescript/fdd/esselect";

  export let preview: boolean = false;       // the example page feeds it by hand
  const { conflicts } = ca;
  $: open = $conflicts.filter((x) => !x.acked);
  $: worst = open.some((x) => x.tier === "C") ? "C" : "W";
  let flash = false;
  let fl: any = null;
  onMount(() => { if (!preview) ca.startConflictAlarm(); fl = setInterval(() => (flash = !flash), 500); });
  onDestroy(() => { if (!preview) ca.stopConflictAlarm(); if (fl) clearInterval(fl); });
</script>

{#if open.length > 0}
  <div class="fixed top-20 left-1/2 -translate-x-1/2 z-[60] w-[34rem] max-w-[95vw] text-white font-regular shadow-5xl select-none"
    style="border: 3px solid {worst === 'C' ? (flash ? '#ffffff' : '#c34343') : '#f0e74c'}; background: #0f1a2b; font-size: 0.85rem;"
    in:fly={{ y: -24, duration: ms(250) }} role="alertdialog" aria-label="Conflict alert">
    <div class="flex flex-row justify-between items-center px-3 py-1.5 font-bold" style="background: {worst === 'C' ? '#c34343' : '#f0e74c'}; color: {worst === 'C' ? '#ffffff' : '#000000'};">
      <span>{worst === "C" ? "CONFLICT ALERT" : "POTENTIAL CONFLICT ALERT"} {open.length > 1 ? "(" + open.length + ")" : ""}</span>
      {#if open.length > 1}
        <button class="px-2 border" style="border-color: currentColor;" on:click={() => ca.acknowledge("ALL")}>Ack all</button>
      {/if}
    </div>
    {#each open as x (x.key + x.tier)}
      <div class="px-3 py-2 border-b border-blue-4">
        <div class="flex flex-row items-center gap-2">
          <span class="font-bold px-1" style="background: {x.tier === 'C' ? '#c34343' : '#f0e74c'}; color: {x.tier === 'C' ? '#ffffff' : '#000000'};">{x.tier === "C" ? "CONFLICT ALERT" : "POTENTIAL"}</span>
          <button class="font-bold underline" title="Select this aircraft on the FDD" on:click={() => highlightAircraft(x.a)}>{x.a}</button>
          <span>and</span>
          <button class="font-bold underline" title="Select this aircraft on the FDD" on:click={() => highlightAircraft(x.b)}>{x.b}</button>
          <div class="flex-1"></div>
          <button class="px-3 py-0.5 font-bold border-2 border-blue-10 bg-blue-3 hover:bg-blue-4" on:click={() => ca.acknowledge(x.key)}>Ack Alert</button>
        </div>
        <div class="mt-1"><span class="opacity-70">Why:</span> {ca.whyText(x)}</div>
        <div><span class="opacity-70">Where:</span> {ca.whereText(x)}</div>
        <div class="opacity-70">{x.nowNm} NM apart now. EuroScope keeps the lines on the radar until the alert clears; select either aircraft there to see them.</div>
      </div>
    {/each}
  </div>
{/if}
