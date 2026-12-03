<script lang="ts">
  import { onDestroy } from "svelte";
  import { fade, fly } from "svelte/transition";
  import * as c from "../../typescript/fdd/coach";
  import * as sess from "../../typescript/fdd/session";

  const { coachState, coachOpen, coachOn, coachPrefill, overlay } = c;
  const { session } = sess;

  let code = "";
  let error = "";
  let busy = false;
  let canvas: HTMLCanvasElement;
  let raf = 0;
  let started = false;

  async function startUp(): Promise<void> {
    await c.refreshEnabled();
    if (!$coachOn) return;
    await c.resume();
    if ($coachPrefill && !$coachState.active) { code = $coachPrefill; coachOpen.set(true); }
    coachPrefill.set("");
  }
  // wait until the student is signed in: joining needs their FDD session
  $: if ($session.loggedIn && !started) { started = true; void startUp(); }

  $: if ($coachOpen) { error = ""; if ($coachState.active) code = ""; }

  async function doJoin(): Promise<void> {
    busy = true; error = "";
    error = await c.join(code);
    busy = false;
    if (!error) { coachOpen.set(false); code = ""; }
  }

  // ---- the instructor's pointer and highlights, drawn on a canvas so nothing in the page itself changes ----
  const PTR_HOLD = 3000;        // the pointer disappears this long after the instructor stops moving
  const PING_HOLD = 6000;
  function draw(now: number): void {
    if (!canvas) { raf = 0; return; }
    if (!$coachState.active) {                       // nothing running: clear once and stop drawing, so everyone else pays nothing
      const g0 = canvas.getContext("2d");
      if (g0) g0.clearRect(0, 0, canvas.width, canvas.height);
      raf = 0;
      return;
    }
    raf = requestAnimationFrame(draw);
    const w = window.innerWidth, h = window.innerHeight, dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    const g = canvas.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    overlay.pings = overlay.pings.filter((p) => now - p.at < PING_HOLD);
    for (const p of overlay.pings) {
      const age = now - p.at, x = p.x * w, y = p.y * h;
      const fadeOut = age > PING_HOLD - 800 ? (PING_HOLD - age) / 800 : 1;
      g.globalAlpha = fadeOut;
      g.lineWidth = 4; g.strokeStyle = "#facc15";
      g.beginPath(); g.arc(x, y, 26 + 3 * Math.sin(age / 180), 0, Math.PI * 2); g.stroke();
      for (let k = 0; k < 2; k++) {
        const t = ((age + k * 550) % 1100) / 1100;
        g.globalAlpha = fadeOut * (1 - t) * 0.8; g.lineWidth = 3;
        g.beginPath(); g.arc(x, y, 26 + t * 50, 0, Math.PI * 2); g.stroke();
      }
    }
    const p = overlay.ptr;
    if (p && now - p.at < PTR_HOLD) {
      const x = p.x * w, y = p.y * h;
      g.globalAlpha = now - p.at > PTR_HOLD - 500 ? (PTR_HOLD - (now - p.at)) / 500 : 1;
      g.fillStyle = "#facc15"; g.strokeStyle = "#000"; g.lineWidth = 2;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x, y + 20); g.lineTo(x + 5, y + 15); g.lineTo(x + 10, y + 25); g.lineTo(x + 14, y + 23); g.lineTo(x + 9, y + 14); g.lineTo(x + 16, y + 14); g.closePath(); g.fill(); g.stroke();
      g.font = "bold 12px sans-serif";
      const label = $coachState.instructor || "Instructor";
      const tw = g.measureText(label).width;
      g.fillStyle = "#facc15"; g.fillRect(x + 18, y + 20, tw + 10, 18);
      g.fillStyle = "#000"; g.fillText(label, x + 23, y + 33);
    }
    g.globalAlpha = 1;
  }
  $: if ($coachState.active && !raf && canvas) raf = requestAnimationFrame(draw);
  onDestroy(() => { if (raf) cancelAnimationFrame(raf); });

  function mins(exp: number): string {
    const m = Math.max(0, Math.round((exp * 1000 - Date.now()) / 60000));
    return m >= 60 ? Math.floor(m / 60) + "h " + (m % 60) + "m" : m + " min";
  }
