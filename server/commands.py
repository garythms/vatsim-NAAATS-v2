"""
Commands from the flight data display to a controller's EuroScope plugin.

A web page cannot talk to EuroScope, so the FDD puts a command in this queue (addressed to the controller's
position callsign, e.g. CZQO_CTR) and that controller's plugin collects it with /PluginCommands a few seconds later,
carries it out, and reports the result with /PluginCommandDone.  The FDD watches the result with /cmd/status.

Commands: track (start tracking + clearance, with level / Mach / SELCAL), untrack, transfer (handoff to a controller).
(EuroScope's own dot commands .selcal / .contactme / .wallop cannot be run by a plugin; the FDD copies them instead. .selcal and .contactme act on the selected aircraft, so the plugin selects it first.)
"""
import re
import threading
import time

TYPES = ("track", "untrack", "transfer", "selcal", "contactme", "natmsg", "planget", "planset", "routeset", "highlight", "takeover", "chatmsg")   # planget/planset/selcal/contactme/natmsg are typed into EuroScope by the plugin (autotype=1)
TTL_SECONDS = 60           # an unclaimed command is dropped after this (old clicks must not fire minutes later)
KEEP_SECONDS = 600         # finished commands stay readable this long
SELCAL_OK = re.compile(r"[A-Z0-9]{4}")   # VATSIM pilots can use any four letters or numbers
CALLSIGN_OK = re.compile(r"[A-Z0-9_\-]{2,12}")


def relief_finish(job):
    """What to do with the relieved controller's CPDLC station once every aircraft of a relief has been settled:
    "stop" (everything moved: log them off), "partial" (only part of the sector moved: they still have aircraft, stay on)
    or "failed" (some did not move: stay on for those)."""
    if not job:
        return ""
    if job.get("failed"):
        return "failed"
    return "partial" if job.get("partial") else "stop"


def relief_text(station):
    """The uplink for a relief: the controller on this position has changed, so the pilot logs off and logs on again to the new station
    (its CPDLC station code, e.g. NATX). Hoppie-safe characters only."""
    code = re.sub(r"[^A-Z0-9]", "", str(station or "").upper()) or "THE NEW STATION"
    return "THERE HAS BEEN A CONTROLLER CHANGE ON THIS CONTROLLING POSITION AND THEREFORE TO CONTINUE TO USE CPDLC YOU ARE REQUIRED TO LOGOFF AND LOG BACK ONTO THE STATION %s - THANK YOU" % code

NATMSG = ("Hello, you will soon be entering oceanic airspace. Please send your oceanic clearance request (RCL) by CPDLC, or via nattrak.vatsim.net, "
          "between 90 and 30 minutes before your oceanic entry point, and include the highest level you can accept (MAX FL). Squawk 2000 within 10 mins after the oceanic entry point.")

# The Auto RCL version: says it is automated and points to the website. The RCL REQ button on the FDD sends this one too, so a pilot gets the same message either way
NATMSG_HEAD = ("*THIS IS AN AUTOMATED MESSAGE* - Your flight plan has you entering the NAT Oceanic Airspace. "
               "You are required to send a request for oceanic clearance (RCL), between 90 and 30 minutes before your oceanic entry point. "
               "Include in this request the highest flight level you can accept (MAX FL). "
               "This can be sent via CPDLC, or via nattrak.vatsim.net. "
               "Set Squawk 2000 within 10 mins after the oceanic entry point. ")
def natmsg_head(fix="", tmi=""):
    """NATMSG_HEAD made for this aircraft: names its oceanic entry point and gives the NAT TMI, when known."""
    h = NATMSG_HEAD
    at = " at " + fix if re.fullmatch(r"[A-Z0-9]{2,7}", fix or "") else ""
    h = h.replace("entering the NAT Oceanic Airspace. ", "entering the NAT Oceanic Airspace" + at + ". ", 1)
    if re.fullmatch(r"\d{3}", tmi or ""):
        h = h.replace("This can be sent via CPDLC", "The current NAT TMI is " + tmi + ". This can be sent via CPDLC", 1)
    return h


