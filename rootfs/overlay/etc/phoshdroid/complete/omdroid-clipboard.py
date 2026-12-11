#!/usr/bin/env python3
"""Carry text between the guest Wayland clipboard and the X display Termux:X11 serves.

Under cage nothing turns a Wayland data offer into an X selection, so the two
clipboards are separate worlds: `wl-copy` then `wl-paste` works inside Hyprland,
while an X client on :0 reads `CLIPBOARD owner=0x0`. Android only ever talks to
the X side (Xlorie forwards a selection owner's text to Android, and takes the
selection itself when Android copies), so nothing reaches Android without this.

Two directions, one process:

  Wayland -> X   `wl-paste --watch` hands us each new text; we take CLIPBOARD on
                 :0 with our own window and answer TARGETS and the text targets.
                 Xlorie's SelectionSetOwner callback then forwards it to Android.
  X -> Wayland   XFixes tells us when CLIPBOARD changes owner; an owner that is
                 not us means someone else (Xlorie, after an Android copy) has
                 text. We convert it, read the property and run `wl-copy`.

Guard: a text that equals the one we last carried in either direction is dropped,
so an Android copy does not echo back into Android through the Wayland loop.
Text only, capped at OMDROID_CLIPBOARD_MAX bytes (1 MiB), no INCR transfers and
no images.

usage: omdroid-clipboard.py [-v]
  -v   log every selection change to OMDROID_CLIPBOARD_LOG (default
       /tmp/omdroid-clipboard.log); without it only start-up and errors are logged.
Switch: OMDROID_CLIPBOARD_BRIDGE=0 keeps this from being started at all (the
complete hook reads it).
"""
import ctypes
import hashlib
import importlib.machinery
import importlib.util
import os
import select
import subprocess
import sys
import time

VERBOSE = "-v" in sys.argv[1:] or bool(os.environ.get("OMDROID_CLIPBOARD_DEBUG"))
LOG_PATH = os.environ.get("OMDROID_CLIPBOARD_LOG", "/tmp/omdroid-clipboard.log")
MAX_BYTES = int(os.environ.get("OMDROID_CLIPBOARD_MAX", "1048576"))
MAX_IMAGE_BYTES = int(os.environ.get("OMDROID_CLIPBOARD_IMAGE_MAX", str(8 * 1024 * 1024)))
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
DISPLAY = os.environ.get("DISPLAY", ":0")
X_WAIT = float(os.environ.get("OMDROID_CLIPBOARD_X_WAIT", "60"))
WL_WAIT = float(os.environ.get("OMDROID_CLIPBOARD_WL_WAIT", "60"))
# Longest sleep of the loop. Both directions wake it at once (X events on the display fd, a
# guest copy through the watch's notify pipe), so this only paces the fallback checks (the
# file stamp, a dead wl-paste). It was a fixed 50 ms tick: 20 wakeups a second, each a few
# proot-traced syscalls, for a clipboard that changes a few times an hour.
IDLE_S = float(os.environ.get("OMDROID_CLIPBOARD_IDLE", "2.0"))

LOG = open(LOG_PATH, "w", buffering=1) if LOG_PATH else None


def say(msg):
    if LOG:
        LOG.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


def debug(msg):
    if VERBOSE:
        say(msg)


_CLIPHIST_MOD = False  # False = unloaded, None = unavailable, module = loaded


