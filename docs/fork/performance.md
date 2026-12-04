# Performance pass on the Pad 7 (December 2026)

Goal: a faster, cheaper idle Omdroid on a Xiaomi Pad 7 (Snapdragon 7+ Gen 3, Adreno 735,
3200x2136 at 120 Hz, HyperOS 2), measured before and after. Earlier rounds are summarised in
[gap-analysis.md](gap-analysis.md) section 2 and `docs/omarchy/r18-performance-audit.md`; this
pass started from what the session actually burns with the owner's normal apps open.

## How it was measured

All numbers come from the running session over SSH, nothing restarted:

- **Idle CPU**: per-process `utime+stime` deltas from `/proc/<pid>/stat` over a fixed window,
  as percent of one core (`cpusample.py`). The guest sees the app's own Android processes in
  `/proc`, so the host PulseAudio, the proot tracer and the app process (Xlorie) show up too.
  `/proc/stat` is a fake inside the guest, so there is no system total.
- **Wakeups**: voluntary plus involuntary context switches per second, summed over threads
  (`wakeups.py`). Under proot every syscall stops the tracee and wakes the tracer, so this is
  close to twice a process's syscall rate, and it is the part of the tracer's CPU a process causes.
- **Renderer A/B**: a throwaway Quickshell panel (spinning square plus a gradient, 12 s) run with
  `QT_QUICK_BACKEND=software` and with the default RHI (OpenGL on `FD735`), at 600x400 and full
  screen, counting `frameSwapped` and the CPU of the panel, Hyprland and cage.
- **Stale-frame check for VFR**: notification toast, wait 4 s with no input, then compare the X
  root (`import -window root`, what Android shows) with Hyprland's own output (`grim`);
  `magick compare -metric AE -fuzz 3%` must be 0. Same after a layer surface opens, animates and
  closes.
- **Launch time**: exec to the window appearing in `hyprctl clients`, the window sent to an
  invisible special workspace by a live window rule.
- **Boot**: `/tmp/omarchy-session.log` (xtrace with `EPOCHREALTIME`) and `/tmp/omarchy-watch.log`.

The scripts are kept outside the repo with the raw output; they hold nothing device-specific
that the repo needs.

## Before

Idle (60 s, no input, owner's apps open: three foot terminals, a parked LINE web app in
`special:messages`, a Claude Code session; screen on, 3200x2136 at 120 Hz, KGSL mode):

| Process | CPU (% of one core) | Context switches/s |
|---|---:|---:|
| host PulseAudio (`module-aaudio-sink`, thread `AudioTrack`) | **81.4** | (host process) |
| proot tracer (`libproot.so`) | 15.2 | 470 |
| Hyprland | 7.2 | 268 |
| app process (Xlorie) | 5.7 | 316 |
| cage | 4.3 | 211 |
| `omarchy-watch.py` | 2.5 | 114 |
| `omdroid-clipboard.py` | 1.7 | 101 |
| Chromium GPU process (the parked web app) | 1.4 | 68 |
| `fit-x11.py` | 0.8 | 34 |
| Quickshell | 0.4 | 25 |
| **Sum** | **~124** | |

Other baselines:

| Metric | Value |
|---|---|
| foot, exec to mapped window | 212 / 223 / 231 ms |
| start.sh to Hyprland monitor up | 3.1 s |
| start.sh to ready marker (bar and dock drawn) | 10.4 s |
| Memory in use (guest view) | 2.9 GB of 7.8 GB, no swap; Hyprland 222 MB RSS, app process 219 MB, Quickshell 109 MB |

Renderer facts from the running session: Hyprland and its clients use freedreno (`FD735`)
through KGSL; Quickshell runs `QT_QUICK_BACKEND=software` (set by `omarchy-launch-shell` for
every proot session); animations, blur and shadows are already off; `debug.vfr = false`.

## Findings

1. **The host PulseAudio was the biggest idle cost, by far.** Termux's `module-aaudio-sink`
   never stops its AAudio stream while the sink is idle and renders silence into it, in the
   low-latency performance mode, with a synchronous message round trip to the sink thread on
   every callback. 75-80 % of a core, all day, with nothing playing.
2. **`module-suspend-on-idle` is not the fix: it deadlocks this sink.** Loaded live with
   `pactl load-module module-suspend-on-idle`, PulseAudio's CPU went from 1639 ticks per 20 s to
   0, and the server never answered again: the sink thread calls `AAudioStream_close()` while the
   data callback is blocked in `pa_asyncmsgq_send()` waiting for that same thread (main thread,
   callback thread and sink thread all in `futex_wait`). The module's `no_close_hack` only swaps
   the close for a stop and then opens a new stream on every resume without closing the old one.
3. **The render loop at idle.** With `vfr = false` Hyprland renders at the parent's frame rate
   with nothing changing, and cage, Xlorie and the proot tracer answer every frame. Turning VFR
   on live took Hyprland from 7.4 % to under 0.9 %, cage from 5.3 % to under 0.9 %, the app
   process from 6.0 % to 3.6 % and the tracer from 15-20 % to 11.6 %: about a fifth of a core.
   The reason VFR was off (a lost last frame, `docs/omarchy/r10-damage.md`) did not reproduce:
   0 stale frames in 20 toast fades and 6 layer-surface open/animate/close cycles (control with
   VFR off: 0 in 3).
