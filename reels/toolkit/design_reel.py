#!/usr/bin/env python3
"""Conversion-style Reel renderer (AML Smart Guard).

Design system: full-bleed real footage cut every 2-3.5 s (slow push-in or pull-out on every shot, clean grade, no purple wash),
ONE glass text panel in the lower third (kept left of Instagram's right-hand icon column) that carries every spoken word
with word-by-word reveal, a numbered question flow, and a full-screen "comment to book" end card with a typing animation.
Subtle synthesised sound design (cut whooshes, pops, typing ticks, one ding). Every spoken sentence appears on screen.

Usage (from the working folder, spec next to the clips):
  python3 -I design_reel.py align  spec.json
  python3 -I design_reel.py frames spec.json 1.0 6.5 ...
  python3 -I design_reel.py render spec.json
Spec: see examples/design_reel_spec.json (phrases = measured start/end seconds in the voiceover file; times may be
"p3.start", "p3.end-0.2", "end", or plain seconds, all on the Reel timeline = voiceover time + lead).
"""
import sys, os, re, json, math, subprocess, wave, shutil
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reel_engine as R

W, H, FPS = R.W, R.H, R.FPS
SW, SH = 1188, 2112                      # decoded source frame (1.1x the output) so push-ins never upscale
PURPLE, T3, WHITE = R.PURPLE, R.T3, R.WHITE
LIGHT = (190, 142, 255)
INK = (20, 14, 30)
PANEL = (60, 1000, 900, 1480)            # x0, y0, x1, y1: left of the right-hand Instagram icon column, above the caption area
PAD = 54
cache = {}


def cached(key, fn):
    if key not in cache:
        cache[key] = fn()
    return cache[key]


# ------------------------------------------------------------------ spec / time
def load(path):
    spec = json.load(open(path))
    return spec, os.path.dirname(os.path.abspath(path))


def timebase(spec):
    lead = spec.get("lead", 0.15)
    ph = spec["phrases"]
    vo_dur = spec.get("vo_duration") or max(p["end"] for p in ph) + 0.2
    total = spec.get("duration") or (vo_dur + lead + spec.get("tail", 1.0))

    def T(x):
        if isinstance(x, (int, float)):
            return float(x)
        m = re.fullmatch(r"p(\d+)(?:\.(start|end))?([+-][\d.]+)?", x.strip())
        if m:
            p = ph[int(m[1])]
            v = p["end"] if m[2] == "end" else p["start"]
            return v + lead + (float(m[3]) if m[3] else 0.0)
        m = re.fullmatch(r"end([+-][\d.]+)?", x.strip())
        if m:
            return total + (float(m[1]) if m[1] else 0.0)
        raise ValueError(f"bad time {x!r}")
    return T, total, lead


def phrase_words(spec, i):
    """Words of phrase i with estimated start/end (proportional to letters) on the Reel timeline."""
    p, lead = spec["phrases"][i], spec.get("lead", 0.15)
    ws = p["text"].split()
    def wt(w):
        core = re.sub(r"\W", "", w)
        if core.isupper() and 2 <= len(core) <= 4:     # initialisms (AML) are spelled out letter by letter
            return len(core) * 2.5 + 1.5
        return len(core) + 1.5
    wts = [wt(w) for w in ws]
    tot, acc, out = sum(wts), 0.0, []
    t0, t1 = p["start"] + lead, p["end"] + lead
    for w, wt in zip(ws, wts):
        a = t0 + (t1 - t0) * acc / tot
        acc += wt
        out.append((w, a, t0 + (t1 - t0) * acc / tot))
    return out


class Ctx:
    def __init__(self, spec, base):
        self.spec, self.base = spec, base
        self.T, self.total, self.lead = timebase(spec)
        T = self.T
        self.shots = []
        for i, s in enumerate(spec["shots"]):
            n0 = round(T(s["start"]) * FPS)
            n1 = round((T(spec["shots"][i + 1]["start"]) if i + 1 < len(spec["shots"]) else self.total) * FPS)
            self.shots.append(dict(s, n0=n0, n1=n1))
        self.scenes = []
        for sc in spec["scenes"]:
            d = dict(sc)
            d["at"], d["until"] = T(sc["at"]), T(sc["until"])
            for k in ("badge_at", "type_at", "type_until", "post_at"):
                if k in sc:
                    d[k] = T(sc[k])
            self.scenes.append(d)
        self.cta = next((s for s in self.scenes if s["kind"] == "cta"), None)
        self.cuts = [sh["n0"] / FPS for sh in self.shots[1:]]


