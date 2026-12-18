import argparse
import io
import json
import os
import re
import runpy
import subprocess
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "btrfs_care"

class TestCLILogging(unittest.TestCase):
    def test_failed_balance_logs_error_and_includes_volume_in_email_summary(self):
        run_maintenance = runpy.run_path(str(SCRIPT))["_main_locked"]
        namespace = run_maintenance.__globals__
        args = argparse.Namespace(
            balance="soft", log_format="json", log_rotate=None,
            email_to="admin@example.test", no_act=False, test_debug=True,
        )
        env = {
            "PATH": f"{REPO_ROOT / 'fakebin'}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "BTRFS_CARE_FAKE_BALANCE_FAIL_TARGET": "/",
        }
        monitor = mock.Mock()
        monitor.error_occurred.is_set.return_value = False
        overrides = {
            "is_shutdown_in_progress": lambda: False,
            "fetch_btrfs_journal": lambda: "",
            "BtrfsJournalMonitor": mock.Mock(return_value=monitor),
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "balance.json"
            with mock.patch.dict(os.environ, env), mock.patch.dict(
                namespace, overrides
            ), redirect_stdout(io.StringIO()) as output:
                run_maintenance(args, 50, 15, str(log_path))
            log_text = log_path.read_text()

        entries = [
            json.loads(block) for block in
            re.findall(r"^## JSON START\n(.*?)\n## JSON END$", log_text, re.M | re.S)
        ]
        results = [
            (entry["device"], entry["type"]) for entry in entries
            if entry.get("type") in {"error", "done"}
        ]
        self.assertIn(("/", "error"), results)
        self.assertNotIn(("/", "done"), results)
        self.assertIn(("/dataBtrfs", "done"), results)
        self.assertIn("simulated balance failure on /", output.getvalue())
        self.assertIn(
            "Would send error email to admin@example.test for: /",
            output.getvalue().splitlines(),
        )

    def run_cli(self, fmt: str) -> Path:
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp_path = Path(tmp.name)
        tmp.close()
        try:
            subprocess.run(
                ["python3", str(SCRIPT), "--test-debug", "--log", str(tmp_path), "--log-format", fmt],
                cwd=REPO_ROOT,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return tmp_path

    def test_text_log_contains_data(self):
        log_path = self.run_cli("text")
        try:
            data = log_path.read_text()
            self.assertIn("Starting maintenance on /", data)
            self.assertIn("Metadata profile=", data)
            self.assertIn("WARNING / (UUID", data)
        finally:
            log_path.unlink(missing_ok=True)

    def test_json_log_contains_markers(self):
        log_path = self.run_cli("json")
        try:
            data = log_path.read_text()
            self.assertIn("JSON", data)
            self.assertIn("\"level\": \"WARNING\"", data)
        finally:
            log_path.unlink(missing_ok=True)

if __name__ == "__main__":
    unittest.main()