NATMSG_FOOT = "Further details and assistance can be found at https://ganderoceanic.ca/"
# When we do not know who the pilot is talking to, both cases are explained
CONTACT_GENERIC = ("If you are on UNICOM, contact the oceanic controller at the oceanic entry point with your Callsign only on first contact. "
                   "If you are with a domestic controller, remain with them and wait until they hand you over before contacting oceanic. ")
NATMSG_AUTO = NATMSG_HEAD + CONTACT_GENERIC + NATMSG_FOOT


# Domestic controllers that hand aircraft over to oceanic (by callsign start). Any other domestic controller does not, so its pilots are not told to wait for a handoff to oceanic
HANDOFF_OCEANIC = re.compile(r"(MONCTON|CZQM|GANDER|CZQX|MONTREAL|CZUL|SHANNON|EISN|MADRID|LECM|BREST|LFRR|SCOTTISH|EGPX|LON(?:DON)?_W|EGTT_W)", re.I)


def hands_off_to_oceanic(callsign):
    return bool(HANDOFF_OCEANIC.match(callsign or ""))


def contact_tail(comm_kind, comm_by, comm_freq, station, freq, fix):
    """The "who to talk to" sentence, made for this aircraft when we know who it is talking to (from its tuned frequencies):
    with a domestic controller online it stays with them; with nobody it is told to call the oceanic station at its entry point."""
    if comm_kind == "domestic" and re.fullmatch(r"[A-Za-z0-9_]{3,20}", comm_by or ""):
        f = " on " + comm_freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", comm_freq or "") else ""
        if not hands_off_to_oceanic(comm_by):
            if STATION_OK.fullmatch(station or ""):
                of = " on " + freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq or "") and freq != "199.998" else ""
                at = " at " + fix if re.fullmatch(r"[A-Z0-9]{2,7}", fix or "") else " at the oceanic entry point"
                return "You are with %s%s: do not leave the domestic frequency until advised by the domestic controller. If sent to UNICOM before reaching your Oceanic Entry Point, contact %s%s%s. " % (comm_by.replace("_", " "), f, station, at, of)
            return CONTACT_GENERIC
        if STATION_OK.fullmatch(station or ""):
            of = " on " + freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq or "") and freq != "199.998" else ""
            return "You are with %s%s: remain with them until advised by ATC to contact %s%s. " % (comm_by.replace("_", " "), f, station, of)
        return "You are with %s%s: remain with them until they advise you to contact oceanic. " % (comm_by.replace("_", " "), f)
    if comm_kind in ("unicom", "none") and STATION_OK.fullmatch(station or ""):
        f = " on " + freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq or "") and freq != "199.998" else ""
        at = " at " + fix if re.fullmatch(r"[A-Z0-9]{2,7}", fix or "") else " at the oceanic entry point"
        return "There is no domestic controller online for you, so contact %s%s%s with your Callsign only on first contact. " % (station, f, at)
    return CONTACT_GENERIC


# Auto RCL, for a flight that is already under 30 minutes from its oceanic entry point with no request: it has to get its clearance by voice
def voice_head(body):
    fx = str(body.get("fix", "")).upper()
    h = VOICEMSG_HEAD
    return h.replace("(OEP). ", "(OEP) " + fx + ". ", 1) if re.fullmatch(r"[A-Z0-9]{2,7}", fx) else h


VOICEMSG_HEAD = "*THIS IS AN AUTOMATED MESSAGE* - You are currently less than 30 mins from your Oceanic Entry Point (OEP). "
VOICEMSG_AUTO = (VOICEMSG_HEAD + "You are required to contact %s%s and obtain a voice clearance prior to entry. ")
STATION_OK = re.compile(r"[A-Za-z0-9 _.\-]{1,40}")


