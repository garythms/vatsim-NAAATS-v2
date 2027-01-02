"""
Automatic RCL REQ reminder.

A flight that is about to enter oceanic airspace and has not asked for clearance on natTrak is sent the standard
"please request oceanic clearance" message.  The message is typed into EuroScope by a controller's plugin (the same
"natmsg" command the FDD's RCL REQ > Send button uses), so one oceanic controller who is online with the plugin
(autotype=1) is picked as the sender.

A flight is due when ALL of these hold:
  * it is on VATSIM, moving (not parked), and not already handled by natTrak or tracked by an oceanic controller
  * no reminder has been sent to it yet (by hand or automatically)
  * and either its oceanic entry estimate is between MIN_LEAD_MINUTES and DUE_MINUTES away,
    or (no usable times) it is within DUE_NM of a fix on its route
  and it is NOT already inside, or through, oceanic airspace, and NOT closer than MIN_LEAD_MINUTES to its entry point: natTrak
  refuses a new request that late, and a flight past its entry point does not need one.

Reminders go out by themselves.  The first check follows the controller's connection (after a 60 second wait and the 10 second pop-up), then one is made
every SCAN_SECONDS (10 minutes); the flights that are due are collected and typed one at a time by the sending controller's EuroScope.
A flight that is closer than MIN_LEAD_MINUTES to its entry point with no request on natTrak is too late for a reminder: it is sent
once the automated message "you are less than 30 mins from your OEP, contact <this station> and obtain a voice clearance prior to
entry", and it goes on the "voice" list, which the FDD shows as a warning so the controller can act (ask domestic to get the
pilot's attention, or send Contact Me).
"""
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

import commands as commands_mod
import cpdlc as cpdlc_mod

log = logging.getLogger("vnaaats")

DUE_MINUTES = 60                # the reminder goes out from 60 minutes before the oceanic entry point (pilots may ask from 90, but the reminder is only for those who have left it late)
MIN_LEAD_MINUTES = 30          # closer than this the request is late: the pilot is told to use voice (natTrak itself takes none inside 20 minutes)
DUE_NM = 470                   # about 60 minutes at 470 knots: used only when a flight has no usable times
START_DELAY_SECONDS = 60       # after a controller opens a position nothing is sent for this long (the aircraft have time to settle and the controller to get ready), then the WARN_SECONDS pop-up, then a check every SCAN_SECONDS
SENDER_GAP_RESET = 600         # no oceanic controller online for this long = a new session: the wait and the baseline start again
TANGO_ROUTES = ("T9", "T290", "T213", "T13", "T16")   # Shanwick Tango routes (the south-east corner of the Shanwick OCA)
TANGO_SOUTH_LAT = 45.0         # south of this on a Tango route the flight has come out of Santa Maria: already in oceanic airspace
NO_RCL_DEPARTURES = ("BIKF", "LPAZ")   # leaving Keflavik or Santa Maria: the flight starts inside oceanic airspace, so no request is needed
OCA_WEST_LON = -53.0           # Gander OCA western edge / Shanwick OCA eastern edge, rounded outwards for a safe "inside" test
OCA_EAST_LON = -15.0
OCA_MIN_LAT = 43.0
OCA_MAX_LAT = 72.0
MIN_AIRBORNE_ALT = 10000       # feet: below this the flight is on the ground, taking off or still climbing out
MIN_GROUNDSPEED = 100          # knots: a parked or taxiing aircraft is not due
TICK_SECONDS = 10               # the longest wait between checks; a finished or released reminder wakes the loop, and the next reminder follows PACE_SECONDS after the last finished
POLLER_FRESH_SECONDS = 15      # a plugin that asked for commands this recently is "online"
RETRY_SECONDS = 300            # after a reminder was typed and the plugin said it worked, no second one is tried for this long
RETRY_FAIL_SECONDS = 60        # after a failure (EuroScope not in front, no answer) the next try comes this soon
MAX_TRIES = 5
INFLIGHT_SECONDS = 90          # the command is given this long to come back before we may queue it again
SCAN_SECONDS = 600             # the flights that are due are collected this often, then sent one after another
WARN_SECONDS = 10              # the sender is told this long before a batch starts typing, and can postpone it
POSTPONE_SECONDS = 300         # one press of "postpone" moves the next check this far
VOICE_HOLD_SECONDS = 6          # while the sender's TrackAudio says someone is talking (reported every 2 s), nothing is queued; the report counts for this long
VOICE_QUIET_SECONDS = 2         # and nothing is queued until the frequency has been quiet this long
MAX_PAUSE_MINUTES = 240
EST_RCL_SECONDS = 3             # rough time EuroScope needs for one RCL reminder (typed, then a rest): only used for the estimate on the start-up box
EST_CONTACT_SECONDS = 0.5       # and for one Contact Me (they go out together in one quick burst)
MAX_QUEUED_AT_ONCE = 25         # every reminder that is due goes to the plugin together (up to this many), which types them one after another in a single run
PACE_SECONDS = 2                # a reminder is typed no sooner than this after the one before it finished: EuroScope gets a rest between messages instead of a typed burst
STALL_SECONDS = 60            # released flights with nothing in flight and no progress for this long: the batch is abandoned
BY = "AUTO"
CONTACT_BY = "Auto contact me"


def entry_minutes_from_now(route_etas, now_utc_minute):
    """Minutes until the earliest estimate on the route (negative if it has passed). None if there are no times."""
    times = [t for t in str(route_etas or "").split() if re.fullmatch(r"\d{4}", t)]
    if not times:
        return None
    mins, prev, day = [], None, 0
    for t in times:                                        # unwrap midnight so the times form one run
        m = int(t[:2]) * 60 + int(t[2:])
        if prev is not None and m + day * 1440 < prev - 720:
            day += 1
        elif prev is not None and m + day * 1440 > prev + 720:
            day -= 1
        prev = m + day * 1440
        mins.append(prev)
    entry = min(mins) % 1440
    d = entry - now_utc_minute
    if d > 720:
        d -= 1440
    elif d < -720:
        d += 1440
    return d


