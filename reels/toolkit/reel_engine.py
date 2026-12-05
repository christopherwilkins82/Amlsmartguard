#!/usr/bin/env python3
"""AML Smart Guard Reel Engine - spec-driven 1080x1920 / 30 fps Instagram Reels over real-life footage.

  python3 reel_engine.py align  spec.json            # print phrase timings measured from the voiceover
  python3 reel_engine.py frames spec.json 1.2 5.0    # save preview PNGs at those times
  python3 reel_engine.py render spec.json            # render the final mp4 (video + audio + captions)
  python3 reel_engine.py qc     out.mp4              # duration/loudness/jump checks + contact sheet

See README.md for the spec format. Times in the spec are numbers (seconds) or expressions such as
"p3" (start of phrase 3), "p3.end", "p3+0.2", "end", "vo_end".
"""
import sys, os, re, json, math, subprocess, functools, shutil
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
import numpy as np

W, H, FPS = 1080, 1920, 30
PURPLE = (150, 70, 255)
DEEP = (65, 12, 140)
T1 = (242, 232, 255)
T2 = (230, 210, 255)
T3 = (204, 165, 255)
WHITE = (255, 255, 255)
GREEN = (46, 204, 143)
AMBER = (255, 176, 32)
BG = (20, 14, 30)
TINT_COL = (22, 10, 42)
XFADE = 0.30
CAP_CY = 1388

FD = "/usr/share/fonts/truetype/google-fonts/"
FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


@functools.lru_cache(None)
def font(w, size):
    for p in (f"{FD}Poppins-{w}.ttf", f"{FD}Poppins-Bold.ttf", FALLBACK):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, d):
    return clamp((t - t0) / d) if d > 0 else (1.0 if t >= t0 else 0.0)


def eo3(x):
    return 1 - (1 - x) ** 3


def eio(x):
    return 0.5 - 0.5 * math.cos(math.pi * x)


def back(x, s=1.4):
    x = x - 1
    return 1 + x * x * ((s + 1) * x + s)


# ---------------------------------------------------------------- sprites
def layer(mask, color, a=255):
    im = Image.new("RGBA", mask.size, tuple(color) + (255,))
    if a != 255:
        mask = mask.point(lambda v: v * a // 255)
    im.putalpha(mask)
    return im


def comp(*layers):
    out = layers[0].copy()
    for l in layers[1:]:
        out = Image.alpha_composite(out, l)
    return out


def paste_c(fr, sp, cx, cy, a=1.0, s=1.0):
    if a <= 0.003 or s <= 0.001:
        return
    if s != 1.0:
        sp = sp.resize((max(1, round(sp.width * s)), max(1, round(sp.height * s))), Image.LANCZOS)
        if a < 1.0:
            sp.putalpha(sp.getchannel("A").point(lambda v: int(v * a)))
    elif a < 1.0:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda v: int(v * a)))
    fr.paste(sp, (round(cx - sp.width / 2), round(cy - sp.height / 2)), sp)


def wrap(text, f, max_w):
    out = []
    for para in text.split("\n"):
        lines, cur = [], ""
        for w in para.split(" "):
            trial = (cur + " " + w).strip()
            if f.getlength(trial) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) == 2:  # balance two-line wraps (no orphan words)
            words = para.split(" ")
            best = min((max(f.getlength(" ".join(words[:k])), f.getlength(" ".join(words[k:]))), k)
                       for k in range(1, len(words)))
            lines = [" ".join(words[:best[1]]), " ".join(words[best[1]:])]
        out += lines
    return out


@functools.lru_cache(None)
def tsprite(text, wt, size, color, max_w=None, spacing=0, gap=1.2):
    f = font(wt, size)
    lines = wrap(text, f, max_w) if max_w else text.split("\n")
    lh = int(size * gap)
    if spacing:
        wid = int(sum(f.getlength(c) + spacing for c in lines[0]) - spacing)
    else:
        wid = int(max(f.getlength(l) for l in lines))
    pad = 8
    m = Image.new("L", (wid + 2 * pad, lh * len(lines) + 2 * pad), 0)
    d = ImageDraw.Draw(m)
    for i, l in enumerate(lines):
        y = pad + i * lh
        if spacing:
            x = pad
            for c in l:
                d.text((x, y), c, font=f, fill=255, anchor="la")
                x += f.getlength(c) + spacing
        else:
            d.text((pad + wid / 2, y), l, font=f, fill=255, anchor="ma")
    return layer(m, color)


def fit_sprite(text, wt, max_size, min_size, color, max_w):
    size = max_size
    while size > min_size and font(wt, size).getlength(text) > max_w:
        size -= 4
    return tsprite(text, wt, size, color, max_w=max_w)


# ---------------------------------------------------------------- backgrounds
@functools.lru_cache(None)
def bg_main():
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(-1, 1, W)[None, :]
    top = np.array([30, 17, 52], float)
    bot = np.array(BG, float)
    base = top[None, None, :] * (1 - y[..., None]) + bot[None, None, :] * y[..., None]
    base = np.broadcast_to(base, (H, W, 3)).copy()
    r = np.sqrt(x ** 2 + ((y - 0.12) * 1.6) ** 2)
    glow = np.clip(1 - r / 1.0, 0, 1) ** 2 * 0.30
    base += glow[..., None] * (np.array(PURPLE, float) - base)
    return Image.fromarray(base.clip(0, 255).astype("uint8"), "RGB")


@functools.lru_cache(None)
def bg_end():
    y = np.linspace(0, 1, H)[:, None, None]
    base = np.array([58, 10, 128], float) * (1 - y) + np.array([118, 48, 224], float) * y
    base = np.broadcast_to(base, (H, W, 3)).copy()
    x = np.linspace(-1, 1, W)[None, :]
    yy = np.linspace(0, 1, H)[:, None]
    r = np.sqrt(x ** 2 + ((yy - 0.38) * 1.5) ** 2)
    glow = np.clip(1 - r / 0.9, 0, 1) ** 2 * 0.22
    base += glow[..., None] * (np.array(T3, float) - base)
    return Image.fromarray(base.clip(0, 255).astype("uint8"), "RGB")


