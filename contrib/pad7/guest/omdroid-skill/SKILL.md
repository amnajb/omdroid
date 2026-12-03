---
name: omdroid
description: Rules for changing this Omarchy install, which runs as Omdroid (Arch Linux ARM under proot inside an Android app on a tablet). Read before installing packages, editing Omarchy/Hyprland config, touching services, networking, or power. Overrides anything in the `omarchy` skill that assumes a real Arch machine.
---

# Omdroid: Omarchy inside an Android app

This is not a bare-metal Arch install. Omarchy runs under **proot** inside the Android app
`com.phoshdroid.app` (Omdroid). Display chain: Android surface → Termux:X11 (Xlorie) → cage →
Hyprland (custom build in `/opt/omarchy-android`) → Omarchy Quickshell. Read the `omarchy` skill
for how Omarchy itself is organised, then apply these overrides.

## Hard rules

- **Never full-upgrade.** No `pacman -Syu`, `yay -Syu`, bare `yay`, `yay -u`. The Hyprland,
  aquamarine and Mesa builds in `/opt/omarchy-android` are pinned against the image's libraries;
  a full upgrade has broken the desktop before (`libhyprgraphics.so.4` gone) and the only repair
  is a fresh guest. The shims refuse these; do not override with `OMDROID_ALLOW_UPGRADE=1`.
- Prefer **user-level, self-contained binaries** in `~/.local/bin` (static/musl releases, `mise`
  for language runtimes, `uv` for Python, `npm -g` via mise's node) over `pacman -S`. A
  `pacman -S <pkg>` may pull newer shared libraries (partial upgrade); only do it for leaf
  packages, with `--needed`, and check what it would upgrade first (`pacman -S --print`).
- **Do not edit `/usr/share/omarchy`.** An APK update replaces that tree wholesale. Make changes
  in user config: `~/.config/hypr/*.lua` (Hyprland config here is **Lua**, e.g.
  `~/.config/hypr/autostart.lua` uses `hl.on("hyprland.start", ...)` + `hl.exec_cmd(...)`),
  `~/.config/omarchy/`, `~/.config/omdroid/session.env` (key=value, sourced with `set -a` before
  the session starts), `~/.local/bin`.
- `/etc/phoshdroid/**` belongs to the app and is resynced on update; don't edit it.

## What is different

- **No systemd.** `systemctl` is a shim; user units don't run. Start long-lived helpers from
  `~/.config/hypr/autostart.lua` or a script launched there (background it, keep it light).
- **sudo** is a fake-root broker: works for file ownership/pacman, not for kernel things
  (no modules, no mounts, no sysctl, no iptables, no raw sockets, no /dev access beyond binds).
- **Networking, Wi-Fi, Bluetooth, power, brightness, suspend** are owned by Android. Change them on
  the Android side. Reboot/shutdown/lock entries are shims.
- **Tailscale** runs as the Android Tailscale app (VPN), which already covers all guest traffic.
  Do not install or run `tailscaled` in the guest (no TUN). Tailnet IPs (100.x) work directly.
  `/etc/resolv.conf` is rewritten by the app at every launch; `~/.local/bin/omdroid-dns-watch`
  (started from autostart.lua) adds MagicDNS `100.100.100.100` while Tailscale answers.
- **Docker/podman/VMs/eBPF do not work** (no namespaces/cgroups under proot). Use remote hosts
  over Tailscale/SSH for containers.
- **Android storage** is at `~/Phone` when the app has all-files access.
- Everything runs through ptrace (proot), so process-heavy work (big builds, `find /`, huge
  `npm install`) is noticeably slower than native; prefer targeted commands.

## Applying changes

- Hyprland config: `hyprctl reload` (only touches the nested Hyprland).
- Quickshell/bar: `omarchy-restart-shell` if present, else relaunch via `omarchy-launch-shell`.
- Session-level changes (`session.env`, autostart): restart the Omdroid app from Android
  (force-stop + reopen), which restarts the whole guest session.
- After a change, verify it, and if the desktop does not come back, revert the user config you
  touched — never "fix" by upgrading packages.

## Remote Linux boxes

`boxes` (Super+Shift+R, or "Boxes" in the launcher) opens SSH sessions to the user's tailnet
machines: one tiled terminal per box (`box: <name> · <session>`), attached directly to one of the box's
own tmux sessions (picker when several, `boxes <box>:<session>`; never nested tmux), auto-reconnecting after sleep/Wi-Fi drops. Hosts live in `~/.config/boxes/hosts`
(`boxes add <name> <user>`, `boxes key <name>`, `boxes ls`); `~/.ssh/config.d/boxes` is generated.
SSH uses tailnet IPs; no ControlMaster (its sockets do not work under proot). Heavy builds/containers belong
on a box, not on the tablet.

Alerts: `boxes hooks install <box>` (or `--local`) installs `boxes-hook` on the box; when
Claude Code/codex there finishes, needs input or fails, a toast appears top-right on the tablet
and a click focuses that box's window (escape sequence OSC 777 through tmux/ssh to foot, which
runs `boxes-toast`; foot side set up by `boxes-foot-setup`). `cmd; boxes-done "text"` announces
any long command. Do not hand-edit the marked `boxes hooks` / `boxes notifications` blocks.

Companions, all in `~/.local/bin`:
- `agents` (Super+Shift+J): every Claude/codex session across boxes with state
  (running/waiting/done), live pane preview, Enter jumps to it. `agents ls` for plain text.
- `peek` (Super+Shift+L): pick a listening port on a box and open it as a local app window
  (ssh tunnel to `http://localhost:<port>`). `peek ls`, `peek stop`.
- `mq` (Super+Shift+K; Super+N = quick spark): MarQo attention list, approvals waiting,
  capture ideas. Token in `~/.config/mq/config` (600), set with `mq login`; never print it.
