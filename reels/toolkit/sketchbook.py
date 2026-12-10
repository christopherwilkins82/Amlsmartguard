"""Hand-drawn sketchbook scenes for viral_reel.py (added 10 Dec 2026).

The owner wants a Reel that is ENTIRELY an animated sketch (inspired by the hand-drawn explainer ad he shared):
sketchbook paper, hand-lettered text that writes itself on, rough marker strokes (underlines, circles, arrows,
boxes, ticks, stars), doodle icons that draw themselves, and the animated illustrations — everything wobbles
("line boil") at 8 fps like real hand-drawn animation. No digital UI (no pills, chips, sticker boxes or buttons).
"""
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
# AML Smart Guard brand (same as Geoff's grid, STYLE.md / tools/post_engine.py): warm off-white #F6EFEB,
# deep ink #280C6C, accent purple #8638EC; type is Instrument Sans; real logo files in assets/.
PAPER = (246, 239, 235)
INK = (40, 12, 108)
PURP = (134, 56, 236)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets")
BOIL_FPS = 8
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "fonts")
FONTS = {"marker": "PermanentMarker-Regular.ttf", "hand": "GochiHand-Regular.ttf",
         # brand type (Instrument Sans variable font: [width, weight])
         "brand": ("InstrumentSans.ttf", 700), "brand_semi": ("InstrumentSans.ttf", 600),
         "brand_med": ("InstrumentSans.ttf", 500), "brand_reg": ("InstrumentSans.ttf", 400)}
_cache = {}


def cached(key, fn):
    if key not in _cache:
        _cache[key] = fn()
    return _cache[key]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, d):
    return clamp((t - t0) / d) if d > 0 else (1.0 if t >= t0 else 0.0)


def boil_step(t):
    return int(t * BOIL_FPS) % 3


def font(kind, size):
    def mk():
        spec = FONTS.get(kind, kind)
        if isinstance(spec, tuple):
            f = ImageFont.truetype(os.path.join(FONT_DIR, spec[0]), size)
            try:
                f.set_variation_by_axes([100, spec[1]])
            except Exception:
                pass
            return f
        return ImageFont.truetype(os.path.join(FONT_DIR, spec), size)
    return cached(("font", kind, size), mk)


