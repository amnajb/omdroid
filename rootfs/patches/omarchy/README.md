# Pinned Omarchy Android adaptations

`../../desktop.lock.json` pins Omarchy **v4.6.0-rc1**, resolved commit
`745271ccd293fc2e7a233b269004a9926a5c6cb4`, and its source archive checksum.
`package-desktop.py` applies these patches with `git apply --check`, copies the
maintained Android bridge from the overlay, and builds a deterministic payload.
Neither a moving branch nor `latest` selects the desktop source.

The patch retains the upstream 4.6 UI and command behavior while adapting:

- Shell launch, application launch and IPC to a guest without user systemd.
- Plugin discovery to the prebuilt, length-framed index. First-party adapters
  live inside their original source directories, preserving 4.6's trust checks.
- Wi-Fi, Bluetooth and audio to the existing Android bridge, using native
  Omarchy panel components and retaining Android's permission/confirmation flow.
- Display controls to the nested output, and services without guest hardware.
- Codex launch to Omdroid's existing explicit consent wrapper.
- Version reporting and desktop updates to the APK's pinned release.
- Agent usage refresh after the startup cover finishes, with at most two
  collectors running concurrently under PRoot. Cached records remain visible;
  explicit refreshes and the normal periodic refresh are retained.
- On-demand bar-widget components under PRoot: the built-in bar publishes all
  widget metadata, but imports a widget implementation only when configured in
  the layout. Native sessions and custom bars retain eager component loading.
- Cacheable shared QML modules: Commons and Ui retain their module identifiers
  while loading from the APK's fixed `/usr/share/omarchy` installation path.
- Initial wallpaper path reuse under PRoot: consume the launcher's resolved
  path once; later service creation and plugin reload resolve the current link.
- Theme switching under PRoot and the software scene graph
  (`0006-theme-switching-under-proot.patch`). Quickshell runs with
  `QT_QUICK_BACKEND=software`, which draws neither item layers nor shader
  effects: the theme and background pickers showed empty frames because each
  preview sat in a masked layer, and the wallpaper reveal hid the incoming
  image. There the picker draws plain clipped cards and the wallpaper changes
  in one step. `omarchy-theme-set` stages the wallpapers bundled in
  `/etc/phoshdroid/backgrounds` for a theme that would otherwise have none
  (the payload has no `omarchy-themes-backgrounds`), takes no hard-linked
  wallpaper snapshots (link2symlink rewrote the owner's files), skips the
  intro, OWE and keyboard-backlight probes, and writes the browser colour
  policy in place instead of through pkexec. `omarchy-theme-bg-generate`
  names the Omarchy font by file when fontconfig does not list it.
  `/etc/phoshdroid/complete/bin/omdroid-theme-backgrounds` installs the
  built-in themes' real stills into the owner's background directory.
- Faster theme switches under PRoot
  (`0007-faster-theme-switch-under-proot.patch`). One single-threaded PRoot
  traces every guest process, so a switch costs roughly what it starts:
  about 20 ms per process and 85 ms per `pgrep`/`pkill` scan of `/proc`. On
  the Pad 7 `omarchy-theme-set` went from about 2.0 s to about 1.1 s with the
  same rendered theme files. Under `OMARCHY_PROOT=1` it reads `/proc` once in
  the shell and starts no reload for a program that is not running (kitty,
  ghostty, btop, opencode, helix, hunk); applies the theme's border colors
  with `hyprctl eval` before the shell transition and leaves the full
  `hyprctl reload`, which stalls the compositor for about half a second, to
  the deferred batch; starts the foot retint alongside the shell transition;
  and draws the icon set in the deferred batch instead of waiting on it.
  Independent of PRoot, `omarchy-theme-set-foot` finds terminals, children
  and their ptys in one pass over `/proc` on kernels without
  `CONFIG_PROC_CHILDREN` (Android's) instead of a `pgrep -P` and a `readlink`
  per terminal, `omarchy-theme-color --all` sorts through a pipe instead of a
  temporary file, `omarchy-theme-set-templates` keeps its scratch files in one
  directory, and the theme name is normalised without `sed` and `tr`.

The older runtime adaptations originate in BlackFireAlex/omarchy-android
v0.1.1 (MIT; see `LICENSE.android`). They are rebased here onto 4.6 rather than
applying the old patches with rejected hunks. Existing Omdroid Android controls
are likewise ported to the current upstream panels. The source tree retains
Omarchy's own license.

The existing Hyprland, aquamarine, Mesa, Qt and Quickshell binaries remain
pinned by the base bundle and Omdroid's compositor packages. This does not run
desktop package migrations, install Omarchy's entire desktop application set,
or perform an Arch system upgrade. Application packages already installed by
the user remain in place.
