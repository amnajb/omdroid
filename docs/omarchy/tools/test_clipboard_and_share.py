#!/usr/bin/env python3
"""Host tests for Item 5: image clipboard bridge and Android <-> guest file sharing."""
import hashlib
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
SHARE_BIN = REPO / "rootfs/overlay/etc/phoshdroid/share/omdroid-share"
CLIP_PY = REPO / "rootfs/overlay/etc/phoshdroid/complete/omdroid-clipboard.py"

PNG_SAMPLE = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


class ShareAndClipboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-share-test-"))
        self.home = self.tmp / "home"
        self.phone = self.home / "Phone"
        self.stubs = self.tmp / "stubs"
        self.home.mkdir()
        self.phone.mkdir()
        self.stubs.mkdir()
        (self.phone / "Download").mkdir()
        (self.phone / "Pictures" / "Screenshots").mkdir(parents=True)
        # Stub notify-send to capture messages without D-Bus.
        self.notify_log = self.tmp / "notify.log"
        notify_stub = self.stubs / "notify-send"
        notify_stub.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {self.notify_log}\n")
        notify_stub.chmod(0o755)
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "OMDROID_PHONE_DIR": str(self.phone),
            "PATH": f"{self.stubs}:{os.environ.get('PATH', '')}",
        })

    def tearDown(self):
        # Ensure chmod-revoked dirs can be removed cleanly.
        for p in self.tmp.rglob("*"):
            if p.is_dir():
                try:
                    p.chmod(0o755)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_share(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(SHARE_BIN), *args],
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_unicode_filename_export_and_import_round_trip(self):
        src = self.home / "รายงาน-日本語-🎉.txt"
        payload = "สวัสดี こんにちは 🚀\n".encode("utf-8")
        src.write_bytes(payload)
        expected = hashlib.sha256(payload).hexdigest()

        ex = self.run_share("export", "--verify", str(src))
        self.assertEqual(ex.returncode, 0, ex.stderr)
        exported = Path(ex.stdout.strip())
        self.assertEqual(exported.name, src.name)
        self.assertEqual(hashlib.sha256(exported.read_bytes()).hexdigest(), expected)

        # Second export must not clobber the first.
        ex2 = self.run_share("export", str(src))
        self.assertEqual(ex2.returncode, 0, ex2.stderr)
        exported2 = Path(ex2.stdout.strip())
        self.assertEqual(exported2.name, "รายงาน-日本語-🎉 (2).txt")

        # Round-trip back into guest ~/Downloads/From-Android.
        im = self.run_share("import", "--verify", str(exported))
        self.assertEqual(im.returncode, 0, im.stderr)
        imported = Path(im.stdout.strip())
        self.assertEqual(imported.name, src.name)
        self.assertEqual(hashlib.sha256(imported.read_bytes()).hexdigest(), expected)

    def test_clipboard_image_export_and_android_image_import(self):
        # Stub wl-paste returning PNG_SAMPLE and wl-copy saving stdin to a file.
        clip_in = self.tmp / "clip-in.png"
        clip_in.write_bytes(PNG_SAMPLE)
        clip_out = self.tmp / "clip-out.png"
        wl_paste = self.stubs / "wl-paste"
        wl_paste.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"--list-types\" ]; then echo image/png; exit 0; fi\n"
            f"cat {clip_in}\n"
        )
        wl_paste.chmod(0o755)
        wl_copy = self.stubs / "wl-copy"
        wl_copy.write_text(f"#!/bin/sh\ncat > {clip_out}\n")
        wl_copy.chmod(0o755)

        # Guest clipboard PNG -> Android ~/Phone/Pictures/Omdroid/
        res = self.run_share("clipboard")
        self.assertEqual(res.returncode, 0, res.stderr)
        saved = Path(res.stdout.strip())
        self.assertTrue(saved.is_file())
        self.assertEqual(saved.read_bytes(), PNG_SAMPLE)

        # Newest Android screenshot (with Unicode name) -> guest clipboard via wl-copy
        shot = self.phone / "Pictures" / "Screenshots" / "ภาพหน้าจอ-スクリーンショット.png"
        shot.write_bytes(PNG_SAMPLE)
        os.utime(shot, (saved.stat().st_atime + 10, saved.stat().st_mtime + 10))
        res_in = self.run_share("image-in")
        self.assertEqual(res_in.returncode, 0, res_in.stderr)
        self.assertEqual(Path(res_in.stdout.strip()), shot)
        self.assertEqual(clip_out.read_bytes(), PNG_SAMPLE)

    def test_revoked_or_missing_storage_explains_next_action(self):
        env = dict(self.env)
        env["OMDROID_PHONE_DIR"] = str(self.tmp / "no-such-phone")
        st = self.run_share("status", "--json", env=env)
        self.assertEqual(st.returncode, 1)
        data = json.loads(st.stdout)
        self.assertFalse(data["available"])
        self.assertEqual(data["reason"], "missing")

        src = self.home / "doc.txt"
        src.write_text("hi")
        ex = self.run_share("export", str(src), env=env)
        self.assertEqual(ex.returncode, 1)
        self.assertIn("Shared Storage", self.notify_log.read_text())

        # Unreadable ~/Phone (revoked Android permission)
        self.phone.chmod(0o000)
        try:
            st2 = self.run_share("status", "--json")
            if os.geteuid() != 0:
                self.assertEqual(st2.returncode, 1)
                self.assertEqual(json.loads(st2.stdout)["reason"], "permission_denied")
        finally:
            self.phone.chmod(stat.S_IRWXU)

    def test_clipboard_bridge_classify_payload_and_candidates(self):
        # Load pure helpers from omdroid-clipboard.py only if libX11 is available on host.
        try:
            spec = importlib.util.spec_from_file_location("omdroid_clipboard", str(CLIP_PY))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except OSError:
            self.skipTest("libX11/libXfixes unavailable on test host")
        self.assertEqual(mod.classify_payload(PNG_SAMPLE), ("image/png", PNG_SAMPLE))
        self.assertEqual(mod.classify_payload("hello สวัสดี".encode("utf-8")), ("text", "hello สวัสดี"))
        self.assertIsNone(mod.classify_payload(b""))
        # Oversized PNG is rejected cleanly instead of truncated.
        oversized = mod.PNG_MAGIC + b"\x00" * (mod.MAX_IMAGE_BYTES + 1)
        self.assertIsNone(mod.classify_payload(oversized))


if __name__ == "__main__":
    unittest.main()
