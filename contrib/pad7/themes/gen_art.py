#!/usr/bin/env python3
"""Generate the original wallpapers and preview.png for the three Pad 7 themes.

Everything here is procedural (numpy + Pillow): no third-party artwork is used.
Usage: gen_art.py [theme ...]     (default: all three)
Output: <theme>/backgrounds/*.jpg (3200x2136) and <theme>/preview.png (2560x1440)
"""
import os
import sys
import tomllib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 3200, 2136
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def hexc(s):
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


def noise(scale, seed, w=W, h=H):
    """Smooth value noise with a feature size of about `scale` pixels."""
    rng = np.random.default_rng(seed)
    gw, gh = int(w / scale) + 4, int(h / scale) + 4
    grid = rng.random((gh, gw), dtype=np.float32)
    big = Image.fromarray(grid, "F").resize((int(gw * scale), int(gh * scale)), Image.BICUBIC)
    o = int(scale)
    return np.asarray(big)[o:o + h, o:o + w]


def fbm(scale, octaves, seed, w=W, h=H):
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for i in range(octaves):
        out += amp * noise(max(scale / 2 ** i, 3), seed * 101 + i, w, h)
        total += amp
        amp *= 0.5
    out /= total
    lo, hi = np.percentile(out, 0.5), np.percentile(out, 99.5)
    return np.clip((out - lo) / (hi - lo), 0, 1)


def ramp(v, stops):
    """Map a 0..1 field through colour stops [(pos, '#hex'), ...] -> HxWx3."""
    pos = [p for p, _ in stops]
    cols = np.stack([hexc(c) for _, c in stops])
    return np.stack([np.interp(v, pos, cols[:, k]) for k in range(3)], axis=-1).astype(np.float32)


def lerp(a, b, t):
    return a + (b - a) * t[..., None]


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def stars(seed, count, mask=None):
    rng = np.random.default_rng(seed)
    layer = np.zeros((H, W), np.float32)
    xs, ys = rng.integers(2, W - 2, count), rng.integers(2, H - 2, count)
    b = rng.random(count).astype(np.float32) ** 3
    layer[ys, xs] = 0.25 + 0.75 * b
    big = b > 0.9
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        layer[ys[big] + dy, xs[big] + dx] = 0.45
    if mask is not None:
        layer *= mask
    return layer