# Footage tint profiles: (y stops, opacity stops). "brand" is the default heavy purple tint; "natural" keeps the
# middle of the frame almost untinted (real colours, for 'looks like real footage' Reels) with scrims top and bottom for text.
TINT_PROFILES = {
    "brand": ((0, 350, 800, 1300, 1920), (0.80, 0.68, 0.60, 0.68, 0.82)),
    "natural": ((0, 250, 450, 800, 1250, 1650, 1920), (0.78, 0.62, 0.36, 0.08, 0.08, 0.42, 0.80)),
}


@functools.lru_cache(None)
def tint_overlay(profile="brand"):
    ys = np.arange(H)
    stops = TINT_PROFILES.get(profile, TINT_PROFILES["brand"])
    a = np.interp(ys, stops[0], stops[1])
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = TINT_COL
    arr[..., 3] = (a * 255).astype(np.uint8)[:, None]
    return Image.fromarray(arr, "RGBA")


# ---------------------------------------------------------------- badges
BIG = 640


@functools.lru_cache(None)
def badge_big(circle, glyph, gcol, ring=False):
    D = BIG
    circ = Image.new("L", (D, D), 0)
    ImageDraw.Draw(circ).ellipse([0, 0, D - 1, D - 1], fill=255)
    if ring:
        inner = Image.new("L", (D, D), 0)
        ImageDraw.Draw(inner).ellipse([int(0.07 * D)] * 2 + [int(0.93 * D) - 1] * 2, fill=255)
        base = comp(layer(inner, (38, 26, 64)), layer(ImageChops.subtract(circ, inner), circle))
    else:
        base = layer(circ, circle)
    if not glyph:
        return base
    m = Image.new("L", (D, D), 0)
    if glyph == "tick":
        d = ImageDraw.Draw(m)
        pts = [(0.27 * D, 0.52 * D), (0.43 * D, 0.67 * D), (0.74 * D, 0.34 * D)]
        w = int(0.115 * D)
        d.line(pts, fill=255, width=w, joint="curve")
        for p in (pts[0], pts[2]):
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=255)
    else:
        ImageDraw.Draw(m).text((D / 2, D * 0.54), glyph, font=font("Bold", int(D * 0.60)), fill=255, anchor="mm")
    return comp(base, layer(m, gcol))


def badge_spec(kind, filled):
    """kind: tick | num:N | alert | q | none  ->  (circle, glyph, glyph colour, ring)"""
    if kind in (None, "none"):
        return None
    if kind == "q":
        return (WHITE, "tick", PURPLE, False) if filled else (T3, "", None, True)
    if kind == "tick":
        glyph, col = "tick", PURPLE
    elif kind == "alert":
        glyph, col = "!", AMBER
    elif kind.startswith("num:"):
        glyph, col = kind.split(":", 1)[1], PURPLE
    else:
        raise ValueError(f"unknown badge {kind}")
    return (WHITE, glyph, PURPLE, False) if filled else (col if kind == "alert" else PURPLE, glyph, WHITE, False)


def badge_img(spec, d):
    c, g, gc, ring = spec
    return badge_big(c, g, gc, ring).resize((d, d), Image.LANCZOS)


@functools.lru_cache(None)
def glow_circle(color):
    D = BIG
    m = Image.new("L", (D + 240, D + 240), 0)
    ImageDraw.Draw(m).ellipse([120, 120, 120 + D, 120 + D], fill=255)
    return layer(m.filter(ImageFilter.GaussianBlur(46)), color, 120)


# ---------------------------------------------------------------- card rows
RX, RW, RR = 65, 950, 28
ROW_Y0, ROW_GAP = 520, 16


def card_layout(text, has_badge):
    if text.strip() == "?":
        return ["?"], 54, 104
    avail = RW - (110 if has_badge else 44) - 28
    if font("Medium", 38).getlength(text) <= avail:
        return [text], 38, 104
    for size in (34, 31, 28):
        f = font("Medium", size)
        lines = wrap(text, f, avail)
        if len(lines) <= 2 and all(f.getlength(l) <= avail for l in lines):
            return lines, size, 150
    return wrap(text, font("Medium", 28), avail)[:2], 28, 150


@functools.lru_cache(None)
def row_sprite(style, lines, size, h, has_badge):
    S = 2
    big = Image.new("L", (RW * S, h * S), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, RW * S - 1, h * S - 1], radius=RR * S, fill=255)
    shape = big.resize((RW, h), Image.LANCZOS)
    if style == "ghost":
        return layer(shape, (255, 255, 255), 16)
    text = Image.new("L", (RW, h), 0)
    td = ImageDraw.Draw(text)
    f = font("Bold" if style == "dashed" and lines == ("?",) else "Medium", size)
    lh = int(size * 1.2)
    x0 = 112 if has_badge else 44
    y0 = h / 2 - (len(lines) - 1) * lh / 2
    for i, l in enumerate(lines):
        td.text((x0, y0 + i * lh + 1), l, font=f, fill=255, anchor="lm")
    if style in ("light", "plain"):
        return comp(layer(shape, T1), layer(text, DEEP))
    if style == "purple":
        return comp(layer(shape, PURPLE), layer(text, WHITE))
    if style == "dashed":
        fill = layer(shape, (38, 26, 64))
        lw, dash, gap, r = 4 * S, 26 * S, 14 * S, RR * S
        m = Image.new("L", (RW * S, h * S), 0)
        d = ImageDraw.Draw(m)
        x = r
        while x < RW * S - r:
            x2 = min(x + dash, RW * S - r)
            d.rectangle([x, 0, x2, lw - 1], fill=255)
            d.rectangle([x, h * S - lw, x2, h * S - 1], fill=255)
            x += dash + gap
        y = r
        while y < h * S - r:
            y2 = min(y + dash, h * S - r)
            d.rectangle([0, y, lw - 1, y2], fill=255)
            d.rectangle([RW * S - lw, y, RW * S - 1, y2], fill=255)
            y += dash + gap
        d.arc([0, 0, 2 * r, 2 * r], 180, 270, fill=255, width=lw)
        d.arc([RW * S - 2 * r, 0, RW * S, 2 * r], 270, 360, fill=255, width=lw)
        d.arc([0, h * S - 2 * r, 2 * r, h * S], 90, 180, fill=255, width=lw)
        d.arc([RW * S - 2 * r, h * S - 2 * r, RW * S, h * S], 0, 90, fill=255, width=lw)
        return comp(fill, layer(m.resize((RW, h), Image.LANCZOS), T3), layer(text, T3))
    raise ValueError(style)


