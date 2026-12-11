<script lang="ts">
  import { onMount } from "svelte";
  import * as site from "../typescript/site";

  const repo = "garythms/vatsim-NAAATS-v2";
  const installer = "/get/fdd-windows";

  onMount(() => {
    site.setTitle("Download FDD for Windows");
    document.body.style.opacity = "100%";
  });
</script>

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-2xl w-full">
    <a href="/" class="underline text-sm opacity-80">&larr; Homepage</a>
    <h1 class="text-4xl font-bold mt-3 mb-1">Download vNAAATS</h1>
    <div class="opacity-80 mb-6">Version 2 &ndash; Modernised by Gary Thomas. For EuroScope on Windows.</div>

    <!-- 1. The app: the way most controllers should start -->
    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-xs font-bold tracking-wider text-yellow-300 mb-1">RECOMMENDED</div>
      <div class="text-2xl font-bold">FDD for Windows</div>
      <p class="opacity-90 my-2">The Flight Data Display in its own window, with a one-time setup that gets everything else ready for you. The display arrives and updates by itself. It no longer works in a web browser; for a tablet or iPad, open Tablet or iPad mode in the app's Settings.</p>
      <ul class="list-disc ml-6 space-y-1 mb-3 text-sm opacity-90">
        <li>Checks your plugin, airline list and font and updates them when you say so (you are asked first).</li>
        <li>Sets up the plugin's access in <b>vnaaats.cfg</b> for you, so you never edit the file by hand.</li>
        <li>Opens <b>EuroScope</b>, <b>VACS</b> and your audio client (<b>Audio for VATSIM</b> or <b>TrackAudio</b>) for you once you choose your position.</li>
        <li>Remembers your sign-in if you ask it to (kept in the Windows Credential Manager).</li>
        <li>The setup happens once. After that the app opens straight to the display.</li>
      </ul>
      <a href={installer} rel="external" class="inline-block px-5 py-2 mr-2 mb-2 font-bold bg-blue-10 text-black">Download FDD for Windows</a>
      <a href="/windows" class="inline-block px-5 py-2 mb-2 border-2 border-blue-10">What is it? Requirements</a>
      <div class="text-xs opacity-80 mt-2">Windows 10 or 11. The installer is not code-signed yet, so Windows may say "Windows protected your PC": choose <b>More info</b>, then <b>Run anyway</b>. See the <a class="underline" href="/code-signing">code signing policy</a> and <a class="underline" href="/privacy">privacy and data handling</a>.</div>
      <div class="text-sm mt-4"><b>First time?</b> Follow the <a class="underline" href="/guide">install guide</a>. In short: install the Gander sector package, install FDD for Windows, do the one-time setup, then load the plugin in EuroScope once.</div>
    </div>

    <div class="p-4 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="font-bold mb-1">Video: FDD for Windows, the One Fits All Program</div>
      <video class="w-full bg-black" controls preload="none" playsinline src="/training/vNAAATS-howto-5-FDD-for-Windows.mp4"><track kind="captions" srclang="en" label="English" src="/training/vNAAATS-howto-5-FDD-for-Windows.vtt" />Your browser cannot play this video. <a class="underline" rel="external" href="/training/vNAAATS-howto-5-FDD-for-Windows.mp4">Download it</a>.</video>
      <div class="text-sm opacity-80 mt-2">About four minutes: what the app does, why it is better than a browser, how to install it (including the Windows SmartScreen message), the one-time setup and how updates work.</div>
    </div>

    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold mb-2">Video: loading vNAAATS into EuroScope</div>
      <video class="w-full bg-black" controls preload="metadata" playsinline src="/vNAAATS-install-howto.mp4"><track kind="captions" srclang="en" label="English" src="/vNAAATS-install-howto.vtt" />Your browser cannot play this video. <a class="underline" rel="external" href="/vNAAATS-install-howto.mp4">Download it</a>.</video>
      <div class="text-sm opacity-80 mt-2">About a minute and a quarter: opening your profile, loading the sector file and plugin, then adding the vNAAATS display and the ASR file. The app shows this video in its first-time setup too.</div>
    </div>

    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold mb-2">Video: how to use vNAAATS</div>
      <video class="w-full bg-black" controls preload="metadata" playsinline src="/vNAAATS-intro.mp4"><track kind="captions" srclang="en" label="English" src="/vNAAATS-intro.vtt" />Your browser cannot play this video. <a class="underline" rel="external" href="/vNAAATS-intro.mp4">Download it</a>.</video>
      <div class="text-sm opacity-80 mt-2">About two and a half minutes: what vNAAATS is and how to get started. The flights shown are demo data.</div>
    </div>

    <!-- 2. What you need -->
    <h2 class="text-2xl font-bold mb-2">What you need</h2>
    <ul class="list-disc ml-6 space-y-1 mb-6">
      <li>EuroScope, and the official <b>Gander Oceanic sector package</b> from AeroNav (below), which also keeps your AIRAC up to date.</li>
      <li>A <b>VATSIM account</b> that can control oceanic (C1, C3, I1, I3, SUP or ADM). You sign in with it, and the display opens only while you are connected to VATSIM on an oceanic position.</li>
      <li>The display shows nothing until you have signed in and chosen a position, to protect pilot and controller data.</li>
    </ul>

    <div class="mb-6 p-4 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold">Gander Oceanic sector package (AeroNav)</div>
      <p class="opacity-90 my-2">The official sector files, kept up to date each AIRAC by AeroNav. Install it first, then install FDD for Windows and follow the <a href="/guide" class="underline">install guide</a>.</p>
      <a href="https://files.aero-nav.com/EXCXO" rel="external" class="inline-block px-5 py-2 font-bold bg-blue-10 text-black">Open files.aero-nav.com/EXCXO</a>
    </div>

    <!-- 3. No hand install -->
    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold">FDD for Windows is the only way to install</div>
      <p class="text-sm opacity-90 my-2">The plugin, airline list, font and sector pack are installed and updated for you by FDD for Windows, and it will not let you use vNAAATS on an old version. Copying files in by hand is not supported, because it puts a different copy of the plugin where EuroScope does not load it. If you already installed by hand, install FDD for Windows above and let it update everything.</p>
    </div>

    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold">User guide (PDF)</div>
      <div class="text-sm opacity-80 mb-3">The install guide and the user manual in one file, for printing or offline. The <a href="/guide" class="underline">install guide</a> and <a href="/manual" class="underline">user manual</a> pages on this site are always the newest, so use them if the two ever differ.</div>
      <a href="/vNAAATS-user-guide.pdf" rel="external" class="inline-block px-5 py-2 mr-2 mb-2 font-bold bg-blue-10 text-black">Open the guide (PDF)</a>
      <a href="/vNAAATS-user-guide.pdf" rel="external" download class="inline-block px-5 py-2 mb-2 border-2 border-blue-10">Download</a>
    </div>

    <div class="p-5 mb-6 border-2 border-blue-10 bg-blue-3">
      <div class="text-lg font-bold">Icon key (PDF)</div>
      <div class="text-sm opacity-80 mb-3">What every symbol, colour and flashing state means on the display and in EuroScope. The <a href="/icons" class="underline">icon key page</a> is always the newest.</div>
      <a href="/vNAAATS-icon-key.pdf" rel="external" class="inline-block px-5 py-2 mr-2 mb-2 font-bold bg-blue-10 text-black">Open the icon key (PDF)</a>
      <a href="/vNAAATS-icon-key.pdf" rel="external" download class="inline-block px-5 py-2 mb-2 border-2 border-blue-10">Download</a>
    </div>

    <a href="/get-key" style="display:none" aria-hidden="true" tabindex="-1">.</a>
    <p class="text-sm opacity-80">Please report problems at
      <a class="underline" href="https://github.com/{repo}/issues">github.com/{repo}/issues</a>. Source code:
      <a class="underline" href="https://github.com/{repo}">github.com/{repo}</a>.</p>
  </div>
</div>
