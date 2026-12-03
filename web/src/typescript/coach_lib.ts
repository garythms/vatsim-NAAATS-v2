/*
 *  Shared by both sides of an instructor session (the student's FDD and the instructor page).
 */
export const apiBase: string = (import.meta as any).env?.VITE_API_BASE ?? "";

let rrwebLoading: Promise<any> | null = null;

/** The screen-sharing library is a plain script in /vendor/rrweb: it is only fetched when someone joins or opens a session. */
export function loadRrweb(withStyle: boolean = false): Promise<any> {
  if (withStyle && !document.getElementById("rrweb-css")) {
    const l = document.createElement("link");
    l.id = "rrweb-css";
    l.rel = "stylesheet";
    l.href = apiBase + "/vendor/rrweb/rrweb.min.css";
    document.head.appendChild(l);
  }
  if ((window as any).rrweb) return Promise.resolve((window as any).rrweb);
  if (!rrwebLoading) {
    rrwebLoading = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = apiBase + "/vendor/rrweb/rrweb.min.js";
      s.onload = () => ((window as any).rrweb ? resolve((window as any).rrweb) : reject(new Error("screen sharing library did not start")));
      s.onerror = () => { rrwebLoading = null; reject(new Error("could not load the screen sharing library")); };
      document.head.appendChild(s);
    });
  }
  return rrwebLoading;
}

export type ApiResult = { status: number; data: any };

/** One request. status 0 = the server could not be reached. */
export async function api(method: "GET" | "POST", path: string, body?: any, token: string = "", signal?: AbortSignal): Promise<ApiResult> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["X-Coach-Token"] = token;
  try {
    const r = await fetch(apiBase + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined, credentials: "same-origin", signal });
    return { status: r.status, data: await r.json().catch(() => ({})) };
  } catch (e) {
    return { status: 0, data: { error: "cannot reach the server" } };
  }
}

export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
