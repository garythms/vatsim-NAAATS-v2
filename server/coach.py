"""Instructor sessions: an instructor watches a student's flight data display live and can point at things on it.

How it works
- The instructor signs in on /instructor with the instructor password (VNAAATS_INSTRUCTOR_PASSWORD, the same one that switches on the
  trainee-key page) and starts a session. That gives a 6 character join code, valid for COACH_HOURS.
- The student, already signed in to the FDD, chooses Position > Instructor session and types the code. Typing the code is the consent:
  the student sees "Instructor X is watching" for as long as it runs and can stop it at any moment.
- The student's FDD sends a recording of its own screen (DOM changes, mouse, scrolls) in small batches. The server only relays it: it keeps
  the latest full snapshot plus what came after, so an instructor who connects late (or reloads) still gets a complete picture.
- The instructor sends back a pointer position, a highlight ring and short notes, which the student's FDD draws on top of its own screen.
  Nothing the instructor does can click, type or hand anything over for the student.

Everything is held in memory only and is gone after COACH_HOURS or a server restart. Nothing is written to disk."""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

COACH_HOURS = 2                    # how long a session (and its join code) lasts
TOKEN_HOURS = 8                    # how long an instructor stays signed in on the page
MAX_SESSIONS = 40                  # live sessions in total
MAX_BATCH_EVENTS = 3000            # events in one upload from the student
MAX_BUF_BYTES = 16 * 1024 * 1024   # recording kept per session; past this the student is asked for a fresh full snapshot
MAX_CMDS = 200                     # instructor messages waiting for the student
MAX_WAIT = 25                      # longest a request is held open (seconds), under any proxy timeout
ONLINE_SECONDS = 20                # "seen within" window for showing someone as online
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O/1/I: read out over voice or typed from a screenshot
NOTE_MAX = 240
EV_FULL_SNAPSHOT = 2               # rrweb event types
EV_META = 4


def password():
    p = os.environ.get("VNAAATS_INSTRUCTOR_PASSWORD", "")
    return p if len(p) >= 10 else ""


def password_ok(given):
    p = password()
    return bool(p) and hmac.compare_digest(str(given).encode(), p.encode())


class Session:
    def __init__(self, sid, code, instructor, now):
        self.id = sid
        self.code = code
        self.instructor = instructor
        self.created = now
        self.expires = now + COACH_HOURS * 3600
        self.student = None            # {"cid", "name", "position"} once someone has joined
        self.buf = []                  # [(event, size)] from the latest meta + full snapshot on
        self.buf_bytes = 0
        self.base_seq = 0              # sequence number of buf[0]
        self.meta_idx = None
        self.want_snapshot = False
        self.cmds = []                 # instructor -> student, each with a "seq"
        self.cmd_seq = 0
        self.student_seen = 0.0
        self.instructor_seen = 0.0
        self.ended = ""                # "" while live; otherwise who ended it ("instructor", "expired")

    @property
    def next_seq(self):
        return self.base_seq + len(self.buf)


