# Gaming on Omdroid

Omarchy's gaming features (`manual/26-gaming.md`, `bin/omarchy-install-gaming-*`,
`bin/omarchy-games-*`) assume an x86 PC with pacman, kernel modules and a DRM display. This
note maps each of them to what works inside Omdroid (Arch Linux ARM under proot in an Android
app), and describes the pieces in `rootfs/overlay/etc/phoshdroid/gaming/`.

Status: guest side deployed and probed on a Pad 7 (host 0.0.27, 2026-12-03): hardware GL
(`FD735`) and Turnip Vulkan in the session, RetroArch installed with 0 missing libraries, cores
load (headless). On-screen play, the menu rows and controllers still need a hands-on pass. The
Kotlin part (`AndroidApps.kt`) is not compiled yet (the submodules were not checked out).

## What the platform gives a game

| | In the guest | Consequence |
|---|---|---|
| GPU | Patched Mesa 26.3-devel: freedreno GL on `/dev/kgsl-3d0` (`MESA_LOADER_DRIVER_OVERRIDE=kgsl`; EGL renderer `FD735` on a Pad 7) and the Turnip ICD (`VK_ICD_FILENAMES`, `Turnip Adreno (TM) 735`). Software sessions get llvmpipe and no Vulkan. | GL/GLES clients can be hardware accelerated. Chromium's "drmGetDevices2 ... Permission denied" is its DRM probe failing, not the GPU: it renders through ANGLE on Turnip. |
| Display | Hyprland reads its frame back into a SHM swapchain, cage (pixman) and Xlorie copy it again. | Every full-screen frame is copied on the CPU at panel resolution. 60 fps full-screen video or 3D is the weak point of the stack, whatever the GPU does. Unmeasured for games. |
| Video decode | No V4L2/VA-API. ffmpeg on the CPU. | Cloud and PC streaming in the guest decode H.264/AV1 in software. |
| Input | Keyboard, mouse and touch arrive through Xlorie and Wayland. `/dev/input` is denied by Android, there is no uinput. Termux:X11 does not forward gamepad buttons or axes. | No desktop app sees a controller (SDL, RetroArch udev, Chromium Gamepad API). |
| Audio | Host PulseAudio at `tcp:127.0.0.1:4715`. | Works; a little extra latency. |
| CPU | Native aarch64; ptrace makes syscalls slow, not arithmetic. | Emulator cores run at native speed. No x86. |
| Packages | Image pinned (openssl 3.6, Qt 6.11, ffmpeg 9.0). Arch Linux ARM has moved on (openssl 4, Qt 6.12). | Today's `retroarch` and `moonlight-qt` packages need `libssl.so.4`/`libcrypto.so.4` and `Qt_6.12` symbols: pacman installs them without complaint and they cannot start. Only self-contained user-level builds are safe. |

## Verdicts

| Upstream feature | Verdict | Why / what Omdroid does |
|---|---|---|
| RetroArch + cores | **Works in the guest** (user-level) | libretro's own aarch64 build needs only libraries the image has (SDL2, GL/EGL, Wayland, Pulse, ALSA, udev, v4l2). `omdroid-install-gaming-retroarch` installs it with 14 cores, touch overlays and assets under `~/.local/share/omdroid-gaming`. No pacman. Expect full speed for NES, SNES, GB/GBC/GBA, Mega Drive, PC Engine, arcade (FBNeo) and PS1; N64 and PSP depend on the GL path and the display copy, and are a "try it"; PS2, GameCube, Saturn are not realistic. |
| RetroArch Game Launcher | **Works** | `omdroid-games-retro-install`: upstream's script with the user-level core directory and wrapper. |
| RetroArch, serious play | **Android app** | Native RetroArch draws straight to the panel with Vulkan and sees controllers. `~/Games/{roms,bios,saves,states}` live on Android storage when it is granted, so both share them. |
| Game Vibes | **Works as shipped** | Static three.js games opened as a Chromium web app. Nothing to port; needs WebGL in Chromium (check on device). |
| Xbox Cloud Gaming | **Android app**; web app kept | The web app loads in guest Chromium, but with software decode, the CPU-copied display and no Gamepad API it only suits touch or keyboard titles. The menu opens the Android app (Game Pass/Xbox, else xbox.com/play in the Android browser). |
| GeForce NOW | **Android app** | Upstream's installer is an x86 flatpak. The Android app has hardware decode and controllers. |
| Moonlight | **Android app** | `moonlight-qt` from the repositories cannot start on the pinned image (see above) and would decode on the CPU. |
| Steam, Lutris, Heroic, Battle.net, lib32 drivers, Minecraft launcher | **Not possible; streaming instead** | x86 programs. box64/FEX + Wine under proot means double translation with every syscall traced, no 32-bit userland, no anti-cheat, and Proton's Vulkan stack has never been run here. Use Steam Link or Moonlight (Android) against a PC, over the LAN or Tailscale. Windows games on the tablet itself belong to an Android runner (Winlator and similar), outside the guest. |
| Xbox controllers (xpadneo) | **Android side only**, bridge planned | A kernel module cannot be loaded. Pair in Android: Android apps use the controller directly. Desktop apps need the bridge below. |
| Gaming tools (MangoHud, Gamescope, GameMode) | **Not applicable**, row hidden | They need DRM/KMS, a real compositor session or root, and the pacman install would touch the pinned graphics stack. |