@functools.lru_cache(None)
def glow_row(h):
    m = Image.new("L", (RW + 160, h + 160), 0)
    ImageDraw.Draw(m).rounded_rectangle([80, 80, 80 + RW, 80 + h], radius=RR + 6, fill=255)
    return layer(m.filter(ImageFilter.GaussianBlur(26)), PURPLE, 200)


# ---------------------------------------------------------------- time resolution + alignment
TIME_KEYS = {"at", "until", "t", "fill", "badge_at", "note_at", "line1_at", "line2_at", "ghost_at", "sub_at", "cta_at"}


def tx(v, P):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.fullmatch(r"\s*(p(\d+)(?:\.(start|end))?|end|vo_end)\s*(?:([+-])\s*([\d.]+))?\s*", str(v))
    if not m:
        raise ValueError(f"bad time expression {v!r}")
    base, idx, which, sign, off = m.groups()
    if base == "end":
        t = P["end"]
    elif base == "vo_end":
        t = P["vo_end"]
    else:
        t = P["ph"][int(idx)][1 if which == "end" else 0]
    if sign:
        t += float(off) if sign == "+" else -float(off)
    return t


def rtimes(o, P):
    if isinstance(o, dict):
        return {k: (tx(v, P) if k in TIME_KEYS else rtimes(v, P)) for k, v in o.items()}
    if isinstance(o, list):
        return [rtimes(x, P) for x in o]
    return o


def probe_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def probe_clip(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", path], capture_output=True, text=True)
    j = json.loads(r.stdout)
    return {"w": j["streams"][0]["width"], "h": j["streams"][0]["height"], "dur": float(j["format"]["duration"])}


def detect_silences(path, noise=-38, d=0.12):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                          f"silencedetect=noise={noise}dB:d={d}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    S, cur = [], None
    for line in err.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            cur = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end: ([\d.]+) \| silence_duration", line)
        if m and cur is not None:
            S.append((cur, float(m.group(1))))
            cur = None
    return S, cur


def speech_segments(path):
    D = probe_dur(path)
    S, trail = detect_silences(path)
    if trail is not None:
        S.append((trail, D))
    segs, pos = [], 0.0
    for a, b in S:
        if a - pos > 0.08:
            segs.append((pos, a))
        pos = b
    if D - pos > 0.08:
        segs.append((pos, D))
    return segs, D


def align_phrases(path, phrases):
    """Return per-phrase (start,end) in source seconds by snapping phrase boundaries to the measured pauses."""
    segs, D = speech_segments(path)
    P, S = len(phrases), len(segs)
    w = [max(1, len(re.sub(r"\W", "", p))) for p in phrases]
    tot = float(sum(w))
    E = [sum(w[:k + 1]) / tot for k in range(P - 1)]
    dur = [b - a for a, b in segs]
    sp = sum(dur)
    if P == 1:
        return [(segs[0][0], segs[-1][1])], segs, D
    if S >= P:
        F = [sum(dur[:j + 1]) / sp for j in range(S - 1)]
        n, m, INF = S - 1, P - 1, 1e18
        cost = [[INF] * n for _ in range(m)]
        back_ = [[-1] * n for _ in range(m)]
        for j in range(n):
            cost[0][j] = (F[j] - E[0]) ** 2
        for k in range(1, m):
            best, bj = INF, -1
            for j in range(n):
                if j >= 1 and cost[k - 1][j - 1] < best:
                    best, bj = cost[k - 1][j - 1], j - 1
                if bj >= 0:
                    cost[k][j] = best + (F[j] - E[k]) ** 2
                    back_[k][j] = bj
        j = min(range(n), key=lambda x: cost[m - 1][x])
        js = [j]
        for k in range(m - 1, 0, -1):
            j = back_[k][j]
            js.append(j)
        js.reverse()
        bounds = [-1] + js + [S - 1]
        out = [(segs[bounds[i] + 1][0], segs[bounds[i + 1]][1]) for i in range(P)]
        return out, segs, D

    def s2a(x):  # speech-time -> absolute time
        acc = 0.0
        for a, b in segs:
            if x <= acc + (b - a):
                return a + (x - acc)
            acc += b - a
        return segs[-1][1]
    cuts = [0.0] + [e * sp for e in E] + [sp]
    return [(s2a(cuts[i]), s2a(cuts[i + 1])) for i in range(P)], segs, D


def build_timeline(spec):
    lead = float(spec.get("lead", 0.15))
    tail = float(spec.get("tail", 1.0))
    vo = spec.get("vo")
    if not vo:  # silent fallback: estimate a natural reading pace (about 13.5 letters a second, as measured on real voiceovers)
        ph, t = [], lead
        for i, p in enumerate(spec.get("phrases", [])):
            d = max(0.8, len(re.sub(r"\W", "", p)) / 13.5)
            ph.append((t, t + d))
            t += d + 0.38
            for ins in spec.get("silences", []):
                if int(ins["after"]) == i:
                    t += float(ins["dur"])
        vo_end = ph[-1][1] if ph else lead
        total = float(spec["duration"]) if spec.get("duration") else math.ceil((vo_end + tail) * FPS) / FPS
        return {"ph": ph, "vo_end": vo_end, "end": total, "cuts": [], "lead": lead}
    ph_src, segs, D = align_phrases(vo, spec["phrases"])
    cuts = []
    for ins in spec.get("silences", []):
        k = int(ins["after"])
        e = ph_src[k][1]
        nxt = ph_src[k + 1][0] if k + 1 < len(ph_src) else D
        cuts.append((e + min(0.25, 0.5 * max(0.0, nxt - e)), float(ins["dur"])))
    cuts.sort()

    def v(s):
        return s + lead + sum(d for c, d in cuts if c <= s)
    ph = [(v(a), v(b)) for a, b in ph_src]
    vo_end = v(segs[-1][1])
    total = math.ceil((vo_end + tail) * FPS) / FPS
    if spec.get("duration"):
        total = float(spec["duration"])
    return {"ph": ph, "vo_end": vo_end, "end": total, "cuts": cuts, "lead": lead, "vo_dur": D}


def build_audio(vo, cuts, lead, total, out):
    D = probe_dur(vo)
    pts = [0.0] + [c for c, _ in cuts] + [D]
    f, labels = [], []
    f.append(f"anullsrc=r=44100:cl=mono,atrim=0:{lead:.3f},asetpts=PTS-STARTPTS[l0]")
    labels.append("[l0]")
    for i in range(len(pts) - 1):
        f.append(f"[0:a]atrim={pts[i]:.4f}:{pts[i + 1]:.4f},asetpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
        if i < len(cuts):
            f.append(f"anullsrc=r=44100:cl=mono,atrim=0:{cuts[i][1]:.3f},asetpts=PTS-STARTPTS[g{i}]")
            labels.append(f"[g{i}]")
    f.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000,"
             f"apad=whole_dur={total:.3f},atrim=0:{total:.3f},aformat=sample_fmts=fltp:channel_layouts=stereo[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vo, "-filter_complex", ";".join(f), "-map", "[out]",
                    "-c:a", "aac", "-b:a", "192k", out], check=True)


