#!/usr/bin/env python3
"""AML Smart Guard Instagram post renderer (1080x1350).

Usage: python3 -I tools/post_engine.py spec.json out.png

Spec fields:
  style     "purple" | "light" | "photo"   (standard rotation)
            "bignum" | "myth" | "carousel" | "redflag" | "split"   (bold formats, see STYLE.md)
  photo     path to a photo (photo style only)
  tone      "dark" | "light"  (photo style: dark photo -> white text, light photo -> purple text)
  focus_x   0..1 horizontal crop focus for the photo (default 0.65 keeps the subject right)
  flip      true to mirror the photo so its calm side sits behind the text (landscapes only, never people)
  label     small uppercase kicker, e.g. "INDUSTRY UPDATE" (optional)
  label2    second kicker line, e.g. a date "4 DECEMBER 2026" (optional)
  headline  2-3 short lines; use \n to force breaks; wrap one key word in *asterisks* to colour it
  sub       supporting line(s), 1-2 short sentences (optional)
  footer    small audience line, e.g. "Practical AML for real estate." (optional)
  website   true to print amlsmartguard.com.au (default true)
"""
import json, math, os, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = lambda *p: os.path.join(ROOT, "assets", *p)
W, H = 1080, 1350
M = 80  # left margin (grid crop to 3:4 trims ~34px per side)

DEEP = (37, 10, 100)        # purple background base
DEEP2 = (24, 6, 72)
GLOW = (130, 70, 220)
LIGHT_BG = (246, 239, 235)
INK = (40, 12, 108)         # headline ink on light
BODY_LIGHT = (43, 37, 64)
ACCENT = (134, 56, 236)
NODE_LIGHT = (150, 110, 215)


def font(size, wght=400):
    f = ImageFont.truetype(A("fonts", "InstrumentSans.ttf"), size)
    try:
        f.set_variation_by_axes([100, wght])
    except Exception:
        pass
    return f


HILITE = None  # set per render: colour for *highlighted* words


def tracked(d, xy, text, f, fill, track=0.0):
    x, y = xy
    on = False
    for ch in text:
        if ch == "*":
            on = not on
            continue
        d.text((x, y), ch, font=f, fill=(HILITE if (on and HILITE) else fill))
        x += d.textlength(ch, font=f) + track * f.size
    return x


def wrap(d, text, f, maxw):
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if d.textlength(t.replace("*", ""), font=f) <= maxw or not line:
                line = t
            else:
                out.append(line); line = w
        out.append(line)
    return out


def purple_bg():
    img = Image.new("RGB", (W, H), DEEP)
    px = img.load()
    for y in range(H):
        for x in range(0, W):
            t = (x / W) * 0.35 + (y / H) * 0.65
            base = [DEEP2[i] + (DEEP[i] - DEEP2[i]) * min(1, t * 1.4) for i in range(3)]
            g = max(0.0, 1 - math.hypot(x - W * 1.02, y - H * 1.02) / (W * 1.05)) ** 1.5
            px[x, y] = tuple(int(base[i] + (GLOW[i] - base[i]) * g) for i in range(3))
    return img


def light_bg():
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    t = (xx / W * 0.4 + yy / H * 0.6)
    top = np.array([251, 246, 242], float); bot = np.array([243, 233, 231], float)
    img = top * (1 - t[..., None]) + bot * t[..., None]
    g = np.clip(1 - np.hypot(xx - W * 1.0, yy - H * 0.95) / (W * 0.9), 0, 1) ** 2
    lil = np.array([226, 208, 246], float)
    img = img * (1 - 0.75 * g[..., None]) + lil * 0.75 * g[..., None]
    return Image.fromarray(img.clip(0, 255).astype("uint8"), "RGB")


def grain(img, amount=5, seed=3):
    import numpy as np
    rng = np.random.default_rng(seed)
    a = np.asarray(img.convert("RGB"), float)
    n = rng.normal(0, amount, a.shape[:2])[..., None]
    return Image.fromarray((a + n).clip(0, 255).astype("uint8"), "RGB")


