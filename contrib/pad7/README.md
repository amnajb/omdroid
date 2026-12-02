# contrib/pad7 — personal Omdroid setup for a Xiaomi Pad 7 (HyperOS 2, Android 15)

Live-applied extras that are not (yet) part of the APK build. Everything here is user-level in the
guest or reversible on the Android side.

## guest/
- `guest-ai-setup.sh` — AI dev toolchain in `~/.local` without touching pacman (Claude Code, Codex,
  Gemini CLI, gh, ripgrep, fzf, Neovim, mise + Node, uv) and links Omarchy's agent skills into every
  harness. Idempotent.
- `omdroid-dns-watch` — keeps Tailscale MagicDNS (100.100.100.100) first in `/etc/resolv.conf` while
  the Android Tailscale VPN answers (ProotService rewrites resolv.conf with public resolvers on every
  launch). Started from `~/.config/hypr/autostart.lua`.
- `omdroid-skill/SKILL.md` — agent skill telling AI CLIs what is different under Omdroid
  (never full-upgrade, no systemd, user config only, boxes workflow).

## boxes/
`boxes` — multi-session SSH to Linux boxes over Tailscale: Super+Shift+R picker (fzf, multi-select),
one tiled terminal per box attached to a persistent remote `tmux new -A -s main`, auto-reconnect after
sleep / Wi-Fi drops. SSH ControlMaster is disabled on purpose: proot cannot pass the master's unix
socket, and the first connection fails with "Failed to connect to new control master".

## android/
HyperOS debloat lists (`pm uninstall -k --user 0`, reversible with `restore.sh <serial>`), and notes:
- Install via USB needs a signed-in Xiaomi account; keep `com.xiaomi.account`, `com.miui.cloudservice`,
  `com.miui.securitycenter`, `com.miui.powerkeeper`.
- Holding Super on a hardware keyboard opens HyperOS's `MiuiKeyboardShortcuts` before any
  accessibility filter sees it. Fix: Settings → Physical keyboard → Modifier keys → Action key → Ctrl.
  Omdroid sends scancodes (`preferScancodes`), so Hyprland still receives Super.
