# boxes

Herdr-first multi-session SSH workflow from the tablet to Linux/macOS boxes over Tailscale.
`boxes` (`Super+Shift+R`) opens an `fzf` picker with a live preview of each box's Herdr sessions,
running AI agents, and tmux sessions. Selecting a box focuses its existing Hyprland window (or
opens a new tiled terminal titled `box: <name> · <session>`) with automatic reconnect after tablet
sleep or Wi-Fi drops.

## Herdr workflow

- **Per-box backend mode** (`boxes mode <name> auto|herdr-ssh|herdr-remote|tmux|shell`):
  - `auto` (default): resumes remote Herdr sessions with live agent counts when Herdr is installed
    on the box, falls back cleanly to `tmux` on boxes without Herdr, or a plain login shell.
  - `herdr-remote`: attaches natively via `herdr --remote <box> --session <name>` from the tablet
    with local keybindings (`BOXES_HERDR_KEYBINDINGS=local|server`) and auto-reconnect.
  - `herdr-ssh`: plain SSH PTY into the box with the box-side Herdr session menu (no version
    coupling between local and remote Herdr); resumes the same session automatically on reconnect.
  - `tmux` / `shell`: explicit tmux or plain login shell.
- **Fleet commands:**
  - `boxes s` / `boxes sessions [box]` — jump straight into any `box:session` across all boxes and
    local `tablet` in one `fzf` picker.
  - `boxes status [--json]` — parallel fleet overview (SSH reachability, mode, Herdr version,
    running sessions, waiting/working/done/idle agent counts, open windows).
  - `boxes local [session]` — focus or open a local tablet Herdr session (`box: tablet · <session>`).
  - Picker hotkeys: `Enter` focus/open, `Tab` multi-select, `Ctrl-N` new window, `Ctrl-H` native
    `herdr --remote`, `Ctrl-R` remote SSH Herdr, `Ctrl-T` tmux, `Ctrl-S` shell, `Ctrl-E` all
    `box:session`, `Ctrl-A` `agents` dashboard.
- `boxes help` lists all commands.

## Alerts: "a prompt finished in another window"

When Claude Code or codex on a box finishes a turn, needs input (permission prompt) or fails,
a toast appears top-right on the tablet: `✔ <box> · claude` / `<project> — finished in 3m12s
[main:2.0] · <first words of the last message>`. Clicking it focuses that box's window. No
toast when that window already has focus. The window is also marked urgent and the tmux
window gets its bell flag (`!` in the status line).

Set up once per box, from the tablet:

    boxes hooks install <box>            # add --precmd to also announce shell commands > 30 s
    boxes hooks install --local          # agents running on the tablet itself
    boxes hooks test <box>               # fire a test alert (focus another window first)
    boxes hooks status|uninstall <box>

and once on the tablet: `boxes-foot-setup` (adds a marked block to `~/.config/foot/foot.ini`;
only terminal windows opened afterwards use it).

### How it travels

    agent on the box ── hook ──> boxes-hook ── OSC 777 escape sequence ──> tmux ──> ssh ──> foot
                                                                              foot runs boxes-toast ──> toast

- `boxes-hook` (Python 3 stdlib, lives in `~/.local/bin` on the box) is called by Claude Code
  hooks (`Stop`, `StopFailure`, `Notification` for permission/elicitation prompts; plus
  `UserPromptSubmit`/`SessionStart`/`SessionEnd` to track state and turn duration), by codex
  `notify`, and by the optional shell precmd. `cmd; boxes-done "text"` works by hand.
- It writes `ESC ] 777 ; notify ; title ; body BEL` to the terminal behind its tmux pane.
  Inside tmux the sequence is wrapped in tmux passthrough when `allow-passthrough` is on
  (`all` on tmux >= 3.4, so background windows work too); otherwise it is written straight to
  the tty of each attached tmux client. Outside tmux it goes to the terminal of the calling
  process tree. A plain BEL to the pane sets the tmux window flag and the urgency hint.
- foot turns the sequence into a command: `boxes-toast`, which sends the toast through
  `omarchy-notification-send` with a click command that focuses the window by its title.
- "Needs input" (✋) and "failed" (✖) toasts get critical urgency (OSC 777 carries none);
  "finished" stays normal.
- Text is one line, control characters removed, token-looking strings masked, truncated.
  `summary=off` in `~/.config/boxes/hook.conf` on the box drops the message excerpt.

Why this route: it needs no listener, no port and no extra connection. It uses the terminal
stream of the SSH session that is already open, so it survives reconnects, works for any
number of boxes and windows, and each alert arrives in exactly the window it belongs to
(which is what makes focus suppression and click-to-jump trivial). Unix-socket forwarding is
not an option under proot (same reason ControlMaster is off).

### What the installer touches on a box

All merged, never replaced; each file is copied to `<file>.boxes-bak-<time>` first.

- `~/.claude/settings.json`: adds one hook group per event; existing hooks stay. Invalid JSON
  is left alone.
- `~/.codex/config.toml` (only if `~/.codex` exists): adds a top-level `notify = [...]` unless
  one is already set.
- tmux config (`~/.tmux.conf` or `~/.config/tmux/tmux.conf`): a marked block with
  `set -gq allow-passthrough all|on`, also applied to the running server. Passthrough lets
  programs in a pane send escape sequences to your terminal; `--no-tmux` skips it and the
  direct client-tty route is used instead.
- `--precmd`: a marked block in `~/.bashrc` / `~/.zshrc` sourcing
  `~/.local/share/boxes/boxes-done.sh` (bash >= 4.4, zsh). `BOXES_DONE_SECONDS` (30).

`boxes hooks uninstall <box>` removes exactly these.

### Fallback: TCP instead of escape sequences

If a box's terminal path eats the sequence (old tmux inside another multiplexer, mosh, ...):
`boxes hooks mode <box> tcp`. `boxes-attach` then adds `ssh -R 127.0.0.1:47177` to that box's
session and starts `boxes-notifyd` on the tablet; the hook sends one JSON line per alert.
Limits: one forward per box (a second window to the same box cannot bind the port), alerts
are lost while the window is closed. `boxes hooks mode <box> osc` switches back.

### Files

`boxes`, `boxes-attach`, `boxes-fleet`, `ssh-config-base`, `boxes.desktop` (tablet) · `boxes-hook` (box and
tablet) · `boxes-toast`, `boxes-foot-setup`, `boxes-notifyd` (tablet).
