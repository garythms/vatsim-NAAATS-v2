<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import * as site from "../typescript/site";
  // Hidden page for trusted instructors: not linked anywhere and not indexed. Needs the instructor password.
  let passphrase = "";
  let instructor = "";
  let cid = "";
  let name = "";
  let busy = false;
  let error = "";
  let result: { expires?: number; cid: string; hours: number; already?: boolean } | null = null;
  let left = "";
  let timer: any = null;
  onMount(() => {
    site.setTitle("Student access");
    document.body.style.opacity = "100%";
    const m = document.createElement("meta");
    m.name = "robots";
    m.content = "noindex, nofollow";
    document.head.appendChild(m);
    try { instructor = sessionStorage.getItem("vnaaats.instructor") ?? ""; } catch (e) { /* fine without it */ }
  });
  onDestroy(() => { if (timer) clearInterval(timer); });
  function tick() {
    if (!result || !result.expires) return;
    const s = Math.max(0, Math.floor(result.expires - Date.now() / 1000));
    left = s <= 0 ? "expired" : Math.floor(s / 3600) + "h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0") + "m left";
  }
  async function submit() {
    error = "";
    busy = true;
    try {
      const r = await fetch("/auth/trainee-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passphrase, instructor, cid, name }),
      });
      const j = await r.json();
      if (!r.ok) error = j.error || "Something went wrong";
      else {
        result = j;
        try { sessionStorage.setItem("vnaaats.instructor", instructor); } catch (e) { /* fine */ }
        tick();
        timer = setInterval(tick, 20000);
      }
    } catch (e) {
      error = "Could not reach the server";
    }
    busy = false;
  }
  function another() {
    result = null; cid = ""; name = ""; left = "";
    if (timer) { clearInterval(timer); timer = null; }
  }
</script>

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-xl w-full">
    <h1 class="text-4xl font-bold mb-2">vNAAATS - student access</h1>
    <p class="opacity-80 mb-6">For instructors. Lets a student who is not yet C1 and not on the roster sign in with VATSIM for <b>2 hours</b> from now. Do it on the day of the live session, shortly before it starts. The student then signs in with their own VATSIM account: there is nothing to hand over.</p>
    {#if !result}
      <label class="block mb-3">Instructor password<input class="block w-full p-2 text-black" type="password" bind:value={passphrase} autocomplete="off" /></label>
      <label class="block mb-3">Your name or CID (so we know who issued it)<input class="block w-full p-2 text-black" bind:value={instructor} autocomplete="off" /></label>
      <label class="block mb-3">Student's VATSIM CID<input class="block w-full p-2 text-black" bind:value={cid} inputmode="numeric" autocomplete="off" /></label>
      <label class="block mb-4">Student's name (optional)<input class="block w-full p-2 text-black" bind:value={name} autocomplete="off" /></label>
      {#if error}<div class="p-3 mb-4 border-2 border-red-500 bg-blue-3">{error}</div>{/if}
      <button class="px-5 py-2 font-bold bg-blue-10 text-black" disabled={busy} on:click={submit}>{busy ? "Please wait..." : "Give 2 hours of access"}</button>
    {:else}
      <div class="p-4 border-2 border-blue-10 bg-blue-3 mb-4">
        {#if result.already}
          <div class="font-bold mb-1">CID {result.cid} already has access, so nothing was changed.</div>
          <div class="opacity-90 text-sm">The student can sign in with VATSIM as normal.</div>
        {:else}
          <div class="font-bold mb-1">CID {result.cid} can now sign in with VATSIM</div>
          <div class="opacity-80 text-sm">Until {new Date((result.expires ?? 0) * 1000).toUTCString()} ({left})</div>
        {/if}
      </div>
      <p class="opacity-90 mb-4">Tell the student to open FDD for Windows and press <b>Sign in with VATSIM</b>, then connect to VATSIM on their position. After 2 hours the access ends.</p>
      <button class="px-5 py-2 font-bold bg-blue-10 text-black" on:click={another}>Give access to another student</button>
    {/if}
    <p class="mt-8 text-sm opacity-80">Want to watch a student's display live? <a class="underline" href="/instructor">Instructor session</a> (same password).</p>
  </div>
</div>
