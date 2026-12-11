#!/usr/bin/env python3
"""Manage the Omdroid block in the Omarchy menu extension (R11 S4 + honest menus).

    omdroid-menu-ext.py apply|remove [--file PATH]

Omarchy reads ~/.config/omarchy/extensions/omarchy-menu.jsonc on top of its default menu:
an entry that reuses an id overrides the fields it names. Under proot the menu does NOT
evaluate `when:` guards (Menu.qml skips them when OMARCHY_PROOT=1), so every row is shown,
including PC/systemd/kernel rows that fail or mean nothing on an Android tablet.

Every high-use row is classified honestly:
  - Works under proot: left untouched.
  - Managed by Android (Wi-Fi, Bluetooth, Display/Night Light, Battery, Rotation, Volume,
    Timezone): routed through `omdroid-menu-action android <page>` so tapping opens the
    real Android settings screen.
  - Optional binary (hyprpicker, omdroid-sshd): wrapped in `omdroid-menu-action run-or-explain`
    so it runs when installed or explains cleanly when absent.
  - Dangerous or PC-only (full Arch updates, kernels, firmware, LUKS, BIOS, Hibernate,
    Docker DBs, Windows VM, laptop dGPU/lid/haptics, systemd-resolved DNS): either hidden
    (label-only, which MenuModel hides) or replaced with a clear explanation.

`install.gaming.*` and `remove.gaming.*` belong to `/etc/phoshdroid/gaming/bin/omdroid-gaming-menu.py`
and are never touched here.

The block is marked, key-level and reversible. Everything outside the markers is the
user's and is never touched; entries the user writes AFTER the block win (JSON keeps the
last duplicate key). `apply` replaces an older block with the current one, `remove` deletes
the block and nothing else. Both are idempotent.
"""
import argparse
import json
import os
import sys

BEGIN = "  // omdroid:begin managed by /etc/phoshdroid/complete (OMDROID_COMPLETE_MENU=0 removes it)"
END = "  // omdroid:end"


def row(icon, label, action, description=""):
    entry = {"icon": icon, "label": label, "action": action}
    if description:
        entry["description"] = description
    return json.dumps(entry, ensure_ascii=False)


def hidden(label):
    """No action, target, provider or children: MenuModel hides the row."""
    return json.dumps({"label": label}, ensure_ascii=False)


def android_row(icon, label, page, description="", title="", body=""):
    cmd = "omdroid-menu-action android %s" % page
    if title and body:
        cmd += " %s %s" % (json.dumps(title), json.dumps(body))
    return row(icon, label, cmd, description)


def explain_row(icon, label, title, body, description=""):
    cmd = "omdroid-menu-action explain %s %s" % (json.dumps(title), json.dumps(body))
    return row(icon, label, cmd, description)


def run_or_explain_row(icon, label, binary, title, body, command, description=""):
    cmd = "omdroid-menu-action run-or-explain %s %s %s -- %s" % (
        binary,
        json.dumps(title),
        json.dumps(body),
        command,
    )
    return row(icon, label, cmd, description)


