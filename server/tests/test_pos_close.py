import threading
import unittest

import commands
import pos_close


class FakeStation:
    def __init__(self, calls, fail=()):
        self.lock = threading.RLock()
        self.connected = {"BAW1": {}, "AAL2": {}}
        self.calls, self.fail = calls, fail

    def send(self, cs, text, ra="WU", mrn=None, by=""):
        if cs in self.fail:
            raise RuntimeError("no answer")
        self.calls.append(("send", cs, text, ra))

    def unicom(self, cs, by=""):
        self.calls.append(("unicom", cs))


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def make(station=True, fail=()):
    clock, calls = Clock(), []
    q = commands.CommandQueue(now=clock)
    st = FakeStation(calls, fail) if station else None
    c = pos_close.PositionClose(q, lambda tok: st, now=clock, start=False)
    return c, q, clock, calls


class CloseTests(unittest.TestCase):
    def test_countdown_then_messages_and_frequency_text(self):
        c, q, clock, calls = make()
        s = c.begin("NAT_FSS", "tok", "NAT_FSS (Gary)")
        self.assertEqual(s["state"], "countdown")
        self.assertAlmostEqual(s["startingInSeconds"], pos_close.WARN_SECONDS)
        clock.t += 5
        c.tick()
        self.assertEqual(calls, [])                                   # not yet
        clock.t += 6
        c.tick()
        sent = [x for x in calls if x[0] == "send"]
        self.assertEqual([x[1] for x in sent], ["AAL2", "BAW1"])
        self.assertTrue(all(x[2] == pos_close.CPDLC_TEXT and x[3] == "NE" for x in sent))
        self.assertEqual([x[1] for x in calls if x[0] == "unicom"], ["AAL2", "BAW1"])
        cmds = q.pending_for("NAT_FSS")
        self.assertEqual(len(cmds), 1)
        self.assertEqual(cmds[0]["type"], "closemsg")
        self.assertEqual(cmds[0]["args"]["text"], pos_close.FREQ_TEXT)
        self.assertTrue(cmds[0]["args"]["text"].startswith("ALL STATIONS - THIS POSITION IS NOW CLOSING"))
        st = c.status("NAT_FSS")
        self.assertEqual((st["state"], st["total"], st["sent"], st["failed"]), ("done", 2, 2, []))

    def test_only_that_position_gets_the_typing_command(self):
        c, q, clock, calls = make()
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 11
        c.tick()
        self.assertEqual(q.pending_for("CZQO_CTR"), [])

    def test_postpone_moves_it_five_minutes(self):
        c, q, clock, calls = make()
        c.begin("NAT_FSS", "tok", "x")
        self.assertTrue(c.postpone("NAT_FSS"))
        clock.t += 11
        c.tick()
        self.assertEqual(calls, [])
        clock.t += 300
        c.tick()
        self.assertTrue(calls)

    def test_cancel_stops_it(self):
        c, q, clock, calls = make()
        c.begin("NAT_FSS", "tok", "x")
        self.assertTrue(c.cancel("NAT_FSS"))
        clock.t += 20
        c.tick()
        self.assertEqual((calls, q.pending_for("NAT_FSS")), ([], []))
        self.assertEqual(c.status("NAT_FSS")["state"], "cancelled")

    def test_pressing_again_while_counting_does_not_restart(self):
        c, q, clock, calls = make()
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 6
        s = c.begin("NAT_FSS", "tok", "x")
        self.assertLess(s["startingInSeconds"], 5)

    def test_one_failure_does_not_stop_the_rest(self):
        c, q, clock, calls = make(fail=("AAL2",))
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 11
        c.tick()
        st = c.status("NAT_FSS")
        self.assertEqual((st["sent"], st["failed"]), (1, ["AAL2"]))
        self.assertEqual(len(q.pending_for("NAT_FSS")), 1)             # the frequency text still goes out

    def test_without_cpdlc_the_frequency_text_still_goes(self):
        c, q, clock, calls = make(station=False)
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 11
        c.tick()
        self.assertEqual(calls, [])
        self.assertEqual(len(q.pending_for("NAT_FSS")), 1)

    def test_idle_when_nothing_started(self):
        c, q, clock, calls = make()
        self.assertEqual(c.status("NAT_FSS"), {"state": "idle"})
        self.assertFalse(c.postpone("NAT_FSS"))

class OrderTests(unittest.TestCase):
    def test_euroscope_message_is_queued_before_the_cpdlc_messages(self):
        c, q, clock, calls = make()
        order = []
        orig = q.add
        q.add = lambda *a, **k: (order.append("closemsg"), orig(*a, **k))[1]
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 11
        c.tick()
        self.assertEqual(order, ["closemsg"])
        self.assertEqual(len(calls), 4)                                # the CPDLC messages still follow

    def test_euroscope_message_is_queued_even_when_the_cpdlc_step_breaks(self):
        c, q, clock, calls = make()
        class Boom(FakeStation):
            def send(self, *a, **k): raise KeyError("unexpected")
        st = Boom(calls)
        c.get_station = lambda tok: st
        c.begin("NAT_FSS", "tok", "x")
        clock.t += 11
        c.tick()
        self.assertEqual([x["type"] for x in q.pending_for("NAT_FSS")], ["closemsg"])



if __name__ == "__main__":
    unittest.main()
