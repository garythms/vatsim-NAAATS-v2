<script lang="ts">
  import { onMount } from "svelte";
  import * as app from "../../typescript/fdd/app";
  import { setFddClient, finishClient } from "../../typescript/fdd/client";

  // The first screen of the FDD for Windows: which radar client do you use?  vatSys is shown with a COMING SOON banner.
  // It is switched on for people who know the way in: press Ctrl+D, then left-click the vatSys logo. Nothing on the screen gives this away.
  const KEY = "vnaaats.clientSeen";
  const ARM_MS = 15000;
  let show = false;
  let armed = 0;

  function choose(c: "euroscope" | "vatsys"): void {
    setFddClient(c);
    show = false;
    finishClient();
  }

  function keydown(e: KeyboardEvent): void {
    if (!show) return;
    if ((e.ctrlKey || e.metaKey) && (e.key === "d" || e.key === "D")) {
      e.preventDefault();
      armed = Date.now();
    }
  }

  function vatsysLogo(): void {
    if (armed && Date.now() - armed < ARM_MS) { armed = 0; choose("vatsys"); }
  }

  onMount(async () => {
    if (!app.inApp() || app.IS_MAC) { finishClient(); return; }
    await app.welcomeDone;
    let seen = false;
    try { seen = sessionStorage.getItem(KEY) === "1"; sessionStorage.setItem(KEY, "1"); } catch (e) { /* show it */ }
    if (seen) { finishClient(); return; }
    show = true;
  });
</script>

<svelte:window on:keydown={keydown} />

{#if show}
  <div class="cc-root fixed inset-0 z-[75] flex flex-col items-center justify-center text-white select-none" role="dialog" aria-label="Choose your radar client">
    <div class="cc-title">Which version do you want to use?</div>
    <div class="cc-sub">Choose the radar client you control with.</div>
    <div class="cc-cards">
      <button class="cc-card" on:click={() => choose("euroscope")}>
        <svg class="cc-logo" viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="48" fill="none" stroke="#7cc4ff" stroke-width="4" />
          <circle cx="60" cy="60" r="30" fill="none" stroke="#7cc4ff" stroke-width="2" opacity="0.6" />
          <line x1="60" y1="8" x2="60" y2="112" stroke="#7cc4ff" stroke-width="2" opacity="0.6" />
          <line x1="8" y1="60" x2="112" y2="60" stroke="#7cc4ff" stroke-width="2" opacity="0.6" />
          <circle cx="82" cy="40" r="4" fill="#fb923c" />
        </svg>
        <div class="cc-name">EuroScope</div>
        <div class="cc-desc">The usual, well-known scope, adapted for use with vNAAATS.</div>
      </button>

      <div class="cc-card cc-soon" aria-disabled="true">
        <!-- svelte-ignore a11y-click-events-have-key-events -->
        <svg class="cc-logo cc-vatsys" viewBox="0 0 120 120" on:click={vatsysLogo} aria-label="vatSys">
          <circle cx="60" cy="60" r="48" fill="#0e2340" stroke="#4ade80" stroke-width="4" />
          <path d="M60 60 L60 14 A46 46 0 0 1 100 37 Z" fill="#4ade80" opacity="0.35" />
          <line x1="60" y1="60" x2="60" y2="14" stroke="#4ade80" stroke-width="3" />
          <circle cx="82" cy="78" r="4" fill="#fb923c" />
          <circle cx="40" cy="44" r="3" fill="#e8f1fb" />
        </svg>
        <div class="cc-name">vatSys</div>
        <div class="cc-desc">A more realistic experience.</div>
        <div class="cc-banner">COMING SOON</div>
      </div>
    </div>
  </div>
{/if}

<style>
  .cc-root { background: radial-gradient(ellipse at center, #12294a 0%, #0b1b30 60%, #050d19 100%); font-family: Consolas, "Lucida Console", "DejaVu Sans Mono", monospace; }
  .cc-title { font-size: 1.9rem; font-weight: 700; }
  .cc-sub { margin-top: 0.4rem; opacity: 0.75; }
  .cc-cards { margin-top: 2rem; display: flex; gap: 1.5rem; flex-wrap: wrap; justify-content: center; }
  .cc-card { position: relative; overflow: hidden; width: 17rem; padding: 1.4rem 1.2rem 1.6rem; border: 2px solid #2d4a6b; background: #173258; color: #fff; text-align: center; }
  button.cc-card { cursor: pointer; }
  button.cc-card:hover { background: #26446b; border-color: #7cc4ff; }
  .cc-logo { width: 7rem; height: 7rem; margin: 0 auto; display: block; }
  .cc-name { margin-top: 0.8rem; font-size: 1.4rem; font-weight: 700; }
  .cc-desc { margin-top: 0.4rem; font-size: 0.95rem; opacity: 0.85; min-height: 3rem; }
  .cc-soon { cursor: default; }
  .cc-soon .cc-logo, .cc-soon .cc-name, .cc-soon .cc-desc { opacity: 0.55; }
  .cc-banner { position: absolute; left: -3.2rem; top: 2.4rem; width: 16rem; transform: rotate(-32deg); background: #f5c518; color: #111; font-weight: 800; letter-spacing: 0.12em; padding: 0.3rem 0; text-align: center; box-shadow: 0 2px 6px rgba(0, 0, 0, 0.5); pointer-events: none; }
</style>