# ------------------------------------------------------------------ paper
def paper_bg():
    def mk():
        rng = np.random.default_rng(5)
        base = np.ones((H, W, 3), np.float32) * np.array(PAPER, np.float32)
        grain = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 1.2) * 4.0
        fib = cv2.GaussianBlur(rng.normal(0, 1, (H // 6, W // 6)).astype(np.float32), (0, 0), 3) * 6.0
        fib = cv2.resize(fib, (W, H), interpolation=cv2.INTER_CUBIC)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        vig = (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2) * 16
        out = base + (grain + fib - vig)[..., None]
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    return cached("sk_paper", mk)


# ------------------------------------------------------------------ rough strokes
def _resample(pts, step=7.0):
    pts = np.asarray(pts, np.float32)
    if len(pts) < 2:
        return pts
    seg = np.hypot(*np.diff(pts, axis=0).T)
    L = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(L[-1] / step))
    s = np.linspace(0, L[-1], n)
    return np.stack([np.interp(s, L, pts[:, 0]), np.interp(s, L, pts[:, 1])], 1)


def _roughen(pts, seed, amp):
    pts = _resample(pts)
    rng = np.random.default_rng(seed)
    n = len(pts)
    k = max(3, n // 6)
    nx = np.interp(np.linspace(0, k - 1, n), np.arange(k), rng.normal(0, amp, k))
    ny = np.interp(np.linspace(0, k - 1, n), np.arange(k), rng.normal(0, amp, k))
    return pts + np.stack([nx, ny], 1)


def shape_paths(sh):
    """Return a list of polylines (lists of points) for a shape spec."""
    k = sh["shape"]
    if k == "underline":
        x0, x1, y = sh["x0"], sh["x1"], sh["y"]
        n = 24
        xs = np.linspace(x0, x1, n)
        return [[(x, y + math.sin(i * 0.9) * 3) for i, x in enumerate(xs)]]
    if k == "doubleunderline":
        x0, x1, y = sh["x0"], sh["x1"], sh["y"]
        return [[(x0, y), (x1, y - 4)], [(x0 + 30, y + 16), (x1 - 10, y + 12)]]
    if k in ("circle", "ellipse"):
        cx, cy, rx, ry = sh["cx"], sh["cy"], sh["rx"], sh.get("ry", sh["rx"])
        a0 = -2.4
        ang = np.linspace(a0, a0 + 2 * math.pi * 1.12, 70)
        r = 1 + 0.04 * np.sin(ang * 2.3)
        return [list(zip(cx + rx * r * np.cos(ang), cy + ry * r * np.sin(ang)))]
    if k == "box":
        x0, y0, x1, y1 = sh["box"]
        o = 8
        return [[(x0 - o, y0), (x1 + o, y0 - 3), (x1, y1 + o), (x0 + 3, y1), (x0, y0 - o)],
                [(x0 + 4, y0 + 6), (x1 - 2, y0 + 3), (x1 + 4, y1 - 4), (x0 - 2, y1 + 4)]]
    if k == "arrow":
        (x0, y0), (x1, y1) = sh["from"], sh["to"]
        bend = sh.get("bend", 0.25)
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        nx, ny = -(y1 - y0), (x1 - x0)
        cx, cy = mx + nx * bend, my + ny * bend
        ts = np.linspace(0, 1, 30)
        curve = [((1 - u) ** 2 * x0 + 2 * (1 - u) * u * cx + u * u * x1, (1 - u) ** 2 * y0 + 2 * (1 - u) * u * cy + u * u * y1) for u in ts]
        dx, dy = x1 - curve[-4][0], y1 - curve[-4][1]
        a = math.atan2(dy, dx)
        hl = sh.get("head", 38)
        h1 = (x1 - hl * math.cos(a - 0.5), y1 - hl * math.sin(a - 0.5))
        h2 = (x1 - hl * math.cos(a + 0.5), y1 - hl * math.sin(a + 0.5))
        return [curve, [h1, (x1, y1), h2]]
    if k == "tick":
        x, y, s = sh["x"], sh["y"], sh.get("size", 80)
        return [[(x - s * 0.5, y), (x - s * 0.12, y + s * 0.4), (x + s * 0.6, y - s * 0.55)]]
    if k == "star":
        x, y, s = sh["x"], sh["y"], sh.get("size", 40)
        pts = []
        for i in range(11):
            r = s if i % 2 == 0 else s * 0.42
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((x + r * math.cos(a), y + r * math.sin(a)))
        return [pts]
    if k == "sparkle":
        x, y, s = sh["x"], sh["y"], sh.get("size", 30)
        return [[(x, y - s), (x, y + s)], [(x - s, y), (x + s, y)], [(x - s * 0.5, y - s * 0.5), (x + s * 0.5, y + s * 0.5)]]
    if k == "scribble":   # marker highlight behind words
        x0, y0, x1, y1 = sh["box"]
        pts, n = [], max(4, int((x1 - x0) / 38))
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            pts += [(x, y1 if i % 2 else y0), (x + (x1 - x0) / n * 0.5, y0 if i % 2 else y1)]
        return [pts]
    if k == "path":
        return [sh["points"]]
    if k == "dashed":
        pts = _resample(sh["points"], 4.0)
        out, on, acc = [], True, []
        for i, p in enumerate(pts):
            acc.append(tuple(p))
            if len(acc) >= 6:
                if on:
                    out.append(acc)
                acc, on = [tuple(p)], not on
        return out
    raise ValueError("unknown shape " + k)


# ------------------------------------------------------------------ doodle icons (strokes, centred on 0,0, unit ~100px)
def icon_paths(name):
    if name == "document":
        return [[(-38, -50), (22, -50), (40, -32), (40, 52), (-38, 52), (-38, -50)], [(22, -50), (22, -32), (40, -32)],
                [(-24, -22), (24, -22)], [(-24, -4), (24, -4)], [(-24, 14), (24, 14)], [(-24, 32), (6, 32)]]
    if name == "magnifier":
        ang = np.linspace(0, 2 * math.pi * 1.05, 40)
        return [list(zip(-10 + 34 * np.cos(ang), -10 + 34 * np.sin(ang))), [(15, 15), (48, 48)], [(19, 11), (52, 44)]]
    if name == "folder":
        return [[(-50, -30), (-50, 42), (50, 42), (50, -20), (-8, -20), (-18, -34), (-50, -34), (-50, -30)], [(-50, -12), (50, -12)]]
    if name == "calendar":
        p = [[(-46, -36), (46, -36), (46, 46), (-46, 46), (-46, -36)], [(-46, -16), (46, -16)], [(-24, -48), (-24, -28)], [(24, -48), (24, -28)]]
        for gx in (-24, 0, 24):
            for gy in (2, 26):
                p.append([(gx - 6, gy), (gx + 6, gy)])
        return p
    if name == "shield":
        return [[(0, -54), (44, -38), (40, 10), (0, 54), (-40, 10), (-44, -38), (0, -54)], [(-18, 2), (-4, 18), (22, -16)]]
    if name == "phone":
        return [[(-28, -52), (28, -52), (28, 52), (-28, 52), (-28, -52)], [(-8, -42), (8, -42)], [(-6, 40), (6, 40)]]
    if name == "bell":
        ang = np.linspace(math.pi, 2 * math.pi, 20)
        dome = list(zip(30 * np.cos(ang), -10 + 34 * np.sin(ang)))
        return [[(-34, 26)] + [(-30, -10)] + dome + [(30, -10), (34, 26), (-34, 26)], [(-8, 34), (8, 34)], [(0, -48), (0, -44)]]
    if name == "people":
        a = np.linspace(0, 2 * math.pi, 24)
        return [list(zip(-18 + 14 * np.cos(a), -22 + 14 * np.sin(a))), [(-42, 36), (-38, 4), (-18, -4), (2, 4), (6, 36)],
                list(zip(24 + 12 * np.cos(a), -16 + 12 * np.sin(a))), [(8, 8), (24, 2), (42, 8), (46, 36)]]
    raise ValueError("unknown icon " + name)


def _draw_paths(arr, paths, p, color, width, seed, amp, double=True):
    """Draw rough polylines up to fraction p of their total length onto a uint8 RGB array (in place)."""
    rough = [_roughen(pl, seed * 31 + i, amp) for i, pl in enumerate(paths)]
    lens = [float(np.sum(np.hypot(*np.diff(r, axis=0).T))) if len(r) > 1 else 0.0 for r in rough]
    total = sum(lens) or 1.0
    budget = p * total
    col = tuple(int(c) for c in color[::-1]) if False else tuple(int(c) for c in color)
    for r, L in zip(rough, lens):
        if budget <= 0:
            break
        if budget < L:
            seg = np.hypot(*np.diff(r, axis=0).T)
            cum = np.concatenate([[0], np.cumsum(seg)])
            n = int(np.searchsorted(cum, budget)) + 1
            r = r[:max(2, n)]
        budget -= L
        pts = np.round(r * 4).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(arr, [pts], False, col, width, cv2.LINE_AA, shift=2)
        if double and width >= 5:
            r2 = _roughen(r, seed * 57 + 3, amp * 0.6) + np.array([1.5, 1.0])
            pts2 = np.round(r2 * 4).astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(arr, [pts2], False, col, max(2, width // 2), cv2.LINE_AA, shift=2)


def _fade(t, s, fin=0.0, fout=0.3):
    a = 1.0
    if fin > 0:
        a *= prog(t, s["at"], fin)
    if "until" in s:
        a *= 1 - prog(t, s["until"] - fout, fout)
    return a


def draw_stroke(fr, t, s):
    """kind 'stroke': a rough marker shape that draws itself on. shape + geometry, at, dur, until, color, width."""
    p = prog(t, s["at"], s.get("dur", 0.5))
    a = _fade(t, s)
    if p <= 0 or a <= 0:
        return fr
    arr = np.array(fr)
    layer = arr.copy()
    color = PURP if s.get("color", "ink") == "purple" else INK
    if s.get("shape") == "scribble":
        sub = layer.copy()
        _draw_paths(sub, shape_paths(s), p, PURP, s.get("width", 26), s.get("seed", 1) + boil_step(t), 1.5, double=False)
        layer = cv2.addWeighted(layer, 0.62, sub, 0.38, 0)   # translucent marker
    else:
        _draw_paths(layer, shape_paths(s), p, color, s.get("width", 7), s.get("seed", 1) + boil_step(t), s.get("rough", 2.2))
    out = cv2.addWeighted(arr, 1 - a, layer, a, 0) if a < 1 else layer
    return Image.fromarray(out)


def draw_doodle(fr, t, s):
    """kind 'doodle': a hand-drawn icon (document, magnifier, folder, calendar, shield, phone, bell, people)."""
    p = prog(t, s["at"], s.get("dur", 0.7))
    a = _fade(t, s)
    if p <= 0 or a <= 0:
        return fr
    sc = s.get("size", 140) / 100.0
    x, y = s["x"], s["y"]
    paths = [[(x + px * sc, y + py * sc) for px, py in pl] for pl in icon_paths(s["icon"])]
    arr = np.array(fr)
    layer = arr.copy()
    if s.get("fill"):   # loose purple marker wash behind the icon once drawn
        fp = prog(t, s["at"] + s.get("dur", 0.7) * 0.8, 0.3)
        if fp > 0:
            sub = layer.copy()
            cv2.circle(sub, (int(x + 10 * sc), int(y + 8 * sc)), int(46 * sc), PURP, -1, cv2.LINE_AA)
            layer = cv2.addWeighted(layer, 1 - 0.22 * fp, sub, 0.22 * fp, 0)
    _draw_paths(layer, paths, p, INK, s.get("width", 6), s.get("seed", 7) + boil_step(t), 1.6)
    out = cv2.addWeighted(arr, 1 - a, layer, a, 0) if a < 1 else layer
    return Image.fromarray(out)


# ------------------------------------------------------------------ handwritten text that writes itself on
def _text_sprite(text, kind, size, max_w, align, lh):
    """Render '*purple words*' markup; returns RGBA sprite plus per-line x-extents for the write-on wipe."""
    def mk():
        f = font(kind, size)
        words = []
        for tok in text.split(" "):
            hl = tok.startswith("*") or tok.endswith("*")
            words.append((tok.strip("*"), hl))
        # keep highlight state across words between asterisks
        out, on = [], False
        for tok in text.split(" "):
            st, en = tok.startswith("*"), tok.endswith("*") and len(tok) > 1
            if st:
                on = True
            out.append((tok.strip("*"), on))
            if en:
                on = False
        lines, cur, cw = [], [], 0
        sp = f.getlength(" ")
        for w, hl in out:
            ww = f.getlength(w)
            if (cur and cw + sp + ww > max_w) or w == "|":
                lines.append(cur)
                cur, cw = [], 0
                if w == "|":
                    continue
            cur.append((w, hl, ww))
            cw += (sp if len(cur) > 1 else 0) + ww
        if cur:
            lines.append(cur)
        lhp = int(size * lh)
        widths = [sum(w for _, _, w in ln) + sp * (len(ln) - 1) for ln in lines]
        Wd = int(max(widths) + 120)
        Hd = int(lhp * len(lines) + size * 0.5 + 20)
        im = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        ext = []
        for i, ln in enumerate(lines):
            x0 = 60 if align == "left" else (Wd - widths[i]) / 2
            x = x0
            for w, hl, ww in ln:
                d.text((x, 10 + i * lhp), w, font=f, fill=(PURP if hl else INK) + (255,))
                x += ww + sp
            ext.append((x0, x0 + widths[i], 10 + i * lhp, 10 + (i + 1) * lhp))
        return im, ext
    return cached(("sk_text", text, kind, size, max_w, align, lh), mk)


def _boil_maps(w, h, key, amp=1.4):
    def mk():
        maps = []
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        for k in range(3):
            r = np.random.default_rng(300 + k + hash(key) % 1000)
            dx = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 7) * amp * 7
            dy = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 7) * amp * 7
            maps.append(((xx + dx).astype(np.float32), (yy + dy).astype(np.float32)))
        return maps
    return cached(("sk_boil", w, h, key), mk)


def draw_hand(fr, t, s):
    """kind 'hand': handwritten text written on left-to-right, line by line. text ('*purple*', '\\n' for a break),
    font marker|hand, size, x (centre, or left edge with align left), y (top), max_w, at, write (seconds), until."""
    a = _fade(t, s)
    if t < s["at"] or a <= 0:
        return fr
    sp, ext = _text_sprite(s["text"], s.get("font", "marker"), s.get("size", 90), s.get("max_w", 940), s.get("align", "center"), s.get("lh", 1.18))
    total = sum(e[1] - e[0] for e in ext) or 1
    done = prog(t, s["at"], s.get("write", 0.9)) * total
    arr = np.array(sp)
    alpha = arr[..., 3].astype(np.float32)
    mask = np.zeros_like(alpha)
    feather = 26.0
    for x0, x1, y0, y1 in ext:
        L = x1 - x0
        frac = clamp(done / L if L else 1)
        reach = x0 + frac * (L + feather + 50)      # run past the end so the last letter (and overhangs) fully show
        cols = np.clip((reach - np.arange(arr.shape[1], dtype=np.float32)) / feather, 0, 1)
        mask[int(y0):int(y1) + int(s.get("size", 90) * 0.4)] = np.maximum(mask[int(y0):int(y1) + int(s.get("size", 90) * 0.4)], cols[None, :])
        done -= L
        if done <= 0:
            break
    arr[..., 3] = (alpha * mask * a).astype(np.uint8)
    mx, my = _boil_maps(arr.shape[1], arr.shape[0], (s["text"], s.get("size", 90)))[boil_step(t)]
    arr = cv2.remap(arr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    im = Image.fromarray(arr, "RGBA")
    x = s.get("x", W / 2)
    left = x - 60 if s.get("align", "center") == "left" else x - im.width / 2
    fr.paste(im, (int(round(left)), int(round(s.get("y", 300) - 10))), im)
    return fr


def draw_tape_note(fr, t, s, logo_path):
    """kind 'tapenote': a white paper note 'taped' to the page holding the unaltered partner logo, with
    'Enabled by' handwritten. x, y (centre), at, until."""
    a = _fade(t, s, fin=0.25)
    if t < s["at"] or a <= 0:
        return fr
    def mk():
        logo = Image.open(logo_path).convert("RGBA")
        lw = 300
        logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
        f = font("hand", 46)
        tw = int(f.getlength("Enabled by"))
        w, h = tw + lw + 90, max(logo.height, 60) + 60
        note = Image.new("RGBA", (w + 40, h + 60), (0, 0, 0, 0))
        d = ImageDraw.Draw(note)
        d.polygon([(22, 32), (w + 18, 26), (w + 22, h + 28), (18, h + 34)], fill=(255, 255, 255, 255), outline=INK + (255,))
        d.text((44, 30 + (h - 52) / 2), "Enabled by", font=f, fill=INK + (255,))
        note.paste(logo, (tw + 70, 30 + (h - logo.height) // 2), logo)
        tape = Image.new("RGBA", (120, 40), (236, 226, 190, 190))
        note.alpha_composite(tape.rotate(-6, expand=True), (w // 2 - 50, 6))
        return note.rotate(2.0, resample=Image.BICUBIC, expand=True)
    note = cached(("tapenote", logo_path), mk)
    sc = 0.85 + 0.15 * min(1, prog(t, s["at"], 0.25))
    im = note.resize((int(note.width * sc), int(note.height * sc)), Image.LANCZOS)
    if a < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    fr.paste(im, (int(s["x"] - im.width / 2), int(s["y"] - im.height / 2)), im)
    return fr


# ------------------------------------------------------------------ brand pieces (logo, kicker, partner pill)
def draw_logo(fr, t, s):
    """kind 'logo': the real AML Smart Guard logo (assets/logo_purple.png, unaltered), revealed with a left-to-right
    wipe. x, y (centre, or left edge with align left), w, at, reveal (s), until."""
    a = _fade(t, s)
    if t < s["at"] or a <= 0:
        return fr
    def mk():
        im = Image.open(os.path.join(ASSETS, s.get("file", "logo_purple.png"))).convert("RGBA")
        w = int(s.get("w", 520))
        return im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    lg = cached(("sk_logo", s.get("file", "logo_purple.png"), int(s.get("w", 520))), mk)
    p = prog(t, s["at"], s.get("reveal", 0.6))
    arr = np.array(lg)
    cols = np.clip((p * (arr.shape[1] + 60) - np.arange(arr.shape[1], dtype=np.float32)) / 40.0, 0, 1)
    arr[..., 3] = (arr[..., 3].astype(np.float32) * cols[None, :] * a).astype(np.uint8)
    im = Image.fromarray(arr, "RGBA")
    x = s.get("x", W / 2)
    left = x if s.get("align") == "left" else x - im.width / 2
    fr.paste(im, (int(left), int(s.get("y", 120) - im.height / 2)), im)
    return fr


def draw_kicker(fr, t, s):
    """kind 'kicker': small uppercase, wide-tracked brand label + short #8638EC accent bar (as on the grid).
    text, x (left), y, size, at, until."""
    a = _fade(t, s, fin=0.25)
    if t < s["at"] or a <= 0:
        return fr
    def mk():
        f = font("brand_semi", s.get("size", 34))
        txt = s["text"].upper()
        track = s.get("size", 34) * 0.16
        wsum = sum(f.getlength(c) + track for c in txt)
        im = Image.new("RGBA", (int(wsum + 20), int(s.get("size", 34) * 1.9)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x = 0
        for c in txt:
            d.text((x, 0), c, font=f, fill=(s.get("color") == "purple" and PURP or INK) + (255,))
            x += f.getlength(c) + track
        bar_y = int(s.get("size", 34) * 1.45)
        d.rounded_rectangle([0, bar_y, 70, bar_y + 7], 3, fill=PURP + (255,))
        d.rounded_rectangle([78, bar_y + 2, 230, bar_y + 5], 2, fill=PURP + (70,))
        return im
    im = cached(("sk_kicker", s["text"], s.get("size", 34), s.get("color")), mk)
    p = prog(t, s["at"], 0.35)
    arr = np.array(im)
    cols = np.clip((p * (arr.shape[1] + 40) - np.arange(arr.shape[1], dtype=np.float32)) / 30.0, 0, 1)
    arr[..., 3] = (arr[..., 3].astype(np.float32) * cols[None, :] * a).astype(np.uint8)
    im = Image.fromarray(arr, "RGBA")
    x = s.get("x", 80)
    left = x - im.width / 2 if s.get("align") == "center" else x
    fr.paste(im, (int(left), int(s.get("y", 260))), im)
    return fr


def draw_partner_pill(fr, t, s):
    """kind 'partnerpill': brand 'Enabled by' + LexisNexis Risk Solutions logo (original colours) in a white pill,
    as on Geoff's grid. x, y (centre), at, until."""
    a = _fade(t, s, fin=0.3)
    if t < s["at"] or a <= 0:
        return fr
    def mk():
        f = font("brand_med", 34)
        logo = Image.open(os.path.join(ASSETS, "lexisnexis_rs_dark.png")).convert("RGBA")
        lh = 56
        logo = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
        tw = int(f.getlength("Enabled by"))
        w, h = 36 + tw + 18 + logo.width + 36, 92
        im = Image.new("RGBA", (w + 8, h + 10), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([4, 6, w + 4, h + 6], h // 2, fill=(40, 12, 108, 30))
        d.rounded_rectangle([0, 0, w, h], h // 2, fill=(255, 255, 255, 255))
        d.text((36, (h - 40) / 2), "Enabled by", font=f, fill=(88, 70, 120, 255))
        im.paste(logo, (36 + tw + 18, (h - lh) // 2), logo)
        return im
    im = cached("sk_partnerpill", mk)
    if a < 1:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    fr.paste(im, (int(s.get("x", W / 2) - im.width / 2), int(s.get("y", 1500) - im.height / 2)), im)
    return fr
