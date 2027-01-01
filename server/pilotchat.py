"""
Pilot chat: the private messages (and frequency text) pilots send to a controller's vatSys, and the messages we send to them
(Auto RCL, Contact Me, replies typed on the FDD), kept per pilot callsign so the strip can show the whole conversation.

Incoming text comes from the vatSys bridge plugin (/PluginChatIn). Outgoing text is recorded when the plugin reports the command done.
EuroScope gives a plugin no way to read chat, so with EuroScope only our own outgoing messages are in the history.

A message is "unread" until any controller opens the strip's thread and marks it seen; the strip flashes while a pilot has unread messages.
"""
import re
import threading
import time

KEEP_SECONDS = 3 * 86400        # history kept per pilot
MAX_TEXT = 400                  # longest message stored
CALLSIGN_OK = re.compile(r"[A-Z0-9_\-]{2,12}")
FREQ = "FREQ"                   # the conversation with the frequency itself (text broadcast to everyone on it)
KINDS = ("PM", "RADIO")         # private message, or text the pilot sent on a frequency


def clean_text(text):
    """Printable characters only (no control characters), trimmed and cut to MAX_TEXT."""
    t = "".join(ch for ch in str(text or "") if ch == "\n" or ch >= " " and ch != "\x7f")
    return " ".join(t.split())[:MAX_TEXT]


class PilotChat:
    def __init__(self, store, now=time.time):
        self.store, self.now = store, now
        self.lock = threading.Lock()
        with store.lock:
            store.db.execute("""CREATE TABLE IF NOT EXISTS pilot_chat (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
                callsign TEXT NOT NULL, dir TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'PM', text TEXT NOT NULL,
                by TEXT NOT NULL DEFAULT '', station TEXT NOT NULL DEFAULT '', seen INTEGER NOT NULL DEFAULT 0)""")
            store.db.execute("CREATE INDEX IF NOT EXISTS pilot_chat_cs ON pilot_chat (callsign, id)")
            store.db.commit()

    def _purge(self):
        self.store.db.execute("DELETE FROM pilot_chat WHERE ts < ?", (self.now() - KEEP_SECONDS,))

    def add_in(self, callsign, text, kind="PM", station="", ts=None):
        """A message from a pilot. Returns the new id, or 0 when it was rejected or is a repeat of the last one."""
        cs = str(callsign or "").strip().upper()
        txt = clean_text(text)
        if not CALLSIGN_OK.fullmatch(cs) or cs == "SERVER" or not txt:
            return 0
        kind = kind if kind in KINDS else "PM"
        now = self.now()
        t = now if ts is None or abs(float(ts) - now) > 600 else float(ts)     # trust the plugin's clock only when it is close to ours
        with self.store.lock:
            dup = self.store.db.execute("SELECT id FROM pilot_chat WHERE callsign=? AND dir='IN' AND text=? AND ts > ?", (cs, txt, t - 3)).fetchone()
            if dup:                                    # two controllers' plugins heard the same frequency text, or a retry
                return 0
            cur = self.store.db.execute("INSERT INTO pilot_chat (ts, callsign, dir, kind, text, station) VALUES (?,?,?,?,?,?)",
                                        (t, cs, "IN", kind, txt, str(station or "")[:16]))
            self._purge()
            self.store.db.commit()
            return cur.lastrowid

    def add_out(self, callsign, text, by="", station="", kind="PM"):
        """A message we sent to the pilot (already carried out by the plugin)."""
        cs = str(callsign or "").strip().upper()
        txt = clean_text(text)
        if not CALLSIGN_OK.fullmatch(cs) or not txt:
            return 0
        with self.store.lock:
            cur = self.store.db.execute("INSERT INTO pilot_chat (ts, callsign, dir, kind, text, by, station, seen) VALUES (?,?,?,?,?,?,?,1)",
                                        (self.now(), cs, "OUT", kind if kind in KINDS else "PM", txt, str(by or "")[:60], str(station or "")[:16]))
            self._purge()
            self.store.db.commit()
            return cur.lastrowid

    def messages(self, callsign, after=0):
        cs = str(callsign or "").strip().upper()
        where = "callsign=?" if cs != FREQ else "(callsign=? OR (dir='IN' AND kind='RADIO'))"     # the frequency view: what we broadcast plus every pilot's frequency text
        with self.store.lock:
            rows = self.store.db.execute("SELECT id, ts, dir, kind, text, by, station, seen, callsign FROM pilot_chat WHERE " + where + " AND id>? ORDER BY id",
                                         (cs, int(after or 0))).fetchall()
        return [{"id": r[0], "ts": r[1], "dir": r[2], "kind": r[3], "text": r[4], "by": r[5], "station": r[6], "seen": bool(r[7]), "callsign": r[8]} for r in rows]

    def status(self):
        """Unread counts per callsign, the time of each pilot's newest message, and the total unread."""
        with self.store.lock:
            unread = self.store.db.execute("SELECT callsign, COUNT(*), MAX(ts), MAX(id) FROM pilot_chat WHERE dir='IN' AND seen=0 GROUP BY callsign").fetchall()
            last = self.store.db.execute("SELECT callsign, MAX(id) FROM pilot_chat GROUP BY callsign").fetchall()
        return {"unread": {r[0]: r[1] for r in unread}, "unreadSince": {r[0]: r[2] for r in unread}, "newest": max([r[3] for r in unread] or [0]),
                "total": sum(r[1] for r in unread), "history": {r[0]: r[1] for r in last}}

    def mark_seen(self, callsign):
        cs = str(callsign or "").strip().upper()
        with self.store.lock:
            cur = self.store.db.execute("UPDATE pilot_chat SET seen=1 WHERE callsign=? AND seen=0", (cs,))
            self.store.db.commit()
            return cur.rowcount