4. **The refresh rate is not the lever.** Setting the monitor to 60 Hz live changed nothing at
   idle (the loop follows the parent's frame callbacks, not Hyprland's mode). Reverted.
5. **Quickshell on the GPU does not pay.** OpenGL on `FD735` works (`Created QRhi with backend
   OpenGL`), but both backends produced the same frame rate (54 fps for a 600x400 panel,
   20 fps full screen) and the panel's own CPU was equal or higher on GL. The cost is in
   Hyprland: it spent about 50 % of a core for that 20 fps full-screen animation in either case
   (the readback into the nested SHM buffer). Software stays.
6. **Pollers.** The clipboard bridge woke 20 times a second (50 ms `select` plus a file stat) and
   the layer watcher 4 times a second; both already wake on X events, so the fixed tick only
   paced fallback checks.

## Changes

| # | Change | Where | Live now? | Revert |
|---|---|---|---|---|
| 1 | VFR on: a marked `-- >>> omdroid perf >>>` block in `looknfeel.lua` with `hl.config({ debug = { vfr = true } })`, written by the complete hook | `complete/omdroid-hypr-block.py --block perf`, `complete/setup.sh` | applied live with `hyprctl dispatch` during the pass; the block needs the new overlay (APK) or a hand-written copy of it in the user's `looknfeel.lua` | `OMDROID_COMPLETE_VFR=0` in `session.env`; live: `hyprctl dispatch 'hl.config({debug={vfr=false}})'` |
| 2 | Host PulseAudio asks for the power-saving AAudio mode (`module-aaudio-sink pm=1`), and is restarted when it exits on its own (at most 3 times in 5 minutes) | `app/.../proot/NativeAudio.kt`, test `NativeAudioTest.kt` | needs a new APK | revert the commit |
| 3 | Clipboard bridge wakes on a notify pipe written by its `wl-paste --watch` command; the fallback tick is 2 s instead of 50 ms | `complete/omdroid-clipboard.py` (`OMDROID_CLIPBOARD_IDLE`) | needs the new overlay (APK) | `OMDROID_CLIPBOARD_IDLE=0.05` in `session.env` |
| 4 | Layer watcher ticks every 1 s instead of 250 ms once the desktop is ready and nothing is settling; X root events still wake it at once | `omarchy-watch.py` (`OMDROID_WATCH_IDLE_POLL`) | needs the new overlay (APK) | `OMDROID_WATCH_IDLE_POLL=0.25` in `session.env` |
| 5 | `fit-x11.py` fallback poll 1 s instead of 250 ms | `start.sh` | needs the new overlay (APK) | revert the line |

## After

Measured live on the same session (20 s windows, no input), with VFR on (change 1):

| Process | Before (% of one core) | After |
|---|---:|---:|
| Hyprland | 7.2-7.4 | < 0.9 |
| cage | 4.3-5.3 | < 0.9 |
| app process (Xlorie) | 5.7-6.0 | 3.6 |
| proot tracer | 15.2-19.9 | 11.6 |
| **Desktop chain total** | **~33** | **~17** |

Not yet measured on the device, because they need the new overlay or APK (the session ended
during the pass, see below, and could not be reached again before the commit):

| Change | Before | Expected after | Basis |
|---|---:|---:|---|
| 2, host PulseAudio | 81 % of a core | well under 10 % | power-saving AAudio buffers wake every ~20-40 ms instead of every few ms; to be confirmed with `cpusample.py` after the APK |
| 3, clipboard bridge | 101 wakeups/s, 1.7 % | ~1/s | 50 ms tick replaced by 2 s plus event wakeups |
| 4, layer watcher | 114 wakeups/s, 2.5-3 % | ~30/s | 250 ms tick replaced by 1 s once ready |
| fit-x11.py fallback poll (start.sh) | 34 wakeups/s, 0.8 % | ~9/s | 250 ms to 1 s; X events still wake it |

Each wakeup above is also a tracer stop, so the tracer's share falls with them.

Unchanged: foot launch (about 220 ms), boot to ready marker (10.4 s; the watcher keeps its
250 ms tick until the marker is written, so the readiness check is not slowed).

How to verify after the APK: `cpusample.py 60` and `wakeups.py 30` at idle, compare with the
Before table; `vfr-stale-test.sh 20 true` for the VFR check.

## Tried, not kept

- `module-suspend-on-idle` (finding 2): deadlocks the server.
- 60 Hz monitor mode (finding 4): no effect at idle.
- Quickshell on OpenGL (finding 5): no gain; the software backend stays.
- Chromium launch timing with a fresh profile: the session ended while a second, cold Chromium
  was starting next to the parked web app (cause not established: no adb access at the time).
  Do not repeat that measurement on a loaded session without logcat running.

## Not done, worth doing

- **Patch `module-aaudio-sink`** so the sink pauses its stream on suspend without closing it
  and without a blocking send from the callback; then `module-suspend-on-idle` makes idle audio
  free. Needs a rebuilt Termux PulseAudio module in the bootstrap.
- **Hyprland's per-frame readback** (finding 5) is what limits full-screen animation to about
  20 fps at 3200x2136. The damage patch already limits what cage and Xlorie copy; the readback
  itself is still whole-frame.
- Quickshell takes about 7 s from Hyprland up to the bar on a cold start; the QML cache is
  populated, so the time is elsewhere (plugin loads, software raster of the first frame).
