<script lang="ts">
  // Shown in the startup dialogs: asks for the EuroScope details (before EuroScope is opened, so they can be written
  // into its profile), then greets the controller by the time of day on this computer, with local time and UTC.
  import { onMount, onDestroy } from "svelte";
  import * as app from "../../typescript/fdd/app";
  import * as sess from "../../typescript/fdd/session";

  export let missing: boolean = false;              // true while the name or CID is still blank (the parent holds "open" back)
  export let loaded: boolean = false;
  let pf: app.ProfileInfo | null = null;
  let name = ""; let cid = ""; let rating = 4;
  let busy = false; let msg = ""; let edit = false;
  let now = Date.now();
  let timer: any = null;
  // The controller's own oceanic numbers (counted by the server against their CID once they have signed in with VATSIM).
  type Usage = { hoursMonth: number; hoursTotal: number; aircraftMonth: number; aircraftTotal: number; telexesMonth: number; telexesTotal: number;
    clearancesMonth: number; clearancesTotal: number; positions: { position: string; hours: number }[]; busiestTrack: { track: string; aircraft: number } | null;
    last: { at: number; position: string } | null; year: { since: string; hours: number; hoursAll?: number; positions: { position: string; hours: number }[] } | null; live: { aircraft: number; controllers: number } };
  let us: Usage | null = null;
  let usState: "loading" | "ok" | "signin" | "error" = "loading";
  async function loadUsage(): Promise<void> {
    try {
      const base = (((import.meta as any).env?.VITE_API_BASE) ?? "");
      let r = await fetch(base + "/usage/me", { credentials: "include" });
      const c = (pf?.certificate ?? "").replace(/\D/g, "");
      if (r.status === 401 && c) r = await fetch(base + "/usage/by-cid?cid=" + c, { credentials: "include", headers: { "X-Vnaaats-App": "1" } });   // the CID set up in FDD for Windows
      if (r.ok) { us = await r.json(); usState = "ok"; }
      else { us = null; usState = r.status === 401 ? "signin" : "error"; }
    } catch (e) { us = null; usState = "error"; }
    if (us) gander(((pf?.certificate ?? "") || $session.cid || "").replace(/\D/g, ""));
  }
  // The hours from the Gander Oceanic website's own record (public page). This computer asks for it, not the server: the website's bot
  // protection turns servers away. Anything that goes wrong leaves the numbers the server already gave.
  async function gander(c: string): Promise<void> {
    if (!c) return;
    try {
      const r = await fetch("https://ganderoceanic.ca/api/vnaaats/hours/" + c, { headers: { Accept: "application/json" } });
      if (!r.ok) return;
      const d = await r.json();
      if (us && d && typeof d.hours === "number") us = { ...us, year: { since: String(d.since || ""), hours: d.hours, hoursAll: d.hoursAll, hoursMonth: d.hoursMonth, positions: d.positions ?? [] } as any, hoursMonth: typeof d.hoursMonth === "number" ? d.hoursMonth : us.hoursMonth };
    } catch (e) { /* blocked or offline: keep what the server gave */ }
  }
  const { session } = sess;
  const hrs = (h: number) => (h < 10 ? h.toFixed(1) : Math.round(h).toString()) + " h";
  const num = (n: number) => n.toLocaleString("en-GB");
  $: shown = us ? (us.year ? us.year.positions : us.positions).slice(0, 10) : [];
  $: lastText = us?.last ? new Date(us.last.at * 1000).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) + (us.last.position ? " on " + us.last.position : "") : "None yet";

  async function load(): Promise<void> {
    try {
      pf = await app.profileGet();
      name = pf.realname; cid = pf.certificate; rating = pf.rating ?? 4;
    } catch (e) { pf = null; }
    loaded = true;
  }
  $: missing = !!pf && pf.profiles > 0 && (!pf.realname.trim() || !pf.certificate.trim());
  $: first = ((pf?.realname ?? "").trim().split(/\s+/)[0] ?? "").toLowerCase().replace(/^./, (c) => c.toUpperCase());
  $: hour = new Date(now).getHours();
  $: hello = hour < 5 ? "Good evening" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const two = (n: number) => String(n).padStart(2, "0");
  $: d = new Date(now);
  $: localT = two(d.getHours()) + ":" + two(d.getMinutes());
  $: utcT = two(d.getUTCHours()) + two(d.getUTCMinutes()) + "z";

  async function save(): Promise<void> {
    busy = true; msg = "";
    try {
      const n = await app.profileSave(name, cid, rating, "");
      await load();
      edit = false;
      msg = "Saved to " + n + " EuroScope profile" + (n === 1 ? "" : "s") + ".";
    } catch (e) { msg = "✖ " + app.errText(e); }
    busy = false;
  }
  onMount(() => { load().then(loadUsage); timer = setInterval(() => (now = Date.now()), 1000); });
  onDestroy(() => clearInterval(timer));
  const BTN = "px-3 py-1 font-bold bg-blue-10 text-black";
