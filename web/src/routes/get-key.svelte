<script lang="ts">
  import { onMount } from "svelte";
  import * as site from "../typescript/site";
  let cid = "";
  let name = "";
  let email = "";
  let agree = false;
  let busy = false;
  let error = "";
  let result: { key: string; expires: number; cid: string } | null = null;
  let renew = false;
  let vatsim = false;                               // VATSIM sign-in is set up on this server
  let showManual = false;
  const problems: Record<string, string> = {
    blocked: "This CID is blocked. Contact info@vnaaats.com.",
    refused: "VATSIM did not accept that sign-in. Try again.",
    notlisted: "Keys are for oceanic controllers: a C1, C3, I1, I3, SUP or ADM rating, or a place on the Gander Oceanic roster (certified or student). Your VATSIM account is neither. If you think that is wrong, contact info@vnaaats.com.",
    unchecked: "The Gander Oceanic roster could not be read just now. Try again in a few minutes.",
    limit: "Too many keys have been requested from your network recently. Try again later.",
    full: "Keys cannot be issued right now. Try again later.",
  };
  onMount(async () => {
    const q = new URLSearchParams(location.search);
    renew = q.has("new");
    const c = q.get("connect");
    if (c) error = problems[c] || "That did not work. Try again.";
    const claim = q.get("claim");
    if (claim) {
      busy = true;
      try {
        const r = await fetch("/auth/claim-key", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ claim }) });
        const j = await r.json();
        if (r.ok) result = j; else error = "That key has already been shown or has timed out. Verify with VATSIM again to get a new one.";
      } catch (e) { error = "Could not reach the server"; }
      busy = false;
      history.replaceState(null, "", location.pathname);
    }
    try { vatsim = !!(await (await fetch("/auth/status")).json()).vatsim; } catch (e) { vatsim = false; }
    site.setTitle(renew ? "Request a new key" : "Get your API key");
    document.body.style.opacity = "100%";
    const m = document.createElement("meta");
    m.name = "robots";
    m.content = "noindex";
    document.head.appendChild(m);
  });
  async function verify() {
    error = "";
    busy = true;
    try {
      const r = await fetch("/auth/get-key-connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, agree }),
      });
      const j = await r.json();
      if (!r.ok) { error = j.error || "Something went wrong"; busy = false; return; }
      location.href = j.url;
    } catch (e) {
      error = "Could not reach the server";
      busy = false;
    }
  }
  async function submit() {
    error = "";
    busy = true;
    try {
      const r = await fetch("/auth/get-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cid, name, email, agree }),
      });
      const j = await r.json();
      if (!r.ok) error = j.error || "Something went wrong";
      else result = j;
    } catch (e) {
      error = "Could not reach the server";
    }
    busy = false;
  }
