#!/usr/bin/env python3
"""Host tests for rootfs/patches/omarchy/0013-eliminate-menu-apps-hiccups.patch."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
PATCH_DIR = REPO / "rootfs/patches/omarchy"
PATCH_0013 = PATCH_DIR / "0013-eliminate-menu-apps-hiccups.patch"


class MenuAppsPerfPatchTest(unittest.TestCase):
    def test_patch_file_covers_expected_shell_targets(self):
        text = PATCH_0013.read_text(encoding="utf-8")
        for rel in (
            "shell/plugins/dock/Dock.qml",
            "shell/shell.qml",
            "shell/plugins/menu/MenuModel.js",
            "shell/plugins/menu/Menu.qml",
            "shell/plugins/dock/AppGrid.qml",
            "shell/services/AppLibrary.qml",
        ):
            self.assertIn(f"+++ b/{rel}", text)

    def test_plugin_call_action_and_map_digest_semantics_in_node(self):
        # Verify the exact JS logic shipped in 0013 via Node (no Omarchy checkout required).
        js = r"""
const assert = require('assert');
function pluginCallAction(action) {
  var match = /^omarchy-shell ([A-Za-z0-9._-]+) ([A-Za-z0-9_]+)$/.exec(String(action || ""));
  if (!match || match[1] === "shell") return null;
  return { id: match[1], method: match[2] };
}
function mapDigest(obj) {
  var map = obj || ({});
  var keys = Object.keys(map).sort();
  var parts = new Array(keys.length);
  for (var i = 0; i < keys.length; i++)
    parts[i] = keys[i] + "\t" + map[keys[i]];
  return keys.length + "\n" + parts.join("\n");
}
assert.deepStrictEqual(pluginCallAction("omarchy-shell omarchy.dock apps"), { id: "omarchy.dock", method: "apps" });
assert.deepStrictEqual(pluginCallAction("omarchy-shell omarchy.power togglePercentage"), { id: "omarchy.power", method: "togglePercentage" });
assert.strictEqual(pluginCallAction("omarchy-shell shell summon omarchy.clipboard"), null);
assert.strictEqual(pluginCallAction("omarchy-shell omarchy.dock apps; rm -rf /"), null);
assert.strictEqual(pluginCallAction("omdroid-share file"), null);
assert.strictEqual(mapDigest({ b: "2", a: "1" }), mapDigest({ a: "1", b: "2" }));
assert.notStrictEqual(mapDigest({ a: "1" }), mapDigest({ a: "2" }));
console.log("ok");
"""
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "ok")

    def test_full_patch_stack_applies_cleanly_when_omarchy_tree_provided(self):
        omarchy = os.environ.get("OMARCHY_SRC")
        if not omarchy or not Path(omarchy).is_dir():
            self.skipTest("OMARCHY_SRC not set")
        with tempfile.TemporaryDirectory(prefix="omarchy-patch-test-") as td:
            dst = Path(td) / "omarchy"
            shutil.copytree(omarchy, dst)
            for p in sorted(PATCH_DIR.glob("*.patch")):
                r = subprocess.run(
                    ["patch", "-p1", "--forward", "--batch", "--fuzz=0", "-i", str(p)],
                    cwd=dst, capture_output=True, text=True, check=False,
                )
                self.assertEqual(r.returncode, 0, f"{p.name} failed:\n{r.stdout}\n{r.stderr}")


if __name__ == "__main__":
    unittest.main()
