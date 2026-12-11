#!/usr/bin/env python3
"""Host tests for contrib/pad7/backup/omdroid-backup."""
import io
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
        (self.home / ".config/gh").mkdir(parents=True)
        (self.home / ".config/omchat-bridges").mkdir(parents=True)
        (self.home / ".config/Google").mkdir(parents=True)
        (self.home / ".config/claude-code").mkdir(parents=True)
        (self.home / ".config/chromium/Default").mkdir(parents=True)
        (self.home / ".config/Element").mkdir(parents=True)
        (self.home / ".local/state/omdroid").mkdir(parents=True)
        (self.home / ".ssh").mkdir(mode=0o700)
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / "Projects/demo").mkdir(parents=True)
        (self.home / "Phone").mkdir(parents=True)

        # Populate safe dotfiles, executable script, symlink, Unicode file, PLUS secrets & browsers.
        (self.home / ".bashrc").write_text("export FOO=bar\n")
        (self.home / ".config/hypr/bindings.lua").write_text("-- bindings\n")
        (self.home / ".config/gh/hosts.yml").write_text("github.com:\n  oauth_token: gho_secret\n")
        (self.home / ".config/omchat-bridges/line-oa.env").write_text("LINE_SECRET=xyz\n")
        (self.home / ".config/Google/oauth.json").write_text('{"refresh":"secret"}')
        (self.home / ".config/claude-code/session.json").write_text('{"key":"secret"}')
        (self.home / ".config/chromium/Default/Login Data").write_bytes(b"SECRET-COOKIE")
        (self.home / ".config/Element/session.json").write_text('{"token":"matrix-secret"}')
        (self.home / ".local/state/omdroid/cliphist.json").write_text('{"entries":[{"text":"pw"}]}')
        key = self.home / ".ssh/id_ed25519"
        key.write_text("PRIVATE-TEST-KEY\n")
        key.chmod(0o600)
        (self.home / "Projects/demo/.env").write_text("API_KEY=supersecret\n")
        (self.home / "Projects/demo/service-credentials.json").write_text("{}\n")
        (self.home / "Projects/demo/bot.token").write_text("secret\n")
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

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(BACKUP_BIN), *args],
            env=env or self.env, capture_output=True, text=True, timeout=30,
        )

    def test_default_backup_excludes_secrets_and_browsers_and_preserves_safe_files(self):
        # Even if caller passes --include .config, browser profiles and tokens must stay excluded.
        cr = self.run_cli("create", "--include-projects", "--include", ".config", "--name", "trip")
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
        self.assertEqual((self.restore / ".config/hypr/bindings.lua").read_text(), "-- bindings\n")
        self.assertEqual((self.restore / "Projects/demo/โน้ต-日本語.md").read_text(), "# ทดสอบ\n")
        self.assertEqual(stat.S_IMODE((self.restore / ".local/bin/mytool").stat().st_mode), 0o755)
        self.assertTrue((self.restore / ".local/bin/mytool-link").is_symlink())
        self.assertEqual(os.readlink(self.restore / ".local/bin/mytool-link"), "mytool")

        # Secrets, browser profiles, messenger logins, .env, cliphist, and Phone must NOT be in plaintext backup.
        self.assertFalse((self.restore / ".ssh/id_ed25519").exists())
        self.assertFalse((self.restore / ".config/gh/hosts.yml").exists())
        self.assertFalse((self.restore / ".config/omchat-bridges/line-oa.env").exists())
        self.assertFalse((self.restore / ".config/Google/oauth.json").exists())
        self.assertFalse((self.restore / ".config/claude-code/session.json").exists())
        self.assertFalse((self.restore / ".config/chromium/Default/Login Data").exists())
        self.assertFalse((self.restore / ".config/Element/session.json").exists())
        self.assertFalse((self.restore / ".local/state/omdroid/cliphist.json").exists())
        self.assertFalse((self.restore / "Projects/demo/.env").exists())
        self.assertFalse((self.restore / "Projects/demo/service-credentials.json").exists())
        self.assertFalse((self.restore / "Projects/demo/bot.token").exists())
        self.assertFalse((self.restore / "Phone/should-not-backup.txt").exists())

    def test_include_secrets_requires_encrypt_and_encrypted_round_trip_works(self):
        # Plaintext --include-secrets must be refused.
        refused = self.run_cli("create", "--include-secrets")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("--encrypt", refused.stderr)

        enc_env = dict(self.env, OMDROID_BACKUP_PASSPHRASE="correct-horse-battery-staple")
        cr = self.run_cli("create", "--encrypt", "--include-secrets", "--name", "enc", env=enc_env)
        self.assertEqual(cr.returncode, 0, cr.stderr)
        archive = Path(next(ln.split("=", 1)[1] for ln in cr.stdout.splitlines() if ln.startswith("archive=")))
        self.assertTrue(archive.name.endswith(".tar.gz.enc"))
        # Ciphertext on shared storage must NOT contain the plaintext SSH key.
        self.assertNotIn(b"PRIVATE-TEST-KEY", archive.read_bytes())

        # Wrong passphrase must fail verify.
        bad_env = dict(self.env, OMDROID_BACKUP_PASSPHRASE="wrong-password")
        vr_bad = self.run_cli("verify", str(archive), env=bad_env)
        self.assertNotEqual(vr_bad.returncode, 0)

        # Correct passphrase verifies and restores SSH key with mode 0600 and .ssh with mode 0700.
        vr_ok = self.run_cli("verify", str(archive), env=enc_env)
        self.assertEqual(vr_ok.returncode, 0, vr_ok.stderr)
        rs = self.run_cli("restore", str(archive), "--target", str(self.restore), env=enc_env)
        self.assertEqual(rs.returncode, 0, rs.stderr)
        self.assertEqual((self.restore / ".ssh/id_ed25519").read_text(), "PRIVATE-TEST-KEY\n")
        self.assertEqual(stat.S_IMODE((self.restore / ".ssh/id_ed25519").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.restore / ".ssh").stat().st_mode), 0o700)

    def test_corrupt_archive_is_rejected_without_touching_target(self):
        cr = self.run_cli("create")
        self.assertEqual(cr.returncode, 0, cr.stderr)
        archive = Path(next(ln.split("=", 1)[1] for ln in cr.stdout.splitlines() if ln.startswith("archive=")))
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

    def test_skips_bak_prev_and_large_binaries_with_reinstall_manifest(self):
        import json
        (self.home / ".local/bin/codex.bak").write_bytes(b"B" * 2048)
        (self.home / ".local/bin/cliamp.prev").write_bytes(b"P" * 2048)
        big_bin = self.home / ".local/bin/mise"
        big_bin.write_bytes(b"\x7fELF" + (b"X" * 32768))
        big_bin.chmod(0o755)

        small_cap_env = dict(self.env, OMDROID_BACKUP_MAX_BIN_MB="0.01")
        cr = self.run_cli("create", "--name", "slim", env=small_cap_env)
        self.assertEqual(cr.returncode, 0, cr.stderr)
        self.assertIn("reinstall_binaries=1", cr.stdout)
        archive = Path(next(ln.split("=", 1)[1] for ln in cr.stdout.splitlines() if ln.startswith("archive=")))

        with tarfile.open(archive, "r:gz") as tf:
            names = set(tf.getnames())
            self.assertNotIn("home/.local/bin/codex.bak", names)
            self.assertNotIn("home/.local/bin/cliamp.prev", names)
            self.assertNotIn("home/.local/bin/mise", names)
            self.assertIn("home/.local/bin/mytool", names)
            manifest = json.loads(tf.extractfile("MANIFEST.json").read().decode("utf-8"))
        self.assertEqual(len(manifest["reinstall"]), 1)
        self.assertEqual(manifest["reinstall"][0]["path"], ".local/bin/mise")

        # --include-binaries includes the large binary, still skipping .bak/.prev.
        cr2 = self.run_cli("create", "--include-binaries", "--name", "withbin", env=small_cap_env)
        self.assertEqual(cr2.returncode, 0, cr2.stderr)
        archive2 = Path(next(ln.split("=", 1)[1] for ln in cr2.stdout.splitlines() if ln.startswith("archive=")))
        with tarfile.open(archive2, "r:gz") as tf:
            names2 = set(tf.getnames())
            self.assertIn("home/.local/bin/mise", names2)
            self.assertNotIn("home/.local/bin/codex.bak", names2)
            self.assertNotIn("home/.local/bin/cliamp.prev", names2)


if __name__ == "__main__":
    unittest.main()