class CoachHub:
    def __init__(self, now=time.time):
        self.now = now
        self.cv = threading.Condition()
        self.sessions = {}
        self.tokens = {}               # instructor token (sha256 of it) -> {"name", "exp"}

    # -- instructor sign-in -------------------------------------------------
    def sign_in(self, name):
        tok = secrets.token_urlsafe(32)
        with self.cv:
            t = self.now()
            self.tokens = {k: v for k, v in self.tokens.items() if v["exp"] > t}
            self.tokens[hashlib.sha256(tok.encode()).hexdigest()] = {"name": name, "exp": t + TOKEN_HOURS * 3600}
        return tok, t + TOKEN_HOURS * 3600

    def who(self, tok):
        if not tok or not password():            # switching the password off signs every instructor out
            return None
        with self.cv:
            v = self.tokens.get(hashlib.sha256(str(tok).encode()).hexdigest())
            return v["name"] if v and v["exp"] > self.now() else None

    # -- sessions -----------------------------------------------------------
    def _sweep(self):
        t = self.now()
        for s in self.sessions.values():
            if not s.ended and s.expires <= t:
                s.ended = "expired"
        gone = [k for k, s in self.sessions.items() if s.ended and t - max(s.student_seen, s.instructor_seen, s.expires - COACH_HOURS * 3600) > 600]
        for k in gone:                                # a finished session is kept a few minutes so both screens can say so
            del self.sessions[k]

    def start(self, instructor):
        with self.cv:
            self._sweep()
            if sum(1 for s in self.sessions.values() if not s.ended) >= MAX_SESSIONS:
                return None
            while True:
                code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
                if not any(s.code == code and not s.ended for s in self.sessions.values()):
                    break
            s = Session(secrets.token_urlsafe(9), code, instructor, self.now())
            self.sessions[s.id] = s
            return self.describe(s)

    def describe(self, s):
        t = self.now()
        return {"id": s.id, "code": s.code, "instructor": s.instructor, "expires": int(s.expires), "ended": s.ended,
                "student": dict(s.student) if s.student else None,
                "studentOnline": bool(s.student) and t - s.student_seen < ONLINE_SECONDS}

    def listing(self):
        with self.cv:
            self._sweep()
            return [self.describe(s) for s in sorted(self.sessions.values(), key=lambda x: -x.created) if not s.ended]

    def join(self, code, cid, name, position):
        """Returns (session description, "") or (None, reason)."""
        code = str(code).strip().upper().replace(" ", "").replace("-", "")
        with self.cv:
            self._sweep()
            s = next((x for x in self.sessions.values() if x.code == code and not x.ended), None)
            if not s:
                return None, "that code is not right, or the session has finished"
            if s.student and s.student["cid"] != cid:
                return None, "another student has already joined this session"
            fresh = s.student is None or s.student_seen == 0 or self.now() - s.student_seen > ONLINE_SECONDS
            s.student = {"cid": cid, "name": name, "position": position}
            s.student_seen = self.now()
            if fresh:
                s.want_snapshot = True              # a rejoin gets a clean full picture
            self.cv.notify_all()
            return self.describe(s), ""

    def end(self, sid, who):
        with self.cv:
            s = self.sessions.get(sid)
            if not s or s.ended:
                return False
            s.ended = who
            self.cv.notify_all()
            return True

    def leave(self, sid, cid):
        """The student stops sharing. The session stays open so they can join again with the same code."""
        with self.cv:
            s = self.sessions.get(sid)
            if not s or not s.student or s.student["cid"] != cid:
                return False
            s.student_seen = 0.0
            s.student = None
            s.buf, s.buf_bytes, s.meta_idx = [], 0, None
            s.base_seq = s.base_seq + 1_000_000      # anyone watching must start again
            s.cmds = []
            self.cv.notify_all()
            return True

    # -- student -> instructor ----------------------------------------------
    def push(self, sid, cid, events):
        """Returns (state, "") with state {"snapshot": bool, "ended": str} or (None, reason)."""
        if not isinstance(events, list) or len(events) > MAX_BATCH_EVENTS:
            return None, "bad batch"
        with self.cv:
            s = self.sessions.get(sid)
            if not s or not s.student or s.student["cid"] != cid:
                return None, "not in this session"
            s.student_seen = self.now()
            if s.ended:
                return {"snapshot": False, "ended": s.ended}, ""
            for ev in events:
                if not isinstance(ev, dict) or not isinstance(ev.get("type"), int):
                    continue
                size = len(json.dumps(ev, separators=(",", ":")))
                if s.buf_bytes + size > MAX_BUF_BYTES * 2 and ev["type"] != EV_FULL_SNAPSHOT:
                    continue                          # a student that ignores snapshot requests cannot make us hold more
                s.buf.append((ev, size))
                s.buf_bytes += size
                if ev["type"] == EV_META:
                    s.meta_idx = len(s.buf) - 1
                elif ev["type"] == EV_FULL_SNAPSHOT:
                    cut = s.meta_idx if s.meta_idx is not None and s.meta_idx < len(s.buf) - 1 else len(s.buf) - 1
                    if cut > 0:                       # everything before the latest meta + snapshot is no longer needed
                        s.buf_bytes -= sum(sz for _, sz in s.buf[:cut])
                        del s.buf[:cut]
                        s.base_seq += cut
                    s.meta_idx = None
                    s.want_snapshot = False
            if s.buf_bytes > MAX_BUF_BYTES:
                s.want_snapshot = True
            self.cv.notify_all()
            return {"snapshot": s.want_snapshot, "ended": ""}, ""

    def presence_key(self, s):
        """Who is in the seat and whether they are connected: when this changes the instructor's page is told at once."""
        return (s.student["cid"] if s.student else "") + ":" + ("1" if s.student and self.now() - s.student_seen < ONLINE_SECONDS else "0")

    def watch(self, sid, since, wait, known=None):
        """Instructor long-poll: events from sequence number `since`. reset=True means start the picture again from the first event.
        Answers early when the student arrives, leaves or drops off (known = the key the page last saw; None = do not care)."""
        wait = max(0.0, min(float(wait), MAX_WAIT))
        deadline = self.now() + wait
        with self.cv:
            while True:
                s = self.sessions.get(sid)
                if not s:
                    return None
                self._sweep()
                s.instructor_seen = self.now()
                reset = since < s.base_seq or since > s.next_seq
                start = s.base_seq if reset else since
                if reset and not s.buf:
                    reset = False
                changed = known is not None and self.presence_key(s) != known
                if s.next_seq > start or s.ended or reset or changed or self.now() >= deadline:
                    break
                self.cv.wait(timeout=min(1.0, max(0.05, deadline - self.now())))
            part = s.buf[start - s.base_seq:start - s.base_seq + 1500]
            d = self.describe(s)
            d.update({"reset": reset, "events": [e for e, _ in part], "next": start + len(part), "base": s.base_seq, "key": self.presence_key(s)})
            return d

    # -- instructor -> student ----------------------------------------------
    def send(self, sid, cmd):
        t = cmd.get("t") if isinstance(cmd, dict) else None
        out = None
        if t in ("ptr", "ping"):
            try:
                x, y = float(cmd["x"]), float(cmd["y"])
            except (KeyError, TypeError, ValueError):
                return False
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                return False
            out = {"t": t, "x": round(x, 4), "y": round(y, 4)}
        elif t in ("clear", "snap"):
            out = {"t": t}
        elif t == "note":
            text = " ".join(str(cmd.get("text", "")).split())[:NOTE_MAX]
            if not text:
                return False
            out = {"t": "note", "text": text}
        if out is None:
            return False
        with self.cv:
            s = self.sessions.get(sid)
            if not s or s.ended:
                return False
            if out["t"] == "ptr" and s.cmds and s.cmds[-1]["t"] == "ptr":
                s.cmds.pop()                          # only the latest pointer position matters
            s.cmd_seq += 1
            out["seq"] = s.cmd_seq
            s.cmds.append(out)
            del s.cmds[:-MAX_CMDS]
            self.cv.notify_all()
            return True

    def poll_cmds(self, sid, cid, since, wait, was_watching=None):
        """Student long-poll: what the instructor has sent since `since`. Answers early when the instructor starts or stops watching
        (was_watching = what the student last knew; None = do not care)."""
        wait = max(0.0, min(float(wait), MAX_WAIT))
        deadline = self.now() + wait
        with self.cv:
            while True:
                s = self.sessions.get(sid)
                if not s or not s.student or s.student["cid"] != cid:
                    return None
                self._sweep()
                s.student_seen = self.now()
                new = [c for c in s.cmds if c["seq"] > since]
                changed = was_watching is not None and (self.now() - s.instructor_seen < ONLINE_SECONDS) != was_watching
                if new or s.ended or changed or self.now() >= deadline:
                    break
                self.cv.wait(timeout=min(1.0, max(0.05, deadline - self.now())))
            return {"cmds": new, "next": s.cmd_seq, "ended": s.ended, "instructor": s.instructor,
                    "watching": self.now() - s.instructor_seen < ONLINE_SECONDS, "expires": int(s.expires)}


hub = CoachHub()
