<script lang="ts">
  import Seo from "../props/seo.svelte";
import { onMount } from "svelte";
import * as site from "../typescript/site";
import StatusPill from "../props/status_pill.svelte";

let heroVideo: HTMLVideoElement;
let heroPlaying: boolean = true;
function toggleHero() {
    if (!heroVideo) return;
    if (heroVideo.paused) { heroVideo.play(); heroPlaying = true; } else { heroVideo.pause(); heroPlaying = false; }
}
const pages: { href: string; label: string }[] = [
    { href: "/access", label: "Get access" },
    { href: "/tablet", label: "Tablet or iPad use" },
    { href: "/windows", label: "FDD for Windows" },
    { href: "/download", label: "Downloads" },
    { href: "/guide", label: "Install guide" },
    { href: "/manual", label: "User manual" },
    { href: "/videos", label: "How To Use - Videos" },
    { href: "/training", label: "Oceanic training" },
    { href: "/status", label: "Server status" },
    { href: "/code-signing", label: "Code signing" },
    { href: "/privacy", label: "Privacy" },
    { href: "/support", label: "Support vNAAATS" },
];
const features: { href: string; title: string; text: string; icon: string; external?: boolean }[] = [
    { href: "https://github.com/garythms/vatsim-NAAATS-v2", external: true, title: "Oceanic EuroScope Plugin", text: "Oceanic clearances, track and route tools inside EuroScope.", icon: "M12 3v18M3 12h18M6 6l12 12M18 6L6 18" },
    { href: "/tablet", title: "Tablet or iPad use", text: "Watch how to put the Flight Data Display on a tablet or iPad, from FDD for Windows.", icon: "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2" },
    { href: "/windows", title: "FDD for Windows", text: "The recommended way on Windows: one installer, and plugin updates and setup look after themselves.", icon: "M3 4h8v8H3zM13 4h8v8h-8zM3 14h8v6H3zM13 14h8v6h-8z" },
    { href: "/guide", title: "VACS Call Alerts", text: "A headphones button that flashes when VACS is calling you.", icon: "M4 15v-3a8 8 0 0 1 16 0v3M4 15h3v5H4zM17 15h3v5h-3z" },
    { href: "/manual", title: "Dedicated Network & API", text: "Our own server keeps every controller on the same data.", icon: "M4 5h16v5H4zM4 14h16v5H4zM8 7.5h.01M8 16.5h.01" },
    { href: "/training", title: "Oceanic Training", text: "Trainee video, how-to videos and a checklist for your first session.", icon: "M8 5v14l11-7z" },
    { href: "/manual", title: "Dedicated CPDLC Interaction", text: "Message pilots from the FDD. Auto RCL reminders go out by themselves.", icon: "M4 4h16v12H9l-5 4z" },
    { href: "/manual#nattrak", title: "natTrak and CPDLC Oceanic Requests for Clearances (RCLs)", text: "Requests from natTrak and CPDLC show on the strip with an RCL REQ badge, and the cleared status is on the aircraft menu.", icon: "M9 4h6l1 2h3v14H5V6h3zM9 13l2 2 4-4" },
    { href: "/manual#topbar", title: "TrackAudio", text: "A green box on the strip shows who is transmitting and fades after 5 seconds. Two aircraft can show at once.", icon: "M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4" },
];
const partners: { href: string; src: string; alt: string }[] = [
    { href: "https://vatsim.net/", src: "/VATSIM_Logo_No_Tagline.png", alt: "VATSIM" },
    { href: "https://ganderoceanic.net/", src: "/ZQO_BANNER_TRANSPARENTWHITE.png", alt: "Gander Oceanic" },
    { href: "https://vatcan.ca/", src: "/vatcanlogowhite.png", alt: "VATCAN" },
    { href: "https://vatsim.uk/", src: "/vatsimuk_whiteblue.png", alt: "VATSIM UK" },
];

onMount(() => {
    site.setTitle("Homepage");
    // app.html starts the page invisible (opacity 0) so the layout can settle; every page has to bring it back
    document.body.style.opacity = "0%";
    setTimeout(() => {
        document.body.style.animation = "0.2s ease-in 0s fadein";
        document.body.style.opacity = "100%";
    }, 100);
    // Someone who has asked their system for less motion gets the video paused (they can still press play)
    try {
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches && heroVideo) { heroVideo.pause(); heroPlaying = false; }
    } catch (e) { /* ignore */ }
});
</script>

<Seo title="vNAAATS - flight data display for oceanic control on VATSIM" description="vNAAATS is the Virtual North Atlantic Advanced Air Traffic System: a flight data display, EuroScope plugin and clearance tools for oceanic controllers on VATSIM (Gander Oceanic and Shanwick)." path="/" home />

