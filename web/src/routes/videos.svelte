<script lang="ts">
  import Video from "../props/video.svelte";
  import { FLYING_THE_NAT } from "../typescript/videos";
  import { onMount } from "svelte";
  import * as site from "../typescript/site";
  onMount(() => {
    site.setTitle("How To Use - Videos");
    document.body.style.opacity = "100%";
  });
  // Every video in one place. They are small files served from this site and only load when played.
  const groups: { heading: string; note: string; videos: { src: string; title: string; text: string; yt?: string }[] }[] = [
    {
      heading: "How to use vNAAATS",
      note: "Short walkthroughs using sample flights. They are not a live display. Watch them in this order.",
      videos: [
        { src: "/vNAAATS-intro.mp4", title: "What is vNAAATS?", text: "About two and a half minutes. How vNAAATS modernises oceanic control across the Nat region: the display, the RCL process, the handoff helper and how to get started. The flights shown are demo data." },
        { src: "/training/vNAAATS-howto-1-FDD.mp4", title: "How to use the Flight Data Display", text: "About five minutes. Getting set up (install, one-time setup, loading the plugin in EuroScope), tracking, releasing and transferring tags, the conflict alert, relief, contact me, supervisor request, and changing a flight level, speed or SELCAL, with a mock SELCAL check on HF." },
        { src: "/training/vNAAATS-howto-4-VACS-TrackAudio.mp4", title: "VACS and TrackAudio in FDD for Windows", text: "What VACS and TrackAudio are, setting up VACS remote control, answering VACS calls, who spoke last, and the transmitting-aircraft highlight." },
        { src: "/training/vNAAATS-howto-2-CPDLC.mp4", title: "How to use CPDLC", text: "Signing in with your Hoppie code, accepting pilots, level messages, clearance requests, UNICOM and the pop-out window." },
        { src: "/training/vNAAATS-howto-3-natTrak.mp4", title: "How to use natTrak through the FDD", text: "The pending and cleared lists, Auto RCL and RCL REQ, clearance requests that arrive by CPDLC, Prepare in natTrak, RCL processed, Send reclearance and Refused." },
        { src: "/training/vNAAATS-howto-9-Voice-position-reports.mp4", title: "Voice position reports", text: "About two and a half minutes. Typing in what the pilot reports, what the EuroScope tag does (green when untracked, calculated position when tracked, re-anchored by each report), the overdue flash, and tracking a flight that is already in the OCA." },
        { src: "/training/vNAAATS-howto-8-Tablet-iPad.mp4", title: "Tablet and iPad mode", text: "About a minute: how FDD for Windows gives you a one-time link and QR code that open the display on a tablet or iPad, signed in as you. EuroScope stays on your Windows computer." },
      ],
    },
    {
      heading: "Getting started",
      note: "",
      videos: [
        { src: "/training/vNAAATS-howto-5-FDD-for-Windows.mp4", title: "FDD for Windows, the One Fits All Program", text: "What the app does, why it is better than a browser, installing it (including the Windows SmartScreen message), the one-time setup and how updates work." },
        { src: "/vNAAATS-install-howto.mp4", title: "Loading vNAAATS into EuroScope", text: "About a minute and a quarter: opening your profile, loading the sector file and plugin, then adding the vNAAATS display and the ASR file." },
      ],
    },
    {
      heading: "Trainees",
      note: "",
      videos: [
        { src: "/training/vNAAATS-trainee-intro.mp4", title: "Trainee introduction", text: "For trainees working towards their OCA endorsement. Watch it before your first session on the scopes." },
      ],
    },
    {
      heading: "For pilots",
      note: "",
      videos: [
        { src: "/flying-the-nat.mp4", yt: FLYING_THE_NAT, title: "Flying the NAT for the first time", text: "A beginner's guide to oceanic flying from Gander Oceanic: NAT tracks, random routes, who controls the airspace, requesting oceanic clearance, first contact and SELCAL." },
      ],
    },
  ];
</script>

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-3xl w-full">
    <a href="/" class="underline text-sm opacity-80">&larr; Homepage</a>
    <h1 class="text-4xl font-bold mt-3 mb-1">How To Use - Videos</h1>
    <div class="opacity-80 mb-6">Every vNAAATS video in one place. For the written version see the <a class="underline" href="/guide">install guide</a> and the <a class="underline" href="/manual">user manual</a>.</div>

    {#each groups as g}
      <h2 class="text-2xl font-bold mb-2">{g.heading}</h2>
      {#if g.note}<p class="opacity-80 mb-4">{g.note}</p>{/if}
      {#each g.videos as v}
        <div class="mb-6">
          <div class="font-bold mb-1">{v.title}</div>
          <Video src={v.src} id={v.yt || ""} title={v.title} cls="w-full bg-black mb-1" />
          <div class="text-sm opacity-80">{v.text}</div>
        </div>
      {/each}
    {/each}
  </div>
</div>
