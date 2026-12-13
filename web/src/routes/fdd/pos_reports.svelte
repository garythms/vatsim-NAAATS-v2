<script lang="ts">
  import { fade, fly } from "svelte/transition";
  import * as dataHandler from "../../typescript/fdd/data";
  import * as sess from "../../typescript/fdd/session";
  import { posOpen, nowHHMM } from "../../typescript/fdd/posreports";
  import type { Aircraft } from "../../typescript/fdd/objects";

  const { session } = sess;
  let asel: Aircraft | null = null;
  let tick: number = 0;
  let message: string = "";
  let messageOk: boolean = true;
  let timer: any;
  import { onDestroy, onMount } from "svelte";
  onMount(() => { timer = setInterval(() => { asel = dataHandler.asel ?? null; tick++; }, 500); });
  onDestroy(() => clearInterval(timer));

  $: editable = sess.canEdit($session);
  $: overdue = asel && tick >= 0 ? dataHandler.concOverdueFix(asel) : "";

  function digits(t: string): string { return (t ?? "").replace(/\D/g, ""); }

  // The new report: where (a waypoint, or coordinates such as 52/30) and the time over it. The filed route is no longer listed here.
  let rPos: string = "";
  let rAct: string = "";
  let rEst: string = "";
  async function addReport(): Promise<void> {
    if (!asel) return;
    const err = await sess.setPositionReport(asel.Callsign, rPos.trim().toUpperCase(), digits(rAct), digits(rEst));
    messageOk = err === "";
    message = err === "" ? "Report saved" : err;
    setTimeout(() => (message = ""), 5000);
    if (err === "") { rPos = ""; rAct = ""; rEst = ""; }
  }

  // The map: the filed route, where the pilot last reported, and where the system calculates the aircraft is now
  const W = 520, H = 250, PAD = 28;
  $: vm = asel && tick >= 0 ? asel.VoiceMap : null;
  $: proj = (() => {
    if (!vm) return null;
    const pts: [number, number][] = vm.route.map((p) => [p[1], p[2]] as [number, number]);
    if (vm.report) pts.push([vm.report.lat, vm.report.lon]);
    if (vm.now) pts.push([vm.now[0], vm.now[1]]);
    if (pts.length < 2) return null;
    const lat0 = pts.reduce((a, p) => a + p[0], 0) / pts.length;
    const k = Math.cos((lat0 * Math.PI) / 180);
    const xs = pts.map((p) => p[1] * k), ys = pts.map((p) => p[0]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const sc = Math.min((W - 2 * PAD) / Math.max(x1 - x0, 0.01), (H - 2 * PAD) / Math.max(y1 - y0, 0.01));
    return (lat: number, lon: number): [number, number] => [PAD + (lon * k - x0) * sc + ((W - 2 * PAD) - (x1 - x0) * sc) / 2, H - PAD - (lat - y0) * sc - ((H - 2 * PAD) - (y1 - y0) * sc) / 2];
  })();

  async function save(fix: string, field: "est" | "act", value: string): Promise<void> {
    if (!asel) return;
    const r = asel.PosReports[fix] ?? { est: "", act: "" };
    const est: string = field === "est" ? digits(value) : r.est;
    const act: string = field === "act" ? digits(value) : r.act;
    const err = await sess.editPosReport(asel.Callsign, fix, est, act);
    messageOk = err === "";
    message = err === "" ? "Saved" : err;
    setTimeout(() => (message = ""), 5000);
  }
  function onChange(e: Event, fix: string, field: "est" | "act"): void {
    save(fix, field, (e.target as HTMLInputElement).value);
  }
  function now(fix: string): void { save(fix, "act", nowHHMM()); }
  $: nextFix = asel ? asel.VoiceNextFix : "";
  $: nextI = asel && nextFix ? asel.PosFixes.findIndex((f) => f.toUpperCase() === nextFix) : -1;
  function at(ts: string): string { return ts ? ts.slice(11, 16) + "z" : ""; }
</script>

{#if $posOpen && asel && asel.VoiceReports}
  <div transition:fade={{ duration: 180 }} class="fixed inset-0 z-50 flex items-center justify-center" style="background: rgba(0,0,0,0.55);" on:click|self={() => posOpen.set(false)}>
    <div transition:fly={{ y: 24, duration: 220 }} class="w-full bg-blue-3 border-2 border-l-blue-10 border-t-blue-10 border-r-blue-0 border-b-blue-0 text-white font-regular" style="max-width: 36rem; max-height: 90vh; display: flex; flex-direction: column;">
      <div class="flex flex-row justify-between items-center px-3 py-2 bg-blue-4 font-bold select-none">
        <span>Position reports - {asel.Callsign}</span>
        <button class="px-3 py-0.5 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={() => posOpen.set(false)}>Close</button>
      </div>
      <div class="px-3 py-1 text-xs opacity-80">
        Type where the pilot reports (a waypoint such as MALOT, or coordinates such as 52/30) and the time over it, as four digits (1432). Only the latest report counts, and a new one replaces it.
        The Est is the pilot's estimate for the next fix and is optional. The tag follows the direct line to the next fix on the route and flashes red when its time passed more than 3 minutes ago with no report.
      </div>
      <div class="overflow-y-auto px-3 pb-2">
        {#if editable}
          <div class="flex flex-row items-end gap-2 py-2 border-b border-blue-6">
            <label class="text-xs font-bold">Position<br /><input class="w-32 px-1 text-black" maxlength="12" placeholder="MALOT or 52/30" bind:value={rPos} on:keydown={(e) => e.key === "Enter" && addReport()} /></label>
            <label class="text-xs font-bold">Time<br /><input class="w-16 px-1 text-black" maxlength="5" placeholder="1432" bind:value={rAct} on:keydown={(e) => e.key === "Enter" && addReport()} /></label>
            <span class="underline hover:cursor-pointer text-xs pb-1" title="Use the current time" on:click={() => (rAct = nowHHMM())}>now</span>
            <label class="text-xs font-bold">Est next fix<br /><input class="w-16 px-1 text-black" maxlength="5" placeholder="optional" bind:value={rEst} on:keydown={(e) => e.key === "Enter" && addReport()} /></label>
            <button class="px-3 py-0.5 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={addReport}>Add report</button>
          </div>
        {/if}
        {#if asel.VoiceMap && asel.VoiceMap.report}
          <div class="py-2 border-b border-blue-4">
            <div class="text-xs opacity-80">Latest report</div>
            <div class="font-bold">{asel.VoiceMap.report.pos} at {asel.VoiceMap.report.act}z
              <span class="text-xs font-regular opacity-80">{#each Object.entries(asel.PosReports) as [k, r]}{#if r.act}  entered {at(r.at)} by {r.by}{/if}{/each}</span>
            </div>
            {#if nextFix}
              <div class="flex flex-row items-center gap-2 mt-1 {overdue === nextFix && dataHandler.visualOn ? 'nt-flash text-black' : ''}">
                <span>Next fix <b>{nextFix}</b></span>
                <span class="opacity-80">Calc {nextI >= 0 ? ((asel.PosCalc[nextI] ?? "--") === "" ? "--" : asel.PosCalc[nextI]) : "--"}</span>
                <span>Est <input class="w-16 px-1 text-black" maxlength="5" value={asel.PosReports[nextFix]?.est ?? ""} disabled={!editable} on:change={(e) => onChange(e, nextFix, "est")} /></span>
              </div>
            {:else}
              <div class="mt-1 opacity-80">Past the last fix on the route.</div>
            {/if}
            {#if overdue}<div class="mt-1 text-yellow-300">A report is overdue at {overdue}.</div>{/if}
          </div>
        {:else}
          <div class="py-2 opacity-70">No report yet. Until one is entered the tag stays on the real position.</div>
        {/if}
        {#if proj && vm}
          <svg viewBox="0 0 {W} {H}" class="w-full mt-2 border border-blue-6" style="background:#0b1c2e">
            <polyline fill="none" stroke="#6b7f99" stroke-width="1.5" points={vm.route.map((p) => proj(p[1], p[2]).join(",")).join(" ")} />
            {#each vm.route as p}
              <circle cx={proj(p[1], p[2])[0]} cy={proj(p[1], p[2])[1]} r="2.5" fill={p[0] === vm.next ? "#f0e74c" : "#9db2cf"} />
              <text x={proj(p[1], p[2])[0] + 4} y={proj(p[1], p[2])[1] - 5} fill="#9db2cf" font-size="9">{p[0]}</text>
            {/each}
            {#if vm.report}
              <polygon fill="#4ade80" points={(() => { const q = proj(vm.report.lat, vm.report.lon); return `${q[0]},${q[1] - 6} ${q[0] + 6},${q[1]} ${q[0]},${q[1] + 6} ${q[0] - 6},${q[1]}`; })()} />
              <text x={proj(vm.report.lat, vm.report.lon)[0] + 8} y={proj(vm.report.lat, vm.report.lon)[1] + 14} fill="#4ade80" font-size="10" font-weight="bold">{vm.report.pos} {vm.report.act}z</text>
            {/if}
            {#if vm.now}
              <circle cx={proj(vm.now[0], vm.now[1])[0]} cy={proj(vm.now[0], vm.now[1])[1]} r="4" fill="none" stroke="#ffffff" stroke-width="2" />
              <text x={proj(vm.now[0], vm.now[1])[0] + 8} y={proj(vm.now[0], vm.now[1])[1] - 8} fill="#ffffff" font-size="10">{asel.Callsign} now</text>
            {/if}
          </svg>
          <div class="text-xs opacity-70 mt-1">Grey line: the filed route. Green: where the pilot last reported. White ring: where the system calculates the aircraft is now.</div>
        {/if}
        {#if asel.Route && asel.Route.length > 0}
          <!-- the oceanic flight plan as text, with the time at each fix (reported, else estimated) -->
          <div class="mt-2 py-2 border-t border-blue-4">
            <div class="text-xs opacity-80 mb-1">Oceanic flight plan</div>
            <div class="font-mono text-sm break-words select-text leading-relaxed">
              {#each asel.Route as fix, k}<span class="inline-block mr-3 whitespace-nowrap {fix.toUpperCase() === (nextFix ?? '').toUpperCase() ? 'text-yellow-300' : ''}"><b>{fix}</b>{#if asel.PosCalc[k] && asel.PosCalc[k] !== "--"} <span class="text-xs opacity-70">{asel.PosCalc[k]}</span>{/if}</span>{/each}
            </div>
          </div>
        {/if}
      </div>
      <div class="px-3 py-1 text-xs">
        {#if message}<span class={messageOk ? "text-green-300" : "text-yellow-300"}>{message}</span>{/if}
        {#if !editable}<span class="opacity-70">View only - sign in and pick a position to enter times</span>{/if}
      </div>
    </div>
  </div>
{/if}