def network(img, dark=True, seed=7):
    """Faint globe-like network of arcs and nodes on the right side."""
    rnd = random.Random(seed)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    line = (255, 255, 255, 75) if dark else (150, 110, 215, 80)
    cx, cy, R = W * 0.98, H * 0.86, W * 0.62
    for k in range(-3, 4):
        w = R * abs(math.cos(k * math.pi / 8))
        d.ellipse([cx - w, cy - R, cx + w, cy + R], outline=line, width=2)
    for k in range(1, 4):
        r2 = R * math.sin(k * math.pi / 8)
        h = R * math.cos(k * math.pi / 8)
        for s in (-1, 1):
            d.ellipse([cx - R, cy + s * h - r2 * 0.18, cx + R, cy + s * h + r2 * 0.18], outline=line, width=2)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=line, width=2)
    lay = lay.filter(ImageFilter.GaussianBlur(0.6))
    d = ImageDraw.Draw(lay)
    node = (255, 255, 255, 210) if dark else NODE_LIGHT + (220,)
    ring = (255, 255, 255, 110) if dark else NODE_LIGHT + (110,)
    for _ in range(26):
        a = rnd.uniform(math.pi * 0.9, math.pi * 1.55)
        rr = R * rnd.uniform(0.35, 1.0)
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        if x < W * 0.5 or y < H * 0.33:
            continue
        if rnd.random() < 0.5:
            d.ellipse([x - 13, y - 13, x + 13, y + 13], outline=ring, width=2)
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=node)
        else:
            d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=node)
    mask = Image.new("L", (W, H), 0)
    mp = mask.load()
    for yy in range(0, H, 2):
        for xx in range(0, W, 2):
            v = max(0.0, min(1.0, (xx / W - 0.56) * 3.2)) * max(0.0, min(1.0, (yy / H - 0.30) * 3.0))
            v = int(255 * v)
            mp[xx, yy] = v
            if xx + 1 < W: mp[xx + 1, yy] = v
            if yy + 1 < H:
                mp[xx, yy + 1] = v
                if xx + 1 < W: mp[xx + 1, yy + 1] = v
    if dark:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        rnd2 = random.Random(seed)
        for _ in range(26):
            a = rnd2.uniform(math.pi * 0.9, math.pi * 1.55)
            rr = R * rnd2.uniform(0.35, 1.0)
            x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
            rnd2.random()
            if x < W * 0.5 or y < H * 0.33:
                continue
            gd.ellipse([x - 26, y - 26, x + 26, y + 26], fill=(204, 165, 255, 150))
        glow = glow.filter(ImageFilter.GaussianBlur(16))
        glow.alpha_composite(lay)
        lay = glow
    al = lay.getchannel("A")
    from PIL import ImageChops
    lay.putalpha(ImageChops.multiply(al, mask))
    img.paste(lay, (0, 0), lay)
    return img


