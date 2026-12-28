<script lang="ts">
  // Development mode: asks for the admin password. Without it nothing changes.
  import { devOpen, devUnlock } from "../../typescript/fdd/session";
  let pw: string = "";
  let err: string = "";
  let busy: boolean = false;
  async function go(): Promise<void> {
    if (!pw || busy) return;
    busy = true; err = "";
    err = await devUnlock(pw);
    busy = false;
    if (err === "") { pw = ""; devOpen.set(false); }
  }
  function close(): void { pw = ""; err = ""; devOpen.set(false); }
</script>

{#if $devOpen}
  <div class="fixed inset-0 z-[90] flex items-center justify-center bg-black bg-opacity-60" role="dialog" aria-label="Development mode" on:keydown={(e) => { if (e.key === "Escape") close(); }}>
    <div class="w-96 max-w-[95vw] border-2 border-blue-10 bg-blue-2 text-white font-regular shadow-lg">
      <div class="px-3 py-2 bg-blue-3 font-bold select-none">Development mode</div>
      <form class="p-3 flex flex-col gap-2" on:submit|preventDefault={go}>
        <label class="text-sm" for="dev-pw">Admin password</label>
        <!-- svelte-ignore a11y-autofocus -->
        <input id="dev-pw" class="px-2 py-1 text-black" type="password" autocomplete="off" autofocus bind:value={pw} />
        {#if err}<div class="text-sm text-yellow-300" role="alert">{err}</div>{/if}
        <div class="flex flex-row gap-2 justify-end mt-1">
          <button type="button" class="px-3 py-1 border border-blue-6 hover:bg-blue-4" on:click={close}>Cancel</button>
          <button type="submit" class="px-3 py-1 font-bold bg-blue-10 text-black" disabled={busy || !pw}>Unlock</button>
        </div>
      </form>
    </div>
  </div>
{/if}
