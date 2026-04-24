#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import os
from importlib.machinery import SourceFileLoader
from pathlib import Path
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_btrfs_care():
    path = REPO_ROOT / "btrfs_care"
    loader = SourceFileLoader("btrfs_care_lock_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


BC = load_btrfs_care()


class TestSingleInstanceLock(unittest.TestCase):
    def test_lock_rejects_second_holder_and_can_be_reacquired(self):
        old_lock = os.environ.get("BTRFS_CARE_LOCK_FILE")
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                lock_path = Path(tmpdir) / "btrfs_care.lock"
                os.environ["BTRFS_CARE_LOCK_FILE"] = str(lock_path)

                first = BC._acquire_single_instance_lock()
                self.assertIsNotNone(first)
                self.assertEqual(lock_path.read_text().strip(), str(os.getpid()))

                with contextlib.redirect_stdout(io.StringIO()) as output:
                    second = BC._acquire_single_instance_lock()
                self.assertIs(second, False)
                self.assertIn("already running", output.getvalue())
                self.assertEqual(lock_path.read_text().strip(), str(os.getpid()))

                BC._release_single_instance_lock(first)
                first = None

                reacquired = BC._acquire_single_instance_lock()
                try:
                    self.assertIsNotNone(reacquired)
                finally:
                    BC._release_single_instance_lock(reacquired)
        finally:
            if old_lock is None:
                os.environ.pop("BTRFS_CARE_LOCK_FILE", None)
            else:
                os.environ["BTRFS_CARE_LOCK_FILE"] = old_lock
            if "first" in locals() and first:
                BC._release_single_instance_lock(first)


if __name__ == "__main__":
    unittest.main()
