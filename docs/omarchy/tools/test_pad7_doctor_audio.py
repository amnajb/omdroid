#!/usr/bin/env python3
"""Host tests for contrib/pad7/guest/{omdroid-doctor,omdroid-audio,omdroid-open-android}."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
DOCTOR_BIN = REPO / "contrib/pad7/guest/omdroid-doctor"
AUDIO_BIN = REPO / "contrib/pad7/guest/omdroid-audio"
OPEN_BIN = REPO / "contrib/pad7/guest/omdroid-open-android"


class Pad7DoctorAudioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-doc-test-"))
        self.home = self.tmp / "home"
        self.phone = self.home / "Phone"
        self.stubs = self.tmp / "stubs"
        self.home.mkdir()
        self.phone.mkdir()
        self.stubs.mkdir()
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "OMDROID_PHONE_DIR": str(self.phone),
            "PATH": f"{self.stubs}:{os.environ.get('PATH', '')}",
        })

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_doctor_json_reports_storage_backup_and_vfr(self):
        (self.home / ".config/hypr").mkdir(parents=True)
        (self.home / ".config/hypr/looknfeel.lua").write_text("debug = { vfr = true }\n")
        bdir = self.phone / "Backups/Omdroid"
        bdir.mkdir(parents=True)
        (bdir / "omdroid-backup-20261210-120000.tar.gz").write_bytes(b"stub")

        res = subprocess.run(
            [sys.executable, str(DOCTOR_BIN), "--json"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        data = json.loads(res.stdout)
        by_name = {c["name"]: c for c in data["checks"]}
        self.assertEqual(by_name["Hyprland VFR"]["status"], "ok")
        self.assertEqual(by_name["Android storage (~/Phone)"]["status"], "ok")
        self.assertEqual(by_name["Workspace backup"]["status"], "ok")

    def test_audio_test_generates_valid_wav_and_invokes_paplay(self):
        captured = self.tmp / "played.wav"
        paplay = self.stubs / "paplay"
        paplay.write_text(f"#!/bin/sh\ncp \"$1\" {captured}\n")
        paplay.chmod(0o755)

        res = subprocess.run(
            [sys.executable, str(AUDIO_BIN), "test", "--seconds", "0.05"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        raw = captured.read_bytes()
        self.assertTrue(raw.startswith(b"RIFF"))
        self.assertIn(b"WAVE", raw[:16])

    def test_audio_status_json(self):
        res = subprocess.run(
            [sys.executable, str(AUDIO_BIN), "status", "--json", "--no-cpu"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertIn("running", data)
        self.assertIn("pm1_enabled", data)
        self.assertIn("idle_drain_risk", data)

    def test_open_android_copies_url_and_calls_home(self):
        clip_out = self.tmp / "url.txt"
        home_marker = self.tmp / "home.called"
        wl_copy = self.stubs / "wl-copy"
        wl_copy.write_text(f"#!/bin/sh\ncat > {clip_out}\n")
        wl_copy.chmod(0o755)
        sess = self.stubs / "omdroid-session"
        sess.write_text(f"#!/bin/sh\necho \"$*\" > {home_marker}\n")
        sess.chmod(0o755)
        notify = self.stubs / "notify-send"
        notify.write_text("#!/bin/sh\nexit 0\n")
        notify.chmod(0o755)

        res = subprocess.run(
            ["bash", str(OPEN_BIN), "https://www.youtube.com/watch?v=dQw4w9WgXcQ"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(clip_out.read_text(), "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(home_marker.read_text().strip(), "home")


if __name__ == "__main__":
    unittest.main()