# ---------------------------------------------------------------- spec resolution
def chunk_caption(text, t0, t1, max_chars=56):
    """Split a long phrase into on-screen caption chunks of at most ~max_chars (two lines), timed by character share."""
    if len(text) <= max_chars:
        return [(t0, t1, text)]
    mid = len(text) / 2
    best, cut = None, None
    for m in re.finditer(r"\s", text):
        k = m.start()
        left = text[:k].rstrip()
        bonus = 22 if left.endswith((".", "?", "!")) else (9 if left.endswith((",", ":", ";")) else 0)
        pen = abs(k - mid) - bonus
        if best is None or pen < best:
            best, cut = pen, k
    a, b = text[:cut].strip(), text[cut:].strip()
    tm = t0 + (t1 - t0) * len(a) / (len(a) + len(b))
    return chunk_caption(a, t0, tm, max_chars) + chunk_caption(b, tm, t1, max_chars)


def resolve(spec, base_dir):
    P = build_timeline(spec)
    R = {"W": W, "H": H, "timeline": {k: P[k] for k in ("ph", "vo_end", "end", "lead")}, "warnings": []}
    R["total"] = P["end"]
    beats = rtimes(spec["beats"], P)
    # lay out card rows
    for bi, b in enumerate(beats):
        if b["kind"] != "cards":
            continue
        y = b.get("y0", ROW_Y0)
        for c in b.get("cards", []):
            c.setdefault("style", "light")
            c.setdefault("badge", "tick" if c["style"] != "plain" else "none")
            if c["style"] == "plain":
                c["badge"] = "none"
            hb = c["badge"] != "none"
            c["lines"], c["size"], c["h"] = card_layout(c["text"], hb)
            if c.get("fill") is not None:
                c["flines"], c["fsize"], fh = card_layout(c.get("text_final", c["text"]), hb)
                c["h"] = max(c["h"], fh)
            c["y"] = y
            y += c["h"] + ROW_GAP
        if y - ROW_GAP > 1240:
            R["warnings"].append(f"beat {bi}: cards run to y={y - ROW_GAP} (over 1240) - shorten text or remove a card")
    # fly_to targets
    for b in beats:
        if b["kind"] == "hook" and b.get("fly_to"):
            f = b["fly_to"]
            tgt = beats[f["beat"]]["cards"][f["card"]]
            f["x"], f["y"] = RX + 58, tgt["y"] + tgt["h"] / 2
            tgt["badge_at"] = f["at"] + f.get("dur", 1.0)
    R["beats"] = beats
    # captions
    end_at = min([b["at"] for b in beats if b["kind"] == "end"] or [1e9])
    skip = set(spec.get("caption_skip", []))
    caps = []
    if spec.get("captions", "auto") == "auto":
        for i, (a, b) in enumerate(P["ph"]):
            if i in skip or a >= end_at - 0.05:
                continue
            caps += chunk_caption(spec["phrases"][i], a, min(b + 0.1, end_at))
    else:
        caps = [tuple(c) for c in rtimes([{"t": c[0]} for c in spec["captions"]], P) and
                [(tx(c[0], P), tx(c[1], P), c[2]) for c in spec["captions"]]]
    R["captions"] = caps
    # footage
    segs, prevB = [], 0.0
    items = spec.get("footage", [])
    cdir = os.path.join(base_dir, spec.get("clips_dir", "clips"))
    for i, it in enumerate(items):
        B = tx(it["until"], P)
        vt0 = 0.0 if i == 0 else prevB - XFADE / 2
        if i < len(items) - 1:
            vt1 = B + XFADE / 2
        else:  # last clip: only needs to run until the end card has fully covered it (or the end of the video)
            ends = [b["at"] for b in beats if b["kind"] == "end"]
            vt1 = (min(ends) + 0.6) if ends else P["end"] + 0.1
            vt1 = max(vt1, B + 0.1)
        info = probe_clip(os.path.join(cdir, it["clip"]))
        src0 = float(it.get("src0", 0.0))
        need = src0 + (vt1 - vt0)
        if need > info["dur"] - 0.05:
            new = max(0.0, info["dur"] - 0.05 - (vt1 - vt0))
            R["warnings"].append(f"footage {it['clip']}: needs {need:.1f}s of a {info['dur']:.1f}s clip; src0 {src0}->{new:.2f}"
                                 + ("" if new > 0 else " (STILL TOO SHORT: last frame will freeze)"))
            src0 = new
        segs.append(dict(path=os.path.join(cdir, it["clip"]), w=info["w"], h=info["h"], src0=src0, vt0=vt0, vt1=vt1,
                         fx=it.get("fx", [0.5, 0.5]), fy=it.get("fy", 0.5), z=it.get("z", [1.0, 1.05])))
        prevB = B
    R["segs"] = segs
    R["tint_boost"] = rtimes(spec.get("tint_boost", []), P)
    R["tint"] = spec.get("tint", "brand")   # "brand" (default, heavy purple) or "natural" (real colours)
    return R, P


# ---------------------------------------------------------------- footage layer
class Dec:
    def __init__(self, path, src_t, w, h, k):
        self.w, self.h, self.k = w, h, k
        self.fs = w * h * 3
        self.p = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-ss", f"{src_t:.4f}", "-i", path, "-vf", "fps=30",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, bufsize=self.fs * 2)
        self.last = None

    def read(self):
        buf = self.p.stdout.read(self.fs)
        if len(buf) < self.fs:
            buf = self.last
        self.last = buf
        self.k += 1
        return buf

    def close(self):
        try:
            self.p.kill()
            self.p.wait()
        except Exception:
            pass


