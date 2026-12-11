# Pinned Omarchy Android adaptations

`../../desktop.lock.json` pins Omarchy **4.6.0**, resolved commit
`1b37ae97a9c2f52ed8ad156182f6b6505175d10e`, and its source archive checksum.
`package-desktop.py` applies these patches with `git apply --check`, copies the
maintained Android bridge from the overlay, and builds a deterministic payload.
Neither a moving branch nor `latest` selects the desktop source.

The patch retains the upstream UI and command behavior while adapting:

- Shell launch, application launch and IPC to a guest without user systemd.
- Plugin discovery to the prebuilt, length-framed index. First-party adapters
  live inside their original source directories, preserving upstream trust checks.
- Wi-Fi, Bluetooth and audio to the existing Android bridge, using native
  Omarchy panel components and retaining Android's permission/confirmation flow.
- Display controls to the nested output, and services without guest hardware.
- Codex launch to Omdroid's existing explicit consent wrapper.
- Version reporting and desktop updates to the APK's pinned release.
- Agent usage refresh after the startup cover finishes, with at most two
  collectors running concurrently under PRoot. Cached records remain visible;
  explicit refreshes and the normal periodic refresh are retained.
- On-demand bar-widget components: the built-in bar publishes all
  widget metadata, but imports a widget implementation only when configured in
  the layout. Native sessions retain upstream lazy loading; custom bars keep their eager catalogue.
- Cacheable shared QML modules: Commons and Ui retain their module identifiers
  while loading from the APK's fixed `/usr/share/omarchy` installation path.
- Initial wallpaper path reuse under PRoot: consume the launcher's resolved
  path once; later service creation and plugin reload resolve the current link.
- Theme switching under PRoot and the software scene graph
  (`0010-theme-switching-under-proot.patch`). Quickshell runs with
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
  (`0011-faster-theme-switch-under-proot.patch`). One single-threaded PRoot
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
v0.1.1 (MIT; see `LICENSE.android`). They are rebased here onto the selected current source rather than
applying the old patches with rejected hunks. Existing Omdroid Android controls
are likewise ported to the current upstream panels. The source tree retains
Omarchy's own license.

The package locks and owned graphics package select the current compatible
Hyprland, aquamarine, Mesa, Qt and Quickshell cohort. See
`../../guest-update/README.md` for signed full guest migration and user-package
preservation. The desktop payload alone does not upgrade guest packages.

Agent collection retains current Omarchy's two-worker limit on both native and
PRoot sessions. The Android adaptation waits directly on tracked child PIDs,
avoiding repeated jobs/wc subprocesses, and defers the initial automatic refresh
until desktop readiness. Provider filters, error status, manual refresh and
periodic refresh are covered by the packaged scheduler/QML tests.

Patch number 0006 is reserved for the startup-cover follow-up. Patch 0007
carries the landed icon-scan change. Package-provider and custom-launcher preservation use 0008 and
0009 so this series has no duplicate sequence numbers.

The final 4.6.0 port preserves upstream command discovery in `/usr/bin` and
uses the current effective bar configuration when deciding which widgets to
load. Custom bars retain access to the full widget catalogue.

Patch `0012-defer-optional-services.patch` defers non-visual / non-critical-for-first-frame
services (`omarchy.local-models`, `omarchy.remote-session`, `omarchy.nightlight`,
`omarchy.polkit`, `omarchy.lock`, `omarchy.idle`, `omarchy.battery`, `omarchy.media`)
under `OMARCHY_PROOT=1` until `Commons.Startup.ready` flips true (with a 10 s safety
fallback timer and `OMDROID_DEFER_SERVICES=0` opt-out), so background, bar, dock and
notifications draw the first frame without waiting on synchronous QML compilation of
optional services. Explicit on-demand `ensureService(id)` calls still load immediately.

### `0013-eliminate-menu-apps-hiccups.patch`

Eliminates the `SUPER+SPACE > Apps` stutter and redundant shell rescans under proot:
- `MenuModel.js`, `Menu.qml`, `shell.qml`, `Dock.qml`: dispatches zero-arg
  `omarchy-shell <plugin> <method>` actions (such as `omarchy-shell omarchy.dock apps`)
  in-process through `shell.callIfLoaded()` (extended to check `serviceFor(id)` as well
  as `panelLoaders`), saving ~350 ms and a `bash` + `qs ipc` fork on every transition.
- `Menu.qml`, `AppGrid.qml`, `AppLibrary.qml`: stops re-running the ~500 ms icon-tree
  `find | awk` scan and the ~420 ms `omarchy-launch-versions` (`pacman -Qo`) scan on
  every Menu or AppGrid open. Icons stay change-driven (`DesktopEntries` and
  `icons.revision`), versions warm once 8 s after shell startup and refresh on grid close
  at most every 10 minutes (or after desktop-entry changes), and `onExited` skips
  reassigning `iconIndex` / `versions` when their deterministic digest is unchanged so
  scrolling never hits a QML binding storm.
