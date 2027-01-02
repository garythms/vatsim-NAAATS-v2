<script lang="ts">
  import SoundVolume from "./sound_volume.svelte";
  import { ms } from "../../typescript/fdd/motion";
  import { fly } from "svelte/transition";
  const halfPoint = (name: string) => name.match(/^(\d{2})(\d{2})\/(\d{2,3})$/);   // 5830/40: a half-degree track point

  import { onDestroy, onMount } from "svelte";
  import * as utils from "../../typescript/fdd/utils";
  import Button from "../../props/fdd/button.svelte";
  import FlightStrip from "../../props/fdd/flight_strip.svelte";
  import { settingsOpen } from "../../typescript/fdd/settings";
  import { reliefOpen } from "../../typescript/fdd/relief";
  import { coachOpen, coachOn, coachState } from "../../typescript/fdd/coach";
  import * as acmenu from "../../typescript/fdd/acmenu";
  import { overdueOn, playOverdueTone } from "../../typescript/fdd/alertprefs";
  import * as dataHandler from "../../typescript/fdd/data";
  import * as site from "../../typescript/site";
  import * as sess from "../../typescript/fdd/session";
  import { hidden, unhideStrip } from "../../typescript/fdd/hide";
  import * as cp from "../../typescript/fdd/cpdlc";
  import { chatStatus, startChatPolling, stopChatPolling, open as openChat, oldestUnread } from "../../typescript/fdd/chat";
  import ChatPanel from "./chat_panel.svelte";
  import * as app from "../../typescript/fdd/app";
  import * as esSel from "../../typescript/fdd/esselect";
  import { espicked, highlightAircraft } from "../../typescript/fdd/esselect";
  import VacsChip from "./vacs_chip.svelte";
  import AudioChip from "./audio_chip.svelte";
  import RclPanel from "./rcl_panel.svelte";
  import ClosePanel from "./close_panel.svelte";
  import ContactAllPanel from "./contact_all_panel.svelte";
  import HandoffPanel from "./handoff_panel.svelte";
  import ConflictAlarm from "./conflict_alarm.svelte";
  import ModernView from "./modern_view.svelte";
  import DevModal from "./dev_modal.svelte";
  import { devOpen, devLock } from "../../typescript/fdd/session";
  import config from "../../config.json";
  import { openTalker } from "../../typescript/fdd/talker";
  import { layout, chooseLayout, layoutOffered, syncDev, NEW_LAYOUT_NAME, mapFirst, serverVersion } from "../../typescript/fdd/layout";

  const { session } = sess;
  const { cpdlcStatus, cpdlcOpen, cpdlcAttention } = cp;
  const { rclPanelOpen, rclWarnLive } = sess;
  $: rclWarn = ($session.position ?? "") !== "" && ($session.position ?? "").toUpperCase() !== "OBSERVER" && $rclWarnLive ? ($rclAuto.voice ?? []).length : 0;                               // flights under 30 minutes from oceanic entry with no RCL, not yet acknowledged
  $: cpdlcUnread = cp.unreadTotal($cpdlcStatus);

  // Initialisation of data
  let isLoading: boolean = true;
  let noData: boolean = true;
  // natTrak sign-in (FDD for Windows): done from here once the controller is online on VATSIM, so natTrak sees them on the network first.
  const natApp = app.inApp();
  let natSigned = false;
  let natOld = false;                 // this copy of FDD for Windows is too old to show natTrak in its own window
  let natTimer: any = null;
  async function natCheck(): Promise<void> {
    if (natSigned || natOld) return;
    const st = await app.natTrakState();
    if (st === "old") { natOld = true; if (natTimer) clearInterval(natTimer); } else natSigned = st === "yes";
  }
  function natClick(): void {
    if (natApp && !natOld) app.natTrakWindow(!natSigned).catch(() => { natOld = true; dataHandler.openNatTrak(); });
    else dataHandler.openNatTrak();
  }
  // Closing the page (tablet / browser): ask first. FDD for Windows asks with its own box (it says the position is vacated after 3 minutes).
  let curPos: string = "";
  $: curPos = $session.position ?? "";
  function leaving(e: BeforeUnloadEvent): void {
    if (natApp || !curPos) return;
    e.preventDefault();
    e.returnValue = "Are you sure you want to quit? Your position will be vacated within 3 minutes if you do not reopen FDD and sign back in.";
  }
  onMount(async () => {
    window.addEventListener("beforeunload", leaving);
    if (natApp) { void natCheck(); natTimer = setInterval(natCheck, 2000); }
    // Bye bye homepage
    site.setSiteSection(2);

    // Start the fetcher
    dataHandler.runDataFetcher();
    cp.startCpdlcPolling();
    startChatPolling();
    esSel.startEsSelect();
    sess.refreshRclAuto();
    rclTimer = setInterval(sess.refreshRclAuto, 5000);

    // Title
    site.setTitle("Flight Data Display");

  });

  let rclTimer: any = null;
  let rclMsg: string = "";
  const { rclAuto } = sess;
  async function toggleRcl(): Promise<void> {
    rclMsg = await sess.setRclAuto(!$rclAuto.on);
    if (rclMsg) setTimeout(() => (rclMsg = ""), 6000);
  }
  onDestroy(async () => {
    stopChatPolling();
    if (typeof window !== "undefined") window.removeEventListener("beforeunload", leaving);
    if (natTimer) clearInterval(natTimer);
    if (rclTimer) clearInterval(rclTimer);
    esSel.stopEsSelect();
    // Hello homepage
    site.setSiteSection(0);
    clearInterval(dataHandler.acUpdateJob);
    clearInterval(dataHandler.tkUpdateJob);
    cp.stopCpdlcPolling();
  });

  // Track filter for the strip list (ALL TK / RR)
  let filter: string = "ALL";
  // Filter tick boxes. Nothing ticked = show everything. Different groups narrow each other (Tracked AND direction AND level);
  // within a group any ticked box counts (EB or WB, HL or LL), so EB + WB shows both directions.
  let fTrk: string = "ALL";         // ALL | MINE (tracked by me) | TRACKED (by anyone) | OTHERS (tracked by someone else) | UNTRACKED
  let fDir: string = "ALL";         // ALL | EB | WB
  let fRte: string = "ALL";         // ALL | TRACKS (not random or Tango) | RR | TANGO
  $: syncDev(!!$session.dev);
  let filtersOpen: boolean = false;
  $: filtersActive = (fTrk !== "ALL" ? 1 : 0) + (fDir !== "ALL" ? 1 : 0) + (fRte !== "ALL" ? 1 : 0);
  function typeMatch(ac: any, track: string, trk: string, dir: string, rte: string): boolean {
    const by: string = (ac.TrackedBy ?? "").toUpperCase();
    if (trk !== "ALL") {
      const me: string = ($session.position ?? "").toUpperCase();
      if (trk === "MINE" && (!me || by !== me)) return false;
      if (trk === "TRACKED" && by === "") return false;
      if (trk === "OTHERS" && (by === "" || by === me)) return false;
      if (trk === "UNTRACKED" && by !== "") return false;
    }
    if (dir === "EB" && !ac.Direction) return false;
    if (dir === "WB" && ac.Direction) return false;
    if (rte === "RR" && track !== "RR") return false;
    if (rte === "TANGO" && !dataHandler.isTangoTrack(track)) return false;
    if (rte === "TRACKS" && (track === "RR" || dataHandler.isTangoTrack(track))) return false;
    return true;
  }
  // Search, grouping and sorting
  let search: string = "";
  let groupBy: string = "TRACK";   // TRACK | ENTRY | LEVEL | DIRECTION
  // Traffic window: only flights within 60 min of the oceanic entry, until 15 min after the exit ("ALL" shows everything)
  const WIN_AHEAD: number = 60;
  const WIN_BEHIND: number = 15;   // minutes past the exit point (or the handoff) a flight stays, faded
  let windowMode: string = "WINDOW";
  try { if (localStorage.getItem("vnaaats.window") === "ALL") windowMode = "ALL"; } catch (e) { /* ignore */ }
  function setWindowMode(v: string): void { windowMode = v; try { localStorage.setItem("vnaaats.window", v); } catch (e) { /* ignore */ } }
  let sortBy: string = "DEFAULT";  // DEFAULT | ETA | CALLSIGN | LEVEL | UPDATED
  function searchMatch(ac: any, s: string): boolean {
    const q = s.trim().toUpperCase();
    if (q === "" || isPicked(ac)) return true;
    return [ac.Callsign, ac.Departure, ac.Arrival, ac.Track, ac.Entry, ac.Exit, ac.Type].some((v: string) => (v ?? "").toUpperCase().includes(q));
  }
  function sorter(by: string): (a: any, b: any) => number {
    switch (by) {
      case "ETA": return (a, b) => (a.EntryEta < 0 ? 9999 : a.EntryEta) - (b.EntryEta < 0 ? 9999 : b.EntryEta);
      case "CALLSIGN": return (a, b) => a.Callsign.localeCompare(b.Callsign);
      case "LEVEL": return (a, b) => b.AssignedLevel - a.AssignedLevel;
      case "UPDATED": return (a, b) => b.UpdatedAt - a.UpdatedAt;
      default: return () => 0;
    }
  }
  type Group = { key: string; label: string; track: string; rows: any[]; kind?: string };
  function buildGroups(_tick: number, _win: string, f: string, trk: string, dir: string, rte: string, s: string, g: string, by: string, _hid: Record<string, number>, _pick: string, _pos: string): Group[] {
    const out: Group[] = [];
    const cmp = sorter(by);
    if (g === "LEVEL") {
      const byLevel = new Map<number, any[]>();
      dataHandler.networkAircraft.forEach((m, track) => {
        for (const ac of m.values()) {
          if (!matches(ac, track, f, trk, dir, rte) || !searchMatch(ac, s)) continue;
          const k = ac.AssignedLevel > 0 ? ac.AssignedLevel : 0;
          byLevel.set(k, [...(byLevel.get(k) ?? []), ac]);
        }
      });
      [...byLevel.keys()].sort((a, b) => b - a).forEach((k) => out.push({ key: "FL" + k, label: k > 0 ? "FL" + k : "No level", track: "", kind: "LEVEL", rows: byLevel.get(k)!.sort(cmp) }));
      return out;
    }
    if (g === "DIRECTION") {
      // Westbound first, then eastbound (Direction true = eastbound)
      const byDir: Record<string, any[]> = { WB: [], EB: [] };
      dataHandler.networkAircraft.forEach((m, track) => {
        for (const ac of m.values()) {
          if (!matches(ac, track, f, trk, dir, rte) || !searchMatch(ac, s)) continue;
          byDir[ac.Direction ? "EB" : "WB"].push(ac);
        }
      });
      (["WB", "EB"] as const).forEach((k) => { if (byDir[k].length) out.push({ key: k, label: k === "WB" ? "Westbound" : "Eastbound", track: "", kind: "LEVEL", rows: byDir[k].sort(cmp) }); });
      return out;
    }
    if (g === "ENTRY") {
      const byEntry = new Map<string, any[]>();
      dataHandler.networkAircraft.forEach((m, track) => {
        for (const ac of m.values()) {
          if (!matches(ac, track, f, trk, dir, rte) || !searchMatch(ac, s)) continue;
          const k = ac.Entry || "?";
          byEntry.set(k, [...(byEntry.get(k) ?? []), ac]);
        }
      });
      [...byEntry.keys()].sort().forEach((k) => out.push({ key: k, label: k, track: "", rows: byEntry.get(k)!.sort(cmp) }));
      return out;
    }
    // NAT tracks and Concorde tracks first, then each Shanwick Tango route (T9, T13, T16, T213, T290) as its own group, then RANDOM
    const tangoGroups: Group[] = [];
    let rrGroup: Group | null = null;
    dataHandler.networkAircraft.forEach((m, track) => {
      const rows = [...m.values()].filter((ac) => isPicked(ac) || (matches(ac, track, f, trk, dir, rte) && searchMatch(ac, s))).sort(cmp);
      if (rows.length === 0) return;
      const grp: Group = { key: track, label: track != "RR" ? track : "RANDOM", track, rows };
      if (track === "RR") rrGroup = grp; else if (dataHandler.isTangoTrack(track)) tangoGroups.push(grp); else out.push(grp);
    });
    tangoGroups.sort((a, b) => (parseInt(a.track.replace(/\D/g, "")) || 0) - (parseInt(b.track.replace(/\D/g, "")) || 0));
    out.push(...tangoGroups);
    if (rrGroup) out.push(rrGroup);
    return out;
  }
  $: groups = buildGroups(tickN, windowMode, filter, fTrk, fDir, fRte, search, groupBy, sortBy, $hidden, $espicked, $session.position);
  // Flights that are on the network but not listed, and why: hidden by this person, by the Filters, or outside the time window (first reason that applies)
  $: hiddenInfo = (() => {
    const r = { usr: 0, flt: 0, win: 0 };
    if (tickN < 0) return r;
    dataHandler.networkAircraft.forEach((m, track) => m.forEach((ac: any) => {
      if (isPicked(ac) || !ac.Relevant || !utils.isRecent(ac.LastUpdated)) return;
      if ($hidden[ac.Callsign.toUpperCase()]) r.usr++;
      else if (!typeMatch(ac, track, fTrk, fDir, fRte)) r.flt++;
      else if (windowMode === "WINDOW" && !dataHandler.trafficView(ac, WIN_AHEAD, WIN_BEHIND, dataHandler.scopeForPosition($session.position)).show) r.win++;
    }));
    return r;
  })();
  $: hiddenCount = hiddenInfo.usr + hiddenInfo.flt + hiddenInfo.win;
  $: hiddenWhy = [hiddenInfo.flt ? hiddenInfo.flt + " hidden by the Filters" : "", hiddenInfo.win ? hiddenInfo.win + " outside the time window" : "", hiddenInfo.usr ? hiddenInfo.usr + " hidden by you (Hidden list)" : ""].filter(Boolean).join(", ");
  // Number of fix columns: the longest route among the shown flights and track headers, so every row lines up
  $: cols = Math.min(10, Math.max(5, ...groups.map((g) => Math.max(g.track && g.track !== "RR" ? (dataHandler.currentNatTracks.get(g.track)?.Route.length ?? 0) : 0, ...g.rows.map((r: any) => r.RouteEtas.length)))));
  $: shownCount = groups.reduce((n, g) => n + g.rows.length, 0);
  $: overdueList = $overdueOn && tickN >= 0 ? dataHandler.concOverdueList() : [];
  $: concOverdueN = overdueList.length;
  // a tone when a flight newly becomes overdue (not for the ones already overdue when the page opened)
  let overdueKnown: Set<string> | null = null;
  $: { const now = new Set(overdueList); if (overdueKnown !== null && [...now].some((c) => !overdueKnown!.has(c))) playOverdueTone(); overdueKnown = now; }
  // The alert count and Next alert only cover flights the list is showing, so there is always something to look at
  // (a flight the time window, filters, search or Hide has taken off the list does not raise one).
  $: listedCs = new Set(groups.flatMap((g: any) => g.rows.map((r: any) => String(r.Callsign).toUpperCase())));
  $: alertList = (tickN >= 0 ? [...dataHandler.conflicts.keys()] : []).filter((c) => listedCs.has(String(c).toUpperCase()));
  $: conflictCount = alertList.length;
  let alertIdx: number = 0;
  function nextAlert(): void {
    const list = alertList;
    if (list.length === 0) return;
    highlightAircraft(list[alertIdx % list.length]);
    alertIdx = (alertIdx + 1) % list.length;
  }
  let addCs: string = "";
  let addMsg: string = "";
  let addWarn: string = "";                                   // the server says this flight's filed route is not for Gander / Shanwick: add anyway?
  async function addStrip(force: boolean = false): Promise<void> {
    const cs = addCs.trim().toUpperCase();
    if (!force) addWarn = "";
    if (!cs) return;
    if ($hidden[cs]) { unhideStrip(cs); addCs = ""; addMsg = ""; dataHandler.setAsel(cs); return; }   // hidden by you earlier: just bring it back
    const have = dataHandler.getAircraft(cs);
    // Already on the list: just select it. A flight the display knows about but is keeping off your list (too far from your area, or outside
    // the time window, or one the display does not count as oceanic traffic, such as a flight in the GOTA) is added for real, so pressing Add always puts a strip on the list.
    if (have && (have.Manual || (have.Relevant && utils.isRecent(have.LastUpdated) && (windowMode !== "WINDOW" || dataHandler.trafficView(have, WIN_AHEAD, WIN_BEHIND, dataHandler.scopeForPosition($session.position)).show)))) { addCs = ""; addMsg = ""; dataHandler.setAsel(cs); return; }
    addMsg = "Adding...";
    const e = await sess.addFlight(cs, force);
    if (e.startsWith("WARN:")) { addWarn = e.slice(5); addMsg = ""; return; }
    addWarn = "";
    addMsg = e ? e : "";
    if (!e) { addCs = ""; dataHandler.setAsel(cs); }
  }
  let posMenu: boolean = false;
  // One box for search and add: Enter picks the first match; with no match, and permission to edit, it adds the callsign
  async function searchAdd(): Promise<void> {
    if (!search.trim()) return;
    addCs = search;
    await addStrip();
    if (addCs === "") search = "";
  }
  // Function keys (this window must have focus): F2 jumps to the search box with its text selected, so typing replaces it; F3 opens the strip of the aircraft that is talking, or talked last (TrackAudio)
  let searchEl: HTMLInputElement | null = null;
  let talkMsgTimer: ReturnType<typeof setTimeout> | null = null;
  function shortcutKey(e: KeyboardEvent): void {
    // the hidden way into development mode: Ctrl + Alt + Shift + D (nothing on screen mentions it; it still asks for the admin password)
    if (e.ctrlKey && e.altKey && e.shiftKey && !e.repeat && (e.key === "D" || e.key === "d" || e.code === "KeyD")) {
      e.preventDefault();
      if ($session.loggedIn && $session.position && $session.position !== "ADMIN" && !$session.dev) devOpen.set(true);
      return;
    }
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.repeat) return;
    if (e.key === "F2") {
      e.preventDefault();
      if (searchEl) { searchEl.focus(); searchEl.select(); }
    } else if (e.key === "F3") {
      e.preventDefault();                                                  // the browser's own "find next" must not open
      const m = openTalker();
      addMsg = m;
      if (talkMsgTimer) clearTimeout(talkMsgTimer);
      if (m) talkMsgTimer = setTimeout(() => { if (addMsg === m) addMsg = ""; }, 5000);
    }
  }
  function searchKey(e: KeyboardEvent): void {
    if (e.key === "Enter" && groups.length > 0 && groups[0].rows.length > 0) dataHandler.setAsel(groups[0].rows[0].Callsign);
    else if (e.key === "Enter" && sess.canEdit($session)) searchAdd();
    if (e.key === "Escape") search = "";
  }
  function setFilter(f: string): void { filter = f; }
  function resetFilters(): void { filter = "ALL"; fTrk = fDir = fRte = "ALL"; search = ""; setWindowMode("WINDOW"); groupBy = "TRACK"; sortBy = "DEFAULT"; }
  // The aircraft just clicked in EuroScope is always on the list, whatever the filters, search, window or Hide say
  function isPicked(ac: any): boolean { return !!$espicked && ac.Callsign.toUpperCase() === $espicked && !!ac.Relevant; }
  function matches(ac: any, track: string, f: string, trk: string, dir: string, rte: string): boolean {
    if (isPicked(ac)) return true;
    if (!ac.Relevant || !utils.isRecent(ac.LastUpdated)) return false;
    if ($hidden[ac.Callsign.toUpperCase()]) return false;     // hidden by this person only
    if (!typeMatch(ac, track, trk, dir, rte)) return false;
    if (windowMode === "WINDOW" && !dataHandler.trafficView(ac, WIN_AHEAD, WIN_BEHIND, dataHandler.scopeForPosition($session.position)).show) return false;
    switch (f) {
      case "RR": return track == "RR";
      default: return true;
    }
  }
  function groupHasMatch(track: string, f: string, trk: string, dir: string, rte: string): boolean {
    const m = dataHandler.networkAircraft.get(track);
    if (!m) return false;
    for (const ac of m.values()) if (matches(ac, track, f, trk, dir, rte)) return true;
    return false;
  }

  // natTrak requests box + alerts
  let tickN: number = 0;
  let pendingList: any[] = [];
  let clearedList: any[] = [];
  let alertCount: number = 0;
  let soundOn: boolean = dataHandler.soundOn;
  let visualOn: boolean = dataHandler.visualOn;
  let tone: string = dataHandler.tone;
  function refreshNatTrak(): void {
    const all: any[] = [...dataHandler.natTrakData.values()];
    pendingList = all.filter((d) => d.status === "PENDING" && !dataHandler.isNatTrakIgnored(d.callsign) && (windowMode !== "WINDOW" || dataHandler.requestWanted(d.callsign)));
    clearedList = all.filter((d) => d.status !== "PENDING").sort((a, b) => String(b.clearance_issued).localeCompare(String(a.clearance_issued)));
    alertCount = pendingList.filter((d) => dataHandler.isNatTrakAlert(d.callsign)).length;
    soundOn = dataHandler.soundOn;
    visualOn = dataHandler.visualOn;
    tone = dataHandler.tone;
    document.title = (visualOn && alertCount > 0 ? "(" + alertCount + ") " : "") + "Flight Data Display - vNAAATS";
  }
  function pickRequest(callsign: string, openWindow: boolean = false): void {
    if (openWindow) dataHandler.openNatTrakFor(callsign);
    dataHandler.ackNatTrak(callsign);
    dataHandler.setAsel(callsign);
    refreshNatTrak();
  }
  function toggleSound(): void {
    dataHandler.setSound(!dataHandler.soundOn);
    refreshNatTrak();
  }
  const circleNote = acmenu.circleNote;
  let circleOn: boolean = acmenu.circleOn;
  function toggleCircle(): void {
    acmenu.setCircle(!acmenu.circleOn);
    circleOn = acmenu.circleOn;
  }
  function toggleVisual(): void {
    dataHandler.setVisual(!dataHandler.visualOn);
    refreshNatTrak();
  }
  function changeTone(): void {
    dataHandler.cycleTone();
    refreshNatTrak();
  }

  // Externals
  $: acListKeys = [...dataHandler.networkAircraft.keys()];
  $: tmi = dataHandler.currentTMI;

  // Time string
  $: timeString = utils.parseTime(new Date());

  // DOM updater (1 second)
  setInterval(() => {
    // Reset externals
    acListKeys = [...dataHandler.networkAircraft.keys()];
    tmi = dataHandler.currentTMI;

    // natTrak requests / flashing
    tickN++;
    refreshNatTrak();

    // Update time
    timeString = utils.parseTime(new Date());

    // Handle 'loading' and 'no content'
    if (dataHandler.networkAircraft.size > 1 || dataHandler.aircraftCount > 0) {
      // tracks are downloaded so we are no longer 'loading'
      isLoading = false;
      // Re-check every tick whether any aircraft exist
      let any: boolean = false;
      dataHandler.networkAircraft.forEach(function (value, key) {
        if (value.size > 0) any = true;
      });
      noData = !any;
    }
  }, 1000);