</script>

{#if pf && pf.profiles > 0}
  {#if !missing}
    <div class="mb-3 p-2 border border-blue-6 bg-blue-4 flex items-center justify-between gap-2">
      <div>
        <div class="font-bold">{hello}{first ? ", " + first : ""}</div>
        <div class="text-xs opacity-80">CID {pf.certificate} · <button class="underline" on:click={() => (edit = !edit)}>{edit ? "Hide details" : "Change my details"}</button></div>
      </div>
      <div class="text-right text-sm leading-tight">
        <div><span class="opacity-70 text-xs">Local</span> <b>{localT}</b></div>
        <div><span class="opacity-70 text-xs">UTC</span> <b>{utcT}</b></div>
      </div>
    </div>
  {:else}
    <div class="mb-3 p-2 border-2 border-yellow-400 text-sm">
      <b class="text-yellow-300">{hello}. Before EuroScope opens, enter your details.</b>
      <div class="opacity-80">These fill in the name and CID in EuroScope's Connect dialog (you still type your VATSIM password there). They are saved only in your EuroScope profile{pf.profiles === 1 ? "" : "s"} on this computer and are kept when the sector pack updates.</div>
    </div>
  {/if}
  {#if !missing && usState === "signin"}
    <div class="mb-3"><button class="w-full py-2 {BTN}" on:click={() => sess.vatsimLogin()}>Sign in with VATSIM</button></div>
  {:else if !missing && usState === "error"}
    <div class="mb-3 text-xs opacity-75">Your oceanic numbers could not be read right now.</div>
  {/if}
  {#if us && !missing}
    <div class="mb-3 grid grid-cols-2 gap-2 text-sm">
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Oceanic hours this month</div><div class="text-xl font-bold">{hrs(Math.max(us.hoursMonth, us.year ? us.year.hoursMonth || 0 : 0))}</div><div class="text-xs opacity-75">{us.year ? hrs(us.year.hours) + " so far in " + us.year.since.slice(0, 4) + (us.year.hoursAll != null ? " \u00b7 " + hrs(us.year.hoursAll) + " all time" : "") : hrs(us.hoursTotal) + " with FDD (VATSIM history not read)"}</div></div>
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Aircraft handled</div><div class="text-xl font-bold">{num(us.aircraftMonth)}</div><div class="text-xs opacity-75">{num(us.aircraftTotal)} in total</div></div>
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Telexes sent</div><div class="text-xl font-bold">{num(us.telexesMonth)}</div><div class="text-xs opacity-75">{num(us.telexesTotal)} in total</div></div>
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Clearances issued</div><div class="text-xl font-bold">{num(us.clearancesMonth)}</div><div class="text-xs opacity-75">{num(us.clearancesTotal)} in total</div></div>
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Time per position{us.year ? " in " + us.year.since.slice(0, 4) : ""}</div>
        <div class="text-xs leading-snug">{#each shown as p}<div class="flex justify-between"><span>{p.position}</span><b>{hrs(p.hours)}</b></div>{:else}<div class="opacity-75">None yet</div>{/each}</div></div>
      <div class="p-2 border border-blue-6 bg-blue-4"><div class="text-xs opacity-75">Busiest track you worked</div>
        <div class="text-xl font-bold">{us.busiestTrack ? "Track " + us.busiestTrack.track : "None yet"}</div>
        <div class="text-xs opacity-75">{us.busiestTrack ? us.busiestTrack.aircraft + " aircraft" : "Counting starts from your next session"}</div>
        <div class="text-xs opacity-75 mt-1">Last session: {lastText}</div></div>
      <div class="col-span-2 p-2 border border-blue-6 bg-blue-4 flex justify-between text-xs"><span><b>{us.live.aircraft}</b> aircraft in the system now</span><span><b>{us.live.controllers}</b> controllers on position</span></div>
    </div>
  {/if}
  {#if missing || edit}
    <form class="mb-3 grid gap-1 text-sm" on:submit|preventDefault={save}>
      <label>Real name <input class="w-full px-2 py-1 text-black" bind:value={name} autocomplete="off" /></label>
      <label>CID <input class="w-full px-2 py-1 text-black" bind:value={cid} inputmode="numeric" autocomplete="off" /></label>
      <label>Controller rating
        <select class="w-full px-2 py-1 text-black" bind:value={rating}>
          {#each app.RATINGS as r}<option value={r[0]}>{r[1]}</option>{/each}
        </select>
      </label>
      <button class="{BTN} mt-1" disabled={busy || !name.trim() || !cid.trim() || pf.euroscope_running}>{busy ? "Saving..." : "Save"}</button>
      {#if pf.euroscope_running}<div class="text-yellow-300">Close EuroScope first. It rewrites its profile when it closes.</div>{/if}
    </form>
  {/if}
  {#if msg}<div class="mb-2 text-sm text-yellow-300">{msg}</div>{/if}
{/if}