class Footage:
    def __init__(self, R):
        self.R, self.segs, self.decs = R, R["segs"], {}

    def _seg_frame(self, i, vt):
        sg = self.segs[i]
        k = max(0, round((vt - sg["vt0"]) * FPS))
        d = self.decs.get(i)
        if d is None or d.k != k:
            if d is not None:
                d.close()
            d = Dec(sg["path"], sg["src0"] + k / FPS, sg["w"], sg["h"], k)
            self.decs[i] = d
        buf = d.read()
        img = Image.frombuffer("RGB", (sg["w"], sg["h"]), buf, "raw", "RGB", 0, 1)
        p = clamp((vt - sg["vt0"]) / max(1e-6, sg["vt1"] - sg["vt0"]))
        z = sg["z"][0] + (sg["z"][1] - sg["z"][0]) * p
        fx = sg["fx"][0] + (sg["fx"][1] - sg["fx"][0]) * p
        bh = min(sg["h"], sg["w"] * 16 / 9) / z
        bw = bh * 9 / 16
        cx = clamp(fx * sg["w"], bw / 2, sg["w"] - bw / 2)
        cy = clamp(sg["fy"] * sg["h"], bh / 2, sg["h"] - bh / 2)
        return img.resize((W, H), Image.BICUBIC, box=(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))

    def frame(self, t):
        if not self.segs:
            return bg_main().copy()
        live = [i for i, s in enumerate(self.segs) if s["vt0"] - 1e-6 <= t < s["vt1"] + 1e-6]
        if not live:
            live = [len(self.segs) - 1]
        live = live[-2:]
        if len(live) == 2:
            a = eio(prog(t, self.segs[live[1]]["vt0"], XFADE))
            fr = Image.blend(self._seg_frame(live[0], t), self._seg_frame(live[1], t), a)
        else:
            fr = self._seg_frame(live[0], t)
        for i in list(self.decs):
            if i not in live:
                self.decs[i].close()
                del self.decs[i]
        _tp = self.R.get("tint", "brand")
        fr.paste(tint_overlay(_tp), (0, 0), tint_overlay(_tp))
        ex = 0.0
        for tb in self.R.get("tint_boost", []):
            ex = max(ex, tb.get("amount", 0.2) * min(prog(t, tb["at"], 0.3), 1 - prog(t, tb["until"] - 0.3, 0.3))
                     if tb["at"] <= t < tb["until"] else 0.0)
        if ex > 0.001:
            fr = Image.blend(fr, Image.new("RGB", (W, H), TINT_COL), ex)
        return fr

    def close(self):
        for d in self.decs.values():
            d.close()
        self.decs = {}


# ---------------------------------------------------------------- beat drawing
def headline_draw(fr, t, hl, env=1.0):
    t0, t1 = hl["at"], hl["until"]
    if t < t0 or t > t1 + 0.01:
        return
    a_in = eo3(prog(t, t0, 0.35))
    a_out = 1 - prog(t, t1 - 0.2, 0.2) if not hl.get("hold") else 1.0
    col = tuple(hl.get("color", WHITE)) if isinstance(hl.get("color"), list) else (T3 if hl.get("color") == "accent" else WHITE)
    sp = tsprite(hl["text"], "Bold", hl.get("size", 66), col, max_w=940, gap=1.18)
    paste_c(fr, sp, W / 2, 372 + (1 - a_in) * 26, a=min(a_in, a_out) * env)


