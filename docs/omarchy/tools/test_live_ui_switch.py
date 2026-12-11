#!/usr/bin/env python3
"""Host tests for Item 8: live in-place Quickshell mobile <-> desktop switching."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[3]
WATCH_PY = REPO / "rootfs/overlay/etc/phoshdroid/omarchy-watch.py"


def load_watch():
    spec = importlib.util.spec_from_file_location("omarchy_watch_live_test", str(WATCH_PY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_state(mode="desktop", stale_mobile=False):
    surf = {
        "omarchy-background": {"w": 1600, "h": 1068},
        "omarchy-bar": {"w": 1600, "h": 44 if mode == "mobile" else 26},
    }
    if mode == "mobile" or stale_mobile:
        surf["omamobile-dock"] = {"w": 600, "h": 64}
    return {
        "missing": None,
        "root": (3200, 2136),
        "target": (3200, 2136),
        "mon": (3200, 2136),
        "scale": 2.0,
        "hz": 120.0,
        "transform": 0,
        "logical": (1600, 1068),
        "workspace": "1",
        "surf": surf,
        "bg": surf["omarchy-background"],
        "bar": surf["omarchy-bar"],
        "mon_is_root": True,
        "layers_ok": True,
        "layers_exact": True,
        "bg_ok": True,
        "bar_ok": True,
    }


class LiveUiSwitchTest(unittest.TestCase):
    def setUp(self):
        self.w = load_watch()
        self.w.ACT = True
        self.w.LIVE_UI_SWITCH = True
        self.w.LIVE_SWITCH_SETTLE_S = 0.05
        self.w.RELAYOUT = True
        self.w.ACT_TIMES[:] = []
        self.w.PENDING_RESTART[:] = []
        self.calls = []
        self.w.run_script = lambda path, label: (self.calls.append(label), f"{label} rc=0")[1]
        self.w.wanted_scale = lambda: 2.0
        self.w.signature = lambda: "sig123"
        self.w.reload_config = lambda sig: (self.calls.append("reload_config"), "hyprctl reload rc=0")[1]
        self.w.relayout_layers = lambda st, sig=None: (self.calls.append("relayout"), "relayout ok")[1]
        self.w.act = lambda: (self.calls.append("restart_shell"), "omarchy-restart-shell rc=0")[1]

    def test_live_switch_keeps_quickshell_alive_without_restart(self):
        self.w.shell_ipc = lambda *a, **kw: (self.calls.append(("ipc", a)), (True, "ok"))[1]
        self.w.evaluate = lambda: make_state("desktop", stale_mobile=False)
        out = self.w.switch_ui("desktop", st=make_state("mobile"))
        self.assertIn("quickshell kept alive", out)
        self.assertNotIn("restart_shell", self.calls)
        self.assertIn(("ipc", ("shell", "rescanPlugins")), self.calls)
        self.assertIn(("ipc", ("shell", "reloadConfig")), self.calls)
        self.assertIn("reload_config", self.calls)

    def test_live_switch_to_mobile_verifies_bottom_layer_without_restart(self):
        self.w.shell_ipc = lambda *a, **kw: (self.calls.append(("ipc", a)), (True, "ok"))[1]
        self.w.evaluate = lambda: make_state("mobile")
        out = self.w.switch_ui("mobile", st=make_state("desktop"))
        self.assertIn("quickshell kept alive", out)
        self.assertNotIn("restart_shell", self.calls)

    def test_live_switch_falls_back_to_restart_if_stale_mobile_layers_remain(self):
        self.w.shell_ipc = lambda *a, **kw: (self.calls.append(("ipc", a)), (True, "ok"))[1]
        states = [make_state("desktop", stale_mobile=True)]
        self.w.evaluate = lambda: states[0]
        # Once restart_shell runs, clear stale mobile layers so settle() succeeds.
        def fake_act():
            self.calls.append("restart_shell")
            states[0] = make_state("desktop", stale_mobile=False)
            return "omarchy-restart-shell rc=0"
        self.w.act = fake_act
        out = self.w.switch_ui("desktop", st=make_state("mobile"))
        self.assertIn("live switch did not settle", out)
        self.assertIn("restart_shell", self.calls)

    def test_live_switch_falls_back_to_restart_on_ipc_failure(self):
        self.w.shell_ipc = lambda *a, **kw: (False, "omarchy-shell missing")
        self.w.evaluate = lambda: make_state("desktop")
        out = self.w.switch_ui("desktop", st=make_state("mobile"))
        self.assertIn("live switch skipped", out)
        self.assertIn("restart_shell", self.calls)

    def test_opt_out_env_uses_classic_restart_path(self):
        self.w.LIVE_UI_SWITCH = False
        self.w.shell_ipc = lambda *a, **kw: self.fail("shell_ipc must not run when LIVE_UI_SWITCH=False")
        self.w.evaluate = lambda: make_state("desktop")
        out = self.w.switch_ui("desktop", st=make_state("mobile"))
        self.assertIn("restart_shell", self.calls)
        self.assertIn("layers fit again", out)

    def test_undock_debounce_absorbs_bt_sleep_but_allows_explicit_pin_and_dock(self):
        # Transient desktop -> mobile from host (not pinned) is held for debounce_s.
        mode, since, note = self.w.resolve_debounced_mode("desktop", "mobile", False, 100.0, None, 120.0)
        self.assertEqual(mode, "desktop")
        self.assertEqual(since, 100.0)
        self.assertIn("pending", note)

        # Still within 120s window: stays desktop.
        mode, since, note = self.w.resolve_debounced_mode("desktop", "mobile", False, 160.0, since, 120.0)
        self.assertEqual(mode, "desktop")
        self.assertEqual(since, 100.0)
        self.assertIsNone(note)

        # BT mouse wakes up before 120s: cancels cleanly with zero switch!
        mode, since, note = self.w.resolve_debounced_mode("desktop", "desktop", False, 175.0, since, 120.0)
        self.assertEqual(mode, "desktop")
        self.assertIsNone(since)
        self.assertIn("cancelled", note)

        # Continuous mobile past 120s: switches to mobile.
        mode, since, _ = self.w.resolve_debounced_mode("desktop", "mobile", False, 200.0, None, 120.0)
        mode, since, _ = self.w.resolve_debounced_mode("desktop", "mobile", False, 321.0, since, 120.0)
        self.assertEqual(mode, "mobile")
        self.assertIsNone(since)

        # Explicit user pin to mobile switches IMMEDIATELY (no debounce).
        mode, since, _ = self.w.resolve_debounced_mode("desktop", "mobile", True, 400.0, None, 120.0)
        self.assertEqual(mode, "mobile")
        self.assertIsNone(since)

        # Docking (mobile -> desktop) always switches IMMEDIATELY.
        mode, since, _ = self.w.resolve_debounced_mode("mobile", "desktop", False, 405.0, None, 120.0)
        self.assertEqual(mode, "desktop")
        self.assertIsNone(since)


if __name__ == "__main__":
    unittest.main()
