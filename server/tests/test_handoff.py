import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import handoff as h

ROUTE = [("A", 55, -40), ("RESNO", 55, -30), ("55/20", 55, -20), ("DOGAL", 54.5, -10)]
SHANNON = [{"callsign": "EISN_N_CTR", "frequency": "122.975"}, {"callsign": "EISN_ATIS", "frequency": "1"}]


class HandoffTests(unittest.TestCase):
    def test_exit_to_shannon_soon_with_controller(self):
        r = h.hint(ROUTE, (55, -11), SHANNON)
        self.assertEqual((r["facility"], r["fix"], r["controller"], r["soon"], r["unicom"]), ("EISN", "DOGAL", "EISN_N_CTR", True, False))

    def test_gisti_is_domestic_and_malot_is_the_exit(self):
        self.assertEqual(h.EXIT_FACILITY.get("MALOT"), "EISN")
        self.assertNotIn("GISTI", h.EXIT_FACILITY)

    def test_not_soon_when_far(self):
        r = h.hint(ROUTE, (55, -25), SHANNON)
        self.assertFalse(r["soon"])
        self.assertGreater(r["nm"], 400)

    def test_30w_crossing_goes_to_the_other_centre(self):
        r = h.hint(ROUTE, (55, -35), [{"callsign": "EGGX_CTR", "frequency": "127.9"}])
        self.assertEqual((r["facility"], r["fix"], r["controller"]), ("EGGX", "30W", "EGGX_CTR"))
        w = h.hint(list(reversed(ROUTE)), (55, -25), [{"callsign": "CZQO_CTR", "frequency": "131.7"}])
        self.assertEqual((w["facility"], w["fix"]), ("CZQO", "30W"))

    def test_combined_nat_position_has_no_30w_handoff(self):
        east = [("RESNO", 55, -40), ("55/30", 55, -30), ("55/20", 55, -20), ("DOGAL", 54.5, -10)]
        nat = [{"callsign": "NAT_FSS", "frequency": "127.9"}]
        r = h.hint(east, (55, -29), nat)                       # just past 30W: not leaving oceanic airspace, nothing to hand over yet
        self.assertEqual((r["facility"], r["fix"]), ("EISN", "DOGAL"))
        self.assertTrue(r["unicom"])                           # nobody online for Shannon, but that is at DOGAL, not at 30W
        self.assertGreater(r["nm"], 300)
        self.assertEqual(h.hint(east, (55, -35), nat)["fix"], "DOGAL")
        self.assertEqual(h.hint(east, (55, -35), [{"callsign": "NAT_1_FSS"}])["fix"], "DOGAL")
        self.assertEqual(h.hint(east, (55, -35), [{"callsign": "EGGX_CTR"}])["fix"], "30W")      # separate centres: still handed over

    def test_14w_landfall_points_are_domestic_not_exits(self):
        for fix in ("GISTI", "RILED", "XETBO", "LEKVA", "ELSOX", "EPUNA", "ATSUR"):
            self.assertNotIn(fix, h.EXIT_FACILITY)

    def test_track_ending_exit_then_landfall_hands_off_at_the_exit(self):
        r = h.hint([("A", 52, -30), ("LIMRI", 52, -15), ("RILED", 52, -14)], (52, -17), SHANNON)
        self.assertEqual((r["facility"], r["fix"], r["controller"]), ("EISN", "LIMRI", "EISN_N_CTR"))
        r = h.hint([("A", 52, -30), ("MALOT", 52, -15), ("GISTI", 52, -14)], (52, -17), SHANNON)
        self.assertEqual((r["facility"], r["fix"]), ("EISN", "MALOT"))

    def test_route_naming_only_the_landfall_hands_off_at_the_landfall(self):
        r = h.hint([("A", 52, -30), ("52/20", 52, -20), ("RILED", 52, -14)], (52, -25), SHANNON)
        self.assertEqual((r["facility"], r["fix"]), ("EISN", "RILED"))

    def test_nobody_online_means_unicom(self):
        r = h.hint(ROUTE, (55, -11), [])
        self.assertTrue(r["unicom"] and r["controller"] == "")

    def test_far_from_the_route_gives_nothing(self):
        self.assertIsNone(h.hint(ROUTE, (40, -11), SHANNON))
        self.assertIsNone(h.hint(ROUTE[:1], (55, -35), SHANNON))

    def test_unknown_exit_fix_gives_nothing(self):
        self.assertIsNone(h.hint([("A", 50, -20), ("ZZZZZ", 50, -10)], (50, -15), SHANNON))

    def test_short_code_of_the_online_position(self):
        r = h.hint([("46/50", 46, -50), ("ALLRY", 46, -52.5)], (46, -52), [{"callsign": "CZQM_CTR", "frequency": "132.200"}, {"callsign": "CZQX_CTR", "frequency": "132.100"}])
        self.assertEqual(h.CODES.get("CZQM_CTR"), "QM")
        self.assertEqual([o["callsign"] for o in r["online"]], ["CZQX_CTR", "CZQM_CTR"])   # Gander Domestic first, Moncton as the stand-in
        r2 = h.hint([("46/50", 46, -50), ("ALLRY", 46, -52.5)], (46, -52), [{"callsign": "CZQM_CTR", "frequency": "132.200"}])
        self.assertEqual((r2["controller"], r2["code"], r2["unicom"]), ("CZQM_CTR", "QM", False))
        r3 = h.hint([("46/50", 46, -50), ("ALLRY", 46, -52.5)], (46, -52), [{"callsign": "CZQX_APP", "frequency": "1"}])
        self.assertTrue(r3["unicom"])                                                        # approach is not a handoff target

    def test_gander_domestic_exit(self):
        r = h.hint([("46/50", 46, -50), ("ALLRY", 46, -52.5)], (46, -52), [{"callsign": "CZQX_CTR", "frequency": "132.1"}])
        self.assertEqual((r["facility"], r["controller"]), ("CZQX", "CZQX_CTR"))

