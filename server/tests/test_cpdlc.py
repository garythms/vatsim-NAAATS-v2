import json, os, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import cpdlc as c
os.environ.setdefault("VNAAATS_APP_ONLY", "off")      # these tests sign in as a plain client; test_app_only.py covers the app-only rule
import vnaaats_server as s


class FakeHoppie:
    """Stands in for hoppie.nl: records what we send, plays back what 'pilots' sent."""
    def __init__(self):
        self.sent, self.queue, self.online, self.refuse = [], [], set(), False

    def __call__(self, url, data):
        f = {k: v[0] for k, v in urllib.parse.parse_qs(data.decode(), keep_blank_values=True).items()}
        self.sent.append(f)
        if self.refuse:
            return "error {callsign already in use}"
        if f["type"] == "poll":
            out, self.queue = self.queue, []
            return "ok " + " ".join("{%s %s {%s}}" % ((q[0], q[2] if len(q) > 2 else "cpdlc", q[1])) for q in out)
        if f["type"] == "ping":
            return "ok {%s}" % " ".join(x for x in f["packet"].split() if x in self.online)
        return "ok"


def make(auto=True, **kw):
    hop = FakeHoppie()
    st = c.CpdlcStation(os.path.join(tempfile.mkdtemp(), "c.db"), c.HoppieClient("http://x", "code", "CZQO", http=hop), auto_accept=auto, **kw)
    return hop, st


class ProtocolTests(unittest.TestCase):
    def test_parse_poll(self):
        head, blocks, _ = c.parse_blocks("ok {LOVV cpdlc {/data2/15//WU/CONTACT @WIEN SOUTH CTR@ @133.80}} {BAW1 telex {hello}}")
        self.assertEqual(head, "ok")
        self.assertEqual(blocks[0], ("LOVV", "cpdlc", "/data2/15//WU/CONTACT @WIEN SOUTH CTR@ @133.80"))
        self.assertEqual(blocks[1][1], "telex")
        self.assertEqual(c.parse_blocks("ok ")[1], [])
        self.assertEqual(c.parse_blocks("error {bad logon}")[0], "error")

    def test_parse_packet(self):
        self.assertEqual(c.parse_cpdlc_packet("/data2/15//WU/CONTACT @X@ 133/80"), {"min": 15, "mrn": None, "ra": "WU", "text": "CONTACT @X@ 133/80"})
        self.assertEqual(c.parse_cpdlc_packet("/data2/3/2/N/WILCO")["mrn"], 2)
        self.assertIsNone(c.parse_cpdlc_packet("hello"))
        self.assertEqual(c.readable("DESCEND TO @FL330@"), "DESCEND TO FL330")


