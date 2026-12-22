"""Synthetic, offline tests. No systemd process, credential file or socket."""
from configparser import ConfigParser
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import mock_open, patch

import notify

DUMMY = "SPT_" + "synthetic.test"
OK = {"code": 1000, "data": [{"code": 1000}]}
HERE = Path(__file__).resolve().parent


class AlertTest(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(notify.os.environ, {
            "CREDENTIALS_DIRECTORY": "/synthetic",
            "MONITOR_UNIT": "local-only.service",
        }, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        network = patch.object(notify.http.client, "HTTPSConnection")
        self.https = network.start()
        self.addCleanup(network.stop)
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(OK).encode()

    def run_cli(self, args, raw=(DUMMY + "\n").encode()):
        self.file = mock_open(read_data=raw)
        out = io.StringIO()
        with patch.object(Path, "open", self.file), redirect_stdout(out), redirect_stderr(out):
            status = notify.main(args)
        self.assertNotIn(DUMMY, out.getvalue())
        return status, out.getvalue()

    def test_offline_preview(self):
        self.assertEqual(self.run_cli(["--preview"]), (0, notify.MESSAGE + "\n"))
        self.file.assert_not_called()
        self.https.assert_not_called()

    def test_bad_arguments_do_not_send_or_echo(self):
        for args in ([], ["--send", DUMMY], ["--preview", "--send"]):
            self.assertEqual(self.run_cli(args)[0], 2)
            self.file.assert_not_called()
        self.https.assert_not_called()

    def test_reject_invalid_or_oversized_credential(self):
        for raw in (b"", b"abc", b"SPT_", b"SPT_abc\nxyz", b"SPT_\xff", b"SPT_" + b"x"*1021):
            self.assertEqual(self.run_cli(["--send"], raw)[0], 2)
        self.https.assert_not_called()

    def test_missing_directory(self):
        del notify.os.environ["CREDENTIALS_DIRECTORY"]
        self.assertEqual(self.run_cli(["--send"])[0], 2)
        self.file.assert_not_called()
        self.https.assert_not_called()

    def test_post_only_fixed_content_and_personal_token(self):
        self.assertEqual(self.run_cli(["--send"])[0], 0)
        self.https.assert_called_once_with("wxpusher.zjiecode.com", timeout=5)
        self.conn.request.assert_called_once()
        request = self.conn.request.call_args
        self.assertEqual(request.args, ("POST", "/api/send/message/simple-push"))
        self.assertEqual(json.loads(request.kwargs["body"]),
                         {"spt": DUMMY, "content": "备份任务失败，请回到服务器检查。"})
        self.conn.close.assert_called_once()

    def test_require_exactly_one_successful_target(self):
        for data in (None, [], {}, [None], [{"code": 1001}], OK["data"] * 2):
            self.assertFalse(notify.accepted({"code": 1000, "data": data}))
        self.assertFalse(notify.accepted({"code": 1001, "data": OK["data"]}))

    def test_no_redirect(self):
        self.reply.status = 307
        self.assertEqual(self.run_cli(["--send"])[0], 1)
        self.conn.request.assert_called_once()
        self.reply.read.assert_not_called()

    def test_no_echo_on_invalid_or_untrusted_responses(self):
        for body in (DUMMY, json.dumps({"msg": DUMMY}),
                     json.dumps(OK) + " " * notify.MAX_RESPONSE):
            self.reply.read.return_value = body.encode()
            self.assertEqual(self.run_cli(["--send"])[0], 1)
            self.reply.read.assert_called_with(notify.MAX_RESPONSE + 1)

    def test_no_echo_or_retry_on_timeout(self):
        self.conn.getresponse.side_effect = TimeoutError(DUMMY)
        self.assertEqual(self.run_cli(["--send"])[0], 1)
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()


class UnitFileTest(unittest.TestCase):
    def test_demo_and_opt_in(self):
        # Check the shipped text only. This does not start or emulate systemd.
        units = ConfigParser(interpolation=None, strict=False)
        units.read(HERE / "wxpusher-demo.service")
        self.assertEqual(units["Unit"]["OnFailure"], "wxpusher-alert.service")
        self.assertEqual(units["Service"]["ExecStart"], "/usr/bin/false")
        units.clear()
        units.read(HERE / "wxpusher-alert.service")
        self.assertNotIn("OnFailure", units["Unit"])
        self.assertNotIn("LoadCredential", units["Service"])
        self.assertEqual(units["Service"]["PrivateNetwork"], "yes")
        cmd = "/usr/bin/python3 -I -B /usr/local/libexec/systemd-wxpusher/notify.py"
        self.assertEqual(units["Service"]["ExecStart"], cmd + " --preview")
        self.assertIn("ExecStart=\nExecStart=" + cmd + " --send",
                      (HERE / "send.conf").read_text())
        units.read(HERE / "send.conf")
        self.assertEqual(units["Service"]["LoadCredential"],
                         "wxpusher-spt:/etc/systemd-wxpusher/spt")
        self.assertEqual(units["Service"]["PrivateNetwork"], "no")


if __name__ == "__main__":
    unittest.main()
