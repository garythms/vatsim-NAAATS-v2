"""Who is talking on a controller's frequencies, as reported by the vatSys bridge.

The FDD shows radio receive (the talker box, the Last RX list, F3) from TrackAudio. A controller who uses vatSys's own voice
has no TrackAudio, so the bridge reports what vatSys hears and this module keeps it for the FDD to read.

Pure logic: no network, no clock of its own (the caller passes the time), so it is easy to test.
"""
import re
import threading

STALE_SECONDS = 10        # no report for this long (bridge closed, vatSys frozen): nobody is talking any more
HISTORY_MAX = 50
MAX_TALKERS = 8           # callsigns heard at once on one position: anything more is noise
CALLSIGN = re.compile(r"[A-Z0-9_\-]{1,12}")


def clean_callsigns(raw, limit=MAX_TALKERS):
    """'baw1, dlh2' or a list -> ['BAW1', 'DLH2'] (upper case, valid characters, no repeats, at most `limit`)."""
    if isinstance(raw, str):
        raw = raw.split(",")
    out = []
    for c in raw or []:
        c = re.sub(r"[^A-Z0-9_\-]", "", str(c).upper())[:12]
        if c and CALLSIGN.fullmatch(c) and c not in out:
            out.append(c)
        if len(out) >= limit:
            break
    return out


def clean_freq(raw):
    """'123.450' or 123450000 (Hz) -> '123.450'. '' when it does not look like a frequency."""
    try:
        n = float(raw)
    except (TypeError, ValueError):
        return ""
    if n > 1e6:                    # Hz
        n = n / 1e6
    elif n > 1000:                 # kHz
        n = n / 1e3
    return "%.3f" % n if 100 <= n <= 140 else ""


class RadioRx:
    def __init__(self):
        self.lock = threading.Lock()
        self.pos = {}          # position -> {"talking": {who: {"freq", "since"}}, "updated": t, "history": [..]}

    def report(self, me, talkers, now):
        """talkers: [{"who": "BAW1", "freq": "123.450"}, ...] heard right now. Returns True when anybody is talking."""
        me = (me or "").upper()
        cur = {}
        for t in talkers or []:
            who = clean_callsigns([t.get("who", "")], 1)
            if who:
                cur[who[0]] = clean_freq(t.get("freq", ""))
        with self.lock:
            st = self.pos.setdefault(me, {"talking": {}, "updated": now, "history": []})
            # someone who was talking and is not now: into the history
            for who, v in list(st["talking"].items()):
                if who not in cur:
                    st["history"].insert(0, {"who": who, "freq": v["freq"], "ts": v["since"], "secs": max(1, int(round(now - v["since"])))})
                    del st["talking"][who]
            del st["history"][HISTORY_MAX:]
            for who, freq in cur.items():
                if who not in st["talking"]:
                    st["talking"][who] = {"freq": freq, "since": now}
                elif freq:
                    st["talking"][who]["freq"] = freq
            st["updated"] = now
            return bool(st["talking"])

    def status(self, me, now):
        """What the FDD reads. 'active' is False when the bridge has not reported lately (so the FDD keeps to TrackAudio)."""
        me = (me or "").upper()
        with self.lock:
            st = self.pos.get(me)
            if not st:
                return {"active": False, "talking": [], "recent": []}
            if now - st["updated"] > STALE_SECONDS:
                # the bridge went quiet: close off whoever was talking
                for who, v in list(st["talking"].items()):
                    st["history"].insert(0, {"who": who, "freq": v["freq"], "ts": v["since"], "secs": max(1, int(round(st["updated"] - v["since"])))})
                    del st["talking"][who]
                del st["history"][HISTORY_MAX:]
                return {"active": False, "talking": [], "recent": list(st["history"])}
            return {
                "active": True,
                "talking": [{"who": w, "freq": v["freq"], "since": v["since"]} for w, v in st["talking"].items()],
                "recent": list(st["history"]),
            }
