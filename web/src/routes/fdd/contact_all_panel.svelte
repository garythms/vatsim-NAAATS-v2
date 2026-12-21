<script lang="ts">
  import { fly } from "svelte/transition";
  import { onMount, onDestroy } from "svelte";
  import * as sess from "../../typescript/fdd/session";
  const { contactAll } = sess;

  let busy: boolean = false;
  let picked: Set<string> = new Set();
  let seen: boolean = false;
  $: if ($contactAll.ask && !seen) { picked = new Set($contactAll.callsigns ?? []); seen = true; }     // everything ticked to start with
  $: if (!$contactAll.ask) seen = false;
  function toggle(cs: string): void { picked.has(cs) ? picked.delete(cs) : picked.add(cs); picked = picked; }
  const nm = (v: number | null | undefined): string => (v === null || v === undefined ? "-" : v + " nm");
  let result: string = "";
  let tick: ReturnType<typeof setInterval>;
  onMount(() => {
    sess.refreshContactAll();
    tick = setInterval(() => { if (!$contactAll.ask) sess.refreshContactAll(); }, 5000);     // the offer appears when CPDLC has just been connected
  });
  onDestroy(() => clearInterval(tick));

  async function answer(send: boolean): Promise<void> {
    busy = true;
    result = await sess.contactAllAnswer(send, [...picked]);
    busy = false;
    if (result) setTimeout(() => (result = ""), 10000);
  }
</script>

<div class="fixed left-1/2 -translate-x-1/2 top-14 z-50 w-full max-w-lg flex flex-col gap-2 pointer-events-none font-web text-white">
  {#if $contactAll.ask}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-blue-10 shadow-lg" role="alertdialog" aria-label="Auto contact me">
      <div class="px-3 py-1 bg-blue-3 font-bold">Auto contact me</div>
      <div class="p-3 text-sm">
        <div class="text-base font-bold">Do you want to send a contact me message to all aircraft currently in your airspace?</div>
        <div class="mt-1">Tick the aircraft to send to. Aircraft already tracked by an oceanic controller, or within 60 nm of leaving, are left out. Your EuroScope sends them one after another and may come to the front for a moment, so please do not change windows. Pilots may start checking in while it is still sending, so wait about 2 minutes (until it has finished) before dealing with any of them. You are only asked this once.</div>
        <div class="mt-2 flex gap-2 items-center">
          <button class="px-2 py-0.5 border border-blue-6" on:click={() => (picked = new Set($contactAll.callsigns ?? []))}>Select all</button>
          <button class="px-2 py-0.5 border border-blue-6" on:click={() => (picked = new Set())}>Clear</button>
          <span class="ml-auto opacity-90">{picked.size} of {$contactAll.count} selected</span>
        </div>
        <div class="mt-1 max-h-72 overflow-y-auto border border-blue-6">
          <table class="w-full text-left">
            <thead class="sticky top-0 bg-blue-3"><tr><th class="px-2"></th><th class="px-1">Callsign</th><th class="px-1" title="Distance since it crossed the border it entered by">From entry</th><th class="px-1" title="Distance to the border it leaves by">To exit</th><th class="px-1" title="Distance to the nearest north or south boundary (approximate)">To N/S edge</th></tr></thead>
            <tbody>
              {#each $contactAll.aircraft ?? [] as a (a.callsign)}
                <tr class="border-t border-blue-6 cursor-pointer hover:bg-blue-3" on:click={() => toggle(a.callsign)}>
                  <td class="px-2"><input type="checkbox" checked={picked.has(a.callsign)} on:click|stopPropagation={() => toggle(a.callsign)} aria-label={"Send to " + a.callsign} /></td>
                  <td class="px-1 font-bold">{a.callsign}</td>
                  <td class="px-1">{nm(a.fromEntryNm)}</td>
                  <td class="px-1">{nm(a.toExitNm)}</td>
                  <td class="px-1">{a.toNsNm} nm {a.ns}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
        <div class="mt-2 flex gap-2">
          <button class="px-3 py-1 font-bold bg-blue-10 text-black disabled:opacity-50" disabled={busy || picked.size === 0} on:click={() => answer(true)}>Send Contact Me to {picked.size}</button>
          <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => answer(false)}>No, none</button>
        </div>
      </div>
    </div>
  {/if}
  {#if result}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-blue-10 shadow-lg p-3 text-sm text-green-300">{result}</div>
  {/if}
</div>
