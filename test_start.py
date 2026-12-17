import http.client
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import start


class LauncherTests(unittest.TestCase):
    def test_searches_local_bin(self):
        self.assertIn(str(Path.home() / ".local/bin"), start.tool_path().split(os.pathsep))

    def test_checks_specific_capabilities(self):
        def output(arguments, **kwargs):
            listing = " V..... libx264rgb " if "-encoders" in arguments else " T.C drawtext "
            return mock.Mock(stdout=listing)
        with mock.patch("start.shutil.which", side_effect=lambda name, **kw: name), \
                mock.patch("start.subprocess.run", side_effect=output):
            with self.assertRaisesRegex(RuntimeError, "libx264"):
                start.check_tools(start.tool_path())

    def test_checks_local_api_schema_without_redirects(self):
        for status, body, ready in [
                (200, b'{"batches":[]}', True), (200, b'{"batches":{}}', False),
                (302, b'{"batches":[]}', False), (200, b'invalid', False)]:
            with self.subTest(status=status, body=body), mock.patch.object(http.client, "HTTPConnection") as connection:
                response = connection.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = body
                self.assertEqual(start.is_ready(9876), ready)
                connection.assert_called_once_with("127.0.0.1", 9876, timeout=1)
                connection.return_value.request.assert_called_once_with("GET", "/api/batches")

    def test_reuses_running_app_before_checking_tools(self):
        with mock.patch.dict(os.environ, {"REELS_LAB_PORT": "9876"}), \
                mock.patch("start.is_ready", return_value=True), \
                mock.patch("start.webbrowser.open") as browser, \
                mock.patch("start.check_tools", side_effect=AssertionError), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(start.main(), 0)
            browser.assert_called_once_with("http://127.0.0.1:9876/")

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_interrupted_session_waits_for_server_cleanup(self):
        with mock.patch("start.is_ready", side_effect=[False, True]), \
                mock.patch("start.check_tools"), mock.patch("start.webbrowser.open"), \
                mock.patch("start.subprocess.Popen") as launch, \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            process = launch.return_value
            process.poll.return_value = None
            process.wait.side_effect = [KeyboardInterrupt, subprocess.TimeoutExpired("app.py", 4), 0]
            self.assertEqual(start.main(), 0)
            process.terminate.assert_called_once_with()
            process.kill.assert_not_called()
            self.assertIn("aguarde", sys.stdout.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