def _load_cliphist():
    global _CLIPHIST_MOD
    if _CLIPHIST_MOD is not False:
        return _CLIPHIST_MOD
    if os.environ.get("OMDROID_CLIPHIST", "1") == "0":
        _CLIPHIST_MOD = None
        return None
    here = os.path.dirname(os.path.realpath(__file__))
    candidates = [
        os.environ.get("OMDROID_CLIPHIST_BIN", ""),
        os.path.join(here, "bin", "omdroid-cliphist"),
        "/etc/phoshdroid/complete/bin/omdroid-cliphist",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            try:
                loader = importlib.machinery.SourceFileLoader("omdroid_cliphist", path)
                spec = importlib.util.spec_from_loader("omdroid_cliphist", loader)
                if spec is not None:
                    mod = importlib.util.module_from_spec(spec)
                    loader.exec_module(mod)
                    _CLIPHIST_MOD = mod
                    return mod
            except Exception as exc:  # noqa: BLE001 - history must never break the bridge
                say("cliphist load failed: %s" % exc)
                break
    _CLIPHIST_MOD = None
    return None


def record_history(kind, payload, digest=None, source="guest", sensitive=False):
    """Append a clipboard event to omdroid-cliphist in-process (zero forks/wakeups)."""
    if sensitive:
        return
    mod = _load_cliphist()
    if mod is None:
        return
    try:
        if kind == "image/png":
            mod.record_image(payload, digest=digest, source=source)
        elif kind == "text":
            mod.record_text(payload, source=source, sensitive=sensitive)
    except Exception as exc:  # noqa: BLE001
        debug("cliphist record failed: %s" % exc)


# --- Xlib through ctypes -----------------------------------------------------------
x11 = ctypes.CDLL("libX11.so.6")
xfixes = ctypes.CDLL("libXfixes.so.3")

Window = ctypes.c_ulong
Atom = ctypes.c_ulong
Time = ctypes.c_ulong
Bool = ctypes.c_int

x11.XOpenDisplay.restype = ctypes.c_void_p
x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
x11.XDefaultRootWindow.restype = Window
x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x11.XCreateSimpleWindow.restype = Window
x11.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, Window, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
                                    ctypes.c_ulong, ctypes.c_ulong]
x11.XInternAtom.restype = Atom
x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, Bool]
x11.XSetSelectionOwner.argtypes = [ctypes.c_void_p, Atom, Window, Time]
x11.XGetSelectionOwner.restype = Window
x11.XGetSelectionOwner.argtypes = [ctypes.c_void_p, Atom]
x11.XConvertSelection.argtypes = [ctypes.c_void_p, Atom, Atom, Atom, Window, Time]
x11.XChangeProperty.argtypes = [ctypes.c_void_p, Window, Atom, Atom, ctypes.c_int,
                                ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
x11.XGetWindowProperty.argtypes = [ctypes.c_void_p, Window, Atom, ctypes.c_long,
                                   ctypes.c_long, Bool, Atom,
                                   ctypes.POINTER(Atom), ctypes.POINTER(ctypes.c_int),
                                   ctypes.POINTER(ctypes.c_ulong),
                                   ctypes.POINTER(ctypes.c_ulong),
                                   ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte))]
x11.XFree.argtypes = [ctypes.c_void_p]
x11.XSendEvent.argtypes = [ctypes.c_void_p, Window, Bool, ctypes.c_long,
                           ctypes.c_void_p]
x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
x11.XPending.argtypes = [ctypes.c_void_p]
x11.XFlush.argtypes = [ctypes.c_void_p]
x11.XSync.argtypes = [ctypes.c_void_p, Bool]
x11.XConnectionNumber.argtypes = [ctypes.c_void_p]
x11.XConnectionNumber.restype = ctypes.c_int

xfixes.XFixesQueryExtension.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                        ctypes.POINTER(ctypes.c_int)]
xfixes.XFixesSelectSelectionInput.argtypes = [ctypes.c_void_p, Window, Atom, ctypes.c_ulong]

XFIXES_SET_SELECTION_OWNER_NOTIFY = 1
XFIXES_SELECTION_WINDOW_DESTROY_NOTIFY = 2
XFIXES_SELECTION_CLIENT_CLOSE_NOTIFY = 4
XFIXES_SELECTION_NOTIFY_MASK = (XFIXES_SET_SELECTION_OWNER_NOTIFY
                                | XFIXES_SELECTION_WINDOW_DESTROY_NOTIFY
                                | XFIXES_SELECTION_CLIENT_CLOSE_NOTIFY)