def photo_bg(path, tone, focus_x, flip=False):
    p = Image.open(path).convert("RGB")
    if flip:
        p = p.transpose(Image.FLIP_LEFT_RIGHT)
    s = max(W / p.width, H / p.height)
    p = p.resize((math.ceil(p.width * s), math.ceil(p.height * s)), Image.LANCZOS)
    x0 = int((p.width - W) * focus_x)
    y0 = int((p.height - H) * 0.5)
    p = p.crop((x0, y0, x0 + W, y0 + H))
    # brand grade: soften saturation, purple-tinted shadows, warm highlights
    import numpy as np
    a = np.asarray(p, float) / 255.0
    L = (a * [0.299, 0.587, 0.114]).sum(-1, keepdims=True)
    a = L + (a - L) * 0.74
    sh = (1 - L) ** 1.6 * 0.38
    hi = L ** 2 * 0.16
    a = a * (1 - sh - hi) + np.array([65, 12, 140]) / 255.0 * sh + np.array([255, 240, 228]) / 255.0 * hi
    p = Image.fromarray((a * 255).clip(0, 255).astype("uint8"), "RGB")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if tone == "dark":
        c0, c1, peak = (20, 14, 30), (65, 12, 140), 225
    else:
        c0, c1, peak = LIGHT_BG, (240, 230, 245), 225
    for x in range(W):
        t = x / (W * 0.82)
        k = max(0, 1 - t)
        col = tuple(int(c0[i] * k + c1[i] * (1 - k)) for i in range(3))
        od.line([(x, 0), (x, H)], fill=col + (int(peak * k ** 1.15),))
    top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    for y in range(420):
        td.line([(0, y), (W, y)], fill=c0 + (int(120 * (1 - y / 420) ** 2),))
    ov.alpha_composite(top)
    p = p.convert("RGBA")
    p.alpha_composite(ov)
    return p.convert("RGB")


def logo(img, white):
    lg = Image.open(A("logo_white.png" if white else "logo_purple.png")).convert("RGBA")
    h = 48
    lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS)
    img.paste(lg, (M, 86), lg)