def contact_tail_for(body, station, freq):
    return contact_tail(str(body.get("comm_kind", "")), str(body.get("comm_by", "")), str(body.get("comm_freq", "")), station, freq, str(body.get("fix", "")).upper())


PLAN_ICAO = re.compile(r"[A-Z0-9]{3,4}")
PLAN_AC = re.compile(r"[A-Z0-9/\-]{1,30}")
PLAN_ROUTE = re.compile(r"[A-Z0-9/ ._+\-]{0,1500}")
PLAN_REMARKS = re.compile(r"[ -~]{0,500}")      # printable ASCII only


def clean_plan(p):
    """Check the flight plan fields sent by the FDD edit window. Returns (plan dict, error)."""
    if not isinstance(p, dict):
        return None, "no flight plan sent"
    out = {}
    plan_type = str(p.get("planType", "I")).strip().upper()
    if plan_type not in ("I", "V"):
        return None, "flight rules must be IFR or VFR"
    out["planType"] = plan_type
    ac = str(p.get("acInfo", "")).strip().upper()
    if not PLAN_AC.fullmatch(ac):
        return None, "aircraft data looks like H/B77W/L (equipment letters allowed)"
    out["acInfo"] = ac
    for key, label, optional in (("origin", "departure airport", False), ("dest", "destination airport", False), ("alternate", "alternate airport", True)):
        v = str(p.get(key, "")).strip().upper()
        if v == "" and optional:
            out[key] = ""
            continue
        if not PLAN_ICAO.fullmatch(v):
            return None, "%s must be an airport code like EGLL" % label
        out[key] = v
    nums = (("tas", 0, 999, "TAS"), ("alt", 0, 60000, "altitude (feet)"), ("enrouteH", 0, 99, "enroute hours"), ("enrouteM", 0, 59, "enroute minutes"),
            ("fuelH", 0, 99, "fuel hours"), ("fuelM", 0, 59, "fuel minutes"))
    for key, lo, hi, label in nums:
        try:
            v = int(str(p.get(key, 0)).strip() or 0)
        except ValueError:
            return None, "%s must be a number" % label
        if not lo <= v <= hi:
            return None, "%s must be %d to %d" % (label, lo, hi)
        out[key] = v
    etd = str(p.get("etd", "")).strip()
    if not re.fullmatch(r"([01]\d|2[0-3])[0-5]\d", etd):
        return None, "departure time is four digits, for example 1435"
    out["etd"] = etd
    route = str(p.get("route", "")).strip().upper()
    if not PLAN_ROUTE.fullmatch(route):
        return None, "the route has characters that are not allowed (letters, numbers, / . + - and spaces)"
    out["route"] = route
    remarks = str(p.get("remarks", ""))
    if not PLAN_REMARKS.fullmatch(remarks):
        return None, "remarks may only use normal keyboard characters (max 500)"
    out["remarks"] = remarks
    return out, None