SelectionRequest = 30
SelectionNotify = 31
CurrentTime = 0
NoEventMask = 0


class XSelectionRequestEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("owner", Window), ("requestor", Window), ("selection", Atom),
                ("target", Atom), ("property", Atom), ("time", Time)]


class XSelectionEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("requestor", Window), ("selection", Atom), ("target", Atom),
                ("property", Atom), ("time", Time)]


EVENT_BYTES = 192  # sizeof(XEvent) on 64-bit: 24 longs


def atom(display, name):
    return x11.XInternAtom(display, name.encode(), False)


def open_display(wait):
    """X may not exist yet: start.sh runs hooks before cage has its X server up."""
    deadline = time.time() + wait
    while True:
        dpy = x11.XOpenDisplay(DISPLAY.encode())
        if dpy:
            return dpy
        if time.time() >= deadline:
            return None
        time.sleep(0.5)


# --- the bridge --------------------------------------------------------------------
class Bridge:
    def __init__(self, dpy):
        self.dpy = dpy
        self.root = x11.XDefaultRootWindow(dpy)
        self.a_clipboard = atom(dpy, "CLIPBOARD")
        self.a_targets = atom(dpy, "TARGETS")
        self.a_utf8 = atom(dpy, "UTF8_STRING")
        self.a_string = atom(dpy, "STRING")
        self.a_text = atom(dpy, "TEXT")
        self.a_text_plain = atom(dpy, "text/plain;charset=utf-8")
        self.a_png = atom(dpy, "image/png")
        self.a_pw_hint = atom(dpy, "x-kde-passwordManagerHint")
        self.a_prop = atom(dpy, "OMDROID_CLIPBOARD")
        self.window = x11.XCreateSimpleWindow(dpy, self.root, -10, -10, 1, 1, 0, 0, 0)
        self.last_text = None        # the text we believe both sides hold
        self.last_set_on_x = None    # the text we last made the X selection owner for
        self.last_image_hash = None  # sha256 of the PNG we believe both sides hold
        self.last_set_image = None   # raw PNG bytes we serve on X when current_x_kind == "image/png"
        self.last_set_image_hash = None
        self.current_x_kind = None   # "text" | "image/png" | None
        self.x_sensitive = False
        self.pending = None          # ("targets"|"text"|"image/png", timestamp)
        self.wl: "WaylandWatch | None" = None   # set once the watch starts
        self.copies = []             # live wl-copy processes, newest last
        ev = ctypes.c_int()
        er = ctypes.c_int()
        self.have_xfixes = bool(xfixes.XFixesQueryExtension(dpy, ctypes.byref(ev), ctypes.byref(er)))
        if self.have_xfixes:
            xfixes.XFixesSelectSelectionInput(dpy, self.root, self.a_clipboard,
                                              XFIXES_SELECTION_NOTIFY_MASK)
            self.xfixes_base = ev.value
            say("x: XFixes %d.%d, watching CLIPBOARD" % (ev.value, er.value))
        else:
            self.xfixes_base = None
            say("x: no XFixes, Android-to-guest copies will not be picked up")
        x11.XFlush(dpy)

    # --- X -> Wayland ---
    def handle_x_changed(self):
        owner = x11.XGetSelectionOwner(self.dpy, self.a_clipboard)
        debug("x: CLIPBOARD owner=%#x" % (owner or 0))
        if owner in (0, self.window):
            return
        self.pending = ("targets", time.time())
        x11.XConvertSelection(self.dpy, self.a_clipboard, self.a_targets, self.a_prop,
                              self.window, CurrentTime)
        x11.XFlush(self.dpy)

    def read_property_raw(self, req_type, max_bytes):
        actual_type = Atom()
        actual_format = ctypes.c_int()
        nitems = ctypes.c_ulong()
        after = ctypes.c_ulong()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        status = x11.XGetWindowProperty(self.dpy, self.window, self.a_prop, 0,
                                        max(1, max_bytes // 4), False, req_type,
                                        ctypes.byref(actual_type),
                                        ctypes.byref(actual_format),
                                        ctypes.byref(nitems), ctypes.byref(after),
                                        ctypes.byref(data))
        if status != 0 or not data:
            return None, 0, 0, 0
        try:
            if actual_format.value == 8:
                nbytes = nitems.value
            elif actual_format.value == 16:
                nbytes = nitems.value * 2
            elif actual_format.value == 32:
                nbytes = nitems.value * ctypes.sizeof(ctypes.c_ulong)
            else:
                nbytes = 0
            raw = ctypes.string_at(data, nbytes) if nbytes else b""
        finally:
            x11.XFree(ctypes.cast(data, ctypes.c_void_p))
        return raw, actual_type.value, actual_format.value, after.value

    def read_targets(self):
        raw, _, fmt, _ = self.read_property_raw(ctypes.c_ulong(0), 65536)
        if not raw or fmt != 32:
            return []
        unit = ctypes.sizeof(ctypes.c_ulong)
        count = len(raw) // unit
        arr = (ctypes.c_ulong * count).from_buffer_copy(raw[:count * unit])
        return list(arr)

    def read_property(self):
        raw, _, _, after = self.read_property_raw(ctypes.c_ulong(0), MAX_BYTES)
        if raw is None:
            return None
        if after:
            raw = raw[:MAX_BYTES]
        try:
            text = raw.decode("utf-8", "replace")
        except Exception:
            return None
        if text and text[-1] == "\x00":
            text = text[:-1]
        return text

    def read_image_property(self):
        raw, _, fmt, after = self.read_property_raw(ctypes.c_ulong(0), MAX_IMAGE_BYTES)
        if raw is None or fmt != 8 or after > 0:
            if after > 0:
                say("x -> wayland: image exceeded %d byte cap; skipped" % MAX_IMAGE_BYTES)
            return None
        if not raw.startswith(PNG_MAGIC):
            return None
        return raw

    def _spawn_wl_copy(self, args, payload):
        try:
            env = dict(os.environ)
            # Both halves must speak to the compositor the watch found: the hook
            # inherits WAYLAND_DISPLAY=wayland-omarchy (cage's socket), and a
            # wl-copy sent there leaves Hyprland's clipboard empty.
            if self.wl is not None and self.wl.display:
                env["WAYLAND_DISPLAY"] = self.wl.display
            proc = subprocess.Popen(args, stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, env=env)
            if proc.stdin is None:
                return False
            proc.stdin.write(payload)
            proc.stdin.close()
        except Exception as exc:  # noqa: BLE001 - a clipboard failure must not kill us
            say("wl-copy failed: %s" % exc)
            return False
        self.copies.append(proc)
        self.copies = [p for p in self.copies if p.poll() is None][-4:]
        return True

    def to_wayland(self, text, sensitive=False):
        if not text or text == self.last_text:
            return
        if not self._spawn_wl_copy(["wl-copy"], text.encode("utf-8")):
            return
        self.last_text = text
        self.last_set_on_x = text
        self.last_image_hash = None
        record_history("text", text, source="android", sensitive=sensitive)
        say("x -> wayland: %d chars%s" % (len(text), " (sensitive)" if sensitive else ""))

    def to_wayland_image(self, png_bytes):
        if not png_bytes:
            return
        digest = hashlib.sha256(png_bytes).hexdigest()
        if digest == self.last_image_hash:
            return
        if not self._spawn_wl_copy(["wl-copy", "--type", "image/png"], png_bytes):
            return
        self.last_image_hash = digest
        self.last_set_image = png_bytes
        self.last_set_image_hash = digest
        self.last_text = None
        record_history("image/png", png_bytes, digest=digest, source="android")
        say("x -> wayland: image/png %d bytes" % len(png_bytes))

    def handle_selection_notify(self):
        if not self.pending:
            return
        stage, _ = self.pending
        self.pending = None
        if stage == "targets":
            offered = set(self.read_targets())
            self.x_sensitive = self.a_pw_hint in offered
            text_atoms = {self.a_utf8, self.a_string, self.a_text, self.a_text_plain}
            if offered & text_atoms or not offered:
                self.pending = ("text", time.time())
                x11.XConvertSelection(self.dpy, self.a_clipboard, self.a_utf8, self.a_prop,
                                      self.window, CurrentTime)
                x11.XFlush(self.dpy)
            elif self.a_png in offered:
                self.pending = ("image/png", time.time())
                x11.XConvertSelection(self.dpy, self.a_clipboard, self.a_png, self.a_prop,
                                      self.window, CurrentTime)
                x11.XFlush(self.dpy)
        elif stage == "text":
            self.to_wayland(self.read_property(), sensitive=self.x_sensitive)
        elif stage == "image/png":
            self.to_wayland_image(self.read_image_property())

    # --- Wayland -> X ---
    def own_selection(self, text, sensitive=False):
        self.last_text = text
        self.last_set_on_x = text
        self.last_image_hash = None
        self.current_x_kind = "text"
        x11.XSetSelectionOwner(self.dpy, self.a_clipboard, self.window, CurrentTime)
        x11.XFlush(self.dpy)
        record_history("text", text, source="guest", sensitive=sensitive)
        say("wayland -> x: %d chars%s" % (len(text), " (sensitive)" if sensitive else ""))

    def own_image_selection(self, png_bytes, digest):
        self.last_image_hash = digest
        self.last_set_image = png_bytes
        self.last_set_image_hash = digest
        self.last_text = None
        self.current_x_kind = "image/png"
        x11.XSetSelectionOwner(self.dpy, self.a_clipboard, self.window, CurrentTime)
        x11.XFlush(self.dpy)
        record_history("image/png", png_bytes, digest=digest, source="guest")
        say("wayland -> x: image/png %d bytes" % len(png_bytes))

    def to_x(self, item):
        if not item:
            return
        if len(item) == 3:
            kind, payload, sensitive = item
        else:
            kind, payload = item
            sensitive = False
        if kind == "text":
            if not payload or (payload == self.last_text and payload == self.last_set_on_x):
                return
            self.own_selection(payload, sensitive=sensitive)
        elif kind == "image/png":
            digest = hashlib.sha256(payload).hexdigest()
            if digest == self.last_image_hash and digest == self.last_set_image_hash:
                return
            self.own_image_selection(payload, digest)

    def serve_request(self, ev):
        if ev.selection != self.a_clipboard or self.current_x_kind is None:
            return
        reply = XSelectionEvent()
        reply.type = SelectionNotify
        reply.display = self.dpy
        reply.requestor = ev.requestor
        reply.selection = ev.selection
        reply.target = ev.target
        reply.time = ev.time
        reply.property = ev.property
        if self.current_x_kind == "image/png" and self.last_set_image is not None:
            if ev.target == self.a_targets:
                targets = (Atom * 1)(self.a_png)
                x11.XChangeProperty(self.dpy, ev.requestor, ev.property, ctypes.c_ulong(4),
                                    32, 0, ctypes.cast(targets, ctypes.c_char_p), 1)
                debug("x: answered TARGETS (image/png) for %#x" % ev.requestor)
            elif ev.target == self.a_png:
                buf = ctypes.create_string_buffer(self.last_set_image, len(self.last_set_image))
                x11.XChangeProperty(self.dpy, ev.requestor, ev.property, self.a_png, 8, 0,
                                    ctypes.cast(buf, ctypes.c_char_p), len(self.last_set_image))
                debug("x: answered image/png %d bytes for %#x" % (len(self.last_set_image), ev.requestor))
            else:
                reply.property = 0
                debug("x: refused target %#x (holding image/png)" % ev.target)
        elif self.last_set_on_x is not None:
            text = self.last_set_on_x.encode("utf-8")[:MAX_BYTES]
            if ev.target == self.a_targets:
                targets = (Atom * 4)(self.a_utf8, self.a_string, self.a_text, self.a_text_plain)
                x11.XChangeProperty(self.dpy, ev.requestor, ev.property, ctypes.c_ulong(4),
                                    32, 0, ctypes.cast(targets, ctypes.c_char_p), 4)
                debug("x: answered TARGETS for %#x" % ev.requestor)
            elif ev.target in (self.a_utf8, self.a_string, self.a_text, self.a_text_plain):
                x11.XChangeProperty(self.dpy, ev.requestor, ev.property, self.a_utf8, 8, 0,
                                    ctypes.cast(ctypes.c_char_p(text), ctypes.c_char_p),
                                    len(text))
                debug("x: answered %d chars for %#x" % (len(text), ev.requestor))
            else:
                reply.property = 0  # refuse
                debug("x: refused target %#x" % ev.target)
        else:
            reply.property = 0
        x11.XSendEvent(self.dpy, ev.requestor, False, NoEventMask, ctypes.byref(reply))
        x11.XFlush(self.dpy)

    # --- the loop ---
    def pump_wl(self):
        if not self.wl:
            return
        self.wl.drain()
        item = self.wl.take()
        if item is not None:
            self.to_x(item)
        self.wl.check()

    def run(self):
        fd = x11.XConnectionNumber(self.dpy)
        while True:
            fds = [fd]
            if self.wl is not None and self.wl.notify_r is not None:
                fds.append(self.wl.notify_r)
            try:
                r, _, _ = select.select(fds, [], [], 0 if x11.XPending(self.dpy) else IDLE_S)
            except InterruptedError:
                continue
            while x11.XPending(self.dpy):
                buf = ctypes.create_string_buffer(EVENT_BYTES)
                x11.XNextEvent(self.dpy, buf)
                etype = ctypes.cast(buf, ctypes.POINTER(ctypes.c_int)).contents.value
                if etype == SelectionRequest:
                    self.serve_request(ctypes.cast(buf, ctypes.POINTER(
                        XSelectionRequestEvent)).contents)
                elif etype == SelectionNotify:
                    self.handle_selection_notify()
                elif self.xfixes_base is not None and etype == self.xfixes_base:
                    self.handle_x_changed()
            self.pump_wl()


class WaylandWatch:
    """wl-paste --watch runs a command on every clipboard change; it is not a
    stream. So the command drops the new text into a file with an atomic
    rename, and the bridge polls that file. No framing problem for multi-line
    text, and a half-written read cannot happen."""

    def __init__(self):
        self.proc = None
        self.path = os.environ.get("OMDROID_CLIPBOARD_FILE",
                                   "/tmp/omdroid-clipboard.dat")
        self.last_retry = 0.0
        self.display = None
        self.stamp = None
        # The watch's command writes one byte here after each rename, which wakes the loop's
        # select at once; the file is still the data channel. Both ends stay open in this
        # process, so the read end never sees EOF when a wl-paste dies.
        try:
            self.notify_r, self.notify_w = os.pipe()
            os.set_blocking(self.notify_r, False)
            os.set_blocking(self.notify_w, False)
        except OSError:
            self.notify_r = self.notify_w = None
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def command(self):
        # Skip empty/cleared clipboard states and mark password-manager copies
        # (CLIPBOARD_STATE=sensitive or Wayland x-kde-passwordManagerHint) so
        # clipboard history never stores passwords on disk.
        sens = "%s.sensitive" % self.path
        sink = (
            'case "${CLIPBOARD_STATE:-}" in nil|clear) exit 0 ;; esac; '
            'if [ "${CLIPBOARD_STATE:-}" = "sensitive" ] || '
            'wl-paste --list-types 2>/dev/null | grep -qx "x-kde-passwordManagerHint"; then '
            ': > "%s"; else rm -f "%s"; fi; '
            'cat > "%s.new" && mv -f "%s.new" "%s"'
            % (sens, sens, self.path, self.path, self.path)
        )
        if self.notify_w is not None:
            sink += " && { printf . >&%d; } 2>/dev/null; true" % self.notify_w
        return ["wl-paste", "--watch", "sh", "-c", sink]

    def drain(self):
        if self.notify_r is None:
            return
        try:
            while os.read(self.notify_r, 512):
                pass
        except OSError:
            pass

    def start(self, wait):
        """The session's clipboard lives on Hyprland's socket, which is not the
        WAYLAND_DISPLAY start.sh exports (that one is cage's). A candidate whose
        wl-paste exits at once is the wrong compositor, so take the first socket
        where the watch stays alive."""
        deadline = time.time() + wait
        while True:
            for name in self.candidates():
                env = dict(os.environ)
                env["WAYLAND_DISPLAY"] = name
                try:
                    proc = subprocess.Popen(self.command(), stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, env=env,
                                            pass_fds=(() if self.notify_w is None
                                                      else (self.notify_w,)))
                except FileNotFoundError:
                    say("wl-paste is not installed; guest-to-Android copies are off")
                    return False
                except Exception:  # noqa: BLE001
                    continue
                for _ in range(20):
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                if proc.poll() is None:
                    self.proc = proc
                    self.display = name
                    say("wayland: watching %s" % name)
                    return True
            if time.time() >= deadline:
                say("no Wayland compositor accepted wl-paste (tried %s)"
                    % ", ".join(self.candidates()))
                self.proc = None
                return False
            time.sleep(1.0)

    @staticmethod
    def candidates():
        seen = []
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime and os.path.isdir(runtime):
            # Hyprland starts after cage, so it owns the later socket number; try those
            # before WAYLAND_DISPLAY (which start.sh sets to cage's wayland-omarchy).
            for entry in sorted(os.listdir(runtime), reverse=True):
                if entry.startswith("wayland-") and not entry.endswith(".lock"):
                    if entry not in seen:
                        seen.append(entry)
        name = os.environ.get("WAYLAND_DISPLAY")
        if name and name not in seen:
            seen.append(name)
        return seen

    def check(self):
        """Hyprland can restart under us; wl-paste dies with it, so bring the
        watch back rather than going quietly one-way."""
        if self.proc is not None and self.proc.poll() is None:
            return
        now = time.time()
        if now - self.last_retry < 5.0:
            return
        self.last_retry = now
        if self.start(0):
            say("wl-paste watch restarted")

    def take(self):
        """The newest clipboard payload from the guest, once per change.

        Returns ("image/png", bytes, False) for a bounded PNG image,
        ("text", str, sensitive_bool) for UTF-8 text, or None when unchanged or oversized.
        """
        try:
            st = os.stat(self.path)
        except OSError:
            return None
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self.stamp:
            return None
        self.stamp = stamp
        sensitive = os.path.exists("%s.sensitive" % self.path)
        try:
            with open(self.path, "rb") as fh:
                raw = fh.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            return None
        classified = classify_payload(raw)
        if classified is None:
            return None
        kind, payload = classified
        return (kind, payload, sensitive)


def classify_payload(raw):
    """Classify raw wl-paste bytes as bounded ("image/png", bytes) or ("text", str)."""
    if not raw:
        return None
    if raw.startswith(PNG_MAGIC):
        if len(raw) > MAX_IMAGE_BYTES:
            say("wayland -> x: image exceeded %d byte cap; skipped" % MAX_IMAGE_BYTES)
            return None
        return ("image/png", raw)
    return ("text", raw[:MAX_BYTES].decode("utf-8", "replace"))


def main():
    dpy = open_display(X_WAIT)
    if not dpy:
        say("no X display %s after %.0fs; giving up" % (DISPLAY, X_WAIT))
        return 1
    bridge = Bridge(dpy)
    say("started: display %s, window %#x" % (DISPLAY, bridge.window))
    wl = WaylandWatch()
    have_wl = wl.start(WL_WAIT)
    if have_wl:
        bridge.wl = wl
    else:
        say("running X -> none: no Wayland clipboard to speak to")
    try:
        bridge.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
