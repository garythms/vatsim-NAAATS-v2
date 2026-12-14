import json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "deploy"))
import autoupdate as au


class AutoUpdateTests(unittest.TestCase):
    def test_wanted(self):
        self.assertFalse(au.wanted("1:a:9", {"deployed": "1:a:9"}))                  # already running
        self.assertTrue(au.wanted("2:b:9", {"deployed": "1:a:9"}))                   # a newer build
        self.assertFalse(au.wanted("2:b:9", {"deployed": "1:a:9", "failed": "2:b:9"}))   # that one failed: wait for another
        self.assertFalse(au.wanted(None, {}))

    def test_fetch_release_reads_the_package_signature(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "r.json")
        json.dump({"assets": [{"name": "other.zip", "id": 1}, {"name": "vnaaats-server.tar.gz", "id": 7, "updated_at": "2026-12-13T23:00:00Z", "size": 123, "browser_download_url": "https://x/y.tar.gz"}]}, open(f, "w"))
        self.assertEqual(au.fetch_release("file://" + f), ("7:2026-12-13T23:00:00Z:123", "https://x/y.tar.gz"))
        json.dump({"assets": []}, open(f, "w"))
        self.assertEqual(au.fetch_release("file://" + f), (None, None))

    def test_healthy(self):
        self.assertTrue(au.healthy(wait=1, opener=lambda u: b"ok", sleep=lambda s: None))
        def down(u): raise OSError("refused")
        self.assertFalse(au.healthy(wait=0, opener=down, sleep=lambda s: None))

    def test_snapshot_and_restore_put_the_old_files_back_and_skip_videos(self):
        root = tempfile.mkdtemp()
        app = os.path.join(root, "vnaaats")
        os.makedirs(os.path.join(app, "web"))
        open(os.path.join(app, "server.py"), "w").write("old")
        open(os.path.join(app, "web", "intro.mp4"), "w").write("video")
        with mock.patch.object(au, "APP", app), mock.patch.object(au, "ROLLBACK", os.path.join(root, "rb")), mock.patch.object(au.subprocess, "run") as run:
            snap = au.snapshot()
            open(os.path.join(app, "server.py"), "w").write("broken new version")
            au.restore(snap)
            self.assertEqual(open(os.path.join(app, "server.py")).read(), "old")
            self.assertTrue(os.path.exists(os.path.join(app, "web", "intro.mp4")))      # videos are never touched
            self.assertTrue(any("restart" in c.args[0] for c in run.call_args_list))

    def test_a_failed_deploy_puts_the_old_version_back_and_is_not_repeated(self):
        st = {"deployed": "1:a:1"}
        with mock.patch.object(au, "fetch_release", return_value=("2:b:1", "https://x/p.tar.gz")), \
             mock.patch.object(au, "deploy", return_value=False), mock.patch.object(au, "load_state", return_value=st), \
             mock.patch.object(au, "save_state") as save, mock.patch.object(au, "STATE_DIR", tempfile.mkdtemp()), \
             mock.patch.object(au, "env_value", return_value=""):
            au.main()
            self.assertEqual(save.call_args[0][0]["failed"], "2:b:1")
            self.assertEqual(save.call_args[0][0]["deployed"], "1:a:1")

    def test_first_run_only_notes_the_current_release(self):
        with mock.patch.object(au, "fetch_release", return_value=("1:a:1", "u")), mock.patch.object(au, "load_state", return_value={}), \
             mock.patch.object(au, "save_state") as save, mock.patch.object(au, "deploy") as dep, mock.patch.object(au, "STATE_DIR", tempfile.mkdtemp()), \
             mock.patch.object(au, "env_value", return_value=""):
            au.main()
            dep.assert_not_called()
            self.assertEqual(save.call_args[0][0]["deployed"], "1:a:1")

    def test_an_exception_while_deploying_is_logged_and_marks_the_build_failed(self):
        st = {"deployed": "1:a:1"}
        logf = os.path.join(tempfile.mkdtemp(), "l.log")
        with mock.patch.object(au, "fetch_release", return_value=("2:b:1", "u")), mock.patch.object(au, "deploy", side_effect=OSError("No space left on device")), \
             mock.patch.object(au, "load_state", return_value=st), mock.patch.object(au, "save_state") as save, \
             mock.patch.object(au, "STATE_DIR", tempfile.mkdtemp()), mock.patch.object(au, "LOG", logf), \
             mock.patch.object(au, "env_value", return_value=""):
            au.main()
            self.assertEqual(save.call_args[0][0]["failed"], "2:b:1")
            self.assertIn("No space left", open(logf).read())

    def test_too_little_disk_space_stops_the_update_with_a_clear_message(self):
        root = tempfile.mkdtemp()
        with mock.patch.object(au, "STATE_DIR", root), mock.patch.object(au.shutil, "disk_usage", return_value=mock.Mock(free=300_000_000)), \
             mock.patch.object(au.urllib.request, "urlopen") as op:
            with self.assertRaises(RuntimeError) as cm:
                au.deploy("1:a:1", "https://x/p.tar.gz")
            self.assertIn("not enough free disk space", str(cm.exception))
            op.assert_not_called()                                                  # nothing is downloaded

    def test_switched_off(self):
        with mock.patch.object(au, "env_value", return_value="off"), mock.patch.object(au, "fetch_release") as f:
            au.main()
            f.assert_not_called()


if __name__ == "__main__":
    unittest.main()
