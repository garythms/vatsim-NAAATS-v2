"""The display opens in FDD for Windows only: a plain browser cannot sign in, the app can, and a tablet opened from the app's QR code still works."""
import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import vnaaats_server as s


class AppOnlyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cache = s.TrackCache(s.load_fixes())
        store = s.FlightStore(os.path.join(tmp, "c.db"))
        cls.auth = s.Auth({"VNAAATS_FDD_PASSWORD": "studentpw", "VNAAATS_PUBLIC_URL": "https://vnaaats.com"})
        cls.srv = s.ThreadingHTTPServer(("127.0.0.1", 0), s.make_handler(cache, store, "k" * 20, None, None, None, cls.auth, None, None, None, None))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.saved = os.environ.get("VNAAATS_APP_ONLY")
        os.environ["VNAAATS_APP_ONLY"] = "on"
        self.auth.failures.clear()

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("VNAAATS_APP_ONLY", None)
        else:
            os.environ["VNAAATS_APP_ONLY"] = self.saved

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        raw = r.read()
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = raw.decode()
        out = (r.status, data, r.getheader("Location") or "", (r.getheader("Set-Cookie") or "").split(";")[0])
        c.close()
        return out

    def test_a_plain_browser_cannot_sign_in(self):
        for path in ("/auth/password", "/auth/key-login", "/auth/connect-login"):
            code, d, _, _ = self.call("POST", path, {"name": "A", "password": "studentpw", "key": "x"})
            self.assertEqual((code, d.get("appOnly")), (403, True), path)
        self.assertEqual(self.call("GET", "/auth/status")[0], 200)                         # the page can still load and say so

    def test_the_app_can_sign_in_and_a_tablet_follows_its_qr_code(self):
        app = {"X-Vnaaats-App": "1"}
        code, d, _, ck = self.call("POST", "/auth/password", {"name": "Alex", "password": "studentpw"}, app)
        self.assertEqual(code, 200)
        self.assertTrue(ck)
        code, d, _, _ = self.call("POST", "/auth/tablet-link", {}, dict(app, Cookie=ck))
        self.assertEqual(code, 200)
        link = d["url"].split("vnaaats.com")[1]
        code, _, where, tablet_ck = self.call("GET", link)                                   # the tablet is a plain browser: no header, no sign-in
        self.assertEqual((code, where), (302, "/fdd"))
        self.assertTrue(tablet_ck)
        self.assertTrue(self.call("GET", "/auth/status", None, {"Cookie": tablet_ck})[1]["loggedIn"])
        self.assertEqual(self.call("GET", link)[0], 410)                                     # the code works once

    def test_it_can_be_switched_off(self):
        os.environ["VNAAATS_APP_ONLY"] = "off"
        self.assertEqual(self.call("POST", "/auth/password", {"name": "Alex", "password": "studentpw"})[0], 200)


if __name__ == "__main__":
    unittest.main()
