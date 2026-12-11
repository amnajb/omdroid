#!/usr/bin/env python3
"""Host tests for Herdr-tailored contrib/pad7/boxes/{boxes,boxes-attach,boxes-fleet} and agents."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
BOXES_BIN = REPO / "contrib/pad7/boxes/boxes"
ATTACH_BIN = REPO / "contrib/pad7/boxes/boxes-attach"
FLEET_BIN = REPO / "contrib/pad7/boxes/boxes-fleet"
AGENTS_BIN = REPO / "contrib/pad7/agents/agents"


class BoxesHerdrTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-boxes-test-"))
        self.home = self.tmp / "home"
        self.stubs = self.tmp / "stubs"
        self.home.mkdir()
        self.stubs.mkdir()
        self.hosts = self.home / ".config/boxes/hosts"
        self.hosts.parent.mkdir(parents=True)
        self.hosts.write_text(
            "# sample hosts\n"
            "devbox alice 192.0.2.10\n"
            "oldbox bob 192.0.2.11 tmux\n"
            "nouser ? 192.0.2.12\n",
            encoding="utf-8",
        )
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "BOXES_HOSTS": str(self.hosts),
            "PATH": f"{self.stubs}:{os.environ.get('PATH', '')}",
        })

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_mode_and_add_preserve_backwards_compatible_ssh_config(self):
        r = subprocess.run(["bash", str(BOXES_BIN), "mode", "devbox", "herdr-remote"],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("devbox alice 192.0.2.10 herdr-remote", self.hosts.read_text())

        # Updating user/addr via `boxes add` must preserve the mode column.
        r2 = subprocess.run(["bash", str(BOXES_BIN), "add", "devbox", "alice2", "192.0.2.99"],
                            env=self.env, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("devbox alice2 192.0.2.99 herdr-remote", self.hosts.read_text())

        ssh_cfg = (self.home / ".ssh/config.d/boxes").read_text()
        self.assertIn("Host devbox", ssh_cfg)
        self.assertIn("HostName 192.0.2.99", ssh_cfg)
        self.assertIn("User alice2", ssh_cfg)
        self.assertNotIn("herdr-remote", ssh_cfg)

    def test_focus_existing_window_vs_force_new(self):
        focused_log = self.tmp / "hypr-focus.log"
        launched_log = self.tmp / "term-launch.log"

        hypr = self.stubs / "hyprctl"
        hypr.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "clients" ]; then\n'
            '  echo \'[{"address":"0xabc","title":"box: devbox · omdroid"}]\'\n'
            "  exit 0\n"
            "fi\n"
            f'echo "$*" >> {focused_log}\n'
            "exit 0\n"
        )
        hypr.chmod(0o755)

        term = self.stubs / "omarchy-launch-terminal"
        term.write_text(f'#!/bin/sh\necho "$*" >> {launched_log}\n')
        term.chmod(0o755)

        # Without --new: focuses existing window and does NOT spawn a new terminal.
        r1 = subprocess.run(["bash", str(BOXES_BIN), "devbox:omdroid"],
                            env=self.env, capture_output=True, text=True)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertTrue(focused_log.is_file())
        self.assertIn("0xabc", focused_log.read_text())
        self.assertFalse(launched_log.exists())

        # With --new and --remote: spawns a new terminal with --mode herdr-remote.
        r2 = subprocess.run(["bash", str(BOXES_BIN), "--new", "--remote", "devbox:omdroid"],
                            env=self.env, capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        # Wait briefly for setsid child to write log.
        import time
        for _ in range(20):
            if launched_log.is_file():
                break
            time.sleep(0.05)
        self.assertTrue(launched_log.is_file())
        self.assertIn("--mode herdr-remote devbox omdroid", launched_log.read_text())

    def test_boxes_attach_herdr_remote_clean_exit_and_reconnect(self):
        calls_file = self.tmp / "herdr-calls.txt"
        count_file = self.tmp / "herdr-count.txt"
        count_file.write_text("0")

        # Stub herdr: first call disconnects (rc=255), second call exits cleanly (rc=0).
        herdr_stub = self.stubs / "herdr"
        herdr_stub.write_text(
            "#!/bin/sh\n"
            f'echo "$*" >> {calls_file}\n'
            f'n=$(cat {count_file})\n'
            'n=$((n + 1))\n'
            f'echo "$n" > {count_file}\n'
            'if [ "$n" -eq 1 ]; then exit 255; fi\n'
            "exit 0\n"
        )
        herdr_stub.chmod(0o755)

        # Stub sleep so reconnect backoff finishes immediately in test.
        sleep_stub = self.stubs / "sleep"
        sleep_stub.write_text("#!/bin/sh\nexit 0\n")
        sleep_stub.chmod(0o755)

        r = subprocess.run(
            ["bash", str(ATTACH_BIN), "--mode", "herdr-remote", "devbox", "omdroid"],
            env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = calls_file.read_text().splitlines()
        self.assertEqual(len(calls), 2)
        self.assertIn("--remote devbox", calls[0])
        self.assertIn("--session omdroid", calls[0])
        self.assertIn("disconnected (rc 255)", r.stdout)

    def test_boxes_attach_herdr_ssh_keeps_memo_on_drop_and_clears_on_clean_exit(self):
        # Simulate ssh running the base64 remote payload locally with a stub herdr.
        herdr_log = self.tmp / "remote-herdr.log"
        herdr_count = self.tmp / "remote-herdr.count"
        herdr_count.write_text("0")

        herdr_stub = self.stubs / "herdr"
        herdr_stub.write_text(
            "#!/bin/sh\n"
            f'echo "$*" >> {herdr_log}\n'
            f'n=$(cat {herdr_count})\n'
            'n=$((n + 1))\n'
            f'echo "$n" > {herdr_count}\n'
            'if [ "$n" -eq 1 ]; then exit 129; fi\n'  # SIGHUP drop on first attach
            "exit 0\n"
        )
        herdr_stub.chmod(0o755)

        ssh_stub = self.stubs / "fake-ssh"
        ssh_stub.write_text(
            "#!/bin/sh\n"
            "# Drop box arg $1 and run remote command $2 in local sh.\n"
            'shift\n'
            'exec sh -c "$1"\n'
        )
        ssh_stub.chmod(0o755)

        sleep_stub = self.stubs / "sleep"
        sleep_stub.write_text("#!/bin/sh\nexit 0\n")
        sleep_stub.chmod(0o755)

        env = dict(self.env, BOXES_SSH=str(ssh_stub))
        r = subprocess.run(
            ["bash", str(ATTACH_BIN), "--mode", "herdr-ssh", "devbox", "omdroid"],
            env=env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = herdr_log.read_text().splitlines()
        self.assertEqual(calls, ["--session omdroid", "--session omdroid"])
        # Memo file must be cleaned up after clean exit.
        cache_dir = self.home / ".cache/boxes"
        leftovers = list(cache_dir.glob("*")) if cache_dir.is_dir() else []
        self.assertEqual(leftovers, [])

    def test_boxes_fleet_parse_probe_sessions_and_agents(self):
        loader = importlib.machinery.SourceFileLoader("boxes_fleet", str(FLEET_BIN))
        spec = importlib.util.spec_from_loader("boxes_fleet", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        sample = "\n".join([
            "HVER\therdr 0.9.5",
            'HSESS_JSON\t{"sessions":[{"name":"default","running":false,"default":true},{"name":"omdroid","running":true,"default":false}]}',
            'HAGENTS\tomdroid\t{"result":{"agents":[{"agent":"claude","name":"omdroid","pane_id":"w1:p1","agent_status":"waiting","cwd":"/home/u/omdroid","terminal_title_stripped":"Check PR"},{"agent":"agy","name":"agy","pane_id":"w2:p1","agent_status":"working","cwd":"/home/u/omdroid","terminal_title_stripped":"coding"}]}}',
            "TMUX\tlegacy\t3\t1",
            'PORT\t127.0.0.1:5173\tusers:(("vite",pid=99,fd=12))',
            'PORT\t127.0.0.1:8000\tusers:(("python3",pid=100,fd=5))',
            'PORT\t127.0.0.1:5037\tusers:(("adb",pid=2,fd=4))',
            'PORT\t127.0.0.1:6167\tusers:(("conduwuit",pid=3,fd=4))',
            'PORT\t127.0.0.1:29319\tusers:(("mautrix-line",pid=4,fd=4))',
            'PORT\t127.0.0.1:8123\tusers:(("mautrix-signal",pid=5,fd=4))',
            'PORT\t0.0.0.0:443\tusers:(("caddy",pid=6,fd=4))',
            'PORT\t0.0.0.0:22\tusers:(("sshd",pid=1,fd=3))',
        ])
        info = mod.parse_probe("devbox", sample)
        self.assertEqual(info["herdr_version"], "herdr 0.9.5")
        # Running session sorts first.
        self.assertEqual(info["herdr_sessions"][0]["name"], "omdroid")
        self.assertEqual(len(info["herdr_sessions"][0]["agents"]), 2)
        self.assertEqual(info["herdr_sessions"][0]["agents"][0]["state"], "waiting")
        self.assertEqual(info["tmux_sessions"][0]["name"], "legacy")
        dev_ports = [p for p in info["ports"] if mod.is_dev_port(p)]
        self.assertEqual([p["port"] for p in dev_ports], [5173, 8000])
        self.assertIn("1 wait, 1 work", mod.summarize_agents(info["agents"]))

    def test_agents_peek_hides_agent_not_idle_json_and_preserves_long_names_and_pane(self):
        herdr_stub = self.stubs / "herdr"
        herdr_stub.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  *"--source recent"*) echo \'{"error":{"code":"agent_not_idle"}}\'; exit 1 ;;\n'
            '  *"--source visible"*) echo "LIVE VISIBLE OUTPUT"; exit 0 ;;\n'
            'esac\n'
            "exit 1\n"
        )
        herdr_stub.chmod(0o755)

        r = subprocess.run(
            [sys.executable, str(AGENTS_BIN), "peek", "tablet", "herdr:omdroid:w1:p1"],
            env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("LIVE VISIBLE OUTPUT", r.stdout)
        self.assertNotIn("agent_not_idle", r.stdout)

        # Verify long box + session names never clip the pane ID (w12:p3).
        loader = importlib.machinery.SourceFileLoader("agents_mod", str(AGENTS_BIN))
        spec = importlib.util.spec_from_loader("agents_mod", loader)
        amod = importlib.util.module_from_spec(spec)
        loader.exec_module(amod)
        rec = {
            "box": "mac-mini-studio",
            "mux": "herdr",
            "session": "very-long-session-name",
            "pane": "w12:p3",
            "agent": "claude",
            "state": "waiting",
            "cwd": "/home/u/proj",
            "ts": 0,
            "summary": "Review",
        }
        rendered = amod.line(rec, color=False, box_w=16)
        self.assertIn("mac-mini-studio", rendered)
        self.assertIn("w12:p3", rendered)
        self.assertEqual(amod.format_status([rec], compact=True), "1?")

    def test_agents_local_herdr_discovery_and_confirm_gated_prompt(self):
        # Stub local `herdr` returning one running session with an agent.
        prompt_log = self.tmp / "prompt.log"
        herdr_stub = self.stubs / "herdr"
        herdr_stub.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "session" ] && [ "$2" = "list" ]; then\n'
            '  echo \'{"sessions":[{"name":"omdroid","running":true,"default":false}]}\'\n'
            "  exit 0\n"
            "fi\n"
            'if [ "$3" = "agent" ] && [ "$4" = "list" ]; then\n'
            '  echo \'{"result":{"agents":[{"agent":"claude","name":"pad7","pane_id":"w1:p1","agent_status":"done","cwd":"/home/u/proj","terminal_title_stripped":"Ready"}]}}\'\n'
            "  exit 0\n"
            "fi\n"
            'if [ "$3" = "agent" ] && [ "$4" = "prompt" ]; then\n'
            f'  echo "$*" >> {prompt_log}\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n"
        )
        herdr_stub.chmod(0o755)

        # Empty hosts file so agents only probes LOCAL tablet.
        empty_hosts = self.tmp / "empty-hosts"
        empty_hosts.write_text("")
        env = dict(self.env, BOXES_HOSTS=str(empty_hosts))

        r = subprocess.run([sys.executable, str(AGENTS_BIN), "json"],
                           env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        recs = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["box"], "tablet")
        self.assertEqual(recs[0]["mux"], "herdr")
        self.assertEqual(recs[0]["pane_id"], "herdr:omdroid:w1:p1")
        self.assertEqual(recs[0]["state"], "done")

        # Prompt without --yes in non-interactive mode (stdin closed) must be REFUSED.
        r_refused = subprocess.run(
            [sys.executable, str(AGENTS_BIN), "prompt", "tablet", "herdr:omdroid:w1:p1", "hello"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(r_refused.returncode, 0)
        self.assertFalse(prompt_log.exists())

        # Prompt with explicit --yes sends cleanly.
        r_ok = subprocess.run(
            [sys.executable, str(AGENTS_BIN), "prompt", "tablet", "herdr:omdroid:w1:p1", "hello", "--yes"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        self.assertIn("prompt w1:p1 hello", prompt_log.read_text())


if __name__ == "__main__":
    unittest.main()
