<script lang="ts">
  // Neighbouring controllers for the map screen: the ones online as small chips, everyone in a pop-up, and a flashing note when one comes online or goes offline.
  // Same data as the traditional layout's row (our server's copy of the VATSIM feed, every 30 s). Clicking an online chip rings it on VACS.
  import { onMount, onDestroy } from "svelte";
  import { neighbours, neighbourNews, startNeighbours, stopNeighbours, callNeighbour, vacsClient } from "../../typescript/fdd/neighbours";
  import type { NbState } from "../../typescript/fdd/neighbours";
  import { vacs } from "../../typescript/fdd/vacs";

  const MAX_CHIPS = 5;
  let blink: boolean = true;
  let now: number = Date.now();
  let t: ReturnType<typeof setInterval> | null = null;
  let msg: string = "";
  let msgTimer: ReturnType<typeof setTimeout> | null = null;
  onMount(() => { startNeighbours(); t = setInterval(() => { blink = !blink; now = Date.now(); }, 500); });
  onDestroy(() => { stopNeighbours(); if (t) clearInterval(t); if (msgTimer) clearTimeout(msgTimer); });

  $: onlineList = $neighbours.filter((s) => s.online.length);
  $: chips = onlineList.slice(0, MAX_CHIPS);
  $: more = Math.max(0, onlineList.length - MAX_CHIPS);
  $: news = $neighbourNews && now - $neighbourNews.at < 30000 ? $neighbourNews : null;
  $: callable = (s: NbState): boolean => $vacs.enabled && $vacs.link === "up" && s.online.some((c) => !!vacsClient(c, $vacs.online));

  function who(s: NbState): string { return s.online.map((c) => c.callsign + (c.frequency ? " " + c.frequency : "")).join(", "); }
  function click(s: NbState): void {
    if (!s.online.length) return;
    msg = callNeighbour(s) || "";
    if (msgTimer) clearTimeout(msgTimer);
    if (msg) msgTimer = setTimeout(() => (msg = ""), 5000);
  }
</script>

<div class="nbm" role="group" aria-label="Neighbouring controllers">
  <span class="nbm-t">Neighbours {onlineList.length}</span>
  {#each chips as s (s.nb.id)}
    <button class="nbm-c {s.arrived && blink ? 'flash' : ''} {s.nb.strong ? 'strong' : ''}" title="{s.nb.name}: {who(s)}{callable(s) ? '. Click to call on VACS' : ''}" on:click={() => click(s)}>{s.nb.label}{#if callable(s)} &#9742;{/if}</button>
  {/each}
  {#if more}<span class="nbm-more">+{more}</span>{/if}
  {#if news}<span class="nbm-news {news.kind} {blink ? 'b' : ''}" role="status">{news.label} {news.kind === "on" ? "online" : "offline"}</span>{/if}
  {#if msg}<span class="nbm-msg" role="status">{msg}</span>{/if}
  <div class="nbm-pop">
    {#each $neighbours as s (s.nb.id)}
      <div class="nbm-r {s.online.length ? 'on' : 'off'}">
        <b>{s.nb.label}</b><span>{s.nb.name}</span><em>{s.online.length ? who(s) : s.left ? "just went offline" : "offline"}</em>
      </div>
    {/each}
  </div>
</div>

<style>
  .nbm { position: relative; display: inline-flex; align-items: center; gap: 4px; padding: 0 4px; font-size: 12px; }
  .nbm-t { color: #93A4B3; white-space: nowrap; }
  .nbm-c { border: 1px solid #2f9e5b !important; background: #2f9e5b !important; color: #fff !important; border-radius: 10px !important; padding: 0 7px !important; font-size: 11px !important; cursor: pointer; }
  .nbm-c.strong { border-color: #d6ffe6 !important; }
  .nbm-c.flash { box-shadow: 0 0 0 2px #d6ffe6; }
  .nbm-more { color: #93A4B3; }
  .nbm-news { padding: 0 8px; border-radius: 10px; font-weight: 600; white-space: nowrap; }
  .nbm-news.on { background: #1f6b40; color: #d6ffe6; }
  .nbm-news.off { background: #7a2a22; color: #ffd9d4; }
  .nbm-news.b { filter: brightness(1.45); }
  .nbm-msg { color: #ffe27a; white-space: nowrap; }
  .nbm-pop { display: none; position: absolute; left: 0; top: 100%; z-index: 30; min-width: 330px; padding: 6px 8px; background: #14263f; border: 2px solid #6f93c4; box-shadow: 0 8px 20px rgba(0, 0, 0, .55); flex-direction: column; gap: 2px; }
  .nbm:hover .nbm-pop { display: flex; }
  .nbm-r { display: grid; grid-template-columns: 46px 1fr auto; gap: 8px; align-items: baseline; font-size: 12px; }
  .nbm-r b { font-weight: 700; }
  .nbm-r span { color: #B7C4CF; }
  .nbm-r em { font-style: normal; font-size: 11px; }
  .nbm-r.on b, .nbm-r.on em { color: #7be3a1; }
  .nbm-r.off { color: #6f8294; }
  .nbm-r.off b, .nbm-r.off em { color: #6f8294; }
</style>
