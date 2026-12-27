<script lang="ts">
  import { planEditCallsign, isNofp } from "../../typescript/fdd/planedit";
  import * as dataHandler from "../../typescript/fdd/data";
  import * as utils from "../../typescript/fdd/utils";
  import Titlebar from "../../props/fdd/titlebar.svelte";
  import TextInput from "../../props/fdd/text_input.svelte";
  import EditInput from "../../props/fdd/edit_input.svelte";
  import * as sess from "../../typescript/fdd/session";
  import type { Aircraft } from "../../typescript/fdd/objects";
  import { posOpen } from "../../typescript/fdd/posreports";

  const { session } = sess;
  $: editable = sess.canEdit($session);
  let commMsg: string = "";
  async function setComm(mode: string): Promise<void> {
    if (!editable || !asel) return;
    commMsg = await sess.setVoiceMode(asel.Callsign, mode);
  }
  let message: string = "";
  let messageOk: boolean = true;
  let messageTimer: any;

  // Route amendment. Lat/long fixes must be two numbers / two numbers (51/20), never 51N20W.
  let routeDraft: string = "";
  let routeFor: string = "";
  let routeFocus: boolean = false;
  $: if (asel && !routeFocus && (asel.Callsign !== routeFor || true)) { routeFor = asel.Callsign; routeDraft = asel.Route.filter((f: string) => f !== "AIRCRAFT").join(" "); }
  // A Tango route typed by name (T290, T9 ...) becomes its fixes (ADVAT GELPO)
  function expandTango(text: string): string {
    return text.trim().toUpperCase().split(/\s+/).map((f) => {
      const t = dataHandler.currentNatTracks.get(f);
      return t && t.Tango && t.Route.length ? t.Route.map((w) => w.name).join(" ") : f;
    }).join(" ");
  }
  // The nearest fix on the current track list, for "did you mean"
  function nearestFix(f: string): string {
    const names = new Set<string>();
    for (const t of dataHandler.currentNatTracks.values()) for (const w of t.Route) if (/^[A-Z]{3,5}$/.test(w.name)) names.add(w.name);
    const dist = (a: string, b: string): number => {
      const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
      for (let j = 1; j <= b.length; j++) d[0][j] = j;
      for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      return d[a.length][b.length];
    };
    let best = "", bd = 3;
    for (const n of names) { const x = dist(f, n); if (x < bd) { bd = x; best = n; } }
    return best;
  }
  function routeProblem(raw: string): string {
    const text = expandTango(raw);
    const fixes = text.trim().toUpperCase().split(/\s+/).filter((f) => f !== "");
    if (fixes.length === 0) return "Type the route fixes separated by spaces, e.g. 52/50 52/40";
    for (const f of fixes) {
      if (/^\d{2}(30)?\/\d{2}$/.test(f) || /^[A-Z]{3,5}$/.test(f)) continue;
      if (/\d/.test(f)) return f + " is not accepted - write latitude/longitude as two numbers / two numbers, e.g. 51/20 or 5130/20 for a half degree (not 51N20W)";
      const near = nearestFix(f);
      return f + " is not a fix name (3-5 letters, or two numbers / two numbers like 51/20)" + (near ? ". Did you mean " + near + "?" : "");
    }
    return "";
  }
  $: routeWarn = routeFocus ? routeProblem(routeDraft) : "";
  async function saveRoute(): Promise<void> {
    routeFocus = false;
    if (!asel) return;
    const bad = routeProblem(routeDraft);
    if (bad) { messageOk = false; message = bad; routeDraft = asel.Route.join(" "); return; }
    routeDraft = expandTango(routeDraft);
    if (routeDraft.trim().toUpperCase().split(/\s+/).join(" ") === asel.Route.join(" ")) return;
    const fixes: string[] = routeDraft.trim().toUpperCase().split(/\s+/);     // routes are shown in the order they are flown, whichever way the flight goes
    await save("route", fixes.join(" "));
  }

  async function save(field: string, text: string): Promise<void> {
    if (!asel) return;
    const digits = text.replace(/\D/g, "").replace(/^0+/, "");
    const changes: Record<string, string | number> = {};
    if (field === "mach") changes.mach = digits;
    else if (field === "level") changes.level = digits;
    else if (field === "entryEta") {
      if (!/^([01]\d|2[0-3])[0-5]\d$/.test(text)) { messageOk = false; message = "Type the entry time as four digits, e.g. 1435"; return; }
      changes.entryEta = text;
    } else changes[field] = text;
    const err = await sess.editFlight(asel.Callsign, changes);
    messageOk = err === "";
    message = err === "" ? (field === "route" ? "Route saved on the display. EuroScope's own flight plan is not changed." : field === "scratch" ? "Note saved - it shows under the tag in EuroScope and goes with the aircraft to the next controller" : field === "entryEta" ? "Entry time changed - the other fix times have moved with it. EuroScope is not changed." : "Saved - the plugin picks it up within a few seconds") : err;
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => (message = ""), 6000);
  }

  function hhmm(ms: number): string {
    if (!ms) return "";
    const d = new Date(ms);
    return String(d.getUTCHours()).padStart(2, "0") + String(d.getUTCMinutes()).padStart(2, "0") + "z";
  }
  const names: Record<string, string> = { assignedLevel: "FL", assignedMach: "Mach", track: "Track", selcal: "SELCAL", scratch: "Note", route: "Route", state: "State" };
  function lastChange(ac: Aircraft): string {
    const h = ac.History?.length ? ac.History[ac.History.length - 1] : null;
    if (!h) return "";
    return Object.entries(h.changes).filter(([k]) => k !== "route").map(([k, v]) => (names[k] ?? k) + " " + (v[0] === "" || v[0] == null ? "-" : v[0]) + "\u2192" + (v[1] === "" ? "-" : v[1])).join(", ");
  }

  // Who has the aircraft: the tracking controller's callsign, else who the pilot is tuned to on VATSIM; red = UNICOM or nobody
  function trackedByBox(ac: Aircraft): { text: string; fore: string; back: string } {
    if (ac.TrackedBy && ac.TrackedBy !== "NATTRAK") return { text: ac.TrackedBy, fore: "text-black", back: "bg-green-400" };
    const c = ac.Comm;
    if (c && c.kind === "oceanic") return { text: c.by, fore: "text-black", back: "bg-green-400" };
    if (c && c.kind === "domestic") return { text: c.by, fore: "text-black", back: "bg-green-200" };
    if (c && c.kind === "unicom") return { text: "UNICOM", fore: "text-white", back: "bg-red-600" };
    return { text: "NONE", fore: "text-white", back: "bg-red-600" };
  }
  $: trackedBy = asel ? trackedByBox(asel) : { text: "", fore: "text-white", back: "" };

  // Externals
  let asel: Aircraft;
  $: asel = dataHandler.asel;

  // Component updater (50ms)
  setInterval(() => {
    asel = dataHandler.asel;
  }, 50);
