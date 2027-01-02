import os, sys, tempfile, unittest
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rcl_auto as r
import commands as cm
import vnaaats_server as s


class FakeNet:
    def __init__(self):
        self.pos, self.pilots, self.offline, self.flights = {}, {}, {}, []
    def is_offline(self, cs): return self.offline.get(cs)
    def position(self, cs): return self.pos.get(cs)
    def lookup_pilot(self, cs): return self.pilots.get(cs)
    def all(self): return list(self.flights)


class FakeNat:
    def __init__(self): self.d = {}
    def by_callsign(self): return self.d


class Base(unittest.TestCase):
    def setUp(self):
        self.store = s.FlightStore(os.path.join(tempfile.mkdtemp(), "f.db"))
        self.q = cm.CommandQueue()
        self.net, self.nat = FakeNet(), FakeNat()
        self.t = [datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc).timestamp()]
        self.dist = [None]
        self.rcl = r.RclAuto(self.store, self.q, self.net, self.nat, lambda route, pos: self.dist[0], ("CZQO", "EGGX"), now=lambda: self.t[0], start=False)
        self.rcl.confirm_first = False                 # most tests are about the rules, not the first-round question
        self.rec = {"callsign": "BAW1", "route": "A B", "routeEtas": "1300 1330", "trackedBy": ""}
        self.net.flights = [self.rec]
        self.net.pos["BAW1"] = (51.0, -8.0)
        self.net.pilots["BAW1"] = {"groundspeed": 450}

    def poll(self, me="CZQO_CTR", settled=True):
        self.rcl.note_poll(me)
        if settled and self.rcl.sender_since is None and self.rcl.sender():
            self.rcl.sender_since = self.t[0] - r.START_DELAY_SECONDS - 1     # pretend the session has already settled