def clean_command(body):
    """Check a command from the FDD. Returns (type, callsign, args, error)."""
    typ = str(body.get("type", "")).lower()
    if typ not in TYPES:
        return None, None, None, "unknown command"
    cs = str(body.get("callsign", "")).strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
        return None, None, None, "bad callsign"
    args = {}
    if typ == "track":
        raw_level = str(body.get("level", "")).strip()
        raw_mach = str(body.get("mach", "")).strip()
        try:
            level = int(raw_level) if raw_level else 0               # blank = leave it as it is (0 = not given)
            mach = (int(raw_mach.lstrip("Mm.").lstrip("0") or 0) if raw_mach else 0)
        except ValueError:
            return None, None, None, "level and Mach must be numbers"
        if raw_level and not 1 <= level <= 999:
            return None, None, None, "level must be 1-999 (e.g. 350)"
        if raw_mach and not 1 <= mach <= 299:
            return None, None, None, "Mach must be e.g. 84 for M0.84"
        sel = re.sub(r"[-\s]", "", str(body.get("selcal", "")).upper())
        if sel and not SELCAL_OK.fullmatch(sel):
            return None, None, None, "SELCAL must be exactly 4 letters or numbers, like ABCD or AB12"
        args = {"level": level, "mach": mach, "selcal": sel}
    elif typ == "transfer":
        target = str(body.get("target", "")).strip().upper()
        if not CALLSIGN_OK.fullmatch(target):
            return None, None, None, "choose a controller to transfer to"
        freq = str(body.get("freq", "")).strip()
        args = {"target": target, "freq": freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq) else ""}
    elif typ == "selcal":
        sel = re.sub(r"[-\s]", "", str(body.get("selcal", "")).upper())
        if not SELCAL_OK.fullmatch(sel):
            return None, None, None, "SELCAL must be exactly 4 letters or numbers, like ABCD or AB12"
        args = {"text": ".selcal " + sel}
    elif typ == "contactme":
        args = {"text": ".contactme"}        # EuroScope's .contactme takes no callsign: it acts on the selected aircraft (the plugin selects it first)
    elif typ == "natmsg":
        station = str(body.get("station", "")).strip()
        if body.get("voice") and STATION_OK.fullmatch(station):
            freq = str(body.get("freq", "")).strip()
            vf = " on " + freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq) and freq != "199.998" else ""
            dom = str(body.get("comm_by", ""))
            if str(body.get("comm_kind", "")) == "domestic" and re.fullmatch(r"[A-Za-z0-9_]{3,20}", dom):
                # with a domestic controller: call oceanic only after asking them for the frequency change
                args = {"text": ".msg " + cs + " " + voice_head(body) + "You are requested to contact %s%s to obtain a voice clearance prior to entry, however please ask %s for a frequency change first before calling." % (station, vf, dom.replace("_", " "))}
                return typ, cs, args, None
            if str(body.get("comm_kind", "")) in ("unicom", "none") and STATION_OK.fullmatch(station):
                fx = str(body.get("fix", "")).upper()
                at = fx if re.fullmatch(r"[A-Z0-9]{2,7}", fx) else "your oceanic entry point"
                args = {"text": ".msg " + cs + " " + voice_head(body) + "There is no domestic controller online for you. You are required to contact %s%s at %s and obtain a voice clearance prior to entry, with your Callsign only on first contact." % (station, vf, at)}
                return typ, cs, args, None
            tail = contact_tail_for(body, station, freq)
            if tail == CONTACT_GENERIC:
                tail = "If you are with a domestic controller, remain with them and wait until they hand you over before contacting oceanic. If you are on UNICOM, contact them now."
            args = {"text": ".msg " + cs + " " + voice_head(body) + VOICEMSG_AUTO[len(VOICEMSG_HEAD):] % (station, " on " + freq if re.fullmatch(r"1[0-3]\d\.\d{1,3}", freq) and freq != "199.998" else "") + tail.strip()}
        else:
            args = {"text": ".msg " + cs + " " + natmsg_head(str(body.get("fix", "")).upper(), str(body.get("tmi", ""))) + contact_tail_for(body, str(body.get("station", "")).strip(), str(body.get("freq", "")).strip()) + NATMSG_FOOT}
    elif typ == "chatmsg":                   # a reply typed on the FDD strip: a private message to the pilot (EuroScope types .msg; vatSys sends it directly)
        raw = str(body.get("text", ""))
        txt = " ".join("".join(ch for ch in raw if ch >= " " and ch != "\x7f").split())
        if not txt:
            return None, None, None, "type a message first"
        if len(txt) > 400 or any(ch < " " or ch == "\x7f" for ch in raw.strip()):
            return None, None, None, "the message is too long (400 characters) or has characters that cannot be sent"
        via = "radio" if str(body.get("via", "")).lower() == "radio" or cs == "FREQ" else "pm"
        args = {"text": "" if cs == "FREQ" else ".msg " + cs + " " + txt, "chat": txt, "via": via}     # FREQ: a message to the whole frequency, not to a pilot   # via radio: text on the frequency (vatSys bridge only; EuroScope sends it privately)
    elif typ in ("planget", "highlight", "takeover"):      # highlight: the plugin circles the aircraft in white for a few seconds
        args = {}
    elif typ == "routeset":                  # only the route: the FDD route edit, passed to the controller tracking the aircraft so EuroScope has it too
        route = " ".join(str(body.get("route", "")).upper().split())
        if not route or not PLAN_ROUTE.fullmatch(route):
            return None, None, None, "route is empty or has characters that are not allowed"
        args = {"text": route}
    elif typ == "planset":
        plan, err = clean_plan(body.get("plan"))
        if err:
            return None, None, None, err
        args = {"plan": plan}
    return typ, cs, args, None


