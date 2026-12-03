"""Oceanic numbers for each controller, kept against their CID: time on position (per sector), aircraft handled, telexes sent,
clearances issued and the track they worked most. Counting starts the day this is switched on. A controller sees only their own."""
import json
import logging
import threading
import time
import urllib.request
from datetime import datetime, timezone

SECTORS = (("CZQO", "Gander"), ("CZQX", "Gander"), ("EGGX", "Shanwick"), ("KZWY", "New York"), ("NY_", "New York"))
SECTOR_NAMES = ("Gander", "Shanwick", "New York")
MAX_GAP = 60                                              # a gap longer than this between two pings is not counted as time on position


def sector_of(position):
    p = str(position or "").upper()
    for prefix, name in SECTORS:
        if p.startswith(prefix):
            return name
    return ""


def _day(now):
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


class Usage:
    def __init__(self, store, now=time.time):
        self.store, self.now = store, now
        with store.lock:
            store.db.execute("""CREATE TABLE IF NOT EXISTS usage (cid TEXT NOT NULL, day TEXT NOT NULL, sector TEXT NOT NULL DEFAULT '',
                seconds REAL NOT NULL DEFAULT 0, telexes INTEGER NOT NULL DEFAULT 0, clearances INTEGER NOT NULL DEFAULT 0,
                last REAL NOT NULL DEFAULT 0, last_position TEXT NOT NULL DEFAULT '', PRIMARY KEY (cid, day, sector))""")
            store.db.execute("""CREATE TABLE IF NOT EXISTS usage_aircraft (cid TEXT NOT NULL, day TEXT NOT NULL, callsign TEXT NOT NULL,
                track TEXT NOT NULL DEFAULT '', PRIMARY KEY (cid, day, callsign))""")
            store.db.commit()

    def _bump(self, cid, sector, pos="", **add):
        cid = str(cid or "")
        if not cid.isdigit():
            return
        now = self.now()
        sets = ", ".join("%s=%s+?" % (k, k) for k in add)
        with self.store.lock:
            self.store.db.execute("INSERT OR IGNORE INTO usage (cid, day, sector) VALUES (?,?,?)", (cid, _day(now), sector))
            self.store.db.execute("UPDATE usage SET %s, last=?, last_position=? WHERE cid=? AND day=? AND sector=?" % sets,
                                  tuple(add.values()) + (now, pos, cid, _day(now), sector))
            self.store.db.commit()

    def add_time(self, cid, position, seconds):
        if 0 < seconds <= MAX_GAP:
            self._bump(cid, sector_of(position), position, seconds=seconds)

    def add_telex(self, cid, position="", n=1):
        self._bump(cid, sector_of(position), position, telexes=n)

    def add_clearance(self, cid, position=""):
        self._bump(cid, sector_of(position), position, clearances=1)

    def add_aircraft(self, cid, callsign, track=""):
        cid, cs = str(cid or ""), str(callsign or "").upper()
        if not cid.isdigit() or not cs:
            return
        with self.store.lock:
            self.store.db.execute("INSERT OR IGNORE INTO usage_aircraft (cid, day, callsign, track) VALUES (?,?,?,?)", (cid, _day(self.now()), cs, str(track or "").upper()))
            if track:
                self.store.db.execute("UPDATE usage_aircraft SET track=? WHERE cid=? AND day=? AND callsign=? AND track=''", (str(track).upper(), cid, _day(self.now()), cs))
            self.store.db.commit()

    def summary(self, cid):
        cid, month = str(cid or ""), _day(self.now())[:7]
        with self.store.lock:
            rows = self.store.db.execute("SELECT day, sector, seconds, telexes, clearances, last, last_position FROM usage WHERE cid=?", (cid,)).fetchall()
            ac = self.store.db.execute("SELECT day, track FROM usage_aircraft WHERE cid=?", (cid,)).fetchall()
        tot = lambda i, m=None: sum(r[i] for r in rows if m is None or r[0].startswith(m))
        sectors = {n: sum(r[2] for r in rows if r[1] == n) / 3600.0 for n in SECTOR_NAMES}
        tracks = {}
        for _, t in ac:
            if t:
                tracks[t] = tracks.get(t, 0) + 1
        best = max(tracks.items(), key=lambda kv: (kv[1], kv[0])) if tracks else None
        last = max(rows, key=lambda r: r[5]) if rows else None
        return {"hoursMonth": round(tot(2, month) / 3600.0, 1), "hoursTotal": round(tot(2) / 3600.0, 1),
                "aircraftMonth": sum(1 for d, _ in ac if d.startswith(month)), "aircraftTotal": len(ac),
                "telexesMonth": tot(3, month), "telexesTotal": tot(3),
                "clearancesMonth": tot(4, month), "clearancesTotal": tot(4),
                "sectors": {n: round(h, 1) for n, h in sectors.items()},
                "busiestTrack": {"track": best[0], "aircraft": best[1]} if best else None,
                "last": {"at": int(last[5]), "position": last[6], "sector": last[1]} if last and last[5] else None}


class YearHours:
    """A controller's oceanic hours since 1 January, read from the Gander Oceanic website's own session records (it knows about every
    session on Gander, Shanwick and New York, not only those on FDD). Asked with the shared issuer secret, kept for a few hours."""
    def __init__(self, url, secret, now=time.time, opener=None):
        self.url, self.secret, self.now = (url or "").rstrip("/"), secret or "", now
        self.opener = opener or self._get
        self.cache, self.lock = {}, threading.Lock()

    @staticmethod
    def _get(url, secret):
        req = urllib.request.Request(url, headers={"X-Issuer-Secret": secret, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=4) as r:
            return json.loads(r.read().decode("utf-8"))

    def get(self, cid):
        cid = str(cid or "")
        if not (self.url and self.secret and cid.isdigit()) or self.url.lower() == "off":
            return None
        with self.lock:
            hit = self.cache.get(cid)
            if hit and hit[0] > self.now():
                return hit[1]
        data, keep = None, 600                                  # a failure is retried after ten minutes
        try:
            d = self.opener(self.url + "/" + cid, self.secret)
            sec = d.get("sectors") or {}
            data = {"since": str(d.get("since", "")), "hours": round(float(d.get("hours", 0)), 1),
                    "sectors": {n: round(float(sec.get(n, 0)), 1) for n in SECTOR_NAMES}}
            keep = 6 * 3600
        except Exception as e:
            logging.getLogger("vnaaats").warning("year hours for %s not read: %s", cid, e)
        with self.lock:
            self.cache[cid] = (self.now() + keep, data)
        return data
