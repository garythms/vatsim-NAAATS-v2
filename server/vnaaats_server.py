#!/usr/bin/env python3
"""
vNAAATS server - replaces the old api.vnaaats.net backend. No third-party packages needed (Python 3.8+).

Endpoints used by the plugin (same names as the old backend):
  GET /GetTrackSource                      -> "0"
  GET /GetAllNatTracks[?event=true]        -> NAT tracks (converted from https://nattrak.vatsim.net/api/tracks)
  GET /GetSingleFlightData?callsign=XXX    -> [ {flight data} ]   (404 if unknown)
  GET /GetFlightsData?callsigns=A,B,C      -> {"flights":[...],"missing":[...]}   (bulk, up to 60)
  GET /PostFlightData?code=KEY&callsign=.. -> store a flight           (needs the API key)
  GET /UpdateFlightData?code=KEY&callsign=..-> update a flight         (needs the API key)
  GET /PluginScratch?code=KEY&callsign=..&text=.. -> scratchpad note typed in EuroScope (needs the API key)
Extra:
  GET /GetAllFlightData[?sort=0|1]         -> every stored flight (flight data display)
  GET /GetNetworkTraffic                   -> oceanic-bound flights found in the public VATSIM data feed (not from the plugin)
  GET /GetNatTrakData                      -> natTrak clearances/requests (from https://nattrak.vatsim.net/api/plugins)
  GET /PostNamedFix?code=KEY&name=..&lat=..&lon=..  -> add a fix coordinates are missing for (admin page)
  If a "web" folder exists next to this file, the built flight data display is served from it.
  Controller login for the flight data display (editing): POST /auth/password, GET /auth/login + /auth/callback (VATSIM Connect),
  GET /auth/status, POST /auth/position, POST /auth/logout, POST /EditFlight (needs a login with a position).
  CPDLC (Hoppie ACARS ground station, see cpdlc.py): GET /cpdlc/status, GET /cpdlc/messages?callsign=XXX&after=N,
  POST /cpdlc/send {callsign,text,ra,mrn}, POST /cpdlc/seen {callsign}. Flight records carry "cpdlc": true when connected.
  GET /health      GET /unresolved (fixes we could not find coordinates for)   GET /  (simple info page)

Settings (environment variables): VNAAATS_API_KEY (required), VNAAATS_PORT (8080), VNAAATS_DB, VNAAATS_NATTRAK_URL,
VNAAATS_REFRESH_SECONDS (600), VNAAATS_BIND (127.0.0.1), VNAAATS_VATSIM_FEED (feed url; set to 'off' to disable),
VNAAATS_FEED_SECONDS (15), VNAAATS_TRANSCEIVER_SECONDS (60), VNAAATS_SLURPER (live CID lookup; 'off' to disable), VNAAATS_NATTRAK_PLUGIN_URL (natTrak clearance API; 'off' to disable).
Login (editing from the web): VNAAATS_FDD_PASSWORD (shared password), VNAAATS_POSITIONS (comma list shown on the position screen),
VNAAATS_CONNECT_CLIENT_ID / VNAAATS_CONNECT_CLIENT_SECRET / VNAAATS_PUBLIC_URL (e.g. https://fdd.example.com) for VATSIM Connect,
VNAAATS_CPDLC=off (CPDLC is on by default; each controller types their own Hoppie code on the FDD), VNAAATS_CPDLC_STATIONS (position=station list,
default CZQO_*=CZQX, EGGX_*=EGGX, NAT_*=NATX), VNAAATS_HOPPIE_URL, VNAAATS_CPDLC_RCL_SEND (on = show the RCL processed / Send reclearance buttons; off by default), VNAAATS_CPDLC_AUTOACCEPT (1 = accept pilots' logon requests automatically, 0 = off).
VNAAATS_MIN_PLUGIN (oldest plugin version allowed to run: default 'latest' = everyone must have the latest release; or e.g. 2.9.4; or 'none' = no limit),
VNAAATS_INSTRUCTOR_PASSWORD (10+ characters; switches on the hidden /trainee-key page where an instructor issues a 2-hour key for a student, and the hidden /instructor page where an instructor watches a student's display live and points at things on it - see coach.py),
VNAAATS_CONNECT_BASE (https://auth.vatsim.net, sandbox: https://auth-dev.vatsim.net), VNAAATS_ALLOWED_CIDS (comma list; if empty
any VATSIM member rated VNAAATS_MIN_RATING or higher, default 2 = S1, may log in).
"""
import base64
import hashlib
import hmac
import http.cookies
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cpdlc as cpdlc_mod
import clx as clx_mod
import commands as commands_mod
import rcl_auto as rcl_auto_mod
import contact_all as contact_all_mod
import pos_close as pos_close_mod
import members as members_mod
import pilotchat as pilotchat_mod
import radio_rx as radio_rx_mod
import usage as usage_mod
import usersettings as usersettings_mod
import pluginfiles as pluginfiles_mod
import adminlog as adminlog_mod
import handoff as handoff_mod
import online_board as online_board_mod
import coach as coach_mod
log = logging.getLogger("vnaaats")

def preview_ok(session):
    """Who may use the new map screen while it is a preview: the admin view, and the controllers whose VATSIM ID is listed in
    VNAAATS_PREVIEW_CIDS (comma-separated, in /etc/vnaaats.env). Everybody else gets nothing of it."""
    if not session:
        return False
    if session.get("via") == "admin" or session.get("dev"):
        return True
    cid = str(session.get("cid", "")).strip()
    return bool(cid) and cid in set(re.findall(r"\d{1,9}", os.environ.get("VNAAATS_PREVIEW_CIDS", "")))

TRAINEE_KEY_HOURS = 2            # how long an instructor-issued trainee key lasts
NATTRAK_URL = os.environ.get("VNAAATS_NATTRAK_URL", "https://nattrak.vatsim.net/api/tracks")
REFRESH = int(os.environ.get("VNAAATS_REFRESH_SECONDS", "600"))
STALE_FLIGHT_SECONDS = 24 * 3600
APP_HEADER = "X-Vnaaats-App"


def browser_closed(handler):
    """Signing in to the display is for FDD for Windows (it sends X-Vnaaats-App; tablets open from the app's QR code and need no sign-in of their own).
    A plain browser is refused. This is a door sign, not a lock: the key and a live oceanic position still decide who is let in.
    VNAAATS_APP_ONLY=off opens the browser again."""
    return os.environ.get("VNAAATS_APP_ONLY", "on").lower() != "off" and handler.headers.get(APP_HEADER, "") != "1"


OCEANIC_RATINGS = {5, 7, 8, 10, 11, 12}      # VATSIM rating ids that may control oceanic: C1, C3, I1, I3, SUP, ADM


def qualifies(cid, rating, members=None):
    """May this CID sign in with VATSIM? Only with an oceanic-capable rating (C1, C3, I1, I3, SUP, ADM), or while an instructor's student access is live.
    Who is actually authorised is the controller's own certification, which the sign-in screen says and the audits and alerts watch."""
    return rating in OCEANIC_RATINGS or (members is not None and members.has_pass(cid))


SERVER_VERSION = "2.19.14"      # shown at /health so you can tell which version is running
STARTED_AT = time.time()
SECTOR_RELEASE_URL = os.environ.get("VNAAATS_SECTOR_RELEASE", "https://api.github.com/repos/garythms/vatsim-NAAATS-v2/releases/tags/sector-pack")   # 'off' hides it on the status page
_sector_cache = {"at": 0.0, "val": None}