# ------------------------------------------------------------------ small sprites
def spr(text, wt, size, color, spacing=0):
    return R.tsprite(text, wt, size, tuple(color), None, spacing)


def paste_l(fr, sp, x, cy, a=1.0, s=1.0):
    """Paste sprite with its left glyph edge at x (sprites carry 8 px of padding)."""
    R.paste_c(fr, sp, x - 8 + sp.width * s / 2, cy, a=a, s=s)


def rrect_sprite(w, h, r, fill, alpha=255, outline=None, ow=0, ss=3):
    def mk():
        im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=r * ss, fill=tuple(fill) + (alpha,),
                            outline=(tuple(outline) + (255,)) if outline else None, width=ow * ss)
        return im.resize((w, h), Image.LANCZOS)
    return cached(("rr", w, h, r, tuple(fill), alpha, outline, ow), mk)


def badge_sprite(num):
    def mk():
        base = rrect_sprite(100, 100, 30, PURPLE)
        im = base.copy()
        f = R.font("Bold", 66)
        ImageDraw.Draw(im).text((50, 53), str(num), font=f, fill=WHITE, anchor="mm")
        return im
    return cached(("badge", num), mk)


def dot_sprite(filled):
    def mk():
        ss, d = 4, 22
        im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        if filled:
            dr.ellipse([0, 0, d * ss - 1, d * ss - 1], fill=LIGHT + (255,))
        else:
            dr.ellipse([3 * ss, 3 * ss, (d - 3) * ss, (d - 3) * ss], outline=(255, 255, 255, 110), width=3 * ss)
        return im.resize((d, d), Image.LANCZOS)
    return cached(("dot", filled), mk)


