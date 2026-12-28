<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import * as app from "../../typescript/fdd/app";
  import { session } from "../../typescript/fdd/session";
  // FDD for Windows: the latest FDD for Windows, the latest sector pack, the latest plugin and TrackAudio for Oceanic are required. Until all three are up to date this
  // screen covers the display and nothing else can be used. Anything that cannot be checked (offline, an older copy of the app that does not know
  // the question) does not block: only a known out-of-date version does.
  type Need = { id: "sector" | "plugin" | "oceanic" | "app"; title: string; detail: string };
  let needs: Need[] = [];
  let later: Need[] = [];            // sector pack / plugin updates that turned up while EuroScope is running (they cannot be installed until it is closed): a banner, not a block
  let firstCheck = true;
  let busy = false;
  let doing = "";
  let err = "";
  let timer: any = null;
  // The admin view (opened with the admin token, view only, no VATSIM connection) never needs the update blocks: nothing is sent from it, and it is used to look at the display
  $: admin = String($session.position ?? "").toUpperCase() === "ADMIN";
  $: if (admin && (needs.length > 0 || later.length > 0)) { needs = []; later = []; }

  async function check(): Promise<void> {
    const n: Need[] = [];
    let esRunning = false;
    try {
      const st = await app.status();
      esRunning = st.euroscope_running === true;
      if (st.sector_up_to_date === false) n.push({ id: "sector", title: "Sector pack", detail: "A newer sector pack" + (st.sector_name ? " (" + st.sector_name + ")" : "") + " is required. EuroScope must be closed." });
      if (st.dll_found && st.up_to_date === false) n.push({ id: "plugin", title: "vNAAATS plugin", detail: "Version " + (st.latest_version ?? "newer") + " is required" + ((st.stale_copies ?? 0) > 1 ? ", and " + st.stale_copies + " old copies of the plugin were found; all of them are replaced" : "") + ". EuroScope must be closed." });
    } catch (e) { /* cannot check: not blocked */ }
    try {
      const o = await app.oceanicStatus();
      if (o.supported === false || app.IS_MAC) { /* a Mac: TrackAudio for Oceanic is a Windows installer, so it is not required there */ }
      else if (!o.installed) n.push({ id: "oceanic", title: "TrackAudio for Oceanic", detail: "Everyone must use TrackAudio for Oceanic. It replaces a TrackAudio you already have and keeps your settings. TrackAudio must be closed." });
      else if (o.update_available === true) n.push({ id: "oceanic", title: "TrackAudio for Oceanic", detail: "A newer version" + (o.latest_version ? " (" + o.latest_version + ")" : "") + " is required. TrackAudio must be closed." });
    } catch (e) { /* cannot check: not blocked */ }
    const u = await app.updateCheck();
    if (u) n.push({ id: "app", title: app.APP_NAME, detail: "Version " + u.version + " is required. The app starts again by itself and your sign-in and settings are kept." });
    // Once the display has been open, an update that only turns up while EuroScope is running must not cover the screen in the middle of a control session
    // (a sector pack or plugin cannot be installed then anyway): it waits as a banner and is required again once EuroScope is closed
    const wait: Need[] = !firstCheck && esRunning ? n.filter((x) => x.id === "sector" || x.id === "plugin") : [];
    later = wait;
    needs = n.filter((x) => !wait.includes(x));
    firstCheck = false;
  }

  onMount(async () => {
    if (!app.inApp()) return;
    await app.splashDone;
    await check();
    timer = setInterval(() => { if (!busy) check(); }, 15 * 60 * 1000);
  });
  onDestroy(() => { if (timer) clearInterval(timer); });

  // The sector pack first (it holds the plugin too), then the plugin and TrackAudio, the app last (it restarts itself).
  async function go(): Promise<void> {
    busy = true; err = "";
    try {
      for (const nd of [...needs]) {
        doing = nd.title;
        if (nd.id === "sector") await app.updateSector();
        else if (nd.id === "plugin") await app.updatePlugin();
        else if (nd.id === "oceanic") { await app.oceanicInstall(); app.audioSet("trackaudio"); }
        else await app.updateInstall();
      }
    } catch (e) { err = doing + " did not update: " + app.errText(e); }
    doing = "";
    await check();
    busy = false;
  }
</script>

{#if later.length > 0 && needs.length === 0}
  <div class="fixed bottom-2 right-2 z-[80] max-w-sm bg-blue-4 border border-yellow-300 text-white text-xs p-2" role="status">
    <div class="font-bold text-yellow-300">Update waiting: {later.map((x) => x.title).join(", ")}</div>
    <div class="opacity-90">It cannot be installed while EuroScope is open. Close EuroScope after your session and update then (this screen will ask).</div>
  </div>
{/if}

{#if needs.length > 0}
  <div class="fixed inset-0 z-[90] flex items-center justify-center" style="background: rgba(11,27,48,0.97);">
    <div class="w-[30rem] max-w-full bg-blue-3 border-2 border-red-500 text-white font-regular p-4">
      <div class="text-xl font-bold mb-1">Update required</div>
      <div class="text-sm mb-3">You cannot use vNAAATS on this version. Update now?</div>
      <ul class="mb-3 space-y-2">
        {#each needs as nd}
          <li class="border border-blue-6 bg-blue-4 p-2">
            <div class="font-bold">{nd.title}</div>
            <div class="text-xs opacity-80">{nd.detail}</div>
          </li>
        {/each}
      </ul>
      {#if err}<div class="mb-2 text-sm text-yellow-300 break-words">{err}</div>{/if}
      <button class="w-full mb-2 py-2 font-bold bg-blue-10 text-black disabled:opacity-50" disabled={busy} on:click={go}>{busy ? "Updating " + doing + "..." : "Update now"}</button>
      <div class="flex gap-2">
        <button class="flex-1 py-1 text-sm border border-blue-6 bg-blue-4" disabled={busy} on:click={check}>Check again</button>
        <button class="flex-1 py-1 text-sm border border-blue-6 bg-blue-4" disabled={busy} on:click={() => app.quitApp()}>Quit {app.APP_NAME}</button>
      </div>
    </div>
  </div>
{/if}