def sector_pack_info():
    """The sector pack on the project's GitHub release (name, size, date), kept 10 minutes. None when it cannot be read."""
    if SECTOR_RELEASE_URL.lower() == "off":
        return None
    if time.time() - _sector_cache["at"] < 600:
        return _sector_cache["val"]
    val = None
    try:
        req = urllib.request.Request(SECTOR_RELEASE_URL, headers={"User-Agent": "vnaaats-server", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=4) as r:
            rel = json.loads(r.read().decode("utf-8"))
        zips = [a for a in rel.get("assets", []) if str(a.get("name", "")).lower().endswith(".zip")]
        if zips:
            a = max(zips, key=lambda x: str(x.get("updated_at", "")))
            val = {"name": a.get("name", ""), "size": a.get("size", 0), "updated": a.get("updated_at", "")}
    except Exception as e:
        log.warning("Sector pack release lookup failed: %s", e)
    _sector_cache.update(at=time.time(), val=val)
    return val
VATSIM_FEED = os.environ.get("VNAAATS_VATSIM_FEED", "https://data.vatsim.net/v3/vatsim-data.json")
VATSIM_TRANSCEIVERS = os.environ.get("VNAAATS_VATSIM_TRANSCEIVERS", "https://data.vatsim.net/v3/transceivers-data.json")
FEED_SECONDS = int(os.environ.get("VNAAATS_FEED_SECONDS", "15"))        # VATSIM refreshes its feed about every 15 s, so asking faster is pointless
TRANSCEIVER_SECONDS = int(os.environ.get("VNAAATS_TRANSCEIVER_SECONDS", "60"))
SLURPER_URL = os.environ.get("VNAAATS_SLURPER", "https://slurper.vatsim.net")      # live "who is this CID" lookup (as TrackAudio and VACS use); 'off' disables
def min_plugin_version(latest=None):
    """The oldest plugin version allowed to run. By default it is the LATEST released plugin, so everyone must update (an older plugin switches
    itself off and asks to update). VNAAATS_MIN_PLUGIN can set a fixed version (e.g. 2.9.4) or 'none' for no limit. Any trouble finding the
    latest version gives 'none' (the plugin fails open)."""
    v = os.environ.get("VNAAATS_MIN_PLUGIN", "latest").strip().lower()
    if v == "latest":
        try:
            info = latest() if latest else None
            v = str((info or {}).get("version", "")).strip()
        except Exception:
            v = ""
    return v if v and all(c.isdigit() or c == "." for c in v) else "none"


def _vtuple(v):
    try:
        return tuple(int(x) for x in str(v).strip().split("."))
    except ValueError:
        return ()


def plugin_running_report(info, required, now, fresh=120):
    """What the server knows about the plugin a controller's EuroScope is running (taken from the version it sends with its log posts).
    seen=False when nothing has reported within `fresh` seconds. outdated is True only when a version was reported and is older than `required`."""
    info = info or {}
    seen = bool(info.get("v")) and now - info.get("last", 0) <= fresh
    v = str(info.get("v", "")) if seen else ""
    outdated = bool(seen and required and required != "none" and _vtuple(v) and _vtuple(v) < _vtuple(required))
    return {"seen": seen, "version": v, "ageSeconds": int(now - info["last"]) if info.get("last") else None, "required": required, "outdated": outdated}


NATTRAK_PLUGIN_URL = os.environ.get("VNAAATS_NATTRAK_PLUGIN_URL", "https://nattrak.vatsim.net/api/plugins")
SESSION_COOKIE = "vnaaats_session"
CONFLICT_ACK_GRACE_SECONDS = 600         # an acknowledged conflict alert that goes missing from the plugin's reports stays acknowledged this long


def update_conflict_acks(acks, gone, live, now):
    """Called with each conflict report of a position. acks: {pair key: tier acknowledged}, gone: {pair key: when it was first missing},
    live: {pair key: tier now}. An alert that sits on the edge of the minimum comes and goes between reports; forgetting its acknowledgement at once
    made it pop up again every time it came back, so it is forgotten only after it has been gone for CONFLICT_ACK_GRACE_SECONDS. An alert that
    gets worse (warning acknowledged, now critical) needs attention again straight away."""
    for k in list(acks):
        if k in live:
            gone.pop(k, None)
            if acks[k] == "W" and live[k] == "C":
                del acks[k]
        elif now - gone.setdefault(k, now) > CONFLICT_ACK_GRACE_SECONDS:
            del acks[k]
            gone.pop(k, None)
    for k in list(gone):
        if k not in acks:
            del gone[k]


def conflict_is_acked(acks, key, tier):
    """An acknowledged critical alert also covers the same pair dropping back to a warning (it flickered between the two); a warning does not cover critical."""
    a = acks.get(key)
    return a == tier or (a == "C" and tier == "W")
SESSION_SECONDS = 12 * 3600
TABLET_CODE_SECONDS = 300
CONNECT_COOKIE = "vnaaats_vc"             # set after "Sign in with VATSIM": the controller is verified and the display waits for their live position
CONNECT_PENDING_SECONDS = 30 * 24 * 3600   # how long that stays (it ends sooner if their key runs out)
CLAIM_SECONDS = 300                       # a key made through VATSIM sign-in can be collected once, within this time
VACATE_SECONDS = int(os.environ.get("VNAAATS_VACATE_SECONDS", "180"))                # a controller whose FDD has been silent this long is signed out of the position (FDD and CPDLC)
DISCONNECT_SECONDS = int(os.environ.get("VNAAATS_DISCONNECT_SECONDS", "3600"))     # a key sign-in is closed this long after the controller leaves VATSIM
DEFAULT_POSITIONS = "CZQO_FSS,CZQO_CTR,CZQO_DEL,EGGX_CTR,EGGX_DEL,NAT_FSS"
EDIT_FIELDS = ("assignedLevel", "assignedMach", "track", "selcal")       # what the web and the plugin both edit (route is web-only)
SELCAL_OK = re.compile(r"[A-Z0-9]{4}")   # VATSIM pilots can use any four letters or numbers
SCRATCH_MAX = 15                                  # characters in the scratchpad note (EuroScope itself documents no limit)
SCRATCH_OK = re.compile(r"[A-Z0-9 /.,+*-]{0,%d}" % SCRATCH_MAX)


# ----------------------------------------------------------------------------- fixes
def load_fixes():
    fixes = {}
    for name in ("fixes.json", "extra_fixes.json"):          # extra_fixes.json wins
        path = os.path.join(HERE, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                fixes.update({k.upper(): v for k, v in json.load(f).items() if not k.startswith("_")})
    return fixes


def token_to_latlon(token, fixes):
    """'56/20' -> (56.0, -20.0); '5730/30' -> (57.5, -30.0); '51N050W' -> (51.0, -50.0); named fix -> lookup; else None."""
    m = re.fullmatch(r"(\d{2})(\d{2})?/(\d{2,3})", token)
    if m:
        lat = int(m.group(1)) + (int(m.group(2)) / 60.0 if m.group(2) else 0.0)
        lon = int(m.group(3))
        return round(lat, 6), -float(lon)                    # NAT tracks are west of Greenwich
    v = fixes.get(token.upper()) or TANGO_FIXES.get(token.upper())
    if v:
        return v[0], v[1]
    p = oceanic_point(token)                                 # 51N050W, 5130N04000W: the other way pilots file oceanic coordinates
    return (round(p[1], 6), round(p[2], 6)) if p else None


def _hhmm_min(t):
    d = re.sub(r"\D", "", str(t or ""))
    return int(d[:2]) * 60 + int(d[2:]) if len(d) == 4 else -1


def _gc_point(p1, p2, f):
    """The point a fraction f (0..1) of the way along the great circle from p1 to p2, each (lat, lon) in degrees."""
    la1, lo1, la2, lo2 = map(math.radians, (p1[0], p1[1], p2[0], p2[1]))
    d = 2 * math.asin(min(1.0, math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)))
    if d < 1e-9:
        return p1
    a, b = math.sin((1 - f) * d) / math.sin(d), math.sin(f * d) / math.sin(d)
    x = a * math.cos(la1) * math.cos(lo1) + b * math.cos(la2) * math.cos(lo2)
    y = a * math.cos(la1) * math.sin(lo1) + b * math.cos(la2) * math.sin(lo2)
    z = a * math.sin(la1) + b * math.sin(la2)
    return round(math.degrees(math.atan2(z, math.hypot(x, y))), 5), round(math.degrees(math.atan2(y, x)), 5)


def first_fix_ahead(route, pilot, fixes):
    """Index of the first route fix still ahead of the aircraft (within 100 degrees of its heading), or 0 when that cannot be told."""
    try:
        lat, lon, hdg = float(pilot["latitude"]), float(pilot["longitude"]), float(pilot.get("heading") or 0)
    except (KeyError, TypeError, ValueError):
        return 0
    for i, tok in enumerate(str(route or "").split()):
        ll = token_to_latlon(tok, fixes)
        if ll and abs((_bearing(lat, lon, ll[0], ll[1]) - hdg + 540) % 360 - 180) <= 100:
            return i
    return 0


def voice_positions(route, etas, reports, fixes, now_sec, mach=0, skip=0):
    """Where the EuroScope tag of a voice position report flight belongs, as the plugin draws it (while a controller tracks it).

    A voice report only corrects the system's own estimate. The last fix with an actual time anchors the aircraft there at that time, and the tag
    then moves along the direct line to the next fix so that it arrives at the estimate (the pilot's estimate if one is typed in, else the calculated one,
    moved by however early or late the aircraft was at the last fix). A new report re-anchors it. Weather deviations are not known to the system, so the tag
    always follows the direct path between the two fixes.
    "last": that calculated position (lat, lon), plus the fixes it is between ("fix", "next") and how far along it is ("f", 0..1). Left out until a report is entered.
    "skip": fixes before this index were already behind the aircraft when a controller first tracked it: no report is expected for them, so they are never overdue.
    "overdue": set once the next fix's estimate passed by more than 3 minutes (the FDD rule: estimates more than 90 minutes old are ignored). The tag is then held
    at that fix and flashes."""
    toks = str(route or "").split()
    eta = str(etas or "").split()
    reports = reports or {}
    out = {}
    now_min = now_sec / 60.0
    # The latest report that has an actual time: where the pilot said the aircraft was. It may be a fix on the route or any typed position (coordinates, a fix
    # that is not on the route). Only the latest counts: the aircraft has passed the earlier ones.
    rep_key, rep = "", None
    for key, r in reports.items():
        if r and r.get("act") and (rep is None or str(r.get("at", "")) >= str(rep.get("at", ""))):
            rep_key, rep = key, r
    nxt_i = 0                                   # index of the first route fix ahead of the aircraft once a report is in
    if rep:
        here = token_to_latlon(rep_key, fixes)
        t0 = _hhmm_min(rep["act"])
        route_up = [t.upper() for t in toks]
        c0 = -1
        if here and t0 >= 0:
            if rep_key in route_up:                                           # a fix on the route
                last_i = route_up.index(rep_key)
                nxt_i = last_i + 1
                c0 = _hhmm_min(eta[last_i] if last_i < len(eta) else "")
            else:                                                             # anywhere else: find the leg of the route it is on
                loc = locate_on_route(here, toks, fixes)
                if loc:
                    j, k, f = loc
                    if f >= 0.98:
                        nxt_i = k + 1
                        c0 = _hhmm_min(eta[k] if k < len(eta) else "")
                    else:
                        nxt_i = k
                        ca, cb = _hhmm_min(eta[j] if j < len(eta) else ""), _hhmm_min(eta[k] if k < len(eta) else "")
                        if ca >= 0 and cb >= 0:
                            c0 = ca + ((cb - ca) % 1440) * f
            late_now = (now_min - t0) % 1440
            elapsed = late_now if late_now <= 720 else 0.0              # an actual time in the future: still at the fix
            pos, f, nxt, there = here, 0.0, "", None
            if nxt_i < len(toks):
                nxt = toks[nxt_i].upper()
                there = token_to_latlon(nxt, fixes)
                if there:
                    rn = reports.get(nxt) or {}
                    seg = -1.0
                    t1 = _hhmm_min(rn.get("est") or "")
                    if t1 >= 0:
                        seg = (t1 - t0) % 1440                                      # the pilot's estimate for the next fix
                    else:
                        c1 = _hhmm_min(eta[nxt_i] if nxt_i < len(eta) else "")
                        if c0 >= 0 and c1 >= 0:
                            seg = (c1 - c0) % 1440                                  # the system's own estimate of this leg
                    if seg <= 0 or seg > 720:
                        try:
                            kt = float(mach) / (100.0 if float(mach) >= 10 else 1.0) * 573.0       # no times to go by: Mach 0.84 is about 480 knots
                        except (TypeError, ValueError):
                            kt = 0.0
                        seg = _gc_nm(here[0], here[1], there[0], there[1]) / kt * 60.0 if kt > 0 else -1.0
                    if seg > 0:
                        f = max(0.0, min(1.0, elapsed / seg))
                        pos = _gc_point(here, there, f)
            out["last"] = {"fix": rep_key, "next": nxt, "idx": nxt_i, "f": round(f, 3), "lat": pos[0], "lon": pos[1], "act": rep["act"],
                           "rptLat": here[0], "rptLon": here[1]}
            if there:
                out["last"]["nextLat"], out["last"]["nextLon"] = there[0], there[1]
    for i, tok in enumerate(toks):
        if i < skip or i < nxt_i:               # passed when first tracked, or behind the last report: no report is expected
            continue
        r = reports.get(tok.upper())
        if r and r.get("act"):
            continue
        est = _hhmm_min((r or {}).get("est") or (eta[i] if i < len(eta) else ""))
        if est < 0:
            continue
        late = ((now_min - est) % 1440 + 1440) % 1440
        if late > 720:
            break                                   # still in the future
        if late > 90:
            continue                                # stale
        if late > 3:
            ll = token_to_latlon(tok, fixes)
            if ll:
                out["overdue"] = {"fix": tok.upper(), "lat": ll[0], "lon": ll[1]}
        break
    return out


def locate_on_route(pt, toks, fixes):
    """Which leg of a route a point is nearest to: (j, k, f) = between toks[j] and toks[k] (the next fix that can be placed), f = how far along (0..1).
    None when fewer than two fixes can be placed."""
    pts = [(i, token_to_latlon(t, fixes)) for i, t in enumerate(toks)]
    pts = [(i, p) for i, p in pts if p]
    best = None
    for (i1, p1), (i2, p2) in zip(pts, pts[1:]):
        kx = 60.0 * math.cos(math.radians(p1[0]))
        bx, by = (p2[1] - p1[1]) * kx, (p2[0] - p1[0]) * 60.0
        px, py = (pt[1] - p1[1]) * kx, (pt[0] - p1[0]) * 60.0
        l2 = bx * bx + by * by
        f = max(0.0, min(1.0, (px * bx + py * by) / l2)) if l2 > 0 else 0.0
        d = math.hypot(px - f * bx, py - f * by)
        if best is None or d < best[0]:
            best = (d, i1, i2, f)
    return (best[1], best[2], best[3]) if best else None


def _gc_nm(lat1, lon1, lat2, lon2):
    """Great-circle distance in nautical miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 3440.065 * 2 * math.asin(min(1.0, math.sqrt(a)))


def _bearing(lat1, lon1, lat2, lon2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def estimate_etas(route, pilot, fixes, now=None):
    """Estimated times (HHMM, Zulu) over each fix of a route, for a flight nobody has handled in the plugin yet.
    From the pilot's position and ground speed in the VATSIM feed, straight along the route from the first fix still ahead.
    Fixes already passed, or ones that cannot be placed, get "--". Returns None when no estimate is possible (on the ground, climbing, no position)."""
    toks = str(route or "").split()
    try:
        lat, lon = float(pilot["latitude"]), float(pilot["longitude"])
        gs, hdg, alt = float(pilot.get("groundspeed") or 0), float(pilot.get("heading") or 0), float(pilot.get("altitude") or 0)
    except (KeyError, TypeError, ValueError):
        return None
    if not toks or gs < 150 or gs > 700 or alt < 10000:
        return None
    pts = [token_to_latlon(t, fixes) for t in toks]
    start = None
    for i, ll in enumerate(pts):
        if ll and abs((_bearing(lat, lon, ll[0], ll[1]) - hdg + 540) % 360 - 180) <= 100:
            start = i
            break
    if start is None:
        return None
    now = time.time() if now is None else now
    out, dist, prev = ["--"] * len(toks), 0.0, (lat, lon)
    for i in range(start, len(toks)):
        if not pts[i]:
            continue
        dist += cpdlc_mod.nm_between(prev[0], prev[1], pts[i][0], pts[i][1])
        prev = pts[i]
        if dist > 6000:
            break
        t = datetime.fromtimestamp(now + dist / gs * 3600, timezone.utc)
        out[i] = t.strftime("%H%M")
    return out if any(x != "--" for x in out) else None


OCEANIC_PREFIXES = tuple(x.strip().upper() for x in os.environ.get("VNAAATS_OCEANIC_PREFIXES", "CZQO,CZQX,EGGX,NAT,BIRD,KZWY,LPPO,ENOB").split(",") if x.strip())


# A handoff started in EuroScope itself (not from vNAAATS) also sends the pilot the CPDLC "contact" message. Set to off to go back to vNAAATS-started handoffs only.
NATIVE_HANDOFF_CPDLC = os.environ.get("VNAAATS_NATIVE_HANDOFF_CPDLC", "on").lower() != "off"


def nt_stops_reminder(rec, natrak):
    """The red natTrak star goes away once the pilot has requested clearance, or an oceanic controller tracks the flight."""
    cs = str(rec.get("callsign", "")).upper()
    if natrak and cs in natrak.by_callsign():
        return True
    by = str(rec.get("trackedBy", "")).upper()
    return bool(by) and by.startswith(OCEANIC_PREFIXES)


def route_enters_nat(route, fixes):
    """True if a filed route has a fix inside the Gander / Shanwick area (53W to 15W, north of 43N), False if it has fixes but none there (a
    New York, Caribbean or Bermuda flight that never enters the NAT), None if none of its fixes can be placed."""
    known = 0
    for tok in str(route or "").split():
        ll = token_to_latlon(tok, fixes)
        if ll:
            known += 1
            if ll[0] >= rcl_auto_mod.OCA_MIN_LAT and rcl_auto_mod.OCA_WEST_LON <= ll[1] <= rcl_auto_mod.OCA_EAST_LON:
                return True
    return False if known else None


def route_distance_nm(route, pos, fixes):
    """Distance in nm from a position (lat, lon) to the nearest fix on a route. None if either is unknown."""
    if not pos:
        return None
    best = None
    for tok in str(route or "").split():
        ll = token_to_latlon(tok, fixes)
        if ll:
            d = cpdlc_mod.nm_between(pos[0], pos[1], ll[0], ll[1])
            best = d if best is None or d < best else best
    return None if best is None else round(best)


# ----------------------------------------------------------------------------- tracks
def to_epoch_string(iso):
    """'2026-10-20T01:00:00.000000Z' -> '1792458000' (unix seconds as a string, which is what the plugin and web app expect)."""
    try:
        dt = datetime.fromisoformat(re.sub(r"\.\d+", "", iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return str(int(dt.timestamp()))
    except (ValueError, AttributeError):
        return ""


def convert_tracks(raw, fixes, unresolved):
    """nattrak JSON -> the format the plugin parses."""
    out, valid_from_dates = [], []
    for t in raw:
        if not t.get("active"):
            continue
        tokens = (t.get("last_routeing") or "").split()
        route = []
        for tok in tokens:
            ll = token_to_latlon(tok, fixes)
            if ll is None:
                unresolved[tok] = unresolved.get(tok, 0) + 1
                log.warning("No coordinates for fix %s (track %s)", tok, t.get("identifier"))
                continue
            route.append({"name": tok, "latitude": ll[0], "longitude": ll[1]})
        if len(route) < 2:
            continue
        direction = {"west": 1, "east": 2}.get(str(t.get("direction", "")).lower(), 0)
        vf = t.get("valid_from") or ""
        valid_from_dates.append(vf)
        out.append({
            "id": t["identifier"],
            "tmi": "",
            "direction": direction,
            "route": route,
            "flightLevels": [int(x) for x in (t.get("flight_levels") or [])],
            "validFrom": to_epoch_string(vf),
            "validTo": to_epoch_string(t.get("valid_to") or ""),
        })
    # TMI = day-of-year of the (earliest) validity start. UNVERIFIED against the official definition.
    tmi = ""
    dates = sorted(d for d in valid_from_dates if d)
    if dates:
        try:
            tmi = str(datetime.fromisoformat(dates[0].replace("Z", "+00:00")).timetuple().tm_yday)
        except ValueError:
            pass
    for t in out:
        t["tmi"] = tmi
    return out


def current_tmi(tracks, now=None):
    """The NAT TMI, worked out the way the Gander website does: for westbound and eastbound, take the track system in force now (or the next one),
    and use the day of the year (Zulu) of the later of their start times, as 3 digits. "" when there are no tracks."""
    now = time.time() if now is None else now
    at = 0
    for d in (1, 2):
        wins = set()
        for t in tracks or []:
            try:
                if t.get("direction") == d and float(t["validTo"]) > now:
                    wins.add((float(t["validFrom"]), float(t["validTo"])))
            except (KeyError, TypeError, ValueError):
                continue
        if not wins:
            continue
        lst = sorted(wins)
        cur = [w for w in lst if w[0] <= now < w[1]]
        at = max(at, (cur or lst)[0][0])
    if not at:
        return ""
    return "%03d" % datetime.fromtimestamp(at, timezone.utc).timetuple().tm_yday


class TrackCache:
    def __init__(self, fixes):
        self.fixes = fixes
        self.last_raw = []
        self.lock = threading.Lock()
        self.tracks = []
        self.unresolved = {}
        self.updated = None
        self.error = None

    def refresh(self, fetch=None):
        try:
            raw = fetch() if fetch else self._download()
            self.last_raw = raw
            unresolved = {}
            tracks = convert_tracks(raw, self.fixes, unresolved)
            with self.lock:
                self.tracks, self.unresolved = tracks, unresolved
                self.updated, self.error = time.time(), None
            log.info("Tracks refreshed: %d active", len(tracks))
        except Exception as e:                                # keep serving the last good copy
            with self.lock:
                self.error = str(e)
            log.error("Track refresh failed: %s", e)

    def add_fix(self, name, lat, lon):
        """Learn a fix and rebuild the track list from the last download straight away."""
        self.fixes[name.upper()] = [lat, lon]
        if self.last_raw:
            unresolved = {}
            tracks = convert_tracks(self.last_raw, self.fixes, unresolved)
            with self.lock:
                self.tracks, self.unresolved = tracks, unresolved

    @staticmethod
    def _download():
        req = urllib.request.Request(NATTRAK_URL, headers={"User-Agent": "vnaaats-server"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def loop(self):
        while True:
            self.refresh()
            time.sleep(REFRESH)


# ----------------------------------------------------------------------------- flights
def to_bool(v):
    return str(v).strip().lower() in ("1", "true", "yes", "y")


def is_conc(aircraft_type):
    """Concorde (ICAO type CONC) reports by voice, so controllers type its times in."""
    return str(aircraft_type or "").strip().upper().startswith("CONC")


def clean_time(value):
    """'1432', '14:32' or '1432z' -> '1432'; '' -> ''; anything else -> None."""
    t = re.sub(r"[:\sZz]", "", str(value or ""))
    if t == "":
        return ""
    if re.fullmatch(r"([01]\d|2[0-3])[0-5]\d", t):
        return t
    return None


def to_int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


class FlightStore:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=30)
        try: self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError: pass
        self.db.execute("CREATE TABLE IF NOT EXISTS flights (callsign TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS dismissed (callsign TEXT PRIMARY KEY, at REAL NOT NULL, by TEXT NOT NULL DEFAULT '')")
        self.db.execute("CREATE TABLE IF NOT EXISTS fixes (name TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS pos_reports (callsign TEXT NOT NULL, fix TEXT NOT NULL, est TEXT NOT NULL DEFAULT '',
            act TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', at TEXT NOT NULL DEFAULT '', ts REAL NOT NULL, PRIMARY KEY (callsign, fix))""")
        self.db.execute("CREATE TABLE IF NOT EXISTS voice_modes (callsign TEXT PRIMARY KEY, mode TEXT NOT NULL, ts REAL NOT NULL, by TEXT NOT NULL DEFAULT '')")
        self.db.execute("CREATE TABLE IF NOT EXISTS voice_reports (callsign TEXT PRIMARY KEY, ts REAL NOT NULL, by TEXT NOT NULL DEFAULT '')")
        self.db.execute("CREATE TABLE IF NOT EXISTS voice_start (callsign TEXT PRIMARY KEY, idx INTEGER NOT NULL, ts REAL NOT NULL)")
        self.db.commit()

    # --- flights a controller switched on for voice position reports (any aircraft that is not Concorde). It lapses after a flight's length,
    # so the same callsign tomorrow does not start with it on, and switching it on or off starts the typed times afresh.
    VOICE_SECONDS = 18 * 3600

    def voice_set(self, callsign, on, by):
        cs = callsign.strip().upper()
        with self.lock:
            self.db.execute("DELETE FROM pos_reports WHERE callsign=?", (cs,))
            self.db.execute("DELETE FROM voice_start WHERE callsign=?", (cs,))
            if on:
                self.db.execute("INSERT OR REPLACE INTO voice_reports VALUES (?,?,?)", (cs, time.time(), by))
            else:
                self.db.execute("DELETE FROM voice_reports WHERE callsign=?", (cs,))
            self.db.commit()

    def voice_on(self, callsign):
        with self.lock:
            row = self.db.execute("SELECT ts FROM voice_reports WHERE callsign=?", (callsign.strip().upper(),)).fetchone()
        return bool(row) and time.time() - row[0] < self.VOICE_SECONDS

    # --- the first route fix still ahead of a voice report flight when a controller first tracked it. A flight tracked after it has entered the OCA
    # has no position reports for the fixes it already passed, and none are asked for: they are never overdue.
    def voice_start_get(self, callsign):
        with self.lock:
            row = self.db.execute("SELECT idx, ts FROM voice_start WHERE callsign=?", (callsign.strip().upper(),)).fetchone()
        return row[0] if row and time.time() - row[1] < self.VOICE_SECONDS else None

    def voice_start_set(self, callsign, idx):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO voice_start VALUES (?,?,?)", (callsign.strip().upper(), int(idx), time.time()))
            self.db.commit()

    # --- communication mode a controller set by hand, over what the pilot filed (/T/ text only, /R/ receive only): "text", "receive" or "voice"
    # (voice = normal, even if the plan says /T/). It lapses after a flight's length, and "" takes it away so the flight plan applies again.
    def comm_set(self, callsign, mode, by):
        cs = callsign.strip().upper()
        with self.lock:
            if mode in ("text", "receive", "voice"):
                self.db.execute("INSERT OR REPLACE INTO voice_modes VALUES (?,?,?,?)", (cs, mode, time.time(), by))
            else:
                self.db.execute("DELETE FROM voice_modes WHERE callsign=?", (cs,))
            self.db.commit()

    def comm_get(self, callsign):
        """The controller's setting ("text"/"receive"/"voice") or None when there is none (the flight plan remarks apply)."""
        with self.lock:
            row = self.db.execute("SELECT mode, ts FROM voice_modes WHERE callsign=?", (callsign.strip().upper(),)).fetchone()
        return row[0] if row and time.time() - row[1] < self.VOICE_SECONDS else None

    # --- position reports for aircraft that report by voice (Concorde, or a flight switched on above): estimate and actual time per route fix
    def pos_set(self, callsign, fix, est, act, by):
        cs, fix = callsign.strip().upper(), fix.strip().upper()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            if not est and not act:
                self.db.execute("DELETE FROM pos_reports WHERE callsign=? AND fix=?", (cs, fix))
            else:
                self.db.execute("INSERT OR REPLACE INTO pos_reports VALUES (?,?,?,?,?,?,?)", (cs, fix, est, act, by, now, time.time()))
            self.db.commit()

    def pos_replace(self, callsign, pos, act, next_fix, next_est, by):
        """A new voice position report replaces the earlier ones (the aircraft has passed them). Optionally the pilot's estimate for the next fix."""
        cs, pos = callsign.strip().upper(), pos.strip().upper()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            self.db.execute("DELETE FROM pos_reports WHERE callsign=?", (cs,))
            self.db.execute("INSERT OR REPLACE INTO pos_reports VALUES (?,?,?,?,?,?,?)", (cs, pos, "", act, by, now, time.time()))
            if next_est and next_fix:
                self.db.execute("INSERT OR REPLACE INTO pos_reports VALUES (?,?,?,?,?,?,?)", (cs, next_fix, next_est, "", by, now, time.time()))
            self.db.commit()

    def pos_get(self, callsign):
        with self.lock:
            rows = self.db.execute("SELECT fix, est, act, by, at FROM pos_reports WHERE callsign=?", (callsign.strip().upper(),)).fetchall()
        return {f: {"est": e, "act": a, "by": b, "at": t} for f, e, a, b, t in rows}

    DISMISS_SECONDS = 12 * 3600       # a removed strip stays hidden this long unless it is added again

    def dismiss(self, callsign, by):
        cs = callsign.strip().upper()
        with self.lock:
            self.db.execute("DELETE FROM flights WHERE callsign=?", (cs,))
            self.db.execute("INSERT OR REPLACE INTO dismissed VALUES (?,?,?)", (cs, time.time(), by))
            self.db.commit()

    def undismiss(self, callsign):
        with self.lock:
            self.db.execute("DELETE FROM dismissed WHERE callsign=?", (callsign.strip().upper(),))
            self.db.commit()

    def dismissed_set(self):
        with self.lock:
            self.db.execute("DELETE FROM dismissed WHERE at < ?", (time.time() - self.DISMISS_SECONDS,))
            self.db.commit()      # never leave a write open: it would lock the CPDLC database connection out ("database is locked")
            rows = self.db.execute("SELECT callsign FROM dismissed").fetchall()
        return {r[0] for r in rows}

    def add_manual(self, rec, by):
        """Put a flight on the display by hand. If we already hold it, keep what we have and just mark it as added by hand."""
        cs = rec["callsign"]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            self.db.execute("DELETE FROM dismissed WHERE callsign=?", (cs,))
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            out = json.loads(row[0]) if row else dict(rec, history=[])
            out["manual"] = {"by": by, "at": now}
            out["lastUpdated"] = now
            self.db.execute("INSERT OR REPLACE INTO flights VALUES (?,?,?)", (cs, json.dumps(out), time.time()))
            self.db.commit()
        return out

    def all_flights(self, newest_first=True):
        with self.lock:
            rows = self.db.execute("SELECT data FROM flights ORDER BY updated %s" % ("DESC" if newest_first else "ASC")).fetchall()
        return [json.loads(r[0]) for r in rows]

    def set_fix(self, name, lat, lon):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO fixes VALUES (?,?,?)", (name.upper(), lat, lon))
            self.db.commit()

    def get_fixes(self):
        with self.lock:
            return {n: [la, lo] for n, la, lo in self.db.execute("SELECT name, lat, lon FROM fixes")}

    def upsert(self, q):
        cs = q.get("callsign", "").strip().upper()
        if not cs:
            return None
        g = lambda k: q.get(k, "")
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rec = {
            "callsign": cs, "type": g("type"),
            "assignedLevel": to_int(g("level")), "assignedMach": to_int(g("mach")),
            "track": g("track"), "route": g("route"), "routeEtas": g("routeEtas"),
            "departure": g("departure"), "arrival": g("arrival"),
            "direction": to_bool(g("direction")), "etd": g("etd"), "selcal": g("selcal"),
            "datalinkConnected": to_bool(g("datalinkConnected")), "isEquipped": to_bool(g("isEquipped")),
            "state": g("state"), "relevant": to_bool(g("relevant")), "trackedBy": g("trackedBy"),
            "trackedById": g("trackedById"), "targetMode": to_int(g("targetMode")),
            "lastUpdated": now,
        }
        by = (g("by") or "Plugin")[:40]
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            old = json.loads(row[0]) if row else None
            for k in ("type", "departure", "arrival"):
                # an incomplete plan (blank or NOFP) from one plugin must not wipe real details another plugin already sent
                if old and str(rec[k]).strip().upper() in ("", "NOFP") and str(old.get(k, "")).strip().upper() not in ("", "NOFP"):
                    rec[k] = old[k]
            if old and old.get("webEditPending"):
                # a controller edited this on the web and the plugin has not fetched it yet: keep the web values
                for k in EDIT_FIELDS:
                    rec[k] = old.get(k, rec[k])
                rec["webEditPending"] = True
            if old and old.get("ntSent"):
                rec["ntSent"] = old["ntSent"]                 # natTrak reminder sent: survives plugin updates
            if old and old.get("cmAt"):
                by_now = str(rec.get("trackedBy", "")).upper()
                if by_now != "NATTRAK" and by_now.startswith(OCEANIC_PREFIXES) and by_now:
                    pass                                      # an oceanic controller has the flight: the pilot made contact, so contact-me ends for good
                                                              # (releasing the tag later must not bring the yellow/red outline back)
                else:
                    rec["cmAt"] = old["cmAt"]                 # contact-me sent: survives plugin updates
                    if old.get("cmFirst"):
                        rec["cmFirst"] = old["cmFirst"]       # ... and so does the time of the first one
            if old and old.get("manual"):
                rec["manual"] = old["manual"]                 # added by hand on the display: stays so
            if old and "scratch" in old:
                rec["scratch"] = old["scratch"]               # scratchpad note: changed only by set_scratch / web edit
            if old and old.get("etaWeb") and not old.get("routeWeb"):
                rec["routeEtas"], rec["etaWeb"] = old.get("routeEtas", rec["routeEtas"]), True   # entry time set on the web
            if old and old.get("routeWeb"):
                # the route was amended on the web (the plugin cannot read that): keep it
                rec["route"], rec["routeEtas"], rec["routeWeb"] = old.get("route", rec["route"]), old.get("routeEtas", rec["routeEtas"]), True
            self._track_changes(rec, old, by, now, ("route", "state") + EDIT_FIELDS)
            self.db.execute("INSERT OR REPLACE INTO flights VALUES (?,?,?)", (cs, json.dumps(rec), time.time()))
            self.db.commit()
        return rec

    @staticmethod
    def _track_changes(rec, old, by, now, fields):
        """Keep updatedBy / updatedAt / history only moving when something that matters actually changed."""
        changes = {}
        if old:
            for k in fields:
                if old.get(k) != rec.get(k):
                    changes[k] = [old.get(k), rec.get(k)]
            rec["history"] = old.get("history", [])
            if not changes:
                rec["updatedBy"], rec["updatedAt"] = old.get("updatedBy", by), old.get("updatedAt", now)
                return
        else:
            rec["history"] = []
        rec["updatedBy"], rec["updatedAt"] = by, now
        if changes:
            rec["history"] = (rec["history"] + [{"at": now, "by": by, "changes": changes}])[-10:]

    def edit(self, callsign, changes, by, base=None):
        """Apply a web edit. base is a record to start from when the flight is only known from the VATSIM feed."""
        cs = callsign.strip().upper()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            old = json.loads(row[0]) if row else None
            if old is None and base is None:
                return None
            rec = dict(old if old is not None else base)
            rec["callsign"] = cs
            entry = changes.pop("entryEta", None)
            for k, v in changes.items():
                rec[k] = v
            if entry:
                rec["routeEtas"] = shift_entry_eta(str(rec.get("routeEtas", "")), entry, len(str(rec.get("route", "")).split()))
                rec["etaWeb"] = True
            if "route" in changes:           # keep the times of fixes that stay; new fixes have none
                prev = dict(zip(str((old or base).get("route", "")).split(), str((old or base).get("routeEtas", "")).split()))
                rec["routeEtas"] = " ".join(prev.get(f, "--") for f in changes["route"].split())
                rec["routeWeb"] = True
            rec["lastUpdated"] = now
            rec["webEditPending"] = True
            self._track_changes(rec, old if old is not None else dict(base, history=[]), by, now, EDIT_FIELDS)
            self.db.execute("INSERT OR REPLACE INTO flights VALUES (?,?,?)", (cs, json.dumps(rec), time.time()))
            self.db.commit()
        return rec

    def set_scratch(self, callsign, text, by):
        """Scratchpad note typed in EuroScope (plugin) - kept on the flight so the FDD shows it. Returns True if the flight is known."""
        cs = callsign.strip().upper()
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            if not row:
                return False
            rec = json.loads(row[0])
            if rec.get("scratch", "") != text:
                rec["scratch"] = text
                self.db.execute("UPDATE flights SET data=? WHERE callsign=?", (json.dumps(rec), cs))
                self.db.commit()
        return True

    def set_tracking(self, callsign, tracked_by, tracked_by_id):
        """Who EuroScope shows tracking the aircraft, reported by the plugin when it changes (released, accepted, taken). Returns True if the flight is known."""
        cs = callsign.strip().upper()
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            if not row:
                return False
            rec = json.loads(row[0])
            if rec.get("trackedBy", "") != tracked_by or rec.get("trackedById", "") != tracked_by_id:
                rec["trackedBy"], rec["trackedById"] = tracked_by, tracked_by_id
                self.db.execute("UPDATE flights SET data=? WHERE callsign=?", (json.dumps(rec), cs))
                self.db.commit()
        return True

    def mark_nt(self, callsign, by, sent=True, base=None):
        """Remember (or forget) that the natTrak reminder was sent to this pilot. Returns the record or None."""
        cs = callsign.strip().upper()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            if row:
                rec = json.loads(row[0])
            elif base is not None:
                rec = dict(base, history=[])
                rec["callsign"] = cs
                rec["lastUpdated"] = now
            else:
                return None
            if sent:
                rec["ntSent"] = {"by": by, "at": now}
            else:
                rec.pop("ntSent", None)
            self.db.execute("INSERT OR REPLACE INTO flights VALUES (?,?,?)", (cs, json.dumps(rec), time.time()))
            self.db.commit()
        return rec

    def mark_cm(self, callsign, base=None, now=None):
        """Remember that a .contactme was sent to this pilot (the strip turns yellow, then red). Returns the record or None."""
        cs = callsign.strip().upper()
        now = now or time.time()
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            if row:
                rec = json.loads(row[0])
            elif base is not None:
                rec = dict(base, history=[])
                rec["callsign"] = cs
                rec["lastUpdated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                return None
            rec["cmFirst"] = rec.get("cmFirst") or rec.get("cmAt") or now      # the first request stays; cmAt is the latest
            rec["cmAt"] = now
            self.db.execute("INSERT OR REPLACE INTO flights VALUES (?,?,?)", (cs, json.dumps(rec), time.time()))
            self.db.commit()
        return rec

    def ack_web_edit(self, callsign):
        cs = callsign.strip().upper()
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (cs,)).fetchone()
            if not row:
                return
            rec = json.loads(row[0])
            if rec.get("webEditPending"):
                rec["webEditPending"] = False
                self.db.execute("UPDATE flights SET data=? WHERE callsign=?", (json.dumps(rec), cs))
                self.db.commit()

    def get(self, callsign):
        with self.lock:
            row = self.db.execute("SELECT data FROM flights WHERE callsign=?", (callsign.strip().upper(),)).fetchone()
        return json.loads(row[0]) if row else None

    def purge(self):
        with self.lock:
            self.db.execute("DELETE FROM flights WHERE updated < ?", (time.time() - STALE_FLIGHT_SECONDS,))
            self.db.execute("DELETE FROM pos_reports WHERE ts < ?", (time.time() - 24 * 3600,))
            self.db.commit()


# ----------------------------------------------------------------------------- network traffic
_SPEEDLEVEL = re.compile(r"/[NMK]\d{3,4}[FASM]\d{3,4}$")


# ----------------------------------------------------------------------------- Concorde (supersonic) tracks
# From the Gander Oceanic SOPs, Annex B 1.1.2: points are degrees.minutes (50.41 = 50 deg 41 min). Shown on the web display only.
CONCORDE_TRACK_DEFS = [
    ("SM", 1, "westbound only", [("SM15W", 50, 41, 15, 0), ("SM20W", 50, 50, 20, 0), ("SM30W", 50, 30, 30, 0), ("SM40W", 49, 16, 40, 0), ("SM50W", 47, 3, 50, 0),
                                 ("SM53W", 46, 10, 53, 0), ("SM60W", 44, 14, 60, 0), ("SM65W", 42, 46, 65, 0), ("SM67W", 42, 0, 67, 0)]),
    ("SN", 2, "eastbound only", [("SN67W", 40, 25, 67, 0), ("SN65W", 41, 40, 65, 0), ("SN60W", 43, 7, 60, 0), ("SN52W", 45, 10, 52, 30), ("SN50W", 45, 54, 50, 0),
                                 ("SN40W", 48, 10, 40, 0), ("SN30W", 49, 26, 30, 0), ("SN20W", 49, 49, 20, 0), ("SN15W", 49, 41, 15, 0)]),
    ("SO", 0, "overflow, either way (as coordinated)", [("SO15W", 48, 40, 15, 0), ("SO20W", 48, 48, 20, 0), ("SO30W", 48, 22, 30, 0), ("SO40W", 47, 4, 40, 0),
                                                        ("SO50W", 44, 45, 50, 0), ("SO52W", 44, 10, 52, 0), ("SO60W", 42, 0, 60, 0)]),
    ("SP", 0, "to the Caribbean, either way", [("SP15W", 48, 49, 14, 43), ("SP20W", 46, 49, 20, 0), ("SP45N", 45, 0, 23, 53), ("SP30W", 41, 36, 30, 0), ("SP40W", 34, 22, 40, 0)]),
]
CONC_FIXES = {n: (a + b / 60.0, -(c + d / 60.0)) for _, _, _, pts in CONCORDE_TRACK_DEFS for n, a, b, c, d in pts}
CONC_BLOCK = "FL470-600"


def concorde_tracks():
    """The four Concorde tracks in the same shape as the NAT tracks, plus supersonic/blockLevel/use for the web display."""
    return [{"id": tid, "tmi": "C", "direction": d, "supersonic": True, "blockLevel": CONC_BLOCK, "use": use,
             "route": [{"name": n, "latitude": round(CONC_FIXES[n][0], 4), "longitude": round(CONC_FIXES[n][1], 4)} for n, *_ in pts],
             "flightLevels": [], "validFrom": "", "validTo": ""} for tid, d, use, pts in CONCORDE_TRACK_DEFS]


# ----------------------------------------------------------------------------- Shanwick Tango routes
# Fixed RNAV routes in the south-east corner of the Shanwick OCA (between Northern Europe, Iberia and the Canaries). They are
# worked by Shanwick Oceanic and need an oceanic clearance like any other flight. Coordinates and rules: the Shanwick Tango route
# chart (positions in degrees, minutes, seconds as published) and the Gander Oceanic SOPs. Shown on the web display only.
def _dms(d, m=0.0, s=0.0):
    return d + m / 60.0 + s / 3600.0


TANGO_FIXES = {
    "OMOKO": (_dms(48, 50.2), -_dms(12, 0)),
    "TAMEL": (_dms(48, 43.7), -_dms(10, 29.8)),
    "LASNO": (_dms(48, 35.9), -_dms(9, 0)),
    "GELPO": (_dms(48, 38, 19), -_dms(9, 29, 19)),
    "ADVAT": (_dms(45, 0), -_dms(9, 28, 33)),
    "BEGAS": (_dms(45, 0), -_dms(9, 0)),
    "BERUX": (_dms(45, 0), -_dms(11, 0)),
    "NILAV": (_dms(45, 0), -_dms(13, 25)),
    "GONAN": (_dms(45, 0), -_dms(14, 0)),
}
_EVEN_300_400 = [fl * 100 for fl in range(300, 401, 20)]
_ODD_290_410 = [fl * 100 for fl in range(290, 411, 20)]
# id, rule in words, flight levels (feet, empty = no level rule published here), fixes in the direction of use
TANGO_ROUTE_DEFS = [
    ("T9", "southbound only, even levels FL300-400", _EVEN_300_400, ["LASNO", "BEGAS"]),
    ("T290", "northbound only, odd levels FL290-410", _ODD_290_410, ["ADVAT", "GELPO"]),
    ("T213", "both directions", [], ["TAMEL", "BERUX"]),
    ("T13", "northbound, continues into Santa Maria", [], ["NILAV", "OMOKO"]),
    ("T16", "southbound, continues into Santa Maria", [], ["OMOKO", "GONAN"]),
]


