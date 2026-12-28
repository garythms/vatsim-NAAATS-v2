import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import commands as cm
os.environ.setdefault("VNAAATS_APP_ONLY", "off")      # these tests sign in as a plain client; test_app_only.py covers the app-only rule
import vnaaats_server as s


class QueueTests(unittest.TestCase):
    def test_clean_track(self):
        t, cs, a, e = cm.clean_command({"type": "track", "callsign": "baw123", "level": "350", "mach": "M084", "selcal": "ad-bf"})
        self.assertEqual((t, cs, a, e), ("track", "BAW123", {"level": 350, "mach": 84, "selcal": "ADBF"}, None))
        self.assertEqual(cm.clean_command({"type": "track", "callsign": "BAW123", "level": "350", "mach": "200"})[2]["mach"], 200)
        for bad in ({"type": "track", "callsign": "BAW123", "level": "0", "mach": "84"},
                    {"type": "track", "callsign": "BAW123", "level": "350", "mach": "0"},
                    {"type": "track", "callsign": "BAW123", "level": "350", "mach": "84", "selcal": "AI!O"},
                    {"type": "nuke", "callsign": "BAW123"}, {"type": "untrack", "callsign": "bad callsign"},
                    {"type": "transfer", "callsign": "BAW123", "target": ""}):
            self.assertIsNotNone(cm.clean_command(bad)[3], bad)
        self.assertEqual(cm.clean_command({"type": "transfer", "callsign": "BAW123", "target": "eisn_ctr", "freq": "127.500"})[2], {"target": "EISN_CTR", "freq": "127.500"})
        self.assertEqual(cm.clean_command({"type": "transfer", "callsign": "BAW123", "target": "EISN_CTR", "freq": "x"})[2]["freq"], "")

    def test_track_without_level_or_mach(self):
        t, cs, a, e = cm.clean_command({"type": "track", "callsign": "baw123", "level": "", "mach": ""})
        self.assertEqual((t, cs, a, e), ("track", "BAW123", {"level": 0, "mach": 0, "selcal": ""}, None))
        self.assertEqual(cm.clean_command({"type": "track", "callsign": "BAW123", "level": "350"})[2]["mach"], 0)
        self.assertIsNotNone(cm.clean_command({"type": "track", "callsign": "BAW123", "level": "1000"})[3])

    def test_relief_finish(self):
        self.assertEqual(cm.relief_finish({"failed": False, "partial": False}), "stop")
        self.assertEqual(cm.relief_finish({"failed": False}), "stop")
        self.assertEqual(cm.relief_finish({"failed": False, "partial": True}), "partial")      # a split of the sector: the relieved controller keeps their station
        self.assertEqual(cm.relief_finish({"failed": True, "partial": True}), "failed")
        self.assertEqual(cm.relief_finish(None), "")

    def test_takeover_and_relief_text(self):
        self.assertEqual(cm.clean_command({"type": "takeover", "callsign": "baw123"}), ("takeover", "BAW123", {}, None))
        for st in ("NATX", "CZQX", "", None):
            txt = cm.relief_text(st)
            self.assertLessEqual(len(txt), 240)                       # fits one CPDLC uplink
            self.assertRegex(txt, r"^[A-Z0-9 -]+$")                   # Hoppie-safe characters
        self.assertIn("LOGOFF AND LOG BACK ONTO THE STATION NATX - THANK YOU", cm.relief_text("natx"))
        self.assertIn("CONTROLLER CHANGE ON THIS CONTROLLING POSITION", cm.relief_text("NATX"))

    def test_lifecycle(self):
        now = [1000.0]
        q = cm.CommandQueue(now=lambda: now[0])
        cid = q.add("CZQO_CTR", "untrack", "BAW123", {}, by="x")
        self.assertEqual(q.pending_for("EGGX_CTR"), [])               # other controllers never see it
        self.assertEqual(q.status(cid)["state"], "pending")
        now[0] += 25
        self.assertEqual(q.status(cid)["state"], "waiting")           # nobody collected it
        got = q.pending_for("czqo_ctr")
        self.assertEqual([c["id"] for c in got], [cid])
        self.assertEqual(q.pending_for("CZQO_CTR"), [])               # handed out once
        self.assertEqual(q.status(cid)["state"], "delivered")
        self.assertEqual(q.done(cid, True, "ok")["state"], "ok")
        self.assertEqual(q.status(cid)["state"], "ok")
        self.assertIsNone(q.done(cid, False))                         # already finished
        old = q.add("CZQO_CTR", "untrack", "BAW1", {})
        now[0] += cm.TTL_SECONDS + 1
        self.assertEqual(q.pending_for("CZQO_CTR"), [])               # expired
        self.assertIsNone(q.status(old))


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        store = s.FlightStore(os.path.join(tmp, "f.db"))
        cls.net = s.NetworkTraffic(s.TrackCache(s.load_fixes()))
        cls.net.refresh(fetch=lambda: {"pilots": [], "controllers": [
            {"callsign": "EISN_CTR", "frequency": "127.500", "name": "A", "facility": 6},
            {"callsign": "EGGX_CTR", "frequency": "127.900", "name": "B", "facility": 6},
            {"callsign": "EGLL_TWR", "frequency": "118.500", "name": "C", "facility": 4},
            {"callsign": "EGLL_ATIS", "frequency": "128.000", "name": "D", "facility": 4},
            {"callsign": "NAT_FSS", "frequency": "128.100", "name": "E", "facility": 1}]})
        auth = s.Auth({"VNAAATS_FDD_PASSWORD": "pw"})
        cls.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(s.TrackCache(s.load_fixes()), store, "k" * 20, None, cls.net, None, auth))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_port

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

    def login(self, position="CZQO_CTR"):
        ck = self.call("/auth/password", {"name": "Gary", "password": "pw"})[2].split(";")[0]
        if position:
            self.call("/auth/position", {"position": position}, ck)
        return ck

    def test_fdd_windows_download_redirects(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port)
        c.request("GET", "/get/fdd-windows")
        r = c.getresponse()
        self.assertEqual(r.status, 302)
        self.assertTrue(r.getheader("Location").endswith("/releases/download/fdd-windows/FDD-for-Windows-Setup.exe"))

    def test_controllers_list(self):
        names = [c["callsign"] for c in self.call("/GetControllers")[1]]
        self.assertEqual(names, ["EGGX_CTR", "EISN_CTR", "NAT_FSS"])      # no tower, no ATIS

    def test_full_flow(self):
        K = "k" * 20
        self.assertEqual(self.call("/cmd/queue", {"type": "untrack", "callsign": "BAW1"})[0], 401)
        self.assertEqual(self.call("/cmd/queue", {"type": "untrack", "callsign": "BAW1"}, self.login(None))[0], 403)
        ck = self.login("CZQO_CTR")
        self.assertEqual(self.call("/cmd/queue", {"type": "track", "callsign": "BAW1", "level": "0", "mach": "84"}, ck)[0], 400)
        code, body, _ = self.call("/cmd/queue", {"type": "transfer", "callsign": "BAW1", "target": "EISN_CTR", "freq": "127.500"}, ck)
        self.assertEqual(code, 200)
        cid = body["id"]
        self.assertEqual(self.call("/PluginCommands?code=wrong&me=CZQO_CTR")[0], 401)
        self.assertEqual(self.call("/PluginCommands?code=%s&me=EGGX_CTR" % K)[1], [])
        cmds = self.call("/PluginCommands?code=%s&me=CZQO_CTR" % K)[1]
        self.assertEqual((cmds[0]["id"], cmds[0]["type"], cmds[0]["args"]["target"]), (cid, "transfer", "EISN_CTR"))
        self.assertEqual(self.call("/PluginCommands?code=%s&me=CZQO_CTR" % K)[1], [])
        self.assertEqual(self.call("/cmd/status?id=%d" % cid, None, ck)[1]["state"], "delivered")
        self.assertEqual(self.call("/PluginCommandDone?code=%s&id=%d&ok=1&msg=started" % (K, cid))[1], {"ok": True})
        st = self.call("/cmd/status?id=%d" % cid, None, ck)[1]
        self.assertEqual((st["state"], st["msg"]), ("ok", "started"))
        self.assertEqual(self.call("/cmd/status?id=%d" % cid)[0], 401)


