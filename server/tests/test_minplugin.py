import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("VNAAATS_API_KEY", "test")
import vnaaats_server as srv


class MinPluginTests(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("VNAAATS_MIN_PLUGIN", None)

    def test_default_is_none(self):
        os.environ.pop("VNAAATS_MIN_PLUGIN", None)
        self.assertEqual(srv.min_plugin_version(), "none")

    def test_version_is_returned(self):
        os.environ["VNAAATS_MIN_PLUGIN"] = " 2.9.4 "
        self.assertEqual(srv.min_plugin_version(), "2.9.4")

    def test_junk_is_none(self):
        os.environ["VNAAATS_MIN_PLUGIN"] = "<html>"
        self.assertEqual(srv.min_plugin_version(), "none")


if __name__ == "__main__":
    unittest.main()
