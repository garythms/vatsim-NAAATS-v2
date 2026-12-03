<script lang="ts">
  import { onMount, onDestroy, tick } from "svelte";
  import * as site from "../typescript/site";
  import { api, loadRrweb, sleep } from "../typescript/coach_lib";
  // Hidden page for instructors: not linked from the public pages and not indexed. Everything on it needs the instructor password.
  // Watch a student's flight data display live, point at things on it, send a short note. The server only relays: nothing here can click or type for the student.

  type Sess = { id: string; code: string; instructor: string; expires: number; ended: string; student: { cid: string; name: string; position: string } | null; studentOnline: boolean };

  let token = "";
  let name = "";
  let passphrase = "";
  let error = "";
  let busy = false;
  let off = false;                       // the server has instructor sessions switched off
  let sessions: Sess[] = [];
  let current: Sess | null = null;       // the session being watched
  let notice = "";                       // a line shown over the picture ("the student left", "session ended")
  let pointerOn = true;
  let noteText = "";
  let noteSent = "";
  let confirmEnd = false;
  let copied = "";
  let left = "";
  let area: HTMLDivElement;
  let frame: HTMLDivElement;
  let stage: HTMLDivElement;
  let capture: HTMLDivElement;
  let rr: any = null;
  let replayer: any = null;
  let pending: any[] = [];
  let dims: { width: number; height: number } | null = null;
  let loop = 0;                          // bumps whenever a watch loop should stop
  let listTimer: any = null;
  let clock: any = null;
  let ro: ResizeObserver | null = null;

  onMount(() => {
    site.setTitle("Instructor session");
    document.body.style.opacity = "100%";
    const m = document.createElement("meta");
    m.name = "robots";
    m.content = "noindex, nofollow";
    document.head.appendChild(m);
    try { name = sessionStorage.getItem("vnaaats.instructor") ?? ""; token = sessionStorage.getItem("vnaaats.coachToken") ?? ""; } catch (e) { /* fine without it */ }
    clock = setInterval(tickClock, 1000);
    if (token) void home();
    else void api("GET", "/coach/status").then((r) => { off = r.status === 200 && r.data.enabled !== true; });
    if (typeof ResizeObserver !== "undefined") { ro = new ResizeObserver(() => fit()); }
  });
  onDestroy(() => { loop++; if (listTimer) clearInterval(listTimer); if (clock) clearInterval(clock); if (ro) ro.disconnect(); });

  function tickClock() {
    if (!current) { left = ""; return; }
    const s = Math.max(0, Math.floor(current.expires - Date.now() / 1000));
    left = s <= 0 ? "ended" : Math.floor(s / 3600) + "h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0") + "m left";
  }

  function signOut(msg: string = "") {
    loop++; token = ""; current = null; sessions = []; resetReplayer();
    try { sessionStorage.removeItem("vnaaats.coachToken"); } catch (e) { /* nothing kept */ }
    if (listTimer) { clearInterval(listTimer); listTimer = null; }
    error = msg;
  }

  async function login() {
    error = ""; busy = true;
    const r = await api("POST", "/coach/login", { passphrase, name });
    busy = false;
    if (r.status === 404) { off = true; return; }
    if (r.status !== 200) { error = r.data.error ?? "Something went wrong"; return; }
    token = r.data.token; passphrase = "";
    try { sessionStorage.setItem("vnaaats.coachToken", token); sessionStorage.setItem("vnaaats.instructor", name); } catch (e) { /* fine without it */ }
    await home();
  }

  async function refreshList() {
    const r = await api("GET", "/coach/list", undefined, token);
    if (r.status === 401 || r.status === 404) { signOut("Please sign in again."); return; }
    if (r.status === 200) sessions = r.data.sessions ?? [];
  }
  async function home() {
    loop++; current = null; resetReplayer(); notice = ""; confirmEnd = false;
    await refreshList();
    if (!token) return;
    if (listTimer) clearInterval(listTimer);
    listTimer = setInterval(refreshList, 5000);
  }

  async function start() {
    error = ""; busy = true;
    const r = await api("POST", "/coach/start", {}, token);
    busy = false;
    if (r.status === 401) { signOut("Please sign in again."); return; }
    if (r.status !== 200) { error = r.data.error ?? "Could not start a session"; return; }
    await watch(r.data);
  }

  // ---- watching ----
  async function watch(s: Sess) {
    if (listTimer) { clearInterval(listTimer); listTimer = null; }
    current = s; notice = ""; confirmEnd = false; noteSent = "";
    resetReplayer();
    await tick();
    if (ro && area) ro.observe(area);
    try { rr = await loadRrweb(true); } catch (e) { error = (e as Error).message; return; }
    const mine = ++loop;
    let since = 0;
    let key = "";
    while (mine === loop) {
      const r = await api("GET", "/coach/watch?id=" + encodeURIComponent(s.id) + "&since=" + since + "&wait=20&k=" + encodeURIComponent(key), undefined, token);
      if (mine !== loop) return;
      if (r.status === 0) { notice = "Cannot reach the server, trying again..."; await sleep(2000); continue; }
      if (r.status === 401) { signOut("Please sign in again."); return; }
      if (r.status !== 200) { notice = "This session is no longer running."; return; }
      notice = "";
      const d = r.data;
      current = { id: d.id, code: d.code, instructor: d.instructor, expires: d.expires, ended: d.ended, student: d.student, studentOnline: d.studentOnline };
      if (d.reset) resetReplayer();
      since = d.next;
      key = d.key ?? "";
      feed(d.events ?? []);
      if (d.ended) { notice = d.ended === "expired" ? "The session reached its time limit." : "Session ended."; return; }
      if (!d.student) notice = replayer ? "The student has left the session." : "";
    }
  }

  function resetReplayer(keepSize: boolean = false) {
    pending = []; queue = []; warming = false; if (!keepSize) dims = null;
    if (replayer) { try { replayer.pause(); } catch (e) { /* already stopped */ } replayer = null; }
    if (stage) stage.innerHTML = "";
  }

  /** Events from the student. A batch holding a full picture rebuilds the display (the picture goes in as the starting point, everything that
   *  came with it is added on top); later batches are added as they come.
   *  Every event is re-stamped with this computer's clock, a moment from now. The library draws an event that is "in the past" without
   *  finishing its DOM changes, and the two computers' clocks need not agree anyway; a live picture only ever wants "as soon as possible, in order". */
  let lastStamp = 0;
  function stamp(e: any, ahead: number) {
    lastStamp = Math.max(lastStamp + 0.001, Date.now() + ahead);
    e.timestamp = lastStamp;
  }

  function feed(evs: any[]) {
    for (const e of evs) if (e.type === 4 && e.data && e.data.width) dims = { width: e.data.width, height: e.data.height };
    let lastFull = -1;
    evs.forEach((e, i) => { if (e.type === 2) lastFull = i; });
    if (lastFull >= 0) {
      const from = lastFull > 0 && evs[lastFull - 1].type === 4 ? lastFull - 1 : lastFull;
      if (replayer) resetReplayer(true);
      const start = evs.slice(from, lastFull + 1);
      if (start.length < 2) start.unshift({ type: 4, timestamp: 0, data: { href: "", width: dims ? dims.width : 1500, height: dims ? dims.height : 820 } });
      start.forEach((e, i) => { e.timestamp = Date.now() - 10000 + i; });
      pending = start;
      build();
      queue = evs.slice(lastFull + 1);
      warming = true;                        // events added in the same instant the picture is drawn are lost by the library: add them a moment later
      const mine = replayer;
      setTimeout(() => { if (replayer !== mine) return; warming = false; drain(); }, 120);
    } else if (replayer) {
      queue.push(...evs);
      if (!warming) drain();
    }
    if (replayer) unpause();
  }
  let queue: any[] = [];
  let warming = false;
  function drain() {
    if (!replayer) { queue = []; return; }
    for (const e of queue) { stamp(e, 5); replayer.addEvent(e); }
    queue = [];
    unpause();
  }

  function build() {
    if (!stage || !rr) return;
    stage.innerHTML = "";
    replayer = new rr.Replayer(pending, { root: stage, liveMode: true, mouseTail: false, showWarning: false, showDebug: false, skipInactive: false });
    pending = [];
    replayer.on("resize", (d: any) => { if (d && d.width) { dims = { width: d.width, height: d.height }; fit(); } });
    replayer.on("fullsnapshot-rebuilded", unpause);
    replayer.startLive();
    unpause();
    fit();
  }

  /** The library marks the page it draws as paused until it is "played", and a paused page freezes animations (the FDD fades in on load). A live picture is never paused. */
  function unpause() {
    try { replayer.iframe.contentDocument.documentElement.classList.remove("rrweb-paused"); } catch (e) { /* not drawn yet */ }
  }

  /** Scale the student's screen to the space available; the picture and the pointer layer stay the same size so positions line up. */
  function fit() {
    if (!replayer || !dims || !area || !frame) return;
    const s = Math.min(area.clientWidth / dims.width, area.clientHeight / dims.height);
    if (!(s > 0)) return;
    const w = replayer.wrapper as HTMLElement;
    w.style.transformOrigin = "top left";
    w.style.transform = "scale(" + s + ")";
    frame.style.width = Math.floor(dims.width * s) + "px";
    frame.style.height = Math.floor(dims.height * s) + "px";
  }

  // ---- pointing ----
  let sendingPtr = false;
  let latest: { x: number; y: number } | null = null;
  function where(e: MouseEvent): { x: number; y: number } {
    const r = capture.getBoundingClientRect();
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) };
  }
  async function move(e: MouseEvent) {
    if (!pointerOn || !current) return;
    latest = where(e);
    if (sendingPtr) return;
    sendingPtr = true;
    while (latest && current) {
      const p = latest; latest = null;
      await api("POST", "/coach/send", { id: current.id, cmd: { t: "ptr", x: p.x, y: p.y } }, token);
      await sleep(45);
    }
    sendingPtr = false;
  }
  function click(e: MouseEvent) {
    if (!current) return;
    const p = where(e);
    void api("POST", "/coach/send", { id: current.id, cmd: { t: "ping", x: p.x, y: p.y } }, token);
  }
  function clearMarks() { if (current) void api("POST", "/coach/send", { id: current.id, cmd: { t: "clear" } }, token); }
  function refreshPicture() { if (current) void api("POST", "/coach/send", { id: current.id, cmd: { t: "snap" } }, token); }
  async function sendNote() {
    const t = noteText.trim();
    if (!t || !current) return;
    const r = await api("POST", "/coach/send", { id: current.id, cmd: { t: "note", text: t } }, token);
    if (r.status === 200 && r.data.ok) { noteSent = "Sent: " + t; noteText = ""; } else noteSent = "Could not send";
  }
  async function endSession() {
    if (!current) return;
    if (!confirmEnd) { confirmEnd = true; return; }
    await api("POST", "/coach/end", { id: current.id }, token);
    await home();
  }
  async function backToList() { await home(); }

  async function copy(what: string, text: string) {
    try { await navigator.clipboard.writeText(text); copied = what; setTimeout(() => (copied = ""), 1500); } catch (e) { /* the text is selectable too */ }
  }
  $: joinLink = current ? location.origin + "/fdd?join=" + current.code : "";
