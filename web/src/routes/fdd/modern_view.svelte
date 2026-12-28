<script lang="ts">
  // Modern view: the same flights, filters, window and Hide as the classic list, laid out as
  // lanes on a time axis, a short "Controller actions" list and compact strips for the flights you track.
  // Clicking anything selects the flight exactly like clicking a classic strip, so the flight menu,
  // natTrak panel and every action on the right work as before. Nothing here sends anything by itself.
  import * as dataHandler from "../../typescript/fdd/data";
  import { hideStrip } from "../../typescript/fdd/hide";
  import { circleInEs } from "../../typescript/fdd/acmenu";
  import FlightPlan from "./flight_plan.svelte";
  import NatTrakData from "./nattrak_data.svelte";
  import Situation from "./situation.svelte";

  export let groups: any[] = [];
  export let tickN: number = 0;
  export let position: string = "";

  const AX0 = -15;      // minutes before now at the left edge of the time axis
  const AX1 = 75;       // minutes ahead at the right edge
  const NAME_W = 132;   // width of the lane name column

  type Item = {
    ac: any; cs: string; lane: string; m: number; past: boolean; tone: string; label: string; why: string; q: number; mine: boolean; tracked: boolean;
  };
  const TONE: Record<string, string> = { ok: "#3FD0C0", wait: "#F2B24C", alert: "#FF6B5E", hand: "#6AA5FF", idle: "#93A4B3" };

  let clicked: string = "";
  // The map is for the admin view only for now: nobody else gets the tab, and a saved "map" choice is ignored for them.
  $: isAdmin = position.toUpperCase() === "ADMIN";
  let view: string = "lanes";           // "lanes" (tracks on a time axis) or "map" (situation display)
  try { view = localStorage.getItem("vnaaats.mv.view") === "map" ? "map" : "lanes"; } catch (e) { /* storage blocked */ }
  $: if (!isAdmin && view === "map") view = "lanes";
  function setView(v: string): void { view = v; try { localStorage.setItem("vnaaats.mv.view", v); } catch (e) { /* not saved */ } }
  let axisW: number = 600;

  function pick(cs: string): void {
    clicked = cs;
    if (dataHandler.isNatTrakAlert(cs)) dataHandler.openNatTrakFor(cs);   // same as clicking a flashing classic strip
    dataHandler.ackNatTrak(cs);
    dataHandler.setAsel(cs);
    circleInEs(cs);
  }

  function derive(ac: any): Item {
    const cs: string = String(ac.Callsign);
    const sp = dataHandler.etaSpan(ac);
    const tb: string = String(ac.TrackedBy ?? "");
    const tracked: boolean = tb !== "" && tb.toUpperCase() !== "NATTRAK";
    const mine: boolean = tracked && position !== "" && tb.toUpperCase() === position.toUpperCase();
    const warn: string[] = dataHandler.conflicts.get(cs) ?? [];
    const cm: string = dataHandler.contactMeState(ac);
    let tone = "idle", label = "No request yet", why = "No clearance request yet.", q = -1;
    if (warn.length > 0) { tone = "alert"; label = "Check this"; why = warn.join("; "); q = 0; }
    else if (cm === "red") { tone = "alert"; label = "Contact Me"; why = "Contact Me sent over 20 minutes ago and nobody is tracking it."; q = 1; }
    else if (dataHandler.isNatTrakPending(cs)) { tone = "wait"; label = "Waiting on clearance"; why = "Clearance requested on natTrak. Check it, then send it."; q = 2; }
    else if (ac.HandoffHeld) { tone = "hand"; label = "Handoff"; why = "Handoff held until " + (ac.HandoffHeld.target ?? "the receiving controller") + " accepts it."; q = 3; }
    else if (cm === "yellow") { tone = "wait"; label = "Contact Me sent"; why = "Contact Me sent. Waiting for the pilot to call."; q = 4; }
    else if (tracked) { tone = "ok"; label = "Tracked"; why = "Tracked by " + tb + "."; }
    else if (ac.NtSent) { tone = "idle"; label = "Reminder sent"; why = "Reminder sent. Waiting for the pilot to request clearance."; }
    const track: string = String(ac.Track ?? "") === "" ? "RR" : String(ac.Track);
    return { ac, cs, lane: track, m: sp ? sp.entry : 0, past: !!sp && sp.exit < 0, tone, label, why, q, mine, tracked };
  }

  $: items = (() => {
    if (tickN < 0) return [] as Item[];
    const seen = new Set<string>();
    const out: Item[] = [];
    for (const g of groups) for (const ac of g.rows) { const k = String(ac.Callsign); if (!seen.has(k)) { seen.add(k); out.push(derive(ac)); } }
    return out;
  })();

  $: selCs = (clicked, tickN, String(dataHandler.asel?.Callsign ?? ""));

  $: queue = items.filter((i) => i.q >= 0).sort((a, b) => a.q - b.q || a.m - b.m);
  $: strips = items.filter((i) => (position !== "" ? i.mine : i.tracked)).sort((a, b) => a.m - b.m);

  function laneName(id: string): { name: string; route: string } {
    if (id === "RR") return { name: "Random routes", route: "Own routing" };
    const t: any = dataHandler.currentNatTracks.get(id);
    const route: string = t ? t.Route.map((w: any) => w.name).slice(0, 4).join(" ") : "";
    return { name: (dataHandler.isTangoTrack(id) ? "Tango " : "NAT ") + id, route };
  }
  function pillText(i: Item): string {
    if (i.past) return "out";
    if (i.m < AX0) return "in ocean";
    return (i.m >= 0 ? "+" : "") + Math.round(i.m) + "m";
  }
  function pillW(i: Item): number { return 26 + (i.cs.length + pillText(i).length) * 7; }

  $: lanes = (() => {
    const W: number = Math.max(200, axisW);
    const by = new Map<string, Item[]>();
    for (const i of items) { if (!by.has(i.lane)) by.set(i.lane, []); by.get(i.lane)!.push(i); }
    const ids = [...by.keys()].sort((a, b) => (a === "RR" ? 1 : b === "RR" ? -1 : a.localeCompare(b)));
    return ids.map((id) => {
      const list = by.get(id)!.map((i) => ({ i, w: pillW(i), x0: Math.max(0, Math.min(1, (i.m - AX0) / (AX1 - AX0))) * W })).sort((a, b) => a.x0 - b.x0);
      const ends: number[] = [];
      const placed = list.map(({ i, w, x0 }) => {
        const x = Math.max(0, Math.min(x0, W - w - 4));
        let r = 0;
        while (r < ends.length && ends[r] + 4 > x) r++;
        ends[r] = x + w;
        return { i, x, r };
      });
      return { id, ...laneName(id), placed, h: Math.max(40, ends.length * 28 + 12) };
    });
  })();

  const ticks: number[] = [-15, 0, 15, 30, 45, 60, 75];