</script>

<!-- drawn above everything, never takes a click -->
<canvas bind:this={canvas} class="fixed inset-0 pointer-events-none" style="z-index: 90; width: 100vw; height: 100vh;"></canvas>

{#if $coachState.active}
  <div class="fixed left-1/2 top-0 flex flex-row items-center gap-3 px-3 py-0.5 text-sm text-black font-web bg-yellow-300 border-2 border-t-0 border-black" style="transform: translateX(-50%); z-index: 85;">
    <span class="font-bold">&#9679; Instructor {$coachState.instructor} {$coachState.watching ? "is watching your screen" : "is connected, waiting for them to open the page"}</span>
    <span class="opacity-70 hidden md:inline">ends in {mins($coachState.expires)}</span>
    <button class="px-2 font-bold border-2 border-black bg-white hover:bg-black hover:text-yellow-300" on:click={() => c.leave()}>Stop sharing</button>
  </div>
{/if}

{#if $coachState.note}
  <div transition:fly={{ y: 20, duration: 200 }} class="fixed left-1/2 bottom-6 max-w-xl px-4 py-2 text-white font-web bg-blue-2 border-2 border-yellow-300 shadow-lg" style="transform: translateX(-50%); z-index: 85;">
    <div class="text-xs text-yellow-300 font-bold mb-0.5">Instructor {$coachState.instructor}</div>
    <div>{$coachState.note}</div>
    <button class="mt-1 text-xs underline opacity-80" on:click={() => coachState.update((s) => ({ ...s, note: "" }))}>Dismiss</button>
  </div>
{/if}

{#if !$coachState.active && $coachState.ended}
  <div transition:fade={{ duration: 150 }} class="fixed left-1/2 top-0 flex flex-row items-center gap-3 px-3 py-0.5 text-sm text-white font-web bg-blue-3 border-2 border-t-0 border-blue-10" style="transform: translateX(-50%); z-index: 85;">
    <span>{$coachState.ended}</span>
    <button class="px-2 font-bold border border-blue-6 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={() => coachState.update((s) => ({ ...s, ended: "" }))}>OK</button>
  </div>
{/if}

{#if $coachOpen}
  <div transition:fade={{ duration: 180 }} class="fixed inset-0 z-40 flex items-center justify-center bg-black bg-opacity-60" on:click|self={() => coachOpen.set(false)}>
    <div transition:fly={{ y: 24, duration: 220 }} class="w-full max-w-md bg-blue-2 border-2 border-blue-10 text-white font-web">
      <div class="flex flex-row justify-between items-center px-3 py-1 bg-blue-3 font-bold">
        <span>Instructor session</span>
        <button class="px-3 py-0.5 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={() => coachOpen.set(false)}>Close</button>
      </div>
      {#if $coachState.active}
        <div class="m-3 text-sm">
          You are sharing your screen with instructor <b>{$coachState.instructor}</b>. They can see this display and point at things on it. They cannot click or type for you.
        </div>
        <div class="px-3 pb-3"><button class="px-3 py-1 font-bold bg-red-700 border-2 border-red-300" on:click={() => { coachOpen.set(false); c.leave(); }}>Stop sharing</button></div>
      {:else}
        <div class="m-3 text-sm">
          Type the code your instructor gave you. Your instructor will then be able to <b>see this flight data display</b> while you use it, and point at things on it.
          They cannot click or type for you. A yellow bar shows at the top while they are watching, and you can press <b>Stop sharing</b> at any time.
        </div>
        <form class="px-3 pb-3 flex flex-row gap-2" on:submit|preventDefault={doJoin}>
          <input class="flex-1 px-2 py-1 text-black font-mono text-xl tracking-widest uppercase" maxlength="12" placeholder="CODE" bind:value={code} autocomplete="off" autocapitalize="characters" spellcheck="false" />
          <button class="px-4 py-1 font-bold bg-blue-10 text-black" type="submit" disabled={busy || code.trim().length < 4}>{busy ? "Joining..." : "Join"}</button>
        </form>
        {#if error}<div class="mx-3 mb-3 text-yellow-300 text-sm">{error}</div>{/if}
      {/if}
    </div>
  </div>
{/if}