def badge(img, dark):
    """'Powered by LexisNexis' pill. Uses assets/badge_white.png / badge_dark.png if supplied (full pill),
    otherwise draws the pill and places the LexisNexis mark."""
    full = A("badge_white.png" if dark else "badge_dark.png")
    y_bottom = H - 84
    if os.path.exists(full):
        b = Image.open(full).convert("RGBA"); h = 56
        b = b.resize((int(b.width * h / b.height), h), Image.LANCZOS)
        img.paste(b, (M, y_bottom - h), b); return
    mark = None
    for name in (("lexisnexis_white.png", "lexisnexis_white_ref.png") if dark else ("lexisnexis_dark.png", "lexisnexis_dark_ref.png")):
        if os.path.exists(A(name)):
            mark = Image.open(A(name)).convert("RGBA"); break
    h = 64
    f = font(22, 500)
    d = ImageDraw.Draw(img, "RGBA")
    mh = 40
    mark = mark.resize((int(mark.width * mh / mark.height), mh), Image.LANCZOS)
    tw = d.textlength("Powered by", font=f)
    w = 26 + tw + 14 + mark.width + 26
    y0 = y_bottom - h
    fill = (255, 255, 255, 18) if dark else (255, 255, 255, 140)
    line = (255, 255, 255, 150) if dark else (205, 192, 220, 255)
    d.rounded_rectangle([M, y0, M + w, y0 + h], radius=h // 2, fill=fill, outline=line, width=2)
    tc = (255, 255, 255, 235) if dark else (60, 45, 95, 255)
    d.text((M + 26, y0 + h / 2), "Powered by", font=f, fill=tc, anchor="lm")
    img.paste(mark, (int(M + 26 + tw + 14), int(y0 + (h - mh) / 2)), mark)


def render_standard(spec, out):
    style = spec.get("style", "purple")
    tone = spec.get("tone", "dark")
    if style == "purple":
        img = network(purple_bg(), dark=True, seed=spec.get("seed", 7)); dark = True
    elif style == "light":
        img = network(light_bg(), dark=False, seed=spec.get("seed", 7)); dark = False
    else:
        img = photo_bg(spec["photo"], tone, spec.get("focus_x", 0.65), spec.get("flip", False)); dark = tone == "dark"
    img = grain(img, 4 if style == "photo" else 2.5)
    global HILITE
    HILITE = (204, 165, 255) if dark else ACCENT
    d = ImageDraw.Draw(img, "RGBA")
    head_c = (255, 255, 255) if dark else INK
    body_c = (255, 255, 255, 225) if dark else BODY_LIGHT + (255,)
    lab_c = (255, 255, 255, 215) if dark else (88, 70, 120, 255)
    rule_c = (255, 255, 255, 80) if dark else (60, 40, 110, 50)

    logo(img, white=dark)
    y = 205
    if spec.get("label"):
        lw = 550 if dark else 500
        tracked(d, (M, y), spec["label"].upper(), font(26, lw), lab_c, 0.12 if dark else 0.17); y += 42
        if spec.get("label2"):
            tracked(d, (M, y), spec["label2"].upper(), font(26, lw), lab_c, 0.12 if dark else 0.17); y += 42
        y += 34
    else:
        y += 90
    size = spec.get("headline_size", 100)
    hf = font(size, 430 if dark else 470)
    lines = wrap(d, spec["headline"], hf, 800)
    for ln in lines:
        tracked(d, (M - 4, y), ln, hf, head_c, -0.022); y += int(size * 1.1)
    y += 46
    d.rounded_rectangle([M, y, M + 92, y + 6], radius=3, fill=ACCENT)
    d.rounded_rectangle([M + 92, y + 1, M + 200, y + 5], radius=2, fill=(255, 255, 255, 60) if dark else (215, 205, 232, 255))
    y += 62
    if spec.get("sub"):
        sf = font(46, 400)
        for ln in wrap(d, spec["sub"], sf, 800):
            tracked(d, (M, y), ln, sf, body_c, -0.012); y += 60
        y += 40
    if spec.get("footer"):
        d.line([(M, y), (M + 545, y)], fill=rule_c, width=2); y += 44
        ff = font(29, 400)
        for ln in wrap(d, spec["footer"], ff, 620):
            tracked(d, (M, y), ln, ff, body_c, -0.008); y += 40
    if y > H - (270 if spec.get("website", True) else 190):
        print("WARNING: text runs into the footer area; shorten the copy", file=sys.stderr)
    if spec.get("website", True):
        d.text((M, H - 232), "amlsmartguard.com.au", font=font(32, 400), fill=body_c)
    badge(img, dark)
    if style == "photo":
        import numpy as np
        g = photo_bg(spec["photo"], tone, spec.get("focus_x", 0.65), spec.get("flip", False)).convert("L").crop((M, 190, M + 700, y)).resize((140, max(1, (y - 190) // 5)))
        arr = np.asarray(g, dtype=float)
        sd, mean = arr.std(), arr.mean()
        ok = sd < 38 and ((tone == "dark" and mean < 110) or (tone == "light" and mean > 165))
        print(f"text-area check: brightness {mean:.0f}, busyness {sd:.0f} -> {'OK' if ok else 'TOO BUSY/LOW CONTRAST: pick a calmer photo, change focus_x or tone'}")
    img.save(out, optimize=True)
    print("saved", out, img.size)


# ---------------------------------------------------------------- bold formats
VIVID = (150, 70, 255)      # AMLSG Purple #9646FF
DEEPP = (65, 12, 140)
NEAR_BLACK = (20, 14, 30)
ORANGE = (255, 138, 61)
LILAC = (204, 165, 255)


def _setup(img, dark):
    global HILITE
    HILITE = LILAC if dark else ACCENT
    logo(img, white=dark)
    return ImageDraw.Draw(img, "RGBA")


def _kicker(d, text, fill, y=205):
    tracked(d, (M, y), text.upper(), font(26, 550), fill, 0.12)


def _pill(d, x, y, text, fg, bg, size=24, icon=None):
    f = font(size, 600)
    tw = sum(d.textlength(ch, font=f) + 0.1 * size for ch in text)
    pad, iw = 26, (30 if icon else 0)
    w, h = tw + pad * 2 + iw, size + 30
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bg)
    if icon == "flag":
        fx, fy = x + pad - 2, y + 12
        d.line([(fx, fy), (fx, fy + h - 24)], fill=fg, width=3)
        d.polygon([(fx + 2, fy), (fx + 22, fy + 7), (fx + 2, fy + 14)], fill=fg)
    tracked(d, (x + pad + iw, y + 14), text, f, fg, 0.1)
    return w


def _lines(d, text, f, fill, x, y, step, track=-0.022, maxw=880):
    for ln in wrap(d, text, f, maxw):
        tracked(d, (x, y), ln, f, fill, track); y += step
    return y


def _check(y, limit=H - 190):
    if y > limit:
        print("WARNING: text runs into the footer area; shorten the copy", file=sys.stderr)


def render_bignum(spec, out):
    """Giant figure on vivid signature purple. spec: label, number, unit, sub"""
    img = grain(network(Image.new("RGB", (W, H), VIVID), dark=True, seed=spec.get("seed", 3)), 2.5)
    d = _setup(img, True)
    _kicker(d, spec.get("label", ""), (255, 255, 255, 230))
    num = spec["number"]
    size = 560
    while size > 200:
        f = font(size, 520)
        if sum(d.textlength(c, font=f) - 0.04 * size for c in num) <= W - 2 * M:
            break
        size -= 20
    tracked(d, (M - 12, 200 + (560 - size) * 0.5), num, f, (255, 255, 255), -0.04)
    y = 800
    if spec.get("unit"):
        d.text((M, y), spec["unit"], font=font(96, 430), fill=(255, 255, 255)); y += 140
    y = _lines(d, spec.get("sub", ""), font(40, 400), (255, 255, 255, 235), M, y, 52, -0.008)
    _check(y)
    badge(img, True)
    img.save(out, optimize=True); print("saved", out)


def render_redflag(spec, out):
    """Red Flag Friday series on near-black. spec: headline, sub, footer"""
    img = Image.new("RGB", (W, H), NEAR_BLACK)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W * 0.35, H * 0.45, W * 1.4, H * 1.35], fill=DEEPP + (255,))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = img.convert("RGBA"); img.alpha_composite(glow)
    img = grain(network(img.convert("RGB"), dark=True, seed=spec.get("seed", 13)), 3)
    d = _setup(img, True)
    global HILITE
    HILITE = ORANGE
    _pill(d, M, 200, "RED FLAG FRIDAY", NEAR_BLACK, ORANGE + (255,), 24, icon="flag")
    y = _lines(d, spec["headline"], font(124, 470), (255, 255, 255), M - 5, 330, 134, -0.03)
    y = _lines(d, spec.get("sub", ""), font(48, 400), (255, 255, 255, 230), M, y + 40, 62, -0.01)
    if spec.get("footer"):
        d.text((M, y + 40), spec["footer"], font=font(29, 400), fill=(255, 255, 255, 180)); y += 80
    _check(y)
    badge(img, True)
    img.save(out, optimize=True); print("saved", out)


def render_myth(spec, out):
    """Myth vs Fact on light. spec: myth, fact, footer"""
    img = grain(network(light_bg(), dark=False, seed=spec.get("seed", 21)), 2.5)
    d = _setup(img, False)
    _pill(d, M, 200, "MYTH VS FACT", (255, 255, 255), VIVID + (255,), 24)
    d.text((W - 300, 180), "\u201c", font=font(420, 500), fill=VIVID + (45,))
    y = 360
    tracked(d, (M, y), "MYTH", font(30, 650), (160, 140, 190), 0.16); y += 50
    y = _lines(d, spec["myth"], font(70, 430), (150, 135, 175), M - 3, y, 80, -0.02)
    y += 50
    tracked(d, (M, y), "FACT", font(30, 650), ACCENT, 0.16); y += 50
    y = _lines(d, spec["fact"], font(96, 470), INK, M - 4, y, 104)
    if spec.get("footer"):
        y += 40
        d.line([(M, y), (M + 545, y)], fill=(60, 40, 110, 50), width=2); y += 44
        d.text((M, y), spec["footer"], font=font(29, 400), fill=BODY_LIGHT); y += 40
    _check(y)
    badge(img, False)
    img.save(out, optimize=True); print("saved", out)


def render_split(spec, out):
    """Photo on top, deep purple panel below. spec: photo, focus_x, flip, tag, headline, sub"""
    ph = photo_bg(spec["photo"], "dark", spec.get("focus_x", 0.5), spec.get("flip", False))
    img = Image.new("RGB", (W, H), NEAR_BLACK)
    img.paste(ph.crop((0, 0, W, 760)), (0, 0))
    panel = Image.new("RGB", (W, H - 700))
    pd = ImageDraw.Draw(panel)
    for yy in range(panel.height):
        t = yy / panel.height
        pd.line([(0, yy), (W, yy)], fill=tuple(int(DEEPP[i] * (1 - t) + NEAR_BLACK[i] * t) for i in range(3)))
    img.paste(panel, (0, 700))
    img = grain(img, 3)
    d = _setup(img, True)
    _pill(d, M, 640, spec.get("tag", "").upper(), (255, 255, 255), VIVID + (255,), 22)
    y = _lines(d, spec["headline"], font(84, 440), (255, 255, 255), M - 4, 770, 94)
    y = _lines(d, spec.get("sub", ""), font(38, 400), (255, 255, 255, 220), M, y + 30, 50, -0.008)
    _check(y)
    badge(img, True)
    img.save(out, optimize=True); print("saved", out)


def render_carousel(spec, out):
    """Carousel: cover + one slide per item + CTA slide. Writes out, out_2.png, ...
    spec: label, headline, big, slides:[{title, body}], cta_headline, cta_sub, footer"""
    base, ext = os.path.splitext(out)
    n = len(spec["slides"]) + 2
    files = []

    def dots(d, i, dark):
        for k in range(n):
            cx = W - 80 - (n - 1 - k) * 34
            on = (LILAC if dark else ACCENT) if k == i else ((255, 255, 255, 90) if dark else (205, 192, 220))
            d.ellipse([cx - 7, H - 118 - 7, cx + 7, H - 118 + 7], fill=on)

    # cover
    img = grain(network(light_bg(), dark=False, seed=spec.get("seed", 33)), 2.5)
    d = _setup(img, False)
    _kicker(d, spec.get("label", ""), (88, 70, 120, 255))
    if spec.get("big"):
        d.text((W - 330, 360), spec["big"], font=font(620, 600), fill=VIVID + (40,))
    y = _lines(d, spec["headline"], font(100, 470), INK, M - 4, 300, 108, maxw=760)
    _pill(d, M, y + 40, "SWIPE  \u2192", (255, 255, 255), INK + (255,), 26)
    dots(d, 0, False); badge(img, False)
    img.save(out, optimize=True); files.append(out)
    # item slides
    for i, it in enumerate(spec["slides"], start=1):
        img = grain(light_bg(), 2.5)
        d = _setup(img, False)
        _kicker(d, spec.get("label", ""), (88, 70, 120, 255))
        d.text((M - 8, 250), f"{i:02d}", font=font(260, 560), fill=VIVID)
        y = _lines(d, it["title"], font(84, 470), INK, M - 4, 560, 94, maxw=880)
        y += 30
        d.rounded_rectangle([M, y, M + 92, y + 6], radius=3, fill=ACCENT); y += 50
        y = _lines(d, it.get("body", ""), font(44, 400), BODY_LIGHT + (255,), M, y, 58, -0.01, maxw=900)
        _check(y)
        dots(d, i, False); badge(img, False)
        f = f"{base}_{i + 1}{ext}"; img.save(f, optimize=True); files.append(f)
    # CTA slide
    img = grain(network(Image.new("RGB", (W, H), VIVID), dark=True, seed=5), 2.5)
    d = _setup(img, True)
    y = _lines(d, spec.get("cta_headline", "Want this *handled*\nfor you?"), font(100, 470), (255, 255, 255), M - 4, 330, 110)
    y = _lines(d, spec.get("cta_sub", "Message us for a walkthrough."), font(46, 400), (255, 255, 255, 235), M, y + 40, 60, -0.01)
    d.text((M, H - 232), "amlsmartguard.com.au", font=font(32, 400), fill=(255, 255, 255, 230))
    dots(d, n - 1, True); badge(img, True)
    f = f"{base}_{n}{ext}"; img.save(f, optimize=True); files.append(f)
    print("saved carousel:", " ".join(files))


# ---------------------------------------------------------------- price formats
PLUM = (42, 13, 79)
PLUM2 = (110, 74, 134)
SOFT_LILAC = (199, 155, 242)
BAR = (45, 24, 64)


def icon(name, h, tint=True):
    """3D Fluent icon (MIT) from assets/icons, optionally tinted to brand plum/lilac."""
    im = Image.open(A("icons", name + ".png")).convert("RGBA")
    im = im.resize((int(im.width * h / im.height), h), Image.LANCZOS)
    if tint:
        import numpy as np
        a = np.asarray(im).astype(float)
        L = (a[..., :3] * [0.299, 0.587, 0.114]).sum(-1, keepdims=True) / 255.0
        L = np.clip((L - 0.15) / 0.8, 0, 1) ** 1.25
        dark, mid, light = np.array([52, 8, 70]), np.array([150, 70, 190]), np.array([246, 214, 252])
        rgb = np.where(L < 0.5, dark + (mid - dark) * (L / 0.5), mid + (light - mid) * ((L - 0.5) / 0.5))
        a[..., :3] = rgb
        im = Image.fromarray(a.clip(0, 255).astype("uint8"), "RGBA")
    return im


def gradient_text(img, xy, text, f, c0, c1, track=-0.03):
    """Draw text filled with a left-to-right gradient (c0 -> c1)."""
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    x, y = xy
    for ch in text:
        md.text((x, y), ch, font=f, fill=255)
        x += md.textlength(ch, font=f) + track * f.size
    grad = Image.new("RGB", img.size)
    gd = ImageDraw.Draw(grad)
    x0, x1 = xy[0], max(x, xy[0] + 1)
    for gx in range(img.size[0]):
        t = min(1, max(0, (gx - x0) / (x1 - x0)))
        gd.line([(gx, 0), (gx, img.size[1])], fill=tuple(int(c0[i] * (1 - t) + c1[i] * t) for i in range(3)))
    img.paste(grad, (0, 0), mask)
    return x


def _price_base():
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    g = np.clip(1 - np.hypot(xx - W * 1.05, yy - H * 0.05) / (W * 0.9), 0, 1) ** 2
    base = np.array([253, 251, 255], float)
    lil = np.array([238, 226, 252], float)
    img = base * (1 - g[..., None]) + lil * g[..., None]
    return grain(Image.fromarray(img.astype("uint8"), "RGB"), 2)


def _cta_bar(img, text):
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, H - 130, W, H], fill=BAR)
    d.text((M, H - 65), text, font=font(36, 600), fill=(255, 255, 255), anchor="lm")
    cx, cy = W - M - 10, H - 65
    d.line([(cx - 14, cy - 18), (cx + 4, cy), (cx - 14, cy + 18)], fill=(255, 255, 255), width=5, joint="curve")