# One entry per line. A reused id resets every field the entry does not name (normalizeItem
# fills the rest with empty strings), so a visible row repeats its icon and action; a hidden
# row carries a label only (no action: Menu hides an empty menu).
ENTRIES = [
    # --- System -----------------------------------------------------------------------
    ("system.screensaver", hidden("Screensaver")),
    ("system.lock", hidden("Lock")),
    ("system.suspend", row("\U000f04b2", "Back to Android", "omdroid-session home",
                           "Hands the screen back to Android; the desktop keeps running")),
    ("system.hibernate", hidden("Hibernate")),
    ("system.snapshots", run_or_explain_row(
        "\U000f006f", "Workspace Backup", "omdroid-backup",
        "Workspace Backup not installed",
        "Install contrib/pad7/backup/omdroid-backup to snapshot non-secret configs and projects to ~/Phone/Backups/Omdroid.",
        "omdroid-backup menu",
        "Snapshot and restore non-secret configs and projects to ~/Phone/Backups/Omdroid",
    )),
    ("system.snapshots.restore", hidden("Restore This Snapshot")),
    ("system.firmware", hidden("Reboot to BIOS")),
    ("system.logout", row("\U000f0343", "Logout", "omarchy-system-logout",
                          "Ends the desktop session")),
    ("system.reboot", row("\U000f0709", "Restart", "omarchy-system-reboot",
                          "Restarts the desktop session, not the tablet")),
    ("system.shutdown", row("\U000f0425", "Shutdown", "omarchy-system-shutdown",
                            "Ends the session and closes Omdroid, not the tablet")),

    # --- Trigger > Toggle -------------------------------------------------------------
    ("trigger.toggle.screensaver-on", hidden("Screensaver On")),
    ("trigger.toggle.screensaver-off", hidden("Screensaver Off")),
    ("trigger.toggle.crash-capture-on", hidden("Crash Capture On")),
    ("trigger.toggle.crash-capture-off", hidden("Crash Capture Off")),
    ("trigger.toggle.nightlight-on", android_row(
        "\U000f0335", "Display & Night Light (Android)", "display",
        "Opens Android display settings (hyprsunset is unavailable under proot)",
    )),
    ("trigger.toggle.nightlight-off", hidden("Nightlight Off")),
    ("trigger.clipboard-history", row(
        "\U000f0147", "Clipboard History", "omdroid-cliphist pick",
        "Search and re-copy recent guest and Android clipboard text or images",
    )),
    ("trigger.reminder.set", row(
        "\U000f088c", "Set Reminder", "omdroid-reminder -i",
        "Schedule a notification reminder without systemd",
    )),
    ("trigger.reminder.show", row(
        "\U000f088c", "Show Reminders", "omdroid-reminder show",
        "Show pending Omdroid reminders",
    )),
    ("trigger.reminder.clear", row(
        "\U000f088c", "Clear Reminders", "omdroid-reminder clear",
        "Cancel all pending reminders",
    )),

    # --- Trigger > Capture (keep screenshot/screenrecord/text/qr intact) --------------
    ("trigger.capture.color", run_or_explain_row(
        "\U000f020b", "Color", "hyprpicker",
        "Color picker unavailable",
        "hyprpicker is not installed in this Omdroid image.",
        "sh -c 'pkill hyprpicker || hyprpicker -a'",
        "Pick a color from the screen when hyprpicker is installed",
    )),
    ("trigger.capture.screenrecord.webcam", hidden("With desktop + microphone audio + webcam")),

    # --- Trigger > Share (Android ~/Phone + clipboard image handoff, no localsend) ----
    ("trigger.share.clipboard", row(
        "\U000f014c", "Share Clipboard to Android", "omdroid-share clipboard",
        "Saves a copied guest image to Android Pictures/Omdroid (text already syncs live)",
    )),
    ("trigger.share.file", row(
        "\U000f0214", "Export File to Android (~/Phone)", "omdroid-share file",
        "Copies a guest file to Phone/Download/Omdroid with Unicode filename fidelity",
    )),
    ("trigger.share.folder", row(
        "\U000f02e9", "Paste Android Image to Clipboard", "omdroid-share image-in",
        "Loads the latest Android screenshot or photo onto the guest clipboard (Ctrl+V)",
    )),
    ("trigger.share.receive", row(
        "\U000f01da", "Import File from Android (~/Phone)", "omdroid-share import",
        "Picks a file from ~/Phone and copies it into ~/Downloads/From-Android",
    )),

    # --- Trigger > Hardware (PC/laptop toggles -> real Android settings) --------------
    ("trigger.hardware.laptop-display-on", android_row(
        "\U000f0379", "Display Settings (Android)", "display",
        "Brightness, refresh rate, and night light in Android",
    )),
    ("trigger.hardware.laptop-display-off", hidden("Laptop Display Off")),
    ("trigger.hardware.mirror-display-on", hidden("Mirror Display On")),
    ("trigger.hardware.mirror-display-off", hidden("Mirror Display Off")),
    ("trigger.hardware.hybrid-gpu-on", hidden("Switch to dGPU")),
    ("trigger.hardware.hybrid-gpu-off", hidden("Switch to iGPU")),
    ("trigger.hardware.touchpad-on", android_row(
        "\U000f0079", "Battery & Power (Android)", "battery",
        "Android battery saver and power management",
    )),
    ("trigger.hardware.touchpad-off", hidden("Disable Touchpad")),
    ("trigger.hardware.touchpad-haptics", hidden("Touchpad Haptics")),
    ("trigger.hardware.touchpad-haptics.low", hidden("low")),
    ("trigger.hardware.touchpad-haptics.mid", hidden("mid")),
    ("trigger.hardware.touchpad-haptics.high", hidden("high")),
    ("trigger.hardware.touchscreen-on", android_row(
        "\U000f01b5", "Rotation Settings (Android)", "rotation",
        "Android auto-rotate and orientation controls",
    )),
    ("trigger.hardware.touchscreen-off", hidden("Disable Touchscreen")),

    # --- Setup ------------------------------------------------------------------------
    ("setup.default.dictation", hidden("Dictation")),
    ("setup.default.dictation.hex", hidden("Hex")),
    ("setup.default.dictation.superwhisper", hidden("Superwhisper")),
    ("setup.default.dictation.voxtype", hidden("Voxtype")),
    ("setup.config.hyprsunset", hidden("Hyprsunset")),
    ("setup.security.fingerprint", hidden("Fingerprint")),
    ("setup.security.fido2", hidden("Fido2")),
    ("setup.security.sudoless-docker", hidden("Sudoless Docker")),
    ("setup.security.passwordless-sudo", hidden("Passwordless Sudo")),
    ("setup.security.passwordless-login", hidden("Passwordless Login")),
    ("setup.security.secure-boot", hidden("Secure Boot")),
    ("setup.security.sshd", run_or_explain_row(
        "\U000f08c0", "SSH Server (omdroid-sshd)", "omdroid-sshd",
        "omdroid-sshd not installed",
        "Use contrib/pad7/sshd/omdroid-sshd for an unprivileged key-only SSH server on port 8022.",
        "omarchy-launch-floating-terminal-with-presentation omdroid-sshd status",
        "Key-only unprivileged SSH server for Omdroid",
    )),
    ("setup.region.timezone", android_row(
        "\U000f0954", "Timezone (Android)", "settings",
        "Omdroid inherits Android's timezone on session start",
        "Timezone", "Change timezone in Android Settings; Omdroid picks it up at startup.",
    )),
    ("setup.network.dns", hidden("DNS")),
    ("setup.network.dns.dhcp", hidden("DHCP")),
    ("setup.network.dns.cloudflare", hidden("Cloudflare")),
    ("setup.network.dns.google", hidden("Google")),
    ("setup.network.dns.alidns", hidden("AliDNS")),
    ("setup.network.dns.custom", hidden("Custom")),
    ("setup.network.hostname", android_row(
        "\U000f05a9", "Wi-Fi & Network (Android)", "wifi",
        "Manage Wi-Fi networks and VPN in Android",
    )),
    ("setup.network.qr", android_row(
        "\U000f00af", "Bluetooth (Android)", "bluetooth",
        "Pair and manage Bluetooth devices in Android",
    )),

    # --- Update (prevent broken systemd/kernel/full-upgrade actions) ------------------
    ("update.omarchy", explain_row(
        "\U000f06b0", "Update Omdroid (APK)",
        "Updates come through the Omdroid APK",
        "Never run pacman -Syu inside proot: full Arch upgrades break the pinned Hyprland/Mesa graphics ABI. Install a newer Omdroid APK instead.",
        "Desktop updates ship with the Omdroid APK to keep the pinned graphics ABI intact",
    )),
    ("update.channel", hidden("Channel")),
    ("update.channel.stable", hidden("Stable")),
    ("update.channel.rc", hidden("RC")),
    ("update.channel.edge", hidden("Edge")),
    ("update.channel.dev", hidden("Dev")),
    ("update.kernel", hidden("Kernel")),
    ("update.firmware", hidden("Firmware")),
    ("update.password", hidden("Password")),
    ("update.time", hidden("Time")),
    ("update.process.hyprsunset", hidden("Hyprsunset")),
    ("update.config.hyprsunset", hidden("Hyprsunset")),
    ("update.hardware.audio", android_row(
        "\U000f057e", "Audio & Volume (Android)", "volume",
        "Android media volume and audio routes",
    )),
    ("update.hardware.wifi", android_row(
        "\U000f05a9", "Wi-Fi (Android)", "wifi",
        "Android Wi-Fi settings",
    )),
    ("update.hardware.bluetooth", android_row(
        "\U000f00af", "Bluetooth (Android)", "bluetooth",
        "Android Bluetooth settings",
    )),
    ("update.hardware.trackpad", hidden("Trackpad")),

    # --- Install / Remove (PC/kernel/namespace-only entries; gaming left to gaming menu)
    ("install.windows", explain_row(
        "\U000f05b3", "Windows VM (unavailable)",
        "Windows VM requires KVM",
        "Unrooted Android proot has no KVM virtualization. Stream a Windows PC over Tailscale or use an Android runner.",
        "No KVM virtualization under Android proot",
    )),
    ("install.development.docker-dbs", explain_row(
        "\U000f0868", "Docker DB (unavailable)",
        "Docker requires Linux namespaces",
        "Unrooted Android proot has no cgroups or container namespaces. Run SQLite locally or connect to databases on a remote Linux host over Tailscale.",
        "No Docker daemon under Android proot",
    )),
    ("install.service.tailscale", explain_row(
        "\U000f05a9", "Tailscale (use Android app)",
        "Use the Android Tailscale app",
        "Install Tailscale from Android; the guest automatically routes through Android's VPN without needing a Linux tailscaled daemon.",
        "Guest traffic routes through the Android Tailscale VPN automatically",
    )),
    ("install.service.1password", explain_row(
        "\U000f0306", "1Password (use Android app)",
        "1Password desktop is x86_64-only",
        "Use the Android 1Password app or browser extension; no native Arch ARM64 desktop package exists.",
        "Use Android 1Password or the browser extension",
    )),
    ("install.service.dropbox", explain_row(
        "\U000f01f0", "Dropbox (unavailable)",
        "Dropbox daemon is x86_64-only",
        "Use the Android Dropbox app or ~/Phone shared storage.",
        "No Linux ARM64 Dropbox package",
    )),
    ("install.service.signal", explain_row(
        "\U000f0361", "Signal (use Android app)",
        "Signal Desktop has no Arch ARM64 build",
        "Use the native Android Signal app.",
        "Use the Android Signal app",
    )),
    ("remove.windows", hidden("Windows")),
    ("remove.dictation", hidden("Dictation")),
    ("remove.dictation.hex", hidden("Hex")),
    ("remove.dictation.superwhisper", hidden("Superwhisper")),
    ("remove.dictation.voxtype", hidden("Voxtype")),
    ("remove.security.fingerprint", hidden("Fingerprint")),
    ("remove.security.fido2", hidden("Fido2")),
    ("remove.security.sudoless-docker", hidden("Sudoless Docker")),
]


