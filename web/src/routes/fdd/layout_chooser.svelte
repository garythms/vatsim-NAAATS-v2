<script lang="ts">
  import { session } from "../../typescript/fdd/session";
  import { layout, chooseLayout, layoutOffered, NEW_LAYOUT_NAME } from "../../typescript/fdd/layout";
</script>

{#if (layoutOffered || $session.dev) && $layout === ""}
  <div class="fixed inset-0 z-[70] flex items-center justify-center bg-black bg-opacity-70 text-white" role="dialog" aria-label="Choose your layout">
    <div class="w-[34rem] max-w-[95vw] border-2 border-blue-10 bg-blue-2 p-5 shadow-lg">
      <div class="text-xl font-bold">Choose your layout</div>
      <div class="mt-1 text-sm opacity-80">Same flights, same actions. You can change this at any time from the list header.</div>
      <div class="mt-4 flex flex-row gap-3">
        <button class="flex-1 border-2 border-blue-6 bg-blue-3 p-3 text-left hover:bg-blue-10 hover:text-black" on:click={() => chooseLayout("CLASSIC")}>
          <div class="font-bold">Traditional</div>
          <div class="mt-1 text-sm">The flight strip list you know, with the flight plan and natTrak panels on the right.</div>
        </button>
        <button class="flex-1 border-2 border-blue-6 bg-blue-3 p-3 text-left hover:bg-blue-10 hover:text-black" on:click={() => chooseLayout("NEW")}>
          <div class="font-bold">{NEW_LAYOUT_NAME}</div>
          <div class="mt-1 text-sm">Flights on a time axis by track, a short list of what needs you, and compact strips for the flights you track.</div>
        </button>
      </div>
    </div>
  </div>
{/if}
