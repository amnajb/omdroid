#!/usr/bin/env python3
"""Host tests for systemd-free omdroid-reminder."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[3]
REMINDER_BIN = REPO / "rootfs/overlay/etc/phoshdroid/complete/bin/omdroid-reminder"


class OmdroidReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="omdroid-reminder-test-"))
        self.home = self.tmp / "home"
        self.stubs = self.tmp / "stubs"
        self.home.mkdir()
        self.stubs.mkdir()
        self.notify_log = self.tmp / "notify.log"
        notify = self.stubs / "omarchy-notification-send"
        notify.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {self.notify_log}\n")
        notify.chmod(0o755)
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.home / ".local/state"),
            "PATH": f"{self.stubs}:{os.environ.get('PATH', '')}",
        })

    def tearDown(self):
        # Ensure any test waiter is stopped before cleanup.
        self.run_cli("clear")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(REMINDER_BIN), *args],
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_schedule_show_json_cancel_and_clear(self):
        env = dict(self.env, OMDROID_REMINDER_NO_DAEMON="1")
        r1 = self.run_cli("15", "Check", "flight", "gate", env=env)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = self.run_cli("2h", "Stretch", env=env)
        self.assertEqual(r2.returncode, 0, r2.stderr)

        j = self.run_cli("show", "--json", env=env)
        self.assertEqual(j.returncode, 0, j.stderr)
        payload = json.loads(j.stdout)
        self.assertEqual(payload["count"], 2)
        self.assertTrue(payload["active"])
        self.assertEqual(payload["reminders"][0]["message"], "Check flight gate")
        self.assertEqual(payload["reminders"][0]["minutes"], 15)
        self.assertEqual(payload["reminders"][1]["minutes"], 120)

        c = self.run_cli("cancel", "1", env=env)
        self.assertEqual(c.returncode, 0, c.stderr)
        j2 = json.loads(self.run_cli("show", "--json", env=env).stdout)
        self.assertEqual(j2["count"], 1)
        self.assertEqual(j2["reminders"][0]["message"], "Stretch")

        clr = self.run_cli("clear", env=env)
        self.assertEqual(clr.returncode, 0, clr.stderr)
        j3 = json.loads(self.run_cli("show", "--json", env=env).stdout)
        self.assertEqual(j3["count"], 0)
        self.assertFalse(j3["active"])

    def test_waiter_fires_real_short_reminder_and_exits_cleanly(self):
        r = self.run_cli("1s", "Shinkansen boarding")
        self.assertEqual(r.returncode, 0, r.stderr)

        deadline = time.time() + 5.0
        fired = False
        while time.time() < deadline:
            if self.notify_log.is_file():
                text = self.notify_log.read_text(encoding="utf-8")
                if "Shinkansen boarding" in text and "Reminder " in text:
                    fired = True
                    break
            time.sleep(0.1)
        self.assertTrue(fired, f"Reminder did not fire. Log: {self.notify_log.read_text() if self.notify_log.is_file() else ''}")

        # Wait briefly for waiter to drain queue and unlink its PID file.
        pid_path = self.home / ".local/state/omdroid/reminder-waiter.pid"
        deadline = time.time() + 3.0
        while time.time() < deadline and pid_path.exists():
            time.sleep(0.1)
        self.assertFalse(pid_path.exists(), "Waiter PID file should be cleaned up once queue is empty")

    def test_interactive_picker_schedules_reminder(self):
        env = dict(self.env, OMDROID_REMINDER_NO_DAEMON="1")
        menu = self.stubs / "omarchy-menu-select"
        menu.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "prompt = sys.argv[1]\n"
            "if 'Remind me' in prompt:\n"
            "    print('10 minutes\\t10m')\n"
            "else:\n"
            "    print('Take a break\\tTake a break')\n"
        )
        menu.chmod(0o755)
        res = self.run_cli("-i", env=env)
        self.assertEqual(res.returncode, 0, res.stderr)
        j = json.loads(self.run_cli("show", "--json", env=env).stdout)
        self.assertEqual(j["count"], 1)
        self.assertEqual(j["reminders"][0]["minutes"], 10)
        self.assertEqual(j["reminders"][0]["message"], "Take a break")


if __name__ == "__main__":
    unittest.main()