class PlanCommandTests(unittest.TestCase):
    GOOD = {"planType": "i", "acInfo": "h/b77w/l", "origin": "kewr", "dest": "egll", "alternate": "", "tas": "480", "alt": "35000",
            "enrouteH": "6", "enrouteM": "20", "fuelH": "7", "fuelM": "30", "etd": "1435", "route": "dct 52/50 52/40 dct", "remarks": "SEL/ABCD RMK/TEST"}

    def test_highlight(self):
        self.assertEqual(cm.clean_command({"type": "highlight", "callsign": "baw1"}), ("highlight", "BAW1", {}, None))

    def test_planget(self):
        self.assertEqual(cm.clean_command({"type": "planget", "callsign": "ual19"}), ("planget", "UAL19", {}, None))

    def test_planset_ok(self):
        t, cs, a, e = cm.clean_command({"type": "planset", "callsign": "ual19", "plan": dict(self.GOOD)})
        self.assertIsNone(e)
        p = a["plan"]
        self.assertEqual((p["planType"], p["acInfo"], p["origin"], p["dest"], p["alt"], p["tas"], p["route"]), ("I", "H/B77W/L", "KEWR", "EGLL", 35000, 480, "DCT 52/50 52/40 DCT"))

    def test_planset_rejects(self):
        for k, v in (("origin", "K"), ("dest", "EG LL"), ("planType", "X"), ("etd", "2560"), ("alt", "99999"), ("tas", "abc"),
                     ("route", "DCT <script>"), ("remarks", "bad\nline"), ("acInfo", "")):
            plan = dict(self.GOOD, **{k: v})
            self.assertIsNotNone(cm.clean_command({"type": "planset", "callsign": "UAL19", "plan": plan})[3], k)
        self.assertIsNotNone(cm.clean_command({"type": "planset", "callsign": "UAL19"})[3])

    def test_planget_result_keeps_long_message(self):
        q = cm.CommandQueue()
        cid = q.add("EGGX_CTR", "planget", "UAL19", {}, by="x")
        q.pending_for("EGGX_CTR")
        q.done(cid, True, "x" * 3000)
        self.assertEqual(len(q.status(cid)["msg"]), 3000)
        cid2 = q.add("EGGX_CTR", "track", "UAL19", {}, by="x")
        q.pending_for("EGGX_CTR")
        q.done(cid2, True, "y" * 3000)
        self.assertEqual(len(q.status(cid2)["msg"]), 200)


