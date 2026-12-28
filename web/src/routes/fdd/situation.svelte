<script lang="ts">
  // Situation display (read-only): the North Atlantic on a map with every flight, for the new layout. Nothing here sends anything.
  // Select a flight on the map and the strip is selected (same as clicking a strip); select a strip and the map highlights it.
  // Built to stay readable when the NAT is busy: the default shows a small symbol for each flight and a tag only for the ones that matter.
  import { onMount, onDestroy } from "svelte";
  import * as dataHandler from "../../typescript/fdd/data";
  import { neighbours, firsFor } from "../../typescript/fdd/neighbours";
  import { cpdlcStatus, cpdlcAttention } from "../../typescript/fdd/cpdlc";

  export let items: any[] = [];            // the FDD's flights as derived by the new layout: { cs, tone, mine, tracked, lane, ac }
  export let selCs: string = "";
  export let onPick: (cs: string) => void = () => {};
  export let tickN: number = 0;
  export let compact: boolean = false;     // the map-first screen: one slim toolbar row, the rest under "Options"
  let optionsOpen: boolean = false;
  let barEl: HTMLDivElement;
  let trailEl: HTMLDivElement;
  let docked: boolean = false;            // on the map-first screen the toolbar moves up into the page's top bar (the element #hdr-slot)

  const apiBase: string = dataHandler.apiBase;
  const FONT: string = "ATC, 'DejaVu Sans Mono', Courier, monospace";   // the vNAAATS font the traditional strips use


  type Fl = { cs: string; lat: number; lon: number; hdg: number; gs: number; alt: number; type: string; dep: string; arr: string; t0: number; mach?: number };
  type RoutePt = { name: string; lat: number; lon: number; eta: string };
  const PLANE: number[][] = [[0, -8], [-1, -7], [-1, -2], [-8, 3], [-8, 4], [-1, 2], [-1, 7], [-4, 9], [-4, 10], [0, 9], [4, 10], [4, 9], [1, 7], [1, 2], [8, 4], [8, 3], [1, -2], [1, -7]];
  type Sym = { f: Fl; x: number; y: number; lat: number; lon: number; tone: string; mine: boolean; oceanic: boolean; alert: boolean; fl: number; track: string; mach: number; voice: string; msg: boolean; tracked: boolean; cpdlc: boolean; nt: boolean };

  // ---- the two looks ----
  const LOOKS: Record<string, any> = {
    classic: { bg: "#0C1827", water: "#08111d", grid: "#12263d", coast: "#4a79ad", fir: "#93B5DE", label: "#78A2D5", track: ["#7fd1ff", "#9be58a", "#ffd37a", "#ff9ad5", "#c9a6ff"], other: "#5d7fa8", ok: "#5da9ff", mine: "#6dff8f", wait: "#ffd24d", alert: "#ff4d4d", hand: "#ffffff", idle: "#5da9ff", sel: "#ffff66", text: "#b4e5ff", panel: "#1D395D", border: "#b4e5ff" },
    modern: { bg: "#0E1318", water: "#0B1015", grid: "#16202a", coast: "#3a4d5e", fir: "#6f8294", label: "#7f93a5", track: ["#3FD0C0", "#6AA5FF", "#F2B24C", "#D68CFF", "#8BD36B"], other: "#5b6b79", ok: "#3FD0C0", mine: "#8BE87B", wait: "#F2B24C", alert: "#FF6B5E", hand: "#6AA5FF", idle: "#93A4B3", sel: "#ffffff", text: "#E6EDF3", panel: "#151C23", border: "#243039" },
    // the look of the real oceanic display: near-black, white diamonds, yellow tracks, teal fix names, orange for the flight you picked
    gander: { bg: "#08081a", water: "#08081a", grid: "#15153a", coast: "#2c8f94", fir: "#3d6bff", label: "#33d6a6", track: ["#f6c928", "#ffb000"], other: "#ffffff", ok: "#ffffff", mine: "#ffb000", wait: "#ffd23a", alert: "#ff4d4d", hand: "#4fe3ff", idle: "#ffffff", sel: "#ff9a1f", text: "#e8e8ff", panel: "#14143a", border: "#3b3b7a" },
  };
  let look: string = "gander";
  $: C = LOOKS[look];

  // ---- settings (kept in this browser) ----
  function load(k: string, d: string): string { try { return localStorage.getItem("vnaaats.sit." + k) || d; } catch (e) { return d; } }
  function keep(k: string, v: string): void { try { localStorage.setItem("vnaaats.sit." + k, v); } catch (e) { /* not saved */ } }
  let tagMach: boolean = load("tagMach", "0") === "1";       // extra items on every tag (the tag always has the callsign and level)
  let tagType: boolean = load("tagType", "0") === "1";
  let tagDest: boolean = load("tagDest", "0") === "1";
  let scope: string = load("scope", "oceanic");          // oceanic | all
  let source: string = "live";                           // live | demo12 | demo60
  let showFir: boolean = load("fir", "1") === "1";
  let showFixes: boolean = load("fixes", "1") === "1";
  let firAll: boolean = load("firAll", "0") === "1";        // off: only the areas we work (oceanic and delegated blocks); on: every FIR
  let fs: number = Math.max(10, Math.min(20, parseInt(load("fs", "13"), 10) || 13));   // text size on the map
  let probeSame: boolean = false;                        // show the other flights at the picked flight's level
  let probeFl: number = 0;                               // or at this level (for a level change): 0 = off
  let showTracks: boolean = load("tracks", "1") === "1";
  let showTrails: boolean = load("trails", "0") === "1";
  let onlyMine: boolean = false;
  let lvlLo: number = 0;
  let lvlHi: number = 999;
  look = load("look", "gander");
  if (!LOOKS[look]) look = "gander";
  $: keep("tagMach", tagMach ? "1" : "0"); $: keep("tagType", tagType ? "1" : "0"); $: keep("tagDest", tagDest ? "1" : "0"); $: keep("scope", scope); $: keep("look", look);
  $: keep("fir", showFir ? "1" : "0"); $: keep("firAll", firAll ? "1" : "0"); $: keep("fs", String(fs)); $: keep("fixes", showFixes ? "1" : "0"); $: keep("tracks", showTracks ? "1" : "0"); $: keep("trails", showTrails ? "1" : "0");

  // ---- map data ----
  let map: { coast: number[][][]; fir: number[][][]; firId?: string[]; fixes: Record<string, number[]> } | null = null;
  let mapError: string = "";
  let flights: Fl[] = [];
  let feedTime: number = 0;
  let liveError: string = "";
  const trails: Map<string, number[][]> = new Map();   // callsign -> recent [lat, lon]

  async function loadMap(): Promise<void> {
    try { const r = await fetch(apiBase + "/sit-map.json"); map = await r.json(); } catch (e) { mapError = "The map data could not be loaded."; }
  }
  async function loadLive(): Promise<void> {
    if (source !== "live") return;
    try {
      const r = await fetch(apiBase + "/GetSituation", { credentials: "same-origin" });
      if (r.status === 401) { liveError = "Sign in with a position to see traffic."; flights = []; return; }
      const d: any = await r.json();
      const now = Date.now();
      flights = (d.flights || []).map((f: any) => ({ cs: f.cs, lat: f.lat, lon: f.lon, hdg: f.hdg, gs: f.gs, alt: f.alt, type: f.type, dep: f.dep, arr: f.arr, t0: now }));
      feedTime = d.updated ? d.updated * 1000 : now;
      liveError = flights.length === 0 ? "No traffic in the North Atlantic box right now." : "";
      for (const f of flights) { const t = trails.get(f.cs) || []; t.push([f.lat, f.lon]); if (t.length > 12) t.shift(); trails.set(f.cs, t); }
    } catch (e) { liveError = "The server could not be reached."; }
  }

  // The selected flight's filed route (from the server's copy of its flight plan): a line through its fixes, with the times
  let routePts: RoutePt[] = [];
  let routeFor: string = "";
  let routeAt: number = 0;
  const routeCache: Map<string, { at: number; pts: RoutePt[] }> = new Map();
  async function loadRoute(cs: string): Promise<void> {
    routeFor = cs;
    if (!cs || source !== "live") { routePts = []; return; }
    const c = routeCache.get(cs);
    if (c && Date.now() - c.at < 60000) { routePts = c.pts; return; }
    routePts = c ? c.pts : [];
    try {
      const r = await fetch(apiBase + "/GetRoute?callsign=" + encodeURIComponent(cs), { credentials: "same-origin" });
      const pts: RoutePt[] = r.ok ? ((await r.json()).points || []) : [];
      routeCache.set(cs, { at: Date.now(), pts });
      if (routeFor === cs) { routePts = pts; routeAt = Date.now(); draw(); }
    } catch (e) { /* no route line this time */ }
  }
  $: loadRoute(selCs);

  // Invented traffic for testing how it looks when busy (not real flights)
  function demoFlights(n: number): Fl[] {
    let seed = 12345;
    const rnd = (): number => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
    const codes = ["BAW", "AAL", "DAL", "UAL", "ACA", "DLH", "AFR", "KLM", "VIR", "EIN", "IBE", "SWR", "WJA", "TSC", "ICE", "UAE", "JBU", "NJA", "CFG", "TAP"];
    const ports = ["KJFK", "CYYZ", "KBOS", "KORD", "CYUL", "KEWR", "EGLL", "LFPG", "EIDW", "EHAM", "EDDF", "LEMD"];
    const types = ["B789", "A359", "A333", "B77W", "A388", "B38M", "A321", "B772", "A332", "GLF6"];
    const out: Fl[] = [];
    const lanes: number[] = [];
    for (let l = 50; l <= 62; l += 1) lanes.push(l);
    for (let i = 0; i < n; i++) {
      const lat = lanes[Math.floor(rnd() * lanes.length)] + (rnd() < 0.15 ? 0.5 : 0);
      const east = lat < 56 ? rnd() < 0.85 : rnd() < 0.4;
      out.push({ cs: codes[Math.floor(rnd() * codes.length)] + (100 + Math.floor(rnd() * 899)), lat, lon: -50 + rnd() * 40, hdg: east ? 80 + Math.floor(rnd() * 12) : 260 + Math.floor(rnd() * 12),
        gs: 430 + Math.floor(rnd() * 70), mach: 78 + Math.floor(rnd() * 8), alt: (330 + Math.floor(rnd() * 9) * 10) * 100, type: types[Math.floor(rnd() * types.length)], dep: east ? ports[Math.floor(rnd() * 6)] : ports[6 + Math.floor(rnd() * 6)], arr: east ? ports[6 + Math.floor(rnd() * 6)] : ports[Math.floor(rnd() * 6)], t0: Date.now() });
    }
    return out;
  }
  $: if (source !== "live") { flights = demoFlights(source === "demo12" ? 12 : 60); liveError = ""; feedTime = Date.now(); }

  // ---- view ----
  let canvas: HTMLCanvasElement;
  let wrap: HTMLDivElement;
  let W = 900, H = 600;
  let cLat = 54, cLon = -30, ppd = 30;          // centre of the view and pixels per degree of latitude
  let fitted = false;
  const COS: number = Math.cos((54 * Math.PI) / 180);
  function px(lat: number, lon: number): number[] { return [W / 2 + (lon - cLon) * COS * ppd, H / 2 - (lat - cLat) * ppd]; }
  let touched = false;                          // the controller has panned or zoomed: stop re-fitting when the window changes size
  const EAST = -3.2;                            // the map data ends at the west of Ireland/UK: that edge sits on the right edge of the window, nothing is wasted to the east
  function fit(): void {
    touched = false;
    cLat = 53.5; cLon = -33;
    const base = Math.min(H / 21, W / (52 * COS));
    const wide = Math.min(W / (62 * COS), H / 17);      // a wide window zooms in a little so the Atlantic fills the width (never less than 17 degrees of latitude)
    ppd = Math.max(base, wide);
    ppd = Math.max(ppd, Math.min(W / (66 * COS), H / 15));   // and no more than about 66 degrees of longitude (the map data stops at 72W)
    cLon = EAST - W / (2 * COS * ppd);
    draw();
  }

  // ---- what to draw ----
  let syms: Sym[] = [];
  let hover: string = "";
  let shown = 0, total = 0;
  const NOW_S = (): number => Date.now();

  function flOf(f: Fl): number { return Math.round(f.alt / 100); }
  // Demo flights get a mix of states so every colour can be seen: a few of yours, a few needing action
  function demoState(cs: string): { tone: string; mine: boolean } {
    let h = 7; for (let i = 0; i < cs.length; i++) h = (h * 31 + cs.charCodeAt(i)) % 1009;
    const k = h % 20;
    return k === 0 ? { tone: "alert", mine: false } : k === 1 ? { tone: "wait", mine: false } : k === 2 ? { tone: "hand", mine: false } : k < 6 ? { tone: "ok", mine: true } : { tone: "idle", mine: false };
  }

  function build(): void {
    const byCs: Map<string, any> = new Map();
    for (const i of items) byCs.set(String(i.cs), i);
    const out: Sym[] = [];
    const t = NOW_S();
    total = flights.length;
    for (const f of flights) {
      const dt = Math.min(120, (t - f.t0) / 1000);                    // move it along its heading between feed updates
      const nm = (f.gs * dt) / 3600;
      const h = (f.hdg * Math.PI) / 180;
      const lat = f.lat + (nm * Math.cos(h)) / 60;
      const lon = f.lon + (nm * Math.sin(h)) / (60 * Math.cos((f.lat * Math.PI) / 180));
      const it = byCs.get(f.cs);
      const ds0 = source !== "live" ? demoState(f.cs) : null;
      const oceanic = !!it || source !== "live";
      if (scope === "oceanic" && !oceanic) continue;
      const fl = it && it.ac && it.ac.AssignedLevel > 0 ? it.ac.AssignedLevel : flOf(f);
      if (fl < lvlLo || fl > lvlHi) continue;
      if (onlyMine && !(ds0 ? ds0.mine : it && it.mine)) continue;
      const ds = source !== "live" ? demoState(f.cs) : null;
      const tone: string = ds ? ds.tone : it ? it.tone : "idle";
      const p = px(lat, lon);
      out.push({ f, x: p[0], y: p[1], lat, lon, tone, mine: ds ? ds.mine : !!(it && it.mine), oceanic, alert: tone === "alert" || tone === "wait" || tone === "hand", fl, track: it ? String(it.lane || "") : "", mach: it && it.ac && it.ac.AssignedMach > 0 ? it.ac.AssignedMach : f.mach || 0, tracked: !!(it && it.tracked) || source !== "live", voice: it && it.ac ? String(it.ac.VoiceMode || "") : "", msg: (($cpdlcStatus.unread || {})[f.cs] || 0) > 0 || $cpdlcAttention.has(f.cs), cpdlc: !!(it && it.ac && it.ac.Cpdlc), nt: !!(it && it.ac && it.ac.NtSent) });
    }
    syms = out;
    shown = out.length;
  }

  function colourOf(s: Sym): string {
    if (s.tone === "alert") return C.alert;
    if (s.tone === "hand") return C.hand;
    if (s.tone === "wait") return C.wait;
    if (s.mine) return C.mine;
    if (!s.oceanic) return C.other;
    return C.ok;
  }

  function draw(): void {
    if (!canvas || !C) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = C.water; ctx.fillRect(0, 0, W, H);
    build();
    // graticule
    ctx.lineWidth = 1; ctx.strokeStyle = C.grid; ctx.fillStyle = C.label; ctx.font = "11px " + FONT;
    for (let lo = -70; lo <= 0; lo += 10) { const x = px(cLat, lo)[0]; if (x < 0 || x > W) continue; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); ctx.fillText(Math.abs(lo) + "W", x + 3, H - 4); }
    for (let la = 40; la <= 72; la += 2) { const y = px(la, cLon)[1]; if (y < 0 || y > H) continue; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); ctx.fillText(la + "N", 4, y - 3); }
    if (map) {
      const line = (pts: number[][]): void => { ctx.beginPath(); for (let i = 0; i < pts.length; i++) { const p = px(pts[i][0], pts[i][1]); if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]); } ctx.stroke(); };
      ctx.strokeStyle = C.coast; ctx.lineWidth = 1;
      for (const l of map.coast) line(l);
      if (showFir) {
        const on: Map<string, string> = new Map();        // boundary group -> the callsign(s) online for it
        for (const s of $neighbours) if (s.online.length) for (const id of firsFor(s.nb.id)) on.set(id, (on.get(id) ? on.get(id) + " " : "") + s.online.map((c) => c.callsign).join(" "));
        const ids = map.firId || [];
        ctx.strokeStyle = C.fir; ctx.lineWidth = 1.2; ctx.setLineDash([7, 4]);
        map.fir.forEach((l, i) => { if (!on.has(ids[i]) && (firAll || !(map as any).firEff || (map as any).firEff[i])) line(l); });
        ctx.setLineDash([]);
        if (on.size) {
          ctx.strokeStyle = "#3fd07f"; ctx.lineWidth = 2.4; ctx.globalAlpha = 0.9;
          const sums: Map<string, number[]> = new Map();
          map.fir.forEach((l, i) => { const id = ids[i]; if (!on.has(id)) return; line(l); const a = sums.get(id) || [0, 0, 0]; for (const q of l) { a[0] += q[0]; a[1] += q[1]; a[2]++; } sums.set(id, a); });
          ctx.globalAlpha = 1; ctx.fillStyle = "#3fd07f"; ctx.font = "12px " + FONT;
          sums.forEach((a, id) => { const p = px(a[0] / a[2], a[1] / a[2]); p[0] = Math.max(50, Math.min(W - 70, p[0])); p[1] = Math.max(16, Math.min(H - 14, p[1])); const tx = Array.from(new Set((on.get(id) || "").split(" "))).slice(0, 2).join(" "); ctx.fillText(tx, p[0] - ctx.measureText(tx).width / 2, p[1]); });
        }
      }
    }
    // NAT tracks
    if (showTracks) {
      let ci = 0;
      dataHandler.currentNatTracks.forEach((tr: any, id: string) => {
        const col = C.track[ci++ % C.track.length];
        const r: any[] = tr.Route || [];
        if (r.length < 2) return;
        ctx.strokeStyle = col; ctx.lineWidth = id === selTrack ? 2.6 : 1.4; ctx.globalAlpha = id === selTrack ? 1 : 0.75;
        ctx.beginPath();
        for (let i = 0; i < r.length; i++) { const p = px(r[i].latitude, r[i].longitude); if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]); }
        ctx.stroke(); ctx.globalAlpha = 1;
        const p0 = px(r[0].latitude, r[0].longitude);
        ctx.fillStyle = col; ctx.fillRect(p0[0] - 16, p0[1] - 8, 14, 14); ctx.fillStyle = "#000"; ctx.font = "12px " + FONT; ctx.fillText(id, p0[0] - 13, p0[1] + 3);
        if (ppd > 22) for (const w of r) { const p = px(w.latitude, w.longitude); ctx.strokeStyle = col; ctx.lineWidth = 1.4; ctx.beginPath(); if (look === "gander") { ctx.moveTo(p[0] - 4, p[1] - 4); ctx.lineTo(p[0] + 1, p[1]); ctx.lineTo(p[0] - 4, p[1] + 4); ctx.moveTo(p[0] - 1, p[1] - 4); ctx.lineTo(p[0] + 4, p[1]); ctx.lineTo(p[0] - 1, p[1] + 4); } else { ctx.moveTo(p[0], p[1] - 4); ctx.lineTo(p[0] + 3.5, p[1] + 3); ctx.lineTo(p[0] - 3.5, p[1] + 3); ctx.closePath(); } ctx.stroke(); if (ppd > (look === "gander" ? 70 : 34)) { ctx.fillStyle = col; ctx.font = "11px " + FONT; ctx.fillText(w.name, p[0] + 6, p[1] + 12); } }
      });
    }
    // fixes (for orientation, not for reading: names show once zoomed in a little)
    if (showFixes && map && ppd > (look === "gander" ? 24 : 55)) {
      ctx.fillStyle = C.label; ctx.strokeStyle = C.label; ctx.font = (fs - 1) + "px " + FONT; ctx.lineWidth = 1;
      const names = look === "gander" ? ppd > 60 : ppd > 90;
      for (const n in map.fixes) {
        if (look === "gander" && /\d/.test(n)) continue;      // lat/long points are not drawn on this look
        const f = map.fixes[n]; const p = px(f[0], f[1]); if (p[0] < 0 || p[0] > W || p[1] < 0 || p[1] > H) continue;
        if (look === "gander") { ctx.beginPath(); ctx.moveTo(p[0] - 3, p[1]); ctx.lineTo(p[0] + 3, p[1]); ctx.moveTo(p[0], p[1] - 3); ctx.lineTo(p[0], p[1] + 3); ctx.stroke(); if (names) ctx.fillText(n, p[0] + 4, p[1] + 4); }
        else { ctx.strokeRect(p[0] - 2, p[1] - 2, 4, 4); if (names) ctx.fillText(n, p[0] + 5, p[1] + 3); }
      }
    }
    // trails
    if (showTrails || selCs) {
      ctx.lineWidth = 1;
      for (const s of syms) {
        if (!showTrails && s.f.cs !== selCs) continue;
        const t = trails.get(s.f.cs); if (!t || t.length < 2) continue;
        ctx.strokeStyle = colourOf(s); ctx.globalAlpha = 0.55; ctx.beginPath();
        for (let i = 0; i < t.length; i++) { const p = px(t[i][0], t[i][1]); if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]); }
        ctx.lineTo(s.x, s.y); ctx.stroke(); ctx.globalAlpha = 1;
      }
    }
    // selected: its track's remaining line, and +10/+20/+30 minute dots along its heading
    const sel = syms.find((s) => s.f.cs === selCs);
    if (sel) {
      const h = (sel.f.hdg * Math.PI) / 180;
      ctx.fillStyle = C.sel; ctx.strokeStyle = C.sel; ctx.font = "11px " + FONT;
      ctx.setLineDash([2, 4]); ctx.beginPath(); ctx.moveTo(sel.x, sel.y);
      const end = px(sel.lat + (sel.f.gs * 0.75 * Math.cos(h)) / 60, sel.lon + (sel.f.gs * 0.75 * Math.sin(h)) / (60 * Math.cos((sel.lat * Math.PI) / 180)));
      ctx.lineTo(end[0], end[1]); ctx.stroke(); ctx.setLineDash([]);
      for (const m of [10, 20, 30]) {
        const nm = (sel.f.gs * m) / 60;
        const p = px(sel.lat + (nm * Math.cos(h)) / 60, sel.lon + (nm * Math.sin(h)) / (60 * Math.cos((sel.lat * Math.PI) / 180)));
        ctx.beginPath(); ctx.arc(p[0], p[1], 3, 0, 6.3); ctx.fill(); ctx.fillText("+" + m, p[0] - 8, p[1] - 7);
      }
    }
    // the selected flight's filed route: the fixes it has passed are dim, the ones ahead are bright with their times
    if (sel && routeFor === selCs && routePts.length > 1) {
      const rp = routePts.map((q) => px(q.lat, q.lon));
      let ni = 0, nd = 1e12;
      rp.forEach((q, i) => { const d = (q[0] - sel.x) * (q[0] - sel.x) + (q[1] - sel.y) * (q[1] - sel.y); if (d < nd) { nd = d; ni = i; } });
      const hh = (sel.f.hdg * Math.PI) / 180;
      let ahead = ni;                                                    // the next fix is the nearest one, or the one after it when the nearest is behind
      { const dx = rp[ni][0] - sel.x, dy = rp[ni][1] - sel.y; if (dx * Math.sin(hh) - dy * Math.cos(hh) < 0 && ni < rp.length - 1) ahead = ni + 1; }
      ctx.lineWidth = 2; ctx.strokeStyle = C.sel;
      for (let i = 1; i < rp.length; i++) { ctx.globalAlpha = i <= ahead ? 0.35 : 0.95; ctx.beginPath(); ctx.moveTo(rp[i - 1][0], rp[i - 1][1]); ctx.lineTo(rp[i][0], rp[i][1]); ctx.stroke(); }
      ctx.globalAlpha = 0.95; ctx.setLineDash([3, 4]); ctx.beginPath(); ctx.moveTo(sel.x, sel.y); ctx.lineTo(rp[ahead][0], rp[ahead][1]); ctx.stroke(); ctx.setLineDash([]);
      ctx.font = "11px " + FONT; ctx.fillStyle = C.sel;
      rp.forEach((q, i) => {
        ctx.globalAlpha = i < ahead ? 0.45 : 1;
        ctx.fillRect(q[0] - 2.5, q[1] - 2.5, 5, 5);
        const e = routePts[i].eta; const z = /^\d{4}$/.test(e) ? e + "Z" : e;
        ctx.fillText(routePts[i].name + (z && i >= ahead ? " " + z : ""), q[0] + 5, q[1] - 5);
      });
      ctx.globalAlpha = 1;
    }
    // level probe: the other flights at the picked flight's level (or at the level typed in), with their tags
    const pfl = probeFl > 0 ? probeFl : probeSame && sel ? sel.fl : 0;
    const atLevel = (s: Sym): boolean => pfl > 0 && s.fl === pfl && s.f.cs !== selCs;
    if (pfl > 0) { ctx.strokeStyle = "#4fe3ff"; ctx.lineWidth = 1.6; for (const s of syms) if (atLevel(s)) { ctx.beginPath(); ctx.arc(s.x, s.y, 12, 0, 6.3); ctx.stroke(); } ctx.fillStyle = "#4fe3ff"; ctx.font = "12px " + FONT; ctx.fillText("FL" + pfl + ": " + syms.filter(atLevel).length + " other flight(s) at this level", 14, H - 40); }
    // the red star of the plugin: the natTrak reminder (RCL) has been sent to this pilot
    const redStar = (cx: number, cy: number): void => { ctx.save(); ctx.strokeStyle = "#ff2a2a"; ctx.lineWidth = 2; ctx.beginPath(); for (let k = 0; k < 3; k++) { const an = (k * Math.PI) / 3; ctx.moveTo(cx - Math.cos(an) * 5, cy - Math.sin(an) * 5); ctx.lineTo(cx + Math.cos(an) * 5, cy + Math.sin(an) * 5); } ctx.stroke(); ctx.restore(); };
    // symbols
    const flashOn = Math.floor(Date.now() / 500) % 2 === 0;
    const boxes: number[][] = [];
    const vec = 14;
    const order = syms.slice().sort((a, b) => (a.alert ? 1 : 0) - (b.alert ? 1 : 0) || (a.f.cs === selCs ? 1 : 0) - (b.f.cs === selCs ? 1 : 0));
    for (const s of order) {
      if (s.x < -20 || s.x > W + 20 || s.y < -20 || s.y > H + 20) continue;
      const col = colourOf(s);
      const h = (s.f.hdg * Math.PI) / 180;
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(s.x, s.y); ctx.lineTo(s.x + Math.sin(h) * vec, s.y - Math.cos(h) * vec); ctx.stroke();
      // the EuroScope aircraft symbol (the same 19 points the plugin draws), turned to the heading: solid once someone tracks it, outline before
      ctx.beginPath();
      for (let k = 0; k < PLANE.length; k++) { const px0 = PLANE[k][0] * 1.15, py0 = PLANE[k][1] * 1.15; const rx = s.x + px0 * Math.cos(h) - py0 * Math.sin(h), ry = s.y + px0 * Math.sin(h) + py0 * Math.cos(h); if (k === 0) ctx.moveTo(rx, ry); else ctx.lineTo(rx, ry); }
      ctx.closePath();
      if (s.tracked || (look !== "gander" && s.oceanic)) ctx.fill(); else ctx.stroke();
      if (s.alert) { ctx.strokeStyle = col; ctx.beginPath(); ctx.arc(s.x, s.y, 9, 0, 6.3); ctx.stroke(); }
      if (s.f.cs === selCs) { ctx.strokeStyle = C.sel; ctx.lineWidth = 2; ctx.strokeRect(s.x - 12, s.y - 12, 24, 24); }
      if (s.voice === "text" || s.voice === "receive") {                 // text-only (T) and receive-only (R) pilots: a small flag on the symbol
        ctx.fillStyle = s.voice === "text" ? "#ff8a3d" : "#e6c84a"; ctx.fillRect(s.x - 16, s.y - 16, 9, 11);
        ctx.fillStyle = "#000"; ctx.font = "10px " + FONT; ctx.fillText(s.voice === "text" ? "T" : "R", s.x - 14, s.y - 7);
      }
      if (s.msg && flashOn) { ctx.strokeStyle = "#ff4fd8"; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(s.x, s.y, 15, 0, 6.3); ctx.stroke(); }   // the pilot has sent a message
    }
    // tags: every flight has callsign and level (where there is room; the selected one, yours, those needing action and the one under the mouse always get one)
    ctx.font = fs + "px " + FONT;
    const wantTag = (s: Sym): number => (s.f.cs === selCs ? 4 : s.f.cs === hover ? 3 : s.alert || s.mine || s.msg || atLevel(s) ? 2 : s.oceanic || scope === "all" ? 1 : 0);
    const cand = syms.filter((s) => wantTag(s) > 0 && s.x > 0 && s.x < W && s.y > 0 && s.y < H).sort((a, b) => wantTag(b) - wantTag(a));
    const offs = [[8, -8], [8, 18], [-8, -8], [-8, 18], [8, -22], [8, 32]];
    for (const s of cand) {
      const want = wantTag(s);
      const csText = s.cpdlc ? "[" + s.f.cs + "]" : s.f.cs;      // [CALLSIGN] = connected to CPDLC, as on the EuroScope tag
      const lines: string[] = [csText + (s.nt ? "   " : " ") + s.fl + (s.voice === "text" ? " /T/" : s.voice === "receive" ? " /R/" : "") + (s.msg ? " MSG" : "")];
      if (want >= 3) {                                          // the selected flight (and the one under the mouse) shows everything
        lines.push((s.mach > 0 ? "M" + s.mach + " " : "") + (s.f.type || "") + " " + Math.round(s.f.gs) + "kt");
        if (s.f.dep || s.f.arr) lines.push((s.f.dep || "") + ">" + (s.f.arr || ""));
      } else {
        const extra: string[] = [];
        if (tagMach && s.mach > 0) extra.push("M" + s.mach);
        if (tagType && s.f.type) extra.push(s.f.type);
        if (tagDest && s.f.arr) extra.push(s.f.arr);
        if (extra.length) lines.push(extra.join(" "));
      }
      const w = Math.max.apply(null, lines.map((t) => ctx.measureText(t).width)) + 6, h = lines.length * (fs - 1) + 2;
      let placed = false;
      for (const o of offs) {
        const bx = o[0] < 0 ? s.x + o[0] - w : s.x + o[0], by = s.y + o[1] - 10;
        if (bx < 2 || by < 2 || bx + w > W - 2 || by + h > H - 2) continue;
        if (boxes.some((b) => bx < b[2] && bx + w > b[0] && by < b[3] && by + h > b[1])) continue;
        boxes.push([bx, by, bx + w, by + h]); placed = true;
        const col = colourOf(s);
        if (want >= 3) { ctx.fillStyle = look === "classic" ? "rgba(12,24,39,0.85)" : "rgba(14,19,24,0.88)"; ctx.fillRect(bx - 2, by - 1, w + 2, h); }
        ctx.fillStyle = col;
        lines.forEach((t, k) => ctx.fillText(t, bx + 1, by + fs - 3 + k * (fs - 1)));
        if (s.nt) redStar(bx + 1 + ctx.measureText(csText).width + 6, by + fs / 2 - 1);
        break;
      }
      if (!placed && want >= 3) { ctx.fillStyle = colourOf(s); ctx.fillText(lines[0], Math.min(W - 80, s.x + 8), Math.max(12, s.y - 8)); if (s.nt) redStar(Math.min(W - 80, s.x + 8) + ctx.measureText(csText).width + 6, Math.max(12, s.y - 8) - fs / 2 + 2); }
    }
    // scale bar
    const nm100 = (100 / 60) * ppd;
    ctx.strokeStyle = C.text; ctx.fillStyle = C.text; ctx.lineWidth = 2; ctx.font = "12px " + FONT;
    ctx.beginPath(); ctx.moveTo(14, H - 18); ctx.lineTo(14 + nm100, H - 18); ctx.stroke(); ctx.fillText("100 nm", 14, H - 24);
  }

  $: selTrack = (() => { const it = items.find((i) => String(i.cs) === selCs); return it ? String(it.lane || "") : ""; })();
  $: if (canvas) { selCs, items, tickN, tagMach, tagType, tagDest, scope, source, showFir, showFixes, showTracks, showTrails, onlyMine, lvlLo, lvlHi, look, firAll, fs, probeSame, probeFl, flights, map, routePts, $neighbours, $cpdlcStatus, $cpdlcAttention, draw(); }

  // ---- mouse: pan, zoom, pick ----
  let dragging = false, moved = false, lastX = 0, lastY = 0;
  function down(e: MouseEvent): void { touched = true; dragging = true; moved = false; lastX = e.clientX; lastY = e.clientY; }
  function move(e: MouseEvent): void {
    const r = canvas.getBoundingClientRect();
    if (dragging) {
      const dx = e.clientX - lastX, dy = e.clientY - lastY;
      if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
      cLon -= dx / (COS * ppd); cLat += dy / ppd; lastX = e.clientX; lastY = e.clientY; draw(); return;
    }
    const near = nearest(e.clientX - r.left, e.clientY - r.top, 10);
    const h = near ? near.f.cs : "";
    if (h !== hover) { hover = h; draw(); }
  }
  function up(e: MouseEvent): void {
    if (dragging && !moved) {
      const r = canvas.getBoundingClientRect();
      const s = nearest(e.clientX - r.left, e.clientY - r.top, 14);
      if (s) onPick(s.f.cs);
    }
    dragging = false;
  }
  function nearest(x: number, y: number, maxD: number): Sym | null {
    let best: Sym | null = null, bd = maxD * maxD;
    for (const s of syms) { const d = (s.x - x) * (s.x - x) + (s.y - y) * (s.y - y); if (d <= bd) { bd = d; best = s; } }
    return best;
  }
  function wheel(e: WheelEvent): void {
    e.preventDefault();
    touched = true;
    const r = canvas.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    const lonAt = cLon + (mx - W / 2) / (COS * ppd), latAt = cLat - (my - H / 2) / ppd;
    ppd = Math.max(8, Math.min(220, ppd * (e.deltaY < 0 ? 1.18 : 1 / 1.18)));
    cLon = lonAt - (mx - W / 2) / (COS * ppd); cLat = latAt + (my - H / 2) / ppd;
    draw();
  }

  let timer: any = null, liveTimer: any = null, ro: any = null;
  onMount(() => {
    loadMap();
    loadLive();
    if (compact) { const slot = document.getElementById("hdr-slot"); const slotR = document.getElementById("hdr-slot-r"); if (slot && barEl) { slot.appendChild(barEl); docked = true; } if (slotR && trailEl) slotR.appendChild(trailEl); }
    try { (document as any).fonts.load("13px ATC").then(() => draw()); } catch (e) { /* no font loading API: the fallback font is used */ }
    liveTimer = setInterval(loadLive, 15000);
    timer = setInterval(draw, 500);
    ro = new ResizeObserver(() => { if (!wrap) return; W = Math.max(300, wrap.clientWidth); H = Math.max(240, wrap.clientHeight); if (!fitted || !touched) { fitted = true; fit(); } else draw(); });
    ro.observe(wrap);
  });
  onDestroy(() => { clearInterval(timer); clearInterval(liveTimer); if (ro) ro.disconnect(); });
  $: ageText = feedTime && source === "live" ? Math.max(0, Math.round((Date.now() - feedTime) / 1000)) + " s old" : source === "live" ? "" : "invented flights";
