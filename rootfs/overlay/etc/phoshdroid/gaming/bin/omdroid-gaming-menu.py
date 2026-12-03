#!/usr/bin/env python3
"""Manage the Omdroid gaming block in the Omarchy menu extension.

    omdroid-gaming-menu.py apply|remove|show [--file PATH]

Omarchy's Install > Gaming and Remove > Gaming menus assume a PC: pacman packages, x86
launchers, kernel modules for controllers. On Omdroid (proot inside an Android app) each row
is pointed at what works here, and the rows that cannot work are folded into one that says so.

  Install > Gaming
    RetroArch                 user-level libretro build (omdroid-install-gaming-retroarch)
    RetroArch Game Launcher   omdroid-games-retro-install
    RetroArch (Android app)   the native app: full GPU speed and controllers
    Game Vibes                unchanged (Omarchy's own web games)
    GeForce NOW, Xbox Cloud Gaming, Steam Link, Moonlight
                              open the Android app (hardware video decode, controllers)
    Xbox Cloud Gaming (web)   Omarchy's own web app, kept for touch and keyboard titles
    Controllers               Android's Bluetooth page and where controllers stand
    Windows games             explains Steam, Lutris, Heroic, Battle.net, and the alternatives
    Gaming check              omdroid-gaming probe in a terminal
    hidden: Minecraft, Battle.net, Lutris, Heroic (x86 only), Gaming Tools (DRM/root)
  Remove > Gaming
    RetroArch, Xbox Cloud Gaming (web), Game Vibes Game; the rest is hidden

The file is ~/.config/omarchy/extensions/omarchy-menu.jsonc, which Omarchy overlays on its
default menu: an entry that reuses an id replaces that row (every field: a row is rebuilt from
the entry alone), and a row left with no action and no children is not shown. The block is
marked and reversible, like the System block of /etc/phoshdroid/complete/omdroid-menu-ext.py,
and uses its own markers so the two never touch each other's lines. Everything outside the
markers is the user's; entries written after the block win.
"""
import argparse
import json
import os
import sys

BEGIN = "  // omdroid-gaming:begin managed by omdroid-gaming-menu.py (remove: omdroid-gaming-menu.py remove)"
END = "  // omdroid-gaming:end"

TERM = "omarchy-launch-floating-terminal-with-presentation "
RA = "$HOME/.local/share/omdroid-gaming/retroarch/retroarch"
XBOX_WEB = '[[ -f "$HOME/.local/share/applications/Xbox Cloud Gaming.desktop" ]]'

GAMEPAD = ""
RETRO = "\U000f0bc9"
ANDROID = "\U000f0032"


def row(icon, label, action, description="", **guards):
    entry = {"icon": icon, "label": label}
    if description:
        entry["description"] = description
    entry.update(guards)
    entry["action"] = action
    return entry


def hidden(label):
    """No action and no children: the menu does not show the row."""
    return {"label": label}


