<script lang="ts">
  import { YOUTUBE } from "../typescript/videos";
  // src is the video's file path on this site. If the video is on YouTube it is shown from there, otherwise it plays from this site.
  export let src: string;
  export let id: string = "";
  export let title: string = "vNAAATS video";
  export let preload: "none" | "metadata" = "none";
  export let cls: string = "w-full bg-black";
  $: yt = id || YOUTUBE[src] || "";
</script>

{#if yt}
  <div class={cls} style="aspect-ratio: 16 / 9;">
    <iframe class="w-full h-full block" src={"https://www.youtube-nocookie.com/embed/" + yt + "?rel=0"} {title} loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen" allowfullscreen frameborder="0"></iframe>
  </div>
{:else}
  <video class={cls} controls {preload} playsinline {src}><track kind="captions" srclang="en" label="English" src={src.replace(".mp4", ".vtt")} />Your browser cannot play this video. <a class="underline" rel="external" href={src}>Download it</a>.</video>
{/if}