class GanderFssTrial(unittest.TestCase):
    """Until 1 January 2027 Gander Radio may be online as CZQO_FSS instead of CZQO_CTR."""
    def test_czqo_fss_is_found_for_handoff(self):
        online = [{"callsign": "CZQO_FSS", "frequency": "128.100"}, {"callsign": "KJFK_TWR", "frequency": "119.1"}]
        self.assertEqual([c["callsign"] for c in h.pick_online("CZQO", online)], ["CZQO_FSS"])

    def test_czqo_fss_has_a_euroscope_code(self):
        self.assertEqual(h.CODES.get("CZQO_FSS"), h.CODES.get("CZQO_CTR"))


class PendingHandoffTests(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.p = h.PendingHandoffs(now=lambda: self.t[0])

    def test_claim_once_then_dedupe(self):
        self.assertTrue(self.p.claim("baw1", "eggx_ctr"))
        self.assertEqual(self.p.target("BAW1"), "EGGX_CTR")
        self.assertFalse(self.p.claim("BAW1", "EGGX_CTR"))             # the same handoff reported again a moment later: one message only
        self.t[0] += 61
        self.assertTrue(self.p.claim("BAW1", "EGGX_CTR"))              # a new attempt after the dedupe window

    def test_a_different_target_is_a_new_handoff(self):
        self.assertTrue(self.p.claim("BAW1", "EGGX_CTR"))
        self.assertTrue(self.p.claim("BAW1", "EISN_CTR"))

    def test_note_then_claim_is_not_sent_twice(self):
        self.p.note("BAW1", "EGGX_CTR")                                  # started from vNAAATS: the pilot was told already
        self.assertFalse(self.p.claim("BAW1", "EGGX_CTR"))

    def test_clear_and_expiry(self):
        self.p.note("BAW1", "EGGX_CTR")
        self.p.clear("BAW1")
        self.assertEqual(self.p.target("BAW1"), "")
        self.p.note("BAW1", "EGGX_CTR")
        self.t[0] += h.PendingHandoffs.HOLD_SECONDS + 1
        self.assertEqual(self.p.target("BAW1"), "")                     # nobody answered: prompts can come back


if __name__ == "__main__":
    unittest.main()