def entry_info(route, etas, now_utc_minute):
    """(minutes until the oceanic entry estimate, the fix it is for, the time as HHMM) from a route and its fix times; Nones if no times."""
    fixes = str(route or "").split()
    toks = str(etas or "").split()
    best = None
    for i, t in enumerate(toks):
        if re.fullmatch(r"\d{4}", t):
            m = entry_minutes_from_now(t, now_utc_minute)
            if m is not None and (best is None or m < best[0]) and i < len(fixes):
                best = (m, fixes[i], t)
    if best is None:
        m = entry_minutes_from_now(etas, now_utc_minute)
        return (m, "", "") if m is not None else (None, "", "")
    return best


def oca_state(pos, eastbound):
    """'inside' (in the oceanic area between 53W and 15W), 'past' (through it, direction known) or 'before'. Unknown position = 'before'."""
    try:
        lat, lon = float(pos[0]), float(pos[1])
    except (TypeError, ValueError, IndexError):
        return "before"
    # Through it is judged by longitude alone: a flight that has come out of oceanic airspace and is descending into Florida, Iberia or Iceland is far
    # outside the latitude band of the area, and used to count as "before" (so it was reminded hours after it had left)
    if eastbound is True and lon > OCA_EAST_LON:
        return "past"
    if eastbound is False and lon < OCA_WEST_LON:
        return "past"
    if OCA_WEST_LON <= lon <= OCA_EAST_LON:
        # Between 53W and 15W the flight is over the ocean whatever its latitude: a flight that has dipped below 43N on its way to New York
        # (OTA620 at 43N040W, heading for 41N050W) or one over the Azores is not waiting to enter, and was being sent a reminder
        return "inside"
    return "before"


# Flights already talking to one of these oceanic centres are not ours to remind (Santa Maria, Bodo, Reykjavik, New York)
OTHER_OCEANIC = ("LPPO", "ENOB", "BIRD", "KZWY")