class StationTests(unittest.TestCase):
    def test_logon_auto_accept_and_connected(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        self.assertTrue(st.is_connected("BAW123"))
        acc = [x for x in hop.sent if x["type"] == "cpdlc"][0]
        self.assertEqual((acc["to"], acc["from"], acc["packet"]), ("BAW123", "CZQO", "/data2/1/5/NE/LOGON ACCEPTED"))
        self.assertEqual(st.status()["connected"][0]["callsign"], "BAW123")

    def test_telex_clearance_request_reaches_the_list(self):
        hop, st = make()
        hop.queue = [("BAW2606", "OCEAN REQUEST ENTRY POINT: VENER AT: 0812Z REQ: M0.85 FL370", "telex")]
        st.poll_once()
        reqs = st.status()["rclRequests"]
        self.assertEqual([r["callsign"] for r in reqs], ["BAW2606"])
        rep = [x for x in hop.sent if x["type"] == "telex"]
        self.assertEqual(rep[0]["to"], "BAW2606")
        self.assertIn("RCL BEING PROCESSED. STAND BY", rep[0]["packet"])

    def test_send_telex_to_pilot_not_on_cpdlc(self):
        hop, st = make()
        st.send_telex("BAW2606", "CLX 1103 CLRD TO KMIA", by="NAT_FSS (A)")
        t = [x for x in hop.sent if x["type"] == "telex"][0]
        self.assertEqual((t["to"], t["packet"]), ("BAW2606", "CLX 1103 CLRD TO KMIA"))

    def test_long_telex_is_split_in_order(self):
        import cpdlc
        import commands
        hop, st = make()
        st.send_telex("BAW2606", commands.NATMSG_AUTO, by="AUTO")
        parts = [x["packet"] for x in hop.sent if x["type"] == "telex"]
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= cpdlc.TELEX_PART for p in parts))
        joined = " ".join(parts)
        self.assertTrue(joined.startswith("THIS IS AN AUTOMATED MESSAGE - YOUR FLIGHT PLAN"))
        self.assertTrue(joined.endswith("HTTPS://GANDEROCEANIC.CA/"))

    def test_other_telex_is_logged_and_unseen(self):
        hop, st = make()
        hop.queue = [("BAW2606", "HELLO CAN YOU HELP", "telex")]
        st.poll_once()
        self.assertEqual(st.status()["rclRequests"], [])

    def test_logon_accept_sends_only_the_acceptance(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        sent = [x["packet"] for x in hop.sent if x["type"] == "cpdlc"]
        self.assertEqual(sent, ["/data2/1/5/NE/LOGON ACCEPTED"])           # the squawk instruction now comes with the processed message

    def test_request_text_gives_mach_and_level(self):
        f = c.parse_rcl_text
        self.assertEqual(f("OCEAN REQUEST ENTRY POINT: VENER AT: 0812Z REQ: M0.85 FL370"), {"mach": 85, "level": 370, "max": None})
        self.assertEqual(f("REQUEST CLEARANCE M086 F400"), {"mach": 86, "level": 400, "max": None})
        for t in ("REQUEST MACH 0.84M FLIGHT LEVEL FL350 MAX FL350", "REQ M.84 FL350", "REQUEST MACH .84 FL350", "REQ: M84 FL350", "REQ 0.84M FL350", "REQUEST MACH: 0.84 FL350"):
            self.assertEqual((f(t)["mach"], f(t)["level"]), (84, 350), t)
        self.assertEqual(f("OCEANIC CLEARANCE REQUEST"), {"mach": None, "level": None, "max": None})

    def test_rcl_enrich_uses_the_asked_mach(self):
        class Nat:
            error = None
            def by_callsign(self): return {}
        class Store:
            def get(self, cs): return {"assignedLevel": 380, "assignedMach": 0, "route": "", "routeEtas": ""}
        out = s.rcl_enrich([{"id": 1, "ts": 1.0, "callsign": "BAW9", "text": "OCEAN REQUEST ENTRY POINT: DOGAL AT: 1138Z REQ: M0.86 FL400"}], Nat(), Store(), None)
        self.assertEqual((out[0]["mach"], out[0]["level"]), (86, 400))

    def test_old_messages_are_not_shown(self):
        clock = [1_000_000.0]
        hop, st = make(now=lambda: clock[0])
        st._store("DOWN", "BAW123", 1, None, "Y", "REQUEST LOGON", "", 1)          # yesterday's logon
        st._store("UP", "BAW123", 2, 1, "NE", "LOGON ACCEPTED", "", 1)
        clock[0] += 86400
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]                     # logs on again today
        st.poll_once()
        texts = [(x["text"], x["ts"]) for x in st.messages("BAW123")]
        self.assertTrue(texts and all(ts >= clock[0] - 120 for _, ts in texts), texts)   # nothing from yesterday
        self.assertTrue(any(t.startswith("REQUEST LOGON") for t, _ in texts))
        clock[0] += 7 * 3600                                                     # still connected, but the old part ages out
        self.assertEqual(st.messages(), [])

    def test_old_mail_is_not_unread_and_reply_clears(self):
        hop, st = make()
        hop.queue = [("OLD1", "/data2/9//Y/REQUEST LEVEL FL360")]       # waiting at Hoppie, pilot is not logged on
        st.poll_once()
        self.assertEqual(st.unread(), {})
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        hop.queue = [("BAW123", "/data2/6//Y/REQUEST LEVEL FL380")]
        st.poll_once()
        self.assertEqual(st.unread(), {"BAW123": 1})
        st.send("BAW123", "ROGER", ra="NE")
        self.assertEqual(st.unread(), {})

    def test_initial_roger_sounds_but_does_not_flash(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        up = st.send("BAW123", c.entry_contact_text("CZQO"), ra="R")
        hop.queue = [("BAW123", "/data2/6/%d/N/ROGER" % up["min"])]
        st.poll_once()
        self.assertEqual(st.unread(), {})                                # no flashing
        self.assertEqual(st.quiet(), {"BAW123": 1})                      # but counted for the sound
        self.assertEqual(st.status()["quiet"], {"BAW123": 1})
        hop.queue = [("BAW123", "/data2/7//Y/REQUEST LEVEL FL380")]      # anything else still flashes
        st.poll_once()
        self.assertEqual(st.unread(), {"BAW123": 1})

    def test_unread_from_before_the_logon_does_not_stick(self):
        """A message the drawer cannot show (older than this logon) must not keep the badge and the flashing on."""
        hop, st = make()
        st._store("DOWN", "BAW123", 3, None, "Y", "REQUEST LEVEL FL380", state="OPEN", seen=0)       # unseen, from an earlier logon
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.now = lambda t=st.now(): t + 3600                                                         # the pilot logs on an hour later
        st.poll_once()
        self.assertTrue(st.is_connected("BAW123"))
        self.assertEqual(st.unread(), {})
        self.assertEqual([m["text"] for m in st.messages("BAW123") if not m["seen"]], [])

    def test_unread_outside_the_window_is_not_counted(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        st.db.execute("INSERT INTO cpdlc_messages (ts, dir, callsign, min, mrn, ra, text, state, seen, by, station) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (st.now() - 600, "DOWN", "BAW123", 9, None, "Y", "OLD REQUEST", "OPEN", 0, "", st.client.station))
        self.assertEqual(st.unread(), {})                                # older than this logon: never shown, so never counted
        hop.queue = [("BAW123", "/data2/7//Y/REQUEST LEVEL FL380")]
        st.poll_once()
        self.assertEqual(st.unread(), {"BAW123": 1})                     # a real new one still counts

    def test_manual_accept_waits(self):
        hop, st = make(auto=False)
        hop.queue = [("DLH1", "/data2/2//Y/REQUEST LOGON")]
        st.poll_once()
        self.assertFalse(st.is_connected("DLH1"))
        st.accept_logon("DLH1", 2)
        self.assertTrue(st.is_connected("DLH1"))

    def test_uplink_and_wilco(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        with self.assertRaises(ValueError):
            st.send("NOPE1", "CLIMB TO FL350")
        with self.assertRaises(ValueError):
            st.send("BAW123", "CLIMB", ra="XX")
        m = st.send("BAW123", "climb to and maintain @fl350@", "WU", by="CZQO_CTR (Gary)")
        self.assertEqual((m["dir"], m["text"], m["state"], m["by"]), ("UP", "CLIMB TO AND MAINTAIN @FL350@", "SENT", "CZQO_CTR (Gary)"))
        self.assertEqual(hop.sent[-1]["packet"], "/data2/2//WU/CLIMB TO AND MAINTAIN @FL350@")
        hop.queue = [("BAW123", "/data2/6/%d/N/WILCO" % m["min"])]
        st.poll_once()
        self.assertEqual([x for x in st.messages("BAW123") if x["dir"] == "UP" and x["min"] == m["min"]][0]["state"], "WILCO")
        self.assertEqual(st.unread()["BAW123"], 1)
        st.mark_seen("BAW123")
        self.assertEqual(st.unread(), {})

    def test_pilot_request_opens_and_is_answered(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        hop.queue = [("BAW123", "/data2/7//Y/REQUEST CLIMB TO FL370")]
        st.poll_once()
        req = [x for x in st.messages("BAW123") if x["text"].startswith("REQUEST CLIMB")][0]
        self.assertEqual((req["state"], req["seen"]), ("OPEN", False))
        st.send("BAW123", "UNABLE", "NE", mrn=req["min"])
        self.assertEqual([x for x in st.messages("BAW123") if x["id"] == req["id"]][0]["state"], "ANSWERED")
        self.assertEqual(hop.sent[-1]["packet"], "/data2/2/7/NE/UNABLE")

    def test_logoff_and_ping_drop(self):
        hop, st = make()
        for cs in ("A1", "B2"):
            hop.queue = [(cs, "/data2/1//Y/REQUEST LOGON")]
            st.poll_once()
        hop.queue = [("A1", "/data2/2//N/LOGOFF")]
        st.poll_once()
        self.assertEqual(st.connected_callsigns(), {"B2"})
        st.ping_connected()                       # B2 not online
        self.assertTrue(st.is_connected("B2"))
        st.ping_connected()
        self.assertFalse(st.is_connected("B2"))
        hop.online = {"B2"}
        hop.queue = [("B2", "/data2/3//Y/REQUEST LOGON")]
        st.poll_once()
        st.ping_connected(); st.ping_connected()
        self.assertTrue(st.is_connected("B2"))

    def test_errors_do_not_crash(self):
        hop, st = make()
        hop.refuse = True
        self.assertEqual(st.poll_once(), 0)
        self.assertIn("callsign already in use", st.error)
        hop.refuse = False
        hop.queue = [("X1", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        hop.refuse = True
        with self.assertRaises(RuntimeError):
            st.send("X1", "HELLO")

    def test_connections_cleared_on_restart(self):
        hop, st = make()
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        path = st.db.execute("PRAGMA database_list").fetchone()[2]
        st2 = c.CpdlcStation(path, c.HoppieClient("http://x", "code", "CZQO", http=hop))
        self.assertFalse(st2.is_connected("BAW9"))               # pilots must log on again after a stop

    def test_stop_ends_loop_and_forgets_code(self):
        hop, st = make()
        t = threading.Thread(target=st.loop, daemon=True)
        t.start()
        time.sleep(0.3)
        st.stop()
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(st.client.logon, "")


class AutomationTests(unittest.TestCase):
    def uplinks(self, hop):
        return [x["packet"] for x in hop.sent if x["type"] == "cpdlc"]

    def test_oceanic_clearance_request_is_refused_when_intake_is_off(self):
        old, c.RCL_INTAKE = c.RCL_INTAKE, False
        self.addCleanup(setattr, c, "RCL_INTAKE", old)
        hop, st = make()
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        hop.queue = [("BAW9", "/data2/2//Y/REQUEST OCEANIC CLEARANCE NAT A FL350 M84")]
        st.poll_once()
        last = self.uplinks(hop)[-1]
        self.assertIn("UNABLE TO PROVIDE OCEANIC CLEARANCES VIA CPDLC", last)
        self.assertIn("NATTRAK.VATSIM.NET", last)
        self.assertTrue(last.startswith("/data2/") and "/2/R/" in last)          # answers message 2, reply wanted (roger)
        m = [x for x in st.messages("BAW9") if x["dir"] == "DOWN" and "OCEANIC" in x["text"]][0]
        self.assertEqual((m["state"], m["seen"]), ("ANSWERED", True))            # no alert for the controller

    def test_oceanic_clearance_request_is_kept_and_acknowledged(self):
        hop, st = make()
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        hop.queue = [("BAW9", "/data2/2//Y/REQUEST OCEANIC CLEARANCE NAT A FL350 M84")]
        st.poll_once()
        last = self.uplinks(hop)[-1]
        self.assertIn("RCL BEING PROCESSED. STAND BY", last)
        self.assertTrue("/2/NE/" in last)                                        # answers message 2, no reply wanted
        reqs = st.status()["rclRequests"]
        self.assertEqual([(r["callsign"], r["text"]) for r in reqs], [("BAW9", "REQUEST OCEANIC CLEARANCE NAT A FL350 M84")])
        m = [x for x in st.messages("BAW9") if x["dir"] == "DOWN" and "OCEANIC" in x["text"]][0]
        self.assertFalse(m["seen"])                                              # the controller is alerted

    def test_repeated_request_updates_the_same_entry_and_dismiss_removes_it(self):
        hop, st = make()
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        for n, txt in ((2, "REQUEST OCEANIC CLEARANCE NAT A"), (3, "REQUEST OCEANIC CLEARANCE NAT B")):
            hop.queue = [("BAW9", "/data2/%d//Y/%s" % (n, txt))]
            st.poll_once()
        reqs = st.status()["rclRequests"]
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]["text"], "REQUEST OCEANIC CLEARANCE NAT B")
        self.assertTrue(st.rcl_dismiss(reqs[0]["id"]))
        self.assertEqual(st.status()["rclRequests"], [])
        self.assertFalse(st.rcl_dismiss(reqs[0]["id"]))

    def test_rcl_enrich_adds_flight_data_and_natrak_state(self):
        class Nat:
            def by_callsign(self_):
                return {"BAW9": {"status": "CLEARED", "level": "350", "mach": "0.84", "nat": "A", "fix": "PIKIL", "clearance_issued": "2026-11-03T15:32:59.000000Z"}}
        class Store:
            def get(self_, cs):
                return {"arrival": "KJFK", "route": "PIKIL 57/20", "routeEtas": "1507", "assignedLevel": 350, "assignedMach": 84, "track": "A"} if cs == "BAW9" else None
        out = s.rcl_enrich([{"id": 1, "ts": 1.0, "callsign": "BAW9", "text": "X"}, {"id": 2, "ts": 2.0, "callsign": "DLH1", "text": "Y"}], Nat(), Store(), None)
        self.assertEqual(out[0]["dest"], "KJFK")
        self.assertEqual(out[0]["natTrak"]["status"], "CLEARED")
        self.assertGreater(out[0]["natTrak"]["issued"], 1.7e9)
        self.assertIsNone(out[1]["natTrak"])
        self.assertEqual(out[1]["dest"], "")

    def test_logon_distance_rule(self):
        for answer, connected in ((True, True), (None, True), (False, False)):
            hop, st = make(locate=lambda cs, a=answer: a)
            hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
            st.poll_once()
            self.assertEqual(st.is_connected("BAW9"), connected)
            if not connected:
                self.assertIn("YOU ARE CURRENTLY NOT WITHIN THE OCEANIC AIRSPACE AREA", self.uplinks(hop)[-1])
                self.assertIn("TELEX MESSAGE AND SEND TO TARGET", self.uplinks(hop)[-1])
                self.assertNotIn("LOGON ACCEPTED", " ".join(self.uplinks(hop)))

    def test_near_oca_area(self):
        self.assertTrue(c.near_oca_area(55, -30))             # inside
        self.assertFalse(c.near_oca_area(52, -12))            # about 110 nm east of the edge at 52N
        self.assertTrue(c.near_oca_area(52, -14))             # just outside the edge
        self.assertFalse(c.near_oca_area(51.5, -0.1))         # London: too far
        self.assertFalse(c.near_oca_area(40, -30))            # far south
        self.assertTrue(c.near_oca_area(60, -55))             # west of the edge, inside 100 nm
        self.assertFalse(c.near_oca_area(60, -65))

    def test_left_oca_area(self):
        self.assertTrue(c.left_oca_area(52, -9, True))         # well past 15W
        self.assertFalse(c.left_oca_area(52, -13, True))       # about 90 nm past 15W: still shown
        self.assertFalse(c.left_oca_area(52, -14, True))       # just out of the area
        self.assertFalse(c.left_oca_area(52, -30, True))       # inside
        self.assertTrue(c.left_oca_area(50, -60, False))       # westbound, well past 53W
        self.assertFalse(c.left_oca_area(50, -54, False))
        self.assertFalse(c.left_oca_area(52, -5, None))        # direction unknown: kept

    def test_contact_me_text(self):
        self.assertEqual(c.contact_me_telex_text("Shanwick Radio", "127.9"), "PLEASE CONTACT SHANWICK RADIO ON VOICE 127.900 ** CALLSIGN ONLY **")
        self.assertEqual(c.contact_me_telex_text("Gander", ""), "PLEASE CONTACT GANDER ON VOICE ** CALLSIGN ONLY **")
        self.assertEqual(c.contact_me_telex_text("Gander", "", True), "PLEASE CONTACT GANDER ON VOICE ** CALLSIGN ONLY ** - PLEASE WAIT 1-2 MINUTES BEFORE CALLING")

    def test_just_signed_on(self):
        now = 1766800000.0
        iso = lambda secs: __import__("datetime").datetime.fromtimestamp(now - secs, __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456Z")
        self.assertTrue(c.just_signed_on(iso(120), now))
        self.assertFalse(c.just_signed_on(iso(400), now))
        self.assertFalse(c.just_signed_on("", now))
        self.assertFalse(c.just_signed_on("nonsense", now))

    def test_near_oceanic(self):
        tracks = [{"route": [{"latitude": 52, "longitude": -15}, {"latitude": 52, "longitude": -30}]}]
        self.assertTrue(c.near_oceanic(52, -10, tracks))            # about 185 nm from the entry
        self.assertTrue(c.near_oceanic(51.5, -0.1, tracks))         # London, about 550 nm
        self.assertFalse(c.near_oceanic(55.7, 37.6, tracks))        # Moscow
        self.assertIsNone(c.near_oceanic(52, -10, []))

    def connect(self, **kw):
        hop, st = make(**kw)
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        return hop, st

    def test_handoff_then_wilco_logs_off(self):
        hop, st = self.connect()
        row = st.handoff("BAW9", "Shannon Control", "127.500", by="CZQO_CTR")
        self.assertIn("CONTACT SHANNON CONTROL ON 127.500, BYE.", self.uplinks(hop)[-1])
        self.assertTrue(st.is_connected("BAW9"))
        hop.queue = [("BAW9", "/data2/9/%d/N/WILCO" % row["min"])]
        st.poll_once()
        self.assertFalse(st.is_connected("BAW9"))
        self.assertIn("/NE/LOGOFF", self.uplinks(hop)[-1])

    def test_handoff_without_frequency_and_unable_keeps_connection(self):
        hop, st = self.connect()
        row = st.handoff("BAW9", "Brest Control", "199.998")
        self.assertIn("CONTACT BREST CONTROL, BYE.", self.uplinks(hop)[-1])
        hop.queue = [("BAW9", "/data2/9/%d/N/UNABLE" % row["min"])]
        st.poll_once()
        self.assertTrue(st.is_connected("BAW9"))
        self.assertNotIn("/NE/LOGOFF", " ".join(self.uplinks(hop)))

    def test_unicom_wilco_logs_off_and_asks_for_release(self):
        released = []
        hop, st = self.connect(on_release=released.append)
        row = st.unicom("BAW9", by="CZQO_CTR")
        self.assertIn("THERE IS NO FURTHER ATC AVAILABLE. SERVICE TERMINATED. MONITOR ADVISORY ON 122.800", self.uplinks(hop)[-1])
        hop.queue = [("BAW9", "/data2/9/%d/N/ROGER" % row["min"])]
        st.poll_once()
        self.assertFalse(st.is_connected("BAW9"))
        self.assertEqual(released, ["BAW9"])

    def test_controller_can_log_a_pilot_off(self):
        hop, st = self.connect()
        r = st.disconnect("baw9", by="CZQO_CTR")
        self.assertTrue(r["ok"])
        self.assertTrue(self.uplinks(hop)[-1].endswith("/NE/LOGOFF"))
        self.assertFalse(st.is_connected("BAW9"))
        with self.assertRaises(ValueError):
            st.disconnect("BAW9")                       # not connected any more
        with self.assertRaises(ValueError):
            st.disconnect("??")

    def test_other_reply_does_not_log_off(self):
        hop, st = self.connect()
        row = st.unicom("BAW9")
        hop.queue = [("BAW9", "/data2/9/%d/N/STANDBY" % row["min"])]
        st.poll_once()
        self.assertTrue(st.is_connected("BAW9"))

    def test_station_names(self):
        self.assertEqual(c.station_display_name("EISN_CTR"), "Shannon Control")
        self.assertEqual(c.station_display_name("EGPX_N_CTR"), "Scottish Control")
        self.assertEqual(c.station_display_name("NAT_FSS"), "Shanwick and Gander Radio")
        self.assertEqual(c.station_display_name("CZQM_CTR"), "Moncton Centre")
        self.assertEqual(c.station_display_name("LFRR_CTR"), "Brest Control")
        self.assertTrue(any("UNICOM" in f["ra"] for f in c.FREETEXTS))


class HubTests(unittest.TestCase):
    def make_hub(self, alive=None):
        hop = FakeHoppie()
        hub = c.CpdlcHub(os.path.join(tempfile.mkdtemp(), "h.db"), make_client=lambda code, station: c.HoppieClient("http://x", code, station, http=hop),
                         is_session_alive=(lambda t: t in alive) if alive is not None else None, start_threads=False)
        return hop, hub

    def test_station_for_position(self):
        _, hub = self.make_hub()
        self.assertEqual([hub.station_for(p) for p in ("CZQO_CTR", "CZQO_DEL", "EGGX_CTR", "NAT_FSS", "OBSERVER", "FOO_CTR", "")],
                         ["CZQX", None, "EGGX", "NATX", None, None, None])
        self.assertEqual(c.parse_stations("czqo_ctr=czqx, x=")["CZQO_CTR"], "CZQX")

    def test_start_validates_and_blocks_second_controller(self):
        hop, hub = self.make_hub()
        self.assertIn("no CPDLC station", hub.start("t1", "FOO_CTR", "abcdef12")[1])
        self.assertIn("logon code", hub.start("t1", "CZQO_CTR", "x")[1])
        self.assertEqual(hub.start("t1", "CZQO_CTR", "abcdef12"), ("CZQX", None))
        self.assertEqual(hop.sent[-1]["logon"], "abcdef12")
        self.assertIn("already in use", hub.start("t2", "CZQO_CTR", "zzzzzz99")[1])
        self.assertEqual(hub.start("t1", "CZQO_CTR", "newcode99"), ("CZQX", None))      # same controller may re-enter the code
        self.assertEqual(hub.get("t1").client.logon, "newcode99")
        self.assertEqual(hub.start("t3", "EGGX_CTR", "otherone1")[0], "EGGX")
        hub.stop("t1")
        self.assertIsNone(hub.get("t1"))
        self.assertEqual(hub.start("t2", "CZQO_CTR", "zzzzzz99")[0], "CZQX")

    def test_bad_code_rejected(self):
        hop, hub = self.make_hub()
        hop.refuse = True
        self.assertIn("Hoppie said", hub.start("t1", "CZQO_CTR", "abcdef12")[1])
        self.assertIsNone(hub.get("t1"))

    def test_hub_handoff_and_release_flag(self):
        hop, hub = self.make_hub()
        hub.start("t1", "CZQO_CTR", "abcdef12")
        st = hub.get("t1")
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        self.assertTrue(hub.station_with("BAW9") is st)
        msg = hub.handoff("BAW9", "EISN_CTR", "127.500", by="x")
        self.assertIn("CONTACT SHANNON CONTROL ON 127.500, BYE.", msg["text"])
        with self.assertRaises(ValueError):
            hub.handoff("NOPE1", "EISN_CTR")
        self.assertFalse(hub.released("BAW9"))
        hub._mark_released("BAW9")
        self.assertTrue(hub.released("BAW9"))

    def test_confirmed_handoff_waits_for_the_receiving_controller_to_accept(self):
        hop, hub = self.make_hub()
        hub.start("t1", "CZQO_CTR", "abcdef12")
        st = hub.get("t1")
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        msg = hub.handoff("BAW9", "CZQX_CTR", "132.000", by="x")          # Gander domestic: confirmed transfer
        self.assertTrue(msg.get("held"))
        self.assertEqual(hub.held_for("BAW9")["target"], "CZQX_CTR")
        self.assertTrue(hub.is_connected("BAW9"))
        hub.release_held(lambda cs: "CZQO_CTR")                              # not accepted yet: still ours
        self.assertIsNotNone(hub.held_for("BAW9"))
        hub.release_held(lambda cs: "CZQX_CTR")                              # accepted
        self.assertIsNone(hub.held_for("BAW9"))
        self.assertIn("BAW9", st.pending)                                    # the CONTACT message went out and waits for the pilot's WILCO

    def test_confirmed_handoff_centres_and_timeout(self):
        import cpdlc as c
        for t in ("CZQX_CTR", "CZQM_CTR", "CZUL_CTR", "CZUL_1_CTR", "NY_CTR", "NY_62_CTR", "ZNY_CTR"):
            self.assertTrue(c.CONFIRMED_HANDOFF.match(t), t)
        for t in ("CZQX_FSS", "EISN_CTR", "NAT_FSS", "CZQO_CTR", "BIRD_CTR"):
            self.assertFalse(c.CONFIRMED_HANDOFF.match(t), t)
        t = [1000.0]
        hop, hub = self.make_hub()
        hub.now = lambda: t[0]
        hub.start("t1", "CZQO_CTR", "abcdef12")
        st = hub.get("t1")
        hop.queue = [("BAW9", "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        hub.handoff("BAW9", "CZQM_CTR", "127.000")
        t[0] += c.HOLD_SECONDS + 1
        hub.release_held(lambda cs: "CZQO_CTR")                              # never accepted: dropped, nothing sent
        self.assertIsNone(hub.held_for("BAW9"))
        self.assertNotIn("BAW9", st.pending)

    def test_reap_when_session_ends(self):
        alive = {"t1"}
        _, hub = self.make_hub(alive)
        hub.start("t1", "CZQO_CTR", "abcdef12")
        hub.reap()
        self.assertIsNotNone(hub.get("t1"))
        alive.clear()
        hub.reap()
        self.assertIsNone(hub.get("t1"))


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cls.hop = FakeHoppie()
        store = s.FlightStore(os.path.join(tmp, "f.db"))
        store.upsert({"callsign": "BAW123", "level": "350", "mach": "84", "track": "A", "relevant": "1"})
        store.upsert({"callsign": "DLH9", "level": "350", "mach": "84", "track": "A", "relevant": "1"})
        store.upsert({"callsign": "CONC1", "type": "CONC", "level": "500", "mach": "200", "track": "RR", "route": "52/50 52/40 52/30", "routeEtas": "1200 1215 1230", "relevant": "1"})
        cache = s.TrackCache(s.load_fixes())
        auth = s.Auth({"VNAAATS_FDD_PASSWORD": "pw"})
        cls.hub = c.CpdlcHub(os.path.join(tmp, "h.db"), make_client=lambda code, st: c.HoppieClient("http://x", code, st, http=cls.hop),
                             is_session_alive=lambda t: auth.get(t) is not None, start_threads=False)
        cls.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(cache, store, "k" * 20, None, None, None, auth, cls.hub))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_port
        cls.ck = cls.login_static("CZQO_CTR")
        assert cls.call("/cpdlc/logon", {"code": "abcdef12"}, cls.ck)[0] == 200
        cls.hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        cls.hub.running["CZQX"]["obj"].poll_once()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    @classmethod
    def call(cls, path, body=None, cookie=""):
        req = urllib.request.Request(cls.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "Cookie": cookie})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read().decode()), r.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode()), ""

    @classmethod
    def login_static(cls, position):
        ck = cls.call("/auth/password", {"name": "Gary", "password": "pw"})[2].split(";")[0]
        if position:
            cls.call("/auth/position", {"position": position}, ck)
        return ck

    def login(self, position="CZQO_CTR"):
        return self.login_static(position)

    def test_flags_and_status(self):
        flights = {f["callsign"]: f for f in self.call("/GetAllFlightData", None, self.ck)[1]}
        self.assertTrue(flights["BAW123"]["cpdlc"])
        self.assertFalse(flights["DLH9"]["cpdlc"])
        self.assertTrue(self.call("/GetSingleFlightData?callsign=BAW123")[1][0]["cpdlc"])
        anon = self.call("/cpdlc/status")[1]
        self.assertEqual((anon["enabled"], anon["active"], anon["connected"][0]["callsign"]), (True, False, "BAW123"))
        mine = self.call("/cpdlc/status", None, self.ck)[1]
        self.assertEqual((mine["active"], mine["station"], mine["connected"][0]["callsign"]), (True, "CZQX", "BAW123"))

    def test_login_needed_for_messages_and_send(self):
        self.assertEqual(self.call("/cpdlc/messages?callsign=BAW123")[0], 401)
        self.assertEqual(self.call("/cpdlc/send", {"callsign": "BAW123", "text": "HELLO"})[0], 401)
        self.assertEqual(self.call("/cpdlc/send", {"callsign": "BAW123", "text": "HELLO"}, self.login(None))[0], 403)
        self.assertEqual(self.call("/cpdlc/logon", {"code": "abcdef12"}, self.login(None))[0], 403)

    def test_needs_code_first_and_station_in_use(self):
        ck = self.login("EGGX_DEL")
        self.assertEqual(self.call("/cpdlc/send", {"callsign": "BAW123", "text": "HELLO"}, ck)[0], 409)
        self.assertEqual(self.call("/cpdlc/messages?callsign=BAW123", None, ck)[1], [])
        busy = self.login("CZQO_CTR")                                   # CZQX is held by cls.ck
        code, body, _ = self.call("/cpdlc/logon", {"code": "zzzzzz99"}, busy)
        self.assertEqual(code, 400)
        self.assertIn("already in use", body["error"])
        self.assertTrue(self.call("/cpdlc/status", None, busy)[1]["inUse"])
        self.assertEqual(self.call("/cpdlc/logon", {"code": "bad"}, ck)[0], 400)

    def test_send_and_read(self):
        ck = self.ck
        code, msg, _ = self.call("/cpdlc/send", {"callsign": "BAW123", "text": "expect climb fl370 at 30w", "ra": "R"}, ck)
        self.assertEqual((code, msg["dir"], msg["ra"]), (200, "UP", "R"))
        self.assertEqual(self.call("/cpdlc/send", {"callsign": "DLH9", "text": "HELLO"}, ck)[0], 400)     # not connected
        self.assertEqual(self.call("/cpdlc/send", {"callsign": "BAW123", "text": "HELLO", "ra": "ZZ"}, ck)[0], 400)
        texts = [m["text"] for m in self.call("/cpdlc/messages?callsign=BAW123", None, ck)[1]]
        self.assertIn("EXPECT CLIMB FL370 AT 30W", texts)

    def test_level_clearance_moves_the_strip(self):
        ck = self.ck
        before = self.call("/GetSingleFlightData?callsign=BAW123", None, ck)[1][0]["assignedLevel"]
        code, msg, _ = self.call("/cpdlc/send", {"callsign": "BAW123", "text": "EXPECT CLIMB TO FL410", "ra": "R"}, ck)
        self.assertEqual(code, 200)
        self.assertNotIn("levelSet", msg)
        self.assertEqual(self.call("/GetSingleFlightData?callsign=BAW123", None, ck)[1][0]["assignedLevel"], before)
        code, msg, _ = self.call("/cpdlc/send", {"callsign": "BAW123", "text": "CLIMB TO AND MAINTAIN @FL400@", "ra": "WU"}, ck)
        self.assertEqual((code, msg.get("levelSet")), (200, 400))
        self.assertEqual(self.call("/GetSingleFlightData?callsign=BAW123", None, ck)[1][0]["assignedLevel"], 400)

    def test_unicom_button_and_plugin_handoff_endpoint(self):
        ck = self.ck
        code, msg, _ = self.call("/cpdlc/unicom", {"callsign": "BAW123"}, ck)
        self.assertEqual(code, 200)
        self.assertIn("NO FURTHER ATC", msg["text"])
        self.assertEqual(self.call("/cpdlc/unicom", {"callsign": "DLH9"}, ck)[0], 400)
        self.assertEqual(self.call("/CpdlcHandoff?code=wrong&callsign=BAW123&target=EISN_CTR")[0], 401)
        code, body, _ = self.call("/CpdlcHandoff?code=" + "k" * 20 + "&callsign=BAW123&target=EISN_CTR&freq=127.500&by=CZQO_CTR")
        self.assertEqual((code, body["ok"]), (200, True))
        self.assertIn("SHANNON CONTROL", body["text"])
        code, body, _ = self.call("/CpdlcHandoff?code=" + "k" * 20 + "&callsign=DLH9&target=EISN_CTR")
        self.assertEqual((code, body["ok"]), (200, False))           # not connected: harmless
        self.assertIn("cpdlcRelease", self.call("/GetSingleFlightData?callsign=BAW123")[1][0])
        self.assertTrue(any("CONTACT" in t["text"] or "UNICOM" in t["text"] for t in self.call("/cpdlc/templates")[1]))

    def test_handoff_started_in_euroscope_sends_the_contact_message_once(self):
        key = "k" * 20
        base = "/TrackChange?code=" + key + "&callsign=BAW123&trackedBy=CZQO_CTR&mine=1&by=CZQO_CTR&handoffTo=EISN_CTR&freq=127.500"
        self.assertEqual(self.call("/TrackChange?code=wrong&callsign=BAW123")[0], 401)
        code, body, _ = self.call(base)
        self.assertEqual((code, body["ok"], body["sent"]), (200, True, True))
        texts = [m["text"] for m in self.call("/cpdlc/messages?callsign=BAW123", None, self.ck)[1]]
        self.assertTrue(any("CONTACT SHANNON" in t for t in texts))
        self.assertEqual(self.call("/GetSingleFlightData?callsign=BAW123")[1][0]["handoffTo"], "EISN_CTR")     # the display stops prompting
        self.assertFalse(self.call(base)[1]["sent"])                                                          # reported again: not sent twice
        self.assertEqual(self.call("/GetSingleFlightData?callsign=BAW123")[1][0]["trackedBy"], "CZQO_CTR")
        self.call("/TrackChange?code=" + key + "&callsign=BAW123&trackedBy=CZQO_CTR&mine=1&handoffTo=")        # refused or withdrawn
        self.assertEqual(self.call("/GetSingleFlightData?callsign=BAW123")[1][0]["handoffTo"], "")

    def test_released_in_euroscope_clears_the_tag_and_the_handoff_wait(self):
        key = "k" * 20
        self.call("/TrackChange?code=" + key + "&callsign=BAW123&trackedBy=CZQO_CTR&mine=1&handoffTo=EGGX_CTR")
        self.call("/TrackChange?code=" + key + "&callsign=BAW123&trackedBy=&mine=0")
        rec = self.call("/GetSingleFlightData?callsign=BAW123")[1][0]
        self.assertEqual((rec["trackedBy"], rec["handoffTo"]), ("", ""))
        self.assertEqual(self.call("/TrackChange?code=" + key + "&callsign=NOPE9&trackedBy=")[1]["ok"], True)   # unknown flight: harmless
        self.assertEqual(self.call("/TrackChange?code=" + key + "&trackedBy=")[0], 400)

    def test_someone_elses_handoff_is_not_sent_by_this_plugin(self):
        key = "k" * 20
        body = self.call("/TrackChange?code=" + key + "&callsign=BAW123&trackedBy=EGGX_CTR&mine=0&handoffTo=CZQO_CTR")[1]
        self.assertFalse(body["sent"])

    def test_concorde_position_reports(self):
        ck = self.ck
        self.assertEqual(self.call("/EditPosReport", {"callsign": "CONC1", "fix": "52/50", "act": "1203"})[0], 401)
        self.assertEqual(self.call("/EditPosReport", {"callsign": "CONC1", "fix": "52/50", "act": "1203"}, self.login(None))[0], 403)
        code, rec, _ = self.call("/EditPosReport", {"callsign": "CONC1", "fix": "52/50", "est": "12:00", "act": "1203z"}, ck)
        self.assertEqual(code, 200)
        self.assertEqual(rec["posReports"]["52/50"]["act"], "1203")
        self.assertEqual(rec["posReports"]["52/50"]["est"], "1200")
        self.assertIn("CZQO_CTR", rec["posReports"]["52/50"]["by"])
        vp = self.call("/GetSingleFlightData?callsign=CONC1")[1][0]["voicePos"]                       # the plugin draws the tag from this
        self.assertEqual((vp["last"]["fix"], vp["last"]["next"]), ("52/50", "52/40"))                 # anchored at the report, moving to the next fix
        self.assertEqual(self.call("/EditFlight", {"callsign": "CONC1", "mach": "200"}, ck)[0], 200)       # Mach 2.00 is allowed
        self.assertEqual(self.call("/EditPosReport", {"callsign": "CONC1", "fix": "52/40", "est": "9999"}, ck)[0], 400)
        self.assertEqual(self.call("/EditPosReport", {"callsign": "BAW123", "fix": "52/40", "est": "1210"}, ck)[0], 400)   # not Concorde
        self.assertEqual(self.call("/EditPosReport", {"callsign": "NOPE1", "fix": "52/40", "est": "1210"}, ck)[0], 404)
        flights = {f["callsign"]: f for f in self.call("/GetAllFlightData", None, ck)[1]}
        self.assertIn("52/50", flights["CONC1"]["posReports"])
        self.assertNotIn("posReports", flights["BAW123"])
        self.call("/EditPosReport", {"callsign": "CONC1", "fix": "52/50", "est": "", "act": ""}, ck)       # clearing removes the row
        self.assertEqual(self.call("/GetSingleFlightData?callsign=CONC1")[1][0]["posReports"], {})

    def test_voice_positions_skip_fixes_already_passed(self):
        from vnaaats_server import voice_positions as vpos, first_fix_ahead
        t = lambda h, m: h * 3600 + m * 60
        route, etas = "56/20 56/30 56/40", "1000 1100 1200"
        # tracked after entering the OCA: 56/20 was already behind it, so no report is asked for and it is not overdue
        self.assertIn("overdue", vpos(route, etas, {}, {}, t(11, 10)))
        out = vpos(route, etas, {}, {}, t(11, 10), skip=1)
        self.assertEqual(out["overdue"]["fix"], "56/30")                                                       # the first fix it has to report
        self.assertNotIn("overdue", vpos(route, etas, {}, {}, t(10, 30), skip=1))
        pilot = {"latitude": 56.0, "longitude": -24.0, "heading": 270}
        self.assertEqual(first_fix_ahead(route, pilot, {}), 1)                                                  # 20W is behind a westbound aircraft at 24W
        self.assertEqual(first_fix_ahead(route, {"latitude": 56.0, "longitude": -18.0, "heading": 270}, {}), 0)
        self.assertEqual(first_fix_ahead(route, {}, {}), 0)

    def test_voice_positions(self):
        from vnaaats_server import voice_positions as vpos
        t = lambda h, m: h * 3600 + m * 60
        rep = {"56/20": {"act": "1152", "est": ""}, "56/30": {"est": "1232", "act": ""}}
        route, etas = "56/20 56/30 56/40", "1150 1230 1305"
        out = vpos(route, etas, rep, {}, t(11, 52), 84)
        self.assertEqual((out["last"]["lat"], out["last"]["lon"], out["last"]["f"]), (56.0, -20.0, 0.0))       # anchored at the report
        mid = vpos(route, etas, rep, {}, t(12, 12), 84)["last"]
        self.assertAlmostEqual(mid["f"], 0.5, places=2)                                                         # halfway to the pilot's estimate
        self.assertAlmostEqual(mid["lon"], -25.0, places=1)                                                     # along the direct line to 30W
        out = vpos(route, etas, rep, {}, t(12, 33), 84)
        self.assertEqual((out["last"]["f"], out["last"]["lon"]), (1.0, -30.0))                                  # waits at the fix
        self.assertNotIn("overdue", out)                                                                       # only 1 minute late
        self.assertEqual(vpos(route, etas, rep, {}, t(12, 40), 84)["overdue"]["fix"], "56/30")                 # more than 3 minutes late
        rep["56/30"]["act"] = "1241"                                                                            # the next report re-anchors the tag
        out = vpos(route, etas, rep, {}, t(12, 41), 84)
        self.assertEqual((out["last"]["fix"], out["last"]["f"], out["last"]["lon"]), ("56/30", 0.0, -30.0))
        self.assertNotIn("overdue", out)
        # no estimate typed in: the system's own leg time, moved by how early or late the aircraft was at the last fix
        late = vpos("56/20 56/30", "1150 1230", {"56/20": {"act": "1200"}}, {}, t(12, 20), 84)["last"]
        self.assertAlmostEqual(late["f"], 0.5, places=2)
        self.assertEqual(vpos(route, etas, {}, {}, t(9, 0), 84), {})                                            # nothing reported yet: nothing to draw

    def test_position_change_stops_station(self):
        ck = self.login("NAT_FSS")
        self.assertEqual(self.call("/cpdlc/logon", {"code": "natcode12"}, ck)[1]["station"], "NATX")
        self.call("/auth/position", {"position": "EGGX_CTR"}, ck)
        self.assertNotIn("NATX", self.hub.running)

    def test_off_by_default(self):
        tmp = tempfile.mkdtemp()
        srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(s.TrackCache(s.load_fixes()), s.FlightStore(os.path.join(tmp, "o.db")), "k" * 20))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with urllib.request.urlopen("http://127.0.0.1:%d/cpdlc/status" % srv.server_port) as r:
            self.assertFalse(json.loads(r.read().decode())["enabled"])
        srv.shutdown()


class ReliefLogoffTests(unittest.TestCase):
    """A relief: pilots on CPDLC are told to log back on, are logged off once the new controller has them, and then the relieved
    controller is logged off their own CPDLC station. A failed handover keeps the station open."""
    K = "k" * 20

    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.hop = FakeHoppie()
        store = s.FlightStore(os.path.join(tmp, "f.db"))
        auth = s.Auth({"VNAAATS_FDD_PASSWORD": "pw"})
        self.hub = c.CpdlcHub(os.path.join(tmp, "h.db"), make_client=lambda code, st: c.HoppieClient("http://x", code, st, http=self.hop),
                              is_session_alive=lambda t: auth.get(t) is not None, start_threads=False)
        self.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(s.TrackCache(s.load_fixes()), store, self.K, None, None, None, auth, self.hub))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_port
        self.ck = self.call("/auth/password", {"name": "Gary", "password": "pw"})[2].split(";")[0]
        self.call("/auth/position", {"position": "NAT_FSS"}, self.ck)
        self.assertEqual(self.call("/cpdlc/logon", {"code": "abcdef12"}, self.ck)[0], 200)
        self.hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        self.hub.running["NATX"]["obj"].poll_once()
        self.call("/PluginTracked?code=%s&me=NAT_FSS&list=BAW123,DLH9" % self.K)

    def tearDown(self):
        self.srv.shutdown()

    def call(self, path, body=None, cookie=""):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "Cookie": cookie})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read().decode()), r.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode()), ""

    def start_relief(self):
        code, out, _ = self.call("/relief/start", {"target": "NAT__FSS", "callsigns": ["BAW123", "DLH9"]}, self.ck)
        self.assertEqual(code, 200)
        self.assertEqual(out["cpdlcTold"], ["BAW123"])
        return out["commands"]

    def take_over(self, ids, ok_by_callsign):
        for cmd in ids:
            self.call("/PluginCommandDone?code=%s&id=%d&ok=1&msg=started" % (self.K, cmd["id"]))      # the transfer started in EuroScope
        pending = self.call("/PluginCommands?code=%s&me=NAT__FSS" % self.K)[1]
        self.assertEqual(sorted(x["callsign"] for x in pending), ["BAW123", "DLH9"])
        for x in pending:
            self.call("/PluginCommandDone?code=%s&id=%d&ok=%d&msg=x" % (self.K, x["id"], 1 if ok_by_callsign[x["callsign"]] else 0))

    def test_station_closes_once_every_aircraft_is_taken(self):
        ids = self.start_relief()
        self.assertIn("NATX", self.hub.running)                                  # still open while the handover runs
        self.take_over(ids, {"BAW123": True, "DLH9": True})
        self.assertNotIn("NATX", self.hub.running)

    def test_station_stays_open_when_a_handover_failed(self):
        ids = self.start_relief()
        self.take_over(ids, {"BAW123": True, "DLH9": False})
        self.assertIn("NATX", self.hub.running)                                  # the aircraft that did not move still need it


