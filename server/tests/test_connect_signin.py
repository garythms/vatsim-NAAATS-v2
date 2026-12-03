"""Sign in with VATSIM (Connect): proves who someone is on the key page, and opens the display for a key holder once they are on a position.
VATSIM itself is faked: no test reaches the real network."""
import http.client, json, os, sys, tempfile, threading, time, unittest, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import members as mm
os.environ.setdefault("VNAAATS_HISTORY_URL", "off")       # never ask the real VATSIM history in a test
os.environ.setdefault("VNAAATS_APP_ONLY", "off")      # these tests sign in as a plain client; test_app_only.py covers the app-only rule
import vnaaats_server as s

KEY = "k" * 20
ENV = {"VNAAATS_CONNECT_CLIENT_ID": "2071", "VNAAATS_CONNECT_CLIENT_SECRET": "sekret", "VNAAATS_PUBLIC_URL": "https://vnaaats.com",
       "VNAAATS_POSITIONS": "CZQO_CTR,EGGX_CTR,NAT_FSS"}


class ConnectSignInTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real_http = s._http_json
        cls.who = {"cid": "1700100", "rating": 5}                     # what the fake VATSIM says about whoever just signed in (C1)

        def fake(url, form=None, bearer=None):
            if url.endswith("/oauth/token"):
                return {"access_token": "tok"}
            return {"data": {"cid": cls.who["cid"], "personal": {"name_full": "Test " + cls.who["cid"]}, "vatsim": {"rating": {"id": cls.who["rating"]}}}}
        s._http_json = fake
        tmp = tempfile.mkdtemp()
        cache = s.TrackCache(s.load_fixes())
        store = s.FlightStore(os.path.join(tmp, "c.db"))
        cls.members = mm.MemberKeys(store)
        cls.net = s.NetworkTraffic(cache)
        cls.net.slurper_url = "off"
        cls.feed = {"pilots": [], "controllers": []}
        cls.net.refresh(fetch=lambda: cls.feed)
        roster_rows = [{"cid": 1800000 + i, "certification": "certified", "active": 1} for i in range(6)] + [
            {"cid": 1800100, "certification": "training", "active": 1}, {"cid": 1800200, "certification": "not_certified", "active": 0}]
        cls.roster = mm.RosterWatch(cls.members, "x", fetch=lambda: roster_rows)
        cls.auth = s.Auth(ENV)
        cls.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(cache, store, KEY, None, cls.net, None, cls.auth, None, None, None, cls.members, "", cls.roster))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_port
        off = s.Auth({})                                               # a server with VATSIM sign-in not set up
        cls.srv_off = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(cache, store, KEY, None, cls.net, None, off, None, None, None, cls.members, "", cls.roster))
        threading.Thread(target=cls.srv_off.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        s._http_json = cls.real_http
        cls.srv.shutdown()
        cls.srv_off.shutdown()

    def setUp(self):
        self.auth.failures.clear()
        s.TEMP_KEY_ISSUED.clear()
        self.setfeed()

    def setfeed(self, controllers=()):
        self.__class__.feed = {"pilots": [{"cid": 9999999, "callsign": "FILL1"}], "controllers": list(controllers)}
        self.net.refresh(fetch=lambda: self.feed)

    def call(self, method, path, body=None, cookie="", port=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port)
        h = {"Content-Type": "application/json"}
        if cookie:
            h["Cookie"] = cookie
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        raw = r.read()
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = raw.decode()
        out = (r.status, data, r.getheader("Location") or "", r.getheader("Set-Cookie") or "")
        c.close()
        return out

    def state_of(self, url):
        return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]

    def sign_in_as(self, cid, state, rating=5):
        self.__class__.who = {"cid": cid, "rating": rating}
        return self.call("GET", "/auth/callback?code=c&state=" + urllib.parse.quote(state))

    # ---- the key page ----
    def test_key_page_proves_the_cid_so_the_person_need_not_be_online(self):
        self.assertEqual(self.call("POST", "/auth/get-key-connect", {"email": "nope", "agree": True})[0], 400)
        self.assertEqual(self.call("POST", "/auth/get-key-connect", {"email": "a@b.co"})[0], 400)         # the confirmation box is required
        code, d, _, _ = self.call("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True})
        self.assertEqual(code, 200)
        self.assertTrue(d["url"].startswith("https://auth.vatsim.net/oauth/authorize?"))
        self.assertIn("redirect_uri=https%3A%2F%2Fvnaaats.com%2Fauth%2Fcallback", d["url"])
        st, _, loc, _ = self.sign_in_as("1700100", self.state_of(d["url"]))                                # not connected anywhere: fine
        self.assertEqual(st, 302)
        self.assertTrue(loc.startswith("/get-key?claim="), loc)
        claim = loc.split("claim=")[1]
        code, k, _, _ = self.call("POST", "/auth/claim-key", {"claim": claim})
        self.assertEqual(code, 200)
        self.assertEqual(self.members.check_key(k["key"])[0], "1700100")                                  # a real key for the CID VATSIM said it was
        self.assertAlmostEqual((k["expires"] - time.time()) / 86400, 90, delta=0.05)
        self.assertEqual(self.call("POST", "/auth/claim-key", {"claim": claim})[0], 404)                  # the key is handed over once
        mine = next(m for m in self.members.listing() if m["cid"] == "1700100")
        self.assertEqual((mine["email"], mine["ip"]), ("a@b.co", "127.0.0.1"))

    def test_only_oceanic_ratings_may_sign_in_and_the_roster_is_not_used(self):
        def attempt(cid, rating):
            _, d, _, _ = self.call("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True})
            return self.sign_in_as(cid, self.state_of(d["url"]), rating)[2]
        for rating in (5, 7, 8, 10, 11, 12):                                                              # C1 C3 I1 I3 SUP ADM
            self.assertTrue(attempt("17002%02d" % rating, rating).startswith("/get-key?claim="), rating)
        for rating in (1, 2, 3, 4):                                                                       # OBS S1 S2 S3
            self.assertEqual(attempt("17003%02d" % rating, rating), "/get-key?connect=notlisted", rating)
        self.assertEqual(attempt("1800100", 2), "/get-key?connect=notlisted")                             # a student on the Gander roster still needs an instructor
        self.assertEqual(attempt("1800001", 1), "/get-key?connect=notlisted")                             # and so does a certified member rated below C1
        self.assertEqual(self.members.info("1700304").get("exists"), False)                               # nothing was issued to the refused
        # the display sign-in applies the same rule
        self.members.issue("1700399", "No Longer", days=90, manual=True)
        _, _, loc, cookie = self.sign_in_as("1700399", self.state_of(self.call("GET", "/auth/login")[2]), 3)
        self.assertEqual((loc, cookie), ("/fdd?connect=notlisted", ""))

    def test_numbers_by_setup_cid_are_for_the_app_and_known_members_only_and_limited(self):
        self.members.issue("1700160", "Num", days=90, manual=True)
        saved = os.environ.get("VNAAATS_APP_ONLY")
        try:
            os.environ["VNAAATS_APP_ONLY"] = "on"
            self.assertEqual(self.call("GET", "/usage/by-cid?cid=1700160")[0], 401)                                  # a plain browser
            code, data, _, _ = self.call("GET", "/usage/by-cid?cid=1700160", headers={"X-Vnaaats-App": "1"})
            self.assertEqual(code, 200)
            self.assertIn("hoursTotal", data)
            self.assertEqual(self.call("GET", "/usage/by-cid?cid=1799999", headers={"X-Vnaaats-App": "1"})[0], 401)  # never had access
            self.assertEqual(self.call("GET", "/usage/by-cid", headers={"X-Vnaaats-App": "1"})[0], 401)
            self.assertEqual(self.call("GET", "/usage/me")[0], 401)                                                    # no sign-in, no numbers
            codes = [self.call("GET", "/usage/by-cid?cid=1700160", headers={"X-Vnaaats-App": "1"})[0] for _ in range(25)]
            self.assertEqual(codes[-1], 401)                                                                           # too many asks from one address
        finally:
            if saved is None:
                os.environ.pop("VNAAATS_APP_ONLY", None)
            else:
                os.environ["VNAAATS_APP_ONLY"] = saved

    def test_typed_in_cid_form_is_closed_once_vatsim_sign_in_is_set_up(self):
        body = {"agree": True, "email": "a@b.co", "cid": "1800100", "name": "Student"}
        self.assertEqual(self.call("POST", "/auth/get-key", body)[0], 410)                                # anyone can read a CID off the roster
        self.assertEqual(self.call("POST", "/auth/get-key", dict(body, cid="1800003"), port=self.srv_off.server_port)[0], 200)  # the form still works where VATSIM sign-in is not set up
        self.assertEqual(self.call("POST", "/auth/get-key", dict(body, cid="1799999"), port=self.srv_off.server_port)[0], 403)

    def test_the_rule_is_a_rating_or_a_live_student_pass(self):
        self.assertTrue(s.qualifies("1", 5))
        self.assertFalse(s.qualifies("1", 3))
        self.assertFalse(s.qualifies("1", -1))                                                            # VATSIM gave no rating: not allowed
        self.members.issue("1700140", "Student", days=2 / 24.0, manual=True)
        self.assertTrue(s.qualifies("1700140", 2, self.members))                                          # an instructor's student access

    def test_a_state_works_once_and_unknown_states_fail(self):
        _, d, _, _ = self.call("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True})
        state = self.state_of(d["url"])
        self.assertEqual(self.sign_in_as("1700101", state)[0], 302)
        self.assertEqual(self.sign_in_as("1700101", state)[0], 400)
        self.assertEqual(self.sign_in_as("1700101", "made-up")[0], 400)
        self.assertEqual(self.call("GET", "/auth/callback?state=x")[0], 400)

    def test_blocked_cid_gets_no_key_and_a_live_key_is_replaced_by_its_owner(self):
        _, d, _, _ = self.call("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True})
        old = self.members.issue("1700102", "Old", days=90, manual=True)["key"]
        st, _, loc, _ = self.sign_in_as("1700102", self.state_of(d["url"]))
        new = self.call("POST", "/auth/claim-key", {"claim": loc.split("claim=")[1]})[1]["key"]
        self.assertNotEqual(old, new)
        self.assertFalse(self.members.check_key(old)[0])                                              # the old key no longer works
        self.assertEqual(self.members.check_key(new)[0], "1700102")
        blocked = os.path.join(tempfile.mkdtemp(), "blocked.txt")                                         # a blocked CID gets nothing, key page or display
        with open(blocked, "w") as f:
            f.write("1700103  # misused a key\n")
        os.environ["VNAAATS_BLOCKED_CIDS"] = blocked
        try:
            _, d, _, _ = self.call("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True})
            st, _, loc, _ = self.sign_in_as("1700103", self.state_of(d["url"]))
            self.assertEqual((st, loc), (302, "/get-key?connect=blocked"))
            st, _, loc, cookie = self.sign_in_as("1700103", self.state_of(self.call("GET", "/auth/login")[2]))
            self.assertEqual((loc, cookie), ("/fdd?connect=blocked", ""))
        finally:
            os.environ.pop("VNAAATS_BLOCKED_CIDS", None)

    # ---- the display ----
    def test_display_sign_in_needs_a_key_then_waits_for_a_live_position(self):
        code, _, loc, _ = self.call("GET", "/auth/login")
        self.assertEqual(code, 302)
        self.assertTrue(loc.startswith("https://auth.vatsim.net/oauth/authorize?"))
        # no key yet: VATSIM sign-in plus the rating / roster check is enough, the key is made for them
        self.assertFalse(self.members.info("1700110").get("exists"))
        st, _, where, cookie = self.sign_in_as("1700110", self.state_of(loc))
        self.assertEqual((st, where), (302, "/fdd?connect=1"))
        self.assertTrue(self.members.info("1700110")["exists"])
        self.assertIn(s.CONNECT_COOKIE + "=", cookie)
        self.assertIn("HttpOnly", cookie)
        ck = cookie.split(";")[0]
        _, status, _, _ = self.call("GET", "/auth/status", cookie=ck)
        self.assertEqual((status["loggedIn"], status["connectPending"]), (False, True))                   # signed in with VATSIM, not on a position yet
        self.assertEqual(self.call("GET", "/auth/status")[1]["connectPending"], False)
        code, d, _, _ = self.call("POST", "/auth/connect-login", {}, cookie=ck)
        self.assertEqual((code, d.get("waiting")), (202, True))                                           # no live position: no display
        self.setfeed(controllers=[{"cid": 1700110, "callsign": "EGGX_OBS", "facility": 0}])
        self.assertEqual(self.call("POST", "/auth/connect-login", {}, cookie=ck)[0], 202)                 # an observer is not a position
        self.setfeed(controllers=[{"cid": 1700110, "callsign": "NAT_FSS", "facility": 6}])
        code, d, _, set_cookie = self.call("POST", "/auth/connect-login", {}, cookie=ck)
        self.assertEqual(code, 200)
        self.assertEqual((d["loggedIn"], d["position"], d["cid"]), (True, "NAT_FSS", "1700110"))         # opened on the position they are controlling, by itself
        self.assertIn(s.SESSION_COOKIE + "=", set_cookie)
        self.assertEqual(self.call("POST", "/auth/connect-login", {})[0], 401)                            # no VATSIM sign-in on this browser

    def test_a_key_withdrawn_on_purpose_is_not_reissued_by_signing_in(self):
        self.members.issue("1700113", "Test", days=90, manual=True)
        self.members.revoke("1700113")
        st, _, where, cookie = self.sign_in_as("1700113", self.state_of(self.call("GET", "/auth/login")[2]))
        self.assertEqual((where, cookie), ("/fdd?connect=blocked", ""))

    def test_a_withdrawn_key_stops_the_vatsim_sign_in(self):
        self.members.issue("1700111", "Test 1700111", days=90, manual=True)
        _, _, _, cookie = self.sign_in_as("1700111", self.state_of(self.call("GET", "/auth/login")[2]))
        ck = cookie.split(";")[0]
        self.setfeed(controllers=[{"cid": 1700111, "callsign": "NAT_FSS", "facility": 6}])
        self.members.revoke("1700111")
        code, d, _, _ = self.call("POST", "/auth/connect-login", {}, cookie=ck)
        self.assertEqual(code, 401)
        self.assertIn("Sign in with VATSIM again", d["error"])
        self.assertEqual(self.call("POST", "/auth/connect-login", {}, cookie=ck)[0], 401)                 # and the pending sign-in is gone

    def test_the_app_gets_the_plugin_key_after_vatsim_sign_in_and_nothing_else_does(self):
        app = {"X-Vnaaats-App": "1"}
        _, _, _, cookie = self.sign_in_as("1700120", self.state_of(self.call("GET", "/auth/login")[2]))
        ck = cookie.split(";")[0]
        os.environ["VNAAATS_APP_ONLY"] = "on"
        try:
            self.assertEqual(self.call("POST", "/auth/plugin-key", {}, cookie=ck)[0], 403)                    # a plain browser is refused
        finally:
            os.environ["VNAAATS_APP_ONLY"] = "off"
        self.assertEqual(self.call("POST", "/auth/plugin-key", {})[0], 401)                                    # no VATSIM sign-in on this browser
        first = self.members.info("1700120")
        code, d, _, _ = self.call("POST", "/auth/plugin-key", {}, cookie=ck)
        self.assertEqual(code, 200)
        self.assertEqual(self.members.check_key(d["key"])[0], "1700120")                                       # the app saves this into vnaaats.cfg
        self.assertAlmostEqual((d["expires"] - time.time()) / 86400, 90, delta=0.05)
        self.assertNotEqual(first["created"], self.members.info("1700120")["created"])                          # a fresh key replaced the earlier one

    def test_expired_access_is_remade_on_the_next_vatsim_sign_in(self):
        self.members.issue("1700121", "Test 1700121", days=90, manual=True)
        self.members.revoke("1700122") if self.members.info("1700122").get("exists") else self.members.issue("1700122", "Gone", days=90, manual=True) and self.members.revoke("1700122")
        n = self.members.expire_all()
        self.assertGreaterEqual(n, 1)
        self.assertTrue(self.members.info("1700121")["expired"])
        self.assertTrue(self.members.info("1700122")["revoked"])                                               # withdrawn on purpose stays withdrawn
        st, _, where, cookie = self.sign_in_as("1700121", self.state_of(self.call("GET", "/auth/login")[2]))
        self.assertEqual((st, where), (302, "/fdd?connect=1"))
        self.assertFalse(self.members.info("1700121")["expired"])                                              # a fresh 90 days, made behind the scenes
        _, _, where, cookie = self.sign_in_as("1700122", self.state_of(self.call("GET", "/auth/login")[2]))
        self.assertEqual((where, cookie), ("/fdd?connect=blocked", ""))

    def test_a_student_pass_lets_a_student_sign_in_and_keeps_its_own_end_time(self):
        s_cid = "1700130"                                                                                      # S1, not on the roster
        _, _, where, _ = self.sign_in_as(s_cid, self.state_of(self.call("GET", "/auth/login")[2]), 2)
        self.assertEqual(where, "/fdd?connect=notlisted")
        self.members.issue(s_cid, "Student", days=2 / 24.0, manual=True)                                       # what the instructor's page does
        _, _, where, cookie = self.sign_in_as(s_cid, self.state_of(self.call("GET", "/auth/login")[2]), 2)
        self.assertEqual(where, "/fdd?connect=1")
        code, d, _, _ = self.call("POST", "/auth/plugin-key", {}, cookie=cookie.split(";")[0])
        self.assertEqual(code, 200)
        self.assertLess(d["expires"] - time.time(), 2 * 3600 + 60)                                             # not a 90-day key
        self.members.expire_all()
        _, _, where, _ = self.sign_in_as(s_cid, self.state_of(self.call("GET", "/auth/login")[2]), 2)
        self.assertEqual(where, "/fdd?connect=notlisted")                                                      # the pass ended with the reset

    def test_the_vatsim_sign_in_survives_a_server_restart_and_cannot_be_forged(self):
        self.members.issue("1700150", "Test", days=90, manual=True)
        _, _, _, cookie = self.sign_in_as("1700150", self.state_of(self.call("GET", "/auth/login")[2]))
        ck = cookie.split(";")[0]
        tok = ck.split("=", 1)[1]
        again = s.Auth(ENV)                                                                                  # a restarted server: nothing in memory
        self.assertEqual(again.get_pending(tok)["cid"], "1700150")
        self.assertIsNone(s.Auth(dict(ENV, VNAAATS_CONNECT_CLIENT_SECRET="changed")).get_pending(tok))         # a new secret ends them all
        body, sig = tok.split(".")
        self.assertIsNone(again.get_pending(body + "." + sig[::-1]))                                         # tampering is refused
        self.assertIsNone(again.get_pending(""))
        self.assertIsNone(again.get_pending("junk"))
        self.members.revoke("1700150")
        code, _, _, clear = self.call("POST", "/auth/connect-login", {}, cookie=ck)
        self.assertEqual(code, 401)
        self.assertIn("Max-Age=0", clear)                                                                    # a lapsed sign-in tells the browser to forget it

    def test_use_a_different_account_forgets_the_vatsim_sign_in(self):
        self.members.issue("1700112", "Test 1700112", days=90, manual=True)
        _, _, _, cookie = self.sign_in_as("1700112", self.state_of(self.call("GET", "/auth/login")[2]))
        ck = cookie.split(";")[0]
        code, _, _, clear = self.call("POST", "/auth/connect-forget", {}, cookie=ck)
        self.assertEqual(code, 200)
        self.assertIn("Max-Age=0", clear)                                                                    # this browser forgets the VATSIM sign-in

    def test_an_allow_list_still_applies(self):
        a = s.Auth(dict(ENV, VNAAATS_ALLOWED_CIDS="1111111"))
        with self.assertRaises(ValueError):
            a.exchange_code("c", lambda url, form=None, bearer=None: {"access_token": "t", "data": {"cid": "1234567", "personal": {}, "vatsim": {"rating": {"id": 12}}}}, rating_gate=False)

    def test_nothing_is_offered_when_vatsim_sign_in_is_not_set_up(self):
        for method, path, body in (("GET", "/auth/login", None), ("POST", "/auth/get-key-connect", {"email": "a@b.co", "agree": True}), ("POST", "/auth/connect-login", {})):
            self.assertEqual(self.call(method, path, body, port=self.srv_off.server_port)[0], 404, path)
        self.assertEqual(self.call("GET", "/auth/callback?code=c&state=x", port=self.srv_off.server_port)[0], 400)
        self.assertEqual(self.call("GET", "/auth/status", port=self.srv_off.server_port)[1]["vatsim"], False)
        self.assertEqual(self.call("GET", "/auth/status")[1]["vatsim"], True)


if __name__ == "__main__":
    unittest.main()