ENTRIES = [
    # Install > Gaming
    ("install.gaming.steam", row("", "Steam Link", "omdroid-gaming android-app steam-link",
                                 "Stream Steam from one of your PCs (Android app)")),
    ("install.gaming.retroarch", row(RETRO, "RetroArch", TERM + "omdroid-install-gaming-retroarch",
                                     "Retro consoles in the desktop, no system packages",
                                     disabled="[[ -x %s ]]" % RA)),
    ("install.gaming.retro-launcher", row(RETRO, "RetroArch Game Launcher", "omdroid-games-retro-install",
                                          "Give one game its own launcher entry")),
    ("install.gaming.retroarch-android", row(ANDROID, "RetroArch (Android app)", "omdroid-gaming android-app retroarch",
                                             "Full GPU speed and controllers; shares ~/Games through Android storage")),
    ("install.gaming.minecraft", hidden("Minecraft")),
    ("install.gaming.geforce-now", row("\U000f08b9", "NVIDIA GeForce NOW", "omdroid-gaming android-app geforce-now",
                                       "Opens the Android app")),
    ("install.gaming.xbox-cloud", row("", "Xbox Cloud Gaming", "omdroid-gaming android-app xbox",
                                      "Opens the Android app")),
    ("install.gaming.xbox-cloud-web", row("", "Xbox Cloud Gaming (web)", TERM + "omarchy-install-gaming-xbox-cloud",
                                          "Desktop web app: touch or keyboard titles, no controller",
                                          disabled=XBOX_WEB)),
    ("install.gaming.xbox-controllers", row("\U000f00af", "Controllers", "omdroid-gaming controllers",
                                            "Pair in Android; what works with a controller here")),
    ("install.gaming.moonlight", row("\U000f0594", "Moonlight", "omdroid-gaming android-app moonlight",
                                     "Stream from a PC running Sunshine (Android app)")),
    ("install.gaming.battlenet", hidden("Battle.net")),
    ("install.gaming.lutris", hidden("Lutris")),
    ("install.gaming.heroic", hidden("Heroic (Epic Games)")),
    # MangoHud, Gamescope, GameMode: pacman installs that need DRM/KMS or root; never here.
    ("install.gaming.tools", hidden("Gaming Tools")),
    ("install.gaming.windows-games", row("\U000f05b3", "Windows games", "omdroid-gaming explain windows-games",
                                         "Steam, Lutris, Heroic and Battle.net: why not, and what to use")),
    ("install.gaming.check", row("\U000f04c5", "Gaming check", TERM + "omdroid-gaming probe",
                                 "What this session can do: GPU, Vulkan, input, audio")),
    # Remove > Gaming
    ("remove.gaming.steam", hidden("Steam")),
    ("remove.gaming.retroarch", row(GAMEPAD, "RetroArch", TERM + "omdroid-install-gaming-retroarch --remove",
                                    when="[[ -x %s ]]" % RA)),
    ("remove.gaming.minecraft", hidden("Minecraft")),
    ("remove.gaming.geforce-now", hidden("NVIDIA GeForce NOW")),
    ("remove.gaming.xbox-cloud", row("", "Xbox Cloud Gaming (web)", TERM + "omarchy-remove-gaming-xbox-cloud",
                                     when=XBOX_WEB)),
    ("remove.gaming.xbox-controllers", hidden("Xbox Controllers")),
    ("remove.gaming.moonlight", hidden("Moonlight")),
    ("remove.gaming.battlenet", hidden("Battle.net")),
    ("remove.gaming.lutris", hidden("Lutris")),
    ("remove.gaming.heroic", hidden("Heroic (Epic Games)")),
]


def block_lines():
    out = [BEGIN]
    for key, value in ENTRIES:
        out.append("  %s: %s," % (json.dumps(key), json.dumps(value, ensure_ascii=False, separators=(",", ":"))))
    out.append(END)
    return out


def split_block(lines):
    """(before, after) around an existing block, or None when there is none."""
    start = end = None
    for i, line in enumerate(lines):
        if line.strip().startswith("// omdroid-gaming:begin"):
            start = i
        elif line.strip().startswith("// omdroid-gaming:end") and start is not None:
            end = i
            break
    if start is None or end is None:
        return None
    return lines[:start], lines[end + 1:]


def apply(path):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write(path, "\n".join(["{"] + block_lines() + ["}"]) + "\n")
        return "created %s with the gaming block" % path
    lines = text.split("\n")
    found = split_block(lines)
    if found:
        before, after = found
        new = before + block_lines() + after
    else:
        # Right after the line that opens the object, whole-line comments aside.
        for i, line in enumerate(lines):
            if line.strip() == "{":
                new = lines[: i + 1] + block_lines() + lines[i + 1:]
                break
        else:
            return "left %s alone: no opening brace on a line of its own" % path
    if new == lines:
        return "gaming block already current"
    write(path, "\n".join(new))
    return "gaming block written"


def remove(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except FileNotFoundError:
        return "no menu extension file"
    found = split_block(lines)
    if not found:
        return "no gaming block to remove"
    before, after = found
    write(path, "\n".join(before + after))
    return "gaming block removed"


def write(path, text):
    tmp = path + ".omdroid-gaming.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("verb", choices=["apply", "remove", "show"])
    ap.add_argument("--file", default=os.path.join(os.environ.get("HOME", "/home/omarchy"),
                                                    ".config/omarchy/extensions/omarchy-menu.jsonc"))
    args = ap.parse_args()
    if args.verb == "show":
        print("\n".join(block_lines()))
        return 0
    print("gaming: menu: " + (apply(args.file) if args.verb == "apply" else remove(args.file)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
