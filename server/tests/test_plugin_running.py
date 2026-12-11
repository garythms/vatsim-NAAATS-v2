import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import vnaaats_server as s


class PluginRunning(unittest.TestCase):
    def test_old_version_is_flagged(self):
        r = s.plugin_running_report({"v": "2.8.0", "last": 990}, "2.9.12", 1000)
        self.assertEqual((r["seen"], r["version"], r["outdated"], r["ageSeconds"]), (True, "2.8.0", True, 10))

    def test_current_and_newer_are_fine(self):
        for v in ("2.9.12", "2.10.0", "3.0"):
            self.assertFalse(s.plugin_running_report({"v": v, "last": 995}, "2.9.12", 1000)["outdated"], v)

    def test_nothing_seen_or_stale_is_not_called_outdated(self):
        self.assertEqual(s.plugin_running_report(None, "2.9.12", 1000)["seen"], False)
        r = s.plugin_running_report({"v": "2.8.0", "last": 100}, "2.9.12", 1000)          # reported long ago
        self.assertEqual((r["seen"], r["outdated"], r["version"]), (False, False, ""))

    def test_no_requirement_never_outdated(self):
        self.assertFalse(s.plugin_running_report({"v": "1.0", "last": 999}, "none", 1000)["outdated"])


if __name__ == "__main__":
    unittest.main()
