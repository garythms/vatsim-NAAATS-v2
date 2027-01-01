import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pilotchat as pc
import commands as cm
import vnaaats_server as s


class PilotChatTests(unittest.TestCase):
    def setUp(self):
        self.store = s.FlightStore(os.path.join(tempfile.mkdtemp(), "c.db"))
        self.t = [1000000.0]
        self.c = pc.PilotChat(self.store, now=lambda: self.t[0])

    def test_incoming_is_unread_until_seen(self):
        self.assertGreater(self.c.add_in("BAW123", "Request FL370 please"), 0)
        st = self.c.status()
        self.assertEqual(st["unread"], {"BAW123": 1})
        self.assertEqual(st["total"], 1)
        self.assertEqual(self.c.mark_seen("baw123"), 1)
        self.assertEqual(self.c.status()["total"], 0)
        self.assertTrue(self.c.messages("BAW123")[0]["seen"])

    def test_history_has_both_directions_in_order(self):
        self.c.add_out("BAW123", "Please contact me on 131.900", by="CZQO_FSS (Gary)")
        self.t[0] += 5
        self.c.add_in("BAW123", "Roger, calling now")
        m = self.c.messages("BAW123")
        self.assertEqual([x["dir"] for x in m], ["OUT", "IN"])
        self.assertEqual(m[0]["by"], "CZQO_FSS (Gary)")
        self.assertEqual(self.c.messages("BAW123", after=m[0]["id"])[0]["dir"], "IN")
        self.assertEqual(self.c.status()["unread"], {"BAW123": 1})      # our own message is never unread

    def test_one_pilot_does_not_show_in_another(self):
        self.c.add_in("BAW123", "hello")
        self.assertEqual(self.c.messages("DLH456"), [])

    def test_bad_input_is_rejected(self):
        self.assertEqual(self.c.add_in("SERVER", "CLIENT IDENT"), 0)
        self.assertEqual(self.c.add_in("BAW 123!", "x"), 0)
        self.assertEqual(self.c.add_in("BAW123", "   "), 0)
        self.assertEqual(self.c.add_in("BAW123", "\x00\x07"), 0)
        self.assertEqual(self.c.add_out("", "x"), 0)

    def test_text_is_cleaned_and_cut(self):
        self.c.add_in("BAW123", "a\x00b\x07   c\n\nd" + "x" * 1000)
        t = self.c.messages("BAW123")[0]["text"]
        self.assertTrue(t.startswith("ab c d"))
        self.assertEqual(len(t), pc.MAX_TEXT)

    def test_the_same_text_heard_twice_is_stored_once(self):
        self.assertGreater(self.c.add_in("BAW123", "Request FL370", "RADIO", "CZQO_FSS"), 0)
        self.assertEqual(self.c.add_in("BAW123", "Request FL370", "RADIO", "CZQO_FSS"), 0)       # second plugin, same second
        self.t[0] += 30
        self.assertGreater(self.c.add_in("BAW123", "Request FL370", "RADIO"), 0)                    # the pilot really said it again
        self.assertEqual(len(self.c.messages("BAW123")), 2)

    def test_old_history_is_dropped(self):
        self.c.add_in("BAW123", "old")
        self.t[0] += pc.KEEP_SECONDS + 10
        self.c.add_in("DLH456", "new")
        self.assertEqual(self.c.messages("BAW123"), [])
        self.assertEqual(len(self.c.messages("DLH456")), 1)

    def test_plugin_clock_far_from_ours_is_ignored(self):
        self.c.add_in("BAW123", "x", ts=self.t[0] - 99999)
        self.assertEqual(self.c.messages("BAW123")[0]["ts"], self.t[0])

    def test_frequency_view_has_broadcasts_and_every_pilots_frequency_text(self):
        self.c.add_in("BAW123", "Request FL370", "RADIO")
        self.c.add_in("DLH456", "private hello", "PM")
        self.c.add_out("FREQ", "All stations, radio check", by="CZQO_FSS", kind="RADIO")
        f = self.c.messages("FREQ")
        self.assertEqual([(m["callsign"], m["dir"]) for m in f], [("BAW123", "IN"), ("FREQ", "OUT")])
        self.assertEqual(len(self.c.messages("DLH456")), 1)
        cs, args = cm.clean_command({"type": "chatmsg", "callsign": "freq", "text": "Radio check"})[1:3]
        self.assertEqual((cs, args["via"], args["text"], args["chat"]), ("FREQ", "radio", "", "Radio check"))

    def test_chatmsg_command(self):
        typ, cs, args, err = cm.clean_command({"type": "chatmsg", "callsign": "baw123", "text": "  Standby,   one moment "})
        self.assertIsNone(err)
        self.assertEqual((typ, cs), ("chatmsg", "BAW123"))
        self.assertEqual(args["text"], ".msg BAW123 Standby, one moment")
        self.assertEqual(args["chat"], "Standby, one moment")
        self.assertEqual(args["via"], "pm")
        self.assertEqual(cm.clean_command({"type": "chatmsg", "callsign": "BAW123", "text": "Standby", "via": "RADIO"})[2]["via"], "radio")
        self.assertEqual(cm.clean_command({"type": "chatmsg", "callsign": "BAW123", "text": "Standby", "via": "x"})[2]["via"], "pm")
        for bad in ("", "   ", "x" * 401, "bad\x00text"):
            self.assertIsNotNone(cm.clean_command({"type": "chatmsg", "callsign": "BAW123", "text": bad})[3])


if __name__ == "__main__":
    unittest.main()
