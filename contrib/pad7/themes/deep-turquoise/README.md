# Deep Turquoise

A dark Omarchy theme for Omdroid on the Xiaomi Pad 7. Deep black with turquoise accents: turquoise bar text and window borders that fade from turquoise into black, pale cyan-grey text.

It is a recreation of **BlackTurq** by HANCORE (https://github.com/HANCORE-linux/omarchy-blackturq-theme, MIT licence), rewritten for the Omarchy 4 theme format. The palette and the btop colours come from that theme. The wallpapers and the preview are new and are not taken from the original.

## Palette

| Role | Hex |
| --- | --- |
| background | `#0a0a0a` |
| foreground | `#c8dcdc` |
| accent / green | `#8FECD5` |
| blue | `#ADF0E9` |
| red | `#D35F5F` |
| orange | `#ff8a4d` |
| muted | `#647f7f` |

The full palette is in `colors.toml`.

## Differences from BlackTurq

The original sets ANSI magenta (`#485362`) and cyan (`#5a676b`) to dark slate greys that are hard to read as text on black. Here cyan is `#63c9c4` (from the original's Neovim palette) and magenta is a lighter slate `#8ea3bf`. The original also changes Hyprland gaps, rounding, blur and shadows; this version leaves window geometry and effects alone and only sets colours.

## Files

- `colors.toml`: the palette. Omarchy generates the terminal colours (foot, Alacritty, Ghostty, kitty), the Hyprland borders, the bar and shell colours, the Neovim colour scheme, and the app themes from it each time the theme is applied.
- `btop.theme`, `shell.*.toml`: hand-written colours for btop and for the bar, lock screen and notification sections of the shell, which replace the generated ones.
- `preview.png`: the thumbnail shown in the theme picker.
- `backgrounds/1-abyssal-contours.jpg`: topographic contour lines glowing turquoise on black
- `backgrounds/2-tidal-mesh.jpg`: a wireframe sea of turquoise ridgelines

Both wallpapers are 3200x2136 and were drawn by `gen_art.py` (numpy and Pillow), kept beside the theme folders in the Omdroid fork under `contrib/pad7/themes/`. They contain no third-party artwork.

## Install

Copy this folder to `~/.config/omarchy/themes/deep-turquoise/`, then pick "Deep Turquoise" in the theme picker or run:

```bash
omarchy theme set "Deep Turquoise"
```

## Licence

MIT, see `LICENSE`.