class RclTests(Base):
    def test_typing_state_shows_on_the_fdd_and_expires(self):
        self.assertIsNone(self.rcl.status()["typing"])
        self.assertFalse(self.rcl.typing_update("CZQO_CTR", 1, 0, 5))
        st = self.rcl.status()["typing"]
        self.assertEqual((st["state"], st["done"], st["total"]), (1, 0, 5))
        self.t[0] += 7
        self.rcl.typing_update("CZQO_CTR", 1, 0, 5)
        self.assertEqual(self.rcl.status()["typing"]["seconds"], 7)       # still waiting: the timer keeps counting
        self.rcl.typing_update("CZQO_CTR", 2, 2, 5)
        st = self.rcl.status()["typing"]
        self.assertEqual((st["state"], st["done"], st["seconds"]), (2, 2, 0))
        self.t[0] += r.RclAuto.TYPING_FRESH_SECONDS + 1                    # the plugin went quiet (crashed): the notice goes by itself
        self.assertIsNone(self.rcl.status()["typing"])
        self.rcl.typing_update("CZQO_CTR", 2, 1, 5)
        self.rcl.typing_update("CZQO_CTR", 0)                              # finished
        self.assertIsNone(self.rcl.status()["typing"])

    def test_typing_run_is_told_to_hold_while_someone_is_talking(self):
        self.rcl.busy_at["CZQO_CTR"] = self.t[0]
        self.assertTrue(self.rcl.typing_update("CZQO_CTR", 2, 1, 5))
        self.t[0] += r.VOICE_HOLD_SECONDS + 1
        self.assertFalse(self.rcl.typing_update("CZQO_CTR", 2, 1, 5))

    def test_entry_minutes(self):
        self.assertEqual(r.entry_minutes_from_now("1230 1300", 12 * 60), 30)
        self.assertEqual(r.entry_minutes_from_now("0010 0100", 23 * 60 + 50), 20)    # across midnight
        self.assertEqual(r.entry_minutes_from_now("1150 1300", 12 * 60), -10)
        self.assertIsNone(r.entry_minutes_from_now("-- --", 0))

    def test_flights_that_never_enter_the_nat_are_not_reminded(self):
        self.assertTrue(self.rcl.due(self.rec))
        self.rcl.nat_route_fn = lambda route: False                      # a New York / Caribbean / Bermuda flight
        self.assertFalse(self.rcl.due(self.rec))
        self.rec["track"] = "Z"                                          # unless it is on a NAT track
        self.assertTrue(self.rcl.due(self.rec))
        del self.rec["track"]
        self.rcl.nat_route_fn = lambda route: None                       # route cannot be placed: the reminder still goes
        self.assertTrue(self.rcl.due(self.rec))
        self.rcl.nat_route_fn = lambda route: True
        self.assertTrue(self.rcl.due(self.rec))
        def boom(route): raise ValueError("bad route")
        self.rcl.nat_route_fn = boom
        self.assertTrue(self.rcl.due(self.rec))                          # a failure in the check never blocks a reminder

    def test_due_rules(self):
        self.assertTrue(self.rcl.due(self.rec))                         # 30 min to entry
        self.rec["routeEtas"] = "1300 1400"
        self.assertTrue(self.rcl.due(self.rec))                         # 60 min to entry: the window opens here
        self.rec["routeEtas"] = "1301 1400"
        self.assertFalse(self.rcl.due(self.rec))                        # 61 min away, no distance known
        self.dist[0] = 450
        self.assertTrue(self.rcl.due(self.rec))                         # but within 470 nm
        self.dist[0] = 520
        self.assertFalse(self.rcl.due(self.rec))
        self.rec["routeEtas"] = "1140 1300"
        self.dist[0] = 100
        self.assertFalse(self.rcl.due(self.rec))                        # entry passed 20 min ago
        self.rec["routeEtas"] = "1158 1300"
        self.assertFalse(self.rcl.due(self.rec))                        # entry passed 2 min ago: already in oceanic
        self.rec["routeEtas"] = "1215 1300"
        self.assertFalse(self.rcl.due(self.rec))                        # 15 min to entry: too late for the reminder (voice)
        self.rec["routeEtas"] = "1225 1300"
        self.assertFalse(self.rcl.due(self.rec))                        # 25 min: inside the 30 minute limit
        self.rec["routeEtas"] = "1230 1300"
        self.assertTrue(self.rcl.due(self.rec))                         # exactly 30 min: still in the window
        self.rec["routeEtas"] = "-- --"
        self.dist[0] = 100
        self.net.pilots["BAW1"] = {"groundspeed": 450}
        self.assertFalse(self.rcl.due(self.rec))                        # no times: 100 nm at 450 kt is 13 min, too late
        self.dist[0] = 300
        self.assertTrue(self.rcl.due(self.rec))                         # 300 nm at 450 kt is 40 min
        self.rec["routeEtas"] = "1300 1330"
        self.net.pilots["BAW1"] = {"groundspeed": 5}
        self.assertFalse(self.rcl.due(self.rec))                        # parked
        self.net.pilots["BAW1"] = {"groundspeed": 150, "altitude": 200}
        self.assertFalse(self.rcl.due(self.rec))                        # on its take-off run
        self.net.pilots["BAW1"] = {"groundspeed": 250, "altitude": 12000}
        self.assertTrue(self.rcl.due(self.rec))                         # airborne
        self.net.pilots["BAW1"] = {"groundspeed": 450}
        self.nat.d["BAW1"] = {"status": "PENDING"}
        self.assertFalse(self.rcl.due(self.rec))                        # already on natTrak
        del self.nat.d["BAW1"]
        self.rec["trackedBy"] = "CZQO_CTR"
        self.assertFalse(self.rcl.due(self.rec))                        # an oceanic controller has it
        self.rec["trackedBy"] = ""
        self.rec["ntSent"] = {"by": "x"}
        self.assertFalse(self.rcl.due(self.rec))                        # already reminded by hand
        self.rec.pop("ntSent")
        self.net.offline["BAW1"] = True
        self.assertFalse(self.rcl.due(self.rec))

    def test_only_the_senders_direction_is_due(self):
        west_of_oca, east_of_oca = (45.0, -65.0), (51.0, -8.0)             # an eastbound flight starts west of the OCA, a westbound one east of it
        def due(direction, pos):
            self.net.pos["BAW1"] = pos
            if direction is None:
                self.rec.pop("direction", None)
            else:
                self.rec["direction"] = direction
            return self.rcl.due(self.rec)
        self.poll("CZQO_CTR")                                           # Gander: eastbound only
        self.assertTrue(due(True, west_of_oca))
        self.assertFalse(due(False, east_of_oca))                       # westbound enters through Shanwick
        self.assertTrue(due(None, east_of_oca))                         # unknown direction is kept
        self.rcl.pollers.clear()
        self.poll("EGGX_CTR")                                           # Shanwick: westbound only
        self.assertTrue(due(False, east_of_oca))
        self.assertFalse(due(True, west_of_oca))

    def test_tango_and_iceland_and_santa_maria(self):
        def due(**kw):
            rec = {"callsign": "BAW1", "route": "A B", "routeEtas": "1300 1330", "trackedBy": ""}
            rec.update(kw)
            return self.rcl.due(rec)
        self.poll("EGGX_CTR")
        self.net.pos["BAW1"] = (49.5, -5.0)                              # north of the Tango corner, northbound or southbound
        self.assertTrue(due(track="T9", direction=False))               # Tango: both directions
        self.assertTrue(due(track="T13", direction=True))
        self.net.pos["BAW1"] = (43.0, -9.0)                              # south of 45N: out of Santa Maria, already in oceanic airspace
        self.assertFalse(due(track="T13", direction=True))
        self.net.pos["BAW1"] = (49.5, -5.0)
        self.assertFalse(due(track="T9", direction=False, departure="LPAZ"))
        self.assertFalse(due(track="RR", direction=False, departure="BIKF"))     # leaving Keflavik: no request
        self.assertTrue(due(track="RR", direction=False, departure="EGLL", arrival="BIKF"))   # heading for Keflavik: request
        self.rcl.pollers.clear()
        self.poll("CZQO_CTR")                                           # Gander: Tango routes are Shanwick's
        self.net.pos["BAW1"] = (49.5, -5.0)
        self.assertFalse(due(track="T9", direction=False))
        self.assertFalse(due(track="T13", direction=True))

    def test_needs_an_oceanic_sender(self):
        self.assertIsNone(self.rcl.tick())                              # nobody online
        self.poll("EGLL_TWR")
        self.assertIsNone(self.rcl.tick())                              # not an oceanic position
        self.poll("CZQO_CTR")
        self.assertEqual(self.rcl.tick(), "BAW1")
        cmds = self.q.pending_for("CZQO_CTR")
        self.assertEqual(cmds[0]["type"], "natmsg")
        self.assertEqual(cmds[0]["by"], "AUTO")
        self.assertTrue(cmds[0]["args"]["text"].startswith(".msg BAW1 *THIS IS AN AUTOMATED MESSAGE*"))

    def test_flight_that_asked_by_cpdlc_gets_no_reminder(self):
        self.poll()
        self.rcl.cpdlc_rcl = lambda cs: cs == "BAW1"
        self.assertIsNone(self.rcl.tick())
        self.rcl.cpdlc_rcl = lambda cs: False
        self.t[0] += r.SCAN_SECONDS + 1                                 # the next 10-minute check
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")

    def test_cpdlc_rcl_lookup_uses_the_request_table(self):
        import cpdlc, sqlite3
        path = os.path.join(tempfile.mkdtemp(), "c.db")
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE cpdlc_rcl (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, station TEXT NOT NULL, callsign TEXT NOT NULL, text TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open')")
        db.execute("INSERT INTO cpdlc_rcl (ts, station, callsign, text) VALUES (?, 'CZQO', 'BAW1212', 'REQUEST')", (self.t[0] - 600,))
        db.commit(); db.close()
        self.assertTrue(cpdlc.rcl_requested(path, "baw1212", 3600, lambda: self.t[0]))
        self.assertFalse(cpdlc.rcl_requested(path, "BAW1212", 300, lambda: self.t[0]))
        self.assertFalse(cpdlc.rcl_requested(path, "DAL1", 3600, lambda: self.t[0]))

    def test_sent_once_and_marked(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        self.assertIsNone(self.rcl.tick())                              # already in flight
        c = self.q.done(1, True, "ok")
        self.rcl.done(c, True)
        self.assertTrue(self.rcl.already_sent("BAW1"))
        self.assertTrue(self.store.get("BAW1")["ntSent"])
        self.t[0] += 600
        self.poll()
        self.assertIsNone(self.rcl.tick())                              # never twice

    def _late_flight(self, cs="AAL3", etas="1215 1300"):
        rec = {"callsign": cs, "route": "A B", "routeEtas": etas, "trackedBy": ""}
        self.net.flights.append(rec)
        self.net.pos[cs] = (51.0, -9.0)
        self.net.pilots[cs] = {"groundspeed": 450}
        return rec

    def test_under_30_minutes_gets_the_voice_clearance_message_once(self):
        self._late_flight()
        self.net.flights.remove(self.rec)                               # only the late flight
        self.net.controllers = [{"callsign": "CZQO_CTR", "frequency": "128.1"}]
        self.poll(settled=False)
        self.rcl.tick()
        self.t[0] += r.START_DELAY_SECONDS + r.WARN_SECONDS + 1
        self.poll(settled=False)
        self.assertEqual(self.rcl.tick(), "AAL3")
        cmd = self.q.pending_for("CZQO_CTR")[0]
        self.assertTrue(cmd["args"]["text"].startswith(".msg AAL3 *THIS IS AN AUTOMATED MESSAGE* - You are currently less than 30 mins from your Oceanic Entry Point (OEP)."))
        self.assertIn("contact Gander Radio on 128.100 and obtain a voice clearance prior to entry", cmd["args"]["text"])      # the station name the pilot sees in CPDLC, and its frequency
        self.rcl.done(self.q.done(cmd["id"], True, "ok"), True)
        self.assertTrue(self.rcl.voice_sent("AAL3"))
        self.assertFalse(self.rcl.already_sent("AAL3"))                 # it is not an RCL reminder
        self.t[0] += r.SCAN_SECONDS + 1
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())                              # never twice

    def test_voice_message_not_sent_when_the_pilot_asked_or_warning_acknowledged(self):
        self._late_flight("AAL3")
        self._late_flight("AAL4")
        self.net.flights.remove(self.rec)
        self.nat.d["AAL3"] = {"callsign": "AAL3"}                       # has a request on natTrak
        self.rcl.ack("AAL4", "me")
        self.poll(settled=False)
        self.rcl.tick()
        self.t[0] += r.START_DELAY_SECONDS + r.WARN_SECONDS + 1
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())

    def test_history_records_each_step(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        c = self.q.done(1, True, "ok")
        self.rcl.done(c, True)
        h = self.rcl.status()["history"]
        self.assertEqual([x["kind"] for x in h], ["sent", "message"])       # newest first
        self.assertTrue(all(x["callsign"] == "BAW1" and x["ts"] for x in h))

    def test_failure_retries_then_gives_up(self):
        self.poll()
        for n in range(r.MAX_TRIES):
            self.assertEqual(self.rcl.tick(), "BAW1")
            c = self.q.done(n + 1, False, "autotype is off")
            self.rcl.done(c, False, "autotype is off")
            self.assertIsNone(self.rcl.tick())                          # waits before trying again
            self.t[0] += r.RETRY_FAIL_SECONDS + 1
            self.poll()
        self.assertIsNone(self.rcl.tick())
        self.assertFalse(self.rcl.already_sent("BAW1"))

    def test_switch_off(self):
        self.poll()
        self.rcl.set_enabled(False)
        self.assertIsNone(self.rcl.tick())
        self.rcl.set_enabled(True)
        self.assertIsNone(self.rcl.tick())                              # switching it on starts the usual "starting in 10 seconds" countdown, not an instant burst
        self.assertEqual(self.rcl.status()["startingInSeconds"], r.WARN_SECONDS)
        self.t[0] += r.WARN_SECONDS + 1
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")

    def test_stop_cancels_contact_me_that_is_queued_or_already_collected(self):
        self.poll()
        self.q.add("CZQO_CTR", "contactme", "AAL1", {"text": ".contactme"}, by=r.CONTACT_BY)
        self.q.add("CZQO_CTR", "contactme", "AAL2", {"text": ".contactme"}, by=r.CONTACT_BY)
        self.q.add("CZQO_CTR", "contactme", "UAL3", {"text": ".contactme"}, by="Gary Thomas")      # started by hand: Stop leaves it alone
        self.rcl.contacted.update({"AAL1", "AAL2"})
        got = self.q.pending_for("CZQO_CTR")                                                       # the plugin has collected all three
        self.assertEqual(len(got), 3)
        self.assertEqual(self.rcl.contact_waiting("CZQO_CTR"), 2)
        self.assertEqual(self.rcl.status()["contactLeft"], 2)
        self.rcl.stop()
        self.assertEqual(self.rcl.contact_waiting("CZQO_CTR"), 0)
        self.assertEqual(self.rcl.contacted, set())                                               # never typed: the next round may call them
        notice = self.q.pending_for("CZQO_CTR")
        self.assertEqual([(c["type"], c["id"]) for c in notice], [("cancel", got[0]["id"]), ("cancel", got[1]["id"])])   # the plugin is told to drop them
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])                                       # once
        self.assertEqual(self.q.status(got[2]["id"])["state"], "delivered")

    def test_switch_off_also_cancels_contact_me(self):
        self.poll()
        cid = self.q.add("CZQO_CTR", "contactme", "AAL1", {"text": ".contactme"}, by=r.CONTACT_BY)
        self.rcl.set_enabled(False)
        self.assertEqual(self.q.status(cid)["state"], "failed")
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])                                       # never collected: nothing to tell the plugin

    def test_inside_or_through_the_oca_is_never_due(self):
        self.assertTrue(self.rcl.due(self.rec))
        self.net.pos["BAW1"] = (55.0, -30.0)                            # mid-Atlantic
        self.assertFalse(self.rcl.due(self.rec))
        self.dist[0] = 50
        self.rec["routeEtas"] = "-- --"
        self.assertFalse(self.rcl.due(self.rec))                        # no times and close to a route fix, still inside
        self.net.pos["BAW1"] = (51.0, -5.0)                             # east of Shanwick
        self.rec["direction"] = True                                    # eastbound = through it
        self.assertFalse(self.rcl.due(self.rec))
        self.rec["direction"] = False                                   # westbound = about to enter
        self.dist[0] = 400
        self.assertTrue(self.rcl.due(self.rec))
        self.net.pos["BAW1"] = (48.0, -60.0)                            # west of Gander
        self.assertFalse(self.rcl.due(self.rec))                        # westbound and past the area
        self.rec["direction"] = True
        self.assertTrue(self.rcl.due(self.rec))                         # eastbound and not yet in it

    def test_first_check_waits_a_minute_then_the_ten_second_warning(self):
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())                              # just came online: EuroScope is still receiving data
        self.assertEqual(r.START_DELAY_SECONDS, 60)
        self.t[0] += r.START_DELAY_SECONDS + 1
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())
        self.assertEqual(self.rcl.status()["startingInSeconds"], r.WARN_SECONDS - 1)     # the pop-up counts down
        self.t[0] += r.WARN_SECONDS
        self.poll(settled=False)
        self.assertEqual(self.rcl.tick(), "BAW1")

    def test_contact_me_waits_for_the_first_batch(self):
        self.poll(settled=False)
        self.rcl.tick()
        self.assertFalse(self.rcl.first_round_done())                   # first check not made yet
        self.t[0] += r.START_DELAY_SECONDS + r.WARN_SECONDS + 1
        self.poll(settled=False)
        self.assertEqual(self.rcl.tick(), "BAW1")
        self.assertFalse(self.rcl.first_round_done())                   # typing
        self.rcl.done(self.q.done(self.q.pending_for("CZQO_CTR")[0]["id"], True, "ok"), True)
        self.assertTrue(self.rcl.first_round_done())
        self.rcl.set_enabled(False)
        self.rcl.scanned = False
        self.assertTrue(self.rcl.first_round_done())                    # switched off: nothing to wait for

    def test_baseline_skips_flights_already_in_the_oca(self):
        inside = {"callsign": "DLH2", "route": "A B", "routeEtas": "-- --", "trackedBy": ""}
        late = {"callsign": "AAL3", "route": "A B", "routeEtas": "1210 1300", "trackedBy": ""}
        self.net.flights = [inside, late, self.rec]
        for cs, pos in (("DLH2", (55.0, -35.0)), ("AAL3", (51.0, -9.0))):
            self.net.pos[cs] = pos
            self.net.pilots[cs] = {"groundspeed": 450}
        self.dist[0] = 100
        self.rcl.ack("AAL3", "me")                                      # (a flight this close would get the voice message instead: keep that out of this test)
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())
        self.t[0] += r.START_DELAY_SECONDS + r.WARN_SECONDS + 1
        self.poll(settled=False)
        self.assertEqual(self.rcl.tick(), "BAW1")                       # only the flight that still has time gets the reminder
        self.assertEqual(self.rcl.baseline, {"DLH2", "AAL3"})
        self.net.pos["DLH2"] = (51.0, -9.0)                             # even if it later looks eligible it stays handled
        self.assertFalse(self.rcl.due(inside))

    def test_new_session_after_a_long_gap(self):
        self.poll(settled=False)
        self.rcl.tick()
        self.t[0] += r.START_DELAY_SECONDS + 1
        self.poll(settled=False)
        self.rcl.tick()
        self.t[0] += r.SENDER_GAP_RESET + 100                           # nobody online for a long while
        self.assertIsNone(self.rcl.tick())
        self.assertIsNone(self.rcl.sender_since)
        self.poll(settled=False)
        self.assertIsNone(self.rcl.tick())                              # the five minutes start again


