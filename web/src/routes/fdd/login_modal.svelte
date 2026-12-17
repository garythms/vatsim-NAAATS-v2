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

  // Sign in with VATSIM: VATSIM proves who you are, the server checks you are an oceanic controller, and the display waits for a live VATSIM
  // connection on an oceanic position, then opens by itself. (FDD for Windows also saves the plugin's access into vnaaats.cfg here.)
  let waiting: boolean = false;
  let signinError: string = "";
  let accessError: string = "";
  let timer: any = null;
  let connectNote: string = "";
  async function tryConnect(): Promise<void> {
    if (!$session.connectPending || $session.loggedIn) return;
    waiting = true;
    const r = await sess.loginConnect();
    if (r.state === "in") { waiting = false; signinError = ""; return; }
    if (r.state === "error") {
      signinError = r.msg;
      if (/sign in with vatsim/i.test(r.msg)) { waiting = false; stopTimer(); await sess.refreshSession(); }
      return;
    }
    signinError = "";
  }
  function startTimer(): void {
    stopTimer();
    void sess.provisionAccess().then((m) => (accessError = m));
    void tryConnect();
    timer = setInterval(tryConnect, 5000);
  }
  function stopTimer(): void { if (timer) { clearInterval(timer); timer = null; } }
  async function differentAccount(): Promise<void> {
    heldOut.set(false);
    await sess.connectForget();
    waiting = false; signinError = ""; accessError = ""; stopTimer();
  }
  $: if ($session.loggedIn) { waiting = false; stopTimer(); }
  // The session was closed (the controller left VATSIM for over an hour): wait for the next connection again
  let ready = false;
  $: if (ready && !$session.loggedIn && $session.connectPending && !timer && !signinError && !$heldOut) startTimer();
  function signInAgain(): void { heldOut.set(false); signinError = ""; startTimer(); }
  // Back from the VATSIM sign-in page: say what happened if it did not work out
  function readConnectResult(): void {
    try {
      const u = new URL(location.href);
      const c = u.searchParams.get("connect");
      if (!c) return;
      connectNote = c === "limit" || c === "full" ? "Sign-in is not available right now. Try again later."
        : c === "blocked" ? "This CID is blocked. Contact info@vnaaats.com."
        : c === "notlisted" ? "Your VATSIM account does not hold an oceanic rating (C1, C3, I1, I3, SUP or ADM), so it cannot sign in. Students: ask your instructor to give you access for your session."
        : c === "refused" ? "VATSIM did not accept that sign-in. Try again."
        : "";
      u.searchParams.delete("connect");
      history.replaceState(null, "", u.pathname + (u.search ? u.search : "") + u.hash);
    } catch (e) { /* no address to read */ }
  }

  onMount(() => {
    loadSaved();
    readConnectResult();
    sess.rememberKey("");                           // an old saved key from before VATSIM sign-in is no longer used
    sess.refreshSession().then(() => { ready = true; if ($session.connectPending && !$session.loggedIn && !$heldOut) startTimer(); });
    // Ask again now and then, so a session that has run out brings the sign-in screen back
    const t = setInterval(sess.refreshSession, 30000);
    return () => { clearInterval(t); stopTimer(); };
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
          {#if $session.connectPending && $heldOut}
            <div class="mb-2 text-lg font-bold">You have signed out</div>
            <div class="mb-3 text-sm opacity-90">You will not be signed in again by itself. Press the button when you want to sign in again (you need to be connected to VATSIM on an oceanic position).</div>
            <button class="px-3 py-1 font-bold bg-blue-10 text-black" on:click={signInAgain}>Sign in again</button>
            <button class="ml-4 text-sm underline opacity-80" on:click={differentAccount}>Use a different account</button>
          {:else if $session.connectPending}
            <div class="mb-2 text-lg font-bold text-yellow-300">Awaiting an active VATSIM connection</div>
            <div class="mb-3 text-sm opacity-90">You are signed in with VATSIM. Connect to VATSIM in EuroScope on your oceanic position (for example NAT_FSS, CZQO_FSS or EGGX_CTR). The display opens by itself, on that position, as soon as you are connected.</div>
            {#if signinError}<div class="mb-3 text-sm text-yellow-300">{signinError}</div>{/if}
            {#if accessError}<div class="mb-3 text-sm text-yellow-300">{accessError}</div>{/if}
            <div class="mt-3 p-2 text-sm border border-blue-10 bg-blue-4" aria-label="Start up Flow">
              <div class="font-bold mb-1">Start up Flow</div>
              <div class="opacity-90">Once you are connected, the display works through these steps by itself:</div>
              <ol class="list-decimal ml-5 mt-1 opacity-90">
                <li>Connect to CPDLC.</li>
                <li>Send the automated RCL messages (and, for aircraft under 30 minutes from their oceanic entry point, the voice clearance message).</li>
                <li>Choose which aircraft to send Contact Me to.</li>
              </ol>
              <div class="mt-2 p-1 border border-yellow-300 text-yellow-300"><b>Warning:</b> during this process the mouse pointer is taken over and used by vNAAATS to type into EuroScope. Please do not move the mouse or change windows until it has finished.</div>
            </div>
            <div class="text-sm mb-1 opacity-80">{waiting ? "Checking every few seconds..." : "Stopped."}</div>
            <button class="mt-2 mr-4 text-sm underline opacity-80" on:click={differentAccount}>Use a different account</button>
          {:else}
            {#if $session.vatsim}
              <div class="mb-3 text-sm opacity-90">Sign in with VATSIM first. We check your VATSIM account holds an oceanic rating (C1 or above) before the display opens.</div>
              <button class="w-full py-2 font-bold bg-blue-10 text-black" on:click={sess.vatsimLogin}>Sign in with VATSIM</button>
              <div class="mt-3 p-2 text-sm border border-blue-10 bg-blue-4" aria-label="Start up Flow">
              <div class="font-bold mb-1">Start up Flow</div>
              <div class="opacity-90">Once you are connected, the display works through these steps by itself:</div>
              <ol class="list-decimal ml-5 mt-1 opacity-90">
                <li>Connect to CPDLC.</li>
                <li>Send the automated RCL messages (and, for aircraft under 30 minutes from their oceanic entry point, the voice clearance message).</li>
                <li>Choose which aircraft to send Contact Me to.</li>
              </ol>
              <div class="mt-2 p-1 border border-yellow-300 text-yellow-300"><b>Warning:</b> during this process the mouse pointer is taken over and used by vNAAATS to type into EuroScope. Please do not move the mouse or change windows until it has finished.</div>
            </div>
              <div class="mt-3 p-2 text-xs border border-yellow-300 bg-blue-4"><b>Authorised use only.</b> You must be certified and hold an active oceanic certification in order to use this software. Any instances of unauthorised use will be reported to the VATSIM Supervisors for further investigation.</div>
            {:else}
              <div class="mb-3 text-sm opacity-90">Sign-in is not available right now. Try again in a few minutes.</div>
            {/if}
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
