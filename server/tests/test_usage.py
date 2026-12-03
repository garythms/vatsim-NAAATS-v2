import os, sys, unittest, tempfile, time
os.environ.setdefault("VNAAATS_APP_ONLY", "off")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import vnaaats_server as s
import usage as usage_mod


class UsageTest(unittest.TestCase):
    def setUp(self):
        self.store = s.FlightStore(os.path.join(tempfile.mkdtemp(), "t.db"))
        self.clock = [1_800_000_000.0]
        self.u = usage_mod.Usage(self.store, now=lambda: self.clock[0])

    def test_sectors_from_position_names(self):
        self.assertEqual(usage_mod.sector_of("CZQO_FSS"), "Gander")
        self.assertEqual(usage_mod.sector_of("EGGX_CTR"), "Shanwick")
        self.assertEqual(usage_mod.sector_of("KZWY_FSS"), "New York")
        self.assertEqual(usage_mod.sector_of("NY_CTR"), "New York")
        self.assertEqual(usage_mod.sector_of("EISN_CTR"), "")
        self.assertEqual(usage_mod.sector_of("NAT_FSS"), "")

    def test_numbers_add_up_per_controller(self):
        for _ in range(30):
            self.u.add_time("1800001", "CZQO_CTR", 60)           # 30 minutes
        self.u.add_time("1800001", "EGGX_CTR", 1800)             # a gap that long is not counted
        self.u.add_time("1800001", "EGGX_CTR", 60)
        self.u.add_telex("1800001", "CZQO_CTR", 3)
        self.u.add_clearance("1800001", "CZQO_CTR")
        for cs, tr in (("BAW1", "A"), ("BAW2", "A"), ("DLH3", "B"), ("BAW1", "A")):
            self.u.add_aircraft("1800001", cs, tr)
        self.u.add_time("1800002", "CZQO_CTR", 60)
        r = self.u.summary("1800001")
        self.assertEqual(r["sectors"]["Gander"], 0.5)
        self.assertEqual(r["sectors"]["Shanwick"], 0.0)
        self.assertEqual((r["telexesTotal"], r["clearancesTotal"], r["aircraftTotal"]), (3, 1, 3))
        self.assertEqual(r["busiestTrack"], {"track": "A", "aircraft": 2})
        self.assertEqual(self.u.summary("1800002")["hoursTotal"], 0.0)       # 60 s is a hundredth of an hour
        self.assertEqual(self.u.summary("999")["last"], None)

    def test_month_and_total_differ(self):
        self.u.add_telex("1800001", "CZQO_CTR")
        self.clock[0] += 40 * 86400
        self.u.add_telex("1800001", "CZQO_CTR", 2)
        r = self.u.summary("1800001")
        self.assertEqual((r["telexesMonth"], r["telexesTotal"]), (2, 3))

    def test_non_numeric_cid_is_ignored(self):
        self.u.add_telex("ADMIN", "CZQO_CTR")
        self.assertEqual(self.u.summary("ADMIN")["telexesTotal"], 0)


class YearHoursTest(unittest.TestCase):
    def test_reads_and_keeps_the_website_hours_and_survives_a_failure(self):
        clock, calls = [1000.0], []
        def ok(url, secret):
            calls.append((url, secret))
            return {"since": "2026-01-01", "hours": 61.97, "sectors": {"Gander": 50.04, "Shanwick": 11.93}}
        y = usage_mod.YearHours("https://x.test/api/vnaaats/hours/", "sec", now=lambda: clock[0], opener=ok)
        r = y.get("1800001")
        self.assertEqual(r, {"since": "2026-01-01", "hours": 62.0, "sectors": {"Gander": 50.0, "Shanwick": 11.9, "New York": 0.0}})
        self.assertEqual(calls, [("https://x.test/api/vnaaats/hours/1800001", "sec")])
        y.get("1800001")
        self.assertEqual(len(calls), 1)                                  # kept for hours
        def bad(url, secret): raise OSError("down")
        y2 = usage_mod.YearHours("https://x.test/h", "sec", now=lambda: clock[0], opener=bad)
        self.assertIsNone(y2.get("1800001"))
        self.assertIsNone(usage_mod.YearHours("off", "sec").get("1800001"))
        self.assertIsNone(usage_mod.YearHours("https://x.test/h", "").get("1800001"))   # no secret, no call
        self.assertIsNone(usage_mod.YearHours("https://x.test/h", "sec", opener=ok).get("abc"))


class AuthTimeTest(unittest.TestCase):
    def test_touch_counts_time_only_on_a_position(self):
        a = s.Auth({}); got = []
        a.on_usage = lambda cid, pos, sec: got.append((cid, pos, round(sec)))
        tok = a.create_session("1800001", "T", "key")
        a.sessions[tok]["seen"] = time.time() - 5
        a.touch(tok)
        self.assertEqual(got, [])                                    # no position yet
        a.sessions[tok]["position"] = "CZQO_CTR"; a.sessions[tok]["seen"] = time.time() - 5
        a.touch(tok)
        self.assertEqual(got, [("1800001", "CZQO_CTR", 5)])


if __name__ == "__main__":
    unittest.main()
