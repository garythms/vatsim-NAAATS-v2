<script lang="ts">
  import Seo from "../props/seo.svelte";
  import { onMount } from "svelte";
  import * as site from "../typescript/site";
  onMount(() => {
    site.setTitle("Get access");
    document.body.style.opacity = "100%";
  });
</script>

<Seo title="How to get access" description="How to get access to vNAAATS: free for certified oceanic controllers, with a personal key from the Gander Oceanic website." path="/access" />

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-2xl w-full">
    <p class="mb-4"><a class="underline opacity-80" href="/">&larr; Homepage</a></p>
    <h1 class="text-4xl font-bold mb-2">vNAAATS - how to get access</h1>
    <p class="opacity-80 mb-6">The Flight Data Display (FDD), FDD for Windows and the EuroScope plugin are for oceanic controllers. You sign in with your VATSIM account, and the display opens while you are connected to VATSIM on an oceanic position. There is no password to remember, and nobody has to approve you each time.</p>

    <h2 class="text-2xl font-bold mb-2">Who can have access</h2>
    <div class="p-4 mb-4 border-2 border-red-500 bg-blue-3">
      <p class="font-bold text-lg mb-1">Authorised use only</p>
      <p>You must be certified and hold an active oceanic certification in order to use this software. Any instances of unauthorised use will be reported to the VATSIM Supervisors for further investigation.</p>
    </div>
    <p class="mb-3">When you sign in with VATSIM we check that you hold a <b>C1, C3, I1, I3, SUP or ADM</b> rating.</p>
    <p class="mb-6">That covers Gander Oceanic, VATSIM UK (Shanwick), Virtual New York ARTCC (NYACC) and any other division endorsed to control the oceanic positions. A student who is not yet C1 can be given access for a training session by their instructor.</p>

    <h2 class="text-2xl font-bold mb-3">Three steps</h2>
    <ol class="space-y-4 mb-6">
      <li class="p-4 border-2 border-blue-10 bg-blue-3">
        <div class="font-bold text-lg mb-1">1. Install FDD for Windows</div>
        <p class="mb-2">FDD for Windows brings the display, EuroScope, VACS and your audio together in one app and updates itself. The display does not open in a web browser. For a tablet or iPad, use Tablet mode from the app.</p>
        <a class="underline mr-4" href="/windows">FDD for Windows</a><a class="underline mr-4" href="/tablet">Tablet or iPad use</a><a class="underline" href="/guide">Install guide</a>
      </li>
      <li class="p-4 border-2 border-blue-10 bg-blue-3">
        <div class="font-bold text-lg mb-1">2. Sign in with VATSIM</div>
        <p>Press <b>Sign in with VATSIM</b> and log in to VATSIM as you normally do. The app sets up the plugin for you. There is nothing to copy or paste.</p>
      </li>
      <li class="p-4 border-2 border-blue-10 bg-blue-3">
        <div class="font-bold text-lg mb-1">3. Connect to VATSIM on an oceanic position</div>
        <p>The display waits on <b>"Awaiting an active VATSIM connection"</b> and opens by itself, on your position, a few seconds after you connect. An observer connection does not count.</p>
      </li>
    </ol>

    <h2 class="text-2xl font-bold mb-2">Positions that open the display</h2>
    <ul class="list-disc pl-5 space-y-1 mb-6">
      <li><b>NAT_FSS</b> - the oceanic bandbox, with <b>NAT_I_FSS</b> for instructors and <b>NAT__FSS</b> for a relief taking over</li>
      <li><b>CZQO_</b> (Gander Radio and Delivery), including the extra positions CZQO_A to CZQO_L and a relief CZQO__CTR. From 20 November 2026 until 1 January 2027 Gander Radio is on trial as <b>CZQO_FSS</b> instead of CZQO_CTR (same frequency and sector); both work here</li>
      <li><b>EGGX_</b> (Shanwick Radio and Delivery), including the extra positions EGGX_A to EGGX_L and a relief EGGX__CTR</li>
    </ul>

    <h2 class="text-2xl font-bold mb-2">Good to know</h2>
    <ul class="list-disc pl-5 space-y-2 mb-6">
      <li>Signing in opens nothing by itself. The display works only while <b>you</b> are connected to VATSIM, as yourself, on one of the positions above.</li>
      <li>The display closes an hour after you leave VATSIM, and opens again by itself when you reconnect.</li>
      <li>Your access renews itself whenever you sign in with VATSIM, so there is nothing to renew by hand.</li>
      <li>Your CID, name and IP address are recorded when access is set up (see the <a class="underline" href="/privacy">privacy page</a>), and unauthorised use is reported to the VATSIM supervisors.</li>
      <li>CPDLC is separate: you also need your own Hoppie logon code, signed in on the FDD, and only one controller can use each CPDLC station.</li>
    </ul>

    <h2 class="text-2xl font-bold mb-2">It says I am not allowed</h2>
    <ul class="list-disc pl-5 space-y-1 mb-6">
      <li>Sign in with the VATSIM account that holds your oceanic rating (C1, C3, I1, I3, SUP or ADM).</li>
      <li>Not yet C1? Ask your instructor to give you access for your training session.</li>
      <li>Think it is wrong? Write to <a class="underline" href="mailto:info@vnaaats.com">info@vnaaats.com</a> with your CID.</li>
    </ul>

    <p class="opacity-80">Learn how it all works in the <a class="underline" href="/manual">user manual</a> and the <a class="underline" href="/videos">How To Use videos</a>.</p>
  </div>
</div>
