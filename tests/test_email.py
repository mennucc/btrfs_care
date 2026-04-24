#!/usr/bin/env python3
import contextlib
import io
import importlib.util
import os
from email import message_from_string
from importlib.machinery import SourceFileLoader
from pathlib import Path
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_btrfs_care():
    path = REPO_ROOT / "btrfs_care"
    loader = SourceFileLoader("btrfs_care_email_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


BC = load_btrfs_care()


class TestEmailNotification(unittest.TestCase):
    def set_fake_sendmail_env(self, fakebin, mail_path, args_path, exit_code=None):
        old_env = {
            "PATH": os.environ.get("PATH"),
            "BTRFS_CARE_FAKE_SENDMAIL_OUT": os.environ.get("BTRFS_CARE_FAKE_SENDMAIL_OUT"),
            "BTRFS_CARE_FAKE_SENDMAIL_ARGS": os.environ.get("BTRFS_CARE_FAKE_SENDMAIL_ARGS"),
            "BTRFS_CARE_FAKE_SENDMAIL_EXIT": os.environ.get("BTRFS_CARE_FAKE_SENDMAIL_EXIT"),
        }
        os.environ["PATH"] = f"{fakebin}{os.pathsep}{os.environ.get('PATH', '')}"
        os.environ["BTRFS_CARE_FAKE_SENDMAIL_OUT"] = str(mail_path)
        os.environ["BTRFS_CARE_FAKE_SENDMAIL_ARGS"] = str(args_path)
        if exit_code is None:
            os.environ.pop("BTRFS_CARE_FAKE_SENDMAIL_EXIT", None)
        else:
            os.environ["BTRFS_CARE_FAKE_SENDMAIL_EXIT"] = str(exit_code)
        return old_env

    def restore_env(self, old_env):
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_send_error_email_uses_sendmail_from_path(self):
        fakebin = REPO_ROOT / "fakebin"
        with tempfile.TemporaryDirectory() as tmpdir:
            mail_path = Path(tmpdir) / "mail.txt"
            args_path = Path(tmpdir) / "sendmail_args.txt"
            old_env = self.set_fake_sendmail_env(fakebin, mail_path, args_path)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    sent = BC._send_error_email(
                        "admin@example.test",
                        {"/", "/dataBtrfs"},
                        log_path="/var/log/btrfs_care.log",
                        dry_run=False,
                    )
            finally:
                self.restore_env(old_env)

            self.assertTrue(sent)
            self.assertEqual(args_path.read_text().splitlines(), ["-t", "-oi"])
            mail = mail_path.read_text()
            self.assertIn("To: admin@example.test", mail)
            self.assertIn("Subject: btrfs_care errors", mail)
            self.assertIn("btrfs_care detected Btrfs errors", mail)
            self.assertIn("Volume: /", mail)
            self.assertIn("Volume: /dataBtrfs", mail)
            self.assertIn("Log file: /var/log/btrfs_care.log", mail)
            self.assertNotIn("Delivery note:", mail)

    def test_send_error_email_falls_back_to_smtp_when_sendmail_fails(self):
        fakebin = REPO_ROOT / "fakebin"

        class FakeSMTP:
            messages = []

            def __init__(self, host, port, timeout):
                self.host = host
                self.port = port
                self.timeout = timeout

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def send_message(self, msg):
                self.messages.append(msg.as_string())

        with tempfile.TemporaryDirectory() as tmpdir:
            mail_path = Path(tmpdir) / "mail.txt"
            args_path = Path(tmpdir) / "sendmail_args.txt"
            old_env = self.set_fake_sendmail_env(fakebin, mail_path, args_path, exit_code=75)
            old_smtp = BC.smtplib.SMTP
            BC.smtplib.SMTP = FakeSMTP
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    sent = BC._send_error_email(
                        "admin@example.test",
                        {"/"},
                        log_path=None,
                        dry_run=False,
                    )
            finally:
                BC.smtplib.SMTP = old_smtp
                self.restore_env(old_env)

            self.assertTrue(sent)
            self.assertEqual(args_path.read_text().splitlines(), ["-t", "-oi"])
            self.assertEqual(len(FakeSMTP.messages), 1)
            mail = FakeSMTP.messages[0]
            body = message_from_string(mail).get_payload(decode=True).decode()
            self.assertIn("To: admin@example.test", mail)
            self.assertIn("Volume: /", body)
            self.assertIn("Delivery note:", body)
            self.assertIn("`sendmail` failed", body)
            self.assertIn("used localhost SMTP fallback", body)


if __name__ == "__main__":
    unittest.main()