if __name__ == "__main__":
    unittest.main()


class RouteEditTests(unittest.TestCase):
    def test_route_formats(self):
        import vnaaats_server as s
        self.assertEqual(s.route_problem("52/50 52/40 SOMAX"), "")
        self.assertEqual(s.route_problem("ELSIR 50/50 5030/40 5130/30 52/20 LIMRI"), "")        # half-degree track points are fine
        self.assertEqual(s.route_problem("5530/50"), "")
        self.assertIn("51/20", s.route_problem("5145/20"))                                        # only half degrees (30), not any minutes
        self.assertIn("51/20", s.route_problem("51N20W"))
        self.assertIn("51/20", s.route_problem("5120N"))
        self.assertIn("not a fix", s.route_problem("52/50 AB"))
        self.assertNotEqual(s.route_problem(""), "")
        ch, err = s.validate_edit({"route": "52/50  52/30"})
        self.assertEqual(ch, {"route": "52/50 52/30"})

    def test_edit_keeps_times_and_survives_plugin_update(self):
        import vnaaats_server as s, tempfile, os
        st = s.FlightStore(os.path.join(tempfile.mkdtemp(), "f.db"))
        q = {"callsign": "BAW1", "route": "52/50 52/40 52/30", "routeEtas": "1200 1215 1230", "relevant": "1", "track": "RR"}
        st.upsert(q)
        rec = st.edit("BAW1", {"route": "52/50 53/40 52/30"}, "CZQO")
        self.assertEqual(rec["routeEtas"], "1200 -- 1230")
        st.upsert(q)                                   # plugin posts its old route again
        self.assertEqual(st.get("BAW1")["route"], "52/50 53/40 52/30")


class DistanceTests(unittest.TestCase):
    def test_distance(self):
        import vnaaats_server as s
        fixes = {}
        self.assertEqual(s.route_distance_nm("52/50 52/40", (52.0, -50.0), fixes), 0)
        d = s.route_distance_nm("52/50 52/40", (52.0, -45.0), fixes)
        self.assertTrue(150 < d < 200, d)                      # ~5 degrees of longitude at 52N, nearest fix 52/40 or 52/50
        self.assertIsNone(s.route_distance_nm("52/50", None, fixes))

    def test_route_enters_nat(self):
        fixes = {"KJFK": (40.6, -73.8), "TJSJ": (18.4, -66.0), "BERMU": (32.3, -64.7), "ALLEX": (46.1, -52.1)}
        self.assertTrue(s.route_enters_nat("KJFK ALLEX 52/40 52/30", fixes))        # a fix inside the Gander area
        self.assertTrue(s.route_enters_nat("52/30 52/20", fixes))                   # coordinates alone are enough
        self.assertFalse(s.route_enters_nat("KJFK BERMU TJSJ", fixes))             # a New York / Caribbean flight: never in the NAT
        self.assertFalse(s.route_enters_nat("KJFK 38/40 38/30", fixes))            # an Azores-bound flight stays south of the NAT
        self.assertIsNone(s.route_enters_nat("DCT J174 DCT", fixes))               # no fix can be placed: cannot tell
        self.assertIsNone(s.route_distance_nm("ZZZZZ", (52.0, -45.0), fixes))


