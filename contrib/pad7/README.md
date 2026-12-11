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
- `omdroid-doctor` — fast health, battery, and daily-app audit (`--json`, `--quiet`) covering
  display/VFR, PulseAudio/AAudio `pm=1` drain, clipboard bridge & history, `~/Phone` storage,
  backup freshness, DNS/SSH/`herdr`, and installed dev/media/parity tools.
- `omdroid-audio` — travel audio & battery helper (`status`, `test`, `volume`, and `silent --yes`
  to end the APK 0.0.27 idle AAudio CPU drain safely via `SIGKILL` without hitting the
  `AAudioStream_close` deadlock).
- `omdroid-open-android` — copies an `http(s)` URL onto the bridged clipboard and hands focus
  to Android (handy for hardware-decoded YouTube or Android-native apps).
- `omdroid-ui-pin` — pins Omdroid's UI mode (`desktop`, `mobile`, `auto`, `toggle`, `status`) via
  `~/.config/omdroid/ui-pin` so Bluetooth keyboard/mouse sleep cannot trigger fake mobile-mode
  switches or hide the pointer.

## boxes/
`boxes` — multi-session SSH to Linux boxes over Tailscale: Super+Shift+R picker (fzf, multi-select),
one tiled terminal per box attached to a persistent remote `tmux new -A -s main`, auto-reconnect after
sleep / Wi-Fi drops. SSH ControlMaster is disabled on purpose: proot cannot pass the master's unix
socket, and the first connection fails with "Failed to connect to new control master".

Alerts: `boxes hooks install <box>` puts `boxes-hook` on a box (Claude Code hooks, codex notify,
tmux passthrough, all merged into existing configs with backups). A finished or waiting agent
raises a toast on the tablet; clicking it focuses that box's window. See `boxes/README.md`.

## agents/ · peek/ · mq/
- `agents` (Super+Shift+J) — every Claude Code / codex session across boxes with its state, a live
  pane preview and jump-to. Reads the state files `boxes-hook` keeps.
- `peek` (Super+Shift+L) — pick a listening port on a box, open it as a local app window through an
  ssh tunnel (`http://localhost:<port>`).
- `mq` (Super+Shift+K, Super+N quick capture) — keyboard client for a MarQo workspace over its
  `/api/mcp` endpoint with a personal token (`mq login`, config mode 600).

Install each by copying the scripts to `~/.local/bin`, the `.desktop` file to
`~/.local/share/applications`, and adding the binding to `~/.config/hypr/bindings.lua`, e.g.
`o.bind("SUPER + SHIFT + J", "Agents", "omarchy-launch-terminal $HOME/.local/bin/agents")`.

## android/
HyperOS debloat lists (`pm uninstall -k --user 0`, reversible with `restore.sh <serial>`), and notes:
- Install via USB needs a signed-in Xiaomi account; keep `com.xiaomi.account`, `com.miui.cloudservice`,
  `com.miui.securitycenter`, `com.miui.powerkeeper`.
- Holding Super on a hardware keyboard opens HyperOS's `MiuiKeyboardShortcuts` before any
  accessibility filter sees it. Fix: Settings → Physical keyboard → Modifier keys → Action key → Ctrl.
  Omdroid sends scancodes (`preferScancodes`), so Hyprland still receives Super.

## gaming
The gaming port lives in the overlay (`rootfs/overlay/etc/phoshdroid/gaming/`, design in
`docs/fork/gaming.md`). To try it on an installed APK without rebuilding, copy that directory's
`bin/` and `applications/` into the guest and install them in `~/.local/bin` and
`~/.local/share/applications`, then run `omdroid-gaming-menu.py apply` and
`omdroid-install-gaming-retroarch`. No pacman packages are involved.

## herdr/
- `omdroid-herdr-setup` — installs the official static `linux-aarch64` `herdr` binary, symlinks
  `~/.config/herdr/sessions -> /tmp/h` (required so Unix domain sockets stay under Linux's 108-byte
  `sun_path` limit under proot), and seeds Pad-7-friendly defaults (`manage_ssh_config = false` for
  `herdr --remote`, `kitty_graphics = false`, `sound.enabled = false`). See `herdr/README.md`.

## media/
- `omdroid-cliamp-header` — non-invasive header mode for `cliamp`: toggles between a slim pinned
  top-header strip (returns focus to your coding window), a zero-overlay top-bar `omarchy.media`
  MPRIS pill (`special:music` + live `shell.json` reload), and full tiled mode.
- `omdroid-media` — offline local movies & music player around `mpv` (48 kHz PulseAudio, Adreno
  Wayland GPU + `wlshm` fallback, touch-scaled OSC, resume-on-quit, Unicode library browser across
  `~/Videos`, `~/Music`, `~/Phone/Movies`, `~/Phone/Music`, `~/Phone/Download`, and `.desktop` /
  `video/*` MIME defaults). See `media/README.md`.

## backup/
- `omdroid-backup` — snapshots non-secret guest dotfiles, Hyprland/Omarchy/editor configs, and
  optional project trees into `~/Phone/Backups/Omdroid/` (which survives an APK uninstall or
  signing switch) with a per-file SHA-256 manifest, safe staged restore, path-traversal rejection,
  and pruning. Excludes SSH keys, tokens, browser profiles, messenger logins, and clipboard history
  by default; `--encrypt --include-secrets` creates an AES-256 encrypted `.tar.gz.enc` archive.
  Wired to `System → Workspace Backup` (`system.snapshots`). See `backup/README.md`.
