"""Exercise only synthetic profiles. No real Nix command is executed."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

source = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "modules/darwin/store_maintenance.py"
maintain = runpy.run_path(str(source))["maintain"]


class Retention(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.profile, self.active = root / "system", root / "active"
        for n in range(1, 11):
            dest = root / str(n)
            dest.mkdir()
            self.link(n).symlink_to(dest)
            old = time.time() - 20 * 86400
            os.utime(self.link(n), (old, old), follow_symlinks=False)
        self.select(10)
        self.calls = []
        commands = patch.dict(maintain.__globals__, estimate=lambda: (1, 120), subprocess=None)
        commands.start()
        self.addCleanup(commands.stop)

    def link(self, number):
        return self.profile.with_name(f"system-{number}-link")

    def select(self, number):
        self.profile.unlink(missing_ok=True)
        self.active.unlink(missing_ok=True)
        self.profile.symlink_to(self.link(number).name)
        self.active.symlink_to(self.link(number).resolve())

    def run_command(self, argv, check):
        self.assertTrue(check)
        self.calls.append(argv)
        if argv[:4] == ["nix-env", "--profile", str(self.profile), "--delete-generations"]:
            for n in argv[4:]:
                self.link(n).unlink()
        else:
            self.assertEqual(argv, ["nix-store", "--gc"])

    def execute(self, days=14, apply=True):
        with patch.dict(maintain.__globals__, subprocess=SimpleNamespace(run=self.run_command)):
            maintain(self.profile, self.active, days, 5, apply)

    def test_missing_size(self):
        estimate = runpy.run_path(str(source))["estimate"]
        fake = Mock()
        fake.check_output.side_effect = ["/store/a\n/store/b\n", "/store/a    123\n/store/c    500\n"]
        with patch.dict(estimate.__globals__, subprocess=fake):
            self.assertEqual(estimate(), (2, 123))

    def test_preview_and_windows(self):
        self.execute(apply=False)
        self.assertEqual(self.calls, [])
        self.execute(30)
        self.assertEqual(self.calls, [["nix-store", "--gc"]])
        os.utime(self.link(2), follow_symlinks=False)
        self.execute()
        self.assertEqual(self.calls[-2][4:], ["1", "3", "4", "5"])
        self.assertEqual(self.calls[-1], ["nix-store", "--gc"])
        self.assertTrue(all(self.link(i).exists() for i in range(6, 11)))

    def test_rollback_keeps_newer_and_active_alias(self):
        self.select(7)
        self.link(1).unlink()
        self.link(1).symlink_to(self.active.resolve())
        os.utime(self.link(1), (1, 1), follow_symlinks=False)
        self.execute()
        self.assertEqual(self.calls[0][4:], ["2"])

    def test_abort_on_change(self):
        def change():
            self.select(9)
            return 0, 0

        with patch.dict(maintain.__globals__, estimate=change):
            with self.assertRaises(ValueError):
                self.execute()
        self.assertEqual(self.calls, [])

    def test_mismatch(self):
        self.active.unlink()
        self.active.symlink_to(self.link(1))
        with self.assertRaises(ValueError):
            self.execute()
        self.assertFalse(self.calls)

    def test_delete_failure_skips_collection(self):
        with patch.object(self, "run_command", side_effect=subprocess.CalledProcessError(1, "nix-env")) as cmd:
            with self.assertRaises(subprocess.CalledProcessError):
                self.execute()
            self.assertEqual(cmd.call_count, 1)


if __name__ == "__main__":
    unittest.main()