def calendar_sprite(size=120):
    def mk():
        ss = 4
        s = size * ss
        im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([6 * ss, 14 * ss, s - 6 * ss, s - 6 * ss], radius=18 * ss, fill=(255, 255, 255, 255))
        d.rounded_rectangle([6 * ss, 14 * ss, s - 6 * ss, 46 * ss], radius=18 * ss, fill=PURPLE + (255,))
        d.rectangle([6 * ss, 34 * ss, s - 6 * ss, 46 * ss], fill=PURPLE + (255,))
        for x in (34, s // ss - 34):
            d.rounded_rectangle([(x - 5) * ss, 4 * ss, (x + 5) * ss, 28 * ss], radius=5 * ss, fill=(230, 210, 255, 255))
        for r in range(2):
            for c in range(3):
                cx, cy = (30 + c * 30) * ss, (66 + r * 22) * ss
                d.rounded_rectangle([cx - 7 * ss, cy - 7 * ss, cx + 7 * ss, cy + 7 * ss], radius=3 * ss,
                                    fill=(PURPLE if (r, c) == (1, 1) else (214, 198, 240)) + (255,))
        return im.resize((size, size), Image.LANCZOS)
    return cached(("cal", size), mk)


# ------------------------------------------------------------------ word reveal text
def layout(words, size, max_w, gap=1.2):
    def mk():
        f = R.font("Bold", size)
        sp = f.getlength(" ")
        lines, cur, cw = [], [], 0.0
        for w in words:
            wl = f.getlength(w)
            if cur and cw + sp + wl > max_w:
                lines.append(cur)
                cur, cw = [], 0.0
            cur.append((w, wl))
            cw += (sp if len(cur) > 1 else 0) + wl
        if cur:
            lines.append(cur)
        pos = []
        for li, ln in enumerate(lines):
            x = 0.0
            for w, wl in ln:
                pos.append((x + wl / 2, li * size * gap))
                x += wl + sp
        return pos, len(lines) * size * gap, [sum(wl for _, wl in ln) + sp * (len(ln) - 1) for ln in lines]
    return cached(("lay", tuple(words), size, max_w, gap), mk)


def reveal(fr, t, wts, x, y, max_w, size, a, center=False, gap=1.2):
    """Word-by-word text: unspoken words dim, the word being spoken in light purple, spoken words white."""
    words = [w for w, _, _ in wts]
    pos, hgt, widths = layout(words, size, max_w, gap)
    for (w, t0, t1), (px, py) in zip(wts, pos):
        if t < t0 - 0.02:
            col, al = WHITE, 0.30
        elif t < t1 + 0.03:
            col, al = LIGHT, 1.0
        else:
            col, al = WHITE, 1.0
        sp = spr(w, "Bold", size, col)
        li = int(round(py / (size * gap)))
        cx = x + px + ((max_w - widths[li]) / 2 if center else 0)
        R.paste_c(fr, sp, cx, y + py + size * gap / 2, a=a * al)
    return hgt


# ------------------------------------------------------------------ frame furniture
def grad_overlay():
    def mk():
        ys = np.arange(H, dtype=np.float32)
        a = np.interp(ys, [0, 330, 700, 900, 1500, 1920], [0.50, 0.0, 0.0, 0.10, 0.50, 0.62])
        arr = np.zeros((H, W, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = 12, 6, 24
        arr[..., 3] = (a * 255).astype(np.uint8)[:, None]
        return Image.fromarray(arr, "RGBA")
    return cached("grad", mk)


def glass(fr, box, k=1.0):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    reg = fr.crop(box)
    small = reg.resize((w // 3, h // 3), Image.BILINEAR).filter(ImageFilter.GaussianBlur(7)).resize((w, h), Image.BILINEAR)
    small = Image.blend(small, Image.new("RGB", (w, h), (26, 12, 48)), 0.66)
    mask = cached(("gm", w, h), lambda: rrect_sprite(w, h, 46, (255, 255, 255)).getchannel("A"))
    out = Image.composite(small, reg, mask)
    if k < 1.0:
        out = Image.blend(reg, out, k)
    fr.paste(out, (x0, y0))
    bd = cached(("gb", w, h), lambda: rrect_sprite(w, h, 46, (0, 0, 0), alpha=0, outline=T3, ow=2))
    R.paste_c(fr, bd, x0 + w / 2, y0 + h / 2, a=0.55 * k)


def fade(t, a0, a1, din=0.28, dout=0.22):
    return min(R.prog(t, a0, din), 1 - R.prog(t, a1 - dout, dout))


# ------------------------------------------------------------------ scenes (panel contents)
def scene_alpha(t, s):
    a = fade(t, s["at"], s["until"])
    dy = (1 - R.eo3(R.prog(t, s["at"], 0.38))) * 28
    return a, dy


def c_hook(fr, t, s, ctx):
    a, dy = scene_alpha(t, s)
    x0, y0, x1, y1 = PANEL
    pop = R.clamp(R.back(R.prog(t, s["at"] + 0.05, 0.4)), 0, 1.25)
    num = spr(str(s.get("number", 3)), "Bold", 250, LIGHT)
    R.paste_c(fr, num, x0 + PAD + num.width / 2 - 8, y0 + 150 + dy, a=a, s=max(0.01, pop))
    q = spr(s.get("word", "questions"), "Bold", 92, WHITE)
    paste_l(fr, q, x0 + PAD + 150, y0 + 176 + dy, a=a * R.eo3(R.prog(t, s["at"] + 0.22, 0.35)))
    reveal(fr, t, phrase_words(ctx.spec, s["text_phrase"]), x0 + PAD, y0 + 320 + dy, 744, 50, a, gap=1.2)


def c_q(fr, t, s, ctx):
    a, dy = scene_alpha(t, s)
    x0, y0, x1, y1 = PANEL
    bk = R.clamp(R.back(R.prog(t, s["badge_at"], 0.4)), 0, 1.25)
    b = badge_sprite(s["num"])
    R.paste_c(fr, b, x0 + PAD + 50, y0 + PAD + 48 + dy, a=a, s=max(0.01, bk))
    lab = spr(f"QUESTION {s['num']} OF 3", "Medium", 30, T3, spacing=5)
    paste_l(fr, lab, x0 + PAD + 128, y0 + PAD + 48 + dy, a=a * R.eo3(R.prog(t, s["badge_at"] + 0.1, 0.3)))
    for i in range(3):
        R.paste_c(fr, dot_sprite(i < s["num"]), x1 - PAD - 11 - (2 - i) * 38, y0 + PAD + 48 + dy, a=a)
    ws = phrase_words(ctx.spec, s["text_phrase"])
    reveal(fr, t, ws, x0 + PAD, y0 + 196 + dy, 744, 64, a)


def c_say(fr, t, s, ctx):
    """One or two phrases revealed word by word, optional pill label; content centred in the panel."""
    a, dy = scene_alpha(t, s)
    x0, y0, x1, y1 = PANEL
    size = s.get("size", 62)
    ws1 = phrase_words(ctx.spec, s["phrase"])
    hgt = layout([w for w, _, _ in ws1], size, 744)[1]
    total = (78 if s.get("label") else 0) + hgt
    if s.get("phrase2") is not None:
        ws2 = phrase_words(ctx.spec, s["phrase2"])
        h2 = layout([w for w, _, _ in ws2], s.get("size2", 44), 744, 1.18)[1]
        total += 14 + h2
    y = y0 + max(PAD, (y1 - y0 - total) / 2) + dy
    if s.get("label"):
        lab = spr(s["label"], "Bold", 28, WHITE, spacing=5)
        pw, ph = lab.width + 36, 52
        R.paste_c(fr, rrect_sprite(pw, ph, 26, PURPLE), x0 + PAD + pw / 2, y + 26, a=a)
        R.paste_c(fr, lab, x0 + PAD + pw / 2, y + 27, a=a)
        y += 78
    reveal(fr, t, ws1, x0 + PAD, y, 744, size, a)
    if s.get("phrase2") is not None:
        reveal(fr, t, ws2, x0 + PAD, y + hgt + 14, 744, s.get("size2", 44), a, gap=1.18)


# ------------------------------------------------------------------ CTA (full screen)
def blurred_dark(fr, k):
    small = fr.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5)).resize((W, H), Image.BILINEAR)
    small = Image.blend(small, Image.new("RGB", (W, H), (20, 8, 40)), 0.62)
    return Image.blend(fr, small, k)


def draw_cta(fr, t, ctx):
    s = ctx.cta
    k = R.eo3(R.prog(t, s["at"], 0.45))
    if k <= 0:
        return fr
    fr = blurred_dark(fr, k)
    cx = W / 2
    a = k
    hp = s.get("headline_phrase")
    if hp is not None:
        ws = phrase_words(ctx.spec, hp)
        reveal(fr, t, ws, 110, 520, W - 220, 84, a * R.eo3(R.prog(t, ws[0][1] - 0.15, 0.3)), center=True)
    lab = spr("COMMENT", "Medium", 38, T3, spacing=10)
    R.paste_c(fr, lab, cx, 745 + (1 - k) * 20, a=a * R.eo3(R.prog(t, s["at"] + 0.45, 0.35)))
    bw, bh = 900, 168
    pk = R.clamp(R.back(R.prog(t, s["at"] + 0.5, 0.45)), 0, 1.15)
    post_p = R.prog(t, s["post_at"], 0.5)
    pulse = 1.0 + 0.06 * math.sin(math.pi * min(1.0, post_p * 1.6)) if post_p > 0 else 1.0
    by = 890
    bub = rrect_sprite(bw, bh, 84, (255, 255, 255))
    R.paste_c(fr, bub, cx, by, a=a, s=max(0.01, pk * pulse))
    if pk > 0.9:
        av = rrect_sprite(96, 96, 48, PURPLE)
        R.paste_c(fr, av, cx - bw / 2 + 80, by, a=a)
        typed_full = s.get("word", "WALKTHROUGH")
        t0, t1 = s["type_at"], s["type_until"]
        n = int(round(len(typed_full) * R.clamp((t - t0) / max(0.1, t1 - t0 - 0.15))))
        typed = typed_full[:n]
        tw = 0
        if typed:
            tsp = spr(typed, "Bold", 62, INK)
            paste_l(fr, tsp, cx - bw / 2 + 150, by + 2, a=a)
            tw = tsp.width - 16
        if t < s["post_at"] + 0.3 and int(t * 2.2) % 2 == 0:
            R.paste_c(fr, rrect_sprite(5, 64, 2, PURPLE), cx - bw / 2 + 150 + tw + 6, by + 2, a=a)
        pa = 0.35 + 0.65 * R.prog(t, t1 - 0.1, 0.2)
        R.paste_c(fr, spr("Post", "Bold", 40, PURPLE), cx + bw / 2 - 90, by + 2, a=a * pa,
                  s=1.0 + 0.12 * math.sin(math.pi * min(1, post_p * 2)) if post_p > 0 else 1.0)
    lk = s.get("link_phrase")
    if lk is not None:
        ws = phrase_words(ctx.spec, lk)[s.get("link_skip", 0):]
        d = s.get("link_delay", 0.0)
        ws = [(w[0].upper() + w[1:] if i == 0 else w, a0 + d, a1) for i, (w, a0, a1) in enumerate(ws)]
        la = R.eo3(R.prog(t, ws[0][1] - 0.1, 0.35)) * k
        ck = R.clamp(R.back(R.prog(t, ws[0][1] - 0.1, 0.5)), 0, 1.2)
        R.paste_c(fr, calendar_sprite(132), cx, 1120, a=la, s=max(0.01, ck))
        reveal(fr, t, ws, 190, 1215, W - 380, 56, la, center=True, gap=1.22)
    return fr


# ------------------------------------------------------------------ whole frame
def compose(src, t, u, shot, ctx):
    z0, z1 = shot.get("zoom", [1.0, 1.08])
    z = z0 + (z1 - z0) * R.eio(u)
    ww, hh = SW / z, SH / z
    box = ((SW - ww) / 2, (SH - hh) / 2, (SW + ww) / 2, (SH + hh) / 2)
    fr = src.resize((W, H), Image.BICUBIC, box=box)
    g = grad_overlay()
    fr.paste(g, (0, 0), g)
    tag = spr("AML SMART GUARD", "Bold", 28, WHITE, spacing=8)
    R.paste_c(fr, rrect_sprite(tag.width + 40, 52, 26, (18, 8, 36), alpha=140), W / 2, 292, a=1.0)
    R.paste_c(fr, tag, W / 2, 292, a=0.95)
    cta = ctx.cta
    panel_k = R.eo3(R.prog(t, 0.05, 0.45)) * (1 - R.prog(t, cta["at"] - 0.05, 0.3) if cta else 1.0)
    if panel_k > 0.01:
        glass(fr, PANEL, panel_k)
        for s in ctx.scenes:
            if s["kind"] == "cta" or not (s["at"] - 0.01 <= t <= s["until"] + 0.01):
                continue
            {"hook": c_hook, "q": c_q, "say": c_say}[s["kind"]](fr, t, s, ctx)
    if cta and t >= cta["at"] - 0.02:
        fr = draw_cta(fr, t, ctx)
    return fr


# ------------------------------------------------------------------ footage
def probe_wh(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip().split(",")
    return int(o[0]), int(o[1])


def src_cmd(shot, ctx, n, t0=None, one=False):
    path = os.path.join(ctx.base, ctx.spec.get("clips_dir", "clips"), shot["clip"])
    iw, ih = probe_wh(path)
    ar = 9 / 16
    if iw / ih > ar + 0.01:
        cw, ch = int(ih * ar) // 2 * 2, ih
        cx, cy = int(shot.get("fx", 0.5) * (iw - cw)), 0
    else:
        cw, ch = iw, int(iw / ar) // 2 * 2
        cx, cy = 0, int(shot.get("fy", 0.5) * (ih - ch))
    vf = f"crop={cw}:{ch}:{cx}:{cy},scale={SW}:{SH}:flags=lanczos,eq=contrast=1.05:saturation=1.10:brightness=0.01,fps={FPS}"
    ss = shot["src0"] + (t0 or 0.0)
    return ["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}", "-i", path, "-vf", vf, "-frames:v", str(1 if one else n),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]


def render_shot(args):
    i, spec_path, out = args
    spec, base = load(spec_path)
    ctx = Ctx(spec, base)
    shot = ctx.shots[i]
    n = shot["n1"] - shot["n0"]
    fsz = SW * SH * 3
    dec = subprocess.Popen(src_cmd(shot, ctx, n), stdout=subprocess.PIPE, bufsize=fsz * 2)
    tmp = out + ".tmp.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", "-r", str(FPS), "-g", "30", "-an", "-f", "mp4", tmp], stdin=subprocess.PIPE)
    last = None
    for f in range(n):
        raw = dec.stdout.read(fsz)
        if len(raw) < fsz:
            raw = last
            if raw is None:
                raise RuntimeError(f"no frames decoded for shot {i} ({shot['clip']})")
        last = raw
        src = Image.frombuffer("RGB", (SW, SH), raw, "raw", "RGB", 0, 1)
        t = (shot["n0"] + f) / FPS
        fr = compose(src, t, f / max(1, n - 1), shot, ctx)
        enc.stdin.write(fr.tobytes())
    enc.stdin.close()
    enc.wait()
    dec.stdout.close()
    dec.wait()
    os.rename(tmp, out)
    return out


# ------------------------------------------------------------------ sound design
def sfx_track(ctx, path):
    sr = 48000
    n = int(ctx.total * sr) + sr
    tr = np.zeros(n, np.float32)
    rng = np.random.default_rng(7)

    def add(t, sig, g):
        i = int(t * sr)
        if i < 0 or i >= n:
            return
        sig = sig[: n - i]
        tr[i:i + len(sig)] += sig * g

    def whoosh(d=0.30):
        m = int(d * sr)
        x = np.linspace(0, 1, m, dtype=np.float32)
        env = np.sin(np.pi * x) ** 2
        noise = rng.standard_normal(m).astype(np.float32)
        a = 0.04 + 0.35 * x
        y = np.zeros(m, np.float32)
        for k in range(1, m):
            y[k] = y[k - 1] + a[k] * (noise[k] - y[k - 1])
        return y * env

    def pop(f=620, d=0.14):
        m = int(d * sr)
        x = np.arange(m, dtype=np.float32) / sr
        return (np.sin(2 * np.pi * f * (1 + 0.5 * np.exp(-x * 40)) * x) * np.exp(-x * 32)).astype(np.float32)

    def tick():
        m = int(0.012 * sr)
        return (rng.standard_normal(m) * np.exp(-np.arange(m) / (0.003 * sr))).astype(np.float32)

    def ding(d=0.8):
        m = int(d * sr)
        x = np.arange(m, dtype=np.float32) / sr
        return ((np.sin(2 * np.pi * 1318 * x) + 0.5 * np.sin(2 * np.pi * 1975 * x)) * np.exp(-x * 5.5)).astype(np.float32)

    w = whoosh()
    for c in ctx.cuts:
        add(c - 0.18, w, 0.55)
    for s in ctx.scenes:
        if s["kind"] == "hook":
            add(s["at"] + 0.08, pop(520), 0.9)
        if s["kind"] == "q":
            add(s["badge_at"], pop(700), 0.9)
        if s["kind"] == "cta":
            add(s["at"] + 0.2, pop(480), 0.8)
            t0, t1 = s["type_at"], s["type_until"]
            word = s.get("word", "WALKTHROUGH")
            for k in range(len(word)):
                add(t0 + (t1 - t0 - 0.15) * k / len(word), tick(), 0.5)
            add(s["post_at"], pop(880, 0.1), 0.9)
            lk = phrase_words(ctx.spec, s["link_phrase"])[s.get("link_skip", 0)][1] + s.get("link_delay", 0.0)
            add(lk - 0.05, ding(), 0.8)
    tr = np.tanh(tr * 0.9) * 0.14      # keep it under the voice
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((tr * 32767).astype(np.int16).tobytes())


def build_audio(ctx, wd, out):
    vo = os.path.join(ctx.base, ctx.spec["vo"])
    sfx = os.path.join(wd, "sfx.wav")
    sfx_track(ctx, sfx)
    tot = ctx.total
    fc = (f"[0:a]adelay={int(ctx.lead * 1000)}:all=1,aresample=48000[v];[1:a]aresample=48000[s];"
          f"[v][s]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000,"
          f"apad=whole_dur={tot:.3f},atrim=0:{tot:.3f}[o]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vo, "-i", sfx, "-filter_complex", fc, "-map", "[o]", "-ac", "2",
                    "-c:a", "aac", "-b:a", "192k", out], check=True)


# ------------------------------------------------------------------ commands
def cmd_align(spec_path):
    spec, base = load(spec_path)
    ctx = Ctx(spec, base)
    print(f"total {ctx.total:.2f}s  lead {ctx.lead}")
    for i, p in enumerate(spec["phrases"]):
        print(f"p{i:<2} {p['start'] + ctx.lead:6.2f} - {p['end'] + ctx.lead:6.2f}  {p['text']}")
    print("shots:")
    for i, s in enumerate(ctx.shots):
        d = (s["n1"] - s["n0"]) / FPS
        path = os.path.join(base, spec.get("clips_dir", "clips"), s["clip"])
        clip_d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                      capture_output=True, text=True).stdout.strip() or 0)
        warn = "  WARNING: clip too short" if s["src0"] + d > clip_d - 0.05 else ""
        print(f"  {i}: {s['n0'] / FPS:6.2f} - {s['n1'] / FPS:6.2f} ({d:.2f}s) {s['clip']} src0 {s['src0']}{warn}")
    print("scenes:")
    for s in ctx.scenes:
        print(f"  {s['kind']:5} {s['at']:6.2f} - {s['until']:6.2f}")


