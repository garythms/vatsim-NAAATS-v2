import json, os, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import coach as c
import members as mb
import vnaaats_server as s

PASS = "instructor-pass-1"
SECRET = "i" * 30
SHARED = "k" * 20


def meta():
    return {"type": 4, "timestamp": 1, "data": {"width": 1920, "height": 1080}}


def snap(n=0):
    return {"type": 2, "timestamp": 2 + n, "data": {"node": {"id": n}}}


def inc(n):
    return {"type": 3, "timestamp": 10 + n, "data": {"source": 1, "x": n}}


class HubTests(unittest.TestCase):
    def setUp(self):
        os.environ["VNAAATS_INSTRUCTOR_PASSWORD"] = PASS
        self.t = [1000.0]
        self.h = c.CoachHub(now=lambda: self.t[0])

    def tearDown(self):
        os.environ.pop("VNAAATS_INSTRUCTOR_PASSWORD", None)

    def session(self):
        d = self.h.start("Gary")
        j, why = self.h.join(d["code"], "1400001", "Student One", "NAT_FSS")
        self.assertEqual(why, "")
        return d, j

    def test_password_and_tokens(self):
        self.assertTrue(c.password_ok(PASS))
        self.assertFalse(c.password_ok("wrong-password-1"))
        self.assertFalse(c.password_ok(""))
        tok, _ = self.h.sign_in("Gary")
        self.assertEqual(self.h.who(tok), "Gary")
        self.assertIsNone(self.h.who("not-a-token"))
        self.t[0] += c.TOKEN_HOURS * 3600 + 1
        self.assertIsNone(self.h.who(tok))                          # signed out after TOKEN_HOURS
        tok, _ = self.h.sign_in("Gary")
        os.environ["VNAAATS_INSTRUCTOR_PASSWORD"] = "short"           # too short = feature off, and every token stops working
        self.assertIsNone(self.h.who(tok))

    def test_join_rules(self):
        d = self.h.start("Gary")
        self.assertEqual(len(d["code"]), 6)
        self.assertIsNone(self.h.join("ZZZZZZ", "1400001", "S", "P")[0])
        j, _ = self.h.join(" " + d["code"].lower()[:3] + "-" + d["code"].lower()[3:], "1400001", "S", "P")      # typed in lower case with a dash or space
        self.assertIsNotNone(j)
        self.assertIsNone(self.h.join(d["code"], "1400002", "Other", "P")[0])           # a second student cannot take the seat
        self.assertIsNotNone(self.h.join(d["code"], "1400001", "S", "P")[0])            # the same student can come back
        self.t[0] += c.COACH_HOURS * 3600 + 1
        self.assertIsNone(self.h.join(d["code"], "1400001", "S", "P")[0])               # codes die with the session

    def test_stream_keeps_latest_snapshot_only(self):
        d, _ = self.session()
        sid = d["id"]
        out, _ = self.h.push(sid, "1400001", [meta(), snap(0), inc(1), inc(2)])
        self.assertFalse(out["snapshot"])
        w = self.h.watch(sid, 0, 0)
        self.assertEqual([e["type"] for e in w["events"]], [4, 2, 3, 3])
        self.assertEqual(w["next"], 4)
        self.h.push(sid, "1400001", [inc(3), meta(), snap(1), inc(4)])                   # a periodic checkout: older events can go
        w = self.h.watch(sid, 4, 0)                                                      # a watcher that is up to date just gets what is new
        self.assertTrue(w["reset"] or [e["type"] for e in w["events"]] == [3, 4, 2, 3])
        w = self.h.watch(sid, 0, 0)                                                      # a late watcher starts at the newest meta + snapshot
        self.assertTrue(w["reset"])
        self.assertEqual([e["type"] for e in w["events"]], [4, 2, 3])
        self.assertEqual(w["events"][1]["data"]["node"]["id"], 1)

    def test_only_the_student_can_push(self):
        d, _ = self.session()
        self.assertIsNone(self.h.push(d["id"], "9999999", [meta(), snap()])[0])
        self.assertIsNone(self.h.push("nope", "1400001", [meta(), snap()])[0])
        self.assertIsNone(self.h.push(d["id"], "1400001", "not a list")[0])

    def test_buffer_cap_asks_for_a_fresh_snapshot(self):
        d, _ = self.session()
        big = {"type": 3, "timestamp": 5, "data": {"pad": "x" * 2_000_000}}
        self.h.push(d["id"], "1400001", [meta(), snap()])
        want = False
        for _ in range(10):
            out, _ = self.h.push(d["id"], "1400001", [big])
            want = want or out["snapshot"]
        self.assertTrue(want)
        out, _ = self.h.push(d["id"], "1400001", [meta(), snap(5)])                      # it sent one: back to normal and small
        self.assertFalse(out["snapshot"])
        self.assertLess(self.h.sessions[d["id"]].buf_bytes, 10000)

    def test_instructor_commands(self):
        d, _ = self.session()
        sid = d["id"]
        self.assertTrue(self.h.send(sid, {"t": "ptr", "x": 0.2, "y": 0.3}))
        self.assertTrue(self.h.send(sid, {"t": "ptr", "x": 0.4, "y": 0.5}))              # replaces the previous pointer
        self.assertTrue(self.h.send(sid, {"t": "ping", "x": 0.5, "y": 0.5}))
        self.assertTrue(self.h.send(sid, {"t": "note", "text": "  look   at\n the track list "}))
        for bad in ({"t": "ptr", "x": 2, "y": 0}, {"t": "ptr"}, {"t": "click", "x": 0.1, "y": 0.1}, {"t": "note", "text": "  "}, {"t": "type", "text": "x"}, "ptr", None):
            self.assertFalse(self.h.send(sid, bad))
        got = self.h.poll_cmds(sid, "1400001", 0, 0)
        self.assertEqual([x["t"] for x in got["cmds"]], ["ptr", "ping", "note"])
        self.assertEqual(got["cmds"][0]["x"], 0.4)
        self.assertEqual(got["cmds"][2]["text"], "look at the track list")
        self.assertEqual(self.h.poll_cmds(sid, "1400001", got["next"], 0)["cmds"], [])
        self.assertIsNone(self.h.poll_cmds(sid, "9999999", 0, 0))                          # only the student in it can read
        self.assertTrue(self.h.send(sid, {"t": "note", "text": "x" * 1000}))
        self.assertEqual(len(self.h.poll_cmds(sid, "1400001", got["next"], 0)["cmds"][0]["text"]), c.NOTE_MAX)

    def test_student_is_told_when_the_instructor_arrives_and_leaves(self):
        d, _ = self.session()
        sid = d["id"]
        self.assertFalse(self.h.poll_cmds(sid, "1400001", 0, 0)["watching"])
        self.h.watch(sid, 0, 0)                                                          # the instructor's page opens
        self.assertTrue(self.h.poll_cmds(sid, "1400001", 0, 0)["watching"])
        t0 = time.time()
        self.assertTrue(self.h.poll_cmds(sid, "1400001", 0, 5, was_watching=False)["watching"])   # the student thought not: answered at once
        self.assertLess(time.time() - t0, 1.0)
        self.t[0] += c.ONLINE_SECONDS + 1                                                # the page closes
        self.assertFalse(self.h.poll_cmds(sid, "1400001", 0, 0, was_watching=True)["watching"])

    def test_instructor_is_told_when_the_student_arrives_and_leaves(self):
        d = self.h.start("Gary")
        sid = d["id"]
        key0 = self.h.watch(sid, 0, 0)["key"]
        self.assertEqual(key0, ":0")
        self.h.join(d["code"], "1400001", "S", "P")
        t0 = time.time()
        w = self.h.watch(sid, 0, 5, known=key0)                                          # answered at once, not after the 5 s wait
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(w["key"], "1400001:1")
        self.h.leave(sid, "1400001")
        self.assertEqual(self.h.watch(sid, w["next"], 5, known=w["key"])["key"], ":0")

    def test_end_and_leave(self):
        d, _ = self.session()
        sid = d["id"]
        self.h.push(sid, "1400001", [meta(), snap()])
        self.assertTrue(self.h.leave(sid, "1400001"))
        self.assertFalse(self.h.listing()[0]["studentOnline"])
        self.assertIsNone(self.h.listing()[0]["student"])
        self.assertFalse(self.h.leave(sid, "1400001"))
        self.assertIsNotNone(self.h.join(d["code"], "1400003", "Next", "P")[0])           # the seat is free again
        self.assertTrue(self.h.end(sid, "instructor"))
        self.assertEqual(self.h.poll_cmds(sid, "1400003", 0, 0)["ended"], "instructor")
        self.assertFalse(self.h.send(sid, {"t": "clear"}))
        self.assertEqual(self.h.listing(), [])

    def test_waiting_wakes_on_new_data(self):
        h = c.CoachHub()
        d = h.start("Gary")
        h.join(d["code"], "1400001", "S", "P")
        got = []
        th = threading.Thread(target=lambda: got.append(h.watch(d["id"], 0, 5)))
        th.start()
        time.sleep(0.2)
        h.push(d["id"], "1400001", [meta(), snap()])
        th.join(3)
        self.assertFalse(th.is_alive())
        self.assertEqual(len(got[0]["events"]), 2)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["VNAAATS_INSTRUCTOR_PASSWORD"] = PASS
        c.hub = c.CoachHub()
        store = s.FlightStore(os.path.join(tempfile.mkdtemp(), "t.db"))
        cls.members = mb.MemberKeys(store)
        cls.auth = s.Auth({"VNAAATS_FDD_PASSWORD": "pw"})
        cls.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(s.TrackCache(s.load_fixes()), store, SHARED, None, None, None, cls.auth, None, None, None, cls.members, SECRET))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        os.environ.pop("VNAAATS_INSTRUCTOR_PASSWORD", None)

    def student_cookie(self, cid="1400001"):
        tok = self.auth.create_session(cid, "Student " + cid, "password")
        self.auth.set_position(tok, "NAT_FSS")
        return s.SESSION_COOKIE + "=" + tok

    def call(self, method, path, body=None, token="", cookie=""):
        h = {"Content-Type": "application/json"}
        if token:
            h["X-Coach-Token"] = token
        if cookie:
            h["Cookie"] = cookie
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_full_flow(self):
        self.assertEqual(self.call("GET", "/coach/status")[1], {"enabled": True})
        self.assertEqual(self.call("POST", "/coach/login", {"passphrase": "wrong-wrong-wrong", "name": "G"})[0], 401)
        self.assertEqual(self.call("POST", "/coach/login", {"passphrase": PASS, "name": ""})[0], 400)
        code, out = self.call("POST", "/coach/login", {"passphrase": PASS, "name": "Gary"})
        self.assertEqual(code, 200)
        tok = out["token"]
        for path in ("/coach/list", "/coach/watch?id=x"):                                  # instructor only
            self.assertEqual(self.call("GET", path)[0], 401)
            self.assertEqual(self.call("GET", path, token="wrong")[0], 401)
        self.assertEqual(self.call("POST", "/coach/start", {})[0], 401)
        code, sess = self.call("POST", "/coach/start", {}, token=tok)
        self.assertEqual(code, 200)
        cookie = self.student_cookie()
        self.assertEqual(self.call("POST", "/coach/join", {"code": sess["code"]})[0], 401)  # the student must be signed in
        self.assertEqual(self.call("POST", "/coach/join", {"code": "NOPE12"}, cookie=cookie)[0], 404)
        code, j = self.call("POST", "/coach/join", {"code": sess["code"]}, cookie=cookie)
        self.assertEqual((code, j["instructor"]), (200, "Gary"))
        sid = j["id"]
        self.assertEqual(self.call("POST", "/coach/push", {"id": sid, "events": [meta(), snap(), inc(1)]}, cookie=cookie)[0], 200)
        self.assertEqual(self.call("POST", "/coach/push", {"id": sid, "events": [meta()]}, cookie=self.student_cookie("1400002"))[0], 403)   # not their session
        code, w = self.call("GET", "/coach/watch?id=%s&since=0" % sid, token=tok)
        self.assertEqual((code, len(w["events"]), w["student"]["cid"]), (200, 3, "1400001"))
        self.assertEqual(self.call("POST", "/coach/send", {"id": sid, "cmd": {"t": "ping", "x": 0.5, "y": 0.5}}, token=tok)[1], {"ok": True})
        code, cm = self.call("GET", "/coach/cmds?id=%s&since=0" % sid, cookie=cookie)
        self.assertEqual((code, cm["cmds"][0]["t"], cm["watching"]), (200, "ping", True))
        self.assertEqual(self.call("GET", "/coach/cmds?id=%s&since=0" % sid, cookie=self.student_cookie("1400002"))[0], 404)
        self.assertEqual(self.call("POST", "/coach/end", {"id": sid}, cookie=cookie)[0], 401)             # a student cannot end the instructor's session
        self.assertEqual(self.call("POST", "/coach/end", {"id": sid}, token=tok)[1], {"ok": True})
        self.assertEqual(self.call("GET", "/coach/cmds?id=%s&since=0" % sid, cookie=cookie)[1]["ended"], "instructor")

    def test_large_upload_and_off_switch(self):
        cookie = self.student_cookie("1400009")
        code, out = self.call("POST", "/coach/login", {"passphrase": PASS, "name": "Gary"})
        tok = out["token"]
        sess = self.call("POST", "/coach/start", {}, token=tok)[1]
        sid = self.call("POST", "/coach/join", {"code": sess["code"]}, cookie=cookie)[1]["id"]
        big = {"type": 3, "timestamp": 5, "data": {"pad": "x" * 500_000}}
        self.assertEqual(self.call("POST", "/coach/push", {"id": sid, "events": [meta(), snap(), big]}, cookie=cookie)[0], 200)   # far over the normal 20 kB limit
        self.assertEqual(self.call("POST", "/auth/position", {"position": "X" * 30000}, cookie=cookie)[0], 413)                    # other endpoints keep it
        os.environ.pop("VNAAATS_INSTRUCTOR_PASSWORD")
        try:
            self.assertEqual(self.call("GET", "/coach/status")[1], {"enabled": False})
            self.assertEqual(self.call("POST", "/coach/login", {"passphrase": PASS, "name": "Gary"})[0], 404)
            self.assertEqual(self.call("GET", "/coach/list", token=tok)[0], 404)
        finally:
            os.environ["VNAAATS_INSTRUCTOR_PASSWORD"] = PASS


if __name__ == "__main__":
    unittest.main()
