<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { neighbours, startNeighbours, stopNeighbours, callNeighbour, vacsClient, ringingFrom } from "../../typescript/fdd/neighbours";
  import type { NbState } from "../../typescript/fdd/neighbours";
  import { vacs } from "../../typescript/fdd/vacs";

  let blink: boolean = true;
  let t: ReturnType<typeof setInterval> | null = null;
  let msg: string = "";
  let msgTimer: ReturnType<typeof setTimeout> | null = null;
  onMount(() => { startNeighbours(); t = setInterval(() => (blink = !blink), 500); });
  onDestroy(() => { stopNeighbours(); if (t) clearInterval(t); if (msgTimer) clearTimeout(msgTimer); });

  // online first, then offline, each in the usual order
  $: shown = [...$neighbours.filter((s) => s.online.length), ...$neighbours.filter((s) => !s.online.length)];
  $: onlineCount = $neighbours.filter((s) => s.online.length).length;
  const ringing = (s: NbState, r: any): boolean => ringingFrom(s.nb, r);
  $: callable = (s: NbState): boolean => $vacs.enabled && $vacs.link === "up" && s.online.some((c) => !!vacsClient(c, $vacs.online));

  function tip(s: NbState): string {
    if (!s.online.length) return s.nb.name + ": nobody online";
    const who = s.online.map((c) => c.callsign + " " + (c.frequency || "")).join("\n");
    return s.nb.name + " online\n" + who + (callable(s) ? "\nClick to call on VACS" : $vacs.enabled && $vacs.link === "up" ? "\nNot on VACS" : "");
  }
  function click(s: NbState): void {
    if (!s.online.length) return;
    msg = callNeighbour(s) || "";
    if (msgTimer) clearTimeout(msgTimer);
    if (msg) msgTimer = setTimeout(() => (msg = ""), 5000);
  }
</script>

<div class="flex flex-row items-center gap-1 px-1 py-0.5 border-b border-blue-10 select-none" role="group" aria-label="Neighbouring controllers">
  <span class="text-sm whitespace-nowrap" title="Neighbouring controllers online now. Online ones come first. Click an online one to ring it on VACS.">Neighbours {onlineCount}</span>
  <div class="flex flex-row gap-1 overflow-x-auto whitespace-nowrap flex-1" style="scrollbar-width: thin;">
    {#each shown as s (s.nb.id)}
      <button class="text-sm px-2 rounded-full border shrink-0 {s.online.length ? 'cursor-pointer' : 'cursor-default'}"
        style="{ringing(s, $vacs.ringing) ? (blink ? 'background:#f2c94c;color:#2d1b00;border-color:#f2c94c;' : 'background:#7a6420;color:#fff;border-color:#f2c94c;')
          : s.online.length ? 'background:#2f9e5b;color:#fff;border-color:' + (s.nb.strong ? '#d6ffe6;border-width:2px;' : '#2f9e5b;') + (s.arrived && blink ? 'box-shadow:0 0 0 2px #d6ffe6;' : '')
          : 'background:#3a3f48;color:#8b94a3;border-color:#4a505b;'}"
        title={tip(s)} on:click={() => click(s)} aria-label="{s.nb.name} {ringing(s, $vacs.ringing) ? 'calling you' : s.online.length ? 'online' + (callable(s) ? ', click to call' : '') : 'offline'}">
        {s.nb.label}{#if s.online.length > 1}<span class="opacity-80"> {s.online.length}</span>{/if}{#if callable(s)} <span aria-hidden="true">&#9742;</span>{/if}
      </button>
    {/each}
  </div>
  {#if msg}<span class="text-sm text-yellow-300 whitespace-nowrap" role="status">{msg}</span>{/if}
</div>