def block_lines():
    out = [BEGIN]
    for key, value in ENTRIES:
        out.append('  "%s": %s,' % (key, value))
    out.append(END)
    return out


def split_block(lines):
    """(before, after) around an existing block, or None when there is none."""
    start = end = None
    for i, line in enumerate(lines):
        if line.strip().startswith("// omdroid:begin"):
            start = i
        elif line.strip().startswith("// omdroid:end") and start is not None:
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
        return "created %s with the Omdroid block" % path
    lines = text.split("\n")
    found = split_block(lines)
    if found:
        before, after = found
        new = before + block_lines() + after
    else:
        # Insert right after the first line that opens the object.
        for i, line in enumerate(lines):
            if line.strip() == "{" or line.rstrip().endswith("{") and not line.strip().startswith("//"):
                new = lines[: i + 1] + block_lines() + lines[i + 1:]
                break
        else:
            return "left %s alone: no opening brace found" % path
    if new == lines:
        return "menu block already current"
    write(path, "\n".join(new))
    return "menu block written"


def remove(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except FileNotFoundError:
        return "no menu extension file"
    found = split_block(lines)
    if not found:
        return "no Omdroid menu block to remove"
    before, after = found
    write(path, "\n".join(before + after))
    return "menu block removed"


def write(path, text):
    tmp = path + ".omdroid.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("verb", choices=["apply", "remove"])
    ap.add_argument("--file", default=os.path.join(os.environ.get("HOME", "/home/omarchy"),
                                                    ".config/omarchy/extensions/omarchy-menu.jsonc"))
    args = ap.parse_args()
    print("complete: menu: " + (apply(args.file) if args.verb == "apply" else remove(args.file)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