class OfflineTests(unittest.TestCase):
    def test_offline(self):
        import vnaaats_server as s, time
        n = s.NetworkTraffic(None, "off", None)
        self.assertIsNone(n.is_offline("BAW1"))            # no feed yet: cannot tell
        n.positions, n.updated = {"BAW1": (50.0, -10.0)}, time.time()
        self.assertFalse(n.is_offline("baw1"))
        self.assertTrue(n.is_offline("GONE9"))
        n.updated = time.time() - 4000                     # stale feed: cannot tell
        self.assertIsNone(n.is_offline("GONE9"))


class SituationTests(unittest.TestCase):
    def test_only_airborne_flights_inside_the_box(self):
        import vnaaats_server as s
        n = s.NetworkTraffic(None, "off", None)
        n.updated = 1234.0
        n.pilots = {
            "BAW1": {"latitude": 53.0, "longitude": -30.0, "groundspeed": 480, "heading": 86, "altitude": 37000, "flight_plan": {"aircraft_short": "B789", "departure": "CYYZ", "arrival": "EGLL"}},
            "GND1": {"latitude": 53.0, "longitude": -30.0, "groundspeed": 5, "heading": 0, "altitude": 0},        # on the ground
            "FAR1": {"latitude": 10.0, "longitude": -30.0, "groundspeed": 450, "heading": 90, "altitude": 36000},  # far south
            "BAD1": {"latitude": "x", "longitude": -30.0},
        }
        r = n.situation()
        self.assertEqual(r["updated"], 1234.0)
        self.assertEqual([f["cs"] for f in r["flights"]], ["BAW1"])
        f = r["flights"][0]
        self.assertEqual((f["hdg"], f["gs"], f["alt"], f["type"], f["dep"], f["arr"]), (86, 480, 37000, "B789", "CYYZ", "EGLL"))
        self.assertEqual(len(n.situation(limit=0)["flights"]), 0)


class AtcOnlineTests(unittest.TestCase):
    def test_atc_online(self):
        import vnaaats_server as s, time
        n = s.NetworkTraffic(None, "off", None)
        self.assertIsNone(n.atc_online("CZQO_CTR"))                 # no feed yet: cannot tell
        n.atc_calls, n.updated = {"CZQO_CTR"}, time.time()
        self.assertTrue(n.atc_online("czqo_ctr"))
        self.assertFalse(n.atc_online("CZQO_E_CTR"))                # logged off: its old tracks no longer count
        n.updated = time.time() - 4000                              # stale feed: cannot tell
        self.assertIsNone(n.atc_online("CZQO_E_CTR"))

    def test_refresh_fills_calls(self):
        import vnaaats_server as s
        n = s.NetworkTraffic(s.TrackCache(s.load_fixes()))
        n.refresh_transceivers = lambda *a, **k: None
        n.refresh(fetch=lambda: {"pilots": [], "controllers": [
            {"callsign": "CZQO_CTR", "frequency": "128.100", "facility": 6, "name": "A"},
            {"callsign": "CZQO_ATIS", "frequency": "199.998", "facility": 4, "name": "B"}]})
        self.assertEqual(n.atc_calls, {"CZQO_CTR"})


