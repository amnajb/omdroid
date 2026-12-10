# Workspace Backup & Restore (`omdroid-backup`)

Clearing Android app data or switching APK signers wipes the Omdroid guest. `omdroid-backup`
snapshots your guest dotfiles, `~/.config`, `~/.local/bin`, `~/.local/lib`, `.desktop` entries,
`~/.ssh`, and (optionally) `~/Projects` + `~/Documents` into a verified `.tar.gz` archive on
Android shared storage (`~/Phone/Backups/Omdroid/`) that survives an APK reinstall.

## Features
- Atomic staging (`.tmp` → rename) + free-space check before writing
- Embedded `MANIFEST.json` with per-file SHA-256 digests + sidecar `.sha256`
- Preserves dotfiles, symlinks, and POSIX modes (`0755`, `0700`, `0600`)
- Strict pre-restore verification rejects corrupt archives, checksum mismatches, and path traversal
  before touching a single file in the destination

## Usage

```bash
# Configs, scripts, SSH keys, desktop entries -> ~/Phone/Backups/Omdroid/
omdroid-backup create

# Also include ~/Projects and ~/Documents
omdroid-backup create --include-projects --name pre-trip

# Verify an archive
omdroid-backup verify ~/Phone/Backups/Omdroid/omdroid-backup-*.tar.gz

# Safe dry-run restore into a disposable directory
omdroid-backup restore <archive> --target /tmp/restore-check

# Restore directly into $HOME (takes a safety pre-restore backup first)
omdroid-backup restore <archive> --in-place
```
