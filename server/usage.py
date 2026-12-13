"""Oceanic numbers for each controller, kept against their CID: time on position (per sector), aircraft handled, telexes sent,
clearances issued and the track they worked most. Counting starts the day this is switched on. A controller sees only their own."""
import json
import socket
import logging
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

OCEANIC_PREFIXES = ("CZQO", "CZQX", "EGGX", "NAT", "KZWY", "NY_", "BIRD", "LPPO", "ENOB")      # positions that count as oceanic
MAX_GAP = 60                                              # a gap longer than this between two pings is not counted as time on position


def position_of(callsign):
    """The position as it is on the network (CZQX_FSS, EGGX_CTR, NAT_FSS, KZWY_FSS ...), or '' when it is not an oceanic one."""
    c = str(callsign or "").strip().upper()
    return c if c.startswith(OCEANIC_PREFIXES) else ""


def _day(now):
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


class Usage:
    def __init__(self, store, now=time.time):
        self.store, self.now = store, now
        with store.lock:
            cols = [r[1] for r in store.db.execute("PRAGMA table_info(usage)").fetchall()]
            if cols and "position" not in cols:                 # the first version counted per sector: start the table again (only a few minutes of numbers)
                store.db.execute("DROP TABLE usage")
            store.db.execute("""CREATE TABLE IF NOT EXISTS usage (cid TEXT NOT NULL, day TEXT NOT NULL, position TEXT NOT NULL DEFAULT '',
                seconds REAL NOT NULL DEFAULT 0, telexes INTEGER NOT NULL DEFAULT 0, clearances INTEGER NOT NULL DEFAULT 0,
                last REAL NOT NULL DEFAULT 0, PRIMARY KEY (cid, day, position))""")
            store.db.execute("""CREATE TABLE IF NOT EXISTS usage_aircraft (cid TEXT NOT NULL, day TEXT NOT NULL, callsign TEXT NOT NULL,
                track TEXT NOT NULL DEFAULT '', PRIMARY KEY (cid, day, callsign))""")
            store.db.commit()

    def _bump(self, cid, position, **add):
        cid = str(cid or "")
        if not cid.isdigit():
            return
        now = self.now()
        sets = ", ".join("%s=%s+?" % (k, k) for k in add)
        with self.store.lock:
            self.store.db.execute("INSERT OR IGNORE INTO usage (cid, day, position) VALUES (?,?,?)", (cid, _day(now), position))
            self.store.db.execute("UPDATE usage SET %s, last=? WHERE cid=? AND day=? AND position=?" % sets,
                                  tuple(add.values()) + (now, cid, _day(now), position))
            self.store.db.commit()

    def add_time(self, cid, position, seconds):
        if 0 < seconds <= MAX_GAP:
            self._bump(cid, str(position or '').upper(), seconds=seconds)

    def add_telex(self, cid, position="", n=1):
        self._bump(cid, str(position or '').upper(), telexes=n)

    def add_clearance(self, cid, position=""):
        self._bump(cid, str(position or '').upper(), clearances=1)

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
            rows = self.store.db.execute("SELECT day, position, seconds, telexes, clearances, last FROM usage WHERE cid=?", (cid,)).fetchall()
            ac = self.store.db.execute("SELECT day, track FROM usage_aircraft WHERE cid=?", (cid,)).fetchall()
        tot = lambda i, m=None: sum(r[i] for r in rows if m is None or r[0].startswith(m))
        pos = {}
        for r in rows:
            if r[1]:
                pos[r[1]] = pos.get(r[1], 0) + r[2]
        positions = [{"position": k, "hours": round(v / 3600.0, 1)} for k, v in sorted(pos.items(), key=lambda kv: -kv[1])[:6] if v >= 180]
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
                "positions": positions,
                "busiestTrack": {"track": best[0], "aircraft": best[1]} if best else None,
                "last": {"at": int(last[5]), "position": last[1]} if last and last[5] else None}