class CommTests(unittest.TestCase):
    def test_comm(self):
        import vnaaats_server as s
        n = s.NetworkTraffic(None, "x", None)
        n.atc_freq = {"133.500": "CZQO_CTR", "127.100": "EGTT_CTR"}
        n.tuned = {"A1": {"133.500"}, "B2": {"127.100"}, "C3": {"122.800"}, "D4": {"118.000"}}
        self.assertEqual(n.comm_for("a1")["kind"], "oceanic")
        self.assertEqual(n.comm_for("B2")["by"], "EGTT_CTR")
        self.assertEqual(n.comm_for("C3")["kind"], "unicom")
        self.assertIsNone(n.comm_for("D4"))                   # online status unknown: no verdict
        n.positions = {"D4": (50.0, -20.0)}
        self.assertEqual(n.comm_for("D4")["kind"], "none")    # online, tuned to nobody: not tracked
        self.assertIsNone(n.comm_for("NOPE"))
        n.refresh_transceivers(lambda: [{"callsign": "E5", "transceivers": [{"frequency": 133500000}, {"frequency": 133500000}]}])
        self.assertEqual(n.comm_for("E5")["by"], "CZQO_CTR")

    def test_same_frequency_far_away_is_not_a_match(self):
        import vnaaats_server as s
        n = s.NetworkTraffic(None, "x", None)
        n.atc_all = {"121.900": ["HECA_GND", "MDPP_GND"]}            # Cairo Ground and Puerto Plata Ground share a frequency
        n.atc_freq = {"121.900": "MDPP_GND"}
        n.atc_range = {"HECA_GND": 20.0, "MDPP_GND": 20.0}
        n.tx_pos = {"HECA_GND": [(30.12, 31.40)], "MDPP_GND": [(19.75, -70.57)]}
        n.positions = {"CFG5X": (19.75, -70.57)}
        n.tuned = {"CFG5X": {"121.900"}}
        self.assertEqual(n.comm_for("CFG5X")["by"], "MDPP_GND")      # the one that is actually near
        n.atc_all = {"121.900": ["HECA_GND"]}
        n.atc_freq = {"121.900": "HECA_GND"}
        self.assertEqual(n.comm_for("CFG5X")["kind"], "none")        # only Cairo is on it: out of range, so nobody


class SelcalRemarksTests(unittest.TestCase):
    def test_selcal_from_remarks(self):
        import vnaaats_server as s
        self.assertEqual(s.selcal_from_remarks("RMK/TCAS SEL/ABCD PBN/A1"), "ABCD")
        self.assertEqual(s.selcal_from_remarks("sel/xyzw"), "XYZW")                 # any letters, not just A-H J-M P-S
        self.assertEqual(s.selcal_from_remarks("SELCAL KLMN"), "KLMN")
        self.assertEqual(s.selcal_from_remarks("RMK/ SEL/AB12 PBN/A1"), "AB12")                 # numbers are allowed too
        self.assertEqual(s.selcal_from_remarks("SEL/12345"), "")                                 # but still exactly four
        self.assertEqual(s.selcal_from_remarks("NO SELCAL"), "")
        self.assertEqual(s.selcal_from_remarks(None), "")
        rec = s.convert_network_pilot({"callsign": "BAW1", "flight_plan": {"route": "RIKAL 53/50 55/40 55/30 53/20 SOMAX", "remarks": "SEL/FGHJ", "departure": "EGLL", "arrival": "KJFK"}}, [])
        self.assertEqual(rec["selcal"], "FGHJ")


class StationListTests(unittest.TestCase):
    def test_listed(self):
        import cpdlc as c
        for cs in ("NAT_FSS", "CZQO_CTR", "EGTT_CTR", "EISN_CTR", "EGPX_N_CTR", "KZNY_CTR", "LPPO_FSS"):
            self.assertTrue(c.station_listed(cs), cs)
        for cs in ("EGLL_TWR", "EGKK_APP", "KJFK_GND", ""):
            self.assertFalse(c.station_listed(cs), cs)


