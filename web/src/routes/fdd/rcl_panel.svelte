<script lang="ts">
  import { showFlightPlan } from "../../typescript/fdd/selectac";
  import { fly } from "svelte/transition";
  import { onMount, onDestroy } from "svelte";
  import * as sess from "../../typescript/fdd/session";
  import { playAutoRclChime } from "../../typescript/fdd/cpdlc";
  import { rclToneOn } from "../../typescript/fdd/alertprefs";
  import { ta } from "../../typescript/fdd/trackaudio";
  const { session, rclAuto, rclPanelOpen, rclWarnLive } = sess;

  let msg: string = "";
  let busy: boolean = false;
  $: me = ($session.position ?? "").toUpperCase();
  $: amSender = me !== "" && me === $rclAuto.sender;
  $: b = $rclAuto.batch;
  $: sending = $rclAuto.sending > 0 || $rclAuto.inflight > 0;             // typing in progress on the sender's EuroScope
  $: finished = !sending && b.total > 0 && (b.done + b.failed.length) >= b.total;
  $: signedIn = ($session.position ?? "") !== "" && ($session.position ?? "").toUpperCase() !== "OBSERVER";   // acknowledging needs a position, so only show the warning to a controller who has one
  $: warn = signedIn && $rclWarnLive ? ($rclAuto.voice ?? []) : [];       // not for 5 minutes after signing in                                          // under 30 minutes from oceanic entry, no RCL: needs an acknowledgement
  // "Auto RCL will start sending messages in N seconds": only the controller whose EuroScope types them sees it, and can postpone it 5 minutes
  let fetchedAt: number = Date.now();
  let nowMs: number = Date.now();
  $: { $rclAuto; fetchedAt = Date.now(); }
  $: left = $rclAuto.startingInSeconds == null ? null : Math.max(0, Math.ceil($rclAuto.startingInSeconds - (nowMs - fetchedAt) / 1000));
  $: soon = $rclAuto.nextCheckSeconds == null ? false : $rclAuto.nextCheckSeconds - (nowMs - fetchedAt) / 1000 <= 25;
  let tick: ReturnType<typeof setInterval>;
  onMount(() => { tick = setInterval(() => { nowMs = Date.now(); if (amSender && soon && nowMs - fetchedAt >= 1500) sess.refreshRclAuto(); }, 500); });
  onDestroy(() => clearInterval(tick));
  // While this controller is the sender, tell the server every 2 seconds whether TrackAudio shows someone talking (a pilot, or the controller transmitting)
  $: radioBusy = !!($ta.rx || $ta.tx);
  let lastBusy: boolean = false;
  let lastSent: number = 0;
  let radioTimer: ReturnType<typeof setInterval>;
  function reportRadio(force: boolean): void {
    if (!amSender || !$rclAuto.on || $ta.link !== "up") { lastBusy = false; return; }
    const t = Date.now();
    if (force || radioBusy !== lastBusy || (radioBusy && t - lastSent >= 2000)) { lastBusy = radioBusy; lastSent = t; sess.rclRadio(radioBusy); }
  }
  $: { radioBusy; amSender; reportRadio(true); }
  onMount(() => { radioTimer = setInterval(() => reportRadio(false), 1000); });
  onDestroy(() => clearInterval(radioTimer));
  async function control(a: "pause" | "resume" | "run", m: number | null = null): Promise<void> { busy = true; msg = await sess.rclControl(a, m); busy = false; }
  function pausedText(): string {
    const sec = $rclAuto.pausedSeconds;
    return sec == null ? "Postponed until you press Run now." : "Postponed, starts again in " + Math.max(1, Math.ceil(sec / 60)) + " min.";
  }
  async function startup(go: boolean): Promise<void> { busy = true; msg = await sess.rclStartup(go); busy = false; }
  async function postpone(): Promise<void> { busy = true; msg = await sess.rclAnswer("postpone"); busy = false; }
  $: countdown = amSender && $rclAuto.on && left !== null && !sending;
  let chimed: boolean = false;                                           // one chime each time the countdown appears
  let askChimed: boolean = false;                                       // one chime when the first-round box appears
  $: askOpen = amSender && $rclAuto.on && !!$rclAuto.startup?.ask && !sending;
  $: if (askOpen && !askChimed) { askChimed = true; if ($rclToneOn) playAutoRclChime(); } else if (!askOpen) askChimed = false;
  $: if (countdown && !chimed) { chimed = true; if ($rclToneOn) playAutoRclChime(); } else if (!countdown) chimed = false;
  let hidden: boolean = false;                                           // Close always works, even while "sending"
  $: if (!(sending && amSender)) hidden = false;
  $: show = ((sending && amSender) && !hidden) || $rclPanelOpen;
  // When a batch finishes with everything sent, close the box by itself after a few seconds (it stays open if something failed, so the failure is seen)
  let doneTimer: ReturnType<typeof setTimeout> | null = null;
  $: if (finished && b.failed.length === 0 && $rclPanelOpen) { if (!doneTimer) doneTimer = setTimeout(() => { doneTimer = null; if (finished) rclPanelOpen.set(false); }, 4000); }
  else if (doneTimer && !finished) { clearTimeout(doneTimer); doneTimer = null; }

  const KIND: Record<string, [string, string]> = {
    "answered": ["Pilot answered", "text-green-300"], "message": ["Message queued", "text-blue-200"], "sent": ["Message sent", "text-green-300"],
    "failed": ["Failed", "text-red-300"], "acknowledged": ["Warning acknowledged", "text-blue-200"],
  };
  function hhmm(ts: number): string { const d = new Date(ts * 1000); return String(d.getUTCHours()).padStart(2, "0") + String(d.getUTCMinutes()).padStart(2, "0") + "Z"; }
  async function stop(): Promise<void> { busy = true; msg = await sess.rclAnswer("stop"); busy = false; }
  async function ack(callsign: string): Promise<void> { msg = await sess.rclAck(callsign); }
  async function toggleOn(): Promise<void> { msg = await sess.setRclAuto(!$rclAuto.on); }
  function close(): void { rclPanelOpen.set(false); hidden = true; msg = ""; }
