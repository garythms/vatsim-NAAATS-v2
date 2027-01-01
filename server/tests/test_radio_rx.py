import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from radio_rx import RadioRx, clean_callsigns, clean_freq, STALE_SECONDS


class RadioRxTest(unittest.TestCase):
    def test_callsigns_are_cleaned(self):
        self.assertEqual(clean_callsigns("baw1, dlh 2,,BAW1"), ["BAW1", "DLH2"])
        self.assertEqual(clean_callsigns(["a"] * 3), ["A"])
        self.assertEqual(len(clean_callsigns([str(i) for i in range(20)])), 8)
        self.assertEqual(clean_callsigns("<script>"), ["SCRIPT"])

    def test_frequency_accepts_mhz_or_hz_and_rejects_nonsense(self):
        self.assertEqual(clean_freq("123.45"), "123.450")
        self.assertEqual(clean_freq(123450000), "123.450")
        self.assertEqual(clean_freq(123450), "123.450")
        self.assertEqual(clean_freq("abc"), "")
        self.assertEqual(clean_freq("9"), "")

    def test_a_talker_appears_then_moves_to_history_when_they_stop(self):
        r = RadioRx()
        self.assertTrue(r.report("CZQO_FSS", [{"who": "baw1", "freq": "123.45"}], 100.0))
        s = r.status("czqo_fss", 101.0)
        self.assertTrue(s["active"])
        self.assertEqual([t["who"] for t in s["talking"]], ["BAW1"])
        self.assertEqual(s["talking"][0]["since"], 100.0)
        self.assertFalse(r.report("CZQO_FSS", [], 104.0))
        s = r.status("CZQO_FSS", 105.0)
        self.assertEqual(s["talking"], [])
        self.assertEqual(s["recent"][0]["who"], "BAW1")
        self.assertEqual(s["recent"][0]["secs"], 4)
        self.assertEqual(s["recent"][0]["freq"], "123.450")

    def test_two_talkers_at_once_and_the_first_keeps_its_start(self):
        r = RadioRx()
        r.report("P", [{"who": "A1"}], 10.0)
        r.report("P", [{"who": "A1"}, {"who": "B2"}], 12.0)
        s = r.status("P", 12.5)
        self.assertEqual(sorted(t["who"] for t in s["talking"]), ["A1", "B2"])
        a = [t for t in s["talking"] if t["who"] == "A1"][0]
        self.assertEqual(a["since"], 10.0)

    def test_the_bridge_going_quiet_ends_the_call(self):
        r = RadioRx()
        r.report("P", [{"who": "A1"}], 10.0)
        s = r.status("P", 10.0 + STALE_SECONDS + 1)
        self.assertFalse(s["active"])
        self.assertEqual(s["talking"], [])
        self.assertEqual(s["recent"][0]["who"], "A1")

    def test_positions_are_separate_and_unknown_is_inactive(self):
        r = RadioRx()
        r.report("P1", [{"who": "A1"}], 1.0)
        self.assertEqual(r.status("P2", 2.0), {"active": False, "talking": [], "recent": []})

    def test_history_is_capped(self):
        r = RadioRx()
        for i in range(80):
            r.report("P", [{"who": "A%d" % i}], float(i * 2))
            r.report("P", [], float(i * 2 + 1))
        self.assertEqual(len(r.status("P", 200.0)["recent"]), 50)


if __name__ == "__main__":
    unittest.main()
