<script lang="ts">
  import Seo from "../props/seo.svelte";
  import { onMount } from "svelte";
  import * as site from "../typescript/site";

  // Where donations are collected (the Ko-fi page). Leave empty until the page exists: the button is then hidden.
  const DONATE_URL = "https://ko-fi.com/ganderoceanic";

  // About what £20 is in each currency. Exchange rates move, so these are rounded and shown as approximate.
  const monthly = [
    { code: "GBP", symbol: "£", amount: "20", note: "Pound sterling" },
    { code: "EUR", symbol: "€", amount: "24", note: "Euro" },
    { code: "USD", symbol: "US$", amount: "27", note: "US dollar" },
    { code: "CAD", symbol: "CA$", amount: "37", note: "Canadian dollar" },
  ];

  onMount(() => {
    site.setTitle("Support vNAAATS");
    document.body.style.opacity = "100%";
  });
</script>

<Seo title="Support vNAAATS" description="vNAAATS is free. The servers cost about £20 a month, paid by Gary Thomas. If you would like to help with the cost, here is how." path="/support" />

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-10">
  <div class="max-w-2xl w-full">
    <a href="/" class="underline text-sm opacity-80">&larr; Homepage</a>
    <h1 class="text-4xl font-bold mt-3 mb-1">Support vNAAATS</h1>
    <div class="opacity-80 mb-6">vNAAATS is free, and it always will be.</div>

    <p class="mb-6 opacity-90">The servers that run vNAAATS (the Flight Data Display, the shared flight data, CPDLC and Auto RCL) are looked after and paid for by me, Gary Thomas. They cost about <b>£20 a month</b>. In other currencies that is roughly:</p>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-2">
      {#each monthly as m}
        <div class="p-4 text-center border-2 border-blue-10 bg-blue-3">
          <div class="text-3xl font-bold">{m.symbol}{m.amount}</div>
          <div class="text-sm opacity-80">{m.note}</div>
          <div class="text-xs opacity-60">a month, about</div>
        </div>
      {/each}
    </div>
    <p class="text-xs opacity-70 mb-8">Rounded, using recent exchange rates. The cost is paid in pounds, so the figures in other currencies change a little from month to month.</p>

    <h2 class="text-2xl font-bold mb-2">Would you like to help?</h2>
    <p class="mb-3 opacity-90">If vNAAATS is useful to you, a donation towards the running costs is very welcome. It is completely voluntary. Nobody needs to give anything, and every feature stays open to every controller whether or not they donate.</p>
    <ul class="list-disc pl-6 mb-6 space-y-2 opacity-90">
      <li>Give as much or as little as you like, once or every month.</li>
      <li>A donation does not buy anything and does not change what you can use.</li>
      <li>You can pay in your own currency, and your bank or card will do the conversion.</li>
    </ul>

    {#if DONATE_URL}
      <p class="mb-8"><a class="inline-block px-6 py-3 font-bold border-2 border-blue-10 bg-blue-3 hover:bg-blue-10" href={DONATE_URL} target="_blank" rel="noopener">Donate</a></p>
    {:else}
      <p class="p-4 mb-8 border-2 border-blue-10 bg-blue-3">Donations are not open yet. Please check back soon.</p>
    {/if}

    <h2 class="text-2xl font-bold mb-2">Other ways to help</h2>
    <p class="mb-6 opacity-90">Telling other controllers about vNAAATS, reporting problems and suggesting improvements help just as much. You can do that on <a class="underline" href="https://github.com/garythms/vatsim-naaats-v2/issues">GitHub issues</a> or by emailing <a class="underline" href="mailto:info@vnaaats.com">info@vnaaats.com</a>.</p>

    <p class="p-4 mb-6 border-2 border-blue-10 bg-blue-3 text-sm"><b>vNAAATS is an independent, community project. It is not run, owned or endorsed by VATSIM.</b> Donations go to the person who runs it, not to VATSIM, Gander Oceanic or any VATSIM division, and they are for flight simulation tools only.</p>

    <p class="text-sm opacity-80"><a class="underline" href="/">Back to vNAAATS</a> &middot; <a class="underline" href="/privacy">Privacy</a></p>
  </div>
</div>
