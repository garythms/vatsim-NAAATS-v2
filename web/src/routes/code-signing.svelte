<script lang="ts">
  import Seo from "../props/seo.svelte";
  import { onMount } from "svelte";
  import * as site from "../typescript/site";
  onMount(() => {
    site.setTitle("Code signing");
    document.body.style.opacity = "100%";
  });
</script>

<Seo title="Code signing" description="About the Windows SmartScreen message when installing FDD for Windows, and how the app is signed." path="/code-signing" />

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-2xl w-full">
    <a href="/" class="underline text-sm opacity-80">&larr; Homepage</a>
    <h1 class="text-4xl font-bold mt-3 mb-1">vNAAATS - code signing</h1>
    <div class="opacity-80 mb-6">Last updated 30 November 2026</div>

    <p class="p-4 mb-6 border-2 border-blue-10 bg-blue-3"><b>Status:</b> the FDD for Windows installer is <b>not code-signed</b>. Windows may show a "Windows protected your PC" notice. Choose "More info" then "Run anyway".</p>

    <h2 class="text-2xl font-bold mb-2">Why it is not signed</h2>
    <p class="mb-6 opacity-90">vNAAATS is a free community project and a signing certificate costs money. An application to a free open-source signing programme was not approved because the project is still new and small. We may apply again later, or sign the installer some other way.</p>

    <h2 class="text-2xl font-bold mb-2">How to be sure the installer is genuine</h2>
    <ul class="list-disc pl-6 mb-6 space-y-2 opacity-90">
      <li>Download it only from this website or from the project's GitHub releases page: <a class="underline" href="https://github.com/garythms/vatsim-NAAATS-v2/releases">github.com/garythms/vatsim-NAAATS-v2/releases</a>.</li>
      <li>It is built automatically by GitHub from the public source code in the <code>launcher</code> folder of that project, so anyone can read what it does.</li>
      <li>The project is maintained by Gary Thomas (<a class="underline" href="https://github.com/garythms">garythms</a>).</li>
    </ul>

    <h2 class="text-2xl font-bold mb-2">Privacy</h2>
    <p class="mb-6 opacity-90">What the app and website do with data is described on the <a class="underline" href="/privacy">privacy and data handling</a> page.</p>
    <p class="mb-6 opacity-90">To do its job the app connects only to: the vNAAATS server (vnaaats.com) for the plugin, the sector pack and the flight data display; GitHub for its own updates and downloads; and, if you have Discord open, your own Discord program for the "Playing vNAAATS" card. Each of these happens because you installed and are using the app.</p>

    <p class="text-sm opacity-80"><a class="underline" href="/">Back to vNAAATS</a></p>
  </div>
</div>