def finish(rgb, path, seed, vignette=0.35, grain=0.007):
    cx, cy = W / 2, H / 2
    d = np.hypot((XX - cx) / cx, (YY - cy) / cy) / 1.4142
    rgb = rgb * (1 - vignette * d[..., None] ** 2.2)
    rng = np.random.default_rng(seed)
    rgb = rgb + rng.normal(0, grain, (H, W, 1)).astype(np.float32)
    img = Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, quality=92, subsampling=0, optimize=True)
    print("wrote", path, os.path.getsize(path) // 1024, "KiB")
    return img


# ---------------------------------------------------------------- Deep Turquoise
def turq_contours(path):
    v = fbm(1100, 4, 11)
    f = v * 16.0
    gy, gx = np.gradient(f)
    g = np.hypot(gx, gy) + 1e-6
    dist = np.abs((f % 1.0) - 0.5) / g            # px distance to nearest contour
    idx = np.floor(f).astype(np.int32)
    major = (idx % 4 == 0)
    line = np.clip(1.25 - dist, 0, 1)
    line_major = np.clip(1.9 - dist, 0, 1) * major
    glow = np.exp(-(dist / 9.0) ** 2) * major
    depth = smooth(0.15, 0.85, fbm(1500, 2, 12))   # where the map "surfaces"
    cx, cy = W * 0.68, H * 0.42
    halo = np.exp(-(np.hypot(XX - cx, (YY - cy) * 1.15) / (H * 0.62)) ** 2)

    rgb = ramp(halo * (0.35 + 0.65 * depth), [(0, "#050807"), (0.5, "#0a0f0e"), (1, "#0f1f1d")])
    rgb = lerp(rgb, hexc("#1f5e56")[None, None], line * (0.25 + 0.55 * depth) * (0.4 + 0.6 * halo))
    rgb = rgb + hexc("#8FECD5")[None, None] * (glow * 0.10 * depth * halo)[..., None]
    rgb = lerp(rgb, hexc("#8FECD5")[None, None], line_major * (0.18 + 0.72 * depth * halo))
    return finish(rgb, path, 1)


def turq_waves(path):
    S = 2                                           # supersample
    w, h = W * S, H * S
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n_lines, n_pts = 64, 500
    field = fbm(60, 3, 21, w=n_pts, h=n_lines * 6)  # rows = slow drift between lines
    xs = np.linspace(-40, w + 40, n_pts)
    u = np.linspace(-1, 1, n_pts)
    for i in range(n_lines):
        t = i / (n_lines - 1)
        y0 = h * (0.34 + 0.72 * t ** 1.55)
        env = np.exp(-((u - 0.18 * np.sin(i * 0.09)) / 0.55) ** 2)
        amp = h * (0.035 + 0.21 * t) * (0.25 + 0.75 * env)
        ys = y0 - amp * (field[i * 5] - 0.35)
        pts = list(zip(xs.tolist(), ys.tolist()))
        dr.polygon(pts + [(w + 40, h + 40), (-40, h + 40)], fill=0)
        dr.line(pts, fill=int(60 + 195 * t ** 0.8), width=max(2, int(S * (1.0 + 1.6 * t))), joint="curve")
    img = img.resize((W, H), Image.LANCZOS)
    a = np.asarray(img, np.float32) / 255
    bloom = np.asarray(img.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255
    fade = smooth(0.0, 0.18, XX / W) * smooth(0.0, 0.18, 1 - XX / W)
    a, bloom = a * fade, bloom * fade
    haze = np.exp(-((YY - H * 0.36) / (H * 0.16)) ** 2) * np.exp(-((XX - W * 0.5) / (W * 0.42)) ** 2)
    rgb = ramp(haze * 0.9, [(0, "#060808"), (1, "#0d1a18")])
    rgb = rgb + hexc("#5fd3c0")[None, None] * (bloom * 0.55)[..., None]
    rgb = lerp(rgb, ramp(a, [(0, "#0a0a0a"), (0.45, "#2f8f83"), (0.8, "#8FECD5"), (1, "#ADF0E9")]), a)
    return finish(rgb, path, 2)


# ------------------------------------------------------------------- Violet Void
def void_horizon(path):
    cx, cy, R = W * 0.60, H * 0.47, H * 0.215
    r = np.hypot(XX - cx, YY - cy)
    th = np.arctan2(YY - cy, XX - cx)
    asym = 0.42 + 0.58 * (0.5 + 0.5 * np.cos(th + 2.2)) ** 1.4
    wisps = 0.55 + 0.9 * fbm(420, 4, 31)
    out = r >= R
    dr_ = (r - R) / H
    corona = np.where(out,
                      0.85 * np.exp(-(dr_ / 0.022) ** 2) + 0.55 * np.exp(-dr_ / 0.075) * wisps
                      + 0.22 * np.exp(-dr_ / 0.33),
                      0.0)
    rim = np.exp(-(((r - R) / H) / 0.0032) ** 2)
    inner = np.where(out, 0.0, np.exp(-((R - r) / (H * 0.012)) ** 2) * 0.5)
    v = np.clip((corona * asym) * 0.8 + rim * (0.25 + 0.75 * asym) + inner * asym, 0, 1.2)
    neb = fbm(900, 4, 32) ** 2 * 0.10 * out
    rgb = ramp(np.clip(v + neb, 0, 1.2) / 1.2,
               [(0, "#030008"), (0.10, "#0b0518"), (0.28, "#22133d"), (0.5, "#4b3577"),
                (0.72, "#8a6fd0"), (0.88, "#BB9AF7"), (1.0, "#f3ecff")])
    st = stars(33, 2600, mask=(r > R * 1.02).astype(np.float32)) * (1 - np.clip(v * 1.5, 0, 0.9))
    rgb = rgb + st[..., None] * hexc("#DECCFF")[None, None] * 0.8
    return finish(rgb, path, 3, vignette=0.45)


def void_nebula(path):
    base = fbm(1000, 5, 41)
    wx = ((fbm(1300, 2, 42) - 0.5) * 300).astype(np.int32)
    wy = ((fbm(1300, 2, 43) - 0.5) * 300).astype(np.int32)
    v = base[np.clip(YY.astype(np.int32) + wy, 0, H - 1), np.clip(XX.astype(np.int32) + wx, 0, W - 1)]
    v = Image.fromarray(v.astype(np.float32), "F")   # soften the integer-warp steps
    v = np.asarray(v.resize((W // 8, H // 8), Image.BILINEAR).resize((W, H), Image.BICUBIC))
    detail = fbm(260, 4, 44)
    band = np.exp(-(((YY - H * 0.52) + (XX - W * 0.5) * 0.42) / (H * 0.36)) ** 2)
    cloud = smooth(0.35, 0.95, v) * (0.55 + 0.45 * detail)
    inten = np.clip(cloud * (0.12 + 0.88 * band), 0, 1) ** 1.25
    rgb = ramp(inten, [(0, "#020006"), (0.15, "#07031a"), (0.35, "#150b2e"), (0.55, "#2b1b50"),
                       (0.72, "#4f3c88"), (0.88, "#8f76d6"), (1.0, "#cdb8ff")])
    cool = smooth(0.55, 0.9, fbm(700, 3, 46)) * inten
    rgb = lerp(rgb, hexc("#6f86e8")[None, None], cool * 0.30)
    st = stars(45, 3400) * (1 - inten * 0.7)
    rgb = rgb + st[..., None] * hexc("#E8E2FF")[None, None] * 0.75
    return finish(rgb, path, 4, vignette=0.5)


# ------------------------------------------------------------------ Gilded Night
def gilded_dunes(path):
    sx, sy = W * 0.70, H * 0.47
    sun = np.exp(-(np.hypot((XX - sx) / 1.6, YY - sy) / (H * 0.30)) ** 2)
    sky = np.clip(1 - np.abs(YY - sy) / (H * 0.55), 0, 1) ** 2
    rgb = ramp(np.clip(0.30 * sky + 0.75 * sun, 0, 1),
               [(0, "#0c0c0c"), (0.3, "#15110c"), (0.6, "#33230f"), (0.85, "#7a5520"), (1, "#c8923a")])
    disc = np.hypot(XX - sx, YY - sy)
    rgb = lerp(rgb, hexc("#f1d9a8")[None, None], np.clip(H * 0.055 - disc + 0.5, 0, 1) * 0.92)
    rgb = rgb + hexc("#e8ab3b")[None, None] * (np.exp(-(disc / (H * 0.085)) ** 2) * 0.25)[..., None]

    layers = 7
    xs = np.arange(W, dtype=np.float32)
    for j in range(layers):
        t = j / (layers - 1)
        base = H * (0.50 + 0.47 * t ** 1.25)
        amp = H * (0.05 + 0.08 * t)
        prof = fbm(520 + 260 * t, 2, 51 + j, w=W, h=16)[8]
        hgt = base - amp * (prof - 0.5) * 2 - H * 0.03 * np.sin(xs / W * 3.1 * (1 + j * 0.37) + j * 1.9)
        slope = np.gradient(hgt)
        toward = np.tanh((sx - xs) / (W * 0.10)) * slope   # >0: surface faces the light
        lit = (0.54 + 0.46 * np.tanh(toward * 9.0)) * np.exp(-np.abs(xs - sx) / (W * (0.50 + 0.3 * t)))
        k = np.hanning(241).astype(np.float32)
        lit = np.convolve(np.pad(lit, 120, mode="edge"), k / k.sum(), mode="valid")
        dep = YY - hgt[None, :]
        alpha = np.clip(dep + 0.5, 0, 1)
        body = ramp(np.exp(-np.clip(dep, 0, None) / (H * (0.035 + 0.05 * t))) * (0.85 - 0.5 * t) * (0.35 + 0.65 * lit[None, :]),
                    [(0, "#0a0908"), (0.5, "#1c150d"), (1, "#3a2a14")])
        rimw = 1.6 + 2.2 * t
        rim = np.exp(-np.clip(dep, 0, None) / rimw) * lit[None, :] * (1.0 - 0.25 * t)
        body = lerp(body, hexc("#e2be8a")[None, None], np.clip(rim, 0, 1) * 0.95)
        rgb = lerp(rgb, body, alpha)
    return finish(rgb, path, 5, vignette=0.4)


def gilded_arcs(path):
    cx, cy = W * 0.5, H * 1.10
    s = H * 0.036
    r = np.hypot(XX - cx, YY - cy)
    th = np.arctan2(cy - YY, XX - cx)                 # 0..pi across the upper half
    q = r / s
    n = np.floor(q).astype(np.int32)
    dist = np.abs((q % 1.0) - 0.5) * s
    rng = np.random.default_rng(61)
    N = int(n.max()) + 2
    freq = rng.integers(2, 9, N).astype(np.float32)
    phase = rng.random(N).astype(np.float32) * 6.283
    duty = (0.15 + 0.6 * rng.random(N)).astype(np.float32)
    bright = np.where(np.arange(N) % 5 == 0, 1.0, 0.25 + 0.5 * rng.random(N)).astype(np.float32)
    thick = np.where(np.arange(N) % 5 == 0, 2.4, 1.2).astype(np.float32)
    wave = 0.5 + 0.5 * np.sin(th * freq[n] + phase[n])
    seg = smooth(duty[n] - 0.04, duty[n] + 0.04, wave)
    line = np.clip(thick[n] - dist, 0, 1) * seg
    faint = np.clip(1.0 - dist, 0, 1) * 0.10
    fall = np.exp(-(r - H * 0.1) / (H * 0.95))
    a = np.clip(line * bright[n] * (0.25 + 0.95 * fall) + faint * fall, 0, 1)
    rays = (0.5 + 0.5 * np.cos(th * 46)) ** 110 * smooth(H * 0.35, H * 0.5, r) * np.exp(-r / (H * 0.9)) * 0.20
    glow = np.exp(-(r / (H * 0.62)) ** 2)
    rgb = ramp(glow, [(0, "#0b0b0b"), (0.5, "#110f0c"), (0.8, "#1f170d"), (1, "#3a2812")])
    rgb = lerp(rgb, hexc("#cea37f")[None, None], rays)
    rgb = lerp(rgb, ramp(a, [(0, "#706a6a"), (0.5, "#e2be8a"), (1, "#f4d9a6")]), a)
    bl = Image.fromarray((np.clip(line * bright[n] * fall, 0, 1) * 255).astype(np.uint8), "L")
    bl = np.asarray(bl.filter(ImageFilter.GaussianBlur(10)), np.float32) / 255
    rgb = rgb + hexc("#e8ab3b")[None, None] * (bl * 0.35)[..., None]
    return finish(rgb, path, 6, vignette=0.45)


# ----------------------------------------------------------------------- preview
def preview(theme, wall, label):
    with open(os.path.join(HERE, theme, "colors.toml"), "rb") as fh:
        c = tomllib.load(fh)
    PW, PH = 2560, 1440
    bg = wall.resize((PW, int(PW * H / W)), Image.LANCZOS)
    top = (bg.height - PH) // 2
    img = bg.crop((0, top, PW, top + PH)).convert("RGB")
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(MONO, 30)
    fb = ImageFont.truetype(MONO_B, 30)
    fs = ImageFont.truetype(MONO, 26)
    bar_text = c["foreground"]
    bar_override = os.path.join(HERE, theme, "shell.bar.toml")
    if os.path.exists(bar_override):
        with open(bar_override, "rb") as fh:
            bar_text = tomllib.load(fh).get("text", bar_text)

    # bar
    d.rectangle((0, 0, PW, 56), fill=c["background"])
    d.text((28, 11), "1  2  3  4", font=fb, fill=bar_text)
    d.text((PW // 2 - 150, 11), "Wednesday 10:42", font=f, fill=bar_text)
    d.text((PW - 300, 11), "net  vol  bat", font=f, fill=bar_text)

    def window(x0, y0, x1, y1, active):
        col = c["accent"] if active else c["selection"]
        d.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=4, fill=col)
        d.rectangle((x0, y0, x1, y1), fill=c["background"])

    # terminal (active)
    x0, y0, x1, y1 = 96, 150, 1310, 1320
    window(x0, y0, x1, y1, True)
    x, y, lh = x0 + 44, y0 + 40, 46
    lines = [
        [("~/code/omdroid ", "blue"), ("main ", "magenta"), ("$ ", "green"), ("omarchy theme set ", "foreground"), ('"%s"' % label, "yellow")],
        [("applied ", "green"), ("palette, borders, bar, terminals", "foreground")],
        [],
        [("$ ", "green"), ("git status --short", "foreground")],
        [(" M ", "red"), ("themes/%s/colors.toml" % theme, "foreground")],
        [("?? ", "cyan"), ("themes/%s/backgrounds/" % theme, "foreground")],
        [],
        [("$ ", "green"), ("cat colors.toml", "foreground")],
        [("accent     ", "muted"), ("= ", "foreground"), ('"%s"' % c["accent"], "accent")],
        [("background ", "muted"), ("= ", "foreground"), ('"%s"' % c["background"], "orange")],
        [("foreground ", "muted"), ("= ", "foreground"), ('"%s"' % c["foreground"], "bright_foreground")],
        [("# near-black, built for long sessions", "dark_foreground")],
    ]
    for ln in lines:
        cx_ = x
        for text, key in ln:
            d.text((cx_, y), text, font=f, fill=c[key])
            cx_ += d.textlength(text, font=f)
        y += lh
    y += 26
    names = ["background", "red", "green", "yellow", "blue", "magenta", "cyan", "foreground"]
    brights = ["muted", "bright_red", "bright_green", "bright_yellow", "bright_blue", "bright_magenta", "bright_cyan", "bright_foreground"]
    sw = (x1 - x0 - 88) // 8
    for row, keys in enumerate((names, brights)):
        for i, k in enumerate(keys):
            d.rectangle((x + i * sw, y + row * 84, x + i * sw + sw - 12, y + row * 84 + 72), fill=c[k],
                        outline=c["lighter_background"], width=2)
    d.text((x, y + 196), "$ ", font=f, fill=c["green"])
    d.rectangle((x + 40, y + 196, x + 60, y + 232), fill=c["bright_foreground"])

    # monitor window (inactive)
    x0, y0, x1, y1 = 1390, 150, 2464, 700
    window(x0, y0, x1, y1, False)
    d.text((x0 + 36, y0 + 28), "cpu", font=fb, fill=c["accent"])
    rng = np.random.default_rng(7)
    vals = np.clip(np.cumsum(rng.normal(0, 0.12, 60)) * 0.5 + 0.5, 0.08, 1)
    bw = (x1 - x0 - 72) / 60
    for i, v in enumerate(vals):
        col = c["cyan"] if v < 0.45 else (c["blue"] if v < 0.75 else c["magenta"])
        bx = x0 + 36 + i * bw
        d.rectangle((bx, y1 - 150 - v * 280, bx + bw - 5, y1 - 150), fill=col)
    for i, (name, frac, key) in enumerate((("mem", 0.62, "green"), ("swp", 0.18, "yellow"))):
        yy = y1 - 112 + i * 48
        d.text((x0 + 36, yy), name, font=fs, fill=c["foreground"])
        d.rectangle((x0 + 120, yy + 6, x1 - 36, yy + 28), fill=c["selection"])
        d.rectangle((x0 + 120, yy + 6, x0 + 120 + (x1 - x0 - 156) * frac, yy + 28), fill=c[key])

    # editor window (inactive)
    x0, y0, x1, y1 = 1390, 770, 2464, 1320
    window(x0, y0, x1, y1, False)
    code = [
        [("1 ", "muted"), ("local ", "magenta"), ("theme ", "foreground"), ("= ", "cyan"), ("require", "blue"), ('("%s")' % theme, "green")],
        [("2 ", "muted")],
        [("3 ", "muted"), ("function ", "magenta"), ("theme.", "foreground"), ("apply", "blue"), ("(opts)", "foreground")],
        [("4 ", "muted"), ("  -- borders follow the accent", "dark_foreground")],
        [("5 ", "muted"), ("  opts.border ", "foreground"), ("= ", "cyan"), ('"%s"' % c["accent"], "yellow")],
        [("6 ", "muted"), ("  return ", "magenta"), ("opts", "foreground")],
        [("7 ", "muted"), ("end", "magenta")],
    ]
    y = y0 + 40
    for ln in code:
        cx_ = x0 + 40
        for text, key in ln:
            d.text((cx_, y), text, font=f, fill=c[key])
            cx_ += d.textlength(text, font=f)
        y += lh
    d.rectangle((x0, y1 - 48, x1, y1), fill=c["lighter_background"])
    d.rectangle((x0, y1 - 48, x0 + 150, y1), fill=c["accent"])
    d.text((x0 + 22, y1 - 42), "NORMAL", font=fs, fill=c["background"])
    d.text((x0 + 180, y1 - 42), "init.lua", font=fs, fill=c["foreground"])

    out = os.path.join(HERE, theme, "preview.png")
    img.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(out, optimize=True)
    print("wrote", out, os.path.getsize(out) // 1024, "KiB")


THEMES = {
    "deep-turquoise": ("Deep Turquoise", [("1-abyssal-contours.jpg", turq_contours), ("2-tidal-mesh.jpg", turq_waves)]),
    "violet-void": ("Violet Void", [("1-event-horizon.jpg", void_horizon), ("2-nebula-drift.jpg", void_nebula)]),
    "gilded-night": ("Gilded Night", [("1-gilded-dunes.jpg", gilded_dunes), ("2-deco-arcs.jpg", gilded_arcs)]),
}

if __name__ == "__main__":
    for theme in (sys.argv[1:] or THEMES):
        label, walls = THEMES[theme]
        first = None
        for name, fn in walls:
            img = fn(os.path.join(HERE, theme, "backgrounds", name))
            first = first or img
        preview(theme, first, label)