def dim_level(b, i, t):
    keys = b.get("dim_keys")
    if not keys:
        return 1.0
    exc = i in b.get("dim_except", [])
    pts = [(k["t"], (k.get("except", 1.0) if exc else k.get("level", 1.0))) for k in keys]
    if t <= pts[0][0]:
        return 1.0
    if t >= pts[-1][0]:
        return pts[-1][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return v0 + (v1 - v0) * (t - t0) / max(1e-6, t1 - t0)
    return 1.0


@functools.lru_cache(None)
def note_pill(text, size=28):
    sp = tsprite(text, "Medium", size, WHITE, max_w=900)
    pw, ph = sp.width + 40, sp.height + 18
    S = 2
    m = Image.new("L", (pw * S, ph * S), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, pw * S - 1, ph * S - 1], radius=ph * S // 2, fill=255)
    base = layer(m.resize((pw, ph), Image.LANCZOS), (12, 7, 22), 205)
    base.alpha_composite(sp, ((pw - sp.width) // 2, (ph - sp.height) // 2))
    return base


def draw_cards(fr, t, b, env):
    for hl in b.get("headlines", []):
        headline_draw(fr, t, hl, env)
    tg = b.get("tag")
    if tg and tg["at"] <= t <= tg["until"] + 0.01:
        a = eo3(prog(t, tg["at"], 0.4)) * (1 - prog(t, tg["until"] - 0.2, 0.2))
        paste_c(fr, tsprite(tg["text"], "Bold", 28, T3, spacing=7), W / 2, 268 + (1 - a) * 16, a=a * env)
    cards = b.get("cards", [])
    if b.get("ghost_at") is not None and t >= b["ghost_at"]:
        gk = prog(t, b["ghost_at"], 0.5)
        for i, c in enumerate(cards):
            gd = 0.2 if dim_level(b, i, t) < 0.2 else 1.0
            paste_c(fr, row_sprite("ghost", ("",), 38, c["h"], False), RX + RW / 2, c["y"] + c["h"] / 2, a=gk * gd * env)
    for i, c in enumerate(cards):
        if t < c["t"]:
            continue
        k = eo3(prog(t, c["t"], 0.45))
        cy = c["y"] + c["h"] / 2 + (1 - k) * 34
        dim = dim_level(b, i, t) * env
        fk = prog(t, c["fill"], 0.4) if c.get("fill") is not None else 0.0
        hb = c["badge"] != "none"
        # pulse glow on a focus card
        for pu in b.get("pulses", []):
            if pu["card"] == i and pu["at"] <= t < pu["until"] and fk == 0:
                pk = 0.5 - 0.5 * math.cos((t - pu["at"]) * 2 * math.pi * 1.1)
                amp = prog(t, pu["at"], 0.4) * (1 - prog(t, pu["until"] - 0.4, 0.4))
                paste_c(fr, glow_row(c["h"]), RX + RW / 2, cy, a=(0.25 + 0.5 * pk) * amp * dim, s=1.0 + 0.015 * pk)
        ps = 1.0
        for po in b.get("pops", []):
            if po["card"] == i:
                ps += 0.03 * math.sin(math.pi * prog(t, po["at"], 0.35))
        if fk < 1:
            paste_c(fr, row_sprite(c["style"], tuple(c["lines"]), c["size"], c["h"], hb), RX + RW / 2, cy,
                    a=k * dim * (1 - fk), s=ps)
        if fk > 0:
            fl = tuple(c.get("flines", c["lines"]))
            s = ps * (1.0 + 0.035 * math.sin(math.pi * fk) if c.get("fill_pop", True) else 1.0)
            paste_c(fr, row_sprite("purple", fl, c.get("fsize", c["size"]), c["h"], hb), RX + RW / 2, cy,
                    a=k * dim * fk, s=s)
        if hb:
            bt = c.get("badge_at", c["t"] + 0.12)
            if t >= bt:
                fly = c.get("badge_at") is not None and any(
                    bb["kind"] == "hook" and bb.get("fly_to") for bb in [b])  # not used
                pop = clamp(back(prog(t, bt, 0.35)), 0, 1.3) if not c.get("no_pop") else 1.0
                bx = RX + 58 + (RX + RW / 2 - (RX + 58)) * 0
                bs = ps
                bxx = RX + RW / 2 + ((RX + 58) - (RX + RW / 2)) * ps
                if fk < 1:
                    paste_c(fr, badge_img(badge_spec(c["badge"], False), 64), bxx, cy, a=dim * (1 - fk), s=pop * bs)
                if fk > 0:
                    paste_c(fr, badge_img(badge_spec(c["badge"], True), 64), bxx, cy, a=dim * fk, s=pop * bs)
    nt = b.get("note")
    if nt and nt["at"] <= t <= nt["until"] + 0.4:
        a = eo3(prog(t, nt["at"], 0.4)) * (1 - prog(t, nt["until"], 0.3))
        dimn = dim_level(b, -1, t)
        if nt.get("pill"):   # dark rounded pill + white text: stays readable over real footage
            paste_c(fr, note_pill(nt["text"]), W / 2, nt.get("y", 1262), a=a * dimn * env)
        else:
            paste_c(fr, tsprite(nt["text"], "Medium", 30, T3, max_w=900), W / 2, 1258, a=a * dimn * env)


def draw_hook(fr, t, b, env):
    t0, t1 = b["at"], b["until"]
    icon = b.get("icon", "tick")
    fly = b.get("fly_to")
    specs = {"tick": (GREEN, "tick", WHITE, False), "alert": (AMBER, "!", WHITE, False),
             "question": (PURPLE, "?", WHITE, False), "none": None}
    sp = specs.get(icon)
    ly = 0
    if sp:
        cx0, cy0, D0 = W / 2, 740, 420
        pop = back(prog(t, t0 + 0.05, 0.5), 1.6)
        p = 0.0
        fade = 1.0
        if fly and t >= fly["at"]:
            p = eio(prog(t, fly["at"], fly.get("dur", 1.0)))
            cx, cy = cx0 + (fly["x"] - cx0) * p, cy0 + (fly["y"] - cy0) * p
            d = D0 * ((64 / D0) ** p)
        else:
            cx, cy, d = cx0, cy0, D0 * pop
            if not fly:
                fade = 1 - prog(t, t1 - 0.25, 0.25)
        d = max(2, round(d))
        if (not fly or t < fly["at"] + 0.5) and sp[0] is not None:
            g = glow_circle(sp[0])
            paste_c(fr, g, cx, cy, a=0.8 * (1 - p) * min(1.0, pop) * fade * env, s=d / BIG)
        base = badge_big(*sp).resize((d, d), Image.LANCZOS)
        if (not fly) or t <= fly["at"] + fly.get("dur", 1.0) + 0.05:
            paste_c(fr, base, cx, cy, a=fade * env)
            if fly and t >= fly["at"]:
                paste_c(fr, badge_img(badge_spec("tick", False), d), cx, cy,
                        a=eio(prog(t, fly["at"] + 0.5 * fly.get("dur", 1.0), 0.4 * fly.get("dur", 1.0))) * env)
        ly = 0
    else:
        ly = -170
    # lines
    out = 1 - prog(t, (fly["at"] if fly else t1 - 0.25), 0.3)
    l1, l2 = b.get("line1"), b.get("line2")
    if l1:
        at1 = b.get("line1_at", t0 + 0.35)
        a1 = eo3(prog(t, at1, 0.35)) * out
        paste_c(fr, tsprite(l1, "Bold", 82, WHITE, max_w=940), W / 2, 1042 + ly + (1 - eo3(prog(t, at1, 0.35))) * 24, a=a1 * env)
    if l2:
        at2 = b.get("line2_at", t0 + 1.0)
        a2 = eo3(prog(t, at2, 0.35)) * out
        paste_c(fr, tsprite(l2, "Bold", 96, T3, max_w=940), W / 2, 1160 + ly + (1 - eo3(prog(t, at2, 0.35))) * 24, a=a2 * env)


def draw_stat(fr, t, b, env):
    t0 = b["at"]
    if b.get("label"):
        a = eo3(prog(t, t0 + 0.1, 0.4))
        paste_c(fr, tsprite(b["label"], "Bold", 28, T3, spacing=7), W / 2, 300 + (1 - a) * 16, a=a * env)
    big = fit_sprite(b["big"], "Bold", 170, 60, WHITE, 940)
    bp = back(prog(t, t0 + 0.15, 0.55), 1.3)
    paste_c(fr, big, W / 2, 700, a=eo3(prog(t, t0 + 0.15, 0.3)) * env, s=0.85 + 0.15 * clamp(bp, 0, 1.2))
    if b.get("sub"):
        sat = b.get("sub_at", t0 + 0.7)
        a = eo3(prog(t, sat, 0.45))
        sp = tsprite(b["sub"], "Medium", 54, T2, max_w=880, gap=1.25)
        paste_c(fr, sp, W / 2, 700 + big.height / 2 + 60 + sp.height / 2 + (1 - a) * 20, a=a * env)
    for hl in b.get("headlines", []):
        headline_draw(fr, t, hl, env)


def ring_sprite(frac):
    D, S = 760, 2
    lw = 16 * S
    m = Image.new("L", (D * S, D * S), 0)
    ImageDraw.Draw(m).arc([lw // 2, lw // 2, D * S - lw // 2, D * S - lw // 2], -90, -90 + 360 * frac, fill=255, width=lw)
    tr = Image.new("L", (D * S, D * S), 0)
    ImageDraw.Draw(tr).ellipse([lw // 2, lw // 2, D * S - lw // 2, D * S - lw // 2], outline=255, width=lw)
    return comp(layer(tr.resize((D, D), Image.LANCZOS), WHITE, 28), layer(m.resize((D, D), Image.LANCZOS), T3))


def draw_countdown(fr, t, b, env):
    t0, t1 = b["at"], b["until"]
    n0 = int(b.get("count", 3))
    step = (t1 - t0) / n0
    u = t - t0
    sec = min(n0 - 1, int(u / step))
    local = (u - sec * step) / step
    a = min(eo3(prog(t, t0, 0.25)), 1 - prog(t, t1 - 0.25, 0.25)) * env
    cx, cy = W / 2, 860
    paste_c(fr, ring_sprite(1 - local), cx, cy, a=a)
    sc = 1.0 + 0.30 * (1 - eo3(prog(local * step, 0, 0.30)))
    paste_c(fr, tsprite(str(n0 - sec), "Bold", 380, WHITE), cx, cy + 6, a=a * (1 - 0.25 * prog(local, 0.8, 0.2)), s=sc)


def cta_pill(label):
    f = font("Bold", 40)
    pw, ph = int(f.getlength(label)) + 100, 118
    S = 2
    m = Image.new("L", (pw * S, ph * S), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, pw * S - 1, ph * S - 1], radius=59 * S, fill=255)
    tm = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(tm).text((pw / 2, ph / 2 + 2), label, font=f, fill=255, anchor="mm")
    return comp(layer(m.resize((pw, ph), Image.LANCZOS), WHITE), layer(tm, DEEP))


def end_card(t, b):
    fr = bg_end().copy()
    a0 = b["at"]
    k0 = eo3(prog(t, a0 + 0.1, 0.4))
    paste_c(fr, tsprite(b.get("wordmark", "AML SMART GUARD"), "Bold", 34, WHITE, spacing=9), W / 2, 500 + (1 - k0) * 16, a=k0)
    k1 = prog(t, a0 + 0.25, 0.5)
    title = tsprite(b["title"], "Bold", 100, WHITE, max_w=900, gap=1.16)
    paste_c(fr, title, W / 2, 760, a=eo3(k1), s=0.92 + 0.08 * back(k1, 1.2))
    if b.get("cta"):
        k2 = prog(t, b.get("cta_at", a0 + 2.3), 0.45)
        paste_c(fr, cta_pill(b["cta"]), W / 2, max(1060, 760 + title.height / 2 + 150), a=eo3(k2), s=0.9 + 0.1 * back(k2, 1.2))
    return fr


@functools.lru_cache(None)
def caption_sprite(text):
    f = font("Bold", 44)
    lines = wrap(text, f, 800)
    lh = 58
    pw, ph = int(max(f.getlength(l) for l in lines)) + 76, lh * len(lines) + 40
    S = 2
    m = Image.new("L", (pw * S, ph * S), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, pw * S - 1, ph * S - 1], radius=30 * S, fill=255)
    pill = layer(m.resize((pw, ph), Image.LANCZOS), (12, 7, 22), 205)
    tm = Image.new("L", (pw, ph), 0)
    d = ImageDraw.Draw(tm)
    for i, l in enumerate(lines):
        d.text((pw / 2, 20 + i * lh + 3), l, font=f, fill=255, anchor="ma")
    return comp(pill, layer(tm, WHITE))


def draw_frame(R, t, bgf=None):
    fr = bgf.copy() if bgf is not None else bg_main().copy()
    end_b = None
    for b in R["beats"]:
        if b["kind"] == "end":
            end_b = b
            continue
        if not (b["at"] - 0.01 <= t <= b["until"] + 0.01):
            continue
        env = 1.0
        if b["kind"] in ("hook", "stat") and b["at"] > 0.05:
            env = eo3(prog(t, b["at"], 0.3))
        if b["kind"] == "stat" and not b.get("hold"):
            env *= 1 - prog(t, b["until"] - 0.2, 0.2)
        if b["kind"] == "cards" and not b.get("hold"):
            env *= 1 - prog(t, b["until"] - 0.3, 0.3)
        {"hook": draw_hook, "cards": draw_cards, "stat": draw_stat, "countdown": draw_countdown}[b["kind"]](fr, t, b, env)
    for (t0, t1, text) in R["captions"]:
        if t0 <= t < t1:
            a = min(prog(t, t0, 0.12), 1 - prog(t, t1 - 0.1, 0.1))
            paste_c(fr, caption_sprite(text), W / 2, CAP_CY, a=a)
    if end_b is not None and t >= end_b["at"]:
        k = eo3(prog(t, end_b["at"], 0.4))
        e = end_card(t, end_b)
        fr = e if k >= 1 else Image.blend(fr, e, k)
    return fr


# ---------------------------------------------------------------- render
WORK = {}


def render_chunk(args):
    i, t0, t1, rpath, out = args
    R = json.load(open(rpath))
    R["timeline"]  # noqa
    tmp = out + ".tmp.mp4"
    n = round((t1 - t0) * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries",
           "bt709", "-color_trc", "bt709", "-r", str(FPS), "-g", "30", "-an", "-f", "mp4", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    foot = Footage(R)
    end_at = min([b["at"] for b in R["beats"] if b["kind"] == "end"] or [1e9])
    for k in range(n):
        t = t0 + k / FPS
        bgf = foot.frame(t) if (R["segs"] and t < end_at + 0.45) else None
        p.stdin.write(draw_frame(R, t, bgf).tobytes())
    foot.close()
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit(f"chunk {i} failed")
    os.rename(tmp, out)
    return out


def load_spec(path):
    spec = json.load(open(path))
    base = os.path.dirname(os.path.abspath(path))
    return spec, base


def abspath(base, p):
    return p if os.path.isabs(p) else os.path.join(base, p)


def cmd_align(spec_path):
    spec, base = load_spec(spec_path)
    if spec.get("vo"):
        spec["vo"] = abspath(base, spec["vo"])
    R, P = resolve(spec, base)
    for i, (a, b) in enumerate(P["ph"]):
        print(f"p{i:<2} {a:6.2f} - {b:6.2f}  {spec['phrases'][i]}")
    print(f"vo_end {P['vo_end']:.2f}  total {P['end']:.2f}s  cuts {P['cuts']}")
    if not 25 <= P["end"] <= 40:
        print(f"WARNING: total {P['end']:.1f}s is outside the 25-40 s target")
    for w in R["warnings"]:
        print("WARNING:", w)


def cmd_frames(spec_path, times):
    spec, base = load_spec(spec_path)
    if spec.get("vo"):
        spec["vo"] = abspath(base, spec["vo"])
    R, P = resolve(spec, base)
    wd = os.path.join(base, "work")
    os.makedirs(wd, exist_ok=True)
    for ts in times:
        t = float(ts)
        foot = Footage(R)
        end_at = min([b["at"] for b in R["beats"] if b["kind"] == "end"] or [1e9])
        bgf = foot.frame(t) if (R["segs"] and t < end_at + 0.45) else None
        draw_frame(R, t, bgf).save(os.path.join(wd, f"f_{t:06.2f}.png"))
        foot.close()
        print("saved", os.path.join(wd, f"f_{t:06.2f}.png"))
    for w in R["warnings"]:
        print("WARNING:", w)


def cmd_render(spec_path):
    spec, base = load_spec(spec_path)
    if spec.get("vo"):
        spec["vo"] = abspath(base, spec["vo"])
    R, P = resolve(spec, base)
    for w in R["warnings"]:
        print("WARNING:", w)
    wd = os.path.join(base, "work")
    if os.path.isdir(wd):
        shutil.rmtree(wd)
    os.makedirs(wd)
    rpath = os.path.join(wd, "resolved.json")
    json.dump(R, open(rpath, "w"))
    total = R["total"]
    edges = list(range(0, int(math.ceil(total)), 4)) + [total]
    jobs = []
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        b = round(b * FPS) / FPS
        jobs.append((i, a, b, rpath, os.path.join(wd, f"chunk{i:02d}.mp4")))
    with Pool(2) as pool:
        outs = pool.map(render_chunk, jobs, chunksize=1)
    lst = os.path.join(wd, "list.txt")
    open(lst, "w").write("".join(f"file '{o}'\n" for o in outs))
    silent = os.path.join(wd, "silent.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent + ".tmp.mp4"], check=True)
    os.rename(silent + ".tmp.mp4", silent)
    out = abspath(base, spec.get("out", "reel.mp4"))
    if spec.get("vo"):
        aud = os.path.join(wd, "audio.m4a")
        build_audio(spec["vo"], P["cuts"], P["lead"], total, aud)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", aud, "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", out + ".tmp.mp4"], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-c", "copy", "-movflags", "+faststart", out + ".tmp.mp4"], check=True)
    os.rename(out + ".tmp.mp4", out)
    print("rendered", out)
    cmd_qc(out)


def cmd_qc(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
                                   "-of", "json", path], capture_output=True, text=True).stdout)
    dur = float(j["format"]["duration"])
    v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
    a = [s for s in j["streams"] if s["codec_type"] == "audio"]
    print(f"video {v['width']}x{v['height']} {v['r_frame_rate']} {v['codec_name']}; audio {'yes' if a else 'NO AUDIO'}; "
          f"duration {dur:.2f}s; size {int(j['format']['size']) / 1e6:.1f} MB")
    if (v["width"], v["height"]) != (W, H):
        print("WARNING: not 1080x1920")
    if not 25 <= dur <= 40:
        print("WARNING: duration outside 25-40 s")
    if a:
        err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        I = re.findall(r"\bI:\s+(-?[\d.]+) LUFS", err)
        pk = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
        print(f"loudness {I[-1] if I else '?'} LUFS, true peak {pk[-1] if pk else '?'} dBFS (target about -16 LUFS, peak below -1)")
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "scale=108:192,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    n = len(raw) // (108 * 192)
    arr = np.frombuffer(raw, np.uint8)[:n * 108 * 192].reshape(n, -1).astype(np.int16)
    df = np.abs(np.diff(arr, axis=0)).mean(axis=1)
    idx = np.argsort(df)[-5:][::-1]
    print("largest frame-to-frame jumps (time s, size):", [(round((int(i) + 1) / FPS, 2), round(float(df[i]), 1)) for i in idx],
          "- jumps above ~12 outside intentional cuts/crossfades deserve a look")
    frozen = [round((int(i) + 1) / FPS, 2) for i in np.where(df < 0.01)[0]]
    if frozen:
        print(f"frozen frames at: {frozen[:12]}{' ...' if len(frozen) > 12 else ''} (expected only on a held end card)")
    wd = os.path.dirname(os.path.abspath(path))
    sheet = os.path.join(wd, "qc_sheet.png")
    ts = [dur * (k + 0.5) / 8 for k in range(8)]
    ims = []
    for k, t in enumerate(ts):
        tmp = os.path.join(wd, f"_qc{k}.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", tmp], check=True)
        ims.append(Image.open(tmp).convert("RGB").resize((405, 720), Image.LANCZOS))
        os.remove(tmp)
    s = Image.new("RGB", (405 * 4 + 30, 720 * 2 + 10), (60, 60, 60))
    for i, im in enumerate(ims):
        s.paste(im, ((i % 4) * 415, (i // 4) * 730))
    s.save(sheet)
    print("contact sheet:", sheet, "(times:", ", ".join(f"{t:.1f}" for t in ts) + ")")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    c = sys.argv[1]
    if c == "align":
        cmd_align(sys.argv[2])
    elif c == "frames":
        cmd_frames(sys.argv[2], sys.argv[3:])
    elif c == "render":
        cmd_render(sys.argv[2])
    elif c == "qc":
        cmd_qc(sys.argv[2])
    else:
        print(__doc__)
