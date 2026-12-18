"""Closing a position with no relief.

The controller presses "Close position". A pop-up counts down 10 seconds (they can postpone it 5 minutes or cancel it), then:
  1. the controller's own EuroScope is told to click the frequency, press Esc, paste "ALL STATIONS - THIS POSITION IS NOW CLOSING - ..."
     onto it and press Enter (the plugin's "closemsg" command), and then
  2. every aircraft connected to that controller's CPDLC station gets "THIS POSITION IS NOW CLOSING ..." and then the UNICOM message
     (the pilot is logged off when they answer, and the tag is released).
Only the controller who pressed the button can postpone or cancel it. Nothing is sent to anyone else's station.
"""
import logging
import threading
import time

log = logging.getLogger("vnaaats.close")

WARN_SECONDS = 10
POSTPONE_SECONDS = 300
CPDLC_TEXT = "THIS POSITION IS NOW CLOSING. ALL ATC SERVICES ARE TERMINATING."
FREQ_TEXT = "ALL STATIONS - THIS POSITION IS NOW CLOSING - SERVICES TERMINATED - MONITOR UNICOM ON 122.800"
KEEP_DONE_SECONDS = 600


class PositionClose:
    def __init__(self, queue, get_station, now=time.time, start=True):
        self.queue = queue
        self.get_station = get_station            # token -> the CPDLC station of that web session (or None)
        self.now = now
        self.lock = threading.Lock()
        self.jobs = {}                            # position -> job dict
        self.wake = threading.Event()
        if start:
            threading.Thread(target=self.loop, daemon=True).start()

    def begin(self, position, token, by):
        position = position.upper()
        with self.lock:
            job = self.jobs.get(position)
            if job and job["state"] in ("countdown", "running"):
                return self._view(job)
            self.jobs[position] = job = {"position": position, "token": token, "by": by, "state": "countdown", "due": self.now() + WARN_SECONDS,
                                         "total": 0, "sent": 0, "failed": [], "cid": 0, "ts": self.now()}
        log.info("Close position: %s started the countdown", position)
        self.wake.set()
        return self.status(position)

    def postpone(self, position):
        with self.lock:
            job = self.jobs.get(position.upper())
            if not job or job["state"] != "countdown":
                return False
            job["due"] = max(job["due"], self.now()) + POSTPONE_SECONDS
        log.info("Close position: %s postponed %d minutes", position, POSTPONE_SECONDS // 60)
        return True

    def cancel(self, position):
        with self.lock:
            job = self.jobs.get(position.upper())
            if not job or job["state"] != "countdown":
                return False
            job["state"] = "cancelled"
            job["ts"] = self.now()
        log.info("Close position: %s cancelled", position)
        return True

    def _view(self, job):
        t = self.now()
        out = {"state": job["state"], "total": job["total"], "sent": job["sent"], "failed": list(job["failed"]), "typing": ""}
        if job["state"] == "countdown":
            out["startingInSeconds"] = max(0.0, job["due"] - t)
        if job["cid"]:
            item = self.queue.items.get(job["cid"])
            if item:
                out["typing"] = item["state"] if not item.get("msg") else "%s: %s" % (item["state"], item["msg"])
        return out

    def status(self, position):
        with self.lock:
            job = self.jobs.get((position or "").upper())
            if not job or (job["state"] in ("done", "cancelled") and self.now() - job["ts"] > KEEP_DONE_SECONDS):
                return {"state": "idle"}
            return self._view(job)

    def run(self, job):
        """Send the closing messages. Runs on the loop thread (each Hoppie call takes a moment)."""
        st = self.get_station(job["token"])
        by = ("%s (closing)" % job["position"])[:60]
        cid = self.queue.add(job["position"], "closemsg", "", {"text": FREQ_TEXT}, by=by)       # the EuroScope message goes first, so nothing in the CPDLC step can stop it
        with self.lock:
            job["cid"] = cid
        callsigns = []
        if st is not None:
            with st.lock:
                callsigns = sorted(st.connected.keys())
        with self.lock:
            job["total"] = len(callsigns)
        for cs in callsigns:
            try:
                st.send(cs, CPDLC_TEXT, ra="NE", by=by)
                st.unicom(cs, by=by)
                with self.lock:
                    job["sent"] += 1
            except (ValueError, RuntimeError) as e:
                log.warning("Close position: %s failed: %s", cs, e)
                with self.lock:
                    job["failed"].append(cs)
        with self.lock:
            job["state"] = "done"
            job["ts"] = self.now()
        log.info("Close position: %s closed (%d aircraft messaged, %d failed)", job["position"], job["sent"], len(job["failed"]))

    def tick(self):
        t = self.now()
        due = []
        with self.lock:
            for job in self.jobs.values():
                if job["state"] == "countdown" and job["due"] <= t:
                    job["state"] = "running"
                    due.append(job)
        for job in due:
            try:
                self.run(job)
            except Exception:
                log.exception("closing %s failed", job["position"])
                with self.lock:
                    job["state"] = "done"
                    job["ts"] = self.now()

    def loop(self):
        while True:
            try:
                self.tick()
            except Exception:
                log.exception("close position check failed")
            self.wake.wait(0.5)
            self.wake.clear()
