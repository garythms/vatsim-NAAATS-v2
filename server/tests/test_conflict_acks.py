import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import vnaaats_server as s


class ConflictAckTests(unittest.TestCase):
    def test_an_acknowledgement_survives_a_short_gap(self):
        acks, gone = {"A-B": "C"}, {}
        s.update_conflict_acks(acks, gone, {}, 1000.0)                    # the pair is missing from one report
        self.assertEqual(acks, {"A-B": "C"})
        s.update_conflict_acks(acks, gone, {"A-B": "C"}, 1030.0)          # and is back
        self.assertEqual(acks, {"A-B": "C"})
        self.assertEqual(gone, {})

    def test_it_is_forgotten_after_a_long_gap(self):
        acks, gone = {"A-B": "W"}, {}
        s.update_conflict_acks(acks, gone, {}, 1000.0)
        s.update_conflict_acks(acks, gone, {}, 1000.0 + s.CONFLICT_ACK_GRACE_SECONDS + 1)
        self.assertEqual(acks, {})
        self.assertEqual(gone, {})

    def test_a_warning_that_becomes_critical_needs_attention_again(self):
        acks, gone = {"A-B": "W"}, {}
        s.update_conflict_acks(acks, gone, {"A-B": "C"}, 1000.0)
        self.assertEqual(acks, {})

    def test_a_critical_acknowledgement_also_covers_the_warning(self):
        self.assertTrue(s.conflict_is_acked({"A-B": "C"}, "A-B", "W"))
        self.assertTrue(s.conflict_is_acked({"A-B": "C"}, "A-B", "C"))
        self.assertTrue(s.conflict_is_acked({"A-B": "W"}, "A-B", "W"))
        self.assertFalse(s.conflict_is_acked({"A-B": "W"}, "A-B", "C"))
        self.assertFalse(s.conflict_is_acked({}, "A-B", "W"))


if __name__ == "__main__":
    unittest.main()
