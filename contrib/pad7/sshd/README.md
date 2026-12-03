# omdroid-sshd

Key-only SSH + SFTP server for the Omdroid guest (port 8022, no root).

- `omdroid-sshd setup|start|stop|status|log`; start it from `~/.config/hypr/autostart.lua` (inside the live session — a process started from a separate proot dies with it).
- Key login needs the account unlocked: `sudo usermod -p "*" omarchy` (UsePAM is off; `*` still forbids password login).
- SFTP: OpenSSH`s sftp-server (and internal-sftp) exit under proot because they cannot make themselves undumpable while traced. Build the shim and put it at `~/.local/lib/libomdroid-sftp-shim.so`:

      zig cc -target aarch64-linux-gnu -shared -fPIC -O2 -o libomdroid-sftp-shim.so prctl-dumpable-shim.c

  `omdroid-sshd setup` writes the `omdroid-sftp-server` wrapper that preloads it for sftp-server only.
