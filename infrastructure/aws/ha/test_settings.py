"""Offline checks for HA settings. No AWS session or real database is used."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class Settings(unittest.TestCase):
    def test_render(self):
        source = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            shutil.copy(source / "render.py", base)
            shutil.copytree(source / "templates", base / "templates")
            cmd = [sys.executable, str(base / "render.py"), "--primary", "10.0.0.1",
                   "--standby", "10.0.0.2", "--nfs", "10.0.0.3", "--bucket", "example",
                   "--alb", "internal-test.us-east-1.elb.amazonaws.com",
                   "--subnets", "10.0.0.0/24", "--sha256", "0"*64]
            out = base / "private" / "rendered"
            subprocess.run(cmd, check=True)
            self.assertEqual((out / "metrics.env").read_text(), "CLOUDBOX_PRIMARY=10.0.0.1\n")
            subprocess.run(cmd + ["--ha-origin", "10.0.0.3"], check=True)
            for file in ("primary.conf", "metrics.env"):
                self.assertIn("CLOUDBOX_PRIMARY=10.0.0.1,10.0.0.2", (out / file).read_text())
            self.assertIn("CB_ORIGIN_IP=10.0.0.3", (out / "metrics.env").read_text())
            for invalid in ("10.0.0.1", "1.1.1.1", "127.0.0.1"):
                r = subprocess.run(cmd + ["--ha-origin", invalid], capture_output=True)
                self.assertNotEqual(r.returncode, 0)

    def test_backup(self):
        dump = runpy.run_path(str(Path(__file__).resolve().parents[1] / "backup-daily.py"))["dump"]
        with patch("subprocess.check_output", return_value=b"PGDMP") as execute, patch("subprocess.run"):
            for hosts in ("10.0.0.1,10.0.0.1", "10.0.0.1,1.1.1.1", "127.0.0.1", ""):
                with self.assertRaises(ValueError):
                    dump(hosts)
            execute.assert_not_called()
            for hosts in ("10.0.0.1", "10.0.0.2,10.0.0.1"):
                dump(hosts)
                args = execute.call_args.args[0]
                for option in ("PGHOST="+hosts, "PGTARGETSESSIONATTRS=read-write", "PGSSLMODE=verify-full"):
                    self.assertIn(option, args)
                self.assertEqual("db-pair.crt" in " ".join(args), "," in hosts)


if __name__ == "__main__":
    unittest.main()