## Pieces

`rootfs/overlay/etc/phoshdroid/gaming/bin/`, linked into `/usr/local/bin` by
`complete/setup.sh` (`OMDROID_COMPLETE_GAMING=0` turns it off):

- `omdroid-gaming` — `android-app <key>` (open the Android app through the host), `controllers`,
  `explain <topic>`, `probe` (GPU, Vulkan, input, audio, storage; records the RetroArch video
  driver in `~/.config/omdroid/gaming.env`), `keys`.
- `omdroid-install-gaming-retroarch` — the user-level install; `--remove` undoes it.
- `omdroid-retroarch` (also `retroarch`) — starts it with the probed video driver
  (`gl`, `vulkan`, `sdl2`, or `software` for llvmpipe).
- `omdroid-games-retro-install` — one launcher entry per game.
- `omdroid-gaming-menu.py` — a marked block in `~/.config/omarchy/extensions/omarchy-menu.jsonc`
  that rewrites Install > Gaming and Remove > Gaming (same mechanism as `omdroid-menu-ext.py`,
  own markers). Rows that cannot work are hidden; one "Windows games" row explains them.
- `applications/omdroid-android-*.desktop` — launcher entries for the Android apps.

Host (`app/src/main/kotlin/com/phoshdroid/app/settings/AndroidApps.kt`): the request mailbox
accepts `app-<key>` for a fixed table of apps. The guest never names a package or URL. The host
publishes the keys to `/tmp/omdroid-android/apps`; without that file (an older APK)
`omdroid-gaming android-app` tells the user which app to open and hands the screen back to
Android (`omdroid-session home`). Contract: `docs/omarchy/launch-contract.md` section 13.

RetroArch builds are libretro's nightlies (`buildbot.libretro.com/nightly/linux/aarch64`),
unsigned and unpinned: the installer checks `ldd` before it replaces anything, nothing more.

## Controllers: the bridge that is missing

A Bluetooth or USB pad paired in Android reaches the focused activity as `KeyEvent`s
(`SOURCE_GAMEPAD`, `KEYCODE_BUTTON_*`) and `MotionEvent`s (`SOURCE_JOYSTICK`, `AXIS_X/Y/Z/RZ`,
triggers, `AXIS_HAT_X/Y`). In Termux:X11 the buttons go through `LorieView.dispatchKeyEvent` to
`InputEventSender.sendKeyEvent` with scancodes above the X keycode range, and joystick motion
goes to the pointer handler: neither becomes anything a game can read. (Android may synthesise
D-pad arrow keys from the hat when the events go unhandled; whether that reaches the guest as
arrow keys is the first thing to test with a real pad.)

Plan, smallest first:

1. **Host capture, RetroArch first (about 1-2 days).** In the X activity, claim
   `SOURCE_GAMEPAD`/`SOURCE_JOYSTICK` events before the existing handlers (one
   `dispatchKeyEvent`/`dispatchGenericMotionEvent` branch in the Termux:X11 fork, behind a
   preference), keep per-device state, and send it to RetroArch's built-in network gamepad
   (`network_remote_enable`, UDP `127.0.0.1:55400` + player; the libretro build has it). Host
   and guest share the loopback, so no guest daemon is needed. Kotlin: an `InputDevice` listener
   for connect/disconnect, a mapper to the RetroPad bitmask and analog pairs, a UDP sender;
   unit-testable mapping table. Guest: two `retroarch.cfg` keys. This makes RetroArch fully
   playable with a controller and touches nothing else.
2. **Generic guest joystick (about 3-5 days).** The host writes Linux `input_event` records to
   a unix socket in the shared `/tmp`; an `LD_PRELOAD` library in the guest answers
   `open("/dev/input/eventN")`, the `EVIOCG*` ioctls and `read` from that socket, with
   `SDL_JOYSTICK_DISABLE_UDEV=1` so SDL scans `/dev/input` instead of asking udev. Covers SDL2
   and SDL3 programs (most native games and emulators). C, about 500 lines, testable on a PC.
3. **Chromium Gamepad API (about 1-2 days, optional).** Chromium needs udev, which the preload
   cannot fake cheaply. A small extension that overrides `navigator.getGamepads()` from a
   localhost WebSocket fed by the same host stream would make cloud gaming in the guest take a
   controller; given the decode and display costs it is the least valuable step.

Until step 1 exists: on-screen pad (enabled by the installer) or keyboard in the guest, and the
Android apps for anything that needs a controller.

## Test list for a device

`omdroid-gaming probe` first; then RetroArch with the `2048` and `Mr.Boom` cores (no ROM
needed) for video, audio and touch overlay; a ROM per system for speed; Game Vibes for WebGL;
each Android-app row with the old and the new host; a paired pad for the D-pad question above.