class RclAuto:
    def __init__(self, store, queue, network, natrak, distance_fn, oceanic_prefixes, now=time.time, start=True, nat_route_fn=None):
        self.store, self.queue, self.network, self.natrak = store, queue, network, natrak
        self.kinds = {}                   # position -> the kind of plugin that polls for it ("vatsys" = the vatSys bridge, "" = EuroScope)
        self.contact = None               # ContactAll: Contact Me goes out before the RCL reminders, in every round
        self.tmi_hook = None              # callable() -> the NAT TMI as 3 digits (or ""), for the reminder
        self.contact_hook = None          # callable(position, callsigns): tells pilots on telex quietly as well
        self.contacted = set()            # aircraft already sent Contact Me in this session (each is called once)
        self.confirm_first = True         # the first round of a session waits for the controller's Yes on the start-up box
        self.startup = "waiting"          # waiting (box shown or about to be) | hold (postponed) | go
        self.startup_hold = 0.0
        self.startup_lists = None         # {"rcl": [...], "contact": [...]} for the box
        self.paused_until = 0.0           # postponed by the controller: nothing is checked or queued until then (inf = until they press Run now)
        self.busy_at = {}                 # position -> when its TrackAudio last said someone was talking (the FDD reports it every 2 seconds)
        self.next_send = 0.0              # no reminder is queued before this time (PACE_SECONDS after the last one finished)
        self.wake = threading.Event()     # set when a reminder finishes or is released: the loop checks again at once instead of after TICK_SECONDS
        self.answered_logged = set()   # flights whose "answered" line is already in the history
        self.noreply_logged = set()
        self.distance_fn = distance_fn          # (route, (lat, lon)) -> nm to the nearest fix on the route, or None
        self.prefixes = tuple(oceanic_prefixes)
        self.now = now
        self.lock = threading.Lock()
        self.pollers = {}          # position callsign -> time its plugin last asked for commands
        self.inflight = {}         # flight callsign -> {"cid", "ts", "base", "sender"}
        self.cpdlc_rcl = None      # callsign -> True when the flight has sent an RCL request by CPDLC (set by the server)
        self.tries = {}            # flight callsign -> {"n": attempts, "next": earliest next try}
        self.nat_route_fn = nat_route_fn   # route -> True (it goes through the Gander or Shanwick area), False (it clearly does not), None (cannot tell)
        self.enabled = True
        self.contact_at_entry = False     # Settings option, off unless a controller switches it on: Contact Me goes out as each aircraft reaches the oceanic entry point
        self.last_error = ""
        self.typing = None                # what the plugin says about its typing run: {"me", "state", "done", "total", "ts", "since"}
        self.sender_since = None   # when an oceanic controller first came online in this session
        self.sender_last = 0.0     # last time one was seen online
        self.baselined = False
        self.baseline = set()      # flights already in/at the oceanic area when the session settled: never reminded
        self.scan_due = set()      # flights collected by the last scan that are still to be typed, one per tick
        self.scanned = False       # the first check of this session has been made
        self.scan_voice = set()    # the ones in scan_due that get the "under 30 minutes: contact the station for a voice clearance" message instead of the RCL reminder
        self.next_scan = 0.0       # the next scan happens from this time
        self.preview = 0           # flights that the next scan would send, kept up to date in the last WARN_SECONDS before it
        self.preview_seconds = 0.0 # about how long EuroScope will be busy typing them
        self.voice = []            # [{"callsign", "minutes"}]: under MIN_LEAD_MINUTES from oceanic entry with no request
        self.batch = {"total": 0, "done": 0, "failed": []}
        self.activity = 0.0        # last time a batch started, a reminder was queued, or the plugin reported back
        with self.store.lock:
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_auto (callsign TEXT PRIMARY KEY, ts REAL NOT NULL)")
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_voice (callsign TEXT PRIMARY KEY, ts REAL NOT NULL)")
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_history (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, callsign TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '')")
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_ack (callsign TEXT PRIMARY KEY, ts REAL NOT NULL, by TEXT NOT NULL DEFAULT '')")
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_setting (id INTEGER PRIMARY KEY CHECK (id = 1), on_ INTEGER NOT NULL)")
            row = self.store.db.execute("SELECT on_ FROM rcl_setting WHERE id=1").fetchone()
            self.store.db.execute("CREATE TABLE IF NOT EXISTS rcl_entry_setting (id INTEGER PRIMARY KEY CHECK (id = 1), on_ INTEGER NOT NULL)")
            erow = self.store.db.execute("SELECT on_ FROM rcl_entry_setting WHERE id=1").fetchone()
            self.store.db.commit()
        self.enabled = True if row is None else bool(row[0])
        self.contact_at_entry = False if erow is None else bool(erow[0])
        if start:
            threading.Thread(target=self.loop, daemon=True).start()

    # --- history (what happened to which aircraft, newest last; shown in the Auto RCL panel)
    def hist(self, cs, kind, detail=""):
        """kind: telex, telex-failed, answered, no-reply, message, sent, failed."""
        try:
            with self.store.lock:
                self.store.db.execute("INSERT INTO rcl_history (ts, callsign, kind, detail) VALUES (?, ?, ?, ?)", (self.now(), cs, kind, str(detail)[:160]))
                self.store.db.commit()
        except Exception:
            log.exception("could not record the auto RCL history")

    # --- the warning: a controller has to acknowledge each flight listed
    def acked(self):
        with self.store.lock:
            return {r[0] for r in self.store.db.execute("SELECT callsign FROM rcl_ack").fetchall()}

    def ack(self, cs, by):
        cs = str(cs or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
            return False
        with self.store.lock:
            self.store.db.execute("INSERT OR REPLACE INTO rcl_ack VALUES (?, ?, ?)", (cs, self.now(), str(by or "")[:30]))
            self.store.db.commit()
        self.hist(cs, "acknowledged", "warning acknowledged by %s" % by)
        self.voice = [v for v in self.voice if v["callsign"] != cs]
        return True

    def ack_all(self, by):
        """Acknowledge every flight currently listed in the warning (one history line for the lot)."""
        names = [v["callsign"] for v in self.voice]
        if not names:
            return 0
        with self.store.lock:
            for cs in names:
                self.store.db.execute("INSERT OR REPLACE INTO rcl_ack VALUES (?, ?, ?)", (cs, self.now(), str(by or "")[:30]))
            self.store.db.commit()
        self.hist(names[0], "acknowledged", "warning acknowledged by %s (%d flights: %s)" % (by, len(names), ", ".join(names)[:300]))
        self.voice = []
        return len(names)

    def history(self, limit=60):
        with self.store.lock:
            rows = self.store.db.execute("SELECT ts, callsign, kind, detail FROM rcl_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"ts": r[0], "callsign": r[1], "kind": r[2], "detail": r[3]} for r in rows]

    # --- settings
    def set_enabled(self, on):
        was = self.enabled
        self.enabled = bool(on)
        if not on:
            self.stop()
        elif not was:
            with self.lock:                                           # switched on: the usual "starting in 10 seconds" pop-up first (Postpone or Start now), not an instant burst
                self.next_scan = max(self.next_scan, self.now() + WARN_SECONDS)
                self.preview = 0
            self.wake.set()
        with self.store.lock:
            self.store.db.execute("INSERT OR REPLACE INTO rcl_setting VALUES (1, ?)", (1 if on else 0,))
            self.store.db.commit()

    def stop(self):
        """Abandon whatever is being sent: nothing more is typed, and a command the plugin has not collected is cancelled."""
        with self.lock:
            cids = [v["cid"] for v in self.inflight.values()]
            self.inflight, self.scan_due, self.scan_voice = {}, set(), set()
            self.batch = {"total": 0, "done": 0, "failed": []}
        for cid in cids:
            try:
                self.queue.done(cid, False, "cancelled")
            except Exception:
                log.exception("could not cancel RCL command %s", cid)
        # Contact Me and message commands this feature queued that are still waiting, or that the plugin has collected and not typed yet
        gone = self.queue.cancel(types=("contactme", "natmsg"), by_in=(CONTACT_BY, BY))
        with self.lock:
            for cs, typ in gone:
                if typ == "contactme":
                    self.contacted.discard(cs)                        # never sent: the next round may call it
        log.info("Auto RCL: sending stopped (%d in flight and %d queued messages cancelled)", len(cids), len(gone))

    def first_round_done(self):
        """True when the first batch of this session (the RCL reminders and voice messages) has been typed, or there is nothing to wait for
        (switched off, no oceanic controller online). Auto contact me waits for this so the two do not queue up in EuroScope together."""
        if not self.enabled or self.sender() is None:
            return True
        with self.lock:
            return self.scanned and not self.scan_due and not self.inflight

    def postpone(self):
        """The sender pressed "postpone" on the "starting in 10 seconds" pop-up: the next check moves 5 minutes later."""
        with self.lock:
            self.next_scan = max(self.next_scan, self.now()) + POSTPONE_SECONDS
            self.preview = 0
        log.info("Auto RCL: next check postponed %d minutes", POSTPONE_SECONDS // 60)

    def count_failed(self, cs):
        """A reminder is counted as failed once, and only when it is given up on (a retry that is still to come is not a failure yet). Needs the lock."""
        if cs not in self.batch["failed"]:
            self.batch["failed"].append(cs)

    def waiting_retry(self, cs):
        """True while a flight that failed is waiting for its next try (it is not 'sending' then). Needs the lock."""
        k = ("V:" + cs) if cs in self.scan_voice else cs
        tr = self.tries.get(k)
        return bool(tr) and self.now() < tr["next"] and tr["n"] < MAX_TRIES and cs not in self.inflight

    def housekeeping(self):
        """Runs every tick and before every status, whatever the settings: nothing may stay 'sending' for ever."""
        t = self.now()
        no_sender = self.sender() is None                   # (takes the lock itself)
        with self.lock:
            for cs in [c for c, v in self.inflight.items() if t - v["ts"] > INFLIGHT_SECONDS]:
                voice = bool(self.inflight[cs].get("voice"))
                del self.inflight[cs]                       # never came back; it may be tried again later
                self.last_error = "%s: no answer from EuroScope" % cs
                k = ("V:" + cs) if voice else cs
                if k in self.tries:
                    self.tries[k]["next"] = t + RETRY_FAIL_SECONDS
                if self.tries.get(k, {}).get("n", 0) >= MAX_TRIES:
                    self.scan_due.discard(cs)               # given up on: now it counts as failed
                    self.scan_voice.discard(cs)
                    self.count_failed(cs)
            gone = (not self.enabled) or no_sender
            if self.scan_due and not self.inflight and (gone or t - self.activity > 2 * SCAN_SECONDS):
                self.scan_due, self.scan_voice = set(), set()   # collected flights that will never be typed (sender left, switched off, stuck)
            if not self.scan_due and not self.inflight and self.batch["total"] and t - self.activity > 600:
                self.batch = {"total": 0, "done": 0, "failed": []}

    # --- who can send
    def note_poll(self, me, kind=""):
        me = (me or "").strip().upper()
        if me:
            with self.lock:
                self.pollers[me] = self.now()
                self.kinds[me] = str(kind or "").lower()

    def direct(self, sender):
        """True when this sender's plugin is the vatSys bridge: it sends the messages itself (no typing into EuroScope), so there is nothing to warn
        about or wait for: no start-up box and no countdown pop-up. Switch Auto RCL off to stop it."""
        with self.lock:
            return self.kinds.get((sender or "").upper(), "") == "vatsys"

    def sender(self):
        """The oceanic controller whose plugin will type the message, or None."""
        t = self.now()
        with self.lock:
            live = sorted(c for c, ts in self.pollers.items() if t - ts <= POLLER_FRESH_SECONDS and c.startswith(self.prefixes))
        return live[0] if live else None

    def scope(self):
        """Which traffic the online oceanic controller has to remind: "gander" (eastbound flights, which enter oceanic airspace through Gander OCA),
        "shanwick" (westbound flights, which enter through Shanwick OCA) or "all" (any other oceanic position, or no one online yet)."""
        sender = self.sender() or ""
        if sender.startswith(("CZQO", "CZQX")):
            return "gander"
        if sender.startswith("EGGX"):
            return "shanwick"
        return "all"

    @staticmethod
    def is_tango(rec):
        return str(rec.get("track", "")).upper() in TANGO_ROUTES

    def in_scope(self, rec):
        """False for a flight that goes the other way from the sender's OCA: a Gander controller has nothing to do with westbound traffic
        (it asks Shanwick), and a Shanwick controller none with eastbound. A flight whose direction is unknown is kept."""
        sc = self.scope()
        if self.is_tango(rec):
            return sc != "gander"                           # Tango routes are Shanwick's, and need a request in both directions
        d = rec.get("direction")
        if not isinstance(d, bool):
            return True
        return not ((sc == "gander" and d is False) or (sc == "shanwick" and d is True))

    def station_for(self, sender, rec):
        """The name the pilot is told to call. NAT_FSS covers both OCAs on one frequency, so it is Gander Radio for an eastbound flight and
        Shanwick Radio for a westbound one or a Tango route (a flight with no known direction keeps the position's own name)."""
        if str(sender).upper().startswith("NAT"):
            if self.is_tango(rec):
                return "Shanwick Radio"
            d = rec.get("direction")
            if isinstance(d, bool):
                return "Gander Radio" if d else "Shanwick Radio"
        return cpdlc_mod.station_display_name(sender) or sender

    def startup_answer(self, go):
        """The sender's Yes (go ahead with the first round) or Postpone (ask again in POSTPONE_SECONDS)."""
        with self.lock:
            if go:
                self.startup = "go"
                self.next_scan = 0.0
                self.preview = 0
            else:
                self.startup = "hold"
                self.startup_hold = self.now() + POSTPONE_SECONDS
        self.wake.set()
        log.info("Auto RCL: start-up box answered %s", "yes" if go else "postponed")

    def contact_waiting(self, sender):
        """How many Contact Me messages from this feature are still to be typed for this sender."""
        try:
            with self.queue.lock:
                return sum(1 for c in self.queue.items.values() if c["type"] == "contactme" and c["by"] == CONTACT_BY and c["target"] == (sender or "").upper() and c["state"] in ("pending", "delivered"))
        except Exception:
            return 0

    def contact_busy(self, sender):
        """True while Contact Me messages for this sender are still waiting to be typed: the RCL reminders follow them."""
        try:
            with self.queue.lock:
                return any(c["type"] == "contactme" and c["target"] == (sender or "").upper() and c["state"] in ("pending", "delivered") for c in self.queue.items.values())
        except Exception:
            return False

    def set_contact_at_entry(self, on):
        """The Settings option: send Contact Me as each aircraft reaches the oceanic entry point (off by default)."""
        with self.lock:
            self.contact_at_entry = bool(on)
        with self.store.lock:
            self.store.db.execute("INSERT INTO rcl_entry_setting (id, on_) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET on_=excluded.on_", (1 if on else 0,))
            self.store.db.commit()
        self.wake.set()

    def entry_round(self, sender):
        """The option above: Contact Me for the aircraft that have just entered the sender's airspace and have not been called yet."""
        if not (self.contact_at_entry and self.contact):
            return []
        calls = [c for c in self.contact.entering(sender) if c not in self.contacted]
        return self.contact_round(sender, calls) if calls else []

    def contact_round(self, sender, calls=None):
        """Queue Contact Me for the aircraft in the sender's airspace that have not been called yet (or for the given ones). Returns the callsigns."""
        if not self.contact:
            return []
        if calls is None:
            calls = [c for c in self.contact.aircraft(sender) if c not in self.contacted]
        text = cpdlc_mod.contact_me_text(self.network, sender)       # a controller who signed on under 5 minutes ago: "please wait 1-2 minutes"
        for cs in calls:
            self.queue.add(sender.upper(), "contactme", cs, {"text": text}, by=CONTACT_BY[:60])
            self.contacted.add(cs)
        if calls:
            log.info("Auto contact me: %d aircraft sent Contact Me via %s", len(calls), sender)
            self.activity = self.now()
            if self.contact_hook:
                try:
                    self.contact_hook(sender, calls)
                except Exception:
                    log.exception("Auto contact me telex failed")
        return calls

    def pause(self, minutes=None):
        """Postpone Auto RCL for this many minutes, or (None) until the controller presses Run now. Whatever is already being typed carries on."""
        with self.lock:
            if minutes is None:
                self.paused_until = float("inf")
            else:
                self.paused_until = self.now() + max(1, min(int(minutes), MAX_PAUSE_MINUTES)) * 60
            self.preview = 0
        log.info("Auto RCL: postponed %s", "until it is run by hand" if minutes is None else "for %d minutes" % int(minutes))

    def resume(self):
        """End a postponement: the usual 10 second pop-up, then the check."""
        with self.lock:
            self.paused_until = 0.0
            self.next_scan = self.now() + WARN_SECONDS
            self.preview = 0
        log.info("Auto RCL: postponement ended")

    def run_now(self):
        """Check now and send what is due, without waiting for the 10-minute check (ends a postponement)."""
        with self.lock:
            self.paused_until = 0.0
            self.next_scan = 0.0
            self.preview = 0
        self.wake.set()
        log.info("Auto RCL: run by hand")

    def set_radio_busy(self, position, busy):
        """The sender's FDD reports whether TrackAudio shows someone talking (a pilot, or the controller transmitting)."""
        pos = (position or "").upper()
        now = self.now()
        with self.lock:
            self.busy_at[pos] = now if busy else now - VOICE_HOLD_SECONDS + VOICE_QUIET_SECONDS     # quiet again: hold on for VOICE_QUIET_SECONDS more

    TYPING_FRESH_SECONDS = 20

    def typing_update(self, me, state, done=0, total=0):
        """The plugin's typing run reports in: state 0 = finished, 1 = waiting for the controller to stop using the mouse and keyboard,
        2 = typing. Returns True when it should hold on (someone is talking on the sender's frequency), so it pauses at the next message."""
        me = (me or "").upper()
        t = self.now()
        with self.lock:
            old = self.typing
            if state <= 0:
                self.typing = None
            else:
                since = old["since"] if old and old["me"] == me and old["state"] == state else t
                self.typing = {"me": me, "state": int(state), "done": int(done), "total": int(total), "ts": t, "since": since}
        return bool(me) and t < self.radio_busy_until(me)

    def typing_status(self):
        with self.lock:
            ty = self.typing
        if not ty or self.now() - ty["ts"] > self.TYPING_FRESH_SECONDS:
            return None
        return {"state": ty["state"], "done": ty["done"], "total": ty["total"], "seconds": int(self.now() - ty["since"]), "me": ty["me"]}

    def radio_busy_until(self, position):
        ts = self.busy_at.get((position or "").upper())
        return ts + VOICE_HOLD_SECONDS if ts else 0.0

    def message_body(self, cs, rec, sender, voice_kind, t):
        """The natmsg command body for one aircraft: who it is talking to, where it enters oceanic airspace and the NAT TMI go into the wording."""
        body = {"type": "natmsg", "callsign": cs, "auto": True}
        # Who is the pilot talking to? A domestic controller is told to stay with them; with nobody online they are told which oceanic station to call, where, and on what frequency
        body.update({"station": self.station_for(sender, rec), "freq": self.sender_freq(sender)})
        try:
            cm = self.network.comm_for(cs) if self.network and hasattr(self.network, "comm_for") else None
            if cm:
                body.update({"comm_kind": cm.get("kind", ""), "comm_by": cm.get("by", ""), "comm_freq": cm.get("freq", "")})
            now_dt2 = datetime.fromtimestamp(t, timezone.utc)
            fx = entry_info(rec.get("route", ""), rec.get("routeEtas", ""), now_dt2.hour * 60 + now_dt2.minute)[1]
            if fx:
                body["fix"] = str(fx).upper()
            if self.tmi_hook:
                body["tmi"] = str(self.tmi_hook() or "")
        except Exception:
            log.exception("Auto RCL: could not work out who %s is talking to", cs)
        if voice_kind:
            body["voice"] = True
        return body

    def previews(self, callsigns, sender):
        """{callsign: the message it would get now} for the start-up box (hover to read)."""
        out = {}
        t = self.now()
        for cs in callsigns:
            try:
                rec = self.store.get(cs) or next((f for f in (self.network.all() if self.network else []) if str(f.get("callsign", "")).upper() == cs), None)
                if not rec:
                    continue
                typ, _, args, err = commands_mod.clean_command(self.message_body(cs, rec, sender, False, t))
                if not err:
                    out[cs] = re.sub(r"^\.msg \S+ ", "", args.get("text", ""))
            except Exception:
                continue
        return out

    def status(self):
        self.housekeeping()
        with self.lock:
            n = len(self.inflight)
            batch = dict(self.batch)
            sending = len({c for c in self.scan_due if not self.waiting_retry(c)} | set(self.inflight))
        contact_left = self.contact_waiting(self.sender() or "")
        sending += contact_left
        wait = 0
        if self.sender_since is not None:
            wait = max(0, int(self.sender_since + START_DELAY_SECONDS - self.now()))
        sender = self.sender() or ""
        direct = self.direct(sender)                      # (takes the lock itself: ask before holding it)
        su = None
        with self.lock:
            lists = self.startup_lists
            if self.confirm_first and self.startup == "waiting" and lists and (lists["rcl"] or lists["contact"]) and not direct:
                su = {"ask": True, "rcl": list(lists["rcl"]), "contact": list(lists["contact"]), "previews": self.previews(list(lists["rcl"])[:40], sender),
                      "seconds": int(round(len(lists["rcl"]) * EST_RCL_SECONDS + len(lists["contact"]) * EST_CONTACT_SECONDS))}
        pu = self.paused_until
        paused = bool(pu) and self.now() < pu
        return {"startup": su or {"ask": False}, "paused": paused, "pausedSeconds": (max(0, int(pu - self.now())) if paused and pu != float("inf") else None),
                "radioBusy": bool(sender) and self.now() < self.radio_busy_until(sender),
                "on": self.enabled, "contactAtEntry": self.contact_at_entry, "sender": sender, "inflight": n, "error": self.last_error, "startsInSeconds": wait,
                "sending": sending, "batch": batch, "nextCheckSeconds": max(0, int(self.next_scan - self.now())) if self.enabled and sender else None,
                "startingInSeconds": (max(0, int(self.next_scan - self.now())) if (self.enabled and sender and not direct and self.preview > 0 and self.next_scan - self.now() <= WARN_SECONDS and not sending) else None),
                "startingCount": self.preview, "startingSeconds": int(round(self.preview_seconds)), "contactLeft": contact_left,
                "voice": list(self.voice), "typing": self.typing_status(), "history": self.history()}

    # --- the decision
    def already_sent(self, cs):
        with self.store.lock:
            return self.store.db.execute("SELECT 1 FROM rcl_auto WHERE callsign=?", (cs,)).fetchone() is not None

    def sender_freq(self, sender):
        """The frequency the sending controller is online on, e.g. "128.100", or "" when it is not known."""
        try:
            for c in list(getattr(self.network, "controllers", None) or []):
                if str(c.get("callsign", "")).upper() == str(sender).upper():
                    return "%.3f" % float(c.get("frequency", 0))
        except (TypeError, ValueError):
            pass
        return ""

    def voice_sent(self, cs):
        with self.store.lock:
            return self.store.db.execute("SELECT 1 FROM rcl_voice WHERE callsign=?", (cs,)).fetchone() is not None

    def due(self, rec, now_dt=None, late=False):
        """True when this flight should get the reminder now. With late=True: True when it is under MIN_LEAD_MINUTES from its entry
        point (still before it) with no request on natTrak, so it has to be dealt with by voice."""
        cs = str(rec.get("callsign", "")).upper()
        sent = rec.get("ntSent")
        if not cs or (not late and sent):
            return False                                    # reminded already
        if self.natrak and cs in self.natrak.by_callsign():
            return False
        if self.cpdlc_rcl and self.cpdlc_rcl(cs):
            return False                                    # it has already asked for its clearance by CPDLC: no reminder to send
        by = str(rec.get("trackedBy", "")).upper()
        if by and by.startswith(self.prefixes + ("NATTRAK",)):
            return False
        if self.network:
            if self.network.is_offline(cs):
                return False
            pos = self.network.position(cs)
            pilot = self.network.lookup_pilot(cs) or {}
        else:
            return False
        if not pos:
            return False                                    # not on the network feed: we cannot tell where it is
        gs = pilot.get("groundspeed")
        if isinstance(gs, (int, float)) and gs < MIN_GROUNDSPEED:
            return False
        alt = pilot.get("altitude")
        if isinstance(alt, (int, float)) and 0 < alt < MIN_AIRBORNE_ALT:
            return False                                    # still on the ground (the take-off run is faster than MIN_GROUNDSPEED) or just lifting off
        if cs in self.baseline and not late:
            return False
        try:
            cm = self.network.comm_for(cs) if hasattr(self.network, "comm_for") else None
        except Exception:
            cm = None
        if cm and str(cm.get("by", "")).upper().startswith(OTHER_OCEANIC):
            return False                                    # already with Santa Maria, Bodo, Reykjavik (BIRD) or New York oceanic: nothing for us to do
        if not self.in_scope(rec):
            return False                                    # the other direction: that OCA's controller deals with it
        if str(rec.get("departure", "")).upper() in NO_RCL_DEPARTURES:
            return False                                    # departs from Keflavik or Santa Maria: already inside oceanic airspace
        if self.nat_route_fn and not str(rec.get("track", "")).strip():
            try:
                goes = self.nat_route_fn(rec.get("route", ""))
            except Exception:
                goes = None
            if goes is False:
                return False                                # never enters the North Atlantic (New York, Caribbean, Bermuda, Santa Maria flights): no NAT clearance to ask for
        if self.is_tango(rec):
            if pos[0] < TANGO_SOUTH_LAT:
                return False                                # coming up from Santa Maria: already inside oceanic airspace
        elif oca_state(pos, rec.get("direction") if isinstance(rec.get("direction"), bool) else None) != "before":
            return False                                    # already inside, or through, the oceanic area: nothing to request
        now_dt = now_dt or datetime.fromtimestamp(self.now(), timezone.utc)
        m = entry_minutes_from_now(rec.get("routeEtas", ""), now_dt.hour * 60 + now_dt.minute)
        if late:
            return m is not None and 0 <= m < MIN_LEAD_MINUTES
        if m is not None:
            if m < MIN_LEAD_MINUTES:
                return False        # natTrak takes no new request inside the last 30 minutes before entry (and one already past entry, or through, needs none)
            if m <= DUE_MINUTES:
                return True
        d = self.distance_fn(rec.get("route", ""), pos)
        if d is None or d > DUE_NM:
            return False
        if m is None and isinstance(gs, (int, float)) and gs > 0 and d / gs * 60 < MIN_LEAD_MINUTES:
            return False            # no times on the flight: judge the 30 minutes from the distance and speed instead
        return True

    # --- the loop
    def candidates(self):
        seen, out = set(), []
        for rec in self.store.all_flights() + (self.network.all() if self.network else []):
            cs = str(rec.get("callsign", "")).upper()
            if cs and cs not in seen:
                seen.add(cs)
                out.append(rec)
        return out

    def take_baseline(self):
        """Flights already in the oceanic area, or inside the 20-minute no-new-request window, when the wait ends are marked
        as handled for this session so they are never reminded."""
        now_dt = datetime.fromtimestamp(self.now(), timezone.utc)
        for rec in self.candidates():
            cs = str(rec.get("callsign", "")).upper()
            pos = self.network.position(cs) if self.network and cs else None
            if not pos:
                continue
            direction = rec.get("direction") if isinstance(rec.get("direction"), bool) else None
            m = entry_minutes_from_now(rec.get("routeEtas", ""), now_dt.hour * 60 + now_dt.minute)
            if oca_state(pos, direction) != "before" or (m is not None and m < MIN_LEAD_MINUTES):
                self.baseline.add(cs)
        self.baselined = True
        log.info("Auto RCL baseline taken: %d flights already at/in the oceanic area will not be reminded", len(self.baseline))

    def refresh_voice(self):
        """The warning list: flights under MIN_LEAD_MINUTES from oceanic entry with no request on natTrak.  Kept up to date whether or
        not the automatic reminders are on and whether or not a sender is online."""
        t = self.now()
        hidden = self.store.dismissed_set() | self.acked()
        now_dt = datetime.fromtimestamp(t, timezone.utc)
        now_min = now_dt.hour * 60 + now_dt.minute
        voice = []
        try:
            for r in self.candidates():
                vcs = str(r.get("callsign", "")).upper()
                if vcs and vcs not in hidden and self.due(r, late=True):
                    voice.append({"callsign": vcs, "minutes": entry_info(r.get("route", ""), r.get("routeEtas", ""), now_min)[0]})
        except Exception:
            voice = []
        self.voice = sorted(voice, key=lambda v: (v["minutes"] is None, v["minutes"] if v["minutes"] is not None else 0, v["callsign"]))

    def tick(self):
        """Queue at most one reminder. Returns the callsign queued, or None."""
        self.housekeeping()
        try:
            self.refresh_voice()
        except Exception:
            log.exception("auto RCL warning list failed")
        if not self.enabled:
            return None
        sender = self.sender()
        t = self.now()
        if not sender:
            if self.sender_since is not None and t - self.sender_last > SENDER_GAP_RESET:
                self.sender_since, self.baselined, self.next_scan, self.scanned = None, False, 0.0, False      # the session ended: start fresh next time
                self.startup, self.startup_lists, self.contacted = "waiting", None, set()
            return None
        self.sender_last = t
        if self.sender_since is None:
            self.sender_since, self.baselined, self.baseline = t, False, set()
            self.next_scan = t + WARN_SECONDS + START_DELAY_SECONDS      # the first check follows the connection, after the 10 second pop-up
        if t - self.sender_since < START_DELAY_SECONDS:
            return None                                              # let the session settle first
        if not self.baselined:
            self.take_baseline()
        if self.confirm_first and self.startup != "go" and not self.direct(sender):
            if self.startup == "hold":
                if t < self.startup_hold:
                    self.preview = 0
                    return None
                self.startup = "waiting"
            hid = self.store.dismissed_set()
            rr = {}
            for rec in self.candidates():
                k = str(rec.get("callsign", "")).upper()
                if k and k not in rr:
                    rr[k] = rec
            ac = self.acked()
            f, v = set(), set()
            for cs, rec in rr.items():
                if cs in hid or not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                    continue
                if not self.already_sent(cs) and self.due(rec):
                    f.add(cs)
                elif cs not in ac and not self.voice_sent(cs) and self.due(rec, late=True):
                    v.add(cs)
            cl = [c for c in (self.contact.aircraft(sender) if self.contact else []) if c not in self.contacted]
            with self.lock:
                self.startup_lists = {"rcl": sorted(f | v), "contact": cl}
            if not (f or v or cl):
                self.startup = "go"                                 # nothing to send now: no question to ask
            else:
                self.preview = 0
                return None                                         # the start-up box is on the sender's screen
        if self.paused_until:
            if t < self.paused_until:
                self.preview = 0
                return None                                          # postponed by the controller
            self.paused_until = 0.0
            self.next_scan = max(self.next_scan, t + WARN_SECONDS)   # a timed postponement is over: the usual 10 second pop-up, then the check
        try:
            self.entry_round(sender)                                 # only when the Settings option is on: Contact Me to aircraft that have just entered
        except Exception:
            log.exception("contact me at entry failed")
        hidden = self.store.dismissed_set()
        recs = {}
        for rec in self.candidates():
            rcs = str(rec.get("callsign", "")).upper()
            if rcs and rcs not in recs:
                recs[rcs] = rec
        def collect():
            """(flights that get the RCL reminder, flights under 30 minutes out that get the voice-clearance message)"""
            found, voice = set(), set()
            for cs, rec in recs.items():
                if cs in hidden or not re.fullmatch(r"[A-Z0-9]{2,8}", cs):
                    continue
                if not self.already_sent(cs) and self.due(rec):
                    found.add(cs)
                elif cs not in acked and not self.voice_sent(cs) and self.due(rec, late=True):
                    voice.add(cs)
            return found, voice
        acked = self.acked()
        if t < self.next_scan and self.next_scan - t <= WARN_SECONDS + TICK_SECONDS:
            a, b = collect()
            nc = len([c for c in self.contact.aircraft(sender) if c not in self.contacted]) if self.contact else 0
            self.preview = len(a) + len(b) + nc                           # the sender's "starting in 10 seconds" pop-up shows only when there is something to send
            self.preview_seconds = (len(a) + len(b)) * EST_RCL_SECONDS + nc * EST_CONTACT_SECONDS
        elif t < self.next_scan:
            self.preview = 0
        if t >= self.next_scan:                                     # the 10-minute check: collect everything that is due now
            self.next_scan = t + SCAN_SECONDS
            self.preview = 0
            if not self.scanned:
                self.contact_round(sender)                           # Contact Me to everyone already inside: the first round of a session only
            self.scanned = True
            found, voice = collect()
            with self.lock:
                self.scan_due |= found | voice
                self.scan_voice |= voice
            if found or voice:
                self.batch = {"total": len(found) + len(voice), "done": 0, "failed": []}
                self.activity = t
                log.info("Auto RCL: %d flights due for the reminder, %d under 30 minutes out for the voice message, sending", len(found), len(voice))
        to_send = []
        for cs in sorted(self.scan_due):
            rec = recs.get(cs)
            voice_kind = cs in self.scan_voice
            tkey = ("V:" + cs) if voice_kind else cs
            with self.lock:
                if cs in self.inflight:
                    continue
                tr = self.tries.get(tkey, {"n": 0, "next": 0})
                exhausted = tr["n"] >= MAX_TRIES
            if voice_kind:
                gone = rec is None or exhausted or cs in hidden or cs in acked or self.voice_sent(cs) or not self.due(rec, late=True)
            else:
                gone = rec is None or exhausted or cs in hidden or self.already_sent(cs) or not self.due(rec)
            if gone:
                self.scan_due.discard(cs)                           # no longer due, already messaged or given up on
                self.scan_voice.discard(cs)
                continue
            if t < tr["next"]:
                continue
            to_send.append((cs, rec, tr, voice_kind, tkey))
        if to_send and self.contact_busy(sender):
            return None                                              # Contact Me goes first: the reminders follow when those are typed
        if to_send and t < self.next_send:
            return None                                              # pace the messages: the next one waits its turn
        if to_send and t < self.radio_busy_until(sender):
            return None                                              # somebody is talking on the sender's TrackAudio: wait until it is quiet
        queued = None
        for cs, rec, tr, voice_kind, tkey in to_send[:MAX_QUEUED_AT_ONCE]:
            body = self.message_body(cs, rec, sender, voice_kind, t)
            typ, _, args, err = commands_mod.clean_command(body)
            if err:
                continue
            cid = self.queue.add(sender, typ, cs, args, by=BY)
            self.activity = t
            with self.lock:
                self.inflight[cs] = {"cid": cid, "ts": t, "base": rec, "sender": sender, "voice": voice_kind}
                self.tries[tkey] = {"n": tr["n"] + 1, "next": t + RETRY_SECONDS}
            self.hist(cs, "message", ("Voice clearance message queued on %s" if voice_kind else "EuroScope message queued on %s") % sender)
            log.info("Auto RCL %s queued for %s via %s", "voice message" if voice_kind else "REQ", cs, sender)
            queued = cs                                              # all of them go in the same poll: the plugin types them in one run, back to back
        return queued

    def done(self, cmd, ok, msg=""):
        """Called when the plugin reports back on one of our commands (cmd is the finished queue item)."""
        cs = str(cmd.get("callsign", "")).upper()
        self.activity = self.now()
        self.next_send = self.activity + PACE_SECONDS
        with self.lock:
            info = self.inflight.pop(cs, None)
            voice = bool(info and info.get("voice"))
            if info:
                if ok:
                    self.scan_due.discard(cs)
                    self.scan_voice.discard(cs)
                    self.batch["done"] += 1
                else:
                    k = ("V:" + cs) if voice else cs
                    if self.tries.get(k, {}).get("n", 0) >= MAX_TRIES:
                        self.scan_due.discard(cs)
                        self.scan_voice.discard(cs)
                        self.count_failed(cs)
        if not info:
            return
        self.wake.set()                                     # the next waiting reminder follows after PACE_SECONDS
        if ok:
            with self.store.lock:
                self.store.db.execute("INSERT OR REPLACE INTO %s VALUES (?, ?)" % ("rcl_voice" if voice else "rcl_auto"), (cs, self.now()))
                self.store.db.commit()
            if not voice:
                self.store.mark_nt(cs, "Auto RCL REQ", True, info.get("base"))
            self.last_error = ""
            self.hist(cs, "sent", "voice clearance message typed in EuroScope" if voice else "RCL REQ message typed in EuroScope")
            log.info("Auto RCL %s sent to %s", "voice message" if voice else "REQ", cs)
        else:
            self.last_error = "%s: %s" % (cs, (msg or "failed")[:120])
            with self.lock:
                k = ("V:" + cs) if voice else cs
                if k in self.tries:
                    self.tries[k]["next"] = self.now() + RETRY_FAIL_SECONDS      # try again soon, not in five minutes
            self.hist(cs, "failed", (msg or "failed")[:120])
            log.warning("Auto RCL %s for %s failed: %s", "voice message" if voice else "REQ", cs, msg)

    def purge(self):
        with self.store.lock:
            self.store.db.execute("DELETE FROM rcl_auto WHERE ts < ?", (self.now() - 3 * 86400,))
            self.store.db.execute("DELETE FROM rcl_voice WHERE ts < ?", (self.now() - 3 * 86400,))
            self.store.db.execute("DELETE FROM rcl_history WHERE ts < ?", (self.now() - 2 * 86400,))
            self.store.db.execute("DELETE FROM rcl_ack WHERE ts < ?", (self.now() - 12 * 3600,))
            self.store.db.commit()

    def loop(self):
        n = 0
        while True:
            try:
                self.tick()
                n += 1
                if n % 360 == 0:
                    self.purge()
            except Exception:
                log.exception("auto RCL check failed")
            wait = TICK_SECONDS
            to_scan = self.next_scan - self.now()
            if 0 < to_scan < wait:
                wait = to_scan + 0.2                                  # wake up when the check is due, so the pop-up countdown is true
            snd = self.sender()
            to_quiet = (self.radio_busy_until(snd) - self.now()) if snd else 0
            if 0 < to_quiet < wait:
                wait = to_quiet + 0.2
            if self.contact_busy(snd or ""):
                wait = min(wait, 2)
            to_pace = self.next_send - self.now()
            if 0 < to_pace < wait:
                wait = to_pace + 0.2                                  # the next paced message goes out as soon as its turn comes
            self.wake.wait(wait)
            self.wake.clear()