</script>

<div class="min-h-screen bg-blue-1 text-white font-web flex flex-col items-center px-4 py-6">
  {#if !token}
    <div class="max-w-xl w-full">
      <h1 class="text-4xl font-bold mb-2">vNAAATS - instructor session</h1>
      {#if off}
        <div class="p-3 mb-4 border-2 border-yellow-300 bg-blue-3">Instructor sessions are not switched on for this server.</div>
      {:else}
        <p class="opacity-80 mb-6">For instructors. Watch a student's flight data display live while they use it, point at things on it, and send them a short note. You cannot click or type for them, and they can stop sharing at any time.</p>
        <form on:submit|preventDefault={login}>
          <label class="block mb-3">Instructor password<input class="block w-full p-2 text-black" type="password" bind:value={passphrase} autocomplete="off" /></label>
          <label class="block mb-4">Your name or CID (the student sees it)<input class="block w-full p-2 text-black" bind:value={name} autocomplete="off" /></label>
          {#if error}<div class="p-3 mb-4 border-2 border-red-500 bg-blue-3">{error}</div>{/if}
          <button class="px-5 py-2 font-bold bg-blue-10 text-black" type="submit" disabled={busy || !passphrase || !name.trim()}>{busy ? "Please wait..." : "Sign in"}</button>
        </form>
      {/if}
    </div>
  {:else if !current}
    <div class="max-w-xl w-full">
      <div class="flex flex-row justify-between items-baseline mb-2">
        <h1 class="text-4xl font-bold">Instructor session</h1>
        <button class="text-sm underline opacity-80" on:click={() => signOut()}>Sign out</button>
      </div>
      <p class="opacity-80 mb-5">Start a session, then give the student the code. They sign in to the FDD, choose <b>Position &#9662; &rarr; Instructor session</b> and type it. A session lasts 2 hours.</p>
      {#if error}<div class="p-3 mb-4 border-2 border-red-500 bg-blue-3">{error}</div>{/if}
      <button class="px-5 py-2 font-bold bg-blue-10 text-black mb-6" disabled={busy} on:click={start}>{busy ? "Please wait..." : "Start a new session"}</button>
      {#if sessions.length}
        <h2 class="text-xl font-bold mb-2">Sessions running now</h2>
        {#each sessions as s}
          <div class="flex flex-row items-center justify-between gap-3 p-3 mb-2 border-2 border-blue-6 bg-blue-3">
            <div>
              <div class="font-mono text-xl tracking-widest">{s.code}</div>
              <div class="text-sm opacity-80">{s.student ? s.student.name + " (" + s.student.position + ")" + (s.studentOnline ? "" : ", not connected") : "waiting for a student"} - started by {s.instructor}</div>
            </div>
            <button class="px-4 py-1 font-bold bg-blue-10 text-black" on:click={() => watch(s)}>Open</button>
          </div>
        {/each}
      {/if}
    </div>
  {:else}
    <div class="w-full flex flex-col" style="height: calc(100vh - 3rem);">
      <div class="flex flex-row flex-wrap items-center gap-x-4 gap-y-2 mb-2">
        <button class="px-3 py-1 text-sm font-bold border-2 border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={backToList}>&larr; Sessions</button>
        <div class="flex flex-row items-baseline gap-2">
          <span class="opacity-70 text-sm">Join code</span>
          <span class="font-mono text-3xl tracking-widest select-all">{current.code}</span>
          <button class="px-2 py-0.5 text-xs font-bold bg-blue-10 text-black" on:click={() => copy("code", current ? current.code : "")}>{copied === "code" ? "Copied" : "Copy"}</button>
          <button class="px-2 py-0.5 text-xs font-bold bg-blue-10 text-black" title={joinLink} on:click={() => copy("link", joinLink)}>{copied === "link" ? "Copied" : "Copy link"}</button>
        </div>
        <div class="text-sm">
          {#if current.student}
            <span class={current.studentOnline ? "text-green-300 font-bold" : "text-yellow-300 font-bold"}>{current.studentOnline ? "Connected" : "Not connected"}</span>: {current.student.name} ({current.student.position})
          {:else}
            <span class="text-yellow-300 font-bold">Waiting for the student</span> to type the code
          {/if}
          <span class="opacity-60 ml-2">{left}</span>
        </div>
        <div class="flex-1"></div>
        <button class="px-3 py-1 text-sm font-bold border-2 {confirmEnd ? 'border-red-300 bg-red-700' : 'border-blue-10 bg-blue-4 hover:bg-blue-10 hover:text-black'}" on:click={endSession}>{confirmEnd ? "Really end for everyone?" : "End session"}</button>
      </div>

      <div class="flex flex-row flex-wrap items-center gap-x-3 gap-y-2 mb-2 text-sm">
        <label class="flex items-center gap-1"><input type="checkbox" bind:checked={pointerOn} /> Show my pointer to the student</label>
        <span class="opacity-70">Click on the screen to highlight a spot.</span>
        <button class="px-2 py-0.5 font-bold border border-blue-6 bg-blue-4 hover:bg-blue-10 hover:text-black" on:click={clearMarks}>Clear highlights</button>
        <button class="px-2 py-0.5 font-bold border border-blue-6 bg-blue-4 hover:bg-blue-10 hover:text-black" title="Ask the student's display for a fresh picture if this one looks wrong" on:click={refreshPicture}>Refresh picture</button>
        <form class="flex flex-row gap-1 flex-1 min-w-max" on:submit|preventDefault={sendNote}>
          <input class="flex-1 px-2 py-0.5 text-black min-w-0" style="min-width: 14rem;" maxlength="240" placeholder="Short note to show on the student's screen" bind:value={noteText} />
          <button class="px-3 py-0.5 font-bold bg-blue-10 text-black" type="submit" disabled={!noteText.trim()}>Send note</button>
        </form>
      </div>
      {#if noteSent}<div class="text-xs opacity-70 mb-1 truncate">{noteSent}</div>{/if}
      {#if error}<div class="p-2 mb-2 border-2 border-red-500 bg-blue-3 text-sm">{error}</div>{/if}

      <div bind:this={area} class="relative flex-1 min-h-0 flex items-start justify-center bg-black border-2 border-blue-6 overflow-hidden">
        <div bind:this={frame} class="relative overflow-hidden" style="width: 0; height: 0;">
          <div bind:this={stage}></div>
          <div bind:this={capture} class="absolute inset-0" style="cursor: crosshair;" on:mousemove={move} on:click={click}></div>
        </div>
        {#if notice || !replayer}
          <div class="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div class="px-4 py-2 bg-blue-3 border-2 border-blue-10 text-center">{notice || (current.student ? "Waiting for the student's screen..." : "Give the student the code above: Position ▾ → Instructor session.")}</div>
          </div>
        {/if}
      </div>
    </div>
  {/if}
</div>