</script>

<!-- The main flight data panel with flight strips -->
<svelte:window on:keydown={shortcutKey} />
<div class="fdd-consolas flex flex-col w-full border-b-2 border-r-2 border-blue-10">
<DevModal />
<div class="hdr flex flex-col w-full" class:hdr-compact={$mapFirst}>
  <div class="hdr-main flex flex-row flex-wrap gap-y-2 justify-around items-center w-full min-h-[3.5rem] border-blue-10 border-b-2 text-white py-3 font-regular font-light">
    <span class="hdr-v" title="Display version">{config.version}</span>
    <button class="tbtn hdr-set border border-blue-6 bg-blue-3" title="Plugin options" on:click={() => settingsOpen.set(true)}>Settings</button>
    <!-- The scale classes make this group its own layer, and the rows below come later on the page, so they would draw over the open Filters panel. While it is open the group is lifted above them. -->
    <div class="flex flex-row items-center justify-start 2xl:scale-100 xl:scale-85 {filtersOpen ? 'relative z-40' : ''}">
      <div class="px-0.5 hover:cursor-default">
        <div class="relative">
          <button class="flex items-center gap-2 2xl:h-9 xl:h-8 px-3 border-2 border-r-blue-8 border-b-blue-8 border-l-blue-0 border-t-blue-0 {filtersActive > 0 ? 'bg-blue-10 text-black font-bold' : 'bg-blue-2'}" title="Choose which flights are listed: tracking, direction, route" aria-expanded={filtersOpen} on:click={() => (filtersOpen = !filtersOpen)}>
            Filters{filtersActive > 0 ? " (" + filtersActive + ")" : ""}{hiddenInfo.flt > 0 ? " \u00b7 " + hiddenInfo.flt + " hidden" : ""} <span class="text-xs">{filtersOpen ? "▲" : "▼"}</span>
          </button>
          {#if filtersOpen}
            <div class="absolute left-0 top-full mt-1 z-40 w-72 bg-blue-2 border-2 border-blue-10 shadow-lg text-sm" role="dialog" aria-label="Filters">
              <div class="flex flex-row items-center px-3 py-1 bg-blue-3 font-bold">
                <span>Filters</span>
                <button class="ml-auto px-2 border border-blue-6 hover:bg-blue-4" on:click={() => (filtersOpen = false)}>Close</button>
              </div>
              <div class="p-3 flex flex-col gap-2">
                <label class="flex items-center justify-between gap-2" title="Which flights by who is tracking them">Tracking
                  <select class="text-black w-44" bind:value={fTrk}>
                    <option value="ALL">All flights</option>
                    <option value="MINE">Tracked by me</option>
                    <option value="TRACKED">Tracked by anyone</option>
                    <option value="OTHERS">Tracked by someone else</option>
                    <option value="UNTRACKED">Untracked</option>
                  </select>
                </label>
                <label class="flex items-center justify-between gap-2" title="Eastbound or westbound">Direction
                  <select class="text-black w-44" bind:value={fDir}>
                    <option value="ALL">Both directions</option>
                    <option value="EB">Eastbound</option>
                    <option value="WB">Westbound</option>
                  </select>
                </label>
                <label class="flex items-center justify-between gap-2" title="NAT tracks, random routings or Shanwick Tango routes">Route
                  <select class="text-black w-44" bind:value={fRte}>
                    <option value="ALL">All routes</option>
                    <option value="TRACKS">NAT tracks only</option>
                    <option value="RR">Random routings</option>
                    <option value="TANGO">Tango routes</option>
                  </select>
                </label>
                <div class="text-xs opacity-80">The choices narrow each other, so Untracked and Eastbound lists the untracked eastbound flights. The list updates as you choose and the panel stays open until you close it.</div>
                <button class="self-start px-2 py-0.5 border border-blue-6 hover:bg-blue-4" on:click={() => { fTrk = fDir = fRte = "ALL"; }}>Clear filters</button>
              </div>
            </div>
          {/if}
        </div>
      </div>
    </div>
    <div class="flex flex-row items-center justify-end 2xl:w-1/5 xl:w-1/6 2xl:scale-100 xl:scale-85 xl:ml-5">
      <div class="flex-row px-3">
        <div class="select-none flex items-center h-10 px-3 text-2xl border-2 hover:cursor-default bg-blue-2 border-r-blue-8 border-b-blue-8 border-l-blue-0 border-t-blue-0">
          {timeString}
        </div>
      </div>
      <div class="flex-row px-3">
        <div class="select-none flex items-center h-10 px-3 text-2xl border-2 hover:cursor-default bg-blue-2 border-r-blue-8 border-b-blue-8 border-l-blue-0 border-t-blue-0">
          {tmi != "" ? tmi : "000"}
        </div>
      </div>
    </div>
    <div class="flex flex-row-reverse items-center 2xl:scale-100 xl:scale-85">
      <div class="px-3" on:click={resetFilters}>
        <Button label="Default" />
      </div>
    </div>
  </div>
  <!-- row 1: who I am (a hover menu on the slim bar) -->
  <div class="hm hm-end hm-acct"><span class="hm-label">{($session.position ?? "") || "Account"} &#9662;</span><div class="hm-pop">
    <div class="hdr-ver">Display {config.version} &middot; server {$serverVersion || "?"} &middot; {tickN >= 0 ? dataHandler.relevantAircraftCount : 0} aircraft</div>
  <div class="flex flex-row flex-wrap items-center gap-x-3 gap-y-1 px-2 pt-1 w-full text-white font-regular text-sm select-none">
    <div class="relative">
      {#if $session.loggedIn && $session.position === "ADMIN"}
        <span class="font-bold text-yellow-300">Admin view, read only</span>
        <button class="ml-1 px-2 py-0 font-bold border border-blue-6 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={() => sess.logout()}>Sign out</button>
      {:else if $session.loggedIn && $session.position}
        <span class="font-bold text-green-300">{$session.position}</span> {#if $session.dev}<span class="px-1 font-bold text-black bg-yellow-300" title="Development mode is on for this sign-in">Development mode</span> <button class="px-1 underline" title="Switch development mode off" on:click={() => devLock()}>off</button>{/if}
        <button class="ml-1 px-2 py-0 font-bold border border-blue-6 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={() => (posMenu = !posMenu)} title="Change position, relief, sign out">Position &#9662;</button>
        {#if posMenu}
          <div class="fixed inset-0 z-40" on:click={() => (posMenu = false)}></div>
          <div transition:fly={{ y: -6, duration: ms(140) }} class="absolute left-0 top-full mt-1 z-50 min-w-max border-2 border-blue-10 bg-blue-2 shadow-lg">
            <div class="px-4 py-1 hover:bg-blue-10 hover:text-black hover:cursor-pointer" on:click={() => { posMenu = false; sess.choosePosition(""); }}>Change position</div>
            <div class="px-4 py-1 hover:bg-blue-10 hover:text-black hover:cursor-pointer" title="Hand all your tracked aircraft to the controller relieving you" on:click={() => { posMenu = false; reliefOpen.set(true); }}>Relief / handover</div>
            {#if $coachOn}
              <div class="px-4 py-1 hover:bg-blue-10 hover:text-black hover:cursor-pointer" title="Let an instructor watch this display and point at things on it" on:click={() => { posMenu = false; coachOpen.set(true); }}>Instructor session{$coachState.active ? " (on)" : ""}</div>
            {/if}
            <div class="px-4 py-1 hover:bg-blue-10 hover:text-black hover:cursor-pointer" on:click={() => { posMenu = false; sess.logout(); }}>Sign out</div>
          </div>
        {/if}
      {:else if $session.editing}
        <span class="opacity-70">Signed out</span>
        <span class="underline hover:cursor-pointer ml-1" on:click={() => location.reload()}>sign in</span>
      {:else}
        <span class="opacity-70">Sign-in is not switched on for this server</span>
      {/if}
    </div>
    <div class="flex-1"></div>
    {#if sess.canEdit($session) && ($session.position ?? "") !== "" && ($session.position ?? "").toUpperCase() !== "OBSERVER"}
      <button class="tbtn font-bold border border-red-400 bg-blue-3" title="Close this position with no relief: tells connected aircraft and the frequency" on:click={() => sess.closeAsk.set(true)}>Close position</button>
    {/if}
    <button class="tbtn font-bold border border-blue-6 bg-blue-3" title="Plugin options" on:click={() => settingsOpen.set(true)}>Settings</button>
  </div>
  </div></div>
  <!-- row 1b: the tools - VACS, audio, CPDLC, Auto RCL and alerts, all the same height, alerts at the right -->
  <div id="hdr-slot" class="hdr-slot"></div>
  <div id="hdr-slot-r" class="hdr-slot-r"></div>
  <div class="hdr-tools flex flex-row flex-wrap items-center gap-2 px-2 pt-1 w-full text-white font-regular text-sm select-none">
    {#if $mapFirst}
      <div class="hdr-vacs"><VacsChip /></div>
      <div class="hdr-audio"><AudioChip /></div>
      <button class="tbtn hdr-nat border border-blue-6 bg-blue-3" title="Open natTrak in its own window, as on the normal screen" on:click={natClick}>{natApp && !natOld && !natSigned ? "natTrak LOGIN" : "natTrak"}</button>
    {:else}
    <div class="hm"><span class="hm-label">Tools &#9662;</span><div class="hm-pop hm-pop-col">
      <VacsChip />
      <AudioChip />
      {#if $layout === "NEW"}
        <button class="tbtn border border-blue-6 bg-blue-3" title="Open natTrak" on:click={natClick}>{natApp && !natOld && !natSigned ? "natTrak LOGIN" : "natTrak"}</button>
      {/if}
    </div></div>
    {/if}
    <button class="tbtn border border-blue-6 bg-blue-3" title="Send a text message to everyone on your frequency (needs the vatSys bridge) and see what pilots write on it"
      on:click={() => openChat("FREQ")}>&#128251; Freq</button>
    {#if $chatStatus.total > 0}
      <button class="tbtn border border-blue-6 nt-flash text-black font-bold" title="A pilot has written to you: click to open the oldest waiting message"
        on:click={() => openChat(oldestUnread($chatStatus))}>&#128172; Pilot chat {$chatStatus.total}</button>
    {/if}
    {#if $cpdlcStatus.enabled}
      <button class="tbtn hdr-cpdlc border border-blue-6 {(cpdlcUnread > 0 || $cpdlcAttention.size > 0) && visualOn && tickN >= 0 ? 'nt-flash text-black font-bold' : 'bg-blue-3'}"
        title="Open the CPDLC panel" on:click={() => cpdlcOpen.set(!$cpdlcOpen)}><span class="inline-block w-2 h-2 rounded-full bg-green-300" title="CPDLC is online"></span>CPDLC{$cpdlcStatus.connected.length > 0 ? " [" + $cpdlcStatus.connected.length + "]" : ""}{cpdlcUnread > 0 ? " \u2709 " + cpdlcUnread : ""}{$cpdlcAttention.size > 0 ? " new logon" : ""}
      </button>
    {/if}
    <RclPanel />
    <ChatPanel />
    <ClosePanel />
    <ContactAllPanel />
    <div class="flex-1"></div>
    <HandoffPanel />
    <ConflictAlarm />
    {#if $rclAuto.typing && $rclAuto.typing.me === ($session.position ?? "").toUpperCase()}
      <div class="tbtn border border-yellow-300 text-yellow-300 font-bold" role="status"
        title="The plugin types messages into EuroScope with the keyboard. If you use the mouse or keyboard it pauses at once and carries on when you have been still for about 3 seconds.">
        {#if $rclAuto.typing.state === 1}&#9208; Paused: waiting for you to stop using the mouse and keyboard ({$rclAuto.typing.seconds} s){:else}&#9000; Sending to EuroScope {Math.min($rclAuto.typing.done + 1, $rclAuto.typing.total)} of {$rclAuto.typing.total} ({$rclAuto.typing.seconds} s): please leave the mouse and keyboard{/if}
      </div>
    {/if}
    {#if $rclAuto.sender !== "" || $rclAuto.on}
      <button class="tbtn border {rclWarn > 0 && visualOn && tickN >= 0 ? 'nt-flash text-black font-bold border-blue-6' : $rclAuto.on ? 'bg-blue-3 border-blue-6' : 'bg-blue-3 border-red-400 text-red-200'}"
        title={($rclAuto.on ? "Automatic RCL REQ is ON: flights 30 to 60 minutes from oceanic entry (or within 470 nm if they have no times) that have not asked for clearance on natTrak are sent the reminder from " + ($rclAuto.sender || "an oceanic controller's EuroScope (none online right now)") + "." : "Automatic RCL REQ is OFF.") + " Click for details and settings." + ($rclAuto.error ? " Last problem: " + $rclAuto.error : "")}
        on:click={() => rclPanelOpen.set(!$rclPanelOpen)}><span class="inline-block w-2 h-2 rounded-full {$rclAuto.on ? 'bg-green-300' : 'bg-red-400'}"></span>{rclWarn > 0 ? "\u26A0 " + rclWarn + " NO RCL" : "Auto RCL: " + ($rclAuto.on ? "ON" : "OFF") + ($rclAuto.on && $rclAuto.sender === "" ? " (no sender)" : "")}{$rclAuto.error ? " !" : ""}</button>
    {/if}
    {#if concOverdueN > 0}
      <span class="px-1 font-bold {visualOn && tickN >= 0 ? 'nt-flash text-black' : 'text-yellow-300'}" title="Flights overdue a position report (Concorde, or flights switched on for voice reports)">&#9201; {concOverdueN} overdue</span>
    {/if}
    {#if conflictCount > 0}
      <button class="tbtn border border-yellow-300 text-yellow-300 font-bold hover:bg-yellow-300 hover:text-black" title="Click to jump to the flight with a warning (click again for the next one)" on:click={nextAlert}>&#9888; {conflictCount} alert{conflictCount === 1 ? "" : "s"}</button>
    {/if}
  </div>
  <!-- row 2: how the list is shown (show, group, sort), counts, and search or add -->
  <div class="hdr-row2 flex flex-row flex-wrap items-center gap-x-3 gap-y-1 px-2 py-1 w-full border-b-2 border-blue-10 text-white font-regular text-sm select-none">
    <div class="hm"><span class="hm-label">Display &#9662;</span><div class="hm-pop hm-pop-col">
    <div class="hdr-ver">{shownCount} shown{#if hiddenCount > 0} &middot; {hiddenCount} hidden{/if}</div>
    <label title="Show flights within 60 minutes of oceanic entry, until 15 minutes after the exit (shown faded)">Show
      <select class="text-black" value={windowMode} on:change={(e) => setWindowMode(e.currentTarget.value)}>
        <option value="WINDOW">entry -60 / exit +15 min</option>
        <option value="ALL">all flights</option>
      </select>
    </label>
    {#if layoutOffered || $session.dev}
      <label title="Change how this screen is laid out">Layout
        <select class="text-black" value={$layout === "NEW" ? "NEW" : "CLASSIC"} on:change={(e) => chooseLayout(e.currentTarget.value)}>
          <option value="CLASSIC">Traditional</option>
          <option value="NEW">{NEW_LAYOUT_NAME}</option>
        </select>
      </label>
    {/if}
    <label>Group
      <select class="text-black" bind:value={groupBy}>
        <option value="TRACK">by track</option>
        <option value="ENTRY">by entry fix</option>
        <option value="LEVEL">by flight level</option>
        <option value="DIRECTION">by direction</option>
      </select>
    </label>
    <label>Sort
      <select class="text-black" bind:value={sortBy}>
        <option value="DEFAULT">newest first</option>
        <option value="ETA">entry ETA</option>
        <option value="CALLSIGN">callsign</option>
        <option value="LEVEL">level</option>
        <option value="UPDATED">last changed</option>
      </select>
    </label>
    {#if Object.keys($hidden).length > 0}
      <select class="text-black w-28" value="" on:change={(e) => { unhideStrip(e.currentTarget.value); e.currentTarget.value = ""; }} title="Strips you have hidden - pick one to bring it back">
        <option value="">Hidden ({Object.keys($hidden).length})</option>
        {#each Object.keys($hidden) as h}<option value={h}>Unhide {h}</option>{/each}
      </select>
    {/if}
    </div></div>
    <div class="flex-1"></div>
    <span class="opacity-80" title={hiddenWhy}><b>{shownCount}</b> shown{#if hiddenCount > 0} &middot; <b>{hiddenCount}</b> hidden{/if}</span>
    {#if addMsg}<span class="text-yellow-300">{addMsg}</span>{/if}
    <input class="px-2 py-0.5 w-64 text-black uppercase" placeholder={sess.canEdit($session) ? "Search or add: callsign / fix (F2)" : "Search callsign / fix (F2)"} bind:value={search} bind:this={searchEl} on:keydown={searchKey}
      title="F2 jumps here and selects what is in the box, so typing replaces it. Type to search the list. If the flight is not on the list, press Enter or Add to add a flight that is on VATSIM by its callsign." />
    {#if sess.canEdit($session)}
      <button class="px-2 py-0.5 bg-blue-3 border border-blue-6" title="Add this callsign if it is on VATSIM but not on the list" on:click={searchAdd}>{$mapFirst ? "+" : "Add"}</button>
    {/if}
  </div>
    {#if addWarn}
      <div class="px-3 py-1 border border-yellow-300 bg-blue-2 text-yellow-300 text-sm" role="alert">
        <b>{addCs.trim().toUpperCase()}:</b> {addWarn}
        <button class="ml-2 px-2 py-0.5 border border-yellow-300 text-white font-bold" on:click={() => addStrip(true)}>Add anyway</button>
        <button class="ml-1 px-2 py-0.5 border border-blue-6 text-white" on:click={() => { addWarn = ""; addCs = ""; search = ""; }}>Cancel</button>
      </div>
    {/if}
</div>
  <!-- natTrak requests: PENDING (needs action) and CLEARED. The new layout lists pending requests under Controller actions instead. -->
  {#if $layout !== "NEW"}
  <div class="flex flex-row w-full border-b-2 border-blue-10 text-white font-regular" style="height: 9.5rem; font-size: 0.8rem;">
    <div class="flex flex-col w-1/2 border-r-2 border-blue-10">
      <div class="flex flex-row justify-between px-2 py-0.5 bg-blue-3 font-bold select-none">
        <span>natTrak PENDING ({pendingList.length}) - needs action</span>
        <span class="underline text-yellow-300 hover:cursor-pointer font-bold" on:click={natClick}>{natApp && !natOld && !natSigned ? "LOGIN" : "Open natTrak"}</span>
      </div>
      {#if natApp && natOld}
        <div class="px-2 py-1 bg-red-900 text-red-100 border-b border-red-400 text-xs">This copy of the FDD app is out of date, so natTrak opens in your web browser. Install the new version to open natTrak inside the FDD: <a class="underline font-bold" href={app.APP_DOWNLOAD} on:click|preventDefault={() => app.openExternal(app.APP_DOWNLOAD)}>download FDD for Windows</a>, run it, then start the app again.</div>
      {:else if natApp && !natSigned}
        <div class="px-2 py-1 bg-yellow-900 text-yellow-100 border-b border-yellow-500 text-xs">To use natTrak within the FDD you must log in to natTrak with your VATSIM details <b>once you have connected to the network through EuroScope</b>. You must be connected to EuroScope / the VATSIM network first, before connecting to natTrak. Please click the natTrak <b>LOGIN</b> button.</div>
      {/if}
      <div class="flex-1 min-h-0 overflow-y-auto">
        {#if pendingList.length == 0}
          <div class="px-2 py-1 opacity-70 select-none">No pending requests</div>
        {/if}
        {#each pendingList as p}
          <div class="flex flex-row px-2 py-0.5 border-b border-blue-4 hover:cursor-pointer {visualOn && dataHandler.isNatTrakAlert(p.callsign) && tickN >= 0 ? 'nt-blink' : ''}"
            title="Click to open natTrak and select the aircraft"
            on:click={() => pickRequest(p.callsign, true)}>
            <div class="w-1/5 font-bold">{p.callsign}</div>
            <div class="w-1/12">{p.nat}</div>
            <div class="w-1/6">{utils.formatWaypoint(p.fix)}</div>
            <div class="w-1/6">FL{p.level}</div>
            <div class="w-1/6">M{p.mach > 0 ? "0" + p.mach : "--"}</div>
            <div class="w-1/6">{p.estimating_time}z</div>
          </div>
        {/each}
      </div>
    </div>
    <div class="flex flex-col w-1/2">
      <div class="flex flex-row justify-between px-2 py-0.5 bg-blue-3 font-bold select-none">
        <span>natTrak CLEARED ({clearedList.length})</span>
        <span class="flex flex-row gap-x-3">
          <span class="underline hover:cursor-pointer" title="Flashing strips and tab title" on:click={toggleVisual}>Visual: {visualOn ? "ON" : "OFF"}</span>
          <span class="underline hover:cursor-pointer" title="Sound when a new request arrives" on:click={toggleSound}>Audio: {soundOn ? "ON" : "OFF"}</span>
          <SoundVolume />
          <span class="underline hover:cursor-pointer" title="Clicking an aircraft here circles it in white in EuroScope for a few seconds" on:click={toggleCircle}>Circle: {circleOn ? "ON" : "OFF"}</span>
          {#if $circleNote}<span class="text-yellow-300 ml-2">{$circleNote}</span>{/if}
          <span class="underline hover:cursor-pointer" title="Change the alert sound (plays a preview)" on:click={changeTone}>Tone: {tone}</span>
        </span>
      </div>
      <div class="flex-1 min-h-0 overflow-y-auto">
        {#each clearedList as c}
          <div class="flex flex-row px-2 py-0.5 border-b border-blue-4 hover:cursor-pointer" on:click={() => pickRequest(c.callsign)}>
            <div class="w-1/5 font-bold">{c.callsign}</div>
            <div class="w-1/12">{c.nat}</div>
            <div class="w-1/6">{utils.formatWaypoint(c.fix)}</div>
            <div class="w-1/6">FL{c.level}</div>
            <div class="w-1/6">M{c.mach > 0 ? "0" + c.mach : "--"}</div>
            <div class="w-1/6">{c.clearance_issued ?? ""}</div>
          </div>
        {/each}
      </div>
    </div>
  </div>
  {/if}
  {#if $layout === "NEW"}
    <ModernView {groups} {tickN} position={$session.position ?? ""} preview={!!$session.preview} />
  {:else}
  <div
    class="flex flex-col flex-1 min-h-0 font-bitmap font-light text-lg overflow-y-scroll overflow-x-hidden"
    style="font-size: clamp(0.65rem, 1.2vw, 1.125rem);">
    <!-- Aircraft component cards -->
    {#if isLoading}
      <div class="select-none flex flex-row w-full h-full justify-items-center justify-center text-2xl my-10 hover:cursor-default">
        Loading data...
      </div>
    {:else if noData}
      <div class="select-none flex flex-row w-full h-full justify-items-center justify-center text-2xl my-10 hover:cursor-default">
        No data on remote.
      </div>
    {:else}
      {#each groups as g (g.key)}
        <div class="strip-grid w-full bg-grey-500 bg-opacity-70 select-none hover:cursor-default" style="--cols: {cols};">
          <div class="px-3 whitespace-nowrap">{g.label}</div>
          {#if g.kind === "LEVEL"}
            <div class="whitespace-nowrap" style="grid-column: 2 / span 4;">{g.rows.length} aircraft</div>
          {:else if g.track == "TANGO"}
            <div class="whitespace-nowrap overflow-hidden" style="grid-column: 4 / -1;">SHANWICK TANGO ROUTES: T9 T290 T213 T13 T16</div>
          {:else if g.track == "RR" || g.track == ""}
            <div class="whitespace-nowrap" style="grid-column: 4 / span 4;">{g.track == "RR" ? "RANDOM ROUTINGS" : "ENTRY FIX"}</div>
          {:else}
            {#if dataHandler.currentNatTracks.get(g.track).Tango}
              <div class="whitespace-nowrap overflow-hidden" style="grid-column: 2 / -1;">Tango - {dataHandler.currentNatTracks.get(g.track).Use} - {dataHandler.currentNatTracks.get(g.track).Route.map((w) => w.name).join(" ")}</div>
            {:else if dataHandler.currentNatTracks.get(g.track).Supersonic}
              <div class="whitespace-nowrap overflow-hidden" style="grid-column: 2 / -1;">Block {dataHandler.currentNatTracks.get(g.track).BlockLevel} - {dataHandler.currentNatTracks.get(g.track).Route.map((w) => w.name).join(" ")}</div>
            {:else}
            <div style="grid-column: 2 / span 3;" />
            {#each dataHandler.currentNatTracks.get(g.track).Route as waypoint}
              {#if halfPoint(waypoint.name)}
                <!-- half-degree point (5830/40): the 30 minutes sit small beside the degrees so it is as wide as 58/40 and cannot run into its neighbour -->
                <div class="whitespace-nowrap overflow-hidden">{halfPoint(waypoint.name)[1]}<span style="font-size: 0.62em; vertical-align: 0.38em; margin-left: 1px;">{halfPoint(waypoint.name)[2]}</span>/{halfPoint(waypoint.name)[3]}</div>
              {:else}
                <div class="whitespace-nowrap overflow-hidden" style={waypoint.name.length > 5 ? "font-size: 0.82em;" : ""}>{waypoint.name}</div>
              {/if}
            {/each}
            {/if}
          {/if}
        </div>
        {#each g.rows as ac (ac.Callsign)}
          <FlightStrip 
            cols={cols}
            callsign={ac.Callsign}
            type={ac.Type}
            assignedLevel={ac.AssignedLevel}
            blockLevel={dataHandler.currentNatTracks.get(ac.Track)?.BlockLevel ?? ""}
            assignedMach={ac.AssignedMach > 0 ? ac.AssignedMach : dataHandler.natTrakMach(ac.Callsign)}
            machFromNatTrak={!(ac.AssignedMach > 0) && dataHandler.natTrakMach(ac.Callsign) > 0}
            track={ac.Track}
            route={ac.Route}
            routeEtas={ac.RouteEtas}
            departure={ac.Departure}
            arrival={ac.Arrival}
            trackedBy={ac.TrackedBy}
            isEquipped={ac.IsEquipped}
            alert={visualOn && dataHandler.isNatTrakAlert(ac.Callsign) && tickN >= 0}
            rclReq={tickN >= 0 && dataHandler.isNatTrakPending(ac.Callsign)}
            ntSent={ac.NtSent}
            handoff={ac.Handoff && !ac.HandoffTo && String(ac.TrackedBy ?? "").toUpperCase() === ($session.position ?? "").toUpperCase() ? ac.Handoff : null}
            voiceMode={ac.VoiceMode ?? ""}
            cmAt={ac.ContactMeAt ?? 0}
            cmState={tickN >= 0 ? dataHandler.contactMeState(ac) : ""}
            comm={ac.Comm}
            cpdlc={ac.Cpdlc}
            chatUnread={tickN >= 0 ? ($chatStatus.unread?.[ac.Callsign] ?? 0) : 0}
            chatHistory={($chatStatus.history?.[ac.Callsign] ?? 0) > 0}
            cpdlcAlert={visualOn && (($cpdlcStatus.unread?.[ac.Callsign] ?? 0) > 0 || $cpdlcAttention.has(ac.Callsign)) && tickN >= 0}
            concOverdue={$overdueOn && visualOn && tickN >= 0 && dataHandler.concOverdueFix(ac) !== ""}
            warning={(dataHandler.conflicts.get(ac.Callsign) ?? []).join("; ")}
            warningKinds={(dataHandler.conflictKinds.get(ac.Callsign) ?? []).join(",")}
            updatedBy={ac.UpdatedBy}
            updatedAt={ac.UpdatedAt}
            direction={ac.Direction ?? false}
            tango={dataHandler.isTangoTrack(ac.Track) ? ac.Track : ""}
            faded={tickN >= 0 && windowMode === "WINDOW" && dataHandler.trafficView(ac, WIN_AHEAD, WIN_BEHIND, dataHandler.scopeForPosition($session.position)).faded}
          />
        {/each}
      {/each}
    {/if}
  </div>
  {/if}
</div>

<style>
  /* Map-first screen: the four header rows share lines and the big clock boxes shrink, so the map gets the height. */
  /* The slim bar (map screen): everything on one line. The old rows become plain groups (display: contents) and each item gets a place with `order`.
     Left: Settings, Filters, time, position, Display, Options/Fit. Right: neighbours, natTrak, VACS, RX/TX, CPDLC, the alerts, search. */
  .hdr-compact { flex-direction: row; flex-wrap: wrap; align-items: center; column-gap: 4px; row-gap: 1px; position: relative; z-index: 30; padding: 1px 4px; }
  .hdr-compact .hdr-main, .hdr-compact .hdr-tools, .hdr-compact .hdr-row2 { display: contents; }
  .hdr-compact .hdr-main :global(.h-10), .hdr-compact .hdr-main :global(button) { height: 1.5rem !important; font-size: 0.9rem !important; line-height: 1 !important; }
  .hdr-compact .hdr-main > div { transform: none !important; width: auto !important; }
  .hdr-compact .hdr-main :global(.px-3), .hdr-compact .hdr-main :global(.px-0\.5) { padding-left: 3px !important; padding-right: 3px !important; }
  .hdr-compact .hdr-main :global(.text-2xl) { font-size: 1rem !important; }
  .hm, .hm-pop { display: contents; }
  .hm-label, .hdr-ver, .hdr-v, .hdr-slot, .hdr-slot-r, .hdr-set { display: none; }
  .hdr-compact .hdr-v { display: inline-block; font-size: 0.7rem; opacity: .75; padding: 0 4px; order: 0; }
  .hdr-compact .hdr-set { display: inline-flex; order: 1; padding: 0 0.45rem !important; font-size: 0.85rem !important; }
  .hdr-compact .hdr-main > :nth-child(3) { order: 2; }                     /* Filters */
  .hdr-compact .hdr-main > :nth-child(4) { order: 3; }                     /* the time (and the TMI box, hidden) */
  .hdr-compact .hdr-main > :nth-child(4) > :nth-child(2), .hdr-compact .hdr-main > :nth-child(5) { display: none; }
  .hdr-compact .hm-acct { order: 4; }                                      /* who and which position */
  .hdr-compact .hdr-row2 > .hm { order: 5; }                               /* Display */
  .hdr-compact .hdr-slot { display: flex; align-items: center; order: 6; min-width: 0; }
  .hdr-compact .hdr-slot-r { display: flex; align-items: center; order: 8; margin-left: auto; min-width: 0; gap: 8px; }
  .hdr-compact .hdr-nat, .hdr-compact .hdr-tools > .hdr-nat { order: 9; }
  .hdr-compact .hdr-vacs { order: 9; }
  .hdr-compact .hdr-audio { order: 10; }
  .hdr-compact .hdr-cpdlc { order: 11; }
  .hdr-compact .hdr-tools > :global(*) { order: 12; }
  .hdr-compact .hdr-tools > .hdr-vacs { order: 9; }
  .hdr-compact .hdr-tools > .hdr-audio { order: 10; }
  .hdr-compact .hdr-tools > .hdr-cpdlc { order: 11; }
  .hdr-compact .hdr-tools > .flex-1, .hdr-compact .hdr-row2 > .flex-1, .hdr-compact .hdr-row2 > :global(span.opacity-80) { display: none; }
  .hdr-compact .hdr-row2 > input, .hdr-compact .hdr-row2 > button { order: 7; }
  .hdr-compact .hdr-row2 > input { width: 5rem; min-width: 4rem; height: 1.5rem; padding: 0 6px; }
  .hdr-compact :global(.nbm-t) { display: none; }
  .hdr-compact .hdr-tools :global(.w-56) { width: 5rem !important; }
  .hdr-compact .hdr-tools > :global(*), .hdr-compact .hdr-tools :global(.tbtn), .hdr-compact .hdr-tools :global(button) { font-size: 0.8rem !important; padding-left: 0.4rem; padding-right: 0.4rem; }
  .hdr-compact .hdr-tools :global(.tbtn), .hdr-compact .hdr-row2 button { height: 1.5rem; padding: 0 0.5rem; font-size: 0.85rem; }
  .hdr-compact .hm { display: block; position: relative; z-index: 30; flex: none; }
  .hdr-compact .hm:hover, .hdr-compact .hm:focus-within { z-index: 60; }
  .hdr-compact .hm-label { display: inline-flex; align-items: center; height: 1.5rem; padding: 0 10px; border: 1px solid #4a6a96; background: #1f3a5f; color: #fff; font-size: 0.85rem; cursor: default; white-space: nowrap; }
  .hdr-compact .hm:hover .hm-label, .hdr-compact .hm:focus-within .hm-label { background: #2d4a6b; }
  .hdr-compact .hm-pop { display: none; position: absolute; left: 0; top: 100%; min-width: max-content; padding: 8px 10px; background: #14263f; border: 2px solid #6f93c4; box-shadow: 0 8px 20px rgba(0, 0, 0, .55); flex-direction: column; gap: 6px; }
  .hdr-compact .hm:hover .hm-pop, .hdr-compact .hm:focus-within .hm-pop { display: flex; }
  .hdr-compact .hm-pop-col > :global(*) { margin: 0; }
  .hdr-compact .hm-pop > div { width: auto !important; padding: 2px 0 !important; border: 0 !important; }
  .hdr-compact .hdr-ver { display: block; font-size: 0.75rem; opacity: .8; padding-bottom: 4px; border-bottom: 1px solid #355883; }

  :global(.tbtn) { height: 1.75rem; display: inline-flex; align-items: center; gap: 0.4rem; padding: 0 0.75rem; line-height: 1; white-space: nowrap; }
  :global(.nt-flash) {
    animation: ntflash 1.4s ease-in-out infinite;
  }
  @keyframes -global-ntflash {
    0%, 100% { background-color: #ef4444; }
    50% { background-color: #fde047; }
  }
  /* natTrak pending request: plainly on, off, on, off (yellow with black text, then the normal strip), no colour fade */
  :global(.nt-blink) { animation: ntblink 1s steps(1, end) infinite; }
  @keyframes -global-ntblink {
    0% { background-color: #fde047; color: #000; }
    50% { background-color: transparent; }
  }
  @media (prefers-reduced-motion: reduce) { :global(.nt-flash) { animation: none; background-color: #fde047; } :global(.nt-blink) { animation: none; background-color: #fde047; color: #000; } }
</style>
