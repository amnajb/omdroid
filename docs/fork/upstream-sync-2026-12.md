# Upstream sync, December 2026: Omdroid 0.0.37 and Omarchy 4.6.0 final

This note covers what came in from upstream Omdroid (`zweck/omdroid`) and from Omarchy 4.6.0, how
the fork's own behaviour was kept, which Omarchy 4.6 features fit a proot tablet, and what still
needs a test on the Pad 7.

## The merge

`pad7` was merged with upstream `main` at `43dee9c` ("give the mobile bar an explicit per-screen
window (#128)") in merge commit `82a603f`. The merge base was `7736d66` (release 0.0.27). Upstream
brought 233 commits, about 450 files and +86k lines. The version is now `0.0.37-alpha`, and the
desktop lock moves from Omarchy `4.6.0-rc1` (`745271cc`) to `4.6.0` final (`1b37ae97`).

### What came in

- **Omarchy 4.6.0 final desktop payload.** The new guest package lock
  (`rootfs/guest-packages.lock.json`, frozen 2026-12-05) installs packages through a signed guest
  update bundle instead of the old rootfs-only path.
- **Android input:**
  - IME composition is bridged into the nested desktop (`339f714`).
  - Idle input connections recover (`4e6bf76`).
  - Rejected edits are reported without recording the text (`8a817e3`).
  - XWayland maps are batched and a disconnected composition is reset (`3c324e0`).
  - Keyboard shortcuts are preserved (`f13c71a`).
  - IME animation-start and settled resizes are coalesced (`f38d88d`).
- **Guest DNS:** the stale pacman mirrorlist is replaced (#123, `61f25d2`).
- **Mobile bar:** it gets one explicit window per screen (#128, `43dee9c`).
- **Image updates:** the launcher installs the guest image through an overlay chain of base plus
  delta overlays, with backups and removals (`63d15b7`, `18f947d`, `bc90dfe`, `d81b078`). Launcher
  migrations keep storage mounts and directory modes (`34eb594`, `72ddc3c`).
- **bwrap shim:** glycin can no longer abort GTK apps under proot (`3dd2dd9`, `d1d726b`).
- **XWayland and cursor:** the stock XWayland display override is migrated, and SHM cursor reads
  are bounded by the real row stride (`33e447a`, `81dcfe6`).
- **Curated package installs:** these go through the guest root broker (`a07a7f2`). The launcher
  gate is three-way on RAM, with a confirmation dialog when RAM is low (`522f148`).
- **The local-AI track:** Omdroid Agent, TensorFold, a llama.cpp backend kept warm with a prefilled
  prefix, and a Vulkan engine.
  - In the default `omdroid` flavour this track is a second launcher entry, `TensorFoldActivity`
    ("Omdroid Agent"). `ProotService` only starts a headless session when that activity asks for
    `MODE_TENSORFOLD`.
  - The desktop session does not start it, so it stays optional on the Pad 7. A separate
    `tensorfold` flavour builds a standalone APK.

### Conflicts and how they were resolved (in `82a603f`)

Two files conflicted. `git merge-tree pad7 upstream/main` reproduces exactly these two.

- `app/src/main/kotlin/com/phoshdroid/app/proot/NativeAudio.kt`:
  - **Kept from the fork:** the power-saving AAudio mode (`pm=1`) and the `RestartBudget` restart
    on exit.
  - **Taken from upstream:** the separate `directory` for PulseAudio state. The runtime, state,
    config and log now live outside the guest's shared `/tmp`.
  - The only caller is `ProotService`: `NativeAudio(hostRuntime, File(filesDir, "audio")) { ... }`.
    `budget` keeps its default.
- `rootfs/overlay/etc/phoshdroid/complete/setup-cache.py`: kept the fork's gaming links
  (`omdroid-gaming`, `omdroid-retroarch`, `retroarch`, the gaming `.desktop` files). Added
  upstream's `omarchy-pkg-add-curated`.
- Theme patches: `0006`/`0007` no longer applied to 4.6.0 final. They were regenerated on top of
  upstream's series:
  - `0006` is now `0010-theme-switching-under-proot.patch`.
  - `0007` is now `0011-faster-theme-switch-under-proot.patch`, because upstream already uses
    `0007-coalesce-icon-scans`.
  - The patch README was updated to match.

### Review: was any deliberate fork behaviour lost?

I checked the merge three ways. Nothing deliberate was lost.

- **Files only the fork touched** (contrib, docs/fork, gaming, sshd, omasnap stand-in,
  clipboard/fit-x11/omarchy-watch ticks, the VFR block, AndroidApps and the controls): all are
  byte-identical to `pad7` after the merge. The only exceptions are the two theme patches that
  were renamed and regenerated.
- **Files both sides touched:** I reverse-applied the fork's own diff (`7736d66..pad7`) to each
  merged file.
  - These still carry the fork's hunks unchanged: `AndroidManifest.xml`, `launch-contract.md`,
    `complete-hook-test.sh`, `watch-fast-refit-test.py`, `omdroid-chromium-flags.py`
    (`--test-type`), `setup.sh` (VFR, gaming, omasnap, session PATH) and `omarchy-watch.py`
    (slower fallback tick).
  - In `NativeAudio.kt`, `setup-cache.py` and `start.sh` only the surrounding context changed. I
    checked by hand that the behaviour is there:
    - `pm=1` and `RestartBudget` are in `NativeAudio.kt`.
    - The gaming links are in `setup-cache.py`.
    - In `start.sh`, `$HOME/.local/bin` and the mise shims come last in `PATH`, and `fit-x11.py`
      polls at 1 s.
- **Theme patches:** all ten files in `rootfs/patches/omarchy/` apply in order with
  `git apply --check` to the pinned 4.6.0 source. The tarball's SHA-256 matches
  `desktop.lock.json`. This is the same step `rootfs/package-desktop.py` runs.

Points worth knowing, none of them a merge error:

- **omasnap:** the stand-in from `debc597` was written because no ARM repository had omasnap.
  4.6.0 final's guest lock now ships `omasnap 1.27.0` for aarch64 from pkgs.omarchy.org. The
  `complete/setup.sh` guard already unlinks the stand-in once `/usr/bin/omasnap` exists. Only the
  comment was out of date; this branch fixes it.
- **cliamp:** 4.6.0 pins `cliamp` in the default dock, but the guest lock does not contain it. The
  fork's `omdroid-cliamp` first-use shim (`ed673c5`) is still what makes that pin work.
- **watch-ipc check (vi) fails on `pad7` itself, before the merge:** "ready marker written at 1001.0
  (start 1000.00)" fails the same way there. This is a test expectation the fork's slower
  layer-watcher fallback tick (`3583d09`) breaks: the first tick, and with it the ready marker,
  comes after 1 s instead of within the old window. Upstream passes the check. The marker gates
  the launcher's hand-over to the desktop, so the delay is at most one second at session start.
  Either relax the test to the new tick or write the marker on the first evaluation rather than the
  first fallback tick. This is not changed here.
- **`test_setup_cache.py`:** three cases fail on `pad7`, on `upstream/main` and on the merge alike
  (`test_omdroid_ui_caches_unchanged_...`, `test_desktop_ui_noop_...`,
  `test_escaped_mobile_id_...`). It is a host-environment issue, not a regression from the merge.

## Omarchy 4.6 features on a proot tablet

The Omarchy desktop in the APK is the pinned upstream tree plus the patches above. Every
shell-side 4.6 feature therefore arrives with the 4.6.0 final pin: the dock, panels and app
defaults. Packages arrive through the guest package lock. Omarchy's own `migrations/` are not run
under Omdroid.

| Feature | Status | Why |
|---|---|---|
| Dock on tiling and scrolling workspaces (`shell/plugins/dock`, `omarchy dock visibility always\|first-app\|hidden\|off`, `background auto\|glassy\|none`) | **In** with the 4.6.0 final pin | The dock is a pure Quickshell layer-shell plugin, and no Omdroid patch or overlay overrides it. `contrib/pad7/guest/omdroid-dock-toggle` (Super+D, Super+Shift+Alt+D) already uses the 4.6.0 final `visibility` API. On a 4.6.0-rc1 image, which only has `autohide`, it now says so and exits instead of failing silently. |
| Dock glass shelf (Hyprland blur behind `omarchy-dock`) | In; watch its cost | `default/hypr/glass.lua` skips blur only when Omarchy's software-rendering marker exists, and Omdroid does not write that marker. So `background auto`, the default, turns on Hyprland blur once a window is open. If the dock is set to `always`, measure it, and use `omarchy dock background none` if blur shows up in idle CPU. |
| Folio (file manager), Omaview (pictures/video/music), Plain (editor) | **In** | aarch64 builds from pkgs.omarchy.org are in the guest lock: `folio 0.8.4`, `omaview 0.1.2`, `plain 0.4.2`. 4.6's `mimeapps.list` and portal config make them the defaults, and upstream's `test_file_manager_migration.py` covers the switch from Nautilus. Tailscale and LocalSend locations in Folio depend on the guest seeing those services. |
| omasnap screenshots | **In** | See above. The real omasnap replaces the fork's stand-in. |
| Google Chrome as default browser | Skipped | The guest lock keeps Chromium, Omdroid's flag wrappers (`omdroid-chromium-flags.py`, proot sandbox flags) target Chromium and Brave, and the "switch to Chrome" offer is queued by an Omarchy migration that Omdroid does not run. A Chrome under proot would need the same sandbox and flag work first. |
| Local AI in the agents panel, shared over Tailscale (`omarchy-local-ai`, `omarchy-models`) | Skipped | It runs each model as a rootless Podman container behind a systemd Quadlet unit, and shares it with `tailscale serve` from a systemd user service. None of that exists under proot: no systemd, no namespaces for Podman, and Tailscale runs as the Android VPN app. Omdroid's own local-AI path is the optional TensorFold / Omdroid Agent entry. |
| Faster boot (zram cap, OOM protection, shorter shutdown) | Not applicable | These are systemd and zram-generator settings, and there is no systemd or kernel control in the guest. |
| Secure Boot, systemd-boot, always-on encryption, passwordless login | Not applicable | Under proot there is no bootloader, no UEFI and no disk of our own. |
| Floating titlebars (`omarchy-hyprland-titlebars` plugin, pinned to Hyprland 0.57.2) | Not ported | It is a Hyprland plugin `.so` built for stock Hyprland, while Omdroid runs the Android-patched Hyprland in `/opt/omarchy-android`. It would need a build against that binary. |
| New display and power panels, per-monitor display settings | In with the pin, untested | The Android display has a single virtual output. The power panel's backends (upower, power-profiles-daemon) are mostly absent under proot. |
| Fantasi, Flowtunes, Game Vibes, Fortnite/Epic | Skipped | These need GPU or cloud generation, or are x86 games. The fork's gaming path is RetroArch, plus Moonlight and GeForce NOW as Android apps (`docs/fork/gaming.md`). |

## Changes on this branch beyond the merge

- `contrib/pad7/guest/omdroid-dock-toggle`: exits with a notification when `omarchy-dock` has no
  `visibility` setting (images from before 4.6.0 final), and documents the dock on tiling
  workspaces.
- `rootfs/overlay/etc/phoshdroid/complete/setup.sh`: the omasnap comment now reflects the aarch64
  package. The behaviour is unchanged.
- This document.

## Verified on the build host (no device)

- The theme patch series (`0001`–`0011`) applies to the pinned Omarchy 4.6.0 final source, and the
  source checksum matches the lock.
- Guest script harnesses (`docs/omarchy/tools/run-guest-tests.sh`): 14 of 16 pass. The two
  failures are already present on the merge parents (see above).
- `omdroid-dock-toggle` was run against a fake `omarchy-dock`. Toggle off, toggle back to the last
  mode, and the full `cycle` order behave as expected, and on an image without `visibility` it
  exits 1. `bash -n` passes on the edited scripts.
- Gradle `:app:testOmdroidDebugUnitTest` (JDK 17, submodules at their pinned commits): 641
  tests, 0 failures, 2 skipped, `NativeAudioTest` included. This compiles the merged Kotlin.
  The lint task and the APK build were not run.

## Needs testing on the Pad 7

The APK must be built with the 0.0.37 guest assets (desktop payload, overlays, guest update
bundle) and installed. Installing restarts the session.

1. The first launch runs the guest update. Check that Folio, Omaview, Plain and omasnap are
   installed (`pacman -Q folio omaview plain omasnap`), and that `/usr/local/bin/omasnap` is no
   longer the stand-in link.
2. Desktop mode with the keyboard attached:
   - The dock appears on an empty tiling workspace and hides when the first window opens.
   - Super+D turns it off and back on.
   - Super+Shift+Alt+D cycles the modes.
   - Super+M minimizes a window to the dock, and turning the dock off brings it back.
3. Set the dock to `always` with a window open, and compare idle CPU with
   `omarchy dock background glassy` and with `none`, as in `performance.md`.
4. Android IME:
   - Composition in foot and in Chromium: an IME such as Gboard with predictions, and a CJK
     layout.
   - Hardware-keyboard shortcuts still reach Hyprland (Super with the HyperOS Action key mapped to
     Ctrl).
5. Mobile UI with the keyboard detached: the bar is drawn on each screen (#128), and the mode
   switches back to desktop when the keyboard is reattached.
6. Guest DNS and pacman: `omarchy-pkg-add-curated` installs one small package through the root
   broker. Never run a full upgrade.
7. Fork behaviour still in place:
   - The audio server has `pm=1`, the AAudio thread is idle, and audio comes back after
     `pkill pulseaudio`.
   - VFR block, theme switching (0010/0011), RetroArch menu, omdroid-sshd and SFTP, the
     messengers workspace.
8. The "Omdroid Agent" launcher entry appears next to Omdroid. Leave it unused, and check that the
   desktop session starts no llama.cpp process.
