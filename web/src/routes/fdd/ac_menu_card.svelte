<script lang="ts">
  import { playSelcal, selcalMode, selcalNote, selcalTonesMs } from "../../typescript/fdd/selcal_sound";
  import { createEventDispatcher } from "svelte";
  import * as dataHandler from "../../typescript/fdd/data";
  import * as sess from "../../typescript/fdd/session";
  import * as app from "../../typescript/fdd/app";
  import * as cp from "../../typescript/fdd/cpdlc";
  import * as pr from "../../typescript/fdd/posreports";
  import * as m from "../../typescript/fdd/acmenu";
  import { hideStrip } from "../../typescript/fdd/hide";
  import { espicked } from "../../typescript/fdd/esselect";
  import { get } from "svelte/store";

  const { session } = sess;
  export let callsign: string;
  export let compact: boolean = false;      // the map-first screen: fewer tabs, no extra buttons, fills the card it sits in
  const dispatch = createEventDispatcher();
  const { cpdlcStatus } = cp;
  const circleNote = m.circleNote;

  let tab: string = "track";
  let hopOnline: boolean = false;
  let hopUnknown: boolean = false;       // Hoppie could not be asked (for example you are not signed in to CPDLC)
  let hopChecked: boolean = false;       // Hoppie has answered (true / false / could not be asked)
  let telexText: string = "";
  let telexMsg: string = "";
  let lastCs: string = "";
  let level: string = "";
  let mach: string = "";
  let selcal: string = "";
  let scratch: string = "";
  let note: string = "";
  let copied: string = "";
  let busy: boolean = false;
  let controllers: m.Controller[] = [];
  let pickedCtrl: string = "";
  let wallopText: string = "";
  let ac: any = null;

  // The Mach number natTrak holds for this flight, shown as faint text in the Mach box (natTrak gives 0.86 or 86; the box uses hundredths, e.g. 086)
  $: ntMach = (() => { ac; const d: any = dataHandler.natTrakData.get((callsign ?? "").toUpperCase()); const v = d && Number(d.mach); if (!v || v <= 0) return ""; return String(Math.round(v < 10 ? v * 100 : v)).padStart(3, "0"); })();
  $: ntLevel = (() => { const d: any = dataHandler.natTrakData.get((callsign ?? "").toUpperCase()); const v = d && Number(d.level); return v && v > 0 ? String(Math.round(v)) : ""; })();
  $: machToUse = mach.trim() || ntMach;           // left blank: the natTrak Mach is used
  $: selcalClash = ac ? dataHandler.selcalUsedBy(ac.Callsign, selcal) : [];
  $: selcalWarn = /[^A-Za-z0-9\-\s]/.test(selcal) ? "SELCAL is letters and numbers only" : "";   // any four letters or numbers are allowed; only warn about anything else
  $: canEdit = sess.canEdit($session);
  openFor(callsign);

  function openFor(cs: string): void {
    ac = dataHandler.getAircraft(cs);
    tab = "track"; note = ""; copied = ""; busy = false; wallopText = ""; pickedCtrl = "";
    hopOnline = false; hopChecked = false; hopUnknown = false; telexText = ""; telexMsg = "";
    if (cs && !cp.isConnected(cs)) cp.hoppieOnline(cs).then((h) => { if (cs === callsign) { hopOnline = h.online === true && !h.cpdlc; hopUnknown = h.online === null; hopChecked = true; } });   // ask Hoppie first: the TELEX tab only appears if the pilot is online there
    level = ac && ac.AssignedLevel ? String(ac.AssignedLevel) : "";
    mach = ac && ac.AssignedMach ? String(ac.AssignedMach).padStart(3, "0") : (dataHandler.natTrakMach(cs) ? String(dataHandler.natTrakMach(cs)).padStart(3, "0") : "");   // none assigned yet: start from the natTrak Mach
    selcal = ac && ac.Selcal && ac.Selcal !== "N/A" ? String(ac.Selcal) : "";
    scratch = ac && ac.Scratch ? String(ac.Scratch) : "";
    m.loadControllers().then((c) => { controllers = c; const h = ac?.Handoff; if (h && h.controller && c.some((x: any) => x.callsign === h.controller)) pickedCtrl = h.controller; });
  }
  function close(): void { if (autoTimer) { clearTimeout(autoTimer); autoSave(); } dispatch("close"); }

  // Level, Mach and SELCAL of an aircraft you are tracking save by themselves a moment after you stop typing (or when you leave the box),
  // so there is no need to press Update aircraft. Half-typed values are never sent. An untracked aircraft still needs Track aircraft.
  let autoTimer: any = null;
  function scheduleAuto(): void {
    if (!trackedByMe || !canEdit) return;
    if (autoTimer) clearTimeout(autoTimer);
    autoTimer = setTimeout(autoSave, 1200);
  }
  function flushAuto(): void { if (autoTimer) { clearTimeout(autoTimer); autoSave(); } }
  async function autoSave(): Promise<void> {
    autoTimer = null;
    if (!trackedByMe || !canEdit) return;
    if (busy) { scheduleAuto(); return; }
    const lv = level.trim();
    const mc = mach.trim();
    if (lv !== "" && !/^\d{3}$/.test(lv)) return;              // still typing the level
    if (mc !== "" && !/^\d{3}$/.test(mc)) return;              // still typing the Mach
    if (!machToUse) return;
    if (selcal && !m.validSelcal(selcal)) return;               // still typing the SELCAL
    const curLevel = ac && ac.AssignedLevel ? String(ac.AssignedLevel) : "";
    const curMach = ac && ac.AssignedMach ? String(ac.AssignedMach).padStart(3, "0") : "";
    const curSelcal = ac && ac.Selcal && ac.Selcal !== "N/A" ? String(ac.Selcal).toUpperCase() : "";
    if ((lv || ntLevel) === curLevel && machToUse === curMach && selcal.toUpperCase() === curSelcal) return;   // nothing new
    await send({ type: "track", level: lv || ntLevel, mach: machToUse, selcal: selcal.toUpperCase() });
    if (note.charAt(0) === "\u2714") note = "\u2714 Saved";
  }
  function pickTab(t: string): void { tab = t; note = ""; copied = ""; }

  async function waitFor(id: number): Promise<void> {
    note = "Sent to EuroScope...";
    for (let i = 0; i < 80; i++) {
      await new Promise((r) => setTimeout(r, 500));
      const s = await m.commandState(id);
      if (s.state === "ok") {
        note = "✔ " + (s.msg || "Done");
        await dataHandler.populateAllAircraft();
        ac = dataHandler.getAircraft(callsign);
        // EuroScope / the server can take a few seconds to report the change (tracker, headset): look again so no second click is needed
        for (const ms of [3000, 6000]) setTimeout(async () => { await dataHandler.populateAllAircraft(); ac = dataHandler.getAircraft(callsign); }, ms);
        return;
      }
      if (s.state === "failed") { note = "✖ " + s.msg; return; }
      if (s.state === "waiting") note = await m.noAnswerReason($session.position);
    }
    note = "No answer from EuroScope yet.";
  }

  async function send(body: Record<string, string | number>): Promise<void> {
    busy = true; note = "";
    const r = await m.queueCommand(Object.assign({ callsign: callsign }, body));
    if (typeof r === "string") note = "✖ " + r;
    else await waitFor(r);
    busy = false;
  }

  // Ask the plugin to type the command into EuroScope. If that does not work, copy it instead and say so.
  async function typeIn(body: Record<string, string | number>, text: string): Promise<void> {
    copied = "";
    if (body.type === "selcal") {
      // The tones start and the .selcal command is queued at the same moment (selcalTonesMs() is 0), so nothing waits
      playSelcal(String(body.selcal));
      const wait = selcalTonesMs();
      if (wait > 0) { busy = true; note = "Sending the SELCAL tones..."; await new Promise((r) => setTimeout(r, wait)); }
    }
    await send(body);
    if (note.charAt(0) === "\u2716") {
      const why = note;
      await copy(text);
      note = why + " - the command was copied instead, so paste it in.";
    }
  }

  // Contact Me: only the .contactme request goes out (the server also telexes a pilot who is on telex). No SELCAL tones and no .selcal: use the SELCAL button for that.
  async function contactMe(): Promise<void> {
    await typeIn({ type: "contactme" }, m.contactMeCommand(callsign));
  }

  async function copy(text: string): Promise<void> {
    copied = text;
    note = (await m.copyText(text)) ? "" : "Could not copy automatically - type it in yourself.";
  }

  function track(): void {
    if (selcal && !m.validSelcal(selcal)) { note = "✖ " + m.selcalProblem(selcal); return; }
    if (!machToUse) { note = "✖ Enter the Mach number"; return; }
    send({ type: "track", level: level.trim() || ntLevel, mach: machToUse, selcal: selcal.toUpperCase() });
  }
  function untrack(): void {
    if (!confirm("Release tag for " + callsign + "?")) return;
    send({ type: "untrack" });
  }
  function transfer(): void {
    const c = controllers.find((x) => x.callsign === pickedCtrl);
    if (!c) { note = "✖ Choose a controller"; return; }
    send({ type: "transfer", target: c.callsign, freq: c.frequency });
  }
  async function saveSelcal(): Promise<void> {
    if (!m.validSelcal(selcal)) { note = "✖ " + m.selcalProblem(selcal); return; }
    const e = await sess.editFlight(callsign, { selcal: selcal.toUpperCase() });
    note = e ? "✖ " + e : "✔ SELCAL saved";
  }
  async function saveScratch(): Promise<void> {
    const t = scratch.toUpperCase().replace(/\s+/g, " ").trim();
    if (!/^[A-Z0-9 \/.,+*-]{0,15}$/.test(t)) { note = "\u2716 Note: up to 15 letters, numbers, spaces and / . , + * -"; return; }
    const e = await sess.editFlight(callsign, { scratch: t });
    note = e ? "\u2716 " + e : "\u2714 Note saved - it shows under the tag in EuroScope";
  }
  // Copy the .wallop and mark the aircraft's note WALLOPED (the EuroScope scratchpad), so everyone can see it was reported
  async function copyWallop(): Promise<void> {
    await copy(m.wallopCommand(callsign, wallopText));
    if (!canEdit) return;
    const old = (scratch || "").toUpperCase().replace(/\s+/g, " ").trim();
    if (old.indexOf("WALLOPED") >= 0) return;
    const t = old && ("WALLOPED " + old).length <= 15 ? "WALLOPED " + old : "WALLOPED";
    const e = await sess.editFlight(callsign, { scratch: t });
    if (!e) { scratch = t; note = (note ? note + " " : "") + "\u2714 Note set to " + t; }
  }
  function hideThis(): void {
    const cs = callsign;
    hideStrip(cs);
    if (get(espicked) === cs.toUpperCase()) espicked.set("");   // an aircraft clicked in EuroScope shows whatever Hide says: let go of it
    if (dataHandler.asel && dataHandler.asel.Callsign === cs) dataHandler.clearAsel();
    close();
  }
  async function ntMark(sent: boolean): Promise<void> {
    const e = await m.markNatTrakSent(callsign, sent);
    note = e ? "\u2716 " + e : (sent ? "\u2714 Marked with a red * (it clears when the pilot requests clearance or an oceanic controller tracks the flight)" : "\u2714 Mark removed");
    if (!e) { await dataHandler.populateAllAircraft(); ac = dataHandler.getAircraft(callsign); }
  }
  function openCpdlc(): void { dataHandler.setAsel(callsign); cp.cpdlcPick.set(callsign); cp.cpdlcOpen.set(true); close(); }
  function openPos(): void { dataHandler.setAsel(callsign); pr.posOpen.set(true); close(); }

  $: isConc = !!ac && (ac.IsConc || ac.Type === "CONC");
  $: voice = !!ac && (ac.VoiceReports || isConc);
  let voiceMsg: string = "";
  async function toggleVoice(): Promise<void> {
    if (!canEdit || busy) return;
    busy = true; voiceMsg = "";
    voiceMsg = await sess.setVoiceReports(callsign, !voice);
    ac = dataHandler.getAircraft(callsign);
    busy = false;
  }
  async function doTelex(): Promise<void> {
    if (!telexText.trim() || busy) return;
    busy = true; telexMsg = "";
    const e = await cp.sendTelex(callsign, telexText);
    busy = false;
    if (e) { telexMsg = "\u2716 " + e; if (/not online/.test(e)) hopOnline = false; }
    else { telexMsg = "\u2714 Telex sent to " + callsign; telexText = ""; }
  }
  $: onCpdlc = !!callsign && cp.isConnected(callsign);
  // The badges on the top line: who the pilot is talking to, natTrak status, and the datalink they can be reached on
  $: comm = ac?.Comm ?? null;
  $: atcLabel = comm ? (comm.kind === "unicom" ? "UNICOM" : (comm.by || "ATC")) + (comm.freq ? " " + comm.freq : "") : "ATC: NONE";
  $: atcClass = !comm ? "bg-blue-2 text-white" : comm.kind === "unicom" ? "bg-yellow-300 text-black" : "bg-green-400 text-black";
  $: ntStatus = (() => { ac; const d: any = dataHandler.natTrakData.get((callsign ?? "").toUpperCase()); return d && d.status ? String(d.status).toUpperCase() : ""; })();
  $: ntLabel = ntStatus ? "natTrak " + ntStatus : "natTrak: NO DATA";
  $: ntClass = ntStatus === "CLEARED" ? "bg-green-400 text-black" : ntStatus === "PENDING" ? "bg-yellow-300 text-black" : ntStatus ? "bg-blue-2 text-white" : "bg-red-600 text-white";
  $: dlLabel = onCpdlc ? "CPDLC" : hopOnline ? "TELEX" : hopUnknown ? "DATALINK UNKNOWN" : hopChecked ? "NO DATALINK" : "DATALINK...";
  $: dlClass = onCpdlc ? "bg-green-400 text-black" : hopOnline ? "bg-yellow-300 text-black" : hopChecked && !hopUnknown ? "bg-red-600 text-white" : "bg-blue-2 text-white";
  $: tabs = ([["track", trackedByMe ? "Update" : "Track"], ["transfer", "Transfer"], ["untrack", "Release Tag"], ["selcal", "SELCAL"], ["cpdlc", "CPDLC"], ...(hopOnline && !onCpdlc ? [["telex", "TELEX"]] : []), ["scratch", "Note"], ["contact", "Contact Me"], ["nt", "RCL REQ"], ["remove", "Hide"]] as [string, string][]).filter((x) => !compact || (x[0] !== "scratch" && x[0] !== "remove"));
  $: trackedByMe = !!ac && !!ac.TrackedBy && !!$session.position && String(ac.TrackedBy).toUpperCase() === $session.position.toUpperCase();
  $: trackId = ac && ac.Track ? String(ac.Track) : "";
  $: blockLevel = trackId ? (dataHandler.currentNatTracks.get(trackId)?.BlockLevel ?? "") : "";
  const BTN = "border-2 border-l-blue-6 border-t-blue-6 border-r-blue-0 border-b-blue-0 bg-blue-3 active:bg-blue-1 hover:cursor-pointer select-none";