if __name__ == "__main__":
    unittest.main()


class EntryInfoTests(Base):
    def test_entry_info(self):
        self.assertEqual(r.entry_info("A B C", "1230 1300 1330", 12 * 60), (30, "A", "1230"))
        self.assertEqual(r.entry_info("A B C", "-- 1300 1330", 12 * 60), (60, "B", "1300"))
        self.assertEqual(r.entry_info("A B", "-- --", 0), (None, "", ""))


class StuckTests(Base):
    """The 'Sending reminder' box must never stay up once nothing is being typed."""
    def release(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        self.assertGreater(self.rcl.status()["sending"], 0)

    def test_switching_off_clears_sending(self):
        self.release()
        self.rcl.set_enabled(False)
        st = self.rcl.status()
        self.assertEqual((st["sending"], st["inflight"], st["batch"]["total"]), (0, 0, 0))

    def test_sender_leaving_clears_sending(self):
        self.release()
        self.t[0] += r.INFLIGHT_SECONDS + 1                             # plugin stopped polling: the command never came back
        self.assertEqual(self.rcl.status()["sending"], 0)

    def test_unanswered_command_expires_and_is_marked_failed(self):
        self.release()
        self.assertEqual(self.rcl.status()["inflight"], 1)
        self.t[0] += r.INFLIGHT_SECONDS + 1
        self.poll()
        st = self.rcl.status()
        self.assertEqual((st["inflight"], st["sending"]), (0, 0))
        self.assertEqual(st["batch"]["failed"], [])                    # a retry is still to come, so it is not a failure yet

    def test_stop_cancels_an_uncollected_command(self):
        self.release()
        self.rcl.stop()
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])           # never handed to the plugin
        self.assertEqual(self.rcl.status()["sending"], 0)



