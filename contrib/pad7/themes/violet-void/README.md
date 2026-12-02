# Violet Void

A dark Omarchy theme for Omdroid on the Xiaomi Pad 7. Violet-black background with an all-lavender palette and a single coral red, so only errors stand out.

It is a recreation of **Void** by vyrx-dev (Amit) (https://github.com/vyrx-dev/omarchy-void-theme, MIT licence), rewritten for the Omarchy 4 theme format. The palette and the btop colours come from that theme. The wallpapers and the preview are new and are not taken from the original.

## Palette

| Role | Hex |
| --- | --- |
| background | `#05010C` |
| foreground | `#DECCFF` |
| accent / blue | `#BB9AF7` |
| green | `#C2B8FF` |
| cyan | `#A6B8FF` |
| red | `#F07178` |
| muted | `#6B578F` |

The full palette is in `colors.toml`.

## Differences from Void

The original uses pure white `#FFFFFF` as the main text colour; here body text is the original's lavender-white `#DECCFF` and white is kept for bright text and the cursor. The original's active window border is a very dark purple (`#2b1b3f`), nearly invisible on a black wallpaper; here the border fades from the accent lavender into dark purple, and `#2b1b3f` is used for inactive windows. Green, yellow and cyan are all shades of lavender, as in the original, so diffs and warnings are told apart by brightness and the red rather than by hue.

## Files

- `colors.toml`: the palette. Omarchy generates the terminal colours (foot, Alacritty, Ghostty, kitty), the Hyprland borders, the bar and shell colours, the Neovim colour scheme, and the app themes from it each time the theme is applied.
- `btop.theme`, `shell.*.toml`: hand-written colours for btop and for the bar, lock screen and notification sections of the shell, which replace the generated ones.
- `preview.png`: the thumbnail shown in the theme picker.
- `backgrounds/1-event-horizon.jpg`: an eclipsed disc with a violet corona and faint stars
- `backgrounds/2-nebula-drift.jpg`: dim violet nebula clouds over a starfield

Both wallpapers are 3200x2136 and were drawn by `gen_art.py` (numpy and Pillow), kept beside the theme folders in the Omdroid fork under `contrib/pad7/themes/`. They contain no third-party artwork.

## Install

Copy this folder to `~/.config/omarchy/themes/violet-void/`, then pick "Violet Void" in the theme picker or run:

```bash
omarchy theme set "Violet Void"
```

## Licence

MIT, see `LICENSE`.