if __name__ == "__main__":
    unittest.main()


class ForceLogoutTests(unittest.TestCase):
    def test_force_logout_blocks_signin_for_three_minutes(self):
        clock = [1000.0]
        hop = FakeHoppie()
        hub = c.CpdlcHub(os.path.join(tempfile.mkdtemp(), "f.db"), make_client=lambda code, st: c.HoppieClient("http://x", code, st, http=hop),
                         start_threads=False, now=lambda: clock[0])
        self.assertEqual(hub.start("t1", "CZQO_CTR", "abcdef12"), ("CZQX", None))
        self.assertIn("not a CPDLC station", hub.force_logout("ABCD", by="x")[1])
        secs, err = hub.force_logout("czqx", by="CZQO_CTR")
        self.assertEqual((secs, err), (180, ""))
        self.assertIsNone(hub.get("t1"))
        self.assertEqual(hub.status("t1", "CZQO_CTR")["kickedFrom"], "CZQX")
        self.assertIn("Wait 3:00", hub.start("t2", "CZQO_CTR", "zzzzzz99")[1])
        clock[0] += 100
        self.assertIn("Wait 1:20", hub.start("t2", "CZQO_CTR", "zzzzzz99")[1])
        self.assertEqual(hub.status("t2", "CZQO_CTR")["lockedSeconds"], 80)
        clock[0] += 81
        self.assertEqual(hub.start("t2", "CZQO_CTR", "zzzzzz99"), ("CZQX", None))


