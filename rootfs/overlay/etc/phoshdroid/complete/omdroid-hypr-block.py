#!/usr/bin/env python3
"""Manage the Omdroid block in the user's Hyprland looknfeel.lua (R11 S4).

    omdroid-hypr-block.py apply|remove [--file PATH] [--block banners|perf]

Hyprland shows two start-up warning banners on every start: "hyprland-guiutils is missing"
and "launched without start-hyprland". Both have an option in the shipped binary
(misc:disable_hyprland_guiutils_check, misc:disable_watchdog_warning); the guest has neither
the package nor start-hyprland (proot has no systemd, the session script execs Hyprland
itself), so the warnings say nothing the owner can act on. The block sets the two options.

Same rules as the mobile-UI block next to it: one marked block appended to the user's file,
never a rewrite of their lines, removed whole by `remove`, idempotent. A missing file is left
missing (Hyprland then keeps its defaults and shows the banners).

`--block perf` manages a second, independent block (docs/fork/performance.md): variable frame
rate. The image's looknfeel.lua sets `debug.vfr = false`, which keeps Hyprland's render loop
running at the parent's frame rate with nothing on screen changing: on a Pad 7 that loop, and
cage, Xlorie and the proot tracer answering it, cost about a fifth of a core at idle. With the
damage-forwarding aquamarine (0003) the last frame of a change was measured to reach the X root
in 26 of 26 toast fades and layer open/close cycles, so the block turns VFR back on.
OMDROID_COMPLETE_VFR=0 removes it (the image's continuous loop again).
"""
import argparse
import os
import stat
import sys

BLOCKS = {}
BEGIN = "-- >>> omdroid complete >>>"
END = "-- <<< omdroid complete <<<"
BODY = [
    "-- Hyprland start-up warnings that cannot be acted on under proot (hyprland-guiutils is not",
    "-- in the guest, and the session script starts Hyprland itself). Written by",
    "-- /etc/phoshdroid/complete/session-start.sh; OMDROID_COMPLETE_BANNERS=0 removes it.",
    "hl.config({ misc = { disable_hyprland_guiutils_check = true, disable_watchdog_warning = true } })",
]
BLOCKS["banners"] = (BEGIN, END, BODY)
BLOCKS["perf"] = (
    "-- >>> omdroid perf >>>",
    "-- <<< omdroid perf <<<",
    [
        "-- Variable frame rate: no render loop while nothing changes (docs/fork/performance.md).",
        "-- Written by /etc/phoshdroid/complete/setup.sh; OMDROID_COMPLETE_VFR=0 removes it.",
        "-- Live revert: hyprctl dispatch 'hl.config({debug={vfr=false}})'",
        "hl.config({ debug = { vfr = true } })",
    ],
)


def strip(lines, BEGIN=BEGIN, END=END):
    out, skip = [], False
    for line in lines:
        if line == BEGIN:
            skip = True
            continue
        if line == END:
            skip = False
            continue
        if not skip:
            out.append(line)
    return out


def replace_in_place(lines, block):
    """Update the existing block in place so sibling blocks never ping-pong file order."""
    BEGIN, END = block[0], block[-1]
    out, skip, replaced = [], False, False
    for line in lines:
        if line == BEGIN:
            if not replaced:
                out.extend(block)
                replaced = True
            skip = True
            continue
        if line == END:
            skip = False
            continue
        if not skip:
            out.append(line)
    if not replaced:
        out.extend(block)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("verb", choices=["apply", "remove"])
    ap.add_argument("--file", default=os.path.join(os.environ.get("HOME", "/home/omarchy"), ".config/hypr/looknfeel.lua"))
    ap.add_argument("--block", choices=sorted(BLOCKS), default="banners")
    a = ap.parse_args()
    begin, end, body = BLOCKS[a.block]
    name = a.block
    try:
        with open(a.file, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        print("complete: %s: no %s, nothing to do" % (name, a.file))
        return 0
    lines = text.split("\n")
    had_nl = lines and lines[-1] == ""
    if had_nl:
        lines = lines[:-1]
    new = (replace_in_place(lines, [begin] + body + [end]) if a.verb == "apply"
           else strip(lines, begin, end))
    out = "\n".join(new) + ("\n" if had_nl or a.verb == "apply" else "")
    if out == text:
        print("complete: %s: block already %s" % (name, "current" if a.verb == "apply" else "absent"))
        return 0
    try:
        orig_mode = stat.S_IMODE(os.stat(a.file).st_mode)
    except OSError:
        orig_mode = None
    tmp = a.file + ".omdroid.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(out)
    if orig_mode is not None:
        try:
            os.chmod(tmp, orig_mode)
        except OSError:
            pass
    os.replace(tmp, a.file)
    print("complete: %s: block %s" % (name, "written" if a.verb == "apply" else "removed"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