def render_price(spec, out):
    """Price/value post inspired by bold ad layouts.
    spec: headline (dark gradient lines), headline2 (soft lilac lines, *word* = bold vivid caps),
          icons [names], sub (normal), sub_bold (bold line), cta (bottom bar text)"""
    img = _price_base()
    d = _setup(img, False)
    y = 250
    hf = font(spec.get("headline_size", 118), 640)
    for ln in spec["headline"].split("\n"):
        gradient_text(img, (M - 6, y), ln, hf, PLUM, PLUM2); y += int(hf.size * 1.02)
    y += 10
    h2 = font(spec.get("headline2_size", 100), 520)
    h2b = font(spec.get("headline2_size", 100), 700)
    lines2 = spec.get("headline2", "").split("\n")
    last_x = M
    for i, ln in enumerate(lines2):
        x = M - 4
        on = False
        for part in ln.split("*"):
            if part:
                f = h2b if on else h2
                txt = part.upper() if on else part
                for ch in txt:
                    d.text((x, y), ch, font=f, fill=(VIVID if on else SOFT_LILAC))
                    x += d.textlength(ch, font=f) - 0.03 * f.size
            on = not on
        last_x = x
        if i < len(lines2) - 1:
            y += int(h2.size * 1.12)
    ix = last_x + 26
    for name in spec.get("icons", [])[:2]:
        ic = icon(name, int(h2.size * 1.1), spec.get("tint", True))
        img.paste(ic, (int(ix), int(y + h2.size * 0.05)), ic); ix += ic.width + 6
    y += int(h2.size * 1.5)
    if spec.get("sub"):
        y = _lines(d, spec["sub"], font(46, 430), PLUM, M, y, 58, -0.02)
    if spec.get("sub_bold"):
        y = _lines(d, spec["sub_bold"], font(50, 680), PLUM, M, y, 62, -0.025)
    _check(y, H - 260)
    _cta_bar(img, spec.get("cta", "See plans at amlsmartguard.com.au"))
    _small_badge(img, H - 130 - 30)
    img.save(out, optimize=True); print("saved", out)