class CommandQueue:
    def __init__(self, now=time.time):
        self.now = now
        self.lock = threading.Lock()
        self.items = {}          # id -> dict
        self.next_id = 1
        self.cancelled = {}      # position callsign -> ids of commands the plugin already collected that must not be typed after all (handed out once)

    def _clean(self):
        t = self.now()
        for i in [i for i, c in self.items.items()
                  if (c["state"] == "pending" and t - c["ts"] > TTL_SECONDS) or t - c["ts"] > KEEP_SECONDS + TTL_SECONDS]:
            del self.items[i]

    def add(self, target, typ, callsign, args, by=""):
        with self.lock:
            self._clean()
            cid = self.next_id
            self.next_id += 1
            self.items[cid] = {"id": cid, "target": target.upper(), "type": typ, "callsign": callsign, "args": args,
                               "by": by, "state": "pending", "msg": "", "ts": self.now()}
            return cid

    def cancel(self, types=None, by_in=None, target=None):
        """Cancel commands that have not finished (Stop on Auto RCL). A command nobody has collected is simply dropped; one the plugin already has is
        also listed for its plugin (as a "cancel" command, once) so it stops typing it. Returns [(callsign, type)] of what was cancelled."""
        out = []
        with self.lock:
            for c in self.items.values():
                if c["state"] not in ("pending", "delivered"):
                    continue
                if (types and c["type"] not in types) or (by_in and c["by"] not in by_in) or (target and c["target"] != target.upper()):
                    continue
                if c["state"] == "delivered":
                    self.cancelled.setdefault(c["target"], []).append(c["id"])
                c["state"], c["msg"] = "failed", "cancelled"
                out.append((c["callsign"], c["type"]))
        return out

    def pending_for(self, me):
        """Commands addressed to this controller callsign; they are marked delivered so they are handed out once."""
        out = []
        with self.lock:
            self._clean()
            for cid in self.cancelled.pop((me or "").upper(), []):
                out.append({"id": cid, "type": "cancel", "callsign": "", "args": {}, "by": ""})
            for c in self.items.values():
                if c["state"] == "pending" and c["target"] == (me or "").upper():
                    c["state"] = "delivered"
                    c["delivered_ts"] = self.now()
                    out.append({"id": c["id"], "type": c["type"], "callsign": c["callsign"], "args": c["args"], "by": c["by"]})
        return out

    def done(self, cid, ok, msg=""):
        """Plugin result. Returns the command (for follow-up actions) or None."""
        with self.lock:
            c = self.items.get(cid)
            if not c or c["state"] not in ("delivered", "pending"):
                return None
            c["state"] = "ok" if ok else "failed"
            c["msg"] = (msg or "")[:(6000 if c["type"] == "planget" else 200)]    # planget carries the whole flight plan as JSON
            return dict(c)

    def status(self, cid):
        with self.lock:
            c = self.items.get(cid)
            if not c:
                return None
            state = c["state"]
            if state == "pending" and self.now() - c["ts"] > 20:
                state = "waiting"          # nobody has collected it: the plugin is not running / not that callsign
            return {"id": cid, "state": state, "msg": c["msg"], "type": c["type"], "callsign": c["callsign"]}
