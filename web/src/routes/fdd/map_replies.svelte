<script lang="ts">
  // The flight card's text-pilot strip (map screen): what a pilot has just sent by CPDLC, with one-click replies
  // (Approve for a plain climb/descent request, ROGER, STANDBY, UNABLE), and quick telex replies for a text-only pilot who is not on CPDLC.
  // Replies go out the same way as from the CPDLC panel. Anything needing wording of your own: open the CPDLC panel with the button.
  import { onMount, onDestroy } from "svelte";
  import * as cp from "../../typescript/fdd/cpdlc";
  import * as dataHandler from "../../typescript/fdd/data";

  export let callsign: string = "";
  export let tickN: number = 0;
  const { cpdlcStatus, cpdlcOpen, cpdlcPick } = cp;

  let messages: cp.CpdlcMessage[] = [];
  let busy: boolean = false;
  let note: string = "";
  let noteOk: boolean = true;
  let seq = 0;
  let timer: ReturnType<typeof setInterval> | null = null;

  $: ac = (tickN, dataHandler.getAircraft(callsign));
  $: textOnly = !!ac && ac.VoiceMode === "text";
  $: connected = ($cpdlcStatus, cp.isConnected(callsign));
  $: unread = $cpdlcStatus.unread?.[callsign] ?? 0;
  // Reload when the pilot changes, when a new message arrives, and every 20 s while the card is open
  $: void load(callsign, unread, connected);
  async function load(cs: string, _u: number, c: boolean): Promise<void> {
    const mine = ++seq;
    if (!cs || !c) { messages = []; return; }
    const m = await cp.loadMessages(cs);
    if (mine === seq && Array.isArray(m)) messages = m;
  }
  onMount(() => { timer = setInterval(() => void load(callsign, unread, connected), 20000); });
  onDestroy(() => { if (timer) clearInterval(timer); seq++; });

  // the newest message from the pilot that is still waiting for an answer
  $: ask = [...messages].reverse().find((m) => m.dir === "DOWN" && m.state === "OPEN") ?? null;
  $: latest = [...messages].reverse().find((m) => m.dir === "DOWN") ?? null;
  $: shownMsg = ask ?? (unread > 0 ? latest : null);

  function approval(m: cp.CpdlcMessage): { label: string; text: string } | null {
    const t = String(m.readable ?? "").toUpperCase().replace(/\s+/g, " ").trim();
    const r = /^REQUEST (CLIMB|DESCENT|DESCEND) TO (?:FL ?|F)?(\d{2,3})$/.exec(t);
    if (!r) return null;
    const fl = parseInt(r[2], 10);
    if (fl < 10 || fl > 600) return null;
    const up = r[1] === "CLIMB";
    return { label: (up ? "CLIMB TO FL" : "DESCEND TO FL") + fl, text: (up ? "CLIMB TO AND MAINTAIN @FL" : "DESCEND TO AND MAINTAIN @FL") + fl + "@" };
  }
  async function reply(m: cp.CpdlcMessage, text: string, ra: string): Promise<void> {
    if (busy) return;
    busy = true;
    const err = await cp.sendUplink(callsign, text, ra, m.min);
    busy = false;
    noteOk = err === "";
    note = err === "" ? "Sent: " + text.replace(/@/g, "") : err;
    if (err === "") { void cp.markSeen(callsign); void load(callsign, 0, connected); }
    setTimeout(() => (note = ""), 6000);
  }
  async function telex(text: string): Promise<void> {
    if (busy) return;
    busy = true;
    const err = await cp.sendTelex(callsign, text);
    busy = false;
    noteOk = err === "";
    note = err === "" ? "Telex sent: " + text : err;
    setTimeout(() => (note = ""), 6000);
  }
  function openPanel(): void { cpdlcPick.set(callsign); cpdlcOpen.set(true); }
  function age(ts: number): string { const m = Math.max(0, Math.floor((Date.now() / 1000 - ts) / 60)); return m < 1 ? "just now" : m + " min ago"; }
</script>

{#if shownMsg || (textOnly && !connected) || note}
  <div class="mfr {shownMsg ? 'hot' : ''}">
    {#if shownMsg}
      <div class="mfr-m"><b>{callsign}</b> <span class="mfr-t">{shownMsg.readable || shownMsg.text}</span> <em>{age(shownMsg.ts)}</em></div>
      <div class="mfr-b">
        {#if approval(shownMsg)}<button class="ok" disabled={busy} title="Sends {approval(shownMsg)?.text.replace(/@/g, '')}" on:click={() => reply(shownMsg, approval(shownMsg).text, "WU")}>Approve: {approval(shownMsg)?.label}</button>{/if}
        <button class="un" disabled={busy} on:click={() => reply(shownMsg, "UNABLE", "NE")}>Unable</button>
        <button class="sb" disabled={busy} on:click={() => reply(shownMsg, "STANDBY", "NE")}>Standby</button>
        <button class="rg" disabled={busy} on:click={() => reply(shownMsg, "ROGER", "NE")}>Roger</button>
        <button on:click={openPanel}>Reply...</button>
      </div>
    {:else if textOnly && !connected}
      <div class="mfr-m"><b>{callsign}</b> <span class="mfr-t">is text-only and not logged on to CPDLC. Quick telex replies:</span></div>
      <div class="mfr-b">
        <button class="sb" disabled={busy} on:click={() => telex("STANDBY")}>Standby</button>
        <button class="rg" disabled={busy} on:click={() => telex("ROGER")}>Roger</button>
        <button class="un" disabled={busy} on:click={() => telex("UNABLE")}>Unable</button>
        <button on:click={openPanel}>CPDLC panel</button>
      </div>
    {/if}
    {#if note}<div class="mfr-n {noteOk ? 'g' : 'r'}" role="status">{note}</div>{/if}
  </div>
{/if}

<style>
  .mfr { background: #1a2b45; color: #e6edf3; border: 2px solid #2d4a6b; border-bottom: 0; padding: 5px 10px; font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; font-size: 13px; }
  .mfr.hot { background: #3a1634; border-color: #ff4fd8; }
  .mfr-m b { font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; }
  .mfr-t { font-weight: 600; }
  .mfr-m em { font-style: normal; color: #b7c4cf; font-size: 11px; margin-left: 6px; }
  .mfr-b { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
  .mfr-b button { border: 1px solid #5a7aa0; background: #1f3a5f; color: #fff; border-radius: 3px; padding: 1px 10px; cursor: pointer; font-weight: 700; }
  .mfr-b button:disabled { opacity: .5; cursor: default; }
  .mfr-b .ok { background: #3fd07f; color: #000; border-color: #b9f2d0; }
  .mfr-b .un { background: #a8281f; border-color: #ff9a90; }
  .mfr-b .sb { background: #f2d24c; color: #000; border-color: #fff0a0; }
  .mfr-b .rg { background: #1f7a45; border-color: #7be3a1; }
  .mfr-n { margin-top: 3px; font-size: 12px; }
  .mfr-n.g { color: #7be3a1; }
  .mfr-n.r { color: #ffb4ac; }
</style>