class YearHours:
    """A controller's oceanic hours since 1 January, per position, read from VATSIM's own record of every controlling session
    (https://api.vatsim.net/v2/members/{cid}/atc), so it covers time spent without FDD too. The history can be long, so it is read in
    the background (started at sign-in) and kept for a few hours; until it is ready the answer is None."""
    def __init__(self, url, now=time.time, opener=None, sleep=time.sleep, gander_url="", gander_secret="", gander_opener=None):
        self.url, self.now, self.sleep = (url or "").rstrip("/"), now, sleep
        self.opener = opener or self._get
        # The Gander Oceanic website keeps its own record of every oceanic session (all time). It is asked first; VATSIM's history is the fallback.
        self.gander_url, self.gander_secret = (gander_url or "").strip(), (gander_secret or "").strip()
        self.gander_opener = gander_opener or self._get_gander
        self.cache, self.running, self.lock = {}, set(), threading.Lock()
        self.gate = threading.Lock()                            # one controller's history is read at a time: VATSIM answers 429 (too many requests) when several are read together

    @staticmethod
    def _get(url):
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "vNAAATS"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))

    def _get_gander(self, url, secret):
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "vNAAATS", "X-VNAAATS-Secret": secret})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    def _from_gander(self, cid):
        """The figures from the Gander website, or None when it is not set up or cannot be reached."""
        if not self.gander_url or not self.gander_secret:
            return None
        try:
            d = self.gander_opener(self.gander_url.replace("{cid}", cid), self.gander_secret)
            if not isinstance(d, dict) or "hours" not in d:
                return None
            return {"since": str(d.get("since") or ""), "hours": float(d["hours"]), "hoursMonth": float(d.get("hoursMonth") or 0),
                    "hoursAll": float(d.get("hoursAll") or d["hours"]),
                    "positions": [{"position": str(p.get("position", "")), "hours": float(p.get("hours", 0))} for p in (d.get("positions") or [])][:6],
                    "source": "gander"}
        except Exception as e:
            logging.getLogger("vnaaats").warning("Gander hours for %s not read (using VATSIM's history instead): %s", cid, e)
            return None

    def _page(self, url):
        """One page of history. VATSIM answers 429 when asked too fast and sometimes times out: wait (as long as it asks, within reason) and try again."""
        for attempt in range(6):
            try:
                return self.opener(url)
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 5:
                    raise
                try:
                    wait = float((e.headers or {}).get("Retry-After") or 0)
                except (TypeError, ValueError):
                    wait = 0.0
                self.sleep(min(max(wait, 5.0 * (attempt + 1)), 60.0))
            except (TimeoutError, socket.timeout, urllib.error.URLError):
                if attempt == 5:
                    raise
                self.sleep(2.0 * (attempt + 1))

    def _load(self, cid):
        year = datetime.fromtimestamp(self.now(), timezone.utc).year
        since = "%d-01-01" % year
        month = datetime.fromtimestamp(self.now(), timezone.utc).strftime("%Y-%m")
        secs, offset, count, pages, msecs, allsecs = {}, 0, None, 0, 0.0, 0.0
        while pages < 60 and (count is None or offset < count):
            if pages:
                self.sleep(1.0)                                 # go gently: a long history is many pages
            d = self._page("%s?limit=100&offset=%d" % (self.url.replace("{cid}", cid), offset))
            items = d.get("items") or d.get("results") or []      # VATSIM has used both names for the list
            count = int(d.get("count", len(items)))
            for it in items:
                c = it.get("connection_id") if isinstance(it.get("connection_id"), dict) else it   # VATSIM nests the session under connection_id
                pos = position_of(c.get("callsign") or it.get("callsign"))
                st, en = str(c.get("start") or it.get("start") or ""), str(c.get("end") or it.get("end") or "")
                if not pos:
                    continue
                try:
                    if it.get("minutes_on_callsign") not in (None, ""):      # VATSIM's own figure for the session, when it gives one
                        sec = float(it["minutes_on_callsign"]) * 60.0
                    elif en:
                        a = datetime.fromisoformat(st.replace("Z", "+00:00")); b = datetime.fromisoformat(en.replace("Z", "+00:00"))
                        sec = (b - a).total_seconds()
                    else:
                        continue
                except (ValueError, TypeError):
                    continue
                sec = max(0.0, sec)
                allsecs += sec                                   # every oceanic session VATSIM has on record, whatever the year
                if st[:10] < since:
                    continue
                secs[pos] = secs.get(pos, 0) + sec
                if st[:7] == month:
                    msecs += sec
            pages += 1
            offset += len(items)                                # follow what the server really sent, whatever its page size
            if not items:
                break
        top = sorted(secs.items(), key=lambda kv: -kv[1])
        return {"since": since, "hours": round(sum(secs.values()) / 3600.0, 1), "hoursMonth": round(msecs / 3600.0, 1),
                "hoursAll": round(allsecs / 3600.0, 1),
                "positions": [{"position": k, "hours": round(v / 3600.0, 1)} for k, v in top[:6] if v >= 180]}

    def _work(self, cid):
        data, keep = None, 600                                  # a failure is retried after ten minutes
        try:
            data = self._from_gander(cid)                       # quick, and covers all time
            if data is not None:
                keep = 6 * 3600
            elif self.url and self.url.lower() != "off":
                with self.gate:
                    data, keep = self._load(cid), 6 * 3600
        except Exception as e:
            logging.getLogger("vnaaats").warning("year hours for %s not read: %s", cid, e)
            with self.lock:
                old = self.cache.get(cid)
            if old and old[1]:
                data = old[1]                                   # keep the last good figures rather than showing nothing
        with self.lock:
            self.cache[cid] = (self.now() + keep, data)
            self.running.discard(cid)

    def warm(self, cid, wait=False):
        """Start reading this controller's history unless it is fresh or already being read."""
        cid = str(cid or "")
        vatsim_off = not self.url or self.url.lower() == "off"
        if not cid.isdigit() or (vatsim_off and not (self.gander_url and self.gander_secret)):
            return None
        with self.lock:
            hit = self.cache.get(cid)
            if (hit and hit[0] > self.now()) or cid in self.running:
                return hit[1] if hit and hit[0] > self.now() else None
            self.running.add(cid)
        if wait:
            self._work(cid)
        else:
            threading.Thread(target=self._work, args=(cid,), daemon=True).start()
        with self.lock:
            hit = self.cache.get(cid)
        return hit[1] if hit else None

    def get(self, cid):
        return self.warm(cid)
