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

    def test_only_oceanic_positions_count(self):
        self.assertEqual(usage_mod.position_of("czqx_fss"), "CZQX_FSS")
        self.assertEqual(usage_mod.position_of("NAT_FSS"), "NAT_FSS")
        self.assertEqual(usage_mod.position_of("KZWY_FSS"), "KZWY_FSS")
        self.assertEqual(usage_mod.position_of("EGLL_TWR"), "")
        self.assertEqual(usage_mod.position_of(None), "")

    def test_numbers_add_up_per_controller(self):
        for _ in range(30):
            self.u.add_time("1800001", "CZQX_FSS", 60)           # 30 minutes
        self.u.add_time("1800001", "EGGX_CTR", 1800)             # a gap that long is not counted
        self.clock[0] += 10
        self.u.add_time("1800001", "NAT_FSS", 60)
        self.u.add_telex("1800001", "CZQX_FSS", 3)
        self.u.add_clearance("1800001", "CZQX_FSS")
        for cs, tr in (("BAW1", "A"), ("BAW2", "A"), ("DLH3", "B"), ("BAW1", "A")):
            self.u.add_aircraft("1800001", cs, tr)
        self.u.add_time("1800002", "CZQX_FSS", 60)
        r = self.u.summary("1800001")
        self.assertEqual(r["positions"], [{"position": "CZQX_FSS", "hours": 0.5}, {"position": "NAT_FSS", "hours": 0.0}][:1])   # a minute is too little to list
        self.assertEqual((r["telexesTotal"], r["clearancesTotal"], r["aircraftTotal"]), (3, 1, 3))
        self.assertEqual(r["busiestTrack"], {"track": "A", "aircraft": 2})
        self.assertEqual(r["last"]["position"], "CZQX_FSS")      # the telex and clearance came after the NAT_FSS minute
        self.assertEqual(self.u.summary("1800002")["hoursTotal"], 0.0)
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


class OldTableTest(unittest.TestCase):
    def test_a_table_from_the_first_version_is_replaced_not_broken(self):
        store = s.FlightStore(os.path.join(tempfile.mkdtemp(), "o.db"))
        store.db.execute("""CREATE TABLE usage (cid TEXT NOT NULL, day TEXT NOT NULL, sector TEXT NOT NULL DEFAULT '', seconds REAL NOT NULL DEFAULT 0,
            telexes INTEGER NOT NULL DEFAULT 0, clearances INTEGER NOT NULL DEFAULT 0, last REAL NOT NULL DEFAULT 0, last_position TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (cid, day, sector))""")
        store.db.execute("INSERT INTO usage (cid, day, sector, seconds) VALUES ('1800001','2026-12-03','Gander',600)")
        store.db.commit()
        u = usage_mod.Usage(store)
        u.add_time("1800001", "CZQX_FSS", 60)
        self.assertEqual(u.summary("1800001")["hoursTotal"], 0.0)
        u2 = usage_mod.Usage(store)                                      # a second start keeps what the new table holds
        u2.add_time("1800001", "CZQX_FSS", 60)
        self.assertEqual(u2.summary("1800001")["last"]["position"], "CZQX_FSS")


