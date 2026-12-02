# Gilded Night

A dark Omarchy theme for Omdroid on the Xiaomi Pad 7. Near-black canvas, creamy text, warm amber and gold highlights, and one red accent.

It is a recreation of **Aamis** by vyrx-dev (Amit) (https://github.com/vyrx-dev/omarchy-aamis-theme, MIT licence), rewritten for the Omarchy 4 theme format. The palette and the btop colours come from that theme. The wallpapers and the preview are new and are not taken from the original.

## Palette

| Role | Hex |
| --- | --- |
| background | `#0f0f0f` |
| foreground | `#eadccc` |
| accent / blue | `#e2be8a` |
| yellow | `#f4bb54` |
| cyan | `#e8ab3b` |
| green | `#cea37f` |
| red | `#e25d6c` |
| muted | `#706a6a` |

The full palette is in `colors.toml`.

## Differences from Aamis

The original's active window border fades from black to grey (`#706a6a`); here it fades from gold (`#e2be8a`) to that grey so the focused window is easier to find. Orange and brown, which the original does not define, are `#e0914a` and `#8a6a4a`.

## Files

- `colors.toml`: the palette. Omarchy generates the terminal colours (foot, Alacritty, Ghostty, kitty), the Hyprland borders, the bar and shell colours, the Neovim colour scheme, and the app themes from it each time the theme is applied.
- `btop.theme`, `shell.*.toml`: hand-written colours for btop and for the bar, lock screen and notification sections of the shell, which replace the generated ones.
- `preview.png`: the thumbnail shown in the theme picker.
- `backgrounds/1-gilded-dunes.jpg`: dark dunes rim-lit by a low gold sun
- `backgrounds/2-deco-arcs.jpg`: concentric gold arc segments radiating from the bottom edge

Both wallpapers are 3200x2136 and were drawn by `gen_art.py` (numpy and Pillow), kept beside the theme folders in the Omdroid fork under `contrib/pad7/themes/`. They contain no third-party artwork.

## Install

Copy this folder to `~/.config/omarchy/themes/gilded-night/`, then pick "Gilded Night" in the theme picker or run:

```bash
omarchy theme set "Gilded Night"
```

## Licence

MIT, see `LICENSE`.
