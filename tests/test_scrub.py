#!/usr/bin/env python3
import contextlib
import importlib.util
import io
from importlib.machinery import SourceFileLoader
from pathlib import Path
import subprocess
import unittest
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_btrfs_care():
    path = REPO_ROOT / "btrfs_care"
    loader = SourceFileLoader("btrfs_care_scrub_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


BC = load_btrfs_care()


class TestScrubStatus(unittest.TestCase):
    def test_scrub_status_timeout_skips_maintenance(self):
        mountpoint = "/mnt/test"
        timeout = subprocess.TimeoutExpired(
            ["btrfs", "scrub", "status", mountpoint],
            BC.SCRUB_STATUS_TIMEOUT_SECONDS,
        )
        with mock.patch.object(BC.subprocess, "run", side_effect=timeout) as run:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                result = BC.run_scrub({"target": mountpoint, "source": "/dev/test"})

        self.assertFalse(result)
        self.assertEqual(run.call_args.kwargs["timeout"], BC.SCRUB_STATUS_TIMEOUT_SECONDS)
        message = output.getvalue()
        self.assertIn("Timed out after", message)
        self.assertIn("Skipping scrub and balance", message)


if __name__ == "__main__":
    unittest.main()