</script>

<div
  class="flex flex-col w-full overflow-y-auto overflow-x-hidden border-2 border-l-blue-0 border-t-blue-0 border-r-blue-10 border-b-blue-10"
  style="min-height: 33.3333%; flex-shrink: 0;">
  <Titlebar
    label="Flight Plan - {asel == null ? 'No selection' : asel.Cpdlc ? '[' + asel.Callsign + ']' : asel.Callsign}"/>
  {#if asel != null}
    {#each dataHandler.conflicts.get(asel.Callsign) ?? [] as w, wi}
      {#if (dataHandler.conflictKinds.get(asel.Callsign) ?? [])[wi] === "selcal"}
        <div class="flex flex-row items-center px-3 py-1 w-full bg-fuchsia-700 text-white font-bold text-sm leading-tight border-b-2 border-b-fuchsia-900" role="alert">
          <span class="mr-2 px-1 text-xs bg-white text-fuchsia-800">SELCAL</span><span>{w}</span>
        </div>
      {:else}
        <div class="flex flex-row items-center px-3 py-1 w-full bg-yellow-300 text-black font-bold text-sm leading-tight border-b-2 border-b-yellow-600" role="alert">
          <span class="mr-2 text-lg">&#9888;</span><span>{w}</span>
        </div>
      {/if}
    {/each}
    <div class="flex flex-row flex-wrap items-center gap-2 px-3 py-1 w-full border-b-2 border-b-blue-0 text-sm">
      <span class="font-bold">Pilot comms</span>
      <select class="px-1 py-0.5 text-black" disabled={!editable} value={asel.VoiceMode === "text" ? "text" : asel.VoiceMode === "receive" ? "receive" : "voice"}
        title="How this pilot communicates. The flight plan remarks /T/ (text only) and /R/ (receive only) set it automatically; change it here if the pilot filed it wrong or switches during the flight."
        on:change={(e) => setComm(e.currentTarget.value)}>
        <option value="voice">Voice</option>
        <option value="receive">Receive only (/r)</option>
        <option value="text">Text only (/t)</option>
      </select>
      {#if asel.VoiceModeSet}
        <span class="text-yellow-300">set here{asel.VoiceModePlan ? " (flight plan: " + (asel.VoiceModePlan === "text" ? "/T/" : "/R/") + ")" : ""}</span>
        <button class="px-2 py-0.5 border border-blue-6 bg-blue-3" disabled={!editable} on:click={() => setComm("")}>Use the flight plan</button>
      {:else if asel.VoiceMode}
        <span class="opacity-80">from the flight plan</span>
      {/if}
      {#if commMsg}<span class="text-yellow-300">{commMsg}</span>{/if}
    </div>
    <div
      class="flex flex-row flex-wrap gap-y-1 items-center justify-start px-3 py-2 border-b-2 w-full border-b-blue-0">
      <TextInput
        label={"ACID"}
        identifier={"acid"}
        width={"w-20"}
        value={asel.Callsign}
        isDisabled={true}
      />
      {#if asel.Direction !== undefined && asel.Direction !== null}
        <span class="ml-2 mr-1 px-2 py-0.5 self-end mb-1 text-xs font-bold border-2 {asel.Direction ? 'bg-blue-10 text-black border-blue-10' : 'bg-yellow-300 text-black border-yellow-300'}" title={asel.Direction ? "Eastbound: the route is shown in the order it is flown, west to east" : "Westbound: the route is shown in the order it is flown, east to west"}>{asel.Direction ? "EASTBOUND \u2192" : "\u2190 WESTBOUND"}</span>
      {/if}
      <div class="relative" title={isNofp(asel.Type) ? "No aircraft type - click to open the flight plan" : ""}>
        <TextInput
          label={"Type"}
          identifier={"type"}
          width={"w-14"}
          value={asel.Type}
          isDisabled={true}
          backColour={isNofp(asel.Type) ? "border-yellow-300" : ""}
        />
        {#if isNofp(asel.Type)}
          <span class="absolute inset-0 hover:cursor-pointer" style="top: 1.25rem;" on:click={() => planEditCallsign.set(asel.Callsign)} />
        {/if}
      </div>
      <TextInput
        label={"Depart"}
        identifier={"depart"}
        width={"w-14"}
        value={asel.Departure}
        isDisabled={true}
      />
      <TextInput
        label={"Dest"}
        identifier={"dest"}
        width={"w-14"}
        value={asel.Arrival}
        isDisabled={true}
      />
      <EditInput
        label={"Entry"}
        width={"w-16"}
        value={dataHandler.entryClock(asel)}
        maxlength={4}
        editable={editable && !asel.VoiceReports && dataHandler.entryClock(asel) !== ""}
        onCommit={(t) => save("entryEta", t)}
      />
      <TextInput
        label={"ATC"}
        identifier={"trackedby"}
        width={"w-20"}
        value={trackedBy.text}
        inputForeColour={trackedBy.fore}
        backColour={trackedBy.back}
        isDisabled={true}
      />
    </div>
    <div class="flex flex-row items-top justify-start">
      <div class="flex flex-row flex-wrap gap-y-1 items-start py-1.5 pl-2 justify-start w-full">
        <EditInput
          label={"Spd"}
          width={"w-20"}
          value={"M" + String(asel.AssignedMach > 0 ? asel.AssignedMach : (dataHandler.natTrakMach(asel.Callsign) || asel.AssignedMach)).padStart(3, "0")}
          {editable}
          onCommit={(t) => save("mach", t)}
        />
        <EditInput
          label={"FL"}
          width={"w-20"}
          value={asel.AssignedLevel.toString()}
          maxlength={5}
          {editable}
          onCommit={(t) => save("level", t)}
        />
        <TextInput
          label={"Datalink"}
          identifier={"datalink"}
          width={"w-32"}
          value={asel.Cpdlc ? "Logged on" : "Not logged on"}
          inputForeColour={"text-black"}
          backColour={asel.Cpdlc ? "bg-green-400" : "bg-red-500 bg-opacity-50"}
          isDisabled={true}
        />
      </div>
    </div>
    <div class="flex flex-row flex-wrap gap-y-1 items-top pt-1 px-1 ml-1 justify-start">
      <div class="flex flex-col px-2 relative" style="flex: 1 1 100%; min-width: 0;">
        <label class="font-regular font-bold text-sm">Route (edit)</label>
        <input id="route-edit" class="h-6 px-1 text-base font-bitmap uppercase {editable ? 'bg-blue-1 text-yellow-300' : 'bg-blue-2 text-white'} border-2 border-l-blue-0 border-t-blue-0 border-r-blue-6 border-b-blue-6 focus:outline-none {routeWarn ? 'border-red-500' : 'focus:border-green-300'}"
          disabled={!editable} bind:value={routeDraft} on:focus={() => (routeFocus = true)} on:blur={saveRoute}
          on:keydown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { routeFocus = false; routeDraft = asel.Route.join(" "); e.currentTarget.blur(); } }} />
        {#if routeWarn}<div class="absolute z-30 top-full left-2 mt-0.5 p-1 w-72 font-regular text-xs text-white bg-red-700 border border-red-300">{routeWarn}</div>{/if}
      </div>
      <EditInput
        label={"Note"}
        width={"w-28"}
        value={asel.Scratch ?? ""}
        maxlength={15}
        allowEmpty={true}
        {editable}
        onCommit={(t) => save("scratch", t)}
      />
      <EditInput
        label={"SELCAL"}
        width={"w-16"}
        value={asel.Selcal ?? ""}
        maxlength={5}
        {editable}
        onCommit={(t) => save("selcal", t)}
      />
      <EditInput
        label={"Tck"}
        width={"w-10"}
        value={asel.Track}
        maxlength={3}
        {editable}
        onCommit={(t) => save("track", t)}
      />
    </div>
    <div class="flex flex-row items-top pt-0.5 w-full justify-self-start">
      <TextInput
        identifier={"level"}
        value={asel.IsEquipped ? "AGCS EQUIPPED" : "NON COMPLIANT"}
        isDisabled={true}
        widthWhole={"w-full"}
      />
    </div>
    <div class="px-3 pt-0.5 text-xs font-regular text-white leading-tight">
      {#if asel.VoiceReports}
        <button class="px-2 py-0.5 mb-0.5 font-bold border border-blue-6 {dataHandler.concOverdueFix(asel) !== '' && dataHandler.visualOn ? 'nt-flash text-black' : 'bg-blue-3'}"
          on:click={() => posOpen.set(true)}>Position reports{dataHandler.concOverdueFix(asel) !== "" ? " - OVERDUE at " + dataHandler.concOverdueFix(asel) : ""}</button>
      {/if}
      {#if message}
        <div class={messageOk ? "text-green-300" : "text-yellow-300"}>{message}</div>
      {/if}
      {#if asel.ContactMeAt && Date.now() - asel.ContactMeAt < 4 * 3600000}
        <div class={dataHandler.contactMeState(asel) === "red" ? "text-red-400 font-bold" : dataHandler.contactMeState(asel) === "yellow" ? "text-yellow-300" : "opacity-80"}
             title="Turns red after 20 minutes if nobody is tracking the flight and it is still in oceanic airspace">
          Contact me sent at {hhmm(asel.ContactMeAt)} ({Math.max(0, Math.floor((Date.now() - asel.ContactMeAt) / 60000))} min ago){dataHandler.contactMeState(asel) === "red" ? " - no track after 20 min" : ""}
        </div>
      {/if}
      {#if asel.UpdatedBy}
        <div class="opacity-80" title="Who last changed level, Mach, track, SELCAL or route">
          Last change {hhmm(asel.UpdatedAt)} by {asel.UpdatedBy}{lastChange(asel) ? " - " + lastChange(asel) : ""}
        </div>
      {/if}
      {#if !editable && $session.editing}
        <div class="opacity-60">View only - sign in and pick a position to edit</div>
      {/if}
    </div>
  {/if}
</div>
