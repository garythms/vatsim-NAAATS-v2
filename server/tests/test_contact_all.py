import os, sys, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import commands as cm
import contact_all as ca


class Net:
    def __init__(self):
        self.lock = threading.Lock()
        self.positions, self.pilots = {}, {}


class Store:
    def __init__(self): self.d = {}
    def get(self, cs): return self.d.get(cs)


class ContactAllTests(unittest.TestCase):
    def setUp(self):
        self.q, self.net, self.store = cm.CommandQueue(), Net(), Store()
        self.c = ca.ContactAll(self.q, self.net, self.store, ("CZQO", "EGGX"))
        self.net.positions = {"WEST1": (52.0, -45.0), "EAST1": (52.0, -20.0), "GROUND": (52.0, -40.0), "LAND": (51.0, -5.0), "TRK": (53.0, -35.0), "SLOW": (53.0, -38.0)}
        for cs in self.net.positions:
            self.net.pilots[cs] = {"altitude": 35000, "groundspeed": 450}
        self.net.pilots["GROUND"] = {"altitude": 0, "groundspeed": 0}
        self.net.pilots["SLOW"] = {"altitude": 35000, "groundspeed": 20}
        self.store.d["TRK"] = {"trackedBy": "CZQO_CTR"}

    def test_gander_gets_the_west_side_shanwick_the_east(self):
        self.assertEqual(self.c.aircraft("CZQO_CTR"), ["WEST1"])        # not on the ground, not tracked, not parked, not over land
        self.assertEqual(self.c.aircraft("EGGX_CTR"), ["EAST1"])
        self.assertEqual(sorted(self.c.aircraft("NAT_FSS")), ["EAST1", "WEST1"])

    def test_only_aircraft_inside_the_real_outline_are_offered(self):
        # AAL103 was offered Contact Me while well south of Gander: the old test was a box from 43N to 72N and 53W to 15W
        self.net.positions = {"NY": (44.0, -45.0), "NY_EDGE": (44.8, -35.0), "SANTA_MARIA": (43.5, -25.0), "BIRD": (64.5, -35.0), "GANDER": (50.0, -40.0),
                              "SHAN_EAST": (50.0, -9.0), "SHAN": (50.0, -22.0), "DOMESTIC": (50.0, -52.0), "NORTH_OK": (62.0, -40.0)}
        for cs in self.net.positions:
            self.net.pilots[cs] = {"altitude": 35000, "groundspeed": 450}
        self.store.d = {cs: {"direction": True} for cs in self.net.positions}
        self.assertEqual(sorted(self.c.aircraft("CZQO_CTR")), ["GANDER", "NORTH_OK"])
        self.assertEqual(sorted(self.c.aircraft("EGGX_CTR")), ["SHAN"])
        self.assertEqual(sorted(self.c.aircraft("NAT_FSS")), ["GANDER", "NORTH_OK", "SHAN"])
        self.assertTrue(ca.in_airspace("CZQO_FSS", 44.6, -45.0))        # the 44.5N southern edge west of 40W
        self.assertFalse(ca.in_airspace("CZQO_FSS", 44.6, -35.0))       # but 45N between 40W and 30W

    def test_aircraft_within_60_nm_of_leaving_are_left_out(self):
        self.net.positions = {"EB_NEAR": (52.0, -30.5), "EB_FAR": (52.0, -35.0), "WB_NEAR": (52.0, -52.0), "WB_FAR": (52.0, -45.0), "UNK": (52.0, -31.0)}
        for cs in self.net.positions:
            self.net.pilots[cs] = {"altitude": 35000, "groundspeed": 450}
        self.net.pilots["UNK"]["heading"] = 90                               # no filed direction: the heading says eastbound
        self.store.d = {"EB_NEAR": {"direction": True}, "EB_FAR": {"direction": True}, "WB_NEAR": {"direction": False}, "WB_FAR": {"direction": False}}
        self.assertEqual(sorted(self.c.aircraft("CZQO_CTR")), ["EB_FAR", "WB_FAR"])   # Gander: east edge 30W, west edge 53W (60 nm is about 1.6 degrees here)
        self.assertGreater(ca.nm_to_exit("CZQO_CTR", 52.0, -35.0, True), 60)
        self.assertLess(ca.nm_to_exit("CZQO_CTR", 52.0, -31.0, True), 60)
        self.assertIsNone(ca.nm_to_exit("CZQO_CTR", 52.0, -35.0, None))

    def test_aircraft_only_skimming_a_corner_are_left_out(self):
        # inside the outline just under the 63.5N northern edge, heading north-east: out of it within a few miles. The same place heading south-west stays in.
        self.net.positions = {"SKIM": (64.2, -57.5), "DEEP": (64.2, -57.5), "MID": (52.0, -45.0)}
        self.net.pilots = {"SKIM": {"altitude": 40000, "groundspeed": 480, "heading": 60}, "DEEP": {"altitude": 40000, "groundspeed": 480, "heading": 200},
                           "MID": {"altitude": 35000, "groundspeed": 450, "heading": 90}}
        self.assertEqual(sorted(self.c.aircraft("CZQO_CTR")), ["DEEP", "MID"])
        self.assertLess(ca.nm_inside_ahead("CZQO_CTR", 64.2, -57.5, 60), 60)
        self.assertIsNone(ca.nm_inside_ahead("CZQO_CTR", 64.2, -57.5, None))

    def test_distances_and_choosing_which_aircraft(self):
        self.net.positions = {"A1": (52.0, -45.0), "A2": (56.0, -40.0), "A3": (46.0, -35.0)}
        for cs in self.net.positions:
            self.net.pilots[cs] = {"altitude": 35000, "groundspeed": 450, "heading": 90}
        self.store.d = {}
        c = {a["callsign"]: a for a in self.c.candidates("CZQO_CTR")}
        self.assertEqual(list(c), ["A1", "A2", "A3"])                      # west to east
        self.assertEqual((c["A1"]["fromEntryNm"], c["A1"]["toExitNm"]), (round(8 * 60 * 0.6157), round(15 * 60 * 0.6157)))   # 53W in, 30W out
        self.assertEqual((c["A3"]["toNsNm"], c["A3"]["ns"]), (60, "S"))    # 46N: 60 nm above the 45N boundary
        self.assertEqual((c["A2"]["toNsNm"], c["A2"]["ns"]), (300, "N"))
        st = self.c.status("tok", "CZQO_CTR", True)
        self.assertEqual(len(st["aircraft"]), 3)
        self.assertEqual(self.c.answer("tok", "CZQO_CTR", "me", True, ["A2", "ZZZ9"]), ["A2"])    # only the ticked, still eligible ones
        self.assertEqual([c["callsign"] for c in self.q.pending_for("CZQO_CTR")], ["A2"])

    def test_nothing_ticked_sends_nothing(self):
        self.assertEqual(self.c.answer("tok", "CZQO_CTR", "me", True, []), [])
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])

    def test_offer_only_with_cpdlc_and_only_once(self):
        self.assertFalse(self.c.status("tok", "CZQO_CTR", False)["ask"])    # not connected to CPDLC yet
        st = self.c.status("tok", "CZQO_CTR", True)
        self.assertTrue(st["ask"])
        self.assertEqual(st["count"], 1)
        self.assertEqual(self.c.answer("tok", "CZQO_CTR", "me", True), ["WEST1"])
        self.assertFalse(self.c.status("tok", "CZQO_CTR", True)["ask"])     # one time only
        self.assertEqual(self.c.answer("tok", "CZQO_CTR", "me", True), [])  # a second press sends nothing
        self.assertEqual(len(self.q.pending_for("CZQO_CTR")), 1)

    def test_contact_me_commands_are_queued_for_the_controller(self):
        self.c.answer("t", "EGGX_CTR", "me", True)
        cmd = self.q.pending_for("EGGX_CTR")[0]
        self.assertEqual((cmd["type"], cmd["callsign"], cmd["args"]), ("contactme", "EAST1", {"text": ".contactme"}))

    def test_no_means_nothing_is_sent_and_no_aircraft_means_no_offer(self):
        self.assertEqual(self.c.answer("t", "CZQO_CTR", "me", False), [])
        self.assertEqual(self.q.pending_for("CZQO_CTR"), [])
        self.net.positions = {}
        self.assertFalse(self.c.status("t2", "CZQO_CTR", True)["ask"])
        self.net.positions = {"WEST1": (52.0, -45.0)}
        self.assertFalse(self.c.status("t2", "CZQO_CTR", True)["ask"])      # it was settled when they connected: not asked later

    def test_never_more_than_the_limit(self):
        self.net.positions = {"A%d" % i: (52.0, -40.0 - i * 0.1) for i in range(100)}
        self.net.pilots = {}
        self.assertEqual(len(self.c.aircraft("CZQO_CTR")), ca.MAX_AIRCRAFT)


if __name__ == "__main__":
    unittest.main()