</script>

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-xl w-full">
    <h1 class="text-4xl font-bold mb-2">{renew ? "vNAAATS - request a new key" : "vNAAATS - get your API key"}</h1>
    {#if renew && !result}<p class="p-3 mb-4 border-2 border-blue-10 bg-blue-3">Connect to VATSIM with your own CID first (an observer connection is fine) and wait a minute, then fill in this form. Your old key stops working when the new one is issued.</p>{/if}
    <p class="opacity-80 mb-4">For all oceanic controllers: Gander Oceanic, VATSIM UK, Virtual New York ARTCC (NYACC) and any other division endorsed to control the oceanic positions. The key lasts <b>90 days</b>.</p>
    <div class="p-4 mb-4 border-2 border-red-500 bg-blue-3">
      <p class="font-bold text-lg mb-2">WARNING - authorised controllers only</p>
      <ul class="list-disc pl-5 space-y-1">
        <li>This key is for controllers who are <b>certified or endorsed</b> to control oceanic airspace. Do not request a key if you are not.</li>
        <li><b>Never</b> request a key for someone else's CID, and never share your key.</li>
        <li>Your <b>CID, email address and IP address</b> are recorded when you ask for a key.</li>
        <li>Anyone controlling an oceanic position without authorisation is <b>reported to the VATSIM supervisors</b>, and the key is blocked.</li>
        <li>The key does not open the display by itself: it opens only while you are <b>connected to VATSIM on an oceanic position</b>, as you.</li>
      </ul>
    </div>
    {#if !result}
      {#if vatsim}
        <label class="block mb-3">Email address<input class="block w-full p-2 text-black" type="email" bind:value={email} autocomplete="email" /></label>
        <label class="flex items-start gap-2 mb-4"><input class="mt-1" type="checkbox" bind:checked={agree} /> <span>I am a certified oceanic controller, this is my own CID, and I understand the warning above.</span></label>
        {#if error}<div class="p-3 mb-4 border-2 border-red-500 bg-blue-3">{error}</div>{/if}
        <button class="px-5 py-2 font-bold bg-blue-10 text-black" disabled={busy || !agree || !email} on:click={verify}>{busy ? "Please wait..." : "Verify with VATSIM and get my key"}</button>
        <p class="opacity-70 text-sm mt-2">VATSIM confirms your CID, so you do not need to be connected to the network.</p>
        {#if !showManual}<button class="mt-4 text-sm underline opacity-80" on:click={() => (showManual = true)}>Rather not sign in with VATSIM? Enter your CID instead</button>{/if}
      {/if}
      {#if !vatsim || showManual}
        <div class={vatsim ? "mt-5 pt-4 border-t border-blue-10" : ""}>
          <label class="block mb-3">VATSIM CID<input class="block w-full p-2 text-black" bind:value={cid} inputmode="numeric" autocomplete="off" /></label>
          <label class="block mb-3">Your name<input class="block w-full p-2 text-black" bind:value={name} autocomplete="name" /></label>
          {#if !vatsim}
            <label class="block mb-3">Email address<input class="block w-full p-2 text-black" type="email" bind:value={email} autocomplete="email" /></label>
            <label class="flex items-start gap-2 mb-4"><input class="mt-1" type="checkbox" bind:checked={agree} /> <span>I am a certified oceanic controller, this is my own CID, and I understand the warning above.</span></label>
            {#if error}<div class="p-3 mb-4 border-2 border-red-500 bg-blue-3">{error}</div>{/if}
          {/if}
          <button class="px-5 py-2 font-bold bg-blue-10 text-black" disabled={busy || !agree || !cid || !email} on:click={submit}>{busy ? "Please wait..." : renew ? "Request my new key" : "Get my API key"}</button>
          {#if vatsim}<p class="opacity-70 text-sm mt-2">This way you must be connected to VATSIM as that CID when you ask.</p>{/if}
        </div>
      {/if}
      <p class="opacity-70 text-sm mt-4">Gander Oceanic controllers can also get a key from their profile on the Gander Oceanic website, <a class="underline" href="https://ganderoceanic.ca/my/vnaaats">ganderoceanic.ca/my/vnaaats</a>.</p>
    {:else}
      <div class="p-4 border-2 border-blue-10 bg-blue-3 mb-4">
        <div class="mb-3"><div class="opacity-80 text-sm">Your API key (paste it into the display, or into Settings &gt; App setup in FDD for Windows)</div><div class="font-mono break-all select-all">{result.key}</div></div>
        <div class="opacity-80 text-sm">Expires {new Date(result.expires * 1000).toUTCString()}</div>
      </div>
      <p class="opacity-90">Copy it now: it is not shown again. Keep it private. If you lose it, connect to VATSIM with your own CID and ask again here for a new one.</p>
      <p class="opacity-80 mt-3 text-sm">The plugin needs it too: put it in vnaaats.cfg as key=... (FDD for Windows does this for you in Settings &gt; App setup).</p>
    {/if}
  </div>
</div>