class RetryTests(Base):
    def test_failure_waiting_for_its_retry_is_not_sending(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        c = self.q.done(1, False, "no")
        self.rcl.done(c, False, "no")
        st = self.rcl.status()
        self.assertEqual((st["sending"], st["inflight"], st["batch"]["failed"]), (0, 0, []))     # the panel can close; the retry is not a failure
        self.t[0] += r.RETRY_FAIL_SECONDS + 1
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")                      # and it is still retried
        self.assertEqual(self.rcl.status()["sending"], 1)

    def test_given_up_flight_is_counted_failed_once(self):
        self.poll()
        for n in range(r.MAX_TRIES):
            self.assertEqual(self.rcl.tick(), "BAW1")
            c = self.q.done(n + 1, False, "no")
            self.rcl.done(c, False, "no")
            self.t[0] += r.RETRY_FAIL_SECONDS + 1
            self.poll()
        st = self.rcl.status()
        self.assertEqual((st["sending"], st["batch"]["failed"]), (0, ["BAW1"]))

    def test_start_now_runs_the_check_at_once(self):
        self.poll()
        self.rcl.next_scan = self.t[0] + 600
        self.rcl.run_now()
        self.assertEqual(self.rcl.tick(), "BAW1")

    def test_failed_typing_is_retried_in_a_minute(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        c = self.q.done(1, False, "Windows would not let the plugin bring EuroScope to the front")
        self.rcl.done(c, False, "Windows would not let the plugin bring EuroScope to the front")
        self.assertIn("front", self.rcl.status()["error"])
        self.t[0] += r.RETRY_FAIL_SECONDS - 5
        self.poll()
        self.assertIsNone(self.rcl.tick())
        self.t[0] += 10
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")


class QuickFollowTests(Base):
    def test_a_finished_reminder_wakes_the_loop(self):
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        self.rcl.wake.clear()
        got = self.q.pending_for("CZQO_CTR")                            # (collecting them marks them taken, so ask once)
        cmd = got[0] if got else {"callsign": "BAW1"}
        self.rcl.done(cmd, True)
        self.assertTrue(self.rcl.wake.is_set())                       # the next one need not wait for the 10 s tick


class TenMinuteScanTests(Base):
    def test_a_flight_that_becomes_due_waits_for_the_next_scan(self):
        self.poll()
        self.net.flights = []                                           # nothing due at the first scan
        self.assertIsNone(self.rcl.tick())
        self.net.flights = [self.rec]
        self.t[0] += 60
        self.poll()
        self.assertIsNone(self.rcl.tick())                              # only one minute later: not scanned yet
        self.t[0] += r.SCAN_SECONDS
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")                       # the next scan finds it

    def test_the_scan_collects_a_batch_and_queues_it_together(self):
        rec2 = {"callsign": "BAW2", "route": "A B", "routeEtas": "1300 1330", "trackedBy": ""}
        self.net.flights = [self.rec, rec2]
        self.net.pos["BAW2"] = (51.0, -8.0)
        self.net.pilots["BAW2"] = {"groundspeed": 450}
        self.poll()
        self.rcl.tick()
        self.assertEqual(self.rcl.status()["batch"]["total"], 2)
        c = self.q.pending_for("CZQO_CTR")
        self.assertEqual({x["callsign"] for x in c}, {"BAW1", "BAW2"})  # both are queued in the same tick: the plugin types them in one run
        self.assertIsNone(self.rcl.tick())                              # and nothing is queued twice

    def test_status_has_no_ask_first(self):
        st = self.rcl.status()
        for k in ("confirm", "waiting", "prompt"):
            self.assertNotIn(k, st)


class WarningTests(Base):
    """A flight under 30 minutes from oceanic entry with no request is listed so the controller can act by voice."""
    def late_flight(self):
        self.rec["routeEtas"] = "1215 1230"                             # 15 minutes from now (12:00)

    def test_warning_lists_the_flight_with_its_minutes(self):
        self.late_flight()
        self.poll()
        self.rcl.tick()
        self.assertEqual(self.rcl.status()["voice"], [{"callsign": "BAW1", "minutes": 15}])
        self.assertIsNone(self.rcl.tick())                              # too late for the reminder: nothing is typed

    def test_warning_works_with_auto_rcl_off_and_no_sender(self):
        self.late_flight()
        self.rcl.set_enabled(False)
        self.rcl.tick()
        self.assertEqual([v["callsign"] for v in self.rcl.status()["voice"]], ["BAW1"])

    def test_warning_clears_once_the_flight_has_asked_on_nattrak(self):
        self.late_flight()
        self.rcl.tick()
        self.nat.d = {"BAW1": {}}
        self.rcl.tick()
        self.assertEqual(self.rcl.status()["voice"], [])

    def test_acknowledging_clears_the_warning_for_everyone(self):
        self.late_flight()
        self.rcl.tick()
        self.assertTrue(self.rcl.ack("baw1", "CZQO_CTR (Test)"))
        self.assertEqual(self.rcl.status()["voice"], [])
        self.t[0] += 30
        self.rcl.tick()
        self.assertEqual(self.rcl.status()["voice"], [])                # stays acknowledged
        self.assertIn("acknowledged", [h["kind"] for h in self.rcl.history()])

    def test_acknowledging_rejects_a_bad_callsign(self):
        self.assertFalse(self.rcl.ack("", "x"))

    def test_acknowledge_all_clears_every_warning_with_one_history_line(self):
        self.late_flight()
        self.rcl.tick()
        self.assertEqual(self.rcl.ack_all("CZQO_CTR (Test)"), 1)
        self.assertEqual(self.rcl.status()["voice"], [])
        self.assertEqual(self.rcl.ack_all("CZQO_CTR (Test)"), 0)


class CountdownTests(Base):
    def first_scan_done(self):
        self.net.flights = []
        self.poll()
        self.rcl.tick()                                                 # the first scan found nothing; the next one is SCAN_SECONDS away
        self.net.flights = [self.rec]

    def test_no_countdown_until_ten_seconds_before_the_scan(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS - 120
        self.poll(); self.rcl.tick()
        self.assertIsNone(self.rcl.status()["startingInSeconds"])

    def test_countdown_shows_in_the_last_ten_seconds_when_something_will_be_sent(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS - 8
        self.poll(); self.assertIsNone(self.rcl.tick())
        st = self.rcl.status()
        self.assertEqual(st["startingCount"], 1)
        self.assertTrue(0 <= st["startingInSeconds"] <= r.WARN_SECONDS)

    def test_no_countdown_when_nothing_is_due(self):
        self.first_scan_done()
        self.net.flights = []
        self.t[0] += r.SCAN_SECONDS - 8
        self.poll(); self.rcl.tick()
        self.assertIsNone(self.rcl.status()["startingInSeconds"])

    def test_postpone_moves_the_check_five_minutes(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS - 8
        self.poll(); self.rcl.tick()
        self.rcl.postpone()
        self.assertIsNone(self.rcl.status()["startingInSeconds"])
        self.t[0] += 20
        self.poll(); self.assertIsNone(self.rcl.tick())                 # the old check time has passed, nothing is typed
        self.t[0] += r.POSTPONE_SECONDS - 40
        self.poll(); self.assertIsNone(self.rcl.tick())
        self.t[0] += 60
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")          # about five minutes after the original time it goes ahead


class PostponeAndRadioTests(Base):
    def first_scan_done(self):
        self.net.flights = []
        self.poll()
        self.rcl.tick()
        self.net.flights = [self.rec]

    def test_pause_until_run_by_hand(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.rcl.pause(None)
        self.poll(); self.assertIsNone(self.rcl.tick())
        self.assertTrue(self.rcl.status()["paused"])
        self.t[0] += 900
        self.poll(); self.assertIsNone(self.rcl.tick())                 # still nothing, many minutes later
        self.rcl.run_now()
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")          # run by hand: goes straight away
        self.assertFalse(self.rcl.status()["paused"])

    def test_timed_pause_ends_with_the_usual_countdown(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.rcl.pause(10)
        self.t[0] += 9 * 60
        self.poll(); self.assertIsNone(self.rcl.tick())
        self.t[0] += 70
        self.poll(); self.assertIsNone(self.rcl.tick())                 # over, but the pop-up time comes first
        self.t[0] += r.WARN_SECONDS + 1
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")

    def test_resume_ends_the_pause(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.rcl.pause(None)
        self.rcl.resume()
        self.t[0] += r.WARN_SECONDS + 1
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")

    def test_nothing_is_typed_while_the_radio_is_busy(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.poll()
        self.rcl.set_radio_busy("CZQO_CTR", True)
        self.assertIsNone(self.rcl.tick())
        self.assertTrue(self.rcl.status()["radioBusy"])
        self.t[0] += 4
        self.rcl.set_radio_busy("CZQO_CTR", True)                       # still being reported
        self.poll(); self.assertIsNone(self.rcl.tick())
        self.t[0] += 1
        self.rcl.set_radio_busy("CZQO_CTR", False)                      # quiet now, but a short pause first
        self.poll(); self.assertIsNone(self.rcl.tick())
        self.t[0] += r.VOICE_QUIET_SECONDS + 0.5
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")

    def test_a_lost_report_does_not_hold_it_for_ever(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.poll()
        self.rcl.set_radio_busy("CZQO_CTR", True)                       # the display closed while busy
        self.t[0] += r.VOICE_HOLD_SECONDS + 1
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")

    def test_another_controllers_radio_does_not_hold_it(self):
        self.first_scan_done()
        self.t[0] += r.SCAN_SECONDS + 5
        self.poll()
        self.rcl.set_radio_busy("CZQO_FSS", True)
        self.assertEqual(self.rcl.tick(), "BAW1")


class FakeContact:
    def __init__(self): self.calls, self.entered = ["AAL9", "DLH4"], []
    def aircraft(self, position): return list(self.calls)
    def entering(self, position): return list(self.entered)


class StartupAndContactTests(Base):
    def setUp(self):
        super().setUp()
        self.rcl.confirm_first = True
        self.rcl.contact = FakeContact()

    def settle(self):
        self.poll()
        self.t[0] += 1

    def test_first_round_waits_for_a_yes_and_lists_both(self):
        self.settle(); self.assertIsNone(self.rcl.tick())
        su = self.rcl.status()["startup"]
        self.assertTrue(su["ask"])
        self.assertEqual(su["rcl"], ["BAW1"])
        self.assertEqual(su["contact"], ["AAL9", "DLH4"])
        self.assertEqual(su["seconds"], r.EST_RCL_SECONDS + 2 * r.EST_CONTACT_SECONDS)
        self.t[0] += 120
        self.poll(); self.assertIsNone(self.rcl.tick())                 # still nothing without the Yes
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])

    def test_yes_sends_contact_me_first_then_the_reminders(self):
        self.settle(); self.rcl.tick()
        self.rcl.startup_answer(True)
        self.poll(); self.assertIsNone(self.rcl.tick())                 # contact messages are queued, the reminder waits for them
        got = self.q.pending_for("CZQO_CTR")
        self.assertEqual([c["type"] for c in got], ["contactme", "contactme"])
        self.assertEqual([c["callsign"] for c in got], ["AAL9", "DLH4"])
        for c in got: self.q.done(c["id"], True, "ok")
        self.t[0] += 3
        self.poll(); self.assertEqual(self.rcl.tick(), "BAW1")          # now the RCL reminder
        self.assertFalse(self.rcl.status()["startup"]["ask"])

    def test_vatsys_bridge_sends_at_once_with_no_question(self):
        # the bridge sends the messages itself: no start-up box, no countdown, Contact Me first and then the reminders
        self.settle(); self.rcl.note_poll("CZQO_CTR", "vatsys")
        self.assertIsNone(self.rcl.tick())
        st = self.rcl.status()
        self.assertFalse(st["startup"]["ask"])
        self.assertIsNone(st["startingInSeconds"])
        got = self.q.pending_for("CZQO_CTR")
        self.assertEqual([c["type"] for c in got], ["contactme", "contactme"])
        for c in got: self.q.done(c["id"], True, "ok")
        self.t[0] += 3
        self.poll(); self.rcl.note_poll("CZQO_CTR", "vatsys")
        self.assertEqual(self.rcl.tick(), "BAW1")

    def test_nothing_is_sent_for_60_seconds_after_opening_a_position(self):
        self.rcl.startup = "go"
        self.assertEqual(r.START_DELAY_SECONDS, 60)
        self.poll(settled=False); self.assertIsNone(self.rcl.tick())   # the controller has just opened the position
        for _ in range(5):
            self.t[0] += 10
            self.poll(settled=False); self.assertIsNone(self.rcl.tick())
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])            # 50 seconds in: no Contact Me yet
        self.t[0] += 15
        self.poll(settled=False); self.rcl.tick()
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])            # 65 seconds: the 10 second pop-up runs first
        self.t[0] += r.WARN_SECONDS + 1
        self.poll(settled=False); self.rcl.tick()
        self.assertEqual([c["type"] for c in self.q.pending_for("CZQO_CTR")], ["contactme", "contactme"])

    def test_a_euroscope_sender_is_still_asked(self):
        self.settle(); self.rcl.tick()
        self.assertTrue(self.rcl.status()["startup"]["ask"])

    def test_postpone_asks_again_later(self):
        self.settle(); self.rcl.tick()
        self.rcl.startup_answer(False)
        self.assertFalse(self.rcl.status()["startup"]["ask"])
        self.t[0] += r.POSTPONE_SECONDS - 5
        self.poll(); self.rcl.tick()
        self.assertFalse(self.rcl.status()["startup"]["ask"])
        self.t[0] += 10
        self.poll(); self.rcl.tick()
        self.assertTrue(self.rcl.status()["startup"]["ask"])

    def test_nothing_to_send_means_no_question(self):
        self.net.flights = []
        self.rcl.contact.calls = []
        self.settle(); self.rcl.tick()
        self.assertFalse(self.rcl.status()["startup"]["ask"])
        self.assertEqual(self.rcl.startup, "go")

    def test_contact_me_is_only_for_the_first_round_not_every_10_minutes(self):
        self.rcl.startup = "go"
        self.settle(); self.rcl.tick()                                    # first round: both are called
        first = [c for c in self.q.pending_for("CZQO_CTR") if c["type"] == "contactme"]
        self.assertEqual([c["callsign"] for c in first], ["AAL9", "DLH4"])
        for c in first: self.q.done(c["id"], True, "ok")
        self.rcl.contact.calls = ["AAL9", "DLH4", "SAS7"]                # one more arrives
        self.t[0] += r.SCAN_SECONDS + 1
        self.poll(); self.rcl.tick()
        self.assertEqual([c for c in self.q.pending_for("CZQO_CTR") if c["type"] == "contactme"], [])     # the later rounds no longer call anyone

    def test_entry_option_is_off_by_default(self):
        self.assertFalse(self.rcl.contact_at_entry)
        self.assertFalse(self.rcl.status()["contactAtEntry"])
        self.rcl.startup = "go"
        self.settle(); self.rcl.tick()
        for c in self.q.pending_for("CZQO_CTR"): self.q.done(c["id"], True, "ok")
        self.rcl.contact.entered = ["SAS7"]
        self.t[0] += 15
        self.poll(); self.rcl.tick()
        self.assertEqual([c for c in self.q.pending_for("CZQO_CTR") if c["type"] == "contactme"], [])

    def test_entry_option_calls_each_new_aircraft_once_as_it_enters(self):
        self.rcl.startup = "go"
        self.settle(); self.rcl.tick()
        for c in self.q.pending_for("CZQO_CTR"): self.q.done(c["id"], True, "ok")
        self.rcl.set_contact_at_entry(True)
        self.assertTrue(self.rcl.status()["contactAtEntry"])
        self.rcl.contact.entered = ["SAS7", "AAL9"]                       # AAL9 was already called in the first round
        self.t[0] += 15
        self.poll(); self.rcl.tick()
        got = [c for c in self.q.pending_for("CZQO_CTR") if c["type"] == "contactme"]
        self.assertEqual([c["callsign"] for c in got], ["SAS7"])
        for c in got: self.q.done(c["id"], True, "ok")
        self.t[0] += 15
        self.poll(); self.rcl.tick()
        self.assertEqual([c for c in self.q.pending_for("CZQO_CTR") if c["type"] == "contactme"], [])     # never twice

    def test_entry_option_is_remembered(self):
        self.rcl.set_contact_at_entry(True)
        again = r.RclAuto(self.store, self.q, self.net, None, lambda route, pos: None, ("CZQO", "EGGX"), now=lambda: 0.0, start=False)
        self.assertTrue(again.contact_at_entry)

    def test_telex_hook_gets_the_new_aircraft(self):
        got = []
        self.rcl.contact_hook = lambda pos, calls: got.append((pos, calls))
        self.rcl.startup = "go"
        self.settle(); self.rcl.tick()
        self.assertEqual(got, [("CZQO_CTR", ["AAL9", "DLH4"])])


class CommAwareMessageTests(Base):
    def test_the_message_follows_who_the_pilot_is_talking_to(self):
        self.net.comm_for = lambda cs: {"kind": "domestic", "by": "CZUL_CTR", "freq": "132.000"}
        self.first_scan_done() if hasattr(self, "first_scan_done") else None
        self.t[0] += r.SCAN_SECONDS + 5
        self.poll()
        self.assertEqual(self.rcl.tick(), "BAW1")
        txt = self.q.pending_for("CZQO_CTR")[-1]["args"]["text"]
        self.assertIn("You are with CZUL CTR on 132.000", txt)


class NatFssAndOtherOceanicTests(Base):
    def test_nat_fss_is_gander_radio_eastbound_and_shanwick_radio_otherwise(self):
        self.assertEqual(self.rcl.station_for("NAT_FSS", {"direction": True, "track": "A"}), "Gander Radio")
        self.assertEqual(self.rcl.station_for("NAT_FSS", {"direction": False, "track": "A"}), "Shanwick Radio")
        self.assertEqual(self.rcl.station_for("NAT_FSS", {"direction": True, "track": "T9"}), "Shanwick Radio")      # Tango routes are Shanwick's in both directions
        self.assertNotIn("Shanwick", self.rcl.station_for("CZQO_CTR", {"direction": False, "track": "A"}))             # a single-OCA position keeps its own name

    def test_flights_with_santa_maria_bodo_reykjavik_or_new_york_are_left_alone(self):
        for by in ("LPPO_FSS", "ENOB_CTR", "BIRD_FSS", "KZWY_CTR"):
            self.net.comm_for = lambda cs, by=by: {"kind": "oceanic", "by": by, "freq": "127.000"}
            self.assertFalse(self.rcl.due(self.rec), by)
        self.net.comm_for = lambda cs: {"kind": "domestic", "by": "CZUL_CTR", "freq": "132.000"}
        self.assertTrue(self.rcl.due(self.rec))


class ThroughOceanicTests(unittest.TestCase):
    """A flight that has come out of oceanic airspace is "past" wherever it is, however far south or north of the area."""

    def test_westbound_now_over_the_us_or_canada(self):
        self.assertEqual(r.oca_state((40.5, -73.8), False), "past")       # New York
        self.assertEqual(r.oca_state((28.0, -80.5), False), "past")       # Florida
        self.assertEqual(r.oca_state((64.0, -60.0), False), "past")

    def test_eastbound_now_over_europe(self):
        self.assertEqual(r.oca_state((40.0, -4.0), True), "past")         # Spain
        self.assertEqual(r.oca_state((52.0, 0.0), True), "past")

    def test_still_before(self):
        self.assertEqual(r.oca_state((45.0, -70.0), True), "before")      # eastbound, still over Canada
        self.assertEqual(r.oca_state((50.0, 5.0), False), "before")       # westbound, still over Europe
        self.assertEqual(r.oca_state((50.0, -30.0), True), "inside")
        self.assertEqual(r.oca_state((43.0, -40.0), False), "inside")      # OTA620: dipped to 43N040W on its way to New York, not waiting to enter
        self.assertEqual(r.oca_state((41.5, -45.0), False), "inside")