class RemoveAddEntryTests(unittest.TestCase):
    def setUp(self):
        import vnaaats_server as s, tempfile, os
        self.s = s
        self.st = s.FlightStore(os.path.join(tempfile.mkdtemp(), "f.db"))

    def test_remove_hides_then_add_brings_back(self):
        s, st = self.s, self.st
        st.upsert({"callsign": "BAW1", "route": "52/50 52/40", "relevant": "1", "track": "RR"})
        st.dismiss("baw1", "me")
        self.assertIsNone(st.get("BAW1"))
        self.assertIn("BAW1", st.dismissed_set())
        rec = st.add_manual({"callsign": "BAW1", "route": "52/50", "routeEtas": "--", "track": "RR", "relevant": True}, "me")
        self.assertEqual(rec["manual"]["by"], "me")
        self.assertNotIn("BAW1", st.dismissed_set())
        st.upsert({"callsign": "BAW1", "route": "52/50", "relevant": "1", "track": "RR"})      # plugin update keeps the flag
        self.assertTrue(st.get("BAW1")["manual"])

    def test_dismiss_expires(self):
        st = self.st
        st.dismiss("OLD1", "me")
        st.db.execute("UPDATE dismissed SET at = at - 13*3600")
        self.assertNotIn("OLD1", st.dismissed_set())

    def test_entry_shift(self):
        s = self.s
        self.assertEqual(s.shift_entry_eta("1200 1215 1230 --", "1300", 4), "1300 1315 1330 --")
        self.assertEqual(s.shift_entry_eta("2350 0005 0020", "2340", 3), "2340 2355 0010")
        self.assertEqual(s.shift_entry_eta("0020 0005 2350", "0030", 3), "0100 0045 0030")
        self.assertEqual(s.shift_entry_eta("-- -- --", "1000", 3), "1000 -- --")
        self.assertIsNotNone(s.validate_edit({"entryEta": "1530"})[0])
        self.assertIsNone(s.validate_edit({"entryEta": "2561"})[0])
        self.assertIsNone(s.validate_edit({"entryEta": "15"})[0])

    def test_edit_entry_survives_plugin_update(self):
        st = self.st
        st.upsert({"callsign": "BAW2", "route": "52/50 52/40", "routeEtas": "1200 1215", "relevant": "1", "track": "RR"})
        rec = st.edit("BAW2", {"entryEta": "1300"}, "me")
        self.assertEqual(rec["routeEtas"], "1300 1315")
        st.upsert({"callsign": "BAW2", "route": "52/50 52/40", "routeEtas": "1205 1220", "relevant": "1", "track": "RR"})
        self.assertEqual(st.get("BAW2")["routeEtas"], "1300 1315")

    def _warn(self, route, dep="EGLL", arr="KJFK"):
        s = self.s
        pilot = {"callsign": "TST1", "flight_plan": {"route": route, "departure": dep, "arrival": arr, "altitude": "35000", "aircraft_short": "B772"}}
        return s.oca_warning(s.convert_manual_pilot(pilot, []), pilot, [])

    def test_no_warning_when_the_route_enters_gander_or_shanwick(self):
        self.assertIsNone(self._warn("BEDRA 52/50 52/40 52/30 NAXIL"))
        self.assertIsNone(self._warn("RESNO 63/11 61/13 59/15 RESNO"))          # starts in BIRD but then crosses Shanwick

    def test_warning_when_the_route_has_no_oceanic_coordinates(self):
        w = self._warn("DCT BEDRA UL9 NAXIL DCT")
        self.assertIn("no oceanic coordinates", w)
        self.assertIn("EGLL to KJFK", w)

    def test_warning_names_new_york_santa_maria_and_bird(self):
        self.assertIn("New York", self._warn("40/60 40/50", "KJFK", "LPPT"))
        self.assertIn("Santa Maria", self._warn("38/30 38/20", "KJFK", "LPPT"))
        self.assertIn("Reykjavik (BIRD)", self._warn("65/30 66/20", "KJFK", "EGLL"))
        self.assertIn("will not enter Gander or Shanwick", self._warn("40/60 40/50"))

    def test_tango_and_nat_tracks_never_warn(self):
        s = self.s
        pilot = {"callsign": "TST2", "flight_plan": {"route": "LASNO T9 BEGAS", "departure": "GCRR", "arrival": "EGCC"}}
        self.assertIsNone(s.oca_warning({"track": "T9"}, pilot, []))

    def test_manual_pilot_without_oceanic_route(self):
        s = self.s
        pilot = {"callsign": "BAW9", "flight_plan": {"route": "DCT BEDRA UL9 NAXIL N0450F350 DCT", "departure": "EGLL", "arrival": "KJFK", "altitude": "35000", "aircraft_short": "B772"}}
        rec = s.convert_manual_pilot(pilot, [])
        self.assertEqual(rec["route"], "BEDRA NAXIL")
        self.assertFalse(rec["direction"])
        self.assertIsNone(s.convert_manual_pilot({"callsign": "NOFP1"}, []))


class NatTrakReminderTests(unittest.TestCase):
    def test_star(self):
        import vnaaats_server as s, tempfile, os
        st = s.FlightStore(os.path.join(tempfile.mkdtemp(), "f.db"))
        st.upsert({"callsign": "BAW1", "route": "52/50", "relevant": "1", "track": "RR"})
        self.assertIsNone(st.mark_nt("NOPE1", "me"))
        st.mark_nt("BAW1", "CZQO_CTR (Gary)")
        st.upsert({"callsign": "BAW1", "route": "52/50", "relevant": "1", "track": "RR"})     # plugin update keeps the mark
        rec = st.get("BAW1")
        self.assertTrue(rec["ntSent"])
        class Nt:
            def __init__(self, d): self.d = d
            def by_callsign(self): return self.d
        self.assertFalse(s.nt_stops_reminder(rec, Nt({})))
        self.assertTrue(s.nt_stops_reminder(rec, Nt({"BAW1": {}})))
        self.assertTrue(s.nt_stops_reminder(dict(rec, trackedBy="CZQO_CTR"), Nt({})))
        self.assertTrue(s.nt_stops_reminder(dict(rec, trackedBy="NAT_FSS"), Nt({})))
        self.assertFalse(s.nt_stops_reminder(dict(rec, trackedBy="EGLL_TWR"), Nt({})))
        st.mark_nt("BAW1", "x", sent=False)
        self.assertNotIn("ntSent", st.get("BAW1"))