def _small_badge(img, bottom):
    mark = Image.open(A("lexisnexis_dark.png")).convert("RGBA")
    mh = 32
    mark = mark.resize((int(mark.width * mh / mark.height), mh), Image.LANCZOS)
    d = ImageDraw.Draw(img, "RGBA")
    f = font(20, 500)
    tw = d.textlength("Powered by", font=f)
    h = 52; w = 24 + tw + 12 + mark.width + 24
    d.rounded_rectangle([M, bottom - h, M + w, bottom], radius=h // 2, fill=(255, 255, 255, 200), outline=(215, 200, 235), width=2)
    d.text((M + 24, bottom - h / 2), "Powered by", font=f, fill=(60, 45, 95), anchor="lm")
    img.paste(mark, (int(M + 24 + tw + 12), int(bottom - h + (h - mh) / 2)), mark)


def render_included(spec, out):
    """'One fee, all of this' checklist. spec: label, headline, items[], price, note, cta"""
    img = _price_base()
    d = _setup(img, False)
    _kicker(d, spec.get("label", ""), (88, 70, 120, 255))
    y = 270
    hf = font(104, 620)
    for ln in spec["headline"].split("\n"):
        x = M - 5; on = False
        for part in ln.split("*"):
            for ch in part:
                d.text((x, y), ch, font=hf, fill=(VIVID if on else PLUM))
                x += d.textlength(ch, font=hf) - 0.03 * hf.size
            on = not on
        y += 112
    y += 30
    tick = icon("check_mark_button", 58, True)
    for it in spec.get("items", [])[:6]:
        img.paste(tick, (M, int(y - 4)), tick)
        y2 = _lines(d, it, font(43, 450), PLUM, M + 82, y, 53, -0.015, maxw=880)
        y = max(y2, y + 53) + 26
    y += 30
    if spec.get("price"):
        d.text((M, y), spec["price"], font=font(76, 680), fill=VIVID); y += 96
    if spec.get("note"):
        d.text((M, y), spec["note"], font=font(32, 450), fill=(110, 90, 140)); y += 44
    _check(y, H - 230)
    _cta_bar(img, spec.get("cta", "See plans at amlsmartguard.com.au"))
    img.save(out, optimize=True); print("saved", out)


def render(spec, out):
    st = spec.get("style", "purple")
    fn = {"bignum": render_bignum, "redflag": render_redflag, "myth": render_myth,
          "split": render_split, "carousel": render_carousel,
          "price": render_price, "included": render_included}.get(st, render_standard)
    fn(spec, out)


if __name__ == "__main__":
    render(json.load(open(sys.argv[1])), sys.argv[2])
