<script lang="ts">
  import { onMount } from "svelte";
  import * as sess from "../../typescript/fdd/session";
  import * as app from "../../typescript/fdd/app";

  const { session, heldOut } = sess;
  let name: string = "";
  let password: string = "";
  let custom: string = "";
  let error: string = "";
  let busy: boolean = false;

  // Remember me: the app keeps the name and password in the Windows Credential Manager; Chrome keeps them in its own password manager.
  let remember: boolean = false;
  let savedName: string = "";                       // app: a sign-in is saved for this name
  const browserCreds: boolean = typeof window !== "undefined" && "PasswordCredential" in window && !app.inApp();
  async function loadSaved(): Promise<void> {
    if (!app.inApp()) return;
    try { savedName = (await app.credGet())?.name ?? ""; } catch (e) { savedName = ""; }
  }
  async function useSaved(): Promise<void> {
    busy = true; error = "";
    try {
      if (app.inApp()) {
        const c = await app.credGet();
        if (!c) { savedName = ""; busy = false; return; }
        error = await sess.loginPassword(c.name, c.password);
        if (error) error += " (the saved password may have changed: sign in again with Remember me ticked)";
      } else {
        const c: any = await (navigator.credentials as any).get({ password: true, mediation: "optional" });
        if (c?.id && c?.password) error = await sess.loginPassword(c.id, c.password);
      }
    } catch (e) { error = "could not use the saved sign-in"; }
    busy = false;
  }
  async function forget(): Promise<void> {
    try { await app.credForget(); } catch (e) { /* nothing saved */ }
    savedName = "";
  }

  // Key sign-in: with a saved key (or after "Sign in with VATSIM") the display waits for a live VATSIM connection on an oceanic position, then opens by itself
  let keyInput: string = "";
  let savedKeyText: string = sess.getKey();
  let waiting: boolean = false;
  let keyError: string = "";
  let keyTimer: any = null;
  let connectNote: string = "";
  $: credential = savedKeyText ? "key" : $session.connectPending ? "connect" : "";
  async function tryKey(): Promise<void> {
    if (!credential || $session.loggedIn) return;
    waiting = true;
    const viaKey = credential === "key";
    const r = viaKey ? await sess.loginKey(savedKeyText) : await sess.loginConnect();
    if (r.state === "in") { waiting = false; keyError = ""; return; }
    if (r.state === "error") {
      keyError = r.msg;
      if (/not valid|expired|withdrawn|first/.test(r.msg)) { waiting = false; stopKey(); if (!viaKey) await sess.refreshSession(); }
      return;
    }
    keyError = "";
  }
  function startKey(): void { stopKey(); void tryKey(); keyTimer = setInterval(tryKey, 5000); }
  function stopKey(): void { if (keyTimer) { clearInterval(keyTimer); keyTimer = null; } }
  function saveKey(): void {
    const k = keyInput.trim();
    if (!k) return;
    sess.rememberKey(k); savedKeyText = k; keyInput = ""; keyError = ""; startKey();
  }
  async function forgetKey(): Promise<void> {
    heldOut.set(false);
    if (savedKeyText) { sess.rememberKey(""); savedKeyText = ""; }
    if ($session.connectPending) await sess.connectForget();
    waiting = false; keyError = ""; stopKey();
  }
  $: if ($session.loggedIn) { waiting = false; stopKey(); }
  // The session was closed (the controller left VATSIM for over an hour): wait for the next connection again
  let ready = false;
  $: if (ready && !$session.loggedIn && credential && !keyTimer && !keyError && !$heldOut) startKey();
  function signInAgain(): void { heldOut.set(false); keyError = ""; startKey(); }
  // Back from the VATSIM sign-in page: say what happened if it did not work out
  function readConnectResult(): void {
    try {
      const u = new URL(location.href);
      const c = u.searchParams.get("connect");
      if (!c) return;
      connectNote = c === "limit" || c === "full" ? "Sign-in is not available right now. Try again later."
        : c === "blocked" ? "This CID is blocked. Contact info@vnaaats.com."
        : c === "notlisted" ? "Your VATSIM account is not an oceanic controller (C1, C3, I1, I3, SUP, ADM) or on the Gander Oceanic roster, so it cannot sign in."
        : c === "unchecked" ? "The Gander Oceanic roster could not be read just now. Try again in a few minutes."
        : c === "refused" ? "VATSIM did not accept that sign-in. Try again, or use your key."
        : "";
      u.searchParams.delete("connect");
      history.replaceState(null, "", u.pathname + (u.search ? u.search : "") + u.hash);
    } catch (e) { /* no address to read */ }
  }

  onMount(() => {
    loadSaved();
    readConnectResult();
    sess.refreshSession().then(() => { ready = true; if (credential && !$session.loggedIn && !$heldOut) startKey(); });
    // Ask again now and then, so a session that has run out brings the sign-in screen back
    const t = setInterval(sess.refreshSession, 30000);
    return () => { clearInterval(t); stopKey(); };
  });

  // The flight data is only sent to a signed-in controller with a position, so until then the whole page is covered
  $: show = $session.editing && (!$session.loggedIn || $session.position === "");

  async function doPassword(): Promise<void> {
    busy = true; error = "";
    const typedName = name, typedPassword = password;
    error = await sess.loginPassword(name, password);
    if (!error && remember) {
      try {
        if (app.inApp()) { await app.credSave(typedName, typedPassword); savedName = typedName.trim(); }
        else if (browserCreds) await (navigator.credentials as any).store(new (window as any).PasswordCredential({ id: typedName, password: typedPassword, name: typedName }));
      } catch (e) { /* signed in anyway; just not saved */ }
    }
    password = "";
    busy = false;
  }
  // A position is chosen straight away. natTrak is signed in to later, from the natTrak box on the display, once the controller is online on VATSIM.
  async function pick(p: string): Promise<void> {
    error = await sess.choosePosition(p);
  }