def cmd_frames(spec_path, times):
    spec, base = load(spec_path)
    ctx = Ctx(spec, base)
    wd = os.path.join(base, "work")
    os.makedirs(wd, exist_ok=True)
    for t in times:
        f = int(round(t * FPS))
        shot = next((s for s in ctx.shots if s["n0"] <= f < s["n1"]), ctx.shots[-1])
        local = (f - shot["n0"]) / FPS
        raw = subprocess.run(src_cmd(shot, ctx, 1, t0=local, one=True), capture_output=True).stdout
        src = Image.frombuffer("RGB", (SW, SH), raw, "raw", "RGB", 0, 1)
        fr = compose(src, f / FPS, (f - shot["n0"]) / max(1, shot["n1"] - shot["n0"] - 1), shot, ctx)
        p = os.path.join(wd, f"d_{t:06.2f}.png")
        fr.save(p)
        print("saved", p)


def cmd_render(spec_path):
    spec, base = load(spec_path)
    ctx = Ctx(spec, base)
    wd = os.path.join(base, "work")
    if os.path.isdir(wd):
        shutil.rmtree(wd)
    os.makedirs(wd)
    jobs = [(i, os.path.abspath(spec_path), os.path.join(wd, f"shot{i:02d}.mp4")) for i in range(len(ctx.shots))]
    with Pool(2) as pool:
        outs = pool.map(render_shot, jobs, chunksize=1)
    lst = os.path.join(wd, "list.txt")
    open(lst, "w").write("".join(f"file '{o}'\n" for o in outs))
    silent = os.path.join(wd, "silent.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
    aud = os.path.join(wd, "audio.m4a")
    build_audio(ctx, wd, aud)
    out = os.path.join(base, spec.get("out", "reel.mp4"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", aud, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
                    "-movflags", "+faststart", "-shortest", out + ".tmp.mp4"], check=True)
    os.rename(out + ".tmp.mp4", out)
    print("rendered", out)
    R.cmd_qc(out)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "align":
        cmd_align(sys.argv[2])
    elif cmd == "frames":
        cmd_frames(sys.argv[2], [float(x) for x in sys.argv[3:]])
    elif cmd == "render":
        cmd_render(sys.argv[2])
    else:
        sys.exit(__doc__)
