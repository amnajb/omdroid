#!/usr/bin/env python3
"""Host tests for omdroid-cliphist and omdroid-clipboard.py history integration."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
CLIPHIST_BIN = REPO / "rootfs/overlay/etc/phoshdroid/complete/bin/omdroid-cliphist"
CLIP_PY = REPO / "rootfs/overlay/etc/phoshdroid/complete/omdroid-clipboard.py"

PNG_A = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
PNG_B = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7V\xbd\xfa"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


class CliphistTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-cliphist-test-"))
        self.home = self.tmp / "home"
        self.stubs = self.tmp / "stubs"
        self.runtime = self.tmp / "runtime"
        self.home.mkdir()
        self.stubs.mkdir()
        self.runtime.mkdir()
        # Simulate cage (wayland-omarchy) + Hyprland (wayland-1) sockets.
        (self.runtime / "wayland-omarchy").write_bytes(b"")
        (self.runtime / "wayland-1").write_bytes(b"")

        self.wl_copy_out = self.tmp / "wl-copy.out"
        self.wl_copy_wd = self.tmp / "wl-copy.wd"
        wl_copy = self.stubs / "wl-copy"
        wl_copy.write_text(
            "#!/bin/sh\n"
            f"printf '%s' \"$WAYLAND_DISPLAY\" > {self.wl_copy_wd}\n"
            f"cat > {self.wl_copy_out}\n"
        )
        wl_copy.chmod(0o755)

        notify = self.stubs / "notify-send"
        notify.write_text("#!/bin/sh\nexit 0\n")
        notify.chmod(0o755)

        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "XDG_RUNTIME_DIR": str(self.runtime),
            "WAYLAND_DISPLAY": "wayland-omarchy",
            "PATH": f"{self.stubs}:{os.environ.get('PATH', '')}",
        })

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args, stdin_bytes=None, env=None):
        return subprocess.run(
            [sys.executable, str(CLIPHIST_BIN), *args],
            input=stdin_bytes,
            env=env or self.env,
            capture_output=True,
            timeout=15,
        )

    def test_text_dedup_unicode_and_permissions(self):
        r1 = self.run_cli("add", "--source", "guest", "first item")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = self.run_cli("add", "--source", "android", "สวัสดี 東京 🚀\nsecond line")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        # Re-adding first item must move it back to top without duplicating.
        r3 = self.run_cli("add", "--source", "guest", "first item")
        self.assertEqual(r3.returncode, 0, r3.stderr)

        listed = self.run_cli("list", "--json")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        entries = json.loads(listed.stdout.decode("utf-8"))
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["text"], "first item")
        self.assertEqual(entries[1]["text"], "สวัสดี 東京 🚀\nsecond line")
        self.assertEqual(entries[1]["source"], "android")

        hfile = self.home / ".local/state/omdroid/cliphist.json"
        self.assertEqual(stat.S_IMODE(hfile.stat().st_mode), 0o600)

    def test_image_cap_and_gc_and_pick_via_menu_select(self):
        env = dict(self.env, OMDROID_CLIPHIST_MAX_IMAGES="1")
        r1 = self.run_cli("add", "--png", "--source", "guest", stdin_bytes=PNG_A, env=env)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = self.run_cli("add", "--png", "--source", "android", stdin_bytes=PNG_B, env=env)
        self.assertEqual(r2.returncode, 0, r2.stderr)

        img_dir = self.home / ".local/state/omdroid/cliphist-images"
        kept_files = list(img_dir.glob("*.png"))
        self.assertEqual(len(kept_files), 1)
        self.assertEqual(kept_files[0].read_bytes(), PNG_B)

        # Stub omarchy-menu-select to pick the first row (strip icon prefix like real menu-select).
        menu_stub = self.stubs / "omarchy-menu-select"
        menu_stub.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "opt = sys.argv[2]\n"
            "parts = opt.split('\\t')\n"
            "print(parts[1] + '\\t' + parts[2])\n"
        )
        menu_stub.chmod(0o755)

        picked = self.run_cli("pick", env=env)
        self.assertEqual(picked.returncode, 0, picked.stderr)
        self.assertEqual(self.wl_copy_out.read_bytes(), PNG_B)
        # Must target Hyprland's wayland-1, not cage's wayland-omarchy.
        self.assertEqual(self.wl_copy_wd.read_text(), "wayland-1")

    def test_clipboard_bridge_in_process_hook(self):
        # Load omdroid-clipboard.py module with env pointing at temp HOME and call record_history.
        old_env = dict(os.environ)
        try:
            os.environ["HOME"] = str(self.home)
            os.environ["XDG_STATE_HOME"] = str(self.home / ".local/state")
            os.environ["OMDROID_CLIPBOARD_LOG"] = ""
            os.environ["OMDROID_CLIPHIST"] = "1"
            spec = importlib.util.spec_from_file_location("omdroid_clipboard_test", CLIP_PY)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.record_history("text", "copied via bridge", source="android")
            mod.record_history("text", "super-secret-password", source="guest", sensitive=True)
            mod.record_history("image/png", PNG_A, source="guest")
        finally:
            os.environ.clear()
            os.environ.update(old_env)

        listed = self.run_cli("list", "--json")
        entries = json.loads(listed.stdout.decode("utf-8"))
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["kind"], "image/png")
        self.assertEqual(entries[1]["text"], "copied via bridge")
        self.assertEqual(entries[1]["source"], "android")
        self.assertNotIn("super-secret-password", listed.stdout.decode("utf-8"))

    def test_password_manager_sensitive_copies_are_skipped(self):
        env_sens = dict(self.env, CLIPBOARD_STATE="sensitive")
        r1 = self.run_cli("add", "bitwarden-secret", env=env_sens)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = self.run_cli("add", "--sensitive", "1password-secret")
        self.assertEqual(r2.returncode, 0, r2.stderr)

        listed = self.run_cli("list", "--json")
        entries = json.loads(listed.stdout.decode("utf-8"))
        self.assertEqual(entries, [])


if __name__ == "__main__":
    unittest.main()