</script>

{#if show}
  <div class="fixed inset-0 z-50 flex items-center justify-center" style="background: #0b1b30;">
    <div class="w-96 max-w-full bg-blue-3 border-2 border-l-blue-10 border-t-blue-10 border-r-blue-0 border-b-blue-0 text-white font-regular p-4">
      <div class="text-xl font-bold mb-1">vNAAATS Flight Data Display</div>
      {#if !app.inApp() && !$session.loggedIn}
        <div class="p-3 border-2 border-blue-10 bg-blue-4">
          <div class="mb-2 text-lg font-bold">The display now opens in FDD for Windows</div>
          <p class="mb-3 text-sm">Sign-in from a web browser has been closed. FDD for Windows sets everything up for you and keeps the plugin up to date.</p>
          <a class="inline-block px-4 py-2 font-bold bg-blue-10 text-black" href="/get/fdd-windows" rel="external">Download FDD for Windows</a>
          <p class="mt-3 text-xs opacity-70">Using a tablet or second screen? Scan the QR code from Settings &gt; Tablet mode in FDD for Windows. Instructors: use <a class="underline" href="/instructor" rel="external">vnaaats.com/instructor</a>.</p>
        </div>
      {:else}
      {#if !$session.loggedIn}
          {#if credential && $heldOut}
            <div class="mb-2 text-lg font-bold">You have signed out</div>
            <div class="mb-3 text-sm opacity-90">You will not be signed in again by itself. Press the button when you want to sign in again (you need to be connected to VATSIM on an oceanic position).</div>
            <button class="px-3 py-1 font-bold bg-blue-10 text-black" on:click={signInAgain}>Sign in again</button>
            <button class="ml-4 text-sm underline opacity-80" on:click={forgetKey}>{credential === "connect" ? "Use a different account" : "Use a different key"}</button>
          {:else if credential}
            <div class="mb-2 text-lg font-bold text-yellow-300">Awaiting an active VATSIM connection</div>
            <div class="mb-3 text-sm opacity-90">Connect to VATSIM in EuroScope on your oceanic position (for example NAT_FSS, CZQO_FSS or EGGX_CTR). The display opens by itself, on that position, as soon as you are connected.</div>
            {#if keyError}<div class="mb-3 text-sm text-yellow-300">{keyError}</div>{/if}
            <div class="text-sm mb-1 opacity-80">{waiting ? "Checking every few seconds..." : "Stopped."}</div>
            <button class="mt-2 mr-4 text-sm underline opacity-80" on:click={forgetKey}>{credential === "connect" ? "Use a different account" : "Use a different key"}</button>
          {:else}
            {#if $session.vatsim}
              <div class="mb-3 text-sm opacity-90">Sign in with VATSIM first. We check your VATSIM account and that you are an oceanic controller (C1 or above, or on the Gander Oceanic roster) before the display opens.</div>
              <button class="w-full py-2 font-bold bg-blue-10 text-black" on:click={sess.vatsimLogin}>Sign in with VATSIM</button>
              <div class="mt-4 mb-1 text-xs opacity-70">Already have a key?</div>
            {:else}
              <div class="mb-3 text-sm opacity-90">Enter your vNAAATS key. You do not have one yet? Get it at <a class="underline" href="/get-key">vnaaats.com/get-key</a> (Gander Oceanic controllers can also use ganderoceanic.ca/my/vnaaats).</div>
            {/if}
            <form class="flex gap-2 mb-1" on:submit|preventDefault={saveKey}>
              <input class="flex-1 px-2 py-1 text-black" placeholder="Your key" bind:value={keyInput} autocomplete="off" />
              <button class="px-3 font-bold bg-blue-10 text-black" disabled={!keyInput.trim()}>Continue</button>
            </form>
            {#if keyError}<div class="mb-2 text-sm text-yellow-300">{keyError}</div>{/if}
            {#if connectNote}<div class="mt-3 p-2 text-sm border border-yellow-300 bg-blue-4">{connectNote}</div>{/if}
          {/if}
      {:else}
        <div class="mb-3 text-sm opacity-80">Hello {$session.name}. Which position are you working?</div>
        <div class="grid grid-cols-2 gap-2 mb-3">
          {#each $session.positions as p}
            <button class="py-2 font-bold bg-blue-10 text-black" on:click={() => pick(p)}>{p}</button>
          {/each}
        </div>
        <form class="flex gap-2" on:submit|preventDefault={() => custom && pick(custom)}>
          <input class="flex-1 px-2 py-1 text-black uppercase" placeholder="Other position e.g. CZQO_E_CTR" bind:value={custom} maxlength="16" />
          <button class="px-3 font-bold bg-blue-10 text-black" disabled={!custom}>Use</button>
        </form>
        <button class="mt-3 px-3 py-1 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={sess.logout}>Sign out</button>
      {/if}
      {#if error}<div class="mt-2 text-sm text-yellow-300">{error}</div>{/if}
      {/if}
    </div>
  </div>
{/if}
