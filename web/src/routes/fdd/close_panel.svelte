<script lang="ts">
  import { fly } from "svelte/transition";
  import { onMount, onDestroy } from "svelte";
  import * as sess from "../../typescript/fdd/session";
  import { playAutoRclChime } from "../../typescript/fdd/cpdlc";
  const { session, closePos, closeAsk } = sess;

  let msg: string = "";
  let busy: boolean = false;
  let fetchedAt: number = Date.now();
  let nowMs: number = Date.now();
  $: { $closePos; fetchedAt = Date.now(); }
  $: left = $closePos.startingInSeconds == null ? null : Math.max(0, Math.ceil($closePos.startingInSeconds - (nowMs - fetchedAt) / 1000));
  $: counting = $closePos.state === "countdown" && left !== null;
  $: running = $closePos.state === "running";
  $: done = $closePos.state === "done";
  let chimed: boolean = false;
  $: if (counting && !chimed) { chimed = true; playAutoRclChime(); } else if (!counting) chimed = false;
  let dismissed: boolean = false;                                         // the result box was closed
  $: if (!done) dismissed = false;
  let tick: ReturnType<typeof setInterval>;
  let n = 0;
  onMount(() => {
    sess.refreshClose();
    tick = setInterval(() => {
      nowMs = Date.now(); n++;
      const active = $closePos.state === "countdown" || $closePos.state === "running";
      if (active || n % 10 === 0) { if (!active || nowMs - fetchedAt >= 1000) sess.refreshClose(); }
    }, 500);
  });
  onDestroy(() => clearInterval(tick));

  async function go(action: "start" | "postpone" | "cancel"): Promise<void> {
    busy = true;
    msg = await sess.closeAction(action);
    busy = false;
    if (action === "start" && msg === "") closeAsk.set(false);
  }
</script>

<div class="fixed left-1/2 -translate-x-1/2 top-14 z-50 w-full max-w-lg flex flex-col gap-2 pointer-events-none font-web text-white">
  {#if $closeAsk && !counting && !running}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-red-400 shadow-lg" role="alertdialog" aria-label="Close position">
      <div class="px-3 py-1 bg-red-700 font-bold">Close {($session.position ?? "").toUpperCase()}</div>
      <div class="p-3 text-sm">
        <div class="text-base font-bold">Close this position with no relief?</div>
        <div class="mt-1">After a 10 second countdown, your EuroScope types <i>ALL STATIONS - THIS POSITION IS NOW CLOSING - SERVICES TERMINATED - MONITOR UNICOM ON 122.800</i> on your frequency. Then every aircraft connected to your CPDLC station gets <i>THIS POSITION IS NOW CLOSING</i> and the UNICOM message (they are logged off when they answer). EuroScope comes to the front for a moment, so please do not change windows.</div>
        <div class="mt-2 flex gap-2">
          <button class="px-3 py-1 font-bold bg-red-700 border border-red-300" disabled={busy} on:click={() => go("start")}>Close position</button>
          <button class="px-3 py-1 border border-blue-6" on:click={() => closeAsk.set(false)}>Not now</button>
        </div>
        {#if msg}<div class="mt-2 text-yellow-300">{msg}</div>{/if}
      </div>
    </div>
  {/if}

  {#if counting}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-red-400 shadow-lg" role="alertdialog" aria-label="Position is about to close">
      <div class="px-3 py-1 bg-red-700 font-bold">Closing position</div>
      <div class="p-3 text-sm">
        <div class="text-base font-bold text-yellow-300">This position will close in {left} second{left === 1 ? "" : "s"}</div>
        <div class="mt-1">Connected aircraft will be sent the closing message and UNICOM, then your EuroScope types the all-stations message on your frequency.</div>
        <div class="mt-2 flex gap-2">
          <button class="px-3 py-1 font-bold bg-blue-10 text-black" disabled={busy} on:click={() => go("postpone")}>Postpone for 5 minutes</button>
          <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => go("cancel")}>Cancel</button>
        </div>
        {#if msg}<div class="mt-2 text-yellow-300">{msg}</div>{/if}
      </div>
    </div>
  {/if}

  {#if running}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-yellow-300 shadow-lg">
      <div class="px-3 py-1 bg-yellow-600 text-black font-bold">Closing position</div>
      <div class="p-3 text-sm font-bold text-yellow-300">Sending the closing messages... please do not change windows.</div>
    </div>
  {/if}

  {#if done && !dismissed}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-blue-10 shadow-lg">
      <div class="px-3 py-1 bg-blue-3 font-bold flex items-center"><span>Position closed</span><button class="ml-auto px-2 text-sm border border-blue-6" on:click={() => (dismissed = true)}>Close</button></div>
      <div class="p-3 text-sm">
        <div class={($closePos.failed ?? []).length ? "text-yellow-300" : "text-green-300"}>
          {$closePos.total ?? 0} aircraft on CPDLC: {$closePos.sent ?? 0} sent{($closePos.failed ?? []).length ? ". Not sent: " + ($closePos.failed ?? []).join(", ") + ". Use UNICOM on those from the CPDLC panel." : "."}
        </div>
        <div class="mt-1 opacity-90">All-stations message on the frequency: {$closePos.typing ? $closePos.typing : "waiting for your EuroScope"}.</div>
      </div>
    </div>
  {/if}
</div>