</script>

<div class="sit">
  <div class="sit-bar" class:slotted={docked} bind:this={barEl} style="background:{C.panel};border-color:{C.border};color:{C.text}">
    <slot name="lead"></slot>
    {#if !compact}    <span class="sit-grp">{compact ? "Tags: callsign, level +" : "Tag shows callsign and level, plus"}
      <label title="Add the Mach number the flight was cleared at (when known)"><input type="checkbox" bind:checked={tagMach}> Mach</label>
      <label title="Add the aircraft type"><input type="checkbox" bind:checked={tagType}> Aircraft type</label>
      <label title="Add the destination"><input type="checkbox" bind:checked={tagDest}> Destination</label></span>{/if}
    {#if compact}<button class:on={optionsOpen} on:click={() => (optionsOpen = !optionsOpen)} title="Show, layers, levels, data source and look">Options {optionsOpen ? "\u25B4" : "\u25BE"}</button>{/if}
    <div class="sit-more" class:pop={compact} class:open={optionsOpen} style="background:{C.panel};border-color:{C.border}">
    {#if compact}    <span class="sit-grp">{compact ? "Tags: callsign, level +" : "Tag shows callsign and level, plus"}
      <label title="Add the Mach number the flight was cleared at (when known)"><input type="checkbox" bind:checked={tagMach}> Mach</label>
      <label title="Add the aircraft type"><input type="checkbox" bind:checked={tagType}> Aircraft type</label>
      <label title="Add the destination"><input type="checkbox" bind:checked={tagDest}> Destination</label></span>{/if}
    <span class="sit-grp">Show
      <button class:on={scope === "oceanic"} on:click={() => (scope = "oceanic")} title="Only the flights on the FDD list">Oceanic flights</button>
      <button class:on={scope === "all"} on:click={() => (scope = "all")} title="Every aircraft in the North Atlantic box, the others dimmed">All traffic</button>
      <button class:on={onlyMine} on:click={() => (onlyMine = !onlyMine)}>Mine only</button></span>
    <span class="sit-grp">Layers
      <button class:on={showFir} on:click={() => (showFir = !showFir)}>Boundaries</button>
      <button class:on={firAll} on:click={() => (firAll = !firAll)} title="Off: only the areas we work (oceanic and delegated). On: every FIR boundary">All FIRs</button>
      <button class:on={showTracks} on:click={() => (showTracks = !showTracks)}>Tracks</button>
      <button class:on={showFixes} on:click={() => (showFixes = !showFixes)}>Fixes</button>
      <button class:on={showTrails} on:click={() => (showTrails = !showTrails)}>Trails</button></span>
    <span class="sit-grp">Levels FL
      <input type="number" min="0" max="999" bind:value={lvlLo} title="Lowest level shown"> to <input type="number" min="0" max="999" bind:value={lvlHi} title="Highest level shown"></span>
    <span class="sit-grp">Look
      <button class:on={look === "classic"} on:click={() => (look = "classic")}>Classic</button>
      <button class:on={look === "modern"} on:click={() => (look = "modern")}>Modern</button>
      <button class:on={look === "gander"} on:click={() => (look = "gander")} title="Dark, white diamonds, yellow tracks: like the real oceanic display">Oceanic</button></span>
    <span class="sit-grp">Text <button on:click={() => (fs = Math.max(10, fs - 1))} title="Smaller text on the map">A-</button><button on:click={() => (fs = Math.min(20, fs + 1))} title="Bigger text on the map">A+</button></span>
    <span class="sit-grp">Level probe <label title="Circle and label every other flight at the picked flight's level"><input type="checkbox" bind:checked={probeSame} /> same as picked</label>
      <label title="Or type a level to see who is there (for a level change): 0 = off">FL <input type="number" min="0" max="600" step="10" bind:value={probeFl} /></label></span>
    </div>
    <button on:click={fit}>Fit</button>
    <div class="sit-trail" bind:this={trailEl}><slot name="trail"></slot></div>
    <span class="sit-count" class:hide={docked}>{shown} of {total} flights {ageText ? "· " + ageText : ""}</span>
  </div>
  <div class="sit-map" bind:this={wrap}>
    <canvas bind:this={canvas} style="width:{W}px;height:{H}px;cursor:{dragging ? 'grabbing' : hover ? 'pointer' : 'grab'}"
      on:mousedown={down} on:mousemove={move} on:mouseup={up} on:mouseleave={() => { dragging = false; if (hover) { hover = ""; draw(); } }} on:wheel={wheel}></canvas>
    {#if mapError}<div class="sit-msg">{mapError}</div>{:else if liveError && source === "live"}<div class="sit-msg">{liveError}</div>{/if}
    <div class="sit-hint" style="color:{C.label}">Read only · drag to pan · wheel to zoom · click a flight to select it</div>
  </div>
</div>

<style>
  .sit { display: flex; flex-direction: column; flex: 1; min-height: 0; min-width: 0; }
  .sit-bar { position: relative; z-index: 6; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding: 5px 8px; border-bottom: 1px solid; font-size: 12px; }
  .sit-grp { display: inline-flex; align-items: center; gap: 3px; }
  .sit-bar button { border: 1px solid rgba(128, 160, 200, .45); background: transparent; color: inherit; border-radius: 4px; padding: 1px 7px; cursor: pointer; font-size: 12px; }
  .sit-bar button.on { background: #b4e5ff; color: #000; font-weight: 600; border-color: #b4e5ff; }
  .sit-bar label { display: inline-flex; align-items: center; gap: 3px; cursor: pointer; }
  .sit-bar input[type=checkbox] { width: auto; }
  .sit-bar input { width: 44px; background: transparent; border: 1px solid rgba(128, 160, 200, .45); color: inherit; border-radius: 4px; padding: 0 3px; font-size: 12px; }
  .sit-more { display: contents; }
  .sit-more.pop { display: none; position: absolute; left: 0; top: 100%; flex-wrap: wrap; align-items: center; gap: 8px 14px; padding: 8px 10px; border: 1px solid; border-top: 0; max-width: 100%; box-shadow: 0 6px 14px rgba(0, 0, 0, .45); }
  .sit-more.pop.open { display: flex; }
  .sit-count { margin-left: auto; opacity: .85; }
  .sit-count.hide { display: none; }
  .sit-trail { display: contents; }
  .sit-bar.slotted { background: transparent !important; border: 0 !important; padding: 0 !important; flex-wrap: nowrap; gap: 6px 8px; z-index: 40; }
  .sit-bar.slotted .sit-more.pop { position: fixed; top: 34px; left: 230px; width: min(860px, calc(100vw - 250px)); max-width: none; border-top: 1px solid; }
  .sit-map { position: relative; flex: 1; min-height: 240px; overflow: hidden; }
  canvas { display: block; position: absolute; left: 0; top: 0; }
  .sit-msg { position: absolute; left: 50%; top: 40%; transform: translateX(-50%); background: rgba(0, 0, 0, .7); color: #fff; padding: 8px 14px; border-radius: 6px; font-size: 13px; }
  .sit-hint { position: absolute; right: 8px; bottom: 4px; font-size: 11px; pointer-events: none; }
</style>