</script>

<div class="mv">
  <aside class="mv-left" aria-label="Controller actions">
    <div class="mv-cap">Controller actions <span class="mv-badge">{queue.length}</span></div>
    {#if queue.length === 0}
      <div class="mv-empty">Nothing needs you right now.</div>
    {/if}
    {#each queue as i (i.cs)}
      <div class="mv-card {selCs === i.cs ? 'on' : ''}" role="button" tabindex="0" on:click={() => pick(i.cs)} on:keydown={(e) => { if (e.key === "Enter") pick(i.cs); }}>
        <div class="mv-row"><b class="mv-cs">{i.cs}</b><span class="mv-lbl" style="color:{TONE[i.tone]}">{i.label}</span></div>
        <div class="mv-why">{i.why}</div>
        <button class="mv-x" title="Hide this flight from your list for 12 hours" on:click|stopPropagation={() => hideStrip(i.cs)}>Hide</button>
      </div>
    {/each}
  </aside>

  <div class="mv-mid">
  {#if isAdmin}
  <div class="mv-views" role="tablist" aria-label="View">
    <button class="mv-vb {view === 'lanes' ? 'on' : ''}" role="tab" aria-selected={view === "lanes"} on:click={() => setView("lanes")}>Tracks and time</button>
    <button class="mv-vb {view === 'map' ? 'on' : ''}" role="tab" aria-selected={view === "map"} on:click={() => setView("map")}>Map</button>
  </div>
  {/if}
  {#if isAdmin && view === "map"}
  <section class="mv-map" aria-label="Situation display">
    <Situation {items} {selCs} {tickN} onPick={pick} />
  </section>
  {:else}
  <section class="mv-lanes" aria-label="Tracks">
    <div class="mv-cap">Tracks · time to oceanic entry <span class="mv-sub">{items.length} flights</span></div>
    <div class="mv-ticks"><div class="mv-nm"></div><div class="mv-axis" bind:clientWidth={axisW}>
      {#each ticks as t}<span style="left:{((t - AX0) / (AX1 - AX0)) * 100}%">{t === 0 ? "now" : t > 0 ? "+" + t : t}</span>{/each}
    </div></div>
    {#if lanes.length === 0}
      <div class="mv-empty">No flights in this window.</div>
    {/if}
    {#each lanes as l (l.id)}
      <div class="mv-lane">
        <div class="mv-nm"><b>{l.name}</b><small>{l.route}</small></div>
        <div class="mv-tr" style="height:{l.h}px">
          <div class="mv-now" style="left:{((0 - AX0) / (AX1 - AX0)) * 100}%"></div>
          {#each l.placed as p (p.i.cs)}
            <button class="mv-pill {selCs === p.i.cs ? 'sel' : ''}" style="left:{p.x}px;top:{6 + p.r * 28}px;{p.i.past ? 'opacity:.45;' : ''}" title="{p.i.cs} · {p.i.label}" on:click={() => pick(p.i.cs)}>
              <i class="mv-dot" style="background:{TONE[p.i.tone]}"></i><span>{p.i.cs}</span><em>{pillText(p.i)}</em>
            </button>
          {/each}
        </div>
      </div>
    {/each}
  </section>
  {/if}

  <section class="mv-strips" aria-label="Tracked">
    <div class="mv-cap">{position !== "" ? "Tracked by " + position : "Tracked"} <span class="mv-sub">{strips.length} flights</span></div>
    {#if strips.length === 0}
      <div class="mv-empty">Nothing is tracked right now.</div>
    {/if}
    {#each strips as i (i.cs)}
      <div class="mv-strip {selCs === i.cs ? 'sel' : ''}" role="button" tabindex="0" on:click={() => pick(i.cs)} on:keydown={(e) => { if (e.key === "Enter") pick(i.cs); }}>
        <i class="mv-band" style="background:{TONE[i.tone]}"></i>
        <b class="mv-cs">{i.cs}</b>
        <span>{i.ac.Type}</span>
        <span class="mv-mono">{i.ac.AssignedLevel > 0 ? "FL" + i.ac.AssignedLevel : "-"}{i.ac.AssignedMach > 0 ? " M." + i.ac.AssignedMach : ""}</span>
        <span>{i.lane === "RR" ? "Random route" : (dataHandler.isTangoTrack(i.lane) ? "Tango " : "NAT ") + i.lane}</span>
        <span>{i.ac.Entry ?? ""} · {i.past ? "out" : i.m < 0 ? Math.round(-i.m) + " min ago" : "in " + Math.round(i.m) + " min"}</span>
        <span class="mv-st" style="color:{TONE[i.tone]}">{i.label}</span>
        <button class="mv-x" title="Hide this flight from your list for 12 hours" on:click|stopPropagation={() => hideStrip(i.cs)}>Hide</button>
      </div>
    {/each}
  </section>
  </div>

  <aside class="mv-right" aria-label="Flight menu">
    <FlightPlan />
    <NatTrakData />
  </aside>
</div>

<style>
  .mv { display: flex; flex-direction: row; gap: 0; flex: 1; min-height: 0; padding: 0; background: #0E1318; color: #E6EDF3; font-family: Inter, system-ui, sans-serif; font-size: 13px; overflow: hidden; }
  .mv-cap { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: #93A4B3; margin-bottom: 4px; }
  .mv-sub { font-weight: 400; letter-spacing: 0; text-transform: none; margin-left: 8px; }
  .mv-badge { margin-left: 6px; border-radius: 999px; background: #3A1F1E; color: #FF9A90; padding: 0 8px; }
  .mv-empty { border: 1px solid #243039; background: #151C23; border-radius: 8px; padding: 8px 12px; color: #B7C4CF; }
  .mv-left { flex: 0 0 250px; padding: 8px; border-right: 1px solid #243039; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
  .mv-mid { flex: 1 1 0; min-width: 0; padding: 8px; display: flex; flex-direction: column; gap: 8px; overflow: hidden; }
  .mv-right { flex: 0 0 38%; max-width: 560px; min-width: 340px; border-left: 1px solid #243039; overflow-y: auto; display: flex; flex-direction: column; background: #10171D; }
  .mv-card { position: relative; border: 1px solid #243039; background: #151C23; border-radius: 10px; padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 4px; }
  .mv-card.on { border-color: #E6EDF3; background: #1B262E; }
  .mv-row { display: flex; justify-content: space-between; align-items: baseline; }
  .mv-card .mv-why { white-space: normal; flex: none; }
  .mv-card .mv-x { align-self: flex-start; }
  .mv-views { display: flex; gap: 6px; }
  .mv-vb { border: 1px solid #243039; background: #151C23; color: #B7C4CF; border-radius: 6px; padding: 2px 12px; cursor: pointer; font-size: 12px; }
  .mv-vb.on { background: #E6EDF3; color: #0E1318; font-weight: 600; }
  .mv-map { flex: 1 1 60%; min-height: 280px; display: flex; border: 1px solid #243039; border-radius: 8px; overflow: hidden; }
  .mv-lanes { flex: 0 1 auto; min-height: 90px; max-height: 62%; overflow-y: auto; display: flex; flex-direction: column; gap: 5px; }
  .mv-strips { flex: 1 1 0; min-height: 60px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; }
  .mv-strip { display: flex; align-items: center; gap: 10px; border: 1px solid #243039; background: #151C23; border-radius: 8px; padding: 5px 10px; cursor: pointer; white-space: nowrap; overflow: hidden; }
  .mv-strip.sel { border-color: #E6EDF3; background: #1B262E; }
  .mv-strip { padding: 0 10px 0 0; min-height: 30px; }
  .mv-band { align-self: stretch; width: 6px; flex: none; }
  .mv-cs { font-family: 'JetBrains Mono', ui-monospace, monospace; font-weight: 500; min-width: 74px; }
  .mv-mono { font-family: 'JetBrains Mono', ui-monospace, monospace; }
  .mv-lbl { font-weight: 600; font-size: 12px; }
  .mv-why { color: #B7C4CF; overflow: hidden; text-overflow: ellipsis; flex: 1; min-width: 0; }
  .mv-st { margin-left: auto; font-weight: 600; font-size: 12px; }
  .mv-strip span { color: #B7C4CF; overflow: hidden; text-overflow: ellipsis; }
  .mv-x { border: 1px solid #33424D; background: transparent; color: #93A4B3; border-radius: 6px; padding: 0 8px; font-size: 11px; cursor: pointer; margin-left: 0; }
  .mv-x:hover { background: #243039; color: #E6EDF3; }
  .mv-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex: none; }
  .mv-ticks { display: flex; height: 16px; }
  .mv-ticks .mv-nm { flex: 0 0 132px; border: 0; }
  .mv-axis { flex: 1; position: relative; }
  .mv-axis span { position: absolute; transform: translateX(-50%); font-size: 11px; color: #93A4B3; font-family: 'JetBrains Mono', ui-monospace, monospace; }
  .mv-lane { display: flex; border: 1px solid #243039; border-radius: 10px; background: #121A20; overflow: hidden; flex: none; }
  .mv-nm { flex: 0 0 132px; padding: 5px 10px; border-right: 1px solid #243039; overflow: hidden; display: flex; flex-direction: column; }
  .mv-nm small { font-size: 11px; color: #93A4B3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .mv-tr { flex: 1; position: relative; min-width: 0; }
  .mv-now { position: absolute; top: 0; bottom: 0; width: 2px; background: #F2B24C; opacity: .7; }
  .mv-pill { position: absolute; display: flex; align-items: center; gap: 6px; height: 24px; padding: 0 9px; border-radius: 999px; background: #1B262E; border: 1px solid #2E3D48; color: #E6EDF3; white-space: nowrap; cursor: pointer; font-size: 12px; }
  .mv-pill.sel { background: #26343E; border-color: #E6EDF3; }
  .mv-pill span { font-family: 'JetBrains Mono', ui-monospace, monospace; font-weight: 500; }
  .mv-pill em { font-style: normal; color: #93A4B3; }
</style>
