# Herdr on Omdroid (Xiaomi Pad 7)

`herdr` ships a statically-linked PIE `linux-aarch64` binary, so it runs natively in the Omdroid
guest with zero library issues once two proot constraints are handled:

1. **108-byte `AF_UNIX` `sun_path` limit under proot.** Proot expands guest paths inside
   `/home/omarchy` by an 89-byte host rootfs prefix, pushing
   `~/.config/herdr/sessions/default/herdr-client.sock` to ~151 bytes (`bind()` fails).
   `omdroid-herdr-setup` symlinks `~/.config/herdr/sessions` → `/tmp/h` (which uses proot's short
   `$prefix/tmp:/tmp` bind mount: ~73 bytes on the host) without touching `XDG_CONFIG_HOME` for
   child agents.
2. **OpenSSH `ControlMaster` fails under proot.** `herdr --remote` manages its own SSH config with
   a private control socket by default. Setting `[remote] manage_ssh_config = false` uses plain
   `~/.ssh/config` (where `boxes` already keeps `ControlMaster no`).

## Install

```bash
chmod +x ~/omdroid/contrib/pad7/herdr/omdroid-herdr-setup
~/omdroid/contrib/pad7/herdr/omdroid-herdr-setup
```

## Recommended mode on Pad 7

- **Remote (`herdr --remote <host>` or `herdr machine`):** keeps the `herdr` server, PTYs, and
  coding agents on a remote Linux host over Tailscale so only the lightweight TUI client runs
  under proot's ptrace tracer.
- **Local (`herdr`):** works inside `foot` once `~/.config/herdr/sessions -> /tmp/h` is in place.
  Run `herdr integration` so Claude Code / Codex report agent status directly over
  `HERDR_SOCKET_PATH` rather than relying solely on `/proc` scraping.
