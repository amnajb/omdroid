# Workspace Backup & Restore (`omdroid-backup`)

Clearing Android app data or switching APK signers wipes the Omdroid guest. `omdroid-backup`
snapshots your non-secret guest dotfiles, allowlisted `~/.config/*` directories (Hyprland, Omarchy,
Omdroid, Neovim, foot, mpv, cliamp, herdr config, git, tmux), `~/.local/bin`, `~/.local/lib`,
`.desktop` entries, and (optionally) `~/Projects` + `~/Documents` into a verified archive on
Android shared storage (`~/Phone/Backups/Omdroid/`) that survives an APK reinstall.

## Privacy & Security
- **Secrets stay out of unencrypted shared storage by default.** `~/.ssh`, `~/.gnupg`, CLI/AI
  tokens (`~/.config/gh`, `~/.claude`, `~/.codex`, `~/.config/mq`), messenger logins (Matrix/LINE/
  Signal/Element), browser profiles (Chromium/Brave/Firefox cookies & Login Data), clipboard
  history (`cliphist.json`), and `.env` / `*.pem` / `*.key` files are excluded from plaintext
  backups.
- **Encrypted secret backups:** pass `--encrypt --include-secrets` to create an AES-256-CBC +
  PBKDF2 `.tar.gz.enc` archive (plaintext staging stays in private `/tmp` mode `0600` and never
  touches `~/Phone`). Passing `--include-secrets` without `--encrypt` is refused.

## Features
- Atomic staging (`.tmp` → rename) + free-space check before writing
- Skips `*.bak`, `*.prev`, and large re-downloadable binaries (> 20 MiB in `~/.local/bin` or
  `~/.local/lib`) by default so backups stay small and fast, recording skipped binaries under
  `MANIFEST.json["reinstall"]` (override with `--include-binaries`)
- Embedded `MANIFEST.json` with per-file SHA-256 digests + sidecar `.sha256`
- Preserves dotfiles, symlinks, and POSIX modes (`0755`, `0700`, `0600`)
- Strict pre-restore verification rejects corrupt archives, checksum mismatches, and path traversal
  before touching a single file in the destination

## Usage

```bash
# Non-secret configs, scripts, desktop entries -> ~/Phone/Backups/Omdroid/
omdroid-backup create

# Also include ~/Projects and ~/Documents (still skips secrets and .env)
omdroid-backup create --include-projects --name pre-trip

# Encrypted backup including SSH keys & CLI credentials (.tar.gz.enc)
omdroid-backup create --encrypt --include-secrets --name full-enc

# Verify an archive (plaintext .tar.gz or encrypted .tar.gz.enc)
omdroid-backup verify ~/Phone/Backups/Omdroid/omdroid-backup-*.tar.gz

# Safe dry-run restore into a disposable directory
omdroid-backup restore <archive> --target /tmp/restore-check

# Restore directly into $HOME (takes a safety pre-restore backup first)
omdroid-backup restore <archive> --in-place
```
