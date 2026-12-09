# Media & cliamp Header Mode on Omdroid (Pad 7)

Two zero-dependency user-level tools built around what the Omdroid image already ships (`mpv 0.41`,
`cliamp`, `foot`, `playerctl`, `hyprctl`, and Omarchy's top-bar `omarchy.media` widget):

## 1. `omdroid-cliamp-header` — Non-invasive Header Mode for `cliamp`

Keep music visible and controllable while coding without sacrificing a tiled pane or losing focus:

- **`omdroid-cliamp-header` / `toggle`**: toggles `org.omarchy.cliamp` between a slim, pinned
  floating header strip (`560×92` logical px docked right below `omarchy-bar` across all
  workspaces, immediately restoring focus to your coding window) and normal tiled mode. If
  `cliamp` is not open yet, launches it into compact header strip mode directly.
- **`omdroid-cliamp-header bar`**: zero-overlay mode — parks `cliamp` in `special:music` and
  enables Omarchy's built-in `omarchy.media` MPRIS widget in `~/.config/omarchy/shell.json`
  (reloaded live via `omarchy-shell shell reloadConfig`).
- **`omdroid-cliamp-header cycle`**: cycles `strip → bar → full → strip`.
- **`omdroid-cliamp-header play-pause|next|prev|status`**: MPRIS playback controls via `playerctl`.

Suggested Hyprland bindings in `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + ALT + M", "cliamp header mode", "$HOME/.local/bin/omdroid-cliamp-header cycle")
o.bind("SUPER + SHIFT + M", "cliamp play/pause", "$HOME/.local/bin/omdroid-cliamp-header play-pause")
```

## 2. `omdroid-media` — Offline Local Movies & Music Player (`mpv`)

Plays local files and folder playlists from `~/Videos`, `~/Music`, `~/Phone/Movies`,
`~/Phone/Music`, `~/Phone/Download`, and `~/Phone/DCIM` with full Unicode filename support:

- **Audio:** `--ao=pulse --audio-samplerate=48000` (matches the host AAudio sink's native 48 kHz
  rate so PulseAudio avoids speex resampling CPU burn).
- **Video:** `--vo=gpu --gpu-context=wayland --profile=fast --hwdec=no` on Adreno KGSL, falling
  back automatically to `--vo=wlshm` when `OMDROID_GPU_MODE=software` or `--software` is passed.
- **Touch & travel friendly:** scaled bottom OSC bar (`1.5×`), automatic resume-on-quit
  (`~/.local/state/omdroid-media/watch_later`), fuzzy subtitles (`en,th,ja`), and `omdroid-media
  resume` to pick up a movie right where you paused.

## Install

```bash
chmod +x contrib/pad7/media/omdroid-media contrib/pad7/media/omdroid-cliamp-header
contrib/pad7/media/omdroid-media install
```

This installs both scripts into `~/.local/bin`, installs `omdroid-media.desktop` and
`cliamp-header.desktop` into `~/.local/share/applications`, writes a reversible managed tuning
block in `~/.config/mpv/mpv.conf`, and sets `omdroid-media.desktop` as the default handler for
`video/*` (pass `--claim-audio` if you also want it as default for `audio/*`).