class TypedCommandTests(unittest.TestCase):
    def test_typed(self):
        import commands as c
        self.assertEqual(c.clean_command({"type": "contactme", "callsign": "baw1"})[2], {"text": ".contactme"})
        self.assertEqual(c.clean_command({"type": "selcal", "callsign": "BAW1", "selcal": "ab-cd"})[2], {"text": ".selcal ABCD"})
        self.assertIsNotNone(c.clean_command({"type": "selcal", "callsign": "BAW1", "selcal": "AB1"})[3])
        self.assertEqual(c.clean_command({"type": "selcal", "callsign": "BAW1", "selcal": "ab-12"})[2], {"text": ".selcal AB12"})
        t = c.clean_command({"type": "natmsg", "callsign": "BAW1"})[2]["text"]
        self.assertTrue(t.startswith(".msg BAW1 *THIS IS AN AUTOMATED MESSAGE* - Your flight plan"))      # the RCL REQ button and Auto RCL send the same message
        ta = c.clean_command({"type": "natmsg", "callsign": "BAW1", "auto": True})[2]["text"]
        self.assertEqual(t, ta)
        self.assertTrue(ta.startswith(".msg BAW1 *THIS IS AN AUTOMATED MESSAGE* - Your flight plan"))
        self.assertTrue(ta.endswith("Further details and assistance can be found at https://ganderoceanic.ca/"))


class ScratchTests(unittest.TestCase):
    def setUp(self):
        self.store = s.FlightStore(":memory:")
        self.store.upsert({"callsign": "BAW1", "type": "A333", "level": "350", "mach": "84", "track": "RR", "route": "52/50 52/40",
                           "routeEtas": "1200 1215", "departure": "EGLL", "arrival": "KJFK", "direction": "1", "relevant": "1"})

    def test_validate(self):
        self.assertEqual(s.validate_edit({"scratch": "ab 12"})[0], {"scratch": "AB 12"})
        self.assertEqual(s.validate_edit({"scratch": ""})[0], {"scratch": ""})
        self.assertIsNotNone(s.validate_edit({"scratch": "x" * 40})[1])
        self.assertIsNotNone(s.validate_edit({"scratch": "bad;chars"})[1])

    def test_web_edit_then_plugin_post_keeps_it(self):
        self.store.edit("BAW1", {"scratch": "SLOW"}, "me")
        self.store.upsert({"callsign": "BAW1", "type": "A333", "level": "350", "mach": "84", "track": "RR", "route": "52/50 52/40",
                           "routeEtas": "1200 1215", "departure": "EGLL", "arrival": "KJFK", "direction": "1", "relevant": "1"})
        self.assertEqual(self.store.get("BAW1")["scratch"], "SLOW")

    def test_plugin_scratch(self):
        self.assertTrue(self.store.set_scratch("baw1", "HI", "Plugin"))
        self.assertEqual(self.store.get("BAW1")["scratch"], "HI")
        self.assertFalse(self.store.set_scratch("NOPE1", "HI", "Plugin"))