<style>
    .hbtn { transition: transform 0.2s; }
    .hbtn:hover { transform: translateY(-2px); }
    .fcard { transition: transform 0.2s, border-color 0.2s; }
    .fcard:hover { transform: translateY(-3px); border-color: #4DB2FF; }
    .hlink:hover { color: #4DB2FF; }
</style>

<div class="h-screen scrollbar-none overflow-x-hidden font-web" id="topDiv" style="background:#0B1B30;color:#E8F0FA;">
    <!-- top bar -->
    <div class="flex flex-wrap items-center justify-between gap-4 px-6 md:px-16 py-5" style="border-bottom:1px solid #1F3A5C;">
        <a href="/" class="font-bitmap text-2xl tracking-wider select-none">v<span style="color:#4DB2FF;">NAAATS</span></a>
        <nav class="flex flex-wrap items-center gap-x-7 gap-y-2 text-base font-semibold">
            <a class="hlink" href="/windows">FDD for Windows</a>
            <a class="hlink" href="/manual">Manual</a>
            <a class="hlink" href="/videos">Videos</a>
            <a class="hlink" href="/training">Training</a>
            <a class="hlink" href="/status">Status</a>
            <a class="hbtn rounded px-5 py-2 font-bold" href="/access" style="background:#4DB2FF;color:#04111F;">Get access</a>
        </nav>
    </div>

    <!-- hero -->
    <div class="relative flex flex-wrap items-center gap-14 px-6 md:px-16 pt-24 pb-16" style="background:radial-gradient(ellipse at 80% 0%,#173558 0%,#0B1B30 60%);">
        <StatusPill />
        <div class="flex flex-col gap-6" style="flex:1 1 460px;min-width:0;">
            <h1 class="font-bitmap tracking-wide" style="font-size:clamp(2.2rem,4.4vw,3.75rem);line-height:1.08;">The Virtual North Atlantic Advanced Air Traffic System</h1>
            <p style="font-size:1.25rem;line-height:1.55;color:#B7C9DE;max-width:36rem;">FDD for Windows: the One Fits All Program. Flight strips, natTrak, CPDLC, VACS and audio in a single window.</p>
            <div class="flex flex-wrap gap-4 mt-2">
                <a class="hbtn rounded px-7 py-3 font-bold text-lg" href="/windows" style="background:#4DB2FF;color:#04111F;">FDD for Windows</a>
                <a class="hbtn rounded px-7 py-3 font-bold text-lg" href="/access" style="border:2px solid #4DB2FF;">Get access</a>
                <a class="hbtn rounded px-7 py-3 font-bold text-lg" href="/download" style="border:2px solid #2B4A70;">Downloads</a>
            </div>
            <div class="text-sm" style="color:#9FB4CC;">Version 2 &ndash; Modernised by Gary Thomas</div>
        </div>
        <div style="flex:1 1 520px;min-width:0;">
            <div class="relative overflow-hidden rounded-lg" style="border:1px solid #2B4A70;box-shadow:0 24px 60px rgba(0,0,0,0.45);background:#0F2542;">
                <video bind:this={heroVideo} src="/vNAAATS-hero.mp4" poster="/vNAAATS-hero-poster.jpg" class="block w-full" style="aspect-ratio: 16 / 9;" autoplay muted loop playsinline preload="metadata" aria-label="A short video showing the vNAAATS flight data display in use"></video>
                <button type="button" on:click={toggleHero} class="absolute right-3 bottom-3 px-3 py-1 text-sm font-bold rounded bg-blue-1 bg-opacity-80 border border-blue-10 hover:bg-blue-5" aria-label={heroPlaying ? "Pause the video" : "Play the video"}>
                    {heroPlaying ? "Pause" : "Play"}
                </button>
            </div>
        </div>
    </div>

    <!-- what is vNAAATS -->
    <div class="px-6 md:px-16 pt-20 pb-16">
        <div class="flex flex-wrap gap-12 mx-auto" style="max-width:1100px;">
            <div style="flex:1 1 440px;min-width:0;">
                <div class="text-sm tracking-widest uppercase mb-3" style="color:#4DB2FF;">What is vNAAATS?</div>
                <h2 class="font-bitmap tracking-wide mb-5" style="font-size:clamp(1.8rem,3vw,2.4rem);line-height:1.15;">The flight data display for oceanic control on VATSIM</h2>
                <p class="mb-4" style="font-size:1.125rem;line-height:1.65;color:#B7C9DE;">vNAAATS is a simulation of the North Atlantic Advanced Air Traffic System, used by controllers to manage oceanic traffic across the North Atlantic on the VATSIM network.</p>
                <p style="font-size:1.125rem;line-height:1.65;color:#B7C9DE;">Version 2 brings it up to date: a modern display, its own server, and one Windows app that sets everything up.</p>
            </div>
            <div class="flex flex-col gap-4" style="flex:1 1 440px;min-width:0;">
                <div class="rounded-lg p-5" style="background:#122843;border:1px solid #24405F;"><div class="font-bold text-lg mb-1">Flight strips and tracks</div><div style="color:#A9BED6;line-height:1.55;">See your aircraft, the NAT tracks and their clearances in one display.</div></div>
                <div class="rounded-lg p-5" style="background:#122843;border:1px solid #24405F;"><div class="font-bold text-lg mb-1">Linked to EuroScope</div><div style="color:#A9BED6;line-height:1.55;">The plugin keeps the display and EuroScope in step, and our server keeps every controller on the same data.</div></div>
                <div class="rounded-lg p-5" style="background:#122843;border:1px solid #24405F;"><div class="font-bold text-lg mb-1">Clearances and comms</div><div style="color:#A9BED6;line-height:1.55;">natTrak, CPDLC, VACS and audio all work from the same window.</div></div>
            </div>
        </div>
    </div>

    <!-- see it in action -->
    <div class="px-6 md:px-16 py-16" id="see-it" style="background:#0F2238;border-top:1px solid #1F3A5C;border-bottom:1px solid #1F3A5C;">
        <div class="flex flex-wrap items-center justify-between gap-8 mx-auto" style="max-width:1100px;">
            <div style="flex:1 1 420px;min-width:0;">
                <h2 class="font-bitmap tracking-wide mb-3" style="font-size:clamp(1.8rem,3vw,2.3rem);">See it in action</h2>
                <p style="font-size:1.125rem;line-height:1.55;color:#B7C9DE;">Revolutionising North Atlantic ATC on the VATSIM Network.</p>
            </div>
            <div class="flex flex-wrap gap-4">
                <a class="hbtn rounded px-6 py-3 font-bold" href="/access" style="background:#4DB2FF;color:#04111F;">Get access</a>
                <a class="hbtn rounded px-6 py-3 font-bold" href="/windows" style="border:2px solid #2B4A70;">Download for Windows</a>
                <a class="hbtn rounded px-6 py-3 font-bold" href="/videos" style="border:2px solid #2B4A70;">More videos</a>
            </div>
        </div>
    </div>

    <!-- features -->
    <div class="px-6 md:px-16 pt-20 pb-10">
        <h2 class="font-bitmap tracking-wide text-center mb-2" style="font-size:clamp(1.8rem,3vw,2.4rem);">Features &amp; Toolsets</h2>
        <p class="text-center mx-auto mb-12" style="max-width:38rem;font-size:1.0625rem;color:#9FB4CC;">Everything a North Atlantic controller needs, in one display.</p>
        <div class="flex flex-wrap gap-6 mx-auto" style="max-width:1280px;">
            {#each features as f}
                <a class="fcard flex flex-col gap-3 rounded-lg p-6" href={f.href} target={f.external ? "_blank" : undefined} rel={f.external ? "noopener" : undefined} style="flex:1 1 340px;min-width:0;background:#122843;border:1px solid #24405F;">
                    <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#4DB2FF" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={f.icon} /></svg>
                    <div class="font-bold text-xl" style="line-height:1.25;">{f.title}</div>
                    <div style="font-size:0.9375rem;line-height:1.55;color:#A9BED6;">{f.text}</div>
                </a>
            {/each}
        </div>
    </div>

    <!-- supported by -->
    <div class="px-6 md:px-16 pt-10 pb-16">
        <div class="mx-auto text-center" style="max-width:1100px;">
            <div class="text-sm tracking-widest uppercase mb-6" style="color:#9FB4CC;">Proudly supported by</div>
            <div class="flex flex-wrap justify-center gap-5">
                {#each partners as p}
                    <a href={p.href} class="flex items-center justify-center rounded-lg p-5 transition duration-500 hover:scale-105" style="flex:1 1 200px;max-width:240px;background:#0F2238;border:1px solid #24405F;height:110px;">
                        <img src={p.src} alt={p.alt} class="max-h-full max-w-full object-contain">
                    </a>
                {/each}
            </div>
        </div>
    </div>

    <!-- footer -->
    <div class="px-6 md:px-16 py-10 text-sm" style="background:#08152A;border-top:1px solid #1F3A5C;line-height:1.7;color:#9FB4CC;">
        <div class="flex flex-wrap gap-x-6 gap-y-2 mb-5 text-base">
            {#each pages as pg}<a class="hlink" href={pg.href}>{pg.label}</a>{/each}
        </div>
        <div>Copyright © Andrew Ogden 2020-2021 (original vNAAATS). Version 2 © Gary Thomas 2026. FOR FLIGHT SIMULATION ONLY. NOT TO BE USED FOR REAL WORLD NAVIGATION.</div>
        <div>Independent community project, not run or endorsed by VATSIM. <a href="/privacy" class="underline">Privacy and data handling</a>. <a href="/code-signing" class="underline">Code signing</a>.</div>
        <div>Learn more about the VATSIM network <a href="https://vatsim.net" class="underline">here</a>.</div>
    </div>
</div>