class EntryAndRclTests(unittest.TestCase):
    def station(self, facts):
        hop = FakeHoppie()
        st = c.CpdlcStation(os.path.join(tempfile.mkdtemp(), "e.db"), c.HoppieClient("http://x", "code", "NATX", http=hop), auto_accept=True, facts=facts)
        return hop, st

    def logon(self, hop, st, cs="BAW123"):
        hop.queue = [(cs, "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()

    def uplinks(self, hop):
        return [x["packet"] for x in hop.sent if x["type"] == "cpdlc"]

    def test_rcl_reply_is_the_stand_by_message(self):
        hop, st = self.station(lambda cs: {"entry": "CZQO"})
        self.logon(hop, st)
        hop.queue = [("BAW123", "/data2/7//Y/REQUEST OCEANIC CLEARANCE FL350 M84")]
        st.poll_once()
        self.assertIn("RCL BEING PROCESSED. STAND BY", self.uplinks(hop)[-1])

    def test_entry_message_once_at_entry_with_roger(self):
        state = {"airborne": True, "skip": False, "entry": "CZQO", "inside": False}
        hop, st = self.station(lambda cs: dict(state))
        self.logon(hop, st)
        st.poll_once()
        self.assertEqual(len(self.uplinks(hop)), 1)                      # not at the entry point yet: only the logon acceptance
        state["inside"] = True
        st.poll_once(); st.poll_once()
        sent = self.uplinks(hop)
        self.assertEqual(len(sent), 2)                                   # sent once, not on every poll
        self.assertEqual(sent[1], "/data2/2//R/THIS IS AN AUTOMATED MESSAGE TO CONFIRM CPDLC CONTACT WITH GANDER CENTER")
        self.assertEqual(st.messages("BAW123")[-1]["state"], "SENT")      # shows as waiting for the ROGER

    def test_second_message_when_crossing_30w(self):
        state = {"airborne": True, "skip": False, "entry": "CZQO", "inside": True, "area": "CZQO"}
        hop, st = self.station(lambda cs: dict(state))
        self.logon(hop, st)
        st.poll_once()
        self.assertEqual(len(self.uplinks(hop)), 2)
        state["area"] = "EGGX"                                           # eastbound, now across 30W
        st.poll_once(); st.poll_once()
        sent = self.uplinks(hop)
        self.assertEqual(len(sent), 3)
        self.assertIn("CONTACT WITH SHANWICK CENTER", sent[2])
        state["area"] = "CZQO"                                           # back again within 12 hours: already had it, no repeat
        st.poll_once()
        self.assertEqual(len(self.uplinks(hop)), 3)

    def test_no_second_message_at_30w_on_a_single_area_station(self):
        state = {"airborne": True, "skip": False, "entry": "CZQO", "inside": True, "area": "CZQO"}
        hop = FakeHoppie()
        st = c.CpdlcStation(os.path.join(tempfile.mkdtemp(), "e.db"), c.HoppieClient("http://x", "code", "CZQX", http=hop), auto_accept=True, facts=lambda cs: dict(state))
        self.logon(hop, st)
        state["area"] = "EGGX"
        st.poll_once()
        self.assertEqual(len(self.uplinks(hop)), 2)

    def test_entry_message_shanwick_name(self):
        hop, st = self.station(lambda cs: {"airborne": True, "skip": False, "entry": "EGGX", "inside": True})
        self.logon(hop, st)
        self.assertIn("CONTACT WITH SHANWICK CENTER", self.uplinks(hop)[-1])      # already at the entry when they log on: sent straight away

    def test_no_entry_message_on_the_ground_or_from_iceland(self):
        for f in ({"airborne": False, "skip": False, "inside": True}, {"airborne": None, "skip": False, "inside": True},
                  {"airborne": True, "skip": True, "inside": True}, {"airborne": True, "skip": False, "inside": None}):
            hop, st = self.station(lambda cs, f=f: dict(f, entry="CZQO"))
            self.logon(hop, st)
            st.poll_once()
            self.assertEqual(self.uplinks(hop), ["/data2/1/5/NE/LOGON ACCEPTED"], f)


class MaxFlTests(unittest.TestCase):
    def test_max_fl_is_read_and_kept_apart_from_the_requested_level(self):
        f = c.parse_rcl_text
        self.assertEqual(f("OCEAN REQUEST ENTRY POINT: VENER AT: 0812Z REQ: M0.85 FL360 MAX FL380"), {"mach": 85, "level": 360, "max": 380})
        self.assertEqual(f("REQUEST OCEANIC CLEARANCE M085 FL360 MAX F360"), {"mach": 85, "level": 360, "max": 360})
        self.assertEqual(f("RCL M084 F350")["max"], None)
        self.assertEqual(f("MAX FL380 REQ FL360 M084")["level"], 360)


class TransferListTests(unittest.TestCase):
    def test_handoff_neighbours_are_listed(self):
        # Madrid, Lisboa, New York, Montreal, Edmonton and Nuuk are handed flights but are not CPDLC logins in topsky_cpdlc.txt
        for cs in ("LECM_CTR", "LECM_W_CTR", "LPPC_CTR", "KZWY_CTR", "NY_CTR", "CZUL_CTR", "CZEG_CTR", "BGGL_CTR", "EISN_CTR", "LFXX_CTR"):
            self.assertTrue(c.station_listed(cs), cs)

    def test_other_positions_are_not(self):
        for cs in ("LECM_TWR", "LECM_APP", "EGLL_TWR", "LPPC_ATIS", "KJFK_GND"):
            self.assertFalse(c.station_listed(cs), cs)


class RclRefusedTests(unittest.TestCase):
    def test_text_names_the_area(self):
        self.assertEqual(c.rcl_refused_text("CZQO"), "RCL REFUSED - CONTACT CZQO STATION ON VOICE")
        self.assertEqual(c.rcl_refused_text("EGGX"), "RCL REFUSED - CONTACT EGGX STATION ON VOICE")

    def test_text_falls_back_to_nat_fss(self):
        self.assertEqual(c.rcl_refused_text(None), "RCL REFUSED - CONTACT NAT_FSS STATION ON VOICE")


class LevelClearanceTests(unittest.TestCase):
    def test_clearances(self):
        lc = c.level_clearance
        self.assertEqual(lc("CLIMB TO AND MAINTAIN @FL400@"), 400)
        self.assertEqual(lc("climb to and maintain fl390"), 390)
        self.assertEqual(lc("CLIMB TO FL400"), 400)
        self.assertEqual(lc("DESCEND TO AND MAINTAIN FL350 REPORT LEVEL FL350"), 350)
        self.assertEqual(lc("MAINTAIN FL370"), 370)
        self.assertEqual(lc("CLIMB TO AND MAINTAIN F400 CROSS 30W AT F400"), 400)

    def test_not_clearances(self):
        lc = c.level_clearance
        self.assertIsNone(lc("EXPECT CLIMB TO FL400"))
        self.assertIsNone(lc("FLIGHT LEVEL 400 IS NOW AVAILABLE - PLEASE ADVISE"))
        self.assertIsNone(lc("CLIMB TO FL400 AT 30W"))
        self.assertIsNone(lc("CLIMB TO FL400 WHEN READY"))
        self.assertIsNone(lc("ROGER"))
        self.assertIsNone(lc(""))


class PilotLevelTests(unittest.TestCase):
    def test_flown_level_when_well_above_filed(self):
        f = s.pilot_level
        self.assertEqual(f({"altitude": 40012}, {"altitude": "24000"}), 400)      # filed FL240 but flying FL400
        self.assertEqual(f({"altitude": 38000}, {"altitude": "FL380"}), 380)
        self.assertEqual(f({"altitude": 31000}, {"altitude": "FL390"}), 390)       # still climbing to the filed level
        self.assertEqual(f({"altitude": 12000}, {"altitude": "FL240"}), 240)       # low: keep what was filed
        self.assertEqual(f({}, {"altitude": "FL350"}), 350)


class MachClearanceTests(unittest.TestCase):
    def test_clearances(self):
        mc = c.mach_clearance
        self.assertEqual(mc("CHANGE SPEED TO @M.84@"), 84)
        self.assertEqual(mc("MAINTAIN @M.85@"), 85)
        self.assertEqual(mc("maintain m.82"), 82)
        self.assertEqual(mc("MAINTAIN M0.80"), 80)

    def test_not_clearances(self):
        mc = c.mach_clearance
        self.assertIsNone(mc("MAINTAIN FL350"))
        self.assertIsNone(mc("MAINTAIN PRESENT SPEED"))
        self.assertIsNone(mc("RESUME NORMAL SPEED"))
        self.assertIsNone(mc("MAINTAIN M.84 WHEN ABLE"))
        self.assertIsNone(c.level_clearance("CHANGE SPEED TO @M.84@"))
        self.assertIsNone(c.level_clearance("MAINTAIN @M.84@"))


class RclProcessingTests(unittest.TestCase):
    def request(self, hop, st, cs="BAW9"):
        hop.queue = [(cs, "/data2/1//Y/REQUEST LOGON")]
        st.poll_once()
        hop.queue = [(cs, "/data2/2//Y/REQUEST OCEANIC CLEARANCE NAT A FL350 M84")]
        st.poll_once()
        return st.rcl_requests()[0]

    def uplinks(self, hop):
        return [x["packet"] for x in hop.sent if x["type"] == "cpdlc"]

    def test_stand_by_is_sent_once_on_arrival_and_not_again_on_prepare(self):
        hop, st = make()
        r = self.request(hop, st)
        n = len([u for u in self.uplinks(hop) if "STAND BY" in u])
        self.assertEqual(n, 1)
        self.assertFalse(st.rcl_standby(r["id"]))                           # Prepare in natTrak: already told
        self.assertEqual(len([u for u in self.uplinks(hop) if "STAND BY" in u]), n)

    def test_prepare_sends_stand_by_when_it_was_not_sent_on_arrival(self):
        hop, st = make()
        r = self.request(hop, st)
        with st.lock:
            st.db.execute("UPDATE cpdlc_rcl SET standby_ts=NULL"); st.db.commit()
        self.assertTrue(st.rcl_standby(r["id"]))
        self.assertTrue("/NE/RCL BEING PROCESSED. STAND BY" in self.uplinks(hop)[-1])    # no reply needed
        self.assertFalse(st.rcl_standby(r["id"]))                           # two clicks, one message

    def test_answered_request_leaves_the_list_and_goes_to_history(self):
        hop, st = make()
        r = self.request(hop, st)
        self.assertEqual(st.rcl_history(), [])
        st.rcl_mark_sent(r["id"], "NAT_FSS (Gary)", "processed")
        self.assertEqual(st.rcl_requests(), [])
        h = st.rcl_history()
        self.assertEqual([(x["callsign"], x["kind"], x["by"]) for x in h], [("BAW9", "processed", "NAT_FSS (Gary)")])
        self.assertEqual(st.status()["rclHistory"][0]["callsign"], "BAW9")

    def test_dismissed_request_goes_to_history_too(self):
        hop, st = make()
        r = self.request(hop, st)
        st.rcl_dismiss(r["id"])
        self.assertEqual(st.rcl_requests(), [])
        self.assertEqual(st.rcl_history()[0]["kind"], "dismissed")

    def test_pilot_roger_to_an_automated_message_does_not_flash(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        up = st.send("BAW123", "SQUAWK 2000 WITHIN 10 MINS AFTER THE OCEANIC ENTRY POINT", ra="R", by="auto")      # an automated message
        hop.queue = [("BAW123", "/data2/6/%d/N/ROGER" % up["min"])]
        st.poll_once()
        self.assertEqual(st.unread(), {})
        self.assertEqual(st.quiet(), {"BAW123": 1})

    def test_accept_to_the_automated_contact_message_is_quiet(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        up = st.send("BAW123", "THIS IS AN AUTOMATED MESSAGE TO CONFIRM CPDLC CONTACT WITH SHANWICK CENTER", ra="NE", by="NAT_FSS")
        hop.queue = [("BAW123", "/data2/6/%d/N/ACCEPT" % up["min"])]
        st.poll_once()
        self.assertEqual(st.unread(), {})

    def test_roger_to_a_controllers_own_message_still_flashes(self):
        hop, st = make()
        hop.queue = [("BAW123", "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()
        up = st.send("BAW123", "CLIMB TO FL360", ra="WU", by="NAT_FSS (Gary)")
        hop.queue = [("BAW123", "/data2/6/%d/N/WILCO" % up["min"])]
        st.poll_once()
        self.assertEqual(st.unread(), {"BAW123": 1})


class LevelRequestTests(unittest.TestCase):
    def logon(self, hop, st, cs="BAW123"):
        hop.queue = [(cs, "/data2/5//Y/REQUEST LOGON")]
        st.poll_once()

    def test_a_level_request_is_found_until_it_is_answered(self):
        hop, st = make()
        self.logon(hop, st)
        self.assertEqual(st.level_request("BAW123"), 0)
        hop.queue = [("BAW123", "/data2/6//Y/REQUEST CLIMB TO FL370")]
        st.poll_once()
        self.assertEqual(st.level_request("BAW123"), 370)
        st.send("BAW123", "CLIMB TO FL370", ra="WU", mrn=6)                   # a controller answers it
        self.assertEqual(st.level_request("BAW123"), 0)

    def test_other_requests_are_not_level_requests(self):
        hop, st = make()
        self.logon(hop, st)
        for text in ("REQUEST DIRECT TO MALOT", "REQUEST MACH 0.84", "REQUEST OCEANIC CLEARANCE FL350 M84", "REQUEST WEATHER DEVIATION UP TO 20NM FL350"):
            hop.queue = [("BAW123", "/data2/7//Y/" + text)]
            st.poll_once()
            self.assertEqual(st.level_request("BAW123"), 0, text)

    def test_a_mach_request_is_found_until_it_is_answered(self):
        hop, st = make()
        self.logon(hop, st)
        self.assertEqual(st.speed_request("BAW123"), 0)
        for n, (text, want) in enumerate((("REQUEST MACH 0.84", 84), ("REQUEST M.82", 82), ("REQUEST @M.85@", 85), ("REQUEST MACH .80", 80))):
            hop.queue = [("BAW123", "/data2/%d//Y/%s" % (10 + n, text))]
            st.poll_once()
            self.assertEqual(st.speed_request("BAW123"), want, text)
            st.send("BAW123", "CHANGE SPEED TO M.%d" % want, ra="WU", mrn=10 + n)      # answered
            self.assertEqual(st.speed_request("BAW123"), 0, text)

    def test_other_requests_are_not_mach_requests(self):
        hop, st = make()
        self.logon(hop, st)
        for n, text in enumerate(("REQUEST CLIMB TO FL370", "REQUEST DIRECT TO MALOT", "REQUEST OCEANIC CLEARANCE FL350 M84", "REQUEST WEATHER DEVIATION UP TO 20NM M84")):
            hop.queue = [("BAW123", "/data2/%d//Y/%s" % (30 + n, text))]
            st.poll_once()
            self.assertEqual(st.speed_request("BAW123"), 0, text)

    def test_a_level_request_needs_the_pilot_to_be_connected(self):
        hop, st = make()
        hop.queue = [("BAW9", "/data2/6//Y/REQUEST FL390")]
        st.poll_once()
        self.assertEqual(st.level_request("BAW9"), 0)
