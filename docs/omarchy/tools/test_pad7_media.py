#!/usr/bin/env python3
"""Host tests for contrib/pad7/media: omdroid-cliamp-header and omdroid-media."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import types
import unittest

REPO = Path(__file__).resolve().parents[3]
HEADER_BIN = REPO / "contrib/pad7/media/omdroid-cliamp-header"
MEDIA_BIN = REPO / "contrib/pad7/media/omdroid-media"


def load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class CliampHeaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cliamp-header-test-"))
        self.mod = load_script("omdroid_cliamp_header", HEADER_BIN)
        self.mod.STATE_FILE = self.tmp / "state/cliamp-header-mode"
        self.mod.SHELL_JSON = self.tmp / "shell.json"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_strip_geometry_pad7_landscape_and_mobile_bar(self):
        mons = [{"name": "WL-1", "width": 3200, "height": 2136, "scale": 2.0, "x": 0, "y": 0, "focused": True}]
        layers = {"WL-1": {"levels": {"2": [{"namespace": "omarchy-bar", "h": 44}]}}}
        w, h, x, y = self.mod.compute_strip_geometry(mons, layers, width=560, height=92, pos="top-center")
        self.assertEqual((w, h, x, y), (560, 92, 520, 50))

        w2, h2, x2, y2 = self.mod.compute_strip_geometry(mons, layers, width=560, height=92, pos="top-right")
        self.assertEqual((w2, h2, x2, y2), (560, 92, 1024, 50))

    def test_detect_mode_variants(self):
        self.assertEqual(self.mod.detect_mode(None), "stopped")
        self.assertEqual(self.mod.detect_mode({"workspace": {"name": "special:music"}}), "bar")
        self.assertEqual(self.mod.detect_mode({"workspace": {"name": "1"}, "tags": ["cliamp-header"]}), "strip")
        self.assertEqual(self.mod.detect_mode({"workspace": {"name": "1"}, "floating": True, "pinned": True}), "strip")
        self.assertEqual(self.mod.detect_mode({"workspace": {"name": "1"}, "floating": False, "pinned": False}), "full")

    def test_ensure_bar_media_widget_idempotent(self):
        cfg = self.tmp / "shell.json"
        cfg.write_text(json.dumps({
            "version": 1,
            "bar": {"layout": {"left": [{"id": "omarchy.workspaces"}], "right": [{"id": "omarchy.audio"}]}},
        }))
        changed, _ = self.mod.ensure_bar_media_widget(cfg)
        self.assertTrue(changed)
        data = json.loads(cfg.read_text())
        self.assertEqual(data["bar"]["layout"]["centerEnd"], [{"id": "omarchy.media"}])
        # Second call does nothing.
        changed2, _ = self.mod.ensure_bar_media_widget(cfg)
        self.assertFalse(changed2)

    def test_apply_strip_preserves_coding_window_focus(self):
        batches = []
        dispatches = []
        self.mod.active_window_address = lambda: "0xCODE"
        self.mod.active_workspace_name = lambda: "2"
        self.mod.find_cliamp_client = lambda: {
            "address": "0xCLIAMP", "class": "org.omarchy.cliamp",
            "workspace": {"name": "2"}, "floating": False, "pinned": False, "tags": [],
        }
        self.mod.hypr_json = lambda what: (
            [{"name": "WL-1", "width": 3200, "height": 2136, "scale": 2.0, "x": 0, "y": 0, "focused": True}]
            if what == "monitors" else {}
        )
        self.mod.hypr_batch = lambda cmds: (batches.append(cmds), True)[1]
        self.mod.hypr_dispatch = lambda lua, fb=None: (dispatches.append(lua), True)[1]
        self.mod.notify = lambda *a, **kw: None

        args = types.SimpleNamespace(width=560, height=92, pos="top-center", quiet=True)
        rc = self.mod.apply_strip(args)
        self.assertEqual(rc, 0)
        self.assertEqual(len(batches), 1)
        joined = "\n".join(batches[0])
        self.assertIn('hl.dsp.window.float({ window = "address:0xCLIAMP"', joined)
        self.assertIn('hl.dsp.window.pin({ window = "address:0xCLIAMP"', joined)
        self.assertIn('tag = "+cliamp-header"', joined)
        # Focus must be restored to the coding window.
        self.assertEqual(dispatches, ['hl.dsp.focus({ window = "address:0xCODE" })'])


class LocalMediaPlayerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-media-test-"))
        self.home = self.tmp / "home"
        self.phone = self.home / "Phone"
        (self.home / "Videos").mkdir(parents=True)
        (self.phone / "Movies" / "Ghibli").mkdir(parents=True)
        (self.phone / "Music").mkdir(parents=True)
        self.mod = load_script("omdroid_media", MEDIA_BIN)
        self.mod.HOME = self.home
        self.mod.PHONE = self.phone
        self.mod.STATE_DIR = self.tmp / "state"
        self.mod.WATCH_LATER_DIR = self.mod.STATE_DIR / "watch_later"
        self.mod.LAST_FILE = self.mod.STATE_DIR / "last.json"
        self.mod.MPV_CONF = self.home / ".config/mpv/mpv.conf"
        self.mod.IPC_SOCK = str(self.tmp / "mpv.sock")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_discover_unicode_media_and_folder_playlists(self):
        f1 = self.phone / "Movies" / "Ghibli" / "となりのトトロ.mkv"
        f2 = self.phone / "Movies" / "Ghibli" / "千と千尋.mp4"
        f3 = self.phone / "Music" / "เพลงไทย.flac"
        hidden = self.home / "Videos" / ".hidden.mp4"
        for p in (f1, f2, f3, hidden):
            p.write_bytes(b"data")

        folders, files = self.mod.discover_media(kind="all")
        names = {item["path"].name for item in files}
        self.assertEqual(names, {"となりのトトロ.mkv", "千と千尋.mp4", "เพลงไทย.flac"})
        self.assertEqual([f["path"].name for f in folders], ["Ghibli"])
        self.assertEqual(folders[0]["count"], 2)

        _, videos = self.mod.discover_media(kind="video")
        self.assertEqual({v["path"].name for v in videos}, {"となりのトトロ.mkv", "千と千尋.mp4"})

    def test_mpv_command_kgsl_and_software_fallback(self):
        clip = self.home / "Videos" / "demo.mp4"
        clip.write_bytes(b"0")
        cmd_gpu = self.mod.build_mpv_command([clip], software=False)
        self.assertIn("--ao=pulse", cmd_gpu)
        self.assertIn("--audio-samplerate=48000", cmd_gpu)
        self.assertIn("--vo=gpu", cmd_gpu)
        self.assertIn("--gpu-context=wayland", cmd_gpu)
        self.assertIn("--hwdec=no", cmd_gpu)

        cmd_sw = self.mod.build_mpv_command([clip], software=True)
        self.assertIn("--vo=wlshm", cmd_sw)
        self.assertNotIn("--gpu-context=wayland", cmd_sw)

    def test_mpv_conf_managed_block_preserves_user_lines(self):
        conf = self.mod.MPV_CONF
        conf.parent.mkdir(parents=True)
        conf.write_text("# my custom option\nvolume=80\n")
        self.assertTrue(self.mod.apply_mpv_conf(conf))
        text = conf.read_text()
        self.assertIn("volume=80", text)
        self.assertIn("audio-samplerate=48000", text)
        # Idempotent second run.
        self.assertFalse(self.mod.apply_mpv_conf(conf))

    def test_ipc_round_trip(self):
        received = []
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(self.mod.IPC_SOCK)
        srv.listen(1)

        def serve():
            conn, _ = srv.accept()
            with conn:
                received.append(conn.recv(4096).decode("utf-8").strip())
                conn.sendall(b'{"error":"success"}\n')
            srv.close()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        rc = self.mod.send_ipc("play-pause")
        t.join(2.0)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(received[0]), {"command": ["cycle", "pause"]})

    def test_install_into_scratch_home(self):
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        env["OMDROID_MPV_CONF"] = str(self.home / ".config/mpv/mpv.conf")
        res = subprocess.run([sys.executable, str(MEDIA_BIN), "install"], env=env,
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((self.home / ".local/bin/omdroid-media").is_file())
        self.assertTrue((self.home / ".local/bin/omdroid-cliamp-header").is_file())
        self.assertTrue((self.home / ".local/share/applications/omdroid-media.desktop").is_file())
        self.assertTrue((self.home / ".local/share/applications/cliamp-header.desktop").is_file())
        self.assertTrue((self.home / ".config/mpv/mpv.conf").is_file())


if __name__ == "__main__":
    unittest.main()