def tango_tracks():
    """The Tango routes in the same shape as the NAT tracks, plus tango:true and use for the web display."""
    return [{"id": tid, "tmi": "T", "direction": 0, "tango": True, "use": use,
             "tangoDir": "both" if use.startswith("both") else ("north" if use.startswith("north") else "south"),
             "route": [{"name": n, "latitude": round(TANGO_FIXES[n][0], 4), "longitude": round(TANGO_FIXES[n][1], 4)} for n in fixes],
             "flightLevels": list(levels), "validFrom": "", "validTo": ""} for tid, use, levels, fixes in TANGO_ROUTE_DEFS]


def tango_match(tokens):
    """The Tango route a filed route uses, or None. Returns (id, fixes in the order flown, northbound).
    A route matches when it names the airway (T9 ...) and at least one of that route's fixes, or names both of its fixes.
    The airway name alone is not enough: other parts of the world have a T9 too."""
    toks = [_SPEEDLEVEL.sub("", str(t).upper()) for t in tokens]
    best = None
    for tid, _use, _levels, fixes in TANGO_ROUTE_DEFS:
        pos = {f: toks.index(f) for f in fixes if f in toks}
        named = tid in toks
        if not ((named and pos) or len(pos) == len(fixes)):
            continue
        first = min(pos.values()) if pos else toks.index(tid)
        if best is None or first < best[0]:
            flown = sorted(pos, key=lambda f: pos[f]) if len(pos) > 1 else list(fixes)
            best = (first, tid, flown)
    if not best:
        return None
    _, tid, flown = best
    if len(flown) < 2:
        flown = next(list(f) for t, _u, _l, f in TANGO_ROUTE_DEFS if t == tid)
    north = TANGO_FIXES[flown[-1]][0] > TANGO_FIXES[flown[0]][0]
    return tid, flown, north


def oceanic_point(token):
    """Coordinate waypoints as used on the North Atlantic: '52/50', '5730/30', '52N050W', '5230N05000W'.
    Returns (name, lat, lon) or None."""
    t = _SPEEDLEVEL.sub("", token.upper())
    if t in CONC_FIXES:                                       # SM20W, SN30W ... (Concorde tracks)
        return t, CONC_FIXES[t][0], CONC_FIXES[t][1]
    m = re.fullmatch(r"(\d{2})(\d{2})N|N(\d{2})(\d{2})", t)   # ARINC 424 7.2.5: 5020N = 50N 020W, N5020 = 50.5N (half degree) 020W
    if m:
        if m.group(1):
            return t, float(m.group(1)), -float(m.group(2))
        return t, float(m.group(3)) + 0.5, -float(m.group(4))
    m = re.fullmatch(r"(\d{2})(\d{2})?/(\d{2,3})", t)
    if m:
        lat = int(m.group(1)) + (int(m.group(2)) / 60.0 if m.group(2) else 0.0)
        return t, lat, -float(m.group(3))
    m = re.fullmatch(r"(\d{2})(\d{2})?([NS])(\d{3})(\d{2})?([EW])", t)
    if m:
        lat = int(m.group(1)) + (int(m.group(2)) / 60.0 if m.group(2) else 0.0)
        lon = int(m.group(4)) + (int(m.group(5)) / 60.0 if m.group(5) else 0.0)
        if m.group(3) == "S":
            lat = -lat
        if m.group(6) == "W":
            lon = -lon
        return t, lat, lon
    return None


# ----------------------------------------------------------------------------- NAT track tokens in filed routes
NAT_TOKEN = re.compile(r"NAT([A-Z])")


def expand_nat_tokens(tokens, tracks, etas=None):
    """Pilots file  ENTRY NATF EXIT  (for example  HOIST NATF GOMUP). Replace the NATx token by the fixes of the
    active track x, from the filed entry fix to the filed exit fix, so the route has the oceanic coordinates.
    Returns (tokens, etas, expanded_letters). etas (a list the same length as tokens, or None) gets "--" for new fixes.
    A NATx token with no active track of that letter is dropped (it is not a real fix)."""
    by_id = {str(t.get("id", "")).upper(): [str(r["name"]).upper() for r in t.get("route", [])] for t in tracks}
    out, out_etas, done = [], ([] if etas is not None else None), []
    for i, tok in enumerate(tokens):
        m = NAT_TOKEN.fullmatch(_SPEEDLEVEL.sub("", tok.upper()))
        if not m:
            out.append(tok)
            if out_etas is not None:
                out_etas.append(etas[i] if i < len(etas) else "--")
            continue
        names = by_id.get(m.group(1))
        if not names:
            continue                                          # no such track today: drop the token
        prev = next((x.upper() for x in reversed(out) if x.upper() != "DCT"), None)
        nxt = next((x.upper() for x in tokens[i + 1:] if x.upper() != "DCT" and not NAT_TOKEN.fullmatch(_SPEEDLEVEL.sub("", x.upper()))), None)
        ip = names.index(prev) if prev in names else None
        inn = names.index(nxt) if nxt in names else None
        if ip is not None and inn is not None:
            inner = names[ip + 1:inn] if ip < inn else list(reversed(names[inn + 1:ip]))
        elif ip is not None:
            inner = names[ip + 1:]
        elif inn is not None:
            inner = names[:inn]
        else:
            inner = names
        for n in inner:
            out.append(n)
            if out_etas is not None:
                out_etas.append("--")
        done.append(m.group(1))
    return out, out_etas, done


def parse_level(alt):
    """Flight plan altitude ('39000', 'FL390', 'F390', '390', 'A050') -> flight level (390)."""
    digits = re.sub(r"\D", "", alt or "")
    if not digits:
        return 0
    n = int(digits)
    if alt.upper().startswith("A"):
        return n
    return n // 100 if n >= 1000 else n


def pilot_level(pilot, fp):
    """The level to show for a flight nobody has tracked yet. Normally the cruise level filed on VATSIM, but a pilot who is flying well above
    what was filed (filed FL240, flying FL400) is shown at the level actually flown, to the nearest 10."""
    filed = parse_level((fp or {}).get("altitude"))
    try:
        flown = int(round(float((pilot or {}).get("altitude")) / 1000.0)) * 10
    except (TypeError, ValueError):
        return filed
    return flown if flown >= 250 and flown >= filed + 10 else filed


def _plain_fix(token):
    """A named 5-letter fix (ALLRY, MALOT) - not DCT, an airway, a procedure or a coordinate."""
    t = _SPEEDLEVEL.sub("", token.upper())
    return t if re.fullmatch(r"[A-Z]{5}", t) and t != "DCT" else None


VOICE_REMARK = re.compile(r"(?:^|\s)/([TRV])(?:/|\s|$)")


def voice_mode_from_remarks(remarks):
    """How the pilot filed their communication mode in the VATSIM flight plan remarks: /T/ = text only (cannot hear or speak), /R/ = receive only
    (hears voice, replies by text), /V/ or nothing = voice. Returns "text", "receive" or "" (voice / not stated)."""
    found = set(VOICE_REMARK.findall(str(remarks or "").upper()))
    return "text" if "T" in found else "receive" if "R" in found else ""


SELCAL_REMARK = re.compile(r"\bSEL(?:CAL)?\s*[/:= ]\s*([A-Z0-9]{4})\b")


def selcal_from_remarks(remarks):
    """The SELCAL a pilot filed in the remarks of the VATSIM flight plan (SEL/ABCD, SELCAL ABCD), or "". Any four letters or numbers."""
    m = SELCAL_REMARK.search(str(remarks or "").upper())
    return m.group(1) if m else ""


def convert_network_pilot(pilot, tracks):
    """One pilot from the VATSIM data feed -> a flight record, or None if the route does not cross the ocean.
    The route is the oceanic coordinates plus the named entry fix before them and the exit fix after them."""
    fp = pilot.get("flight_plan") or {}
    route_str = fp.get("route") or ""
    tokens = expand_nat_tokens(route_str.split(), tracks)[0]  # HOIST NATF GOMUP -> HOIST <track F fixes> GOMUP
    idx = []                                                  # (index in route, (name, lat, lon)) of oceanic coordinates
    for i, tok in enumerate(tokens):
        p = oceanic_point(tok)
        if p and 30 <= p[1] <= 72 and -70 <= p[2] <= -4:
            idx.append((i, p))
    if len(idx) < 2:
        tg = tango_match(tokens)
        if tg:
            return _tango_record(pilot, fp, tg)
        if inactive_nat_token(route_str, tracks):                 # filed NATE but track E is not in use today: still ours to see (an RR flight)
            return _rr_record(pilot, fp, tracks)
        return None
    pts = [p for _, p in idx]
    entry = exit_ = None
    j = idx[0][0] - 1                                         # entry fix: the token before the first coordinate (skipping DCT)
    while j >= 0 and tokens[j].upper() == "DCT":
        j -= 1
    if j >= 0:
        entry = _plain_fix(tokens[j])
    j = idx[-1][0] + 1                                        # exit fix: the token after the last coordinate (skipping DCT)
    while j < len(tokens) and tokens[j].upper() == "DCT":
        j += 1
    if j < len(tokens):
        exit_ = _plain_fix(tokens[j])
    names = ([entry] if entry else []) + [p[0] for p in pts] + ([exit_] if exit_ else [])
    coord_names = [p[0] for p in pts]
    direction = pts[-1][2] > pts[0][2]                        # moving towards Europe = eastbound
    track = "RR"
    flown = {(round(p[1], 2), round(p[2], 2)) for p in pts}   # compare positions, not spelling (61/50 == 61N050W)
    for t in list(tracks) + concorde_tracks():                # on a track if it passes the whole track's coordinate fixes (Concorde tracks too)
        tpts = [oceanic_point(r["name"]) for r in t.get("route", [])]
        tpos = [(round(q[1], 2), round(q[2], 2)) for q in tpts if q]
        if len(tpos) >= 3 and all(pos in flown for pos in tpos):
            track = t["id"]
            break
    return {
        "callsign": pilot.get("callsign", "").upper(), "type": fp.get("aircraft_short") or "",
        "assignedLevel": pilot_level(pilot, fp), "assignedMach": 0,
        "track": track, "route": " ".join(names), "routeEtas": " ".join(["--"] * len(names)),
        "departure": fp.get("departure") or "", "arrival": fp.get("arrival") or "",
        "direction": direction, "etd": fp.get("deptime") or "", "selcal": selcal_from_remarks(fp.get("remarks")),
        "datalinkConnected": False, "isEquipped": True, "state": "", "relevant": True,
        "trackedBy": "", "trackedById": "", "targetMode": 3,
        "lastUpdated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "vatsim",
    }



def _tango_record(pilot, fp, tg):
    """A flight record for a pilot filed on a Tango route. Northbound counts as 'eastbound', southbound as 'westbound'."""
    tid, flown, north = tg
    return {
        "callsign": pilot.get("callsign", "").upper(), "type": fp.get("aircraft_short") or "",
        "assignedLevel": pilot_level(pilot, fp), "assignedMach": 0,
        "track": tid, "route": " ".join(flown), "routeEtas": " ".join(["--"] * len(flown)),
        "departure": fp.get("departure") or "", "arrival": fp.get("arrival") or "",
        "direction": north, "etd": fp.get("deptime") or "", "selcal": selcal_from_remarks(fp.get("remarks")),
        "datalinkConnected": False, "isEquipped": True, "state": "", "relevant": True,
        "trackedBy": "", "trackedById": "", "targetMode": 3,
        "lastUpdated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "vatsim",
    }


def inactive_nat_token(route_str, tracks):
    """True if the filed route has a NATx token for a track that is not in use today (so it could not be expanded)."""
    active = {str(t.get("id", "")).upper() for t in tracks}
    for tok in (route_str or "").upper().split():
        m = NAT_TOKEN.fullmatch(_SPEEDLEVEL.sub("", tok))
        if m and m.group(1) not in active:
            return True
    return False


def _rr_record(pilot, fp, tracks):
    """A random-route flight built from the plain fixes of the filed route (no oceanic coordinates to go on).
    The direction is a guess from where the flight starts (Europe = westbound)."""
    names = []
    for tok in expand_nat_tokens((fp.get("route") or "").upper().split(), tracks)[0]:
        if tok == "DCT" or re.fullmatch(r"[A-Z]{1,2}\d{1,3}[A-Z]?", tok) or re.fullmatch(r"[NMK]\d{3,4}[FAMS]\d{3,4}", tok):
            continue
        names.append(tok)
    dep = (fp.get("departure") or "").upper()
    return {
        "callsign": pilot.get("callsign", "").upper(), "type": fp.get("aircraft_short") or "",
        "assignedLevel": pilot_level(pilot, fp), "assignedMach": 0,
        "track": "RR", "route": " ".join(names), "routeEtas": " ".join(["--"] * len(names)),
        "departure": dep, "arrival": fp.get("arrival") or "",
        "direction": not dep[:1] in ("E", "L", "B"), "etd": fp.get("deptime") or "", "selcal": selcal_from_remarks(fp.get("remarks")),
        "datalinkConnected": False, "isEquipped": True, "state": "", "relevant": True,
        "trackedBy": "", "trackedById": "", "targetMode": 3,
        "lastUpdated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "vatsim",
    }


def convert_manual_pilot(pilot, tracks):
    """A flight added by hand: the same record as the VATSIM feed gives, but for any pilot with a flight plan.
    If the route does not have two oceanic coordinates the plain fixes of the route are used and the direction is a guess
    from where the flight starts (Europe = westbound)."""
    rec = convert_network_pilot(pilot, tracks)
    if rec:
        return rec
    fp = pilot.get("flight_plan") or {}
    if not fp:
        return None
    return _rr_record(pilot, fp, tracks)


def oca_warning(rec, pilot, tracks):
    """None if the filed route enters the Gander / Shanwick oceanic area (it is on a NAT, Tango or Concorde track, or it has an oceanic coordinate
    between 45N and 61N). Otherwise a sentence saying where the route goes instead, for the controller who is about to add the strip."""
    tid = str((rec or {}).get("track") or "")
    if tid and tid != "RR":
        return None
    fp = (pilot or {}).get("flight_plan") or {}
    toks = expand_nat_tokens((fp.get("route") or "").upper().split(), tracks)[0]
    pts = [p for p in (oceanic_point(t) for t in toks) if p]
    if any(45.0 <= p[1] <= 61.0 for p in pts):
        return None
    dep, arr = (fp.get("departure") or "").upper(), (fp.get("arrival") or "").upper()
    trip = (" (%s to %s)" % (dep, arr)) if dep and arr else ""
    if not pts:
        return "The filed route%s has no oceanic coordinates, so it does not look as if it will enter Gander or Shanwick airspace." % trip
    where = []
    for _, lat, lon in pts:
        if lat > 61.0:
            name = "Reykjavik (BIRD)"
        elif lon > -45.0:
            name = "Santa Maria"
        else:
            name = "New York"
        if name not in where:
            where.append(name)
    return "The filed route%s will not enter Gander or Shanwick airspace. Its oceanic route is via %s." % (trip, " / ".join(where))


