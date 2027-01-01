<script lang="ts">
  // The pilot conversation for one aircraft: everything they sent us and everything we sent them (Auto RCL, Contact Me, replies), newest at the bottom,
  // with one-tap replies (Roger, Negative, Standby, Contact me) and a box for your own wording. Opened from the strip's chat badge or the header chip.
  import { afterUpdate } from "svelte";
  import { chatOpen, chatMessages, QUICK, send, close, contactMeText, FREQ } from "../../typescript/fdd/chat";

  let text = "";
  let via: "pm" | "radio" = "pm";
  let pickedFor = "";        // the aircraft the switch was set for (so it follows the pilot: frequency text is answered on the frequency)
  let busy = false;
  let note = "";
  let noteOk = true;
  let box: HTMLDivElement;

  $: cs = $chatOpen;
  $: isFreq = cs === FREQ;
  // When the pilot's latest message came on the frequency, answer there by default; a private message gets a private answer. The controller can switch.
  $: if (isFreq) via = "radio";
  $: if (!isFreq && cs !== pickedFor && $chatMessages.length > 0) { pickedFor = cs; via = [...$chatMessages].reverse().find((m) => m.dir === "IN")?.kind === "RADIO" ? "radio" : "pm"; }
  $: if (!cs) pickedFor = "";
  afterUpdate(() => { if (box) box.scrollTop = box.scrollHeight; });

  function when(ts: number): string {
    const d = new Date(ts * 1000);
    const hm = String(d.getUTCHours()).padStart(2, "0") + String(d.getUTCMinutes()).padStart(2, "0") + "Z";
    return Date.now() / 1000 - ts > 72000 ? d.getUTCDate() + "th " + hm : hm;
  }
  async function go(t: string): Promise<void> {
    if (busy || !t.trim()) return;
    busy = true; note = "";
    const err = await send(cs, t, via);
    busy = false;
    noteOk = err === "";
    note = err === "" ? "Sent." : err;
    if (err === "" && t === text) text = "";
    setTimeout(() => { if (noteOk) note = ""; }, 4000);
  }
  async function contactMe(): Promise<void> {
    const t = await contactMeText();
    if (!t) { noteOk = false; note = "Your frequency is not known yet (are you online on VATSIM?). Type it in the box instead."; return; }
    await go(t);
  }
  function key(e: KeyboardEvent): void { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void go(text); } }
</script>

{#if cs}
  <div class="chat-panel" role="dialog" aria-label={"Chat with " + cs}>
    <div class="chat-head">
      <b>{isFreq ? "Frequency" : cs}</b><span class="chat-sub">{isFreq ? "everyone on your frequency sees what you send" : "pilot chat"}</span>
      <button class="chat-x" title="Close" on:click={close}>&times;</button>
    </div>
    <div class="chat-body" bind:this={box}>
      {#if $chatMessages.length === 0}
        <div class="chat-empty">{isFreq ? "Nothing yet. Text pilots send on your frequency, and what you broadcast, appear here for 3 days." : "Nothing yet. Messages the pilot sends you, and the ones you send (including Auto RCL and Contact Me), appear here for 3 days."}</div>
      {/if}
      {#each $chatMessages as m (m.id)}
        <div class="chat-row {m.dir === 'IN' ? 'in' : 'out'}">
          <div class="chat-bubble {m.dir === 'IN' ? 'in' : 'out'}">{m.text}</div>
          <div class="chat-meta">{m.dir === "IN" ? (m.callsign || cs) : (m.by || "you")}{m.kind === "RADIO" && !isFreq ? " (on frequency)" : ""} &middot; {when(m.ts)}</div>
        </div>
      {/each}
    </div>
    {#if !isFreq}
    <div class="chat-via">
      <span>Reply</span>
      <button class:on={via === "pm"} on:click={() => (via = "pm")} title="Only this pilot sees it">privately</button>
      <button class:on={via === "radio"} on:click={() => (via = "radio")} title="Everyone on your frequency sees it. Needs the vatSys bridge: EuroScope sends it privately.">on frequency</button>
    </div>
    {/if}
    {#if !isFreq}
    <div class="chat-quick">
      {#each QUICK as q}<button disabled={busy} on:click={() => go(q.text)}>{q.label}</button>{/each}
      <button disabled={busy} on:click={contactMe} title="Sends your frequency">Contact me</button>
    </div>
    {/if}
    <div class="chat-send">
      <textarea rows="2" maxlength="400" placeholder={isFreq ? "Message to everyone on your frequency, Enter to send" : "Type your own message, Enter to send"} bind:value={text} on:keydown={key} disabled={busy}></textarea>
      <button class="chat-go" disabled={busy || !text.trim()} on:click={() => go(text)}>Send</button>
    </div>
    {#if note}<div class="chat-note" style="color: {noteOk ? '#86efac' : '#fca5a5'};">{note}</div>{/if}
  </div>
{/if}

<style>
  .chat-panel { position: fixed; right: 12px; bottom: 12px; width: 340px; max-height: 70vh; z-index: 60; display: flex; flex-direction: column;
    background: #1f2937; color: #f3f4f6; border: 2px solid #3b82f6; border-radius: 6px; box-shadow: 0 6px 24px rgba(0, 0, 0, 0.5); }
  .chat-head { display: flex; align-items: baseline; gap: 8px; padding: 6px 10px; background: #1e3a8a; border-radius: 4px 4px 0 0; }
  .chat-sub { font-size: 0.75rem; opacity: 0.8; }
  .chat-x { margin-left: auto; font-size: 1.4rem; line-height: 1; padding: 0 6px; }
  .chat-body { padding: 8px; overflow-y: auto; min-height: 120px; max-height: 40vh; display: flex; flex-direction: column; gap: 6px; }
  .chat-empty { font-size: 0.8rem; opacity: 0.7; }
  .chat-row { display: flex; flex-direction: column; }
  .chat-row.in { align-items: flex-start; }
  .chat-row.out { align-items: flex-end; }
  .chat-bubble { max-width: 88%; padding: 4px 8px; border-radius: 8px; font-size: 0.85rem; white-space: pre-wrap; word-break: break-word; }
  .chat-bubble.in { background: #ecfccb; color: #111; }
  .chat-bubble.out { background: #dbeafe; color: #111; }
  .chat-meta { font-size: 0.65rem; opacity: 0.65; margin-top: 1px; }
  .chat-via { display: flex; align-items: center; gap: 4px; padding: 2px 8px 0; font-size: 0.72rem; }
  .chat-via button { padding: 1px 8px; border: 1px solid #6b7280; border-radius: 10px; background: #111827; }
  .chat-via button.on { background: #2563eb; border-color: #93c5fd; font-weight: bold; }
  .chat-quick { display: flex; gap: 4px; padding: 4px 8px; flex-wrap: wrap; }
  .chat-quick button { flex: 1; padding: 3px 4px; background: #374151; border: 1px solid #6b7280; border-radius: 4px; font-size: 0.8rem; }
  .chat-quick button:hover:not(:disabled) { background: #4b5563; }
  .chat-send { display: flex; gap: 4px; padding: 4px 8px 8px; }
  .chat-send textarea { flex: 1; resize: none; background: #111827; color: #f3f4f6; border: 1px solid #6b7280; border-radius: 4px; padding: 4px 6px; font-size: 0.85rem; }
  .chat-go { padding: 0 12px; background: #2563eb; border-radius: 4px; font-weight: bold; }
  .chat-go:disabled { opacity: 0.5; }
  .chat-note { padding: 0 8px 6px; font-size: 0.75rem; }
</style>
