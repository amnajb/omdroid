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

    def test_audio_detects_android_linker64_pulseaudio(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("omdroid_audio_mod", str(AUDIO_BIN))
        spec = importlib.util.spec_from_loader("omdroid_audio_mod", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        mock_proc = self.tmp / "proc"
        p_pa = mock_proc / "12345"
        p_pa.mkdir(parents=True)
        (p_pa / "comm").write_text("linker64\n")
        (p_pa / "cmdline").write_bytes(
            b"/system/bin/linker64\x00/data/user/0/com.phoshdroid.app/files/usr/bin/pulseaudio\x00"
            b"--load=module-aaudio-sink\x00"
        )
        p_other = mock_proc / "12346"
        p_other.mkdir(parents=True)
        (p_other / "comm").write_text("bash\n")
        (p_other / "cmdline").write_bytes(b"bash\x00-c\x00echo pulseaudio\x00")

        found = mod.find_pulseaudio(proc_root=mock_proc)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], 12345)
        self.assertIn("module-aaudio-sink", found[0][1])

    def test_herdr_setup_updates_existing_config_toml_idempotently(self):
        herdr_setup = REPO / "contrib/pad7/herdr/omdroid-herdr-setup"
        cfg_dir = self.home / ".config/herdr"
        cfg_dir.mkdir(parents=True)
        cfg = cfg_dir / "config.toml"
        cfg.write_text("[ui]\nsidebar = true\n")
        sess_target = self.tmp / "h"
        env = dict(self.env, OMDROID_HERDR_SESSIONS_DIR=str(sess_target))

        r1 = subprocess.run(["bash", str(herdr_setup), "--config"], env=env, capture_output=True, text=True)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        text1 = cfg.read_text()
        self.assertIn("[remote]", text1)
        self.assertIn("manage_ssh_config = false", text1)
        self.assertTrue((cfg_dir / "sessions").is_symlink())

        # Second run must be idempotent (no duplicate [remote] or manage_ssh_config).
        r2 = subprocess.run(["bash", str(herdr_setup), "--config"], env=env, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(cfg.read_text(), text1)


if __name__ == "__main__":
    unittest.main()