class YearHoursTest(unittest.TestCase):
    def items(self, n):
        mk = lambda cs, st, en: {"callsign": cs, "start": st, "end": en}
        pages = [
            [mk("CZQX_FSS", "2026-03-01T10:00:00", "2026-03-01T12:30:00"), mk("EGLL_TWR", "2026-03-02T10:00:00", "2026-03-02T15:00:00"),
             mk("NAT_FSS", "2026-04-01T09:00:00", "2026-04-01T10:00:00")],
            [mk("CZQX_FSS", "2025-12-30T10:00:00", "2025-12-30T20:00:00"), mk("CZQX_FSS", "2026-05-01T10:00:00", "2026-05-01T11:00:00"),
             mk("EGGX_CTR", "2026-05-02T10:00:00", None)]]
        return pages[n]

    def test_adds_up_oceanic_positions_for_this_year_only_over_several_pages(self):
        seen = []
        def op(url):
            seen.append(url)
            off = int(url.split("offset=")[1])
            return {"items": self.items(off // 3) if off < 6 else [], "count": 6}        # this fake server sends 3 at a time
        y = usage_mod.YearHours("https://x.test/v2/members/{cid}/atc", now=lambda: 1_790_000_000.0, opener=op)
        r = y.warm("1800001", wait=True)
        self.assertEqual(seen[0], "https://x.test/v2/members/1800001/atc?limit=100&offset=0")
        self.assertEqual(r, {"since": "2026-01-01", "hours": 4.5, "hoursMonth": 0.0, "hoursAll": 14.5, "positions": [{"position": "CZQX_FSS", "hours": 3.5}, {"position": "NAT_FSS", "hours": 1.0}]})
        n = len(seen)
        y.warm("1800001", wait=True)
        self.assertEqual(len(seen), n)                                   # kept for hours

    def test_failure_and_off(self):
        def bad(url): raise OSError("down")
        y = usage_mod.YearHours("https://x.test/{cid}", opener=bad)
        self.assertIsNone(y.warm("1800001", wait=True))
        self.assertIsNone(usage_mod.YearHours("off", opener=bad).warm("1800001", wait=True))
        self.assertIsNone(usage_mod.YearHours("https://x.test/{cid}", opener=bad).warm("abc", wait=True))

    def test_a_later_failure_keeps_the_last_good_figures(self):
        import urllib.error
        t = [1_790_000_000.0]
        state = {"fail": False}
        def op(url):
            if state["fail"]:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            return {"items": [{"callsign": "NAT_FSS", "start": "2026-04-01T09:00:00", "end": "2026-04-01T10:00:00"}], "count": 1}
        y = usage_mod.YearHours("https://x.test/{cid}", now=lambda: t[0], opener=op, sleep=lambda s: None)
        self.assertEqual(y.warm("1800001", wait=True)["hours"], 1.0)
        state["fail"] = True
        t[0] += 7 * 3600                                                 # the cached copy has expired
        self.assertEqual(y.warm("1800001", wait=True)["hours"], 1.0)     # VATSIM says 429 for ever: the old figures stay

    def test_the_gander_website_is_asked_first(self):
        asked = []
        def gander(url, secret):
            asked.append((url, secret))
            return {"cid": 1800001, "since": "2026-01-01", "hours": 120.4, "hoursMonth": 9.0, "hoursAll": 310.2, "positions": [{"position": "NAT_FSS", "hours": 90.0}]}
        def vatsim(url): raise AssertionError("VATSIM must not be asked")
        y = usage_mod.YearHours("https://x.test/{cid}", opener=vatsim, gander_url="https://g.test/api/vnaaats/hours/{cid}", gander_secret="s3", gander_opener=gander)
        r = y.warm("1800001", wait=True)
        self.assertEqual(asked, [("https://g.test/api/vnaaats/hours/1800001", "s3")])
        self.assertEqual((r["hours"], r["hoursAll"], r["hoursMonth"]), (120.4, 310.2, 9.0))

    def test_vatsim_history_is_the_fallback_when_gander_fails(self):
        def gander(url, secret): raise OSError("down")
        y = usage_mod.YearHours("https://x.test/{cid}", now=lambda: 1_790_000_000.0,
                                opener=lambda u: {"items": [{"callsign": "NAT_FSS", "start": "2026-04-01T09:00:00", "end": "2026-04-01T10:00:00"}], "count": 1},
                                gander_url="https://g.test/{cid}", gander_secret="s3", gander_opener=gander)
        self.assertEqual(y.warm("1800001", wait=True)["hours"], 1.0)

    def test_gander_is_not_asked_without_a_secret(self):
        def gander(url, secret): raise AssertionError("no secret, no call")
        y = usage_mod.YearHours("off", gander_url="https://g.test/{cid}", gander_secret="", gander_opener=gander)
        self.assertIsNone(y.warm("1800001", wait=True))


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


def test_year_hours_reads_sessions_nested_under_connection_id():
    import time
    real = {"items": [{"connection_id": {"callsign": "CZQX_FSS", "start": "2026-12-02T10:00:00Z", "end": "2026-12-02T11:30:00Z"}, "aircrafttracked": 29}], "count": 1}
    y = usage_mod.YearHours("x{cid}", now=lambda: time.mktime((2026, 12, 9, 0, 0, 0, 0, 0, 0)), opener=lambda u: real, sleep=lambda s: None)
    assert y._load("1")["hours"] == 1.5