</script>

<div class="fixed left-1/2 -translate-x-1/2 top-14 z-50 w-full max-w-lg flex flex-col gap-2 pointer-events-none font-web text-white">
  {#if warn.length > 0 && $rclPanelOpen}                                   <!-- only when the controller clicks the flashing button -->
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-red-400 shadow-lg" role="alert" aria-label="No RCL under 30 minutes from oceanic entry">
      <div class="px-3 py-1 bg-red-700 font-bold flex items-center gap-2">
        <span>No RCL, under 30 min from oceanic entry ({warn.length})</span>
        {#if warn.length > 1}<button class="ml-auto px-2 text-sm font-bold bg-blue-10 text-black" on:click={() => ack(null)}>Acknowledge all</button>{/if}
      </div>
      <ul class="px-3 py-1 text-sm max-h-[45vh] overflow-y-auto">
        {#each warn as w (w.callsign)}
          <li class="flex items-center gap-2 py-0.5 border-b border-blue-6 last:border-b-0">
            <button class="font-bold underline w-20 text-left shrink-0" title="Show the flight plan" on:click={() => showFlightPlan(w.callsign)}>{w.callsign}</button>
            <span class="grow">{w.minutes === null ? "close to entry" : "less than " + (w.minutes + 1) + " min from entry"}</span>
            <button class="px-2 py-0 font-bold bg-blue-10 text-black shrink-0" on:click={() => ack(w.callsign)}>Acknowledge</button>
          </li>
        {/each}
      </ul>
      <div class="px-3 py-1 text-xs opacity-80">
        <b>What is this?</b> These aircraft are less than 30 minutes from oceanic entry and have not asked for a clearance, so it is too late for the automatic reminder: get the pilot's attention yourself (ask domestic, or send Contact Me from the aircraft menu).
        <b>Acknowledge</b> only tells everyone else "I have this one": it stops the flashing NO RCL button for all controllers and puts your name in the history. It sends nothing to the pilot. A flight that asks for and gets its clearance, or enters the oceanic area, drops off by itself.
      </div>
      {#if msg}<div class="px-3 pb-2 text-yellow-300">{msg}</div>{/if}
    </div>
  {/if}

  {#if amSender && $rclAuto.on && $rclAuto.startup?.ask && !sending}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-yellow-300 shadow-lg" role="alertdialog" aria-label="Automatic messages are ready to send">
      <div class="px-3 py-1 bg-yellow-600 text-black font-bold">Automatic messages ready</div>
      <div class="p-3 text-sm">
        {#if ($rclAuto.startup.contact ?? []).length > 0}
          <div class="font-bold">Contact Me: {$rclAuto.startup.contact?.length} aircraft in your airspace</div>
          <div class="mb-2 text-xs opacity-90 break-words">{($rclAuto.startup.contact ?? []).join(", ")}</div>
        {/if}
        {#if ($rclAuto.startup.rcl ?? []).length > 0}
          <div class="font-bold">RCL reminders: {$rclAuto.startup.rcl?.length} aircraft</div>
          <div class="mb-2 text-xs opacity-90 break-words">
            {#each $rclAuto.startup.rcl ?? [] as c, i}<span class="underline decoration-dotted cursor-help" title={($rclAuto.startup.previews ?? {})[c] ?? "Message text not available"}>{c}</span>{i < ($rclAuto.startup.rcl ?? []).length - 1 ? ", " : ""}{/each}
            <div class="opacity-70 mt-0.5">Hover a callsign to read the message it will get.</div>
          </div>
        {/if}
        <div class="mt-1">Contact Me goes first, then the RCL reminders. <b>EuroScope will be controlled for up to about {Math.max(5, Math.round(($rclAuto.startup.seconds ?? 0) / 5) * 5)} seconds{($rclAuto.startup.seconds ?? 0) >= 90 ? " (about " + Math.round(($rclAuto.startup.seconds ?? 0) / 60) + " minutes)" : ""}</b> (an estimate). It comes to the front while it types: <b>do not click out of it, under any circumstances</b>, until it has finished. Pilots may start checking in while it is still sending, so wait 2 to 5 minutes (until it has finished sending) before checking on them or dealing with any of them. There is an initial sign-on delay while the Contact Me messages go out.</div>
        <div class="font-bold mt-2">Ready to proceed?</div>
        <div class="mt-2 flex flex-row gap-2">
          <button class="px-3 py-1 font-bold bg-blue-10 text-black" disabled={busy} on:click={() => startup(true)}>Yes, send now</button>
          <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => startup(false)}>Postpone to later (5 min)</button>
        </div>
        {#if msg}<div class="mt-2 text-yellow-300">{msg}</div>{/if}
      </div>
    </div>
  {/if}

  {#if countdown}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 border-yellow-300 shadow-lg" role="alertdialog" aria-label="Auto RCL is about to start">
      <div class="px-3 py-1 bg-yellow-600 text-black font-bold">Auto RCL</div>
      <div class="p-3 text-sm">
        <div class="text-base font-bold text-yellow-300">Auto RCL will start sending messages in {left} second{left === 1 ? "" : "s"}</div>
        <div class="mt-1">{$rclAuto.startingCount ?? 0} message{($rclAuto.startingCount ?? 0) === 1 ? "" : "s"} will be sent from your EuroScope. <b>EuroScope will be controlled for up to about {Math.max(5, Math.round(($rclAuto.startingSeconds ?? 0) / 5) * 5)} seconds: do not click out of it, under any circumstances</b>, until it has finished.</div>
        <button class="mt-2 px-3 py-1 font-bold bg-blue-10 text-black" disabled={busy} on:click={postpone}>Postpone for 5 minutes</button>
        <button class="mt-2 ml-2 px-3 py-1 border border-blue-6" disabled={busy} on:click={() => control("run")}>Start now</button>
        {#if msg}<div class="mt-2 text-yellow-300">{msg}</div>{/if}
      </div>
    </div>
  {/if}

  {#if show}
    <div transition:fly={{ y: -16, duration: 200 }} class="pointer-events-auto bg-blue-2 border-2 {sending && amSender ? 'border-yellow-300' : 'border-blue-10'} shadow-lg" role="dialog" aria-label="Automatic RCL REQ">
      <div class="px-3 py-1 bg-blue-3 font-bold flex items-center">
        <span>Auto RCL REQ</span>
        <span class="ml-2 text-sm font-normal opacity-70">{$rclAuto.on ? "on" : "off"}</span>
        <button class="ml-auto px-2 text-sm border border-blue-6" on:click={close} aria-label="Close">Close</button>
      </div>
      <div class="p-3 text-sm">
        {#if sending && amSender}
          {#if b.total > 0}
            <div class="font-bold text-base text-yellow-300">Sending reminder {Math.min(b.done + b.failed.length + 1, b.total)} of {b.total}...{#if b.total - b.done - b.failed.length > 0} about {Math.max(1, (b.total - b.done - b.failed.length) * 4)} seconds left{/if}</div>
            <div class="mt-1 h-2 w-full bg-blue-4" role="progressbar" aria-valuemin="0" aria-valuemax={b.total} aria-valuenow={b.done + b.failed.length}><div class="h-2 bg-yellow-300" style="width: {b.total ? Math.round(((b.done + b.failed.length) / b.total) * 100) : 0}%"></div></div>
          {:else}
            <div class="font-bold text-base text-yellow-300">Sending Contact Me: {$rclAuto.contactLeft ?? 0} left...</div>
          {/if}
          <div class="mt-1">EuroScope is being controlled by vNAAATS. <b>Do not click out of it</b> until every message has been sent.</div>
          <button class="mt-2 px-3 py-1 border border-yellow-300" disabled={busy} on:click={stop}>Stop sending</button>
        {:else}
          <div class="flex flex-wrap items-center gap-3">
            <button class="px-3 py-1 font-bold border border-blue-6 {$rclAuto.on ? 'bg-blue-3' : 'bg-red-700'}" disabled={!sess.canEdit($session)} on:click={toggleOn}>Auto RCL: {$rclAuto.on ? "ON" : "OFF"}</button>
            <span class="opacity-90">
              {#if !$rclAuto.on}Switched off.
              {:else if !$rclAuto.sender}No oceanic controller with the plugin is online yet.
              {:else if $rclAuto.paused}{pausedText()}
              {:else}Sent from {$rclAuto.sender}{$rclAuto.nextCheckSeconds != null ? ", next check in " + Math.ceil($rclAuto.nextCheckSeconds / 60) + " min" : ""}.{/if}
            </span>
          </div>
          {#if $rclAuto.on && amSender}
            <div class="mt-2 flex flex-wrap items-center gap-2">
              {#if $rclAuto.paused}
                <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => control("resume")}>Start again</button>
              {:else}
                <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => control("pause", 15)}>Postpone 15 min</button>
                <button class="px-3 py-1 border border-blue-6" disabled={busy} on:click={() => control("pause", null)}>Postpone until I run it</button>
              {/if}
              <button class="px-3 py-1 font-bold bg-blue-10 text-black" disabled={busy} on:click={() => control("run")}>Run now</button>
            </div>
            <div class="mt-1 text-xs opacity-80">
              {#if $ta.link === "up"}TrackAudio is connected: typing waits while anyone is talking on your radio.{#if $rclAuto.radioBusy} Waiting for the frequency to go quiet.{/if}
              {:else}TrackAudio is not connected here, so typing does not wait for the radio. Switch it on in Settings so it can.{/if}
            </div>
          {/if}
          {#if finished}
            <div class="mt-2 {b.failed.length ? 'text-yellow-300' : 'text-green-300'}">
              {b.failed.length === 0 ? "✔ All " + b.done + " reminders were sent." : b.done + " sent. Not sent (will be tried again): " + b.failed.join(", ") + "."}
            </div>
          {/if}
          {#if $rclAuto.error}<div class="mt-2 text-yellow-300">Last problem: {$rclAuto.error}</div>{/if}
          <details class="mt-3">
            <summary class="cursor-pointer font-bold">History ({($rclAuto.history ?? []).length})</summary>
            {#if ($rclAuto.history ?? []).length === 0}
              <div class="opacity-80">Nothing has been sent yet.</div>
            {:else}
              <ul class="max-h-48 overflow-y-auto">
                {#each $rclAuto.history ?? [] as h}
                  <li class="flex gap-2 py-0.5 border-b border-blue-6" title={h.detail}><span class="opacity-70 w-14 shrink-0">{hhmm(h.ts)}</span><button class="w-24 shrink-0 text-left font-bold underline" title="Show the flight plan" on:click={() => showFlightPlan(h.callsign)}>{h.callsign}</button><span class={(KIND[h.kind] ?? ["", ""])[1]}>{(KIND[h.kind] ?? [h.kind, ""])[0]}</span></li>
                {/each}
              </ul>
            {/if}
          </details>
        {/if}
        {#if msg && !warn.length}<div class="mt-2 text-yellow-300">{msg}</div>{/if}
      </div>
    </div>
  {/if}
</div>