class ContactTailTests(unittest.TestCase):
    def text(self, **kw):
        body = {"type": "natmsg", "callsign": "BAW1", "auto": True, "station": "Gander Radio", "freq": "128.100", "fix": "TUDEP"}
        body.update(kw)
        return cm.clean_command(body)[2]["text"]

    def test_with_a_domestic_controller_it_stays_with_them(self):
        t = self.text(comm_kind="domestic", comm_by="MONCTON_CTR", comm_freq="133.500")
        self.assertIn("You are with MONCTON CTR on 133.500: remain with them until advised by ATC to contact Gander Radio on 128.100.", t)
        self.assertTrue(t.endswith("https://ganderoceanic.ca/"))

    def test_on_unicom_or_nobody_it_is_told_who_to_call_and_where(self):
        for kind in ("unicom", "none"):
            t = self.text(comm_kind=kind)
            self.assertIn("There is no domestic controller online for you, so contact Gander Radio on 128.100 at TUDEP with your Callsign only on first contact.", t)

    def test_unknown_gets_both_cases(self):
        t = self.text()
        self.assertIn("If you are on UNICOM", t)
        self.assertIn("If you are with a domestic controller", t)

    def test_the_voice_clearance_message_follows_the_same_rule(self):
        t = self.text(voice=True, comm_kind="domestic", comm_by="CZUL_CTR", comm_freq="132.000")
        self.assertIn("You are requested to contact Gander Radio on 128.100 to obtain a voice clearance prior to entry, however please ask CZUL CTR for a frequency change first before calling.", t)
        self.assertNotIn("You are required to contact", t)
        t = self.text(voice=True, comm_kind="unicom")
        self.assertIn("You are required to contact Gander Radio on 128.100 at TUDEP and obtain a voice clearance prior to entry, with your Callsign only on first contact.", t)

    def test_junk_in_the_comm_fields_is_ignored(self):
        t = self.text(comm_kind="domestic", comm_by="X;DROP TABLE", comm_freq="9")
        self.assertIn("If you are with a domestic controller", t)


class TmiAndEntryPointTests(unittest.TestCase):
    BODY = {"type": "natmsg", "callsign": "BAW1", "auto": True, "station": "Gander Radio", "freq": "128.100"}

    def text(self, **kw):
        b = dict(self.BODY); b.update(kw)
        return cm.clean_command(b)[2]["text"]

    def test_rcl_names_entry_point_and_tmi(self):
        t = self.text(fix="TUDEP", tmi="355")
        self.assertIn("entering the NAT Oceanic Airspace at TUDEP.", t)
        self.assertIn("The current NAT TMI is 355.", t)

    def test_unknown_values_leave_the_wording_alone(self):
        t = self.text(tmi="x5")
        self.assertIn("entering the NAT Oceanic Airspace. ", t)
        self.assertNotIn("TMI", t)

    def test_voice_names_entry_point(self):
        self.assertIn("Oceanic Entry Point (OEP) TUDEP.", self.text(voice=True, fix="TUDEP"))
        self.assertIn("Oceanic Entry Point (OEP). ", self.text(voice=True))

    def test_current_tmi_like_the_website(self):
        v = s
        from datetime import datetime, timezone
        ts = lambda d, h: str(int(datetime(2026, 12, d, h, tzinfo=timezone.utc).timestamp()))
        tracks = [{"direction": 1, "validFrom": ts(20, 11), "validTo": ts(20, 19)},
                  {"direction": 2, "validFrom": ts(21, 1), "validTo": ts(21, 9)}]
        now = datetime(2026, 12, 20, 15, tzinfo=timezone.utc).timestamp()
        self.assertEqual(v.current_tmi(tracks, now), "355")      # the next eastbound system starts on the 21st = day 355
        self.assertEqual(v.current_tmi([], now), "")


class HandoffListTests(unittest.TestCase):
    def tail(self, by):
        return cm.contact_tail("domestic", by, "133.500", "Gander Radio", "128.100", "TUDEP")

    def test_these_hand_over_to_oceanic(self):
        for by in ("MONCTON_CTR", "GANDER_CTR", "MONTREAL_CTR", "SHANNON_CTR", "MADRID_CTR", "BREST_CTR", "SCOTTISH_CTR", "LON_W_CTR"):
            self.assertIn("remain with them until advised by ATC to contact Gander Radio on 128.100.", self.tail(by), by)

    def test_others_do_not(self):
        for by in ("BOS_CTR", "NY_CTR", "LON_E_CTR"):
            t = self.tail(by)
            self.assertIn("do not leave the domestic frequency until advised by the domestic controller. If sent to UNICOM before reaching your Oceanic Entry Point, contact Gander Radio at TUDEP on 128.100.", t, by)


class RouteSetTests(unittest.TestCase):
    def test_route_is_cleaned_and_sent_as_text(self):
        typ, cs, args, err = cm.clean_command({"type": "routeset", "callsign": "BAW1", "route": " tudep  natc  hoist "})
        self.assertEqual((typ, cs, args["text"], err), ("routeset", "BAW1", "TUDEP NATC HOIST", None))

    def test_empty_or_odd_route_is_refused(self):
        self.assertIsNotNone(cm.clean_command({"type": "routeset", "callsign": "BAW1", "route": ""})[3])
        self.assertIsNotNone(cm.clean_command({"type": "routeset", "callsign": "BAW1", "route": "A;B"})[3])
