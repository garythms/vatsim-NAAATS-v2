<script lang="ts">
  import { fly } from "svelte/transition";
  import { onMount, onDestroy } from "svelte";
  import * as sess from "../../typescript/fdd/session";
  const { contactAll } = sess;

  let busy: boolean = false;
  let result: string = "";
  let tick: ReturnType<typeof setInterval>;
  onMount(() => {
    sess.refreshContactAll();
    tick = setInterval(() => { if (!$contactAll.ask) sess.refreshContactAll(); }, 5000);     // the offer appears when CPDLC has just been connected
  });
  onDestroy(() => clearInterval(tick));

  async function answer(send: boolean): Promise<void> {
    busy = true;
    result = await sess.contactAllAnswer(send);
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
        <div class="mt-1">{$contactAll.count} aircraft: {($contactAll.callsigns ?? []).slice(0, 12).join(", ")}{($contactAll.callsigns ?? []).length > 12 ? " ..." : ""}. Aircraft already tracked by an oceanic controller are left out. Your EuroScope sends them one after another and may come to the front for a moment, so please do not change windows. You are only asked this once.</div>
        <div class="mt-2 flex gap-2">
          <button class="px-3 py-1 font-bold bg-blue-10 text-black disabled:opacity-50" disabled={busy} on:click={() => answer(true)}>Yes, send Contact Me</button>
          <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => answer(false)}>No</button>
        </div>
      </div>
    </div>
  {/if}
  {#if result}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-blue-10 shadow-lg p-3 text-sm text-green-300">{result}</div>
  {/if}
</div>
