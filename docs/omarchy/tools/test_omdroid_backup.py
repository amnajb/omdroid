#!/usr/bin/env python3
"""Host tests for contrib/pad7/backup/omdroid-backup."""
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
BACKUP_BIN = REPO / "contrib/pad7/backup/omdroid-backup"


class OmdroidBackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-backup-test-"))
        self.home = self.tmp / "home"
        self.dest = self.tmp / "backups"
        self.restore = self.tmp / "restored"
        (self.home / ".config/hypr").mkdir(parents=True)
        (self.home / ".ssh").mkdir(mode=0o700)
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / "Projects/demo").mkdir(parents=True)
        (self.home / "Phone").mkdir(parents=True)

        # Populate dotfiles, private keys, executable script, symlink, Unicode file, and cache to skip.
        (self.home / ".bashrc").write_text("export FOO=bar\n")
        (self.home / ".config/hypr/bindings.lua").write_text("-- bindings\n")
        (self.home / ".config/Chromium/Cache").mkdir(parents=True)
        (self.home / ".config/Chromium/Cache/big.bin").write_bytes(b"X" * 1024)
        key = self.home / ".ssh/id_test"
        key.write_text("PRIVATE-TEST-KEY\n")
        key.chmod(0o600)
        tool = self.home / ".local/bin/mytool"
        tool.write_text("#!/bin/sh\necho ok\n")
        tool.chmod(0o755)
        os.symlink("mytool", self.home / ".local/bin/mytool-link")
        (self.home / "Projects/demo/โน้ต-日本語.md").write_text("# ทดสอบ\n")
        (self.home / "Phone/should-not-backup.txt").write_text("sdcard")

        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "OMDROID_PHONE_DIR": str(self.home / "Phone"),
            "OMDROID_BACKUP_DIR": str(self.dest),
        })

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(BACKUP_BIN), *args],
            env=self.env, capture_output=True, text=True, timeout=30,
        )

    def test_create_verify_and_restore_preserves_dotfiles_symlinks_modes_and_unicode(self):
        cr = self.run_cli("create", "--include-projects", "--name", "trip")
        self.assertEqual(cr.returncode, 0, cr.stderr)
        archive = Path(next(ln.split("=", 1)[1] for ln in cr.stdout.splitlines() if ln.startswith("archive=")))
        self.assertTrue(archive.is_file())
        self.assertTrue((archive.parent / f"{archive.name}.sha256").is_file())

        vr = self.run_cli("verify", str(archive))
        self.assertEqual(vr.returncode, 0, vr.stderr)
        self.assertIn("VERIFY PASS", vr.stdout)

        rs = self.run_cli("restore", str(archive), "--target", str(self.restore))
        self.assertEqual(rs.returncode, 0, rs.stderr)
        self.assertEqual((self.restore / ".bashrc").read_text(), "export FOO=bar\n")
        self.assertEqual((self.restore / "Projects/demo/โน้ต-日本語.md").read_text(), "# ทดสอบ\n")
        self.assertEqual(stat.S_IMODE((self.restore / ".local/bin/mytool").stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((self.restore / ".ssh/id_test").stat().st_mode), 0o600)
        self.assertTrue((self.restore / ".local/bin/mytool-link").is_symlink())
        self.assertEqual(os.readlink(self.restore / ".local/bin/mytool-link"), "mytool")
        # Cache and Phone must NOT be backed up.
        self.assertFalse((self.restore / ".config/Chromium/Cache/big.bin").exists())
        self.assertFalse((self.restore / "Phone/should-not-backup.txt").exists())

    def test_corrupt_archive_is_rejected_without_touching_target(self):
        cr = self.run_cli("create")
        self.assertEqual(cr.returncode, 0, cr.stderr)
        archive = Path(next(ln.split("=", 1)[1] for ln in cr.stdout.splitlines() if ln.startswith("archive=")))
        # Corrupt the archive bytes.
        raw = bytearray(archive.read_bytes())
        raw[-10] ^= 0xFF
        archive.write_bytes(bytes(raw))

        self.restore.mkdir()
        sentinel = self.restore / "keep-me.txt"
        sentinel.write_text("intact")
        rs = self.run_cli("restore", str(archive), "--target", str(self.restore))
        self.assertNotEqual(rs.returncode, 0)
        self.assertEqual(sentinel.read_text(), "intact")
        self.assertFalse((self.restore / ".bashrc").exists())

    def test_traversal_archive_is_rejected(self):
        bad = self.tmp / "evil.tar.gz"
        with tarfile.open(bad, "w:gz") as tf:
            ti = tarfile.TarInfo(name="../escape.txt")
            ti.size = 3
            import io
            tf.addfile(ti, io.BytesIO(b"bad"))
        vr = self.run_cli("verify", str(bad))
        self.assertNotEqual(vr.returncode, 0)
        self.assertIn("unsafe member path", vr.stderr)

    def test_prune_keeps_latest_n(self):
        for tag in ("a", "b", "c"):
            r = self.run_cli("create", "--name", tag)
            self.assertEqual(r.returncode, 0, r.stderr)
        pr = self.run_cli("prune", "--keep", "2")
        self.assertEqual(pr.returncode, 0, pr.stderr)
        remaining = list(self.dest.glob("omdroid-backup-*.tar.gz"))
        self.assertEqual(len(remaining), 2)


if __name__ == "__main__":
    unittest.main()