class NatTrakFeed:
    """natTrak clearances and pending requests (public endpoint, no login). Keeps the last good copy."""
    def __init__(self, url=NATTRAK_PLUGIN_URL):
        self.url = url
        self.lock = threading.Lock()
        self.items, self.updated, self.error = [], None, None

    def refresh(self, fetch=None):
        try:
            if fetch:
                data = fetch()
            else:
                req = urllib.request.Request(self.url, headers={"User-Agent": "vnaaats-server"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
            if not isinstance(data, list):
                raise ValueError("unexpected natTrak response")
            with self.lock:
                self.items, self.updated, self.error = data, time.time(), None
            log.info("natTrak refreshed: %d messages", len(data))
        except Exception as e:
            with self.lock:
                self.error = str(e)
            log.error("natTrak refresh failed: %s", e)

    def loop(self):
        while True:
            self.refresh()
            time.sleep(FEED_SECONDS)

    def all(self):
        with self.lock:
            return list(self.items)

    def by_callsign(self):
        out = {}
        for it in self.all():                              # later entries (newest) win
            if it.get("callsign"):
                out[it["callsign"].upper()] = it
        return out


class NetworkTraffic:
    """Keeps the oceanic-bound flights from the public VATSIM data feed (flight plan data only)."""
    def __init__(self, cache, url=VATSIM_FEED, natrak=None):
        self.cache, self.url, self.natrak = cache, url, natrak
        self.lock = threading.Lock()
        self.flights, self.updated, self.error = [], None, None
        self.positions = {}      # callsign -> (lat, lon) for every pilot on the network (used by the CPDLC logon distance rule)
        self.controllers = []    # online ATC that aircraft can be transferred to: [{callsign, frequency, name, facility}]
        self.atc_freq = {}       # "133.500" -> callsign of every online controller (any position)
        self.pilots = {}         # callsign -> the pilot as in the VATSIM feed (for adding a flight by hand)
        self.tuned = {}          # pilot callsign -> set of frequencies (MHz string) the pilot has tuned, from the transceivers feed
        self.atc_all = {}        # "121.900" -> [callsigns of every online controller on it]: frequencies are NOT unique worldwide
        self.atc_range = {}      # controller callsign -> visual range in nm (from the feed)
        self.atc_calls = set()   # callsign of every controller online (any position, not ATIS)
        self.online_cids = set() # CID of everyone connected right now (pilots, controllers, observers)
        self.ctrl_by_cid = {}    # CID -> callsigns of the controller positions that CID is connected on (not observers, not ATIS)
        self.ctrl_by_cid = {}    # CID -> callsigns of the controller positions that CID is connected on (no ATIS)
        self.tx_pos = {}         # callsign -> [(lat, lon)] of its transceivers (from the transceivers feed)
        self.slurper_url = SLURPER_URL
        self.slurper_cache = {}  # cid -> (time, callsigns): a waiting sign-in asks every few seconds, so keep answers for 4 s
        self.last_tx = 0

    def _in_range(self, pilot, controller):
        """Could this pilot hear this controller? Unknown positions give True, so a feed without them behaves as before."""
        pp = self.positions.get(pilot)
        sites = self.tx_pos.get(controller)
        if not pp or not sites:
            return True
        reach = max(float(self.atc_range.get(controller) or 0), 60.0)       # at least ~60 nm, else the controller's own visual range
        return min(_gc_nm(pp[0], pp[1], s[0], s[1]) for s in sites) <= reach

    def is_offline(self, callsign):
        """True only when the feed is healthy (recent, has pilots) and this callsign is not in it. None if we cannot tell."""
        with self.lock:
            if not self.positions or not self.updated or time.time() - self.updated > 600:
                return None
            return (callsign or "").upper() not in self.positions

    def controller_positions(self, cid):
        """Callsigns this CID is controlling on right now ([] if none). None when the feed is not healthy (cannot tell)."""
        with self.lock:
            if not self.updated or time.time() - self.updated > 600:
                return None
            return list(self.ctrl_by_cid.get(re.sub(r"\D", "", str(cid)), []))

    def live_positions(self, cid, fetch=None):
        """Callsigns this CID is controlling on right now, asked of VATSIM's live slurper (seconds old, not the ~1 minute old feed).
        Same rules as VACS: the ATC rows with a visibility range above zero, so ATIS is ignored. None if the slurper cannot be read."""
        cid = re.sub(r"\D", "", str(cid))
        if not cid or (not fetch and (not self.slurper_url or self.slurper_url == "off")):
            return None
        hit = self.slurper_cache.get(cid)
        if hit and time.time() - hit[0] < 4:
            return list(hit[1])
        try:
            if fetch:
                text = fetch(cid)
            else:
                req = urllib.request.Request(self.slurper_url.rstrip("/") + "/users/info?cid=" + cid, headers={"User-Agent": "vnaaats-server"})
                with urllib.request.urlopen(req, timeout=3) as r:
                    text = r.read().decode("utf-8", "replace")
        except Exception as e:
            log.warning("Slurper lookup failed: %s", e)
            return None
        out = []
        for line in str(text).splitlines():
            f = line.split(",")
            try:
                if len(f) > 4 and f[0].strip() == cid and f[2].strip().lower() == "atc" and float(f[4] or 0) > 0 and not f[1].upper().endswith("_ATIS"):
                    out.append(f[1].strip().upper())
            except ValueError:
                pass
        self.slurper_cache[cid] = (time.time(), out)
        return list(out)

    def cid_online(self, cid):
        """True/False: is this VATSIM CID connected to the network right now? None when the feed is not healthy (cannot tell)."""
        with self.lock:
            if not self.online_cids or not self.updated or time.time() - self.updated > 600:
                return None
            return re.sub(r"\D", "", str(cid)) in self.online_cids

    def atc_online(self, callsign):
        """True/False: is this controller callsign online on the network right now? None when the feed is not healthy (cannot tell)."""
        with self.lock:
            if not self.atc_calls or not self.updated or time.time() - self.updated > 600:
                return None
            return (callsign or "").upper() in self.atc_calls

    def position(self, callsign):
        with self.lock:
            return self.positions.get((callsign or "").upper())

    def lookup_pilot(self, callsign):
        with self.lock:
            return self.pilots.get((callsign or "").upper())

    def situation(self, lat0=40.0, lat1=75.0, lon0=-75.0, lon1=5.0, limit=900):
        """Every airborne pilot inside a box, for the situation display: {"updated": feed time, "flights": [{cs, lat, lon, hdg, gs, alt, type, dep, arr}]}."""
        with self.lock:
            pilots, updated = self.pilots, self.updated
        out = []
        for cs, p in pilots.items():
            if len(out) >= limit:
                break
            try:
                lat, lon = float(p["latitude"]), float(p["longitude"])
                gs = int(p.get("groundspeed") or 0)
            except (KeyError, TypeError, ValueError):
                continue
            if not (lat0 <= lat <= lat1 and lon0 <= lon <= lon1) or gs < 60:
                continue                                          # outside the box, or on the ground
            fp = p.get("flight_plan") or {}
            out.append({"cs": cs, "lat": round(lat, 4), "lon": round(lon, 4), "hdg": int(p.get("heading") or 0), "gs": gs,
                        "alt": int(p.get("altitude") or 0), "type": str(fp.get("aircraft_short") or "")[:6],
                        "dep": str(fp.get("departure") or "")[:4], "arr": str(fp.get("arrival") or "")[:4]})
        return {"updated": updated, "flights": out}

    def comm_for(self, callsign):
        """Who the pilot is talking to: {"kind": "oceanic"|"domestic"|"unicom", "by": callsign or "", "freq": "133.500"} or None.
        Worked out from the frequencies the pilot has tuned (transceivers feed) matched to the online controllers."""
        with self.lock:
            freqs = self.tuned.get((callsign or "").upper())
            if not freqs:
                return None
            me = (callsign or "").upper()
            for f in sorted(freqs):
                cands = self.atc_all.get(f) or ([self.atc_freq[f]] if f in self.atc_freq else [])
                by = next((c for c in cands if self._in_range(me, c)), None)       # same frequency on the other side of the world is not "talking to"
                if by:
                    return {"kind": "oceanic" if by.startswith(OCEANIC_PREFIXES) else "domestic", "by": by, "freq": f}
            if "122.800" in freqs:
                return {"kind": "unicom", "by": "UNICOM", "freq": "122.800"}
            if (callsign or "").upper() in self.positions:      # online and tuned to nobody we know: not tracked by anyone
                return {"kind": "none", "by": "", "freq": ""}
        return None

    def refresh_transceivers(self, fetch=None):
        try:
            if fetch:
                data = fetch()
            else:
                req = urllib.request.Request(VATSIM_TRANSCEIVERS, headers={"User-Agent": "vnaaats-server"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
            tuned = {}
            sites = {}
            for row in data:
                cs = str(row.get("callsign", "")).upper()
                for t in row.get("transceivers", []):
                    try:
                        tuned.setdefault(cs, set()).add("%.3f" % (int(t["frequency"]) / 1e6))
                    except (KeyError, TypeError, ValueError):
                        pass
                    try:
                        sites.setdefault(cs, []).append((float(t["latDeg"]), float(t["lonDeg"])))
                    except (KeyError, TypeError, ValueError):
                        pass
            with self.lock:
                self.tuned = tuned
                self.tx_pos = sites
        except Exception as e:
            log.error("Transceivers refresh failed: %s", e)

    def refresh(self, fetch=None):
        try:
            if fetch:
                data = fetch()
            else:
                req = urllib.request.Request(self.url, headers={"User-Agent": "vnaaats-server"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
            with self.cache.lock:
                tracks = list(self.cache.tracks)
            out = []
            for pilot in data.get("pilots", []):
                rec = convert_network_pilot(pilot, tracks)
                if rec and rec["callsign"]:
                    out.append(rec)
            pos = {}
            raw = {}
            for pilot in data.get("pilots", []):
                try:
                    raw[str(pilot["callsign"]).upper()] = pilot
                except (KeyError, TypeError):
                    pass
            for pilot in data.get("pilots", []):
                try:
                    pos[str(pilot["callsign"]).upper()] = (float(pilot["latitude"]), float(pilot["longitude"]))
                except (KeyError, TypeError, ValueError):
                    pass
            ctrls = []
            atc = {}
            atc_all = {}
            atc_range = {}
            calls = set()
            for c in data.get("controllers", []):
                try:
                    if not str(c["callsign"]).upper().endswith("_ATIS"):
                        calls.add(str(c["callsign"]).upper())
                except (KeyError, TypeError):
                    pass
                try:
                    cs, fr = str(c["callsign"]).upper(), "%.3f" % float(c.get("frequency", 0))
                    if int(c.get("facility", 0)) >= 1 and not cs.endswith("_ATIS") and fr != "199.998":
                        atc[fr] = cs
                        atc_all.setdefault(fr, []).append(cs)
                        atc_range[cs] = float(c.get("visual_range") or 0)
                except (KeyError, TypeError, ValueError):
                    pass
                try:
                    if int(c.get("facility", 0)) in (1, 5, 6) and not str(c["callsign"]).upper().endswith("_ATIS"):
                        ctrls.append({"callsign": str(c["callsign"]).upper(), "frequency": str(c.get("frequency", "")),
                                      "name": str(c.get("name", "")), "facility": int(c["facility"]), "logon": str(c.get("logon_time", ""))})
                except (KeyError, TypeError, ValueError):
                    pass
            cids = set()
            for who in list(data.get("pilots", [])) + list(data.get("controllers", [])):
                try:
                    cids.add(str(int(who["cid"])))
                except (KeyError, TypeError, ValueError):
                    pass
            by_cid = {}
            for c in data.get("controllers", []):
                try:
                    cs = str(c["callsign"]).upper()
                    if not cs.endswith("_ATIS") and int(c.get("facility", 0)) >= 1:
                        by_cid.setdefault(str(int(c["cid"])), []).append(cs)
                except (KeyError, TypeError, ValueError):
                    pass
            with self.lock:
                self.ctrl_by_cid = by_cid
                self.online_cids = cids
                self.flights, self.updated, self.error = out, time.time(), None
                self.positions = pos
                self.pilots = raw
                self.atc_freq = atc
                self.atc_all, self.atc_range = atc_all, atc_range
                self.atc_calls = calls
                self.controllers = sorted(ctrls, key=lambda x: x["callsign"])
            log.info("Network traffic refreshed: %d oceanic flights", len(out))
            if time.time() - self.last_tx >= TRANSCEIVER_SECONDS - 1:
                self.last_tx = time.time()
                self.refresh_transceivers()
        except Exception as e:
            with self.lock:
                self.error = str(e)
            log.error("Network traffic refresh failed: %s", e)

    def loop(self):
        while True:
            self.refresh()
            time.sleep(FEED_SECONDS)

    def all(self):
        with self.lock:
            flights = [dict(f) for f in self.flights]
        with self.lock:
            pilots = self.pilots
        with self.cache.lock:
            fixes = dict(self.cache.fixes)
        for f in flights:                                  # no plugin times yet: work them out from the pilot's position and speed
            have = str(f.get("routeEtas", "")).split()
            if ("--" in have or not have) and not f.get("etaWeb"):
                est = estimate_etas(f.get("route", ""), pilots.get(f["callsign"]) or {}, fixes)
                if est:
                    if len(have) != len(est):
                        have = ["--"] * len(est)
                    # fill only the gaps (lat/long points the plugin gave no time for); times the plugin or a controller set are kept
                    filled = [h if h != "--" else e for h, e in zip(have, est)]
                    if filled != have:
                        f["routeEtas"] = " ".join(filled)
                        f["etaCalc"] = True
        if not self.natrak:
            return flights
        clearances = self.natrak.by_callsign()
        with self.cache.lock:
            track_ids = {t["id"] for t in self.cache.tracks}
        for f in flights:                                  # fill in what the controller cleared on natTrak
            c = clearances.get(f["callsign"])
            if not c or c.get("status") != "CLEARED":
                continue
            if str(c.get("level", "")).isdigit():
                f["assignedLevel"] = int(c["level"])
            try:
                f["assignedMach"] = int(round(float(c["mach"]) * 100))
            except (TypeError, ValueError):
                pass
            if c.get("nat") in track_ids:
                f["track"] = c["nat"]
            f["trackedBy"] = "NATTRAK"
        return flights


# ----------------------------------------------------------------------------- login
class Auth:
    """Who may edit flights from the web. VATSIM Connect and/or a shared password. Sessions live in memory (a restart logs everyone out)."""

    def __init__(self, env=os.environ):
        self.password = env.get("VNAAATS_FDD_PASSWORD", "")
        self.on_position = None           # fn(cid) -> True/False/None: is this CID controlling on VATSIM now (key sign-ins close an hour after they leave)
        if env.get("VNAAATS_SHARED_PASSWORD", "on").lower() == "off":
            self.password = ""            # shared password switched off: only personal passwords (and VATSIM Connect) work
        self.client_id = env.get("VNAAATS_CONNECT_CLIENT_ID", "")
        self.client_secret = env.get("VNAAATS_CONNECT_CLIENT_SECRET", "")
        self.public_url = env.get("VNAAATS_PUBLIC_URL", "").rstrip("/")
        self.connect_base = env.get("VNAAATS_CONNECT_BASE", "https://auth.vatsim.net").rstrip("/")
        self.allowed_cids = {c.strip() for c in env.get("VNAAATS_ALLOWED_CIDS", "").split(",") if c.strip()}
        self.min_rating = int(env.get("VNAAATS_MIN_RATING", "2"))
        self.on_usage = None      # (cid, position, seconds): time on position, counted from the display's own pings
        self.positions = [p.strip().upper() for p in env.get("VNAAATS_POSITIONS", DEFAULT_POSITIONS).split(",") if p.strip()]
        self.lock = threading.Lock()
        self.sessions = {}        # token -> {cid, name, via, position, expires}
        self.states = {}          # oauth state -> expires
        self.failures = {}        # ip -> [timestamps of failed password attempts]
        self.tablet = {}          # one-time tablet link code -> {session fields, expires}
        self.state_data = {}      # oauth state -> what the sign-in is for ({"purpose": "fdd" | "key", ...})
        self.claims = {}          # one-time code -> {key details, expires}: a key issued after VATSIM sign-in, collected once by the page

    @property
    def connect_enabled(self):
        return bool(self.client_id and self.client_secret and self.public_url)

    @property
    def enabled(self):
        return bool(self.password) or self.connect_enabled

    def make_tablet_code(self, token):
        """A one-time code (valid 5 minutes) that signs a tablet or second screen in as the same controller and position."""
        with self.lock:
            s = self.sessions.get(token or "")
            if not s or s["expires"] < time.time() or s.get("via") == "admin":
                return None
            code = secrets.token_urlsafe(16)
            self.tablet[code] = {"cid": s["cid"], "name": s["name"], "via": s["via"], "position": s["position"], "keyExpires": s.get("keyExpires", 0), "expires": time.time() + TABLET_CODE_SECONDS}
            return code

    def use_tablet_code(self, code):
        """Spends the code (it works once). Returns a new session token, or None."""
        with self.lock:
            rec = self.tablet.pop(code or "", None)
        if not rec or rec["expires"] < time.time():
            return None
        token = self.create_session(rec["cid"], rec["name"], rec["via"], key_expires=rec["keyExpires"])
        if rec["position"]:
            self.set_position(token, rec["position"])
        return token

    def _clean(self):
        now = time.time()
        for c in [c for c, r in self.tablet.items() if r["expires"] < now]:
            del self.tablet[c]
        for t in [t for t, s in self.sessions.items() if s["expires"] < now]:
            del self.sessions[t]
        for t in [t for t, e in self.states.items() if e < now]:
            del self.states[t]
            self.state_data.pop(t, None)
        for t in [t for t, r in self.claims.items() if r["expires"] < now]:
            del self.claims[t]

    def names_at(self, position):
        """Lower-case names of the people signed in on the FDD at this position right now."""
        position = (position or "").strip().upper()
        now = time.time()
        with self.lock:
            return {s["name"].strip().lower() for s in self.sessions.values() if s["position"] == position and s["expires"] > now and s.get("name")}

    def position_for(self, callsigns):
        """The FDD position for a controller connection: an exact position first, then any callsign of a position family (CZQO_..., EGGX_..., NAT_...)."""
        calls = [c.upper() for c in callsigns]
        for c in calls:
            if c in self.positions:
                return c
        fam = {p.split("_")[0] for p in self.positions}
        for c in calls:
            if c.split("_")[0] in fam and re.fullmatch(r"[A-Z0-9_]{3,16}", c):
                return c
        return ""

    def create_session(self, cid, name, via, key_expires=0):
        token = secrets.token_urlsafe(32)
        with self.lock:
            self._clean()
            self.sessions[token] = {"cid": cid, "name": name, "via": via, "position": "", "expires": time.time() + SESSION_SECONDS, "keyExpires": key_expires, "seen": time.time()}
        return token

    def touch(self, token):
        """The controller's display just talked to the server (the FDD asks for data every few seconds while it is open)."""
        with self.lock:
            s = self.sessions.get(token or "")
            if s:
                now = time.time()
                if self.on_usage and s.get("position") and s["position"] not in ("OBSERVER", "ADMIN"):
                    self.on_usage(s["cid"], s["position"], now - s.get("seen", now))
                s["seen"] = now

    def reap_idle(self, now=None, seconds=None):
        """Sign out controllers who hold a position but whose display has been silent for VACATE_SECONDS (they closed FDD and did not
        reopen it). Returns [(token, session)] of those removed, so the caller can stop their CPDLC station and free the position.
        A session that no longer holds a position (changed position, handed off, taken over) is not touched here."""
        now = time.time() if now is None else now
        limit = VACATE_SECONDS if seconds is None else seconds
        gone = []
        with self.lock:
            for token, s in list(self.sessions.items()):
                if s.get("position") and now - s.get("seen", now) > limit:
                    gone.append((token, dict(s)))
                    del self.sessions[token]
        return gone

    def set_dev(self, token, on):
        """Development mode for this sign-in (unlocked with the admin password): it opens the preview screens for this session only."""
        with self.lock:
            s = self.sessions.get(token or "")
            if not s or s["expires"] <= time.time():
                return False
            s["dev"] = bool(on)
            return True

    def get(self, token):
        with self.lock:
            s = self.sessions.get(token or "")
            s = dict(s) if s and s["expires"] > time.time() else None
        if s and s.get("via") == "key" and self.on_position:
            now = time.time()
            try:
                on = self.on_position(s["cid"])                  # True / False, or None when the feed cannot be read (never closes then)
            except Exception:
                on = None
            with self.lock:
                live = self.sessions.get(token)
                if live is None:
                    return None
                if on is None or on:
                    if on:
                        live["last_on"] = now
                    return dict(live)
                if now - live.get("last_on", live["expires"] - SESSION_SECONDS) > DISCONNECT_SECONDS:
                    del self.sessions[token]                     # off VATSIM for over an hour: the display goes back to "Awaiting an active VATSIM connection"
                    return None
                return dict(live)
        return s

    def set_position(self, token, position):
        position = (position or "").strip().upper()
        if position == "":                                   # "change position": go back to the position screen
            with self.lock:
                s = self.sessions.get(token or "")
                if s:
                    s["position"] = ""
                return bool(s)
        if not re.fullmatch(r"[A-Z0-9_]{3,16}", position):
            return False
        with self.lock:
            s = self.sessions.get(token or "")
            if not s:
                return False
            s["position"] = position
            s["seen"] = time.time()
            return True

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token or "", None)

    def throttled(self, ip):
        now = time.time()
        with self.lock:
            fails = [t for t in self.failures.get(ip, []) if now - t < 300]
            self.failures[ip] = fails
            return len(fails) >= 5

    def record_failure(self, ip):
        with self.lock:
            self.failures.setdefault(ip, []).append(time.time())

    def check_password(self, given):
        return bool(self.password) and hmac.compare_digest(given.encode(), self.password.encode())

    def new_state(self, data=None):
        state = secrets.token_urlsafe(16)
        with self.lock:
            self._clean()
            self.states[state] = time.time() + 600
            if data is not None:
                self.state_data[state] = dict(data)
        return state

    def use_state(self, state):
        with self.lock:
            self.state_data.pop(state, None)
            return self.states.pop(state, 0) > time.time()

    def take_state(self, state):
        """Spends a sign-in state. Returns what the sign-in was started for ({"purpose": ...}), or None when the state is unknown or too old."""
        with self.lock:
            data = self.state_data.pop(state, None)
            if self.states.pop(state, 0) <= time.time():
                return None
            return data

    def authorize_url(self, data=None):
        return self.connect_base + "/oauth/authorize?" + urllib.parse.urlencode({
            "client_id": self.client_id, "redirect_uri": self.public_url + "/auth/callback",
            "response_type": "code", "scope": "full_name vatsim_details", "state": self.new_state(data)})

    # ---- verified through VATSIM, waiting for a live connection ----
    # The proof is a signed token kept in the browser's cookie, not in the server's memory, so a server restart or update does not make
    # everyone sign in with VATSIM again. It is signed with a key made from the Connect client secret; changing that secret ends them all.
    def _pending_sign(self, body):
        key = hashlib.sha256(("vnaaats-connect-pending|" + self.client_secret).encode()).digest()
        return hmac.new(key, body.encode(), hashlib.sha256).hexdigest()[:43]

    def make_pending(self, cid, name, key_expires=0, rating=-1):
        end = int(time.time() + CONNECT_PENDING_SECONDS)
        if key_expires:
            end = min(end, int(key_expires))
        raw = json.dumps({"c": cid, "n": name, "r": rating, "e": end}, separators=(",", ":")).encode()
        body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        return body + "." + self._pending_sign(body)

    def get_pending(self, tok):
        try:
            body, sig = str(tok or "").split(".")
            if not self.client_secret or not hmac.compare_digest(sig.encode(), self._pending_sign(body).encode()):
                return None
            d = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
            if d["e"] <= time.time():
                return None
            return {"cid": str(d["c"]), "name": str(d["n"]), "expires": d["e"], "rating": int(d["r"])}
        except Exception:
            return None

    def make_claim(self, data):
        code = secrets.token_urlsafe(24)
        with self.lock:
            self._clean()
            self.claims[code] = {"data": dict(data), "expires": time.time() + CLAIM_SECONDS}
        return code

    def take_claim(self, code):
        with self.lock:
            r = self.claims.pop(code or "", None)
            return r["data"] if r and r["expires"] > time.time() else None

    def exchange_code(self, code, http=None, rating_gate=True, with_rating=False):
        """Trade the code VATSIM sent back for the member's details. Returns (cid, name) or raises ValueError.
        rating_gate=False: only prove who the person is (a key or a key-based sign-in decides what they may do), apart from an allow-list if one is set."""
        http = http or _http_json
        tok = http(self.connect_base + "/oauth/token", {
            "grant_type": "authorization_code", "client_id": self.client_id, "client_secret": self.client_secret,
            "redirect_uri": self.public_url + "/auth/callback", "code": code})
        user = http(self.connect_base + "/api/user", None, tok.get("access_token", "")).get("data", {})
        cid = str(user.get("cid", ""))
        name = (user.get("personal") or {}).get("name_full", "") or cid
        try:
            rating = int(((user.get("vatsim") or {}).get("rating") or {}).get("id", -1))
        except (TypeError, ValueError):
            rating = -1
        if not cid:
            raise ValueError("VATSIM did not return a CID")
        if cid not in self.allowed_cids and (self.allowed_cids or (rating_gate and rating < self.min_rating)):
            raise ValueError("This VATSIM account is not allowed to edit (CID %s)" % cid)
        return (cid, name, rating) if with_rating else (cid, name)


def _http_json(url, form=None, bearer=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode() if form else None)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "vNAAATS-server/2 (+https://vnaaats.com)")      # the default "Python-urllib" identity is refused (403) by some firewalls, VATSIM Connect's included
    if bearer:
        req.add_header("Authorization", "Bearer " + bearer)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:200].replace("\n", " ")
        except Exception:
            detail = ""
        raise ValueError("HTTP %s from %s%s" % (e.code, urllib.parse.urlsplit(url).path, (": " + detail) if detail else "")) from None


LATLON_OK = re.compile(r"\d{2}(?:30)?/\d{2}")          # 51/20 = 51N 020W; 5130/20 = 51 30N 020W (half degree, as on the tracks)
NAMED_OK = re.compile(r"[A-Z]{3,5}")                      # named waypoint, e.g. SOMAX


def route_problem(text):
    """Why a route text is not accepted ("" if fine). Latitude/longitude fixes must be two numbers / two numbers (51/20)."""
    fixes = [f for f in str(text).upper().split() if f != "AIRCRAFT"]   # AIRCRAFT = the plugin's "present position" placeholder, not a fix
    if not fixes:
        return "type the route fixes separated by spaces, for example 52/50 52/40 52/30"
    if len(fixes) > 40:
        return "too many fixes"
    for f in fixes:
        if LATLON_OK.fullmatch(f) or NAMED_OK.fullmatch(f):
            continue
        if re.search(r"\d", f):
            return "%s is not accepted: write latitude/longitude as two numbers / two numbers, for example 51/20 or 5130/20 for a half degree (not 51N20W)" % f
        return "%s is not a fix name (3-5 letters, or two numbers / two numbers like 51/20)" % f
    return ""


EU_PREFIX, NA_PREFIX = ("E", "L"), ("K", "C")


def route_sanity(rec):
    """("", route problem) for a flight from the VATSIM feed. A route is trusted when it crosses the ocean the way the flight should:
    Europe -> North America runs westbound, North America -> Europe eastbound. A route that runs the wrong way, or a flight
    with both ends in Europe (or both in North America), is "wrong or invalid" and the controller is asked to check it."""
    dep, arr = str(rec.get("departure", "")).upper(), str(rec.get("arrival", "")).upper()
    if not str(rec.get("route", "")).strip():
        return "no route"
    track = str(rec.get("track", "")).upper()
    if len(track) > 1 and track.startswith("T"):
        return ""                                                   # Tango route: not judged by direction
    def region(code):
        return "EU" if code.startswith(EU_PREFIX) else "NA" if code.startswith(NA_PREFIX) else ""
    d, a = region(dep), region(arr)
    if d and a:
        if d == a:
            return "%s to %s does not cross the Atlantic" % (dep, arr)
        east = bool(rec.get("direction"))
        if d == "EU" and east:
            return "%s to %s should run westbound but the route runs eastbound" % (dep, arr)
        if d == "NA" and not east:
            return "%s to %s should run eastbound but the route runs westbound" % (dep, arr)
    return ""


def _hhmm_to_min(t):
    return int(t[:2]) * 60 + int(t[2:])


def shift_entry_eta(etas, new_entry, n_fixes):
    """Move the oceanic entry time to new_entry (HHMM) and shift every other fix time by the same amount.
    Times run in order along the flight, so the entry is the earliest of them (whichever way round the list is stored).
    A flight with no times yet gets the entry time on its first fix and nothing else."""
    parts = etas.split()
    valid = [i for i, t in enumerate(parts) if re.fullmatch(r"\d{4}", t)]
    if not valid:
        return " ".join([new_entry] + ["--"] * max(n_fixes - 1, 0))
    # unwrap midnight so the times form one run, then find the earliest
    mins, prev, day = {}, None, 0
    for i in valid:
        m = _hhmm_to_min(parts[i])
        if prev is not None and m + day * 1440 < prev - 720:
            day += 1
        elif prev is not None and m + day * 1440 > prev + 720:
            day -= 1
        mins[i] = m + day * 1440
        prev = mins[i]
    delta = _hhmm_to_min(new_entry) - (min(mins.values()) % 1440)
    if delta > 720:
        delta -= 1440
    elif delta < -720:
        delta += 1440
    out = list(parts)
    for i in valid:
        t = (mins[i] + delta) % 1440
        out[i] = "%02d%02d" % (t // 60, t % 60)
    return " ".join(out)


def validate_edit(body):
    """Check an edit from the web. Returns (changes, error)."""
    changes = {}
    if "level" in body:
        lv = to_int(body["level"], -1)
        if not 1 <= lv <= 999:
            return None, "level must be 1-999 (e.g. 350)"
        changes["assignedLevel"] = lv
    if "mach" in body:
        m = to_int(str(body["mach"]).lstrip("Mm.").lstrip("0") or "0", -1)
        if not 1 <= m <= 299:
            return None, "mach must be e.g. 84 for M0.84"
        changes["assignedMach"] = m
    if "track" in body:
        t = str(body["track"]).strip().upper()
        if not re.fullmatch(r"[A-Z]{1,3}", t):
            return None, "track must be 1-3 letters (or RR)"
        changes["track"] = t
    if "route" in body:
        bad = route_problem(body["route"])
        if bad:
            return None, bad
        changes["route"] = " ".join(str(body["route"]).upper().split())
    if "entryEta" in body:
        e = re.sub(r"\D", "", str(body["entryEta"]))
        if len(e) != 4 or int(e[:2]) > 23 or int(e[2:]) > 59:
            return None, "entry time must be four digits, 0000-2359 (e.g. 1530)"
        changes["entryEta"] = e
    if "selcal" in body:
        sc = re.sub(r"[-\s]", "", str(body["selcal"]).upper())
        if sc and not SELCAL_OK.fullmatch(sc):
            return None, "SELCAL must be exactly 4 letters or numbers, like ABCD or AB12"
        changes["selcal"] = sc
    if "scratch" in body:
        sp = " ".join(str(body["scratch"]).upper().split())
        if not SCRATCH_OK.fullmatch(sp):
            return None, "the note can be up to %d letters, numbers, spaces and / . , + - *" % SCRATCH_MAX
        changes["scratch"] = sp
    if not changes:
        return None, "nothing to change"
    return changes, None


# ----------------------------------------------------------------------------- http
MIME = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json",
        ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".ico": "image/x-icon",
        ".webmanifest": "application/manifest+json", ".woff": "font/woff", ".ttf": "font/ttf", ".woff2": "font/woff2", ".txt": "text/plain", ".xml": "application/xml", ".map": "application/json", ".mp4": "video/mp4", ".pdf": "application/pdf", ".zip": "application/zip"}


def rcl_enrich(reqs, natrak, store, network):
    """Adds to each CPDLC clearance request what the controller needs to enter it on natTrak: the flight's plan data and whether natTrak has it."""
    out = []
    nt = natrak.by_callsign() if natrak else {}
    for r in reqs or []:
        cs = r["callsign"].upper()
        rec = (store.get(cs) if store else None) or {}
        if not rec and network:
            rec = next((f for f in network.all() if str(f.get("callsign", "")).upper() == cs), {}) or {}
        n = nt.get(cs)
        issued = None
        if n and n.get("clearance_issued"):
            try:
                issued = datetime.fromisoformat(str(n["clearance_issued"]).replace("Z", "+00:00")).timestamp()
            except ValueError:
                issued = None
        item = dict(r)
        asked = cpdlc_mod.parse_rcl_text(r.get("text", ""))          # the level and Mach the pilot asked for in the request itself
        _fx, _tm, _rt = clx_mod._entry(rec.get("route", ""), rec.get("routeEtas", ""), str((n or {}).get("fix") or "").upper())
        item.update({"ntDown": bool(natrak and getattr(natrak, "error", None)), "entryFix": _fx, "entryTime": _tm, "dest": rec.get("arrival", ""), "route": rec.get("route", ""), "etas": rec.get("routeEtas", ""),
                     "maxLevel": asked.get("max"), "level": asked["level"] or rec.get("assignedLevel"), "mach": asked["mach"] or rec.get("assignedMach"), "track": rec.get("track", ""),
                     "natTrak": ({"status": n.get("status", ""), "level": n.get("level"), "mach": n.get("mach"), "nat": n.get("nat"),
                                  "fix": n.get("fix"), "issued": issued} if n else None)})
        out.append(item)
    return out


# A route edited on the FDD is only the oceanic part of the route. The plugin puts it into the EuroScope route by replacing just the oceanic part
# (the departure, airways and arrival stay); VNAAATS_ROUTE_TO_ES=off stops the route being sent to EuroScope at all.
ROUTE_TO_ES = os.environ.get("VNAAATS_ROUTE_TO_ES", "on").lower() == "on"
TEMP_KEY_ISSUED = {}               # ip -> times a key was issued (limit: 10 an hour)
TEMP_KEY_LOCK = threading.Lock()


def contactme_telex(cpdlc, network, pos, cs):
    """Contact Me was sent from the FDD: if the pilot is online on Hoppie but not on CPDLC, also telex them to call on voice. Quiet: failures are only logged."""
    try:
        if not cpdlc or cpdlc.is_connected(cs):
            return
        st = cpdlc.station_for_sender(pos)
        if not st or cs not in (st.ping_online([cs]) or set()):
            return
        freq = ""
        if network:
            with network.lock:
                freq = next((c.get("frequency", "") for c in network.controllers if str(c.get("callsign", "")).upper() == pos.upper()), "")
        st.send_telex(cs, cpdlc_mod.contact_me_telex_text(cpdlc_mod.station_display_name(pos), freq, cpdlc_mod.controller_just_signed_on(network, pos)), by="auto (contact me)")
    except Exception as e:
        log.warning("contact me telex to %s failed: %s", cs, e)


def contactme_chat_text(network, pos, wait=False):
    """The Contact Me private message (same wording as the EuroScope plugin types), or "" when this position's frequency is not known yet."""
    try:
        freq = ""
        if network:
            with network.lock:
                freq = next((c.get("frequency", "") for c in network.controllers if str(c.get("callsign", "")).upper() == str(pos).upper()), "")
        f = "%.3f" % float(freq)
    except (TypeError, ValueError):
        return ""
    if f == "199.998":
        return ""
    return "*THIS IS AN AUTOMATED MESSAGE* - Please contact %s on %s ** CALLSIGN ONLY **%s" % (
        cpdlc_mod.station_display_name(pos) or pos, f, " - Please wait 1-2 minutes before calling" if wait else "")


def has_left_oca(rec, pos):
    """True when this flight is more than 100 nm past the far edge of the oceanic area: it is no longer shown. Tango routes (Shanwick to Iceland)
    and flights whose direction or position is unknown are never dropped."""
    if not pos or tango_match(str(rec.get("route", "")).split()) or str(rec.get("track", "")).upper().startswith("T"):
        return False
    return cpdlc_mod.left_oca_area(pos[0], pos[1], rec.get("direction"))


def make_handler(cache, store, api_key, web_dir=None, network=None, natrak=None, auth=None, cpdlc=None, queue=None, rcl=None, members=None, issuer_secret="", roster=None, logs=None, closer=None, contactall=None):
    logs = logs if logs is not None else adminlog_mod.LogHub()
    queue = queue if queue is not None else commands_mod.CommandQueue()
    auth = auth or Auth({})
    pending_ho = handoff_mod.PendingHandoffs()          # handoffs started and not answered yet (the display stops prompting for them)

    def with_cpdlc(rec):
        """Add "cpdlc": true/false (connected to our CPDLC station) to a flight record."""
        rec = dict(rec)
        by = str(rec.get("trackedBy", "")).upper()
        if by and by != "NATTRAK" and network and hasattr(network, "atc_online") and network.atc_online(by) is False:
            rec["trackedBy"], rec["trackedById"] = "", ""                    # that controller has logged off: nobody is tracking it now
        if str(rec.get("track", "")).upper() in ("", "RR"):                 # a flight on a Tango route is grouped under it
            tg = tango_match(str(rec.get("route", "")).split())
            if tg:
                rec["track"] = tg[0]
        rec["cpdlc"] = bool(cpdlc and cpdlc.is_connected(rec.get("callsign", "")))
        rec["cpdlcRelease"] = bool(cpdlc and cpdlc.released(rec.get("callsign", "")))   # tell the plugin to release the tag (after UNICOM)
        rl = cpdlc.level_request(rec.get("callsign", "")) if cpdlc else 0                  # an unanswered CPDLC level request: yellow on the radar tag
        if rl and str(rec.get("assignedLevel") or "").strip() in (str(rl), "FL%d" % rl):    # already cleared to that level
            rl = 0
        rec["reqLevel"] = rl
        rm = cpdlc.speed_request(rec.get("callsign", "")) if cpdlc else 0                  # an unanswered CPDLC Mach request: shown (flashing) beside the speed on the radar tag
        if rm and to_int(rec.get("assignedMach"), 0) == rm:                                 # already assigned that Mach
            rm = 0
        rec["reqMach"] = rm
        sent = rec.pop("ntSent", None)
        rec["ntSentInfo"] = sent
        rec["ntSent"] = bool(sent) and not nt_stops_reminder(rec, natrak)
        rec["offline"] = network.is_offline(rec.get("callsign", "")) if network else None
        rec["comm"] = network.comm_for(rec.get("callsign", "")) if network and hasattr(network, "comm_for") else None
        pilot = network.lookup_pilot(rec.get("callsign", "")) if network and hasattr(network, "lookup_pilot") else None
        planned = voice_mode_from_remarks(((pilot or {}).get("flight_plan") or {}).get("remarks"))
        mine = store.comm_get(rec.get("callsign", ""))
        rec["voiceMode"] = ("" if mine == "voice" else mine) if mine is not None else planned          # "text" / "receive" / "" (voice)
        rec["voiceModePlan"] = planned                                                                  # what the flight plan says
        rec["voiceModeSet"] = mine is not None                                                          # a controller changed it
        rec["distNm"] = route_distance_nm(rec.get("route", ""), network.position(rec.get("callsign", "")) if network else None, cache.fixes)
        rec["handoffHeld"] = cpdlc.held_for(rec.get("callsign", "")) if cpdlc else None        # CPDLC contact message waiting for the receiving controller to accept the handoff
        rec["handoffTo"] = pending_ho.target(rec.get("callsign", ""))                          # handed to this controller, not accepted yet: no more handoff prompts
        rec["handoff"] = None                                                # the next boundary, how far, and who is online to take it
        try:
            hp = network.position(rec.get("callsign", "")) if network else None
            if hp and network:
                pts = []
                for tok in str(rec.get("route", "")).split():
                    ll = token_to_latlon(tok, cache.fixes)
                    if ll:
                        pts.append((tok, ll[0], ll[1]))
                with network.lock:
                    ctrls = list(network.controllers)
                rec["handoff"] = handoff_mod.hint(pts, hp, ctrls)
        except Exception:
            log.exception("handoff hint failed for %s", rec.get("callsign"))
        voice = is_conc(rec.get("type", "")) or store.voice_on(rec.get("callsign", ""))
        rec["voiceReports"] = voice                                        # position reports by voice: always for Concorde, otherwise when a controller switched it on
        if voice:
            rec["posReports"] = store.pos_get(rec.get("callsign", ""))
            _n = datetime.now(timezone.utc)
            skip = store.voice_start_get(rec.get("callsign", ""))
            if skip is None and by and pilot:                              # first time a controller tracks it: fixes it already passed need no reports
                skip = first_fix_ahead(rec.get("route", ""), pilot, cache.fixes)
                store.voice_start_set(rec.get("callsign", ""), skip)
            rec["voiceFrom"] = skip or 0                                   # the FDD leaves the earlier fixes out of its overdue check
            rec["voicePos"] = voice_positions(rec.get("route", ""), rec.get("routeEtas", ""), rec["posReports"], cache.fixes, _n.hour * 3600 + _n.minute * 60 + _n.second, rec.get("mach", 0), skip or 0)   # the plugin draws the tag from this
            _last = (rec["voicePos"] or {}).get("last") or {}
            rec["voiceNext"] = _last.get("idx", 0)                         # route fixes before this index are behind the aircraft (no report expected)
            rec["voiceNextFix"] = _last.get("next", "")
            try:                                                           # the map in the position report window
                _pts = []
                for _t in str(rec.get("route", "")).split():
                    _ll = token_to_latlon(_t, cache.fixes)
                    if _ll:
                        _pts.append([_t.upper(), _ll[0], _ll[1]])
                rec["voiceMap"] = {"route": _pts, "report": ({"pos": _last["fix"], "lat": _last["rptLat"], "lon": _last["rptLon"], "act": _last["act"]} if _last else None),
                                   "now": ([_last["lat"], _last["lon"]] if _last else None), "next": _last.get("next", "")}
            except Exception:
                log.exception("voice map failed for %s", rec.get("callsign"))
        return rec
    secure_cookie = auth.public_url.startswith("https://")
    shared_key_ok = os.environ.get("VNAAATS_SHARED_KEY", "on").lower() != "off"
    es_pick = {}                      # controller callsign -> {"callsign", "seq", "ts"}: the aircraft last clicked in that EuroScope
    es_pick_lock = threading.Lock()
    tracked_now = {}                  # controller callsign -> {"list": [callsigns], "ts"}: what that EuroScope was tracking last time it told us
    RETRACK_WINDOW = 300              # seconds: after a crash the controller gets the aircraft back if they return within this time
    conflicts_now = {}                # controller callsign -> {"pairs": [dict], "ts"}: the conflict alerts that EuroScope reported for aircraft that controller tracks
    conflict_acks = {}                # controller callsign -> {"A-B": tier acknowledged on the FDD ("W" or "C")}
    conflict_ack_gone = {}            # controller callsign -> {"A-B": when its alert was last missing from a report}: an acknowledgement survives a short gap
    plugin_seen = {}                  # controller callsign -> last time its plugin asked for commands (so we know it is alive)

    def key_problem(code):
        """"" when the plugin key is good, else why not: "unknown", "expired" or "revoked"."""
        code = code or ""
        if api_key and shared_key_ok and hmac.compare_digest(code.encode(), api_key.encode()):
            return ""
        if members:
            cid, why = members.check_key(code)
            return "" if cid else why
        return "unknown"

    usettings = usersettings_mod.UserSettings(store)
    radio_rx = radio_rx_mod.RadioRx()                  # who is talking on a vatSys controller's frequencies (reported by the vatSys bridge)
    chat = pilotchat_mod.PilotChat(store)               # what pilots send to a controller's vatSys, and what we send them, per callsign
    chat_hits = {}                                      # plugin position -> times of its recent /PluginChatIn calls (a limit, not a promise)
    rx_hits = {}                                        # plugin position -> times of its recent /PluginRx calls
    usage = usage_mod.Usage(store)
    relief_jobs = {}                                    # 'RELIEF <pos> (<name>)' -> {token, pending, failed, ts}: the relieved controller's CPDLC station closes when every aircraft has been taken
    relief_lock = threading.Lock()
    usage_hits = {}                                     # ip -> times of recent number lookups by CID
    year_hours = usage_mod.YearHours(os.environ.get("VNAAATS_HISTORY_URL", "https://api.vatsim.net/v2/members/{cid}/atc"),
                                     gander_url=os.environ.get("VNAAATS_GANDER_HOURS_URL", "https://ganderoceanic.ca/api/vnaaats/hours/{cid}"))     # public page of the Gander website; "off" = VATSIM's history only
    if auth:
        auth.on_usage = usage.add_time
    plugin_files = pluginfiles_mod.PluginFiles(os.environ.get("VNAAATS_REPO", "garythms/vatsim-NAAATS-v2"))

    def issuer_ok(handler):
        sec = handler.headers.get("X-Issuer-Secret", "")
        return bool(issuer_secret) and len(issuer_secret) >= 24 and hmac.compare_digest(sec.encode(), issuer_secret.encode())

    class Handler(BaseHTTPRequestHandler):
        def handle_one_request(self):
            t0 = time.time()
            super().handle_one_request()
            d = time.time() - t0
            if d > 0.5 and getattr(self, "command", None):                 # slow requests are logged (path only, never the query with the key)
                log.warning("slow request %.2fs %s %s", d, self.command, (self.path or "").split("?")[0][:80])

        server_version = "vnaaats-server"

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), re.sub(r"(?i)\b(code|key|logon|token|password)=[^&\s\"']*", r"\1=***", fmt % args))   # keys never go to the journal

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")      # the flight data display runs in a browser
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.end_headers()

        def _client_ip(self):
            fwd = self.headers.get("X-Forwarded-For", "")
            return fwd.split(",")[-1].strip() if fwd else self.client_address[0]

        def _token(self):
            c = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return c[SESSION_COOKIE].value if SESSION_COOKIE in c else ""

        def _session(self):
            auth.touch(self._token())
            return auth.get(self._token())

        def _set_cookie(self, token, max_age=SESSION_SECONDS):
            return "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (SESSION_COOKIE, token, max_age, "; Secure" if secure_cookie else "")

        def _send_cookie(self, code, body, token, max_age=SESSION_SECONDS):
            data = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Set-Cookie", self._set_cookie(token, max_age))
            self.end_headers()
            self.wfile.write(data)

        def _send_cookie_named(self, code, body, cookie_header):
            data = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Set-Cookie", cookie_header)
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, where, token=None, extra_cookie=None):
            self.send_response(302)
            self.send_header("Location", where)
            self.send_header("Cache-Control", "no-store")
            if token:
                self.send_header("Set-Cookie", self._set_cookie(token))
            if extra_cookie:
                self.send_header("Set-Cookie", extra_cookie)
            self.end_headers()

        def _pending_token(self):
            c = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return c[CONNECT_COOKIE].value if CONNECT_COOKIE in c else ""

        def _pending_cookie(self, value, max_age=CONNECT_PENDING_SECONDS):
            return "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d%s" % (CONNECT_COOKIE, value, max_age, "; Secure" if secure_cookie else "")

        def _live_sign_in(self, cid, how):
            """Open the display for this CID on the position they are controlling on VATSIM right now, or say they are still waiting.
            Shared by the key sign-in and the VATSIM sign-in, so both follow the same rule: no live position, no display."""
            calls = network.live_positions(cid)             # live lookup first (seconds), the data feed (up to a minute old) as the fallback
            pos = auth.position_for(calls) if calls else None
            if not pos:
                calls = network.controller_positions(cid)
            if calls is None:
                return self._send(503, {"error": "the VATSIM connection list cannot be read right now - trying again"})
            pos = auth.position_for(calls)
            if not pos:
                return self._send(202, {"waiting": True, "cid": cid})
            info = members.info(cid)
            token = auth.create_session(cid, info.get("name") or cid, "key", key_expires=info.get("expires", 0))
            auth.set_position(token, pos)
            log.info("%s sign-in: CID %s as %s", how, cid, pos)
            return self._send_cookie(200, self._status(auth.get(token)), token)

        def _read_ok(self, q):
            """Flight data is only for signed-in controllers (data protection). Open only on a server where nobody can sign in at all.
            The plugin may also read it with its key."""
            if not (auth.enabled or (members and members.any())):
                return True
            sess = self._session()
            if sess and sess["position"] and sess["position"] != "OBSERVER":
                return True
            code = q.get("code", "")
            return bool(code) and key_problem(code) == ""

        def _status(self, session):
            return {"editing": auth.enabled or bool(members and members.any()), "password": bool(auth.password) or bool(members and members.any()), "vatsim": auth.connect_enabled,
                    "loggedIn": bool(session), "name": session["name"] if session else "", "cid": session["cid"] if session else "",
                    "keyExpires": int(session.get("keyExpires", 0)) if session else 0,
                    "connectPending": bool(not session and auth.get_pending(self._pending_token())),
                    "position": session["position"] if session else "", "positions": [x for x in auth.positions if x != "OBSERVER"],
                    "preview": preview_ok(session), "dev": bool(session and session.get("dev"))}

        # ---- instructor sessions (coach.py): an instructor watches a student's FDD and points at things on it ----
        def _coach_instructor(self):
            return coach_mod.hub.who(self.headers.get("X-Coach-Token", ""))

        def _coach_student(self):
            sess = self._session()
            return sess if sess and sess.get("cid") and sess.get("position") != "ADMIN" else None

        def _coach_post(self, p, body):
            hub = coach_mod.hub
            if not coach_mod.password():
                return self._send(404, {"error": "not switched on"})
            ip = self._client_ip()
            if p == "/coach/login":
                if auth.throttled(ip):
                    return self._send(429, {"error": "too many wrong tries - wait 5 minutes"})
                if not coach_mod.password_ok(body.get("passphrase", "")):
                    auth.record_failure(ip)
                    return self._send(401, {"error": "wrong password"})
                name = str(body.get("name", "")).strip()[:60]
                if not name:
                    return self._send(400, {"error": "enter your own name or CID, so the student can see who is watching"})
                tok, exp = hub.sign_in(name)
                log.info("Instructor %s signed in to instructor sessions from %s", name, ip)
                return self._send(200, {"token": tok, "name": name, "expires": int(exp)})
            if p == "/coach/join":                          # student
                st = self._coach_student()
                if not st:
                    return self._send(401, {"error": "sign in to the FDD first"})
                if auth.throttled(ip):
                    return self._send(429, {"error": "too many wrong codes - wait 5 minutes"})
                d, why = hub.join(body.get("code", ""), st["cid"], st["name"], st["position"])
                if not d:
                    auth.record_failure(ip)
                    return self._send(404, {"error": why})
                log.info("Student %s (%s) joined instructor session of %s", st["cid"], st["position"], d["instructor"])
                return self._send(200, {"id": d["id"], "instructor": d["instructor"], "expires": d["expires"]})
            if p in ("/coach/push", "/coach/leave"):        # student
                st = self._coach_student()
                if not st:
                    return self._send(401, {"error": "sign in to the FDD first"})
                sid = str(body.get("id", ""))
                if p == "/coach/leave":
                    if hub.leave(sid, st["cid"]):
                        log.info("Student %s stopped sharing with their instructor", st["cid"])
                    return self._send(200, {"ok": True})
                out, why = hub.push(sid, st["cid"], body.get("events", []))
                return self._send(200 if out else 403, out if out else {"error": why})
            who = self._coach_instructor()                  # everything below is instructor only
            if not who:
                return self._send(401, {"error": "sign in again"})
            if p == "/coach/start":
                d = hub.start(who)
                if not d:
                    return self._send(429, {"error": "too many sessions are running - end one first"})
                log.info("Instructor %s started session %s", who, d["id"])
                return self._send(200, d)
            if p == "/coach/end":
                ok = hub.end(str(body.get("id", "")), "instructor")
                if ok:
                    log.info("Instructor %s ended session %s", who, str(body.get("id", ""))[:12])
                return self._send(200, {"ok": ok})
            if p == "/coach/send":
                return self._send(200, {"ok": hub.send(str(body.get("id", "")), body.get("cmd"))})
            return self._send(404, {"error": "not found"})

        def _coach_get(self, p, q):
            hub = coach_mod.hub
            if p == "/coach/status":
                return self._send(200, {"enabled": bool(coach_mod.password())})
            if not coach_mod.password():
                return self._send(404, {"error": "not switched on"})
            wait = to_int(q.get("wait"), 0)
            if p == "/coach/cmds":                           # student: what the instructor has sent
                st = self._coach_student()
                if not st:
                    return self._send(401, {"error": "sign in to the FDD first"})
                out = hub.poll_cmds(q.get("id", ""), st["cid"], to_int(q.get("since"), 0), wait, (q["w"] == "1") if "w" in q else None)
                return self._send(200 if out else 404, out if out else {"error": "no such session"})
            who = self._coach_instructor()
            if not who:
                return self._send(401, {"error": "sign in again"})
            if p == "/coach/list":
                return self._send(200, {"sessions": hub.listing()})
            if p == "/coach/watch":
                out = hub.watch(q.get("id", ""), to_int(q.get("since"), 0), wait, q.get("k"))
                return self._send(200 if out else 404, out if out else {"error": "no such session"})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            p = urlparse(self.path).path.rstrip("/") or "/"
            q_post = {k: v[0] for k, v in parse_qs(urlparse(self.path).query, keep_blank_values=True).items()}
            try:
                if "application/json" not in self.headers.get("Content-Type", ""):
                    return self._send(415, {"error": "send JSON"})          # also blocks cross-site form posts
                n = int(self.headers.get("Content-Length", "0") or 0)
                if n > (3_000_000 if p == "/coach/push" else 20000):      # only the instructor-session screen upload is large
                    return self._send(413, {"error": "too large"})
                try:
                    body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._send(400, {"error": "bad JSON"})
                if p.startswith("/coach/"):
                    return self._coach_post(p, body)
                if p == "/admin/fdd/session":                  # the admin view: the log-viewer token opens a read-only display, no VATSIM connection needed
                    if not logs.token_ok(self.headers.get("X-Admin-Token", ""), self._client_ip()):
                        return self._send(403, {"error": "not allowed"})
                    tok = auth.create_session("ADMIN", "Admin (view only)", "admin")
                    auth.set_position(tok, "ADMIN")
                    log.info("Admin view opened from %s", self._client_ip())
                    return self._send_cookie(200, self._status(auth.get(tok)), tok)
                _s0 = self._session()
                if _s0 and _s0.get("via") == "admin" and p != "/auth/logout":
                    return self._send(403, {"error": "the admin view is read-only"})
                if p in ("/dev/unlock", "/dev/lock"):          # development mode: switched on for this sign-in with the admin password (same one as the log viewer)
                    if not _s0 or not _s0.get("cid"):
                        return self._send(401, {"error": "sign in and choose a position first"})
                    if p == "/dev/unlock" and not logs.token_ok(str(body.get("password", "")), self._client_ip()):
                        return self._send(403, {"error": "wrong password"})
                    auth.set_dev(self._token(), p == "/dev/unlock")
                    log.info("Development mode %s for %s from %s", "ON" if p == "/dev/unlock" else "OFF", _s0.get("cid"), self._client_ip())
                    return self._send(200, self._status(auth.get(self._token())))
                if p == "/PluginLog":                          # the plugin sends a copy of its log (batched)
                    bad = key_problem(q_post.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    lines = body.get("lines")
                    if not isinstance(lines, list):
                        return self._send(400, {"error": "lines must be a list"})
                    return self._send(200, logs.add(q_post.get("me", ""), q_post.get("v", ""), [x for x in lines if isinstance(x, str)],
                                                    ip=self._client_ip(), prev=bool(body.get("prev"))))
                if p == "/admin/log/detail":
                    if not logs.token_ok(self.headers.get("X-Admin-Token", ""), self._client_ip()):
                        return self._send(403, {"error": "not allowed"})
                    return self._send(200, logs.set_detail(body.get("me", ""), bool(body.get("on"))))
                if p.startswith("/admin/member/"):               # called by the Gander Oceanic website, not by browsers
                    if not issuer_ok(self):
                        return self._send(403, {"error": "not allowed"})
                    if not members:
                        return self._send(404, {"error": "member keys are not switched on"})
                    what = p[len("/admin/member/"):]
                    try:
                        if what == "issue":
                            if roster and roster.eligible(body.get("cid", "")) is False:
                                return self._send(403, {"error": "this CID is not certified on the roster"})
                            out = members.issue(body.get("cid", ""), body.get("name", ""))
                            log.info("Issued a personal key for CID %s", out["cid"])
                            return self._send(200, out)
                        if what == "info":
                            return self._send(200, members.info(body.get("cid", "")))
                        if what == "revoke":
                            return self._send(200, {"revoked": members.revoke(body.get("cid", ""))})
                        if what == "sync":
                            cids = body.get("cids", [])
                            if not isinstance(cids, list) or not cids:
                                return self._send(400, {"error": "send the list of certified CIDs (not empty)"})
                            gone = members.sync(cids)
                            log.info("Roster sync revoked %d member key(s)", len(gone))
                            return self._send(200, {"revoked": gone})
                        if what == "list":
                            return self._send(200, members.listing())
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    return self._send(404, {"error": "unknown"})
                if p in ("/auth/key-login", "/auth/connect-login", "/auth/password", "/auth/plugin-key") and browser_closed(self):
                    return self._send(403, {"error": "The display now opens in FDD for Windows only. Download it from vnaaats.com.", "appOnly": True})
                if p == "/auth/key-login":                     # sign in with your key, once you are connected to VATSIM on an oceanic position
                    if not members or not network:
                        return self._send(404, {"error": "key sign-in is not set up"})
                    ip = self._client_ip()
                    if auth.throttled(ip):
                        return self._send(429, {"error": "too many wrong tries - wait 5 minutes"})
                    cid, why = members.check_key(str(body.get("key", "")).strip())
                    if not cid:
                        auth.record_failure(ip)
                        if why == "expired":
                            return self._send(401, {"error": "your API key has expired and access is restricted. Request a new one at vnaaats.com/get-key"})
                        return self._send(401, {"error": "that key is not valid (" + why + "). Check the key in Settings > App setup, or get a new one at vnaaats.com/get-key"})
                    return self._live_sign_in(cid, "Key")
                if p == "/auth/connect-login":                 # after "Sign in with VATSIM": open the display once they are on a position (polled like the key sign-in)
                    if not members or not network or not auth.connect_enabled:
                        return self._send(404, {"error": "VATSIM sign-in is not set up"})
                    ptok = self._pending_token()
                    pend = auth.get_pending(ptok)
                    if not pend:
                        return self._send(401, {"error": "sign in with VATSIM first"})
                    mine = members.info(pend["cid"])
                    if not mine.get("exists") or mine.get("revoked") or mine.get("expired") or members.is_blocked(pend["cid"]):
                        return self._send_cookie_named(401, {"error": "your sign-in has run out. Sign in with VATSIM again"}, self._pending_cookie("", 0))
                    return self._live_sign_in(pend["cid"], "VATSIM")
                if p == "/auth/plugin-key":                    # FDD for Windows only: after VATSIM sign-in the app asks for the plugin's personal key and saves it into vnaaats.cfg itself, so nobody sees or pastes it
                    if not members or not auth.connect_enabled:
                        return self._send(404, {"error": "VATSIM sign-in is not set up"})
                    pend = auth.get_pending(self._pending_token())
                    if not pend:
                        return self._send(401, {"error": "sign in with VATSIM first"})
                    cid = pend["cid"]
                    if members.is_blocked(cid):
                        return self._send(403, {"error": "this CID is blocked - contact info@vnaaats.com"})
                    if not qualifies(cid, pend.get("rating", -1), members):          # checked again each time
                        return self._send(403, {"error": "this VATSIM account does not hold an oceanic rating"})
                    mine = members.info(cid)
                    if mine.get("exists") and mine.get("revoked"):
                        return self._send(403, {"error": "access was withdrawn - contact info@vnaaats.com"})
                    ip = self._client_ip()
                    now_t = time.time()
                    with TEMP_KEY_LOCK:
                        recent = [t for t in TEMP_KEY_ISSUED.get(ip, []) if now_t - t < 3600]
                        TEMP_KEY_ISSUED[ip] = recent
                        if len(recent) >= 10:
                            return self._send(429, {"error": "too many requests from this address - try again in an hour"})
                        TEMP_KEY_ISSUED[ip].append(now_t)
                    days = (mine["expires"] - now_t) / 86400.0 if members.has_pass(cid) else 90        # a student pass keeps its own end time
                    out = members.issue(cid, (pend.get("name") or cid)[:60], days=days, manual=True, ip=ip)
                    log.info("Plugin access made for CID %s on VATSIM sign-in", cid)
                    return self._send(200, {"key": out["key"], "expires": out["expires"]})
                if p == "/auth/connect-forget":                # "use a different account": forget the VATSIM sign-in on this browser
                    return self._send_cookie_named(200, self._status(None), self._pending_cookie("", 0))
                if p == "/auth/get-key-connect":               # the key page, step 1: check the form, then send them to VATSIM to prove their CID
                    if not members or not auth.connect_enabled:
                        return self._send(404, {"error": "VATSIM sign-in is not set up"})
                    email = str(body.get("email", "")).strip()[:120]
                    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                        return self._send(400, {"error": "enter your email address (we keep it, with your CID and IP address, in case your key is misused)"})
                    if body.get("agree") is not True:
                        return self._send(400, {"error": "tick the box to confirm you are a certified oceanic controller"})
                    return self._send(200, {"url": auth.authorize_url({"purpose": "key", "email": email})})
                if p == "/auth/claim-key":                     # the key page, step 2: collect the key that was issued after VATSIM sign-in (works once)
                    got = auth.take_claim(str(body.get("claim", "")))
                    return self._send(200, got) if got else self._send(404, {"error": "this link has expired or was already used. Start again from vnaaats.com/get-key"})
                if p == "/auth/tablet-link":                   # FDD for Windows: a link for a tablet or second screen, opened once within 5 minutes
                    tok = self._token()
                    code = auth.make_tablet_code(tok)
                    if not code:
                        return self._send(401, {"error": "sign in first"})
                    base = auth.public_url or (("https" if secure_cookie else "http") + "://" + (self.headers.get("Host") or "vnaaats.com"))
                    s_ = auth.get(tok) or {}
                    log.info("Tablet link made for CID %s", s_.get("cid", "?"))
                    return self._send(200, {"url": base + "/t/" + code, "seconds": TABLET_CODE_SECONDS})
                if p == "/auth/password":
                    ip = self._client_ip()
                    if not auth.password and not (members and members.any()):
                        return self._send(404, {"error": "password login is not set up"})
                    if auth.throttled(ip):
                        return self._send(429, {"error": "too many wrong passwords - wait 5 minutes"})
                    name = str(body.get("name", "")).strip()[:40]
                    if not name:
                        return self._send(400, {"error": "enter your name or CID"})
                    who = members.check_login(name, str(body.get("password", ""))) if members else None
                    if who:
                        token = auth.create_session(who["cid"], who["name"], "member")
                        return self._send_cookie(200, self._status(auth.get(token)), token)
                    if not auth.password or not auth.check_password(str(body.get("password", ""))):
                        auth.record_failure(ip)
                        return self._send(401, {"error": "wrong password"})
                    token = auth.create_session(re.sub(r"\D", "", name)[:8], name, "password")
                    return self._send_cookie(200, self._status(auth.get(token)), token)
                if p in ("/auth/get-key", "/auth/temp-key"):    # anyone can get a 90-day key; signing in needs a live VATSIM connection on a position (see /auth/key-login)
                    if not members:
                        return self._send(404, {"error": "not switched on"})
                    if auth.connect_enabled:                    # VATSIM can prove who someone is, so a typed-in CID (which anyone could copy from the roster) is no longer accepted
                        return self._send(410, {"error": "use Verify with VATSIM to get your key"})
                    ip = self._client_ip()
                    cid = re.sub(r"\D", "", str(body.get("cid", "")))
                    if not 6 <= len(cid) <= 9:
                        return self._send(400, {"error": "enter your VATSIM CID (numbers only)"})
                    email = str(body.get("email", "")).strip()[:120]
                    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                        return self._send(400, {"error": "enter your email address (we keep it, with your CID and IP address, in case your key is misused)"})
                    if body.get("agree") is not True:
                        return self._send(400, {"error": "tick the box to confirm you are a certified oceanic controller"})
                    if members.is_blocked(cid):
                        return self._send(403, {"error": "this CID is blocked - contact info@vnaaats.com"})
                    if roster is not None:                      # no rating to read here: only people on the Gander Oceanic roster (certified or student); others verify with VATSIM
                        listed = roster.listed(cid)
                        if listed is None:
                            return self._send(503, {"error": "the roster cannot be read right now - try again in a few minutes"})
                        if not listed:
                            return self._send(403, {"error": "this CID is not on the Gander Oceanic roster. If you hold a C1, C3, I1, I3, SUP or ADM rating, use Verify with VATSIM instead."})
                    now_t = time.time()
                    with TEMP_KEY_LOCK:                         # at most 10 keys an hour from one address
                        recent = [t for t in TEMP_KEY_ISSUED.get(ip, []) if now_t - t < 3600]
                        TEMP_KEY_ISSUED[ip] = recent
                        if len(recent) >= 10:
                            return self._send(429, {"error": "too many keys requested from this address - try again in an hour"})
                    mine = members.info(cid)
                    if mine.get("exists") and not mine.get("revoked") and not mine.get("expired"):
                        # a live key is only replaced by someone who is connected to VATSIM as that CID, so nobody can knock out another person's key
                        on = network.cid_online(cid) if network else None
                        if on is None:
                            return self._send(503, {"error": "this CID already has a key and the VATSIM connection list cannot be read right now - try again in a few minutes"})
                        if not on:
                            return self._send(409, {"error": "this CID already has a key. If you have lost it, connect to VATSIM with your own CID (observer is fine), wait a minute, and ask again."})
                    if sum(1 for m in members.listing() if m["manual"] and not m["revoked"] and not m["expired"]) >= 1000 and not mine.get("exists"):
                        return self._send(429, {"error": "the temporary keys are used up - contact info@vnaaats.com"})
                    out = members.issue(cid, str(body.get("name", "")).strip()[:60] or cid, days=90, manual=True, email=email, ip=ip)
                    with TEMP_KEY_LOCK:
                        TEMP_KEY_ISSUED.setdefault(ip, []).append(now_t)
                    log.info("Key issued for CID %s (%s) from %s", cid, email, ip)
                    return self._send(200, {"key": out["key"], "password": out["password"], "expires": out["expires"], "cid": out["cid"]})
                if p == "/auth/trainee-key":                   # a trusted instructor gives a student 2 hours of access (the student then signs in with VATSIM). Off unless VNAAATS_INSTRUCTOR_PASSWORD is set (10+ characters).
                    inst_pass = os.environ.get("VNAAATS_INSTRUCTOR_PASSWORD", "")
                    if len(inst_pass) < 10 or not members:
                        return self._send(404, {"error": "not switched on"})
                    ip = self._client_ip()
                    if auth.throttled(ip):
                        return self._send(429, {"error": "too many wrong tries - wait 5 minutes"})
                    if not hmac.compare_digest(str(body.get("passphrase", "")).encode(), inst_pass.encode()):
                        auth.record_failure(ip)
                        return self._send(401, {"error": "wrong password"})
                    instructor = str(body.get("instructor", "")).strip()[:60]
                    if not instructor:
                        return self._send(400, {"error": "enter your own name or CID, so we know who gave the access"})
                    cid = re.sub(r"\D", "", str(body.get("cid", "")))
                    if not 6 <= len(cid) <= 9:
                        return self._send(400, {"error": "enter the student's VATSIM CID (numbers only)"})
                    if members.is_blocked(cid):
                        return self._send(403, {"error": "this CID is blocked"})
                    cur = members.info(cid)
                    if cur.get("exists") and not cur.get("revoked") and cur.get("expires", 0) > time.time() + TRAINEE_KEY_HOURS * 3600 + 60:
                        return self._send(200, {"cid": cid, "already": True, "hours": TRAINEE_KEY_HOURS})       # already has longer access: nothing to do, and it is not replaced
                    out = members.issue(cid, str(body.get("name", "")).strip()[:60] or cid, days=TRAINEE_KEY_HOURS / 24.0, manual=True)
                    log.info("Student access (%d hours) given to CID %s by %s from %s", TRAINEE_KEY_HOURS, cid, instructor, ip)
                    return self._send(200, {"cid": out["cid"], "expires": out["expires"], "hours": TRAINEE_KEY_HOURS})
                if p == "/auth/logout":
                    if cpdlc:
                        cpdlc.stop(self._token())
                    auth.logout(self._token())
                    return self._send_cookie(200, self._status(None), "", 0)
                if p == "/auth/position":
                    if str(body.get("position", "")).strip().upper() == "ADMIN":
                        return self._send(400, {"error": "not a position"})
                    if str(body.get("position", "")).strip().upper() == "OBSERVER":
                        return self._send(400, {"error": "view-only mode has been removed: choose a controlling position"})
                    if not self._session() or not auth.set_position(self._token(), str(body.get("position", ""))):
                        return self._send(400, {"error": "log in first and give a position like CZQO_CTR"})
                    if cpdlc:
                        cpdlc.stop(self._token())                  # a new position means a different CPDLC station
                    return self._send(200, self._status(self._session()))
                if p in ("/cpdlc/send", "/cpdlc/seen", "/cpdlc/logon", "/cpdlc/logoff", "/cpdlc/unicom", "/cpdlc/force-logout", "/cpdlc/disconnect", "/cpdlc/rcl-dismiss", "/cpdlc/rcl-prepare", "/cpdlc/rcl-preview", "/cpdlc/rcl-send", "/cpdlc/hoppie-check", "/cpdlc/telex"):
                    if not cpdlc:
                        return self._send(404, {"error": "CPDLC is not switched on"})
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position to use CPDLC"})
                    token = self._token()
                    if p == "/cpdlc/logoff":
                        cpdlc.stop(token)
                        return self._send(200, {"ok": True})
                    if p == "/cpdlc/force-logout":
                        # two deliberate steps: the callsign typed out in full AND the confirm flag the page sets after its warnings
                        typed = str(body.get("callsign", "")).strip().upper()
                        if body.get("confirm") is not True or str(body.get("understand", "")).strip().upper() != "LOG OUT":
                            return self._send(400, {"error": "confirm the warnings first (type LOG OUT)"})
                        secs, err = cpdlc.force_logout(typed, by="%s (%s)" % (sess["position"], sess["name"]))
                        if err:
                            return self._send(400, {"error": err})
                        return self._send(200, {"ok": True, "callsign": typed, "lockedSeconds": secs})
                    if p == "/cpdlc/logon":
                        station, err = cpdlc.start(token, sess["position"], str(body.get("code", "")))
                        if err:
                            return self._send(400, {"error": err})
                        return self._send(200, {"ok": True, "station": station})
                    st = cpdlc.get(token)
                    if not st:
                        return self._send(409, {"error": "enter your Hoppie code first to sign in to CPDLC"})
                    if p == "/cpdlc/seen":
                        st.mark_seen(str(body.get("callsign", "")))
                        return self._send(200, {"ok": True})
                    if p in ("/cpdlc/hoppie-check", "/cpdlc/telex"):
                        # TELEX for an aircraft that is online on Hoppie but not logged on to CPDLC. Hoppie is asked first, every time.
                        cs = str(body.get("callsign", "")).strip().upper()
                        if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                            return self._send(400, {"error": "bad callsign"})
                        if st.is_connected(cs):
                            return self._send(200, {"online": True, "cpdlc": True})
                        online = st.ping_online([cs])
                        if p == "/cpdlc/hoppie-check":
                            return self._send(200, {"online": None if online is None else cs in online, "cpdlc": False})
                        if online is None:
                            return self._send(502, {"error": "Hoppie could not be asked, so the telex was not sent. Try again in a moment."})
                        if cs not in online:
                            return self._send(409, {"error": "%s is not online on Hoppie, so the telex was not sent." % cs})
                        try:
                            st.send_telex(cs, str(body.get("text", "")), by="%s (%s)" % (sess["position"], sess["name"]))
                        except ValueError as e:
                            return self._send(400, {"error": str(e)})
                        except RuntimeError as e:
                            return self._send(502, {"error": str(e)})
                        usage.add_telex(sess["cid"], sess["position"])
                        return self._send(200, {"ok": True})
                    if p == "/cpdlc/rcl-dismiss":
                        try:
                            ok = st.rcl_dismiss(int(body.get("id", 0)))
                        except (TypeError, ValueError):
                            return self._send(400, {"error": "bad request id"})
                        return self._send(200, {"ok": ok})
                    if p == "/cpdlc/rcl-prepare":                       # "Prepare in natTrak" was pressed: tell the pilot it is being processed (once)
                        try:
                            sent = st.rcl_standby(int(body.get("id", 0)), by="auto (prepare)")
                        except (TypeError, ValueError):
                            return self._send(400, {"error": "bad request id"})
                        return self._send(200, {"ok": True, "sent": bool(sent)})
                    if p in ("/cpdlc/rcl-preview", "/cpdlc/rcl-send"):
                        if not cpdlc_mod.RCL_SEND:
                            return self._send(403, {"error": "sending clearances from the display is not switched on yet"})
                        kind = str(body.get("kind", ""))
                        if kind not in ("clx", "processed", "refused", "custom"):
                            return self._send(400, {"error": "kind must be clx, processed, refused or custom"})
                        try:
                            req = st.rcl_get(int(body.get("id", 0)))
                        except (TypeError, ValueError):
                            req = None
                        if not req:
                            return self._send(404, {"error": "that request is no longer in the list"})
                        cs = req["callsign"].upper()
                        nt = (natrak.by_callsign() if natrak else {}).get(cs)
                        if kind not in ("refused", "custom") and natrak and not nt and not getattr(natrak, "error", None):          # a refusal or a question needs no natTrak entry
                            return self._send(409, {"error": "%s is not on natTrak yet. Enter and check it there first." % cs})
                        rec = (store.get(cs) if store else None) or {}
                        rec = dict(rec, callsign=cs)
                        if kind == "custom":
                            msgs = [""]                                  # the controller types it (for example to ask for something missing from the request)
                        elif kind == "refused":
                            msgs = [cpdlc_mod.rcl_refused_text(st.oca_name(cs))]
                        else:
                            msgs = clx_mod.build(kind, rec, nt, sess["position"])
                        if p == "/cpdlc/rcl-preview":
                            return self._send(200, {"messages": msgs, "callsign": cs, "natTrak": bool(nt), "telex": not st.is_connected(cs)})
                        given = body.get("messages")
                        if isinstance(given, list):
                            msgs = [str(m).strip() for m in given if str(m).strip()]
                        if not msgs:
                            return self._send(400, {"error": "nothing to send"})
                        by = "%s (%s)" % (sess["position"], sess["name"])
                        try:
                            if any("????" in m for m in msgs):
                                return self._send(400, {"error": "the message still has ???? in it: fill in the missing route, level, Mach or entry point first"})
                            viatelex = not st.is_connected(cs)      # e.g. the pilot asked by telex: answer the same way
                            for i, m in enumerate(msgs):
                                if viatelex:
                                    st.send_telex(cs, m, by=by)
                                else:
                                    st.send(cs, m, "WU" if i == 0 and kind not in ("refused", "custom") else "NE", None, by=by)      # the clearance itself needs WILCO; a refusal or a question needs no WILCO (the pilot answers in their own words)
                        except (ValueError, RuntimeError) as e:
                            return self._send(400, {"error": str(e)})
                        if kind != "custom":                                  # a custom message leaves the request open: the answer is still to come
                            st.rcl_mark_sent(req["id"], by, kind)
                        usage.add_telex(sess["cid"], sess["position"], len(msgs))
                        if kind not in ("refused", "custom"):
                            usage.add_clearance(sess["cid"], sess["position"])
                        return self._send(200, {"ok": True, "sent": len(msgs), "telex": viatelex})
                    if p == "/cpdlc/disconnect":
                        # log one pilot off CPDLC from this station (they stay connected on VATSIM; they can log on again)
                        try:
                            return self._send(200, st.disconnect(str(body.get("callsign", "")), by="%s (%s)" % (sess["position"], sess["name"])))
                        except ValueError as e:
                            return self._send(400, {"error": str(e)})
                    if p == "/cpdlc/unicom":
                        try:
                            return self._send(200, st.unicom(str(body.get("callsign", "")), by="%s (%s)" % (sess["position"], sess["name"])))
                        except ValueError as e:
                            return self._send(400, {"error": str(e)})
                        except RuntimeError as e:
                            return self._send(502, {"error": str(e)})
                    try:
                        mrn = body.get("mrn")
                        msg = st.send(str(body.get("callsign", "")), str(body.get("text", "")), str(body.get("ra", "WU")),
                                      int(mrn) if mrn not in (None, "") else None, by="%s (%s)" % (sess["position"], sess["name"]))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    except RuntimeError as e:
                        return self._send(502, {"error": str(e)})
                    # A climb / descent / maintain clearance moves the strip (and, through the plugin, the radar tag) to the new level
                    fl = cpdlc_mod.level_clearance(msg.get("text", ""))
                    mc = cpdlc_mod.mach_clearance(msg.get("text", ""))
                    usage.add_telex(sess["cid"], sess["position"])
                    if fl or mc:
                        usage.add_clearance(sess["cid"], sess["position"])
                    if fl or mc:
                        cs = str(msg.get("callsign") or body.get("callsign", "")).strip().upper()
                        base = None
                        if network and not store.get(cs):
                            base = next((f for f in network.all() if f.get("callsign") == cs), None)
                        changes = {}
                        if fl:
                            changes["assignedLevel"] = fl
                        if mc:
                            changes["assignedMach"] = mc
                        if store.edit(cs, changes, ("%s (%s)" % (sess["position"], sess["name"]))[:60], base):
                            msg = dict(msg, **({"levelSet": fl} if fl else {}), **({"machSet": mc} if mc else {}))
                    return self._send(200, msg)
                if p == "/settings":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if sess.get("via") not in ("member", "vatsim") or not re.fullmatch(r"\d{1,9}", str(sess.get("cid", ""))):
                        return self._send(403, {"error": "settings need your own sign-in (personal password or VATSIM Connect), not the shared password"})
                    rec, err = usettings.set(sess["cid"], body.get("settings"))
                    if err:
                        return self._send(400, {"error": err})
                    return self._send(200, rec)
                if p == "/conflictack":                        # the controller pressed Acknowledge on the FDD alarm box
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    pos = (sess["position"] or "").upper()
                    key = re.sub(r"[^A-Z0-9\-]", "", str(body.get("key", "")).upper())[:20]
                    with es_pick_lock:
                        cur = conflicts_now.get(pos)
                        for x in (cur["pairs"] if cur else []):
                            if x["key"] == key or key == "ALL":
                                conflict_acks.setdefault(pos, {})[x["key"]] = x["tier"]
                    return self._send(200, {"ok": True})
                if p == "/relief/start":                       # the confirmed relief: hand every aircraft of this position to the next controller
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    pos = sess["position"]
                    if not pos or pos == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    target = str(body.get("target", "")).strip().upper()
                    if not commands_mod.CALLSIGN_OK.fullmatch(target) or target == pos.upper():
                        return self._send(400, {"error": "choose the controller who is taking over"})
                    if network:
                        with network.lock:
                            online = {c["callsign"].upper(): c for c in network.controllers}
                        if target not in online:
                            return self._send(400, {"error": target + " is not online"})
                        freq = online[target].get("frequency", "")
                    else:
                        freq = ""
                    asked = [re.sub(r"[^A-Z0-9]", "", str(x).upper())[:8] for x in (body.get("callsigns") or [])][:100]
                    with es_pick_lock:
                        cur = tracked_now.get(pos.upper())
                    mine = set(cur["list"]) if cur and time.time() - cur["ts"] <= RETRACK_WINDOW else set()
                    cs_list = [c for c in asked if c in mine]            # only aircraft this position really has
                    if not cs_list:
                        return self._send(400, {"error": "choose at least one aircraft to hand over"})
                    partial = bool(mine - set(cs_list))                  # some aircraft stay: a split of the sector (one side opened), not a full relief
                    by = ("RELIEF %s (%s)" % (pos, sess["name"]))[:60]
                    relief_msg = commands_mod.relief_text(cpdlc.station_for(target) if cpdlc else "")
                    ids, told = [], []
                    for c in cs_list:
                        ids.append({"callsign": c, "id": queue.add(pos, "transfer", c, {"target": target, "freq": freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", str(freq)) else ""}, by=by)})
                        if cpdlc and cpdlc.is_connected(c):
                            try:
                                st = cpdlc.station_with(c)
                                st.send(c, relief_msg, ra="NE", by=by)
                                told.append(c)
                            except (ValueError, RuntimeError):
                                pass
                    with relief_lock:
                        for k in [k for k, j in relief_jobs.items() if time.time() - j["ts"] > 1800]:
                            del relief_jobs[k]
                        relief_jobs[by] = {"token": self._token(), "pending": set(cs_list), "failed": False, "partial": partial, "ts": time.time()}
                    log.info("Relief of %s by %s started by %s: %d of %d aircraft%s, %d told on CPDLC", pos, target, sess["name"], len(cs_list), len(mine), " (the rest stay)" if partial else "", len(told))
                    return self._send(200, {"commands": ids, "cpdlcTold": told})
                if p == "/chat/seen":
                    if not self._session():
                        return self._send(401, {"error": "log in first"})
                    chat.mark_seen(str(body.get("callsign", "")))
                    return self._send(200, {"ok": True})
                if p == "/cmd/queue":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    typ, cs, args, err = commands_mod.clean_command(body)
                    if err:
                        return self._send(400, {"error": err})
                    cid = queue.add(sess["position"], typ, cs, args, by=("%s (%s)" % (sess["position"], sess["name"]))[:60])
                    rec_now = store.get(cs) or {}
                    usage.add_aircraft(sess.get("cid"), cs, rec_now.get("track", ""))
                    if typ == "contactme" and cpdlc:                      # a pilot on telex cannot see the voice request: tell them quietly as well
                        threading.Thread(target=contactme_telex, args=(cpdlc, network, sess["position"], cs), daemon=True).start()
                    return self._send(200, {"id": cid})
                if p == "/contactall":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    if not contactall:
                        return self._send(404, {"error": "Auto contact me is not available on this server"})
                    by = "%s (%s)" % (sess["position"], sess["name"])
                    chosen = body.get("callsigns")
                    calls = contactall.answer(self._token(), sess["position"], by, str(body.get("action", "")) == "send", chosen if isinstance(chosen, list) else None)
                    if calls and cpdlc:                                   # pilots on telex (not CPDLC) are told quietly as well
                        threading.Thread(target=lambda: [contactme_telex(cpdlc, network, sess["position"], c) for c in calls], daemon=True).start()
                    return self._send(200, {"sent": len(calls), "callsigns": calls})
                if p == "/close":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    if not closer:
                        return self._send(404, {"error": "closing a position is not available on this server"})
                    action = str(body.get("action", "start"))
                    if action == "postpone":
                        closer.postpone(sess["position"])
                    elif action == "cancel":
                        closer.cancel(sess["position"])
                    else:
                        closer.begin(sess["position"], self._token(), "%s (%s)" % (sess["position"], sess["name"]))
                    return self._send(200, closer.status(sess["position"]))
                if p == "/rcl/auto":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    if not rcl:
                        return self._send(404, {"error": "automatic RCL REQ is not available on this server"})
                    if str(body.get("action", "")) == "ack":              # a controller acknowledges the "under 30 minutes, no RCL" warning for one flight
                        if not rcl.ack(body.get("callsign"), "%s (%s)" % (sess["position"], sess["name"])):
                            return self._send(400, {"error": "bad callsign"})
                        log.info("Auto RCL REQ: %s acknowledged the warning for %s", sess["position"], str(body.get("callsign", ""))[:8])
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) == "ackall":           # acknowledge everything in the warning list at once
                        n = rcl.ack_all("%s (%s)" % (sess["position"], sess["name"]))
                        log.info("Auto RCL REQ: %s acknowledged %d warnings", sess["position"], n)
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) == "postpone":       # "postpone 5 minutes" on the countdown pop-up
                        who = rcl.sender()
                        if not who or sess["position"].upper() != who:
                            return self._send(403, {"error": "only %s can postpone it: their EuroScope types the messages" % (who or "the oceanic controller who is online")})
                        rcl.postpone()
                        log.info("Auto RCL REQ: %s postponed the next check", sess["position"])
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) in ("startup_yes", "startup_later"):   # the first-round box: go ahead, or ask again in 5 minutes
                        who = rcl.sender()
                        if not who or sess["position"].upper() != who:
                            return self._send(403, {"error": "only %s can answer: their EuroScope types the messages" % (who or "the oceanic controller who is online")})
                        rcl.startup_answer(str(body.get("action", "")) == "startup_yes")
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) == "voice":          # this controller's TrackAudio: someone is talking (or not): hold the typing
                        rcl.set_radio_busy(sess["position"], bool(body.get("busy")))
                        return self._send(200, {"ok": True})
                    if str(body.get("action", "")) in ("pause", "resume", "run"):        # postpone it for a while or until run by hand, end that, or run it now
                        who = rcl.sender()
                        if not who or sess["position"].upper() != who:
                            return self._send(403, {"error": "only %s can do that: their EuroScope types the messages" % (who or "the oceanic controller who is online")})
                        act = str(body.get("action", ""))
                        if act == "pause":
                            m = body.get("minutes")
                            rcl.pause(int(m) if isinstance(m, (int, float)) and not isinstance(m, bool) and m > 0 else None)
                        elif act == "resume":
                            rcl.resume()
                        else:
                            rcl.run_now()
                        log.info("Auto RCL REQ: %s %s", sess["position"], act)
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) == "stop":           # the Stop button while reminders are being typed
                        who = rcl.sender()
                        if not who or sess["position"].upper() != who:
                            return self._send(403, {"error": "only %s can stop it: their EuroScope types the messages" % (who or "the oceanic controller who is online")})
                        rcl.stop()
                        log.info("Auto RCL REQ: %s stopped sending", sess["position"])
                        return self._send(200, rcl.status())
                    if str(body.get("action", "")) == "contact_entry":   # Settings: Contact Me as each aircraft reaches the entry point (off by default)
                        rcl.set_contact_at_entry(bool(body.get("on", False)))
                        log.info("Contact Me at the entry point switched %s by %s", "ON" if rcl.contact_at_entry else "OFF", sess["position"])
                        return self._send(200, rcl.status())
                    rcl.set_enabled(bool(body.get("on", True)))
                    log.info("Auto RCL REQ switched %s by %s", "ON" if rcl.enabled else "OFF", sess["position"])
                    return self._send(200, rcl.status())
                if p == "/NatTrakSent":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    cs = str(body.get("callsign", "")).strip().upper()
                    if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                        return self._send(400, {"error": "bad callsign"})
                    base = None
                    if network and not store.get(cs):
                        base = next((f for f in network.all() if f.get("callsign") == cs), None)
                    rec = store.mark_nt(cs, ("%s (%s)" % (sess["position"], sess["name"]))[:60], bool(body.get("sent", True)), base)
                    return self._send(200, {"ok": True}) if rec else self._send(404, {"error": "unknown flight"})
                if p == "/SetVoiceReports":                   # a controller switches voice position reports on or off for one flight (not needed for Concorde)
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    cs = str(body.get("callsign", "")).strip().upper()
                    if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                        return self._send(400, {"error": "bad callsign"})
                    rec = store.get(cs) or (next((f for f in network.all() if f.get("callsign") == cs), None) if network else None)
                    if not rec:
                        return self._send(404, {"error": "unknown flight"})
                    if not is_conc(rec.get("type", "")):
                        store.voice_set(cs, bool(body.get("on", True)), ("%s (%s)" % (sess["position"], sess["name"]))[:60])
                    return self._send(200, with_cpdlc(rec))
                if p == "/SetVoiceMode":                       # a controller sets text only / receive only / voice for one flight, or "" to go back to the flight plan
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    cs = str(body.get("callsign", "")).strip().upper()
                    mode = str(body.get("mode", "")).strip().lower()
                    if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                        return self._send(400, {"error": "bad callsign"})
                    if mode not in ("", "text", "receive", "voice"):
                        return self._send(400, {"error": "mode must be text, receive, voice or empty"})
                    rec = store.get(cs) or (next((f for f in network.all() if f.get("callsign") == cs), None) if network else None)
                    if not rec:
                        return self._send(404, {"error": "unknown flight"})
                    store.comm_set(cs, mode, ("%s (%s)" % (sess["position"], sess["name"]))[:60])
                    return self._send(200, with_cpdlc(rec))
                if p == "/SetPositionReport":                 # a voice position report: where (a fix or coordinates), the time over it, and optionally the estimate for the next fix
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position to enter position reports"})
                    cs = str(body.get("callsign", "")).strip().upper()
                    pos = re.sub(r"\s", "", str(body.get("pos", ""))).upper()
                    if not re.fullmatch(r"[A-Z0-9/]{2,12}", pos):
                        return self._send(400, {"error": "type a waypoint (MALOT) or coordinates (52/30)"})
                    est, act = clean_time(body.get("est", "")), clean_time(body.get("act", ""))
                    if est is None or act is None or act == "":
                        return self._send(400, {"error": "type the time over the position as four digits, for example 1432"})
                    rec = store.get(cs) or (next((f for f in network.all() if f.get("callsign") == cs), None) if network else None)
                    if not rec:
                        return self._send(404, {"error": "unknown flight"})
                    if not (is_conc(rec.get("type", "")) or store.voice_on(cs)):
                        return self._send(400, {"error": "position reports are for Concorde, or for a flight you have switched voice position reports on for"})
                    here = token_to_latlon(pos, cache.fixes)
                    if not here:
                        return self._send(400, {"error": pos + " is not a waypoint or coordinates I know. Coordinates are like 52/30 or 5230/30"})
                    toks = str(rec.get("route", "")).split()
                    route_up = [t.upper() for t in toks]
                    nxt = ""
                    if pos in route_up:
                        if route_up.index(pos) + 1 < len(toks):
                            nxt = route_up[route_up.index(pos) + 1]
                    else:
                        loc = locate_on_route(here, toks, cache.fixes)
                        if loc:
                            nxt = route_up[loc[1] + 1] if loc[2] >= 0.98 and loc[1] + 1 < len(toks) else (route_up[loc[1]] if loc[2] < 0.98 else "")
                    store.pos_replace(cs, pos, act, nxt, est, ("%s (%s)" % (sess["position"], sess["name"]))[:60])
                    return self._send(200, with_cpdlc(rec))
                if p == "/EditPosReport":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position to enter position reports"})
                    cs = str(body.get("callsign", "")).strip().upper()
                    fix = str(body.get("fix", "")).strip().upper()
                    if not re.fullmatch(r"[A-Z0-9/]{2,12}", fix):
                        return self._send(400, {"error": "bad fix name"})
                    est, act = clean_time(body.get("est", "")), clean_time(body.get("act", ""))
                    if est is None or act is None:
                        return self._send(400, {"error": "times are four digits, for example 1432"})
                    rec = store.get(cs) or (next((f for f in network.all() if f.get("callsign") == cs), None) if network else None)
                    if not rec:
                        return self._send(404, {"error": "unknown flight"})
                    if not (is_conc(rec.get("type", "")) or store.voice_on(cs)):
                        return self._send(400, {"error": "position reports are for Concorde, or for a flight you have switched voice position reports on for"})
                    store.pos_set(cs, fix, est, act, ("%s (%s)" % (sess["position"], sess["name"]))[:60])
                    return self._send(200, with_cpdlc(rec))
                if p in ("/AddFlight", "/RemoveFlight"):
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first (observers are read-only)"})
                    cs = re.sub(r"[^A-Z0-9]", "", str(body.get("callsign", "")).upper())
                    if not cs:
                        return self._send(400, {"error": "type a callsign"})
                    by = ("%s (%s)" % (sess["position"], sess["name"]))[:60]
                    if p == "/RemoveFlight":
                        store.dismiss(cs, by)
                        return self._send(200, {"ok": True, "callsign": cs})
                    pilot = network.lookup_pilot(cs) if network else None
                    if not pilot:
                        return self._send(404, {"error": cs + " is not on the VATSIM network right now - check the callsign"})
                    with cache.lock:
                        tracks_now = list(cache.tracks)
                    rec = convert_manual_pilot(pilot, tracks_now)
                    if not rec:
                        return self._send(404, {"error": cs + " has no flight plan filed on VATSIM"})
                    if not body.get("force"):                                   # warn first when the filed route is not for this airspace; the controller can still add it
                        warn = oca_warning(rec, pilot, tracks_now)
                        if warn:
                            return self._send(200, {"needsConfirm": True, "callsign": cs, "warning": warn})
                    return self._send(200, with_cpdlc(store.add_manual(rec, by)))
                if p == "/EditFlight":
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position to edit (observers are read-only)"})
                    changes, err = validate_edit(body)
                    if err:
                        return self._send(400, {"error": err})
                    cs = str(body.get("callsign", "")).strip().upper()
                    base = None
                    if network and not store.get(cs):
                        base = next((f for f in network.all() if f.get("callsign") == cs), None)
                    by = "%s (%s)" % (sess["position"], sess["name"])
                    rec = store.edit(cs, changes, by[:60], base)
                    if rec and "route" in changes and ROUTE_TO_ES:
                        # EuroScope's flight plan has to follow (other controllers read it there): the controller tracking the aircraft is asked to amend it
                        tb = str(rec.get("trackedBy", "")).strip()
                        if tb and tb.upper() != "NATTRAK":
                            typ2, cs2, args2, err2 = commands_mod.clean_command({"type": "routeset", "callsign": cs, "route": changes["route"]})
                            if not err2:
                                queue.add(tb, typ2, cs2, args2, by=by[:60])
                    return self._send(200, rec) if rec else self._send(404, {"error": "unknown flight"})
                return self._send(404, {"error": "unknown endpoint"})
            except Exception as e:
                log.exception("request failed")
                return self._send(500, {"error": str(e)})

        def _static(self, path):
            """Serve the built web app (flight data display) if a web folder is configured."""
            if not web_dir:
                return False
            rel = path.lstrip("/") or "index.html"
            full = os.path.realpath(os.path.join(web_dir, rel))
            root = os.path.realpath(web_dir)
            if not (full == root or full.startswith(root + os.sep)):
                return False
            if os.path.isdir(full):
                full = os.path.join(full, "index.html")
            if not os.path.isfile(full):
                alt = full + ".html"                                    # /fdd -> fdd.html
                if os.path.isfile(alt):
                    full = alt
                else:
                    return False
            ext = os.path.splitext(full)[1].lower()
            if ext in (".mp4", ".pdf", ".zip"):                               # media: phones ask for byte ranges before they will play a video
                return self._send_media(full, MIME[ext])                      # streamed from disk, never read whole into memory
            with open(full, "rb") as f:
                body = f.read()
            self._send(200, body, MIME.get(ext, "application/octet-stream"))
            return True

        def _send_media(self, full, ctype):
            size = os.path.getsize(full)
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
            start, end, code = 0, size - 1, 200
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:
                    start, end = max(0, size - int(m.group(2))), size - 1
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return True
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "public, max-age=3600")
            if code == 206:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
            self.end_headers()
            try:
                with open(full, "rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = f.read(min(65536, left))               # 64 KB at a time: a 40 MB video costs 64 KB of memory, however many people watch
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):            # the viewer skipped ahead or closed the tab: normal for video
                pass
            return True

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
            p = u.path.rstrip("/") or "/"
            try:
                if p.startswith("/coach/"):
                    return self._coach_get(p, q)
                if p == "/admin/fdd":                          # token form; the token is checked by POST /admin/fdd/session
                    return self._send(200, adminlog_mod.FDD_PAGE, "text/html")
                if p == "/admin/log":                          # the page itself holds no data; the token unlocks it
                    return self._send(200, adminlog_mod.PAGE, "text/html")
                if p == "/admin/log/data":
                    if not logs.token_ok(self.headers.get("X-Admin-Token", ""), self._client_ip()):
                        return self._send(403, {"error": "not allowed"})
                    return self._send(200, logs.view(q.get("me", ""), q.get("level", ""), to_int(q.get("since"), 0), to_int(q.get("limit"), 400)))
                if p == "/get/fdd-windows":                    # the FDD for Windows installer: one stable address on this site
                    return self._redirect("https://github.com/%s/releases/download/fdd-windows/FDD-for-Windows-Setup.exe" % os.environ.get("VNAAATS_REPO", "garythms/vatsim-NAAATS-v2"))
                if p == "/GetTrackSource":
                    return self._send(200, "0", "text/plain")
                if p == "/GetAllNatTracks":
                    with cache.lock:
                        out = list(cache.tracks)
                    if q.get("fdd") == "1":                  # the web display also lists the Concorde tracks; EuroScope never gets them
                        out += concorde_tracks() + tango_tracks()
                    return self._send(200, out)
                if p == "/cmd/status":
                    if not self._session():
                        return self._send(401, {"error": "log in first"})
                    st = queue.status(to_int(q.get("id"), 0))
                    return self._send(200, st) if st else self._send(404, {"error": "unknown command"})
                if p == "/plugin/running":                     # which plugin version this controller's EuroScope is running (from its log posts)
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    pos = re.sub(r"[^A-Z0-9_\-]", "", (sess["position"] or "").upper())[:16]
                    with logs.lock:
                        info = dict(logs.info.get(pos) or {})
                    return self._send(200, dict(plugin_running_report(info, min_plugin_version(lambda: plugin_files.latest()[0]), time.time()), position=pos))
                if p == "/pluginminversion":                   # the oldest plugin allowed to run, or "none" (public; the plugin fails open if this is unreachable)
                    return self._send(200, min_plugin_version(lambda: plugin_files.latest()[0]), "text/plain")
                if p == "/pluginversion":                      # the latest plugin version as plain text, for the plugin's start-up check (public)
                    info, _blob = plugin_files.latest()
                    if not info or not info.get("version"):
                        return self._send(503, "unavailable", "text/plain")
                    return self._send(200, str(info["version"]), "text/plain")
                if p in ("/plugin/latest.json", "/plugin/VatsimNAAATS.dll"):    # the latest released plugin, for the vNAAATS app (public: it is on GitHub too)
                    info, blob = plugin_files.latest()
                    if not info:
                        return self._send(503, {"error": "the latest plugin is not available right now"})
                    if p.endswith(".json"):
                        out = dict(info)
                        try:                                  # the airline list the website serves (the app installs it next to the DLL)
                            with open(os.path.join(web_dir, "ICAO_Airlines.txt"), "rb") as fh:
                                out["airlinesSha256"] = hashlib.sha256(fh.read()).hexdigest()
                        except (OSError, TypeError):
                            pass
                        try:                                  # the plugin's font (vNAAATS.ttf): the app installs it next to the DLL when it is missing
                            with open(os.path.join(web_dir, "vNAAATS.ttf"), "rb") as fh:
                                out["fontSha256"] = hashlib.sha256(fh.read()).hexdigest()
                        except (OSError, TypeError):
                            pass
                        return self._send(200, out)
                    return self._send(200, blob, ctype="application/octet-stream")
                if p == "/relief/plan":                        # what a relief would move: the aircraft this position tracks
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    pos = (sess["position"] or "").upper()
                    if not pos or pos == "OBSERVER":
                        return self._send(403, {"error": "choose a controlling position first"})
                    with es_pick_lock:
                        cur = tracked_now.get(pos)
                    alive = time.time() - plugin_seen.get(pos, 0) < 30
                    lst = list(cur["list"]) if cur and time.time() - cur["ts"] <= RETRACK_WINDOW else []
                    tgt = re.sub(r"[^A-Z0-9_]", "", q.get("target", "").upper())[:20]          # the controller taking over, so the message names their station
                    return self._send(200, {"position": pos, "pluginAlive": alive,
                                            "aircraft": [{"callsign": c, "cpdlc": bool(cpdlc and cpdlc.is_connected(c))} for c in lst],
                                            "message": commands_mod.relief_text(cpdlc.station_for(tgt) if cpdlc and tgt else "")})
                if p == "/GetControllers":
                    if not network:
                        return self._send(200, [])
                    with network.lock:
                        return self._send(200, [c for c in network.controllers if cpdlc_mod.station_listed(c["callsign"])])
                if p == "/KeyCheck":                          # the vNAAATS app asks whether the key in vnaaats.cfg is accepted, before it starts EuroScope
                    ip = self._client_ip()
                    if auth and auth.throttled(ip):
                        return self._send(429, {"ok": False, "reason": "throttled"})
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        if auth:
                            auth.record_failure(ip)
                        return self._send(401, {"ok": False, "reason": bad})
                    exp = members.key_expires(q.get("code", "")) if members else 0
                    return self._send(200, {"ok": True, "expires": exp} if exp else {"ok": True})
                if p == "/PluginScratch":                     # the plugin reports a scratchpad note typed in EuroScope
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    text = " ".join(q.get("text", "").upper().split())[:SCRATCH_MAX]
                    text = "".join(ch for ch in text if SCRATCH_OK.fullmatch(ch) or ch == " ")
                    return self._send(200, {"ok": store.set_scratch(q.get("callsign", ""), text, "Plugin")})
                if p == "/PluginRoute":                       # the plugin asks for the filed route of an aircraft nobody has handled yet
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    cs = re.sub(r"[^A-Z0-9]", "", q.get("callsign", "").upper())[:8]
                    rec = next((f for f in network.all() if f.get("callsign") == cs), None) if network else None
                    if not rec:
                        return self._send(404, {"error": "not an oceanic flight on the network"})
                    why = route_sanity(rec)
                    if why:
                        return self._send(200, {"ok": False, "why": why})
                    return self._send(200, {"ok": True, "route": rec["route"], "track": rec.get("track", "RR")})
                if p == "/PluginAsel":                        # the plugin reports the aircraft selected in EuroScope
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    cs = re.sub(r"[^A-Z0-9]", "", q.get("callsign", "").upper())[:8]
                    if me:
                        with es_pick_lock:
                            old = es_pick.get(me, {"seq": 0})
                            if old.get("callsign") != cs:
                                es_pick[me] = {"callsign": cs, "seq": old["seq"] + 1, "ts": time.time()}
                    return self._send(200, {"ok": True})
                if p == "/PluginConflicts":                   # the plugin reports its conflict alerts (only pairs with an aircraft that controller tracks)
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    pairs = []
                    for item in q.get("pairs", "").split(";")[:30]:
                        f = item.split(",")
                        if len(f) < 11:
                            continue
                        try:
                            a_cs = re.sub(r"[^A-Z0-9]", "", f[0].upper())[:8]
                            b_cs = re.sub(r"[^A-Z0-9]", "", f[1].upper())[:8]
                            if not a_cs or not b_cs or f[2] not in ("W", "C") or f[7] not in ("SAME", "OPP", "CROSS"):
                                continue
                            pairs.append({"a": a_cs, "b": b_cs, "tier": f[2], "minutes": int(f[3]), "nm": int(f[4]), "levelA": int(f[5]), "levelB": int(f[6]),
                                          "relation": f[7], "lat": round(float(f[8]), 3), "lon": round(float(f[9]), 3), "nowNm": int(f[10]),
                                          "key": "-".join(sorted([a_cs, b_cs]))})
                        except ValueError:
                            continue
                    if me:
                        with es_pick_lock:
                            conflicts_now[me] = {"pairs": pairs, "ts": time.time()}
                            acks = conflict_acks.setdefault(me, {})
                            live = {x["key"]: x["tier"] for x in pairs}
                            update_conflict_acks(acks, conflict_ack_gone.setdefault(me, {}), live, time.time())
                    return self._send(200, {"ok": True})
                if p == "/PluginRx":                          # the vatSys bridge reports who it is hearing on the controller's frequencies
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    if not me:
                        return self._send(400, {"error": "me is needed"})
                    now = time.time()
                    hits = [t for t in rx_hits.get(me, []) if now - t < 10]
                    if len(hits) >= 40:
                        return self._send(429, {"error": "too many reports"})
                    hits.append(now)
                    rx_hits[me] = hits
                    who = radio_rx_mod.clean_callsigns(q.get("who", ""))
                    freqs = [f for f in q.get("freq", "").split(",")]
                    talkers = [{"who": w, "freq": freqs[i] if i < len(freqs) else ""} for i, w in enumerate(who)]
                    busy = radio_rx.report(me, talkers, now)
                    if rcl is not None:
                        rcl.set_radio_busy(me, busy)          # Auto RCL waits while anybody is talking, as it does with TrackAudio
                    return self._send(200, {"ok": True, "talking": len(talkers)})
                if p == "/rx/status":                         # the FDD: what the vatSys bridge hears (active is false when it is not reporting)
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    return self._send(200, radio_rx.status(sess["position"], time.time()))
                if p == "/PluginChatIn":                      # the vatSys bridge hands over text a pilot sent to its controller
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    now = time.time()
                    hits = [t for t in chat_hits.get(me, []) if now - t < 60]
                    if len(hits) >= 120:
                        return self._send(429, {"error": "too many messages a minute"})
                    hits.append(now)
                    chat_hits[me] = hits
                    try:
                        ts = float(q.get("ts", "")) if q.get("ts", "") else None
                    except ValueError:
                        ts = None
                    mid = chat.add_in(q.get("from", ""), q.get("text", ""), "RADIO" if q.get("kind") == "RADIO" else "PM", me, ts)
                    if mid:
                        log.info("Pilot chat: %s -> %s (%s), %d characters", str(q.get("from", ""))[:12], me, q.get("kind", "PM"), len(q.get("text", "")))
                    return self._send(200, {"ok": True, "stored": bool(mid)})
                if p == "/chat/status":                       # the FDD: who has written, how many are unread
                    if not self._session():
                        return self._send(401, {"error": "log in first"})
                    return self._send(200, chat.status())
                if p == "/chat/messages":                     # the FDD: the whole conversation with one pilot
                    if not self._session():
                        return self._send(401, {"error": "log in first"})
                    cs = re.sub(r"[^A-Z0-9_\-]", "", q.get("callsign", "").upper())[:12]
                    return self._send(200, chat.messages(cs, to_int(q.get("after"), 0)))
                if p == "/PluginTracked":                     # the plugin reports which aircraft this controller is tracking
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    lst = [c for c in (re.sub(r"[^A-Z0-9]", "", x.upper())[:8] for x in q.get("list", "").split(",")) if c][:100]
                    if me:
                        with es_pick_lock:
                            old = tracked_now.get(me)
                            fresh = bool(old) and time.time() - old["ts"] <= RETRACK_WINDOW      # same sitting as the last report
                            owners = set(old["owners"]) if fresh else set()
                            owners |= auth.names_at(me)                           # who is signed in on the FDD at this position right now
                            tracked_now[me] = {"list": lst, "ts": time.time(), "owners": owners}
                    return self._send(200, {"ok": True})
                if p == "/PluginRetrack":                     # after a crash / reconnect: which aircraft did this controller have?
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    me = re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]
                    with es_pick_lock:
                        cur = tracked_now.get(me)
                    ok = bool(cur) and time.time() - cur["ts"] <= RETRACK_WINDOW
                    if ok:
                        now_names = auth.names_at(me)
                        if now_names and cur["owners"] and not (now_names & cur["owners"]):
                            ok = False                                            # somebody else has signed in on this position on the FDD: not theirs to get back
                    return self._send(200, {"callsigns": cur["list"] if ok else []})
                if p == "/settings":                          # the FDD Settings box: this controller's plugin options
                    sess = self._session()
                    if not sess:
                        return self._send(401, {"error": "log in first"})
                    if sess.get("via") not in ("member", "vatsim") or not re.fullmatch(r"\d{1,9}", str(sess.get("cid", ""))):
                        return self._send(403, {"error": "settings need your own sign-in (personal password or VATSIM Connect), not the shared password"})
                    rec = usettings.get(sess["cid"])
                    return self._send(200, {"settings": rec["settings"], "stamp": rec["stamp"], "defaults": {k: v["default"] for k, v in usersettings_mod.OPTIONS.items()}})
                if p == "/PluginSettings":                    # the plugin writes these into vnaaats.cfg (needs a personal key: it carries the CID)
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    cid, _ = members.check_key(q.get("code", "")) if members else (None, "")
                    rec = usettings.get(cid) if cid else {"settings": {}, "stamp": 0}
                    return self._send(200, rec)
                if p == "/conflicts":                         # the FDD asks for the conflict alerts of its position (alarm box)
                    sess = self._session()
                    pos = (sess["position"] if sess else "").upper()
                    with es_pick_lock:
                        cur = conflicts_now.get(pos)
                        fresh = bool(cur) and time.time() - cur["ts"] < 45         # the plugin reports at least every 15 s
                        acks = conflict_acks.get(pos, {})
                        out = [dict(x, acked=conflict_is_acked(acks, x["key"], x["tier"])) for x in (cur["pairs"] if fresh else [])]
                    return self._send(200, {"conflicts": out})
                if p == "/asel":                              # the FDD asks which aircraft its controller clicked in EuroScope
                    sess = self._session()
                    pos = (sess["position"] if sess else "").upper()
                    with es_pick_lock:
                        cur = es_pick.get(pos)
                        if sess and pos in tracked_now and time.time() - plugin_seen.get(pos, 0) < 15:
                            tracked_now[pos]["owners"].add(sess["name"].strip().lower())    # this person is on the FDD while the plugin is alive
                    return self._send(200, {"callsign": cur["callsign"] if cur else "", "seq": cur["seq"] if cur else 0})
                if p == "/PluginCommands":                    # polled by the plugin
                    with es_pick_lock:
                        plugin_seen[re.sub(r"[^A-Z0-9_\-]", "", q.get("me", "").upper())[:16]] = time.time()
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    if rcl:
                        rcl.note_poll(q.get("me", ""), q.get("kind", ""))
                    cmds = queue.pending_for(q.get("me", ""))
                    if str(q.get("kind", "")).lower() == "vatsys":       # the vatSys bridge sends Contact Me itself, as a private message with the wording EuroScope uses
                        for cmd in cmds:
                            if cmd.get("type") == "contactme":
                                cmd["args"] = dict(cmd.get("args") or {}, chat=contactme_chat_text(network, q.get("me", ""), str((cmd.get("args") or {}).get("text", "")).endswith(" wait")))
                    return self._send(200, cmds)
                if p == "/PluginTypingState":                              # the plugin's typing run: waiting for the controller to stop, typing, or finished
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    hold = bool(rcl and rcl.typing_update(q.get("me", ""), to_int(q.get("state"), 0), to_int(q.get("done"), 0), to_int(q.get("total"), 0)))
                    return self._send(200, {"hold": hold})
                if p == "/PluginCommandDone":
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    ok = q.get("ok", "0") == "1"
                    c = queue.done(to_int(q.get("id"), 0), ok, q.get("msg", ""))
                    if c and ok and c["type"] in ("natmsg", "chatmsg", "contactme"):   # keep what we told the pilot, for the strip's history
                        a = c.get("args") or {}
                        said = a.get("chat") or re.sub(r"^\.msg \S+ ", "", a.get("text", "")) if c["type"] != "contactme" else "Contact Me sent: please call the controller on voice."
                        chat.add_out(c["callsign"], said, c.get("by", ""), c.get("target", ""), "RADIO" if "on frequency" in q.get("msg", "").lower() else "PM")   # the plugin says "on frequency" when it really used the frequency
                    if c and ok and c["type"] == "contactme":                 # remember it: the strip turns yellow, then red
                        base = None
                        if network and not store.get(c["callsign"]):
                            base = next((f for f in network.all() if f.get("callsign") == c["callsign"]), None)
                        store.mark_cm(c["callsign"], base)
                    if c and rcl and c.get("by") == "AUTO":                  # the automatic RCL REQ reminder
                        rcl.done(c, ok, q.get("msg", ""))
                    if c and ok and c["type"] == "planset":                   # the plan was amended in EuroScope: show it on the FDD too
                        pl = (c.get("args") or {}).get("plan") or {}
                        ac_parts = str(pl.get("acInfo", "")).split("/")
                        ch = {"departure": pl.get("origin", ""), "arrival": pl.get("dest", ""), "etd": pl.get("etd", "")}
                        if len(ac_parts) >= 2 and ac_parts[1]:
                            ch["type"] = ac_parts[1]
                        store.edit(c["callsign"], {k: v for k, v in ch.items() if v}, by=c.get("by", "Plugin"))
                    if c and c["type"] in ("transfer", "takeover") and str(c.get("by", "")).startswith("RELIEF"):
                        # relief bookkeeping: an aircraft is settled once it has been taken over (or the handover failed). When all are taken,
                        # the pilots have been told and logged off, so the relieved controller is logged off their CPDLC station too.
                        with relief_lock:
                            j = relief_jobs.get(c["by"])
                            if j and (c["type"] == "takeover" or not ok):
                                j["pending"].discard(c["callsign"])
                                j["failed"] = j["failed"] or not ok
                            close = bool(j) and not j["pending"]
                            if close:
                                del relief_jobs[c["by"]]
                        what = commands_mod.relief_finish(j) if close else ""
                        if what == "stop" and cpdlc:
                            cpdlc.stop(j["token"])
                            log.info("Relief finished (%s): the relieved controller is logged off their CPDLC station", c["by"])
                        elif what == "partial":
                            log.info("Part of the sector handed over (%s): the CPDLC station stays open for the aircraft that stayed", c["by"])
                        elif what == "failed":
                            log.info("Relief finished with failures (%s): the CPDLC station stays open for the aircraft that did not move", c["by"])
                    if c and ok and c["type"] == "transfer" and str(c.get("by", "")).startswith("RELIEF"):    # relief: the next controller takes it now
                        queue.add(c["args"]["target"], "takeover", c["callsign"], {}, by=c["by"])
                    if c and ok and c["type"] == "takeover" and str(c.get("by", "")).startswith("RELIEF") and cpdlc:   # taken: log the pilot off so they log on to the new station
                        try:
                            st = cpdlc.station_with(c["callsign"])
                            if st:
                                st.disconnect(c["callsign"], by=c["by"])
                        except (ValueError, RuntimeError):
                            pass
                    if c and ok and c["type"] == "transfer":
                        pending_ho.note(c["callsign"], c["args"]["target"])
                    if c and ok and c["type"] == "transfer" and cpdlc:        # handoff started: tell the pilot (if on CPDLC)
                        try:
                            cpdlc.handoff(c["callsign"], c["args"]["target"], c["args"].get("freq", ""), by=c["by"])
                        except (ValueError, RuntimeError):
                            pass
                    return self._send(200, {"ok": bool(c)})
                if p == "/close":
                    sess = self._session()
                    if not sess or not closer:
                        return self._send(200, {"state": "idle"})
                    return self._send(200, closer.status(sess["position"]))
                if p == "/contactall":                          # Auto contact me: is the one-time offer on this controller's screen?
                    sess = self._session()
                    if not sess or not contactall or not sess["position"] or sess["position"] == "OBSERVER":
                        return self._send(200, {"ask": False})
                    return self._send(200, {"ask": False})        # Contact Me is now part of the start-up box and the 10 minute rounds (see rcl_auto)
                if p == "/rcl/auto":
                    return self._send(200, rcl.status() if rcl else {"on": False, "sender": "", "inflight": 0, "error": "not available"})
                if p == "/cpdlc/templates":
                    return self._send(200, cpdlc_mod.FREETEXTS)
                if p == "/CpdlcHandoff":                       # called by the plugin when a handoff is started in EuroScope
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    pending_ho.note(q.get("callsign", ""), q.get("target", ""))
                    if not cpdlc:
                        return self._send(200, {"ok": False, "error": "CPDLC is off"})
                    try:
                        msg = cpdlc.handoff(q.get("callsign", ""), q.get("target", ""), q.get("freq", ""), by=q.get("by", ""))
                    except ValueError as e:
                        return self._send(200, {"ok": False, "error": str(e)})      # not connected is normal, not an error
                    except RuntimeError as e:
                        return self._send(502, {"ok": False, "error": str(e)})
                    return self._send(200, {"ok": True, "text": msg["text"]})
                if p == "/TrackChange":                        # called by the plugin when the tag changes hands, or a handoff starts or ends, in EuroScope
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    cs = q.get("callsign", "").strip().upper()
                    if not cs:
                        return self._send(400, {"error": "callsign needed"})
                    by_cs, by_id = q.get("trackedBy", "").strip(), q.get("trackedById", "").strip()
                    target = q.get("handoffTo", "").strip().upper()
                    mine = q.get("mine") == "1"                 # the reporting plugin's controller is the one tracking it (only they know about a handoff they started)
                    store.set_tracking(cs, by_cs, by_id)
                    waiting = pending_ho.target(cs)
                    sent = False
                    if waiting and (not by_cs or by_cs.upper() == waiting):
                        pending_ho.clear(cs)                    # released, or the controller it was offered to has accepted it
                    elif mine and not target:
                        pending_ho.clear(cs)                    # refused or withdrawn: the prompt may come back if it is still needed
                    elif mine and target and pending_ho.claim(cs, target) and NATIVE_HANDOFF_CPDLC and cpdlc:
                        try:
                            cpdlc.handoff(cs, target, q.get("freq", ""), by=q.get("by", ""))
                            sent = True
                            log.info("Handoff of %s to %s started in EuroScope: the pilot was sent the CPDLC contact message", cs, target)
                        except ValueError:
                            pass                                # not on CPDLC: nothing to send
                        except RuntimeError as e:
                            log.warning("CPDLC contact message for %s (handoff to %s started in EuroScope) could not be sent: %s", cs, target, e)
                    return self._send(200, {"ok": True, "sent": sent})
                if p == "/cpdlc/status":
                    if not cpdlc:
                        return self._send(200, {"enabled": False, "connected": [], "unread": {}})
                    sess = self._session()
                    st = cpdlc.status(self._token() if sess else None, sess["position"] if sess else "")
                    if st.get("rclRequests"):
                        st["rclRequests"] = rcl_enrich(st["rclRequests"], natrak, store, network)
                    return self._send(200, st)
                if p == "/cpdlc/messages":
                    if not cpdlc:
                        return self._send(404, {"error": "CPDLC is not switched on"})
                    if not self._session():
                        return self._send(401, {"error": "log in first"})
                    st = cpdlc.get(self._token())
                    if not st:
                        return self._send(200, [])
                    return self._send(200, st.messages(q.get("callsign") or None, to_int(q.get("after"), 0)))
                if p == "/auth/status":
                    return self._send(200, self._status(self._session()))
                if p in ("/usage/me", "/usage/by-cid"):         # a controller's own oceanic numbers
                    sess = self._session()
                    cid = sess["cid"] if sess and sess.get("cid") else (auth.get_pending(self._pending_token()) or {}).get("cid", "")
                    if (not cid or not str(cid).isdigit()) and p == "/usage/by-cid":
                        # FDD for Windows asks with the CID typed at setup. That is not proof of who is asking, so it is limited: only the app
                        # (header), only CIDs that have had access, and only a few asks a minute from one address.
                        ip, now = self._client_ip(), time.time()
                        hits = [t for t in usage_hits.get(ip, []) if now - t < 300]
                        usage_hits[ip] = hits + [now]
                        c = re.sub(r"\D", "", q.get("cid", ""))[:9]
                        if browser_closed(self) or len(hits) >= 20 or not c or not members or not members.info(c).get("exists"):
                            return self._send(401, {"error": "sign in with VATSIM first"})
                        cid = c
                    if not cid or not str(cid).isdigit():
                        return self._send(401, {"error": "sign in with VATSIM first"})
                    with auth.lock:
                        on = {x["cid"] for x in auth.sessions.values() if x.get("position") and x["position"] not in ("OBSERVER", "ADMIN") and x.get("cid")}
                    out = usage.summary(cid)
                    out["year"] = year_hours.get(cid)           # oceanic hours per position since 1 January from VATSIM's own record, or null while it is being read
                    out["live"] = {"aircraft": len(store.all_flights()), "controllers": len(on)}
                    return self._send(200, out)
                if p.startswith("/t/") and len(p) > 3:         # a tablet link: spend the code, sign in, open the display
                    ip = self._client_ip()
                    if auth.throttled(ip):
                        return self._send(429, "Too many wrong tries - wait 5 minutes.", "text/plain")
                    token = auth.use_tablet_code(p[3:])
                    if not token:
                        auth.record_failure(ip)
                        return self._send(410, "This link has expired or was already used. Make a new one in FDD for Windows (Settings, Tablet mode).", "text/plain")
                    log.info("Tablet signed in from %s", ip)
                    return self._redirect("/fdd", token)
                if p == "/auth/login":                          # "Sign in with VATSIM" on the display
                    if not auth.connect_enabled or not members:
                        return self._send(404, {"error": "VATSIM login is not set up"})
                    return self._redirect(auth.authorize_url({"purpose": "fdd"}))
                if p == "/auth/callback":
                    data = auth.take_state(q.get("state", "")) if auth.connect_enabled else None
                    if data is None or not q.get("code"):
                        return self._send(400, "Login failed or expired - go back and try again.", "text/plain")
                    purpose = data.get("purpose")
                    back = "/get-key" if purpose == "key" else "/fdd"
                    try:
                        cid, name, rating = auth.exchange_code(q["code"], rating_gate=False, with_rating=True)
                    except Exception as e:
                        log.warning("VATSIM login refused: %s", e)
                        return self._redirect(back + "?connect=refused")
                    if not members or members.is_blocked(cid):
                        return self._redirect(back + "?connect=blocked")
                    if not qualifies(cid, rating, members):          # an oceanic rating (C1 C3 I1 I3 SUP ADM), or an instructor's student access
                        log.info("VATSIM sign-in from CID %s refused: rating %s", cid, rating)
                        return self._redirect(back + "?connect=notlisted")
                    if purpose == "key":                         # VATSIM has proved who this is: issue the key to that CID (a live key is replaced, the old one stops working)
                        ip = self._client_ip()
                        now_t = time.time()
                        with TEMP_KEY_LOCK:
                            recent = [t for t in TEMP_KEY_ISSUED.get(ip, []) if now_t - t < 3600]
                            TEMP_KEY_ISSUED[ip] = recent
                            if len(recent) >= 10:
                                return self._redirect("/get-key?connect=limit")
                        mine = members.info(cid)
                        if not mine.get("exists") and sum(1 for m in members.listing() if m["manual"] and not m["revoked"] and not m["expired"]) >= 1000:
                            return self._redirect("/get-key?connect=full")
                        out = members.issue(cid, (name or cid)[:60], days=90, manual=True, email=str(data.get("email", ""))[:120], ip=ip)
                        with TEMP_KEY_LOCK:
                            TEMP_KEY_ISSUED.setdefault(ip, []).append(now_t)
                        log.info("Key issued for CID %s after VATSIM sign-in (%s) from %s", cid, data.get("email", ""), ip)
                        claim = auth.make_claim({"key": out["key"], "password": out["password"], "expires": out["expires"], "cid": out["cid"]})
                        return self._redirect("/get-key?claim=" + claim)
                    if purpose == "fdd":                         # VATSIM has proved who this is and the rating / roster check passed: that is the authorisation. The key is made behind the scenes if they have none
                        mine = members.info(cid)
                        if mine.get("exists") and mine.get("revoked"):
                            return self._redirect("/fdd?connect=blocked")       # withdrawn on purpose: not brought back by signing in again
                        if not mine.get("exists") or mine.get("expired"):
                            ip = self._client_ip()
                            now_t = time.time()
                            with TEMP_KEY_LOCK:
                                recent = [t for t in TEMP_KEY_ISSUED.get(ip, []) if now_t - t < 3600]
                                TEMP_KEY_ISSUED[ip] = recent
                                if len(recent) >= 10:
                                    return self._redirect("/fdd?connect=limit")
                                TEMP_KEY_ISSUED[ip].append(now_t)
                            if sum(1 for m in members.listing() if m["manual"] and not m["revoked"] and not m["expired"]) >= 1000:
                                return self._redirect("/fdd?connect=full")
                            mine = members.issue(cid, (name or cid)[:60], days=90, manual=True, ip=ip)
                            log.info("Key made for CID %s on VATSIM sign-in to the display", cid)
                        tok = auth.make_pending(cid, mine.get("name") or name, mine.get("expires", 0), rating)
                        year_hours.warm(cid)                    # start reading their VATSIM controlling history now, so it is ready for the start-up screen
                        log.info("VATSIM sign-in verified for CID %s; waiting for a live position", cid)
                        return self._redirect("/fdd?connect=1", extra_cookie=self._pending_cookie(tok))
                    return self._send(400, "Login failed or expired - go back and try again.", "text/plain")
                if p == "/GetFlightsData":
                    # Bulk version of /GetSingleFlightData for the plugin: one request for many aircraft. The ones with no record come back in "missing"
                    # (the plugin then asks for their filed route, as it did on a 404).
                    flights, missing = [], []
                    seen = set()
                    for cs in str(q.get("callsigns", "")).split(",")[:60]:
                        cs = cs.strip()
                        if not cs or cs in seen:
                            continue
                        seen.add(cs)
                        rec = store.get(cs)
                        if rec:
                            store.ack_web_edit(cs)
                            flights.append(with_cpdlc(rec))
                        else:
                            missing.append(cs)
                    return self._send(200, {"flights": flights, "missing": missing})
                if p == "/GetSingleFlightData":
                    rec = store.get(q.get("callsign", ""))
                    if rec:
                        store.ack_web_edit(q.get("callsign", ""))        # the plugin has now seen any web edit
                    return self._send(200, [with_cpdlc(rec)]) if rec else self._send(404, {"error": "not found"})
                if p in ("/PostFlightData", "/UpdateFlightData"):
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    if "NAT" in str(q.get("route", "")).upper():          # a filed NATx token: replace it by that track's fixes
                        with cache.lock:
                            tracks_now = list(cache.tracks)
                        toks = str(q.get("route", "")).split()
                        et = str(q.get("routeEtas", "")).split()
                        new, new_et, done = expand_nat_tokens(toks, tracks_now, et if len(et) == len(toks) else None)
                        if done or len(new) != len(toks):
                            q = dict(q, route=" ".join(new))
                            if new_et is not None:
                                q["routeEtas"] = " ".join(new_et)
                            elif "routeEtas" in q:
                                q["routeEtas"] = " ".join(["--"] * len(new))
                    rec = store.upsert(q)
                    return self._send(200, rec) if rec else self._send(400, {"error": "callsign required"})
                if p in ("/GetAllFlightData", "/GetNetworkTraffic", "/GetNatTrakData", "/GetSituation", "/GetRoute") and not self._read_ok(q):
                    return self._send(401, {"error": "log in first and choose a position"})
                if p == "/GetAllFlightData":
                    hidden = store.dismissed_set()
                    return self._send(200, [with_cpdlc(f) for f in store.all_flights(newest_first=q.get("sort", "1") != "0")
                                            if f.get("callsign") not in hidden and not (network and has_left_oca(f, network.position(f.get("callsign", ""))))])
                if p == "/GetNetworkTraffic":
                    hidden = store.dismissed_set()
                    return self._send(200, [with_cpdlc(f) for f in network.all()
                                            if f.get("callsign") not in hidden and not has_left_oca(f, network.position(f.get("callsign", "")))] if network else [])
                if p == "/GetSituation":                                   # positions of every flight in the North Atlantic box, for the map
                    if not preview_ok(self._session()):                    # the admin view and the listed preview controllers only: everyone else, and the plugin key, get nothing
                        return self._send(403, {"error": "the situation display is not open to controllers yet"})
                    return self._send(200, network.situation() if network else {"updated": None, "flights": []})
                if p == "/GetRoute":                                       # a flight's filed route as map points, for drawing it on the situation display
                    rec = store.get(q.get("callsign", "")) if q.get("callsign") else None
                    if not rec:
                        return self._send(404, {"error": "that flight is not on the list"})
                    etas = str(rec.get("routeEtas", "")).split()
                    pts = []
                    for i, tok in enumerate(str(rec.get("route", "")).split()):
                        ll = token_to_latlon(tok, cache.fixes) if tok.upper() != "AIRCRAFT" else None
                        if ll:
                            pts.append({"name": tok, "lat": ll[0], "lon": ll[1], "eta": etas[i] if i < len(etas) and etas[i] != "--" else ""})
                    return self._send(200, {"callsign": rec.get("callsign", ""), "track": rec.get("track", ""), "points": pts})
                if p == "/GetNatTrakData":
                    return self._send(200, natrak.all() if natrak else [])
                if p == "/PostNamedFix":
                    bad = key_problem(q.get("code", ""))
                    if bad:
                        return self._send(401, {"error": "bad key", "reason": bad})
                    name = q.get("name", "").strip().upper()
                    try:
                        lat, lon = float(q.get("lat", "")), float(q.get("lon", ""))
                    except ValueError:
                        return self._send(400, {"error": "lat and lon must be numbers"})
                    if not re.fullmatch(r"[A-Z0-9]{2,8}", name) or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                        return self._send(400, {"error": "invalid fix"})
                    store.set_fix(name, lat, lon)
                    cache.add_fix(name, lat, lon)
                    return self._send(200, {"name": name, "lat": lat, "lon": lon})
                if p == "/health":
                    with cache.lock:
                        return self._send(200, {"ok": True, "version": SERVER_VERSION, "tracks": len(cache.tracks), "tracksUpdated": cache.updated, "trackError": cache.error})
                if p == "/api/status":                        # public health summary for the status page: no keys, names or flight plans
                    with cache.lock:
                        tracks = {"count": len(cache.tracks), "updated": cache.updated, "error": cache.error}
                    feed = {"enabled": bool(network), "updated": None, "error": None, "oceanicFlights": 0, "pilotsOnline": 0}
                    atc = []
                    if network:
                        with network.lock:
                            feed.update(updated=network.updated, error=network.error, oceanicFlights=len(network.flights), pilotsOnline=len(network.positions))
                            atc = [{"callsign": c["callsign"], "frequency": c["frequency"]} for c in network.controllers if cpdlc_mod.station_listed(c["callsign"])]
                    cp = {"enabled": bool(cpdlc), "connected": 0}
                    if cpdlc:
                        try:
                            cp["connected"] = len(cpdlc.status().get("connected", []))
                        except Exception:
                            pass
                    return self._send(200, {"version": SERVER_VERSION, "now": time.time(), "uptimeSeconds": int(time.time() - STARTED_AT),
                                            "tracks": tracks, "feed": feed, "atc": atc, "cpdlc": cp,
                                            "flightsOnDisplay": len(store.all_flights()), "sectorPack": sector_pack_info()})
                if p == "/unresolved":
                    with cache.lock:
                        return self._send(200, cache.unresolved)
                if self._static(p):
                    return
                if p == "/":
                    return self._send(200, "<h1>vNAAATS server</h1><p>Backend for the vNAAATS EuroScope plugin.</p>", "text/html")
                return self._send(404, {"error": "unknown endpoint"})
            except Exception as e:
                log.exception("request failed")
                return self._send(500, {"error": str(e)})

    return Handler


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    api_key = os.environ.get("VNAAATS_API_KEY", "")
    if len(api_key) < 16:
        raise SystemExit("Set VNAAATS_API_KEY to a long random secret (16+ characters).")
    store = FlightStore(os.environ.get("VNAAATS_DB", os.path.join(HERE, "vnaaats.db")))
    fixes = load_fixes()
    fixes.update(store.get_fixes())                           # fixes added through the admin page win
    cache = TrackCache(fixes)
    web_dir = os.environ.get("VNAAATS_WEB_DIR", os.path.join(HERE, "web"))
    threading.Thread(target=cache.loop, daemon=True).start()
    natrak = None
    if NATTRAK_PLUGIN_URL.lower() != "off":
        natrak = NatTrakFeed()
        threading.Thread(target=natrak.loop, daemon=True).start()
    network = None
    if VATSIM_FEED.lower() != "off":
        network = NetworkTraffic(cache, natrak=natrak)
        threading.Thread(target=network.loop, daemon=True).start()
        online_board_mod.start(os.environ.get("VNAAATS_DB", os.path.join(HERE, "vnaaats.db")), VATSIM_FEED)
    threading.Thread(target=lambda: [store.purge() or time.sleep(3600) for _ in iter(int, 1)], daemon=True).start()
    host, port = os.environ.get("VNAAATS_BIND", "127.0.0.1"), int(os.environ.get("VNAAATS_PORT", "8080"))
    log.info("Listening on %s:%d", host, port)
    cpdlc = None
    auth = Auth()
    if network:
        auth.on_position = lambda cid: (lambda c: None if c is None else bool(c))(network.controller_positions(cid))
    if os.environ.get("VNAAATS_CPDLC", "on").lower() != "off":
        def locate(callsign):                              # is this pilot inside the oceanic airspace or within 100 nm of it?
            pos = network.position(callsign) if network else None
            if not pos:
                return None                                # not seen on the feed (yet): do not block
            return cpdlc_mod.near_oca_area(pos[0], pos[1])
        def facts(callsign):                               # what the CPDLC station needs to know about a flight before it sends an automatic message
            cs = callsign.upper()
            pilot = (network.lookup_pilot(cs) if network else None) or {}
            pos = network.position(cs) if network else None
            rec = (store.get(cs) if store else None) or {}
            out = {"airborne": None, "skip": False, "entry": None, "inside": None}
            alt, gs = pilot.get("altitude"), pilot.get("groundspeed")
            if isinstance(alt, (int, float)) and isinstance(gs, (int, float)):
                out["airborne"] = alt >= rcl_auto_mod.MIN_AIRBORNE_ALT and gs >= rcl_auto_mod.MIN_GROUNDSPEED
            dep = str(rec.get("departure") or (pilot.get("flight_plan") or {}).get("departure") or "").upper()
            out["skip"] = dep.startswith("BI")             # leaving Iceland: Reykjavik's area, it sends no RCL and is not ours at entry
            d = rec.get("direction")
            if isinstance(d, bool):
                out["entry"] = "CZQO" if d else "EGGX"        # eastbound enters at Gander, westbound at Shanwick
            if pos:
                out["inside"] = rcl_auto_mod.oca_state(pos, d if isinstance(d, bool) else None) == "inside"
                try:
                    out["area"] = "EGGX" if float(pos[1]) > -30 else "CZQO"      # east of 30W is Shanwick, west of it Gander
                except (TypeError, ValueError, IndexError):
                    pass
            return out
        cpdlc = cpdlc_mod.CpdlcHub(os.environ.get("VNAAATS_DB", os.path.join(HERE, "vnaaats.db")),
                                   locate=locate, facts=facts,
                                   url=os.environ.get("VNAAATS_HOPPIE_URL", cpdlc_mod.DEFAULT_URL),
                                   auto_accept=os.environ.get("VNAAATS_CPDLC_AUTOACCEPT", "1") != "0",
                                   stations=cpdlc_mod.parse_stations(os.environ.get("VNAAATS_CPDLC_STATIONS", "")),
                                   is_session_alive=lambda t: auth.get(t) is not None)
        threading.Thread(target=lambda: [cpdlc.reap() or time.sleep(30) for _ in iter(int, 1)], daemon=True).start()
        def handoff_hold_loop():                           # confirmed handoffs: send the CPDLC contact message once the receiving controller has accepted
            while True:
                time.sleep(3)
                try:
                    cpdlc.release_held(lambda cs: (store.get(cs) or {}).get("trackedBy", ""))
                except Exception:
                    log.exception("held handoff check failed")
        threading.Thread(target=handoff_hold_loop, daemon=True).start()
        def vacate_loop():                                 # FDD closed and not reopened within 3 minutes: sign the controller out of FDD and CPDLC
            while True:
                time.sleep(20)
                try:
                    for token, sess in auth.reap_idle():
                        cpdlc.stop(token)
                        log.info("Position %s (%s) vacated: no FDD for %d seconds", sess.get("position"), sess.get("name"), VACATE_SECONDS)
                except Exception:
                    log.exception("vacate check failed")
        threading.Thread(target=vacate_loop, daemon=True).start()
        log.info("CPDLC is available: each controller signs in with their own Hoppie code")
    else:
        log.info("CPDLC is OFF (VNAAATS_CPDLC=off)")
    log.info("Web editing: %s", "VATSIM Connect + password" if auth.connect_enabled and auth.password else "VATSIM Connect" if auth.connect_enabled else "password" if auth.password else "OFF (set VNAAATS_FDD_PASSWORD)")
    queue = commands_mod.CommandQueue()
    members = members_mod.MemberKeys(store)
    issuer_secret = os.environ.get("VNAAATS_ISSUER_SECRET", "")
    roster = None
    roster_url = os.environ.get("VNAAATS_ROSTER_URL", "https://ganderoceanic.ca/api/roster")
    if roster_url.lower() != "off":
        roster = members_mod.RosterWatch(members, roster_url)
        threading.Thread(target=roster.loop, daemon=True).start()
    log.info("Personal member keys: %s", "website can issue them" if len(issuer_secret) >= 24 else "off (set VNAAATS_ISSUER_SECRET, 24+ characters)")
    rcl = None
    if os.environ.get("VNAAATS_RCL_AUTO", "on").lower() != "off" and network:
        rcl = rcl_auto_mod.RclAuto(store, queue, network, natrak, lambda route, pos: route_distance_nm(route, pos, cache.fixes), OCEANIC_PREFIXES, nat_route_fn=lambda route: route_enters_nat(route, cache.fixes))
        log.info("Automatic RCL REQ reminders are available (%s)", "ON" if rcl.enabled else "switched off on the display")
    if rcl is not None and cpdlc is not None:
        rcl.cpdlc_rcl = cpdlc.rcl_requested               # a flight that has asked for its clearance by CPDLC gets no reminder
    closer = pos_close_mod.PositionClose(queue, lambda tok: cpdlc.get(tok) if cpdlc else None) if queue else None
    contactall = contact_all_mod.ContactAll(queue, network, store, OCEANIC_PREFIXES) if queue and network else None
    if rcl is not None and contactall is not None:
        rcl.contact = contactall                       # Contact Me goes out before the RCL reminders, in every 10 minute round
        rcl.tmi_hook = lambda: current_tmi(list(cache.tracks))
        rcl.contact_hook = lambda pos, calls: threading.Thread(target=lambda: [contactme_telex(cpdlc, network, pos, c) for c in calls], daemon=True).start()
    logs = adminlog_mod.LogHub(os.environ.get("VNAAATS_ADMIN_TOKEN", ""), os.environ.get("VNAAATS_LOG_DIR", os.path.join(HERE, "logs")))
    hook = os.environ.get("VNAAATS_ADMIN_WEBHOOK", "").strip()
    if hook:
        logs.notifier = adminlog_mod.Notifier(hook, summary_hours=float(os.environ.get("VNAAATS_SUMMARY_HOURS", "6") or 6),
                                         ping_user=os.environ.get("VNAAATS_ADMIN_PING", ""), report_dir=logs.dir)
        threading.Thread(target=logs.notifier.run, daemon=True).start()
        log.info("Admin log alerts are ON (errors ping %s, summary every %s hours)", "you" if os.environ.get("VNAAATS_ADMIN_PING") else "@here", os.environ.get("VNAAATS_SUMMARY_HOURS", "6"))
    if not logs.token:
        log.info("Admin log viewer is OFF: set VNAAATS_ADMIN_TOKEN (16+ characters) in /etc/vnaaats.env to switch it on")
    ThreadingHTTPServer((host, port), make_handler(cache, store, api_key, web_dir if os.path.isdir(web_dir) else None, network, natrak, auth, cpdlc, queue, rcl, members, issuer_secret, roster, logs, closer, contactall)).serve_forever()


if __name__ == "__main__":
    main()