</script>

<div class="w-full {compact ? '' : 'mb-3'} bg-blue-3 border-2 border-l-blue-10 border-t-blue-10 border-r-blue-0 border-b-blue-0 text-white font-regular" style="max-width: {compact ? 'none' : '52rem'};">
      <div class="flex flex-row justify-between items-center px-3 py-2 bg-blue-4 font-bold select-none">
        <span class="flex flex-row flex-wrap items-center gap-x-3 gap-y-1">
          <span>Aircraft menu - {callsign}<span class="ml-3 font-regular text-yellow-300">{trackId ? "Track " + trackId : "No track"}{blockLevel ? " - Block " + blockLevel : ""}</span></span>
          <span class="px-2 text-sm font-bold border border-black {atcClass}" title="Who the pilot is talking to on VATSIM">{atcLabel}</span>
          {#if ac?.VoiceMode === "text"}<span class="px-2 text-sm font-bold border border-black bg-red-600 text-white" title="/T/ in the flight plan remarks">TEXT ONLY: use CPDLC or telex, not voice</span>
          {:else if ac?.VoiceMode === "receive"}<span class="px-2 text-sm font-bold border border-black bg-orange-400 text-black" title="/R/ in the flight plan remarks">RECEIVE ONLY: hears voice, replies by text</span>{/if}
          <span class="px-2 text-sm font-bold border border-black {ntClass}" title="natTrak clearance status">{ntLabel}</span>
          <span class="px-2 text-sm font-bold border border-black {dlClass}" title="How the pilot can be reached by datalink: CPDLC, TELEX (online on Hoppie only) or none">{dlLabel}</span>
        </span>
        <button class="px-3 py-0.5 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={close}>Close</button>
      </div>
      <div class="p-3">
        <div class="flex flex-row flex-wrap items-center gap-x-2 gap-y-2 mb-4 select-none">
          {#each tabs as t}
            <span class="px-2 py-0.5 {BTN} {tab === t[0] ? 'bg-blue-1 border-l-blue-0 border-t-blue-0 border-r-blue-6 border-b-blue-6' : ''}" on:click={() => pickTab(t[0])}>{t[1]}</span>
          {/each}
          {#if voice && !compact}
            <span class="px-2 py-0.5 {BTN}" on:click={openPos}>Position reports</span>
          {/if}
          {#if !isConc && !compact}
            <span class="px-2 py-0.5 {BTN} {voice ? 'text-green-300' : ''}" title="For a flight that reports its position by voice (for example one that is not ADS equipped): type its times in and get an overdue alert" on:click={toggleVoice}>Voice reports: {voice ? "ON" : "off"}</span>
          {/if}
          {#if voiceMsg}<span class="text-xs text-yellow-300">{voiceMsg}</span>{/if}
          {#if !compact}<span class="px-2 py-0.5 {BTN}" title="Circles this aircraft in white in your EuroScope for 3 seconds" on:click={() => m.circleInEs(callsign, true)}>Highlight in EuroScope</span>{/if}
          {#if $circleNote}<span class="text-xs text-yellow-300">{$circleNote}</span>{/if}
          <span class="ml-auto" />
          {#if !compact}<span class="px-2 py-0.5 border-2 border-red-500 bg-red-700 font-bold hover:cursor-pointer {tab === 'sup' ? 'bg-red-900' : ''}" on:click={() => pickTab("sup")}>Supervisor</span>{/if}
        </div>

        {#if tab === "track"}
          <div class="flex flex-row flex-wrap items-start gap-x-4 gap-y-3">
            <button class="px-2 py-1 {BTN}" disabled={busy || !canEdit || !machToUse} title={machToUse ? "" : "Enter the Mach number first"} on:click={track}>{trackedByMe ? "Update aircraft" : "Track aircraft"}</button>
            <label class="text-sm">FL <input class="w-16 px-1 text-black" bind:value={level} on:input={scheduleAuto} on:blur={flushAuto} placeholder={ntLevel || "optional"} /></label>
            <label class="text-sm">Mach <input class="w-16 px-1 text-black placeholder:text-gray-400" bind:value={mach} on:input={scheduleAuto} on:blur={flushAuto} placeholder={ntMach || "required"} title="Required. The faint number is the Mach on natTrak and is used if you leave the box blank." /></label>
            <div class="flex flex-col items-start">
              <label class="text-sm">SELCAL <input class="w-20 px-1 text-black uppercase" maxlength="4" bind:value={selcal} on:input={scheduleAuto} on:blur={flushAuto} /></label>
              <button class="px-2 py-1 mt-2 {BTN}" disabled={busy || !canEdit || !m.validSelcal(selcal)} title="Types .selcal into EuroScope for this aircraft" on:click={() => typeIn({ type: "selcal", selcal: selcal.toUpperCase() }, m.selcalCommand(selcal))}>SELCAL Check</button>
            </div>
          </div>
          {#if trackedByMe}<div class="mt-2 text-xs text-yellow-300">FL, Mach and SELCAL save by themselves when you stop typing.</div>{/if}
        {:else if tab === "remove"}
          <div class="text-sm mb-2 text-yellow-300">Hide {callsign} from your display? Only you stop seeing it, and only for 12 hours. Nobody else is affected and EuroScope and VATSIM are not touched. To bring it back, use the Hidden list or type the callsign in Add callsign.</div>
          <button class="px-2 py-1 bg-red-700 border-2 border-red-300 font-bold" on:click={hideThis}>Yes, hide {callsign}</button>
          <button class="px-2 py-1 ml-2 {BTN}" on:click={() => pickTab("track")}>Cancel</button>
        {:else if tab === "untrack"}
          <button class="px-2 py-1 {BTN}" disabled={busy || !canEdit} on:click={untrack}>Release tag</button>
        {:else if tab === "transfer"}
          {#if controllers.length === 0}
            <div class="text-sm opacity-80">No adjacent ATC - Send to UNICOM</div>
          {:else}
            {#if ac && ac.Handoff}<div class="text-sm mb-2 {ac.Handoff.soon && String(ac.TrackedBy ?? '').toUpperCase() === ($session.position ?? '').toUpperCase() ? 'text-yellow-300 font-bold' : 'opacity-80'}">Next: {ac.Handoff.name} ({ac.Handoff.nm} nm to {ac.Handoff.fix}){ac.Handoff.unicom ? " - nobody online, send to UNICOM" : " - " + (ac.Handoff.online ?? []).map((o) => (o.code ? o.code + " " : "") + o.callsign + " " + o.frequency).join(", ")}</div>{/if}
            <select class="w-full px-1 py-0.5 text-black mb-3" bind:value={pickedCtrl}>
              <option value="">Choose controller</option>
              {#each controllers as c}
                <option value={c.callsign}>{((ac?.Handoff?.online ?? []).find((o) => o.callsign === c.callsign)?.code ?? "")} {c.callsign} {c.frequency} {c.name}</option>
              {/each}
            </select>
            <button class="px-2 py-1 {BTN}" disabled={busy || !canEdit || !pickedCtrl} on:click={transfer}>Transfer</button>
            {#if ac && ac.HandoffHeld}<div class="mt-2 text-sm text-yellow-300">Waiting for {ac.HandoffHeld.target} to accept the handoff. The pilot is sent the CPDLC "contact" message as soon as they do.</div>{/if}
            <div class="mt-2 text-xs opacity-80">Gander, Moncton, Montreal and New York accept the handoff first; the CPDLC "contact" message is only sent after that.</div>
          {/if}
        {:else if tab === "selcal"}
          <div class="flex flex-row items-center">
            <input class="w-20 px-1 mr-2 text-black uppercase" maxlength="4" bind:value={selcal} />
            <button class="px-2 py-1 mr-2 {BTN}" disabled={busy || !canEdit || !m.validSelcal(selcal)} on:click={() => typeIn({ type: "selcal", selcal: selcal.toUpperCase() }, m.selcalCommand(selcal))}>Send</button>
            <button class="px-2 py-1 mr-2 {BTN}" disabled={!m.validSelcal(selcal)} on:click={() => copy(m.selcalCommand(selcal))}>Copy .selcal</button>
            <button class="px-2 py-1 {BTN}" disabled={!canEdit} on:click={saveSelcal}>Save code</button>
          </div>
          <div class="mt-2 text-sm opacity-90">{$selcalMode === "all" ? "Send also plays the tones here and sends them on your frequency through TrackAudio." : $selcalMode === "me" ? "Send plays the tones here only (not on your frequency)." : "SELCAL tones are off."} Change this in Settings.</div>
          {#if $selcalNote}<div class="mt-1 text-sm text-yellow-300">{$selcalNote}</div>{/if}
          <button class="mt-1 px-2 py-0.5 text-sm {BTN}" on:click={() => { playSelcal(selcal, true); note = "Playing the tones here (only you hear this)."; }}>Hear the tones (only you)</button>
        {:else if tab === "scratch"}
          <div class="text-sm mb-2 opacity-90">A short note (up to 15 characters) for this aircraft. It is the EuroScope scratchpad: it shows under the tag and goes with the aircraft to the next controller.</div>
          <div class="flex flex-row items-center">
            <input class="w-40 px-1 mr-2 text-black uppercase" maxlength="15" bind:value={scratch} on:keydown={(e) => { if (e.key === "Enter") saveScratch(); }} />
            <button class="px-2 py-1 {BTN}" disabled={!canEdit} on:click={saveScratch}>Save note</button>
          </div>
        {:else if tab === "contact"}
          <div class="text-sm mb-2 opacity-90">"Send" selects {callsign} in EuroScope and runs .contactme for you. A pilot on telex is telexed as well{selcal && m.validSelcal(selcal) ? ", and the SELCAL " + selcal.toUpperCase() + " from the flight plan is called straight after (tones on your frequency as set in Settings)" : ". The flight plan has no SELCAL, so none is called"}. If you copy it instead, click the aircraft in EuroScope first, then paste the command.</div>
          <button class="px-2 py-1 mr-2 {BTN}" disabled={busy || !canEdit} on:click={contactMe}>Send</button>
          <button class="px-2 py-1 {BTN}" on:click={() => copy(m.contactMeCommand(callsign))}>Copy .contactme</button>
        {:else if tab === "sup"}
          <textarea class="w-full px-1 mb-2 text-black" rows="3" bind:value={wallopText} placeholder="Message to the supervisors" />
          <div class="flex flex-row">
            <button class="px-2 py-1 mr-2 {BTN}" on:click={() => (wallopText = m.noContactText(ac?.ContactMeFirst ?? 0))}>No Contact</button>
            <button class="px-2 py-1 border-2 border-red-500 bg-red-700 font-bold hover:cursor-pointer" disabled={!wallopText.trim()} on:click={copyWallop}>Copy .wallop</button>
          </div>
        {:else if tab === "nt"}
          <div class="text-sm mb-2 opacity-90">"Send" types it into EuroScope for you (needs Auto-type switched on in Settings). Reminds the pilot to request oceanic clearance by CPDLC or on natTrak.</div>
          <div class="flex flex-row flex-wrap">
            <button class="px-2 py-1 mr-2 mb-1 {BTN}" disabled={busy || !canEdit} on:click={() => typeIn({ type: "natmsg" }, m.natTrakCommand(callsign))}>Send</button>
            <button class="px-2 py-1 mr-2 mb-1 {BTN}" on:click={() => copy(m.natTrakCommand(callsign))}>Copy natTrak message</button>
            <button class="px-2 py-1 mr-2 mb-1 {BTN}" disabled={!canEdit} on:click={() => ntMark(true)}>I have sent it - mark with red *</button>
            {#if ac && ac.NtSent}<button class="px-2 py-1 mb-1 {BTN}" disabled={!canEdit} on:click={() => ntMark(false)}>Remove mark</button>{/if}
          </div>
        {:else if tab === "telex"}
          <div class="text-xs opacity-80 mb-1">{callsign} is online on Hoppie but not logged on to CPDLC. A plain TELEX goes to them (capital letters, numbers and . , / : + - only; long messages are split).</div>
          <textarea class="w-full text-black px-2 py-1" rows="3" maxlength="800" bind:value={telexText} placeholder="Message to the pilot"></textarea>
          <button class="px-2 py-1 mt-1 {BTN}" disabled={busy || !telexText.trim() || !canEdit} on:click={doTelex}>Send TELEX</button>
          {#if telexMsg}<div class="text-sm mt-1 {telexMsg.charAt(0) === '\u2714' ? 'text-green-300' : 'text-yellow-300'}">{telexMsg}</div>{/if}
        {:else if tab === "cpdlc"}
          {#if onCpdlc}
            <button class="px-2 py-1 {BTN}" on:click={openCpdlc}>Open CPDLC for {callsign}</button>
          {:else}
            <div class="text-sm opacity-80">{callsign} is not connected to CPDLC.</div>
          {/if}
        {/if}

        {#if selcalClash.length > 0 && (tab === "track" || tab === "selcal")}
          <div class="mt-3 p-1 text-sm text-black bg-yellow-300 border border-yellow-600">SELCAL {selcal.toUpperCase()} is identical to {selcalClash.join(", ")}. One of them needs a new SELCAL.</div>
        {/if}
        {#if selcalWarn && (tab === "track" || tab === "selcal")}
          <div class="mt-3 p-1 text-sm text-white bg-red-700 border border-red-300">{selcalWarn}</div>
        {/if}
        {#if copied}
          <div class="mt-3 p-2 border-2 border-yellow-300 bg-blue-1 text-sm">
            <div class="font-bold text-yellow-300">Message copied</div>
            <div class="font-mono my-1 break-words">{copied}</div>
            <div>Now go to EuroScope, click in the command line, paste it (Ctrl+V) and press Enter to send it.</div>
          </div>
        {/if}
        {#if !canEdit && (tab === "track" || tab === "untrack" || tab === "transfer")}
          <div class="mt-3 text-sm text-yellow-300">Sign in and choose your position to use this.</div>
        {/if}
        {#if note}<div class="mt-3 text-sm break-words {note.charAt(0) === '\u2714' ? 'text-green-300' : 'text-yellow-300'}">{note}</div>{/if}
      </div>
</div>
