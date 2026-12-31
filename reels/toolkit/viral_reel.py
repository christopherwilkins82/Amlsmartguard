#!/usr/bin/env python3
"""Lively "viral format" Reel renderer for AML Smart Guard (no voiceover).

Built 5 Dec 2026 from research into top-performing Reels: text-claim hook on screen from frame 0, a meme format
(expectation vs reality), fast cuts every 1.3-2.6 s with punch-in zooms, stacking list with pops, a white flash and
camera shake on the reveal, word-pop text with purple highlight boxes, an interactive comment prompt, and a share
prompt at the end. Synthesised music bed (118 bpm) plus sound effects, so it works sound-on without a voiceover.

Usage (run next to the spec; clips in clips/):
  python3 -I viral_reel.py frames spec.json 0.0 3.0 ...
  python3 -I viral_reel.py render spec.json
Text: wrap a word in *asterisks* to put it on a purple highlight box.
"""
import sys, os, re, json, math, subprocess, wave, shutil
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageEnhance

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reel_engine as R
import design_reel as D

W, H, FPS = R.W, R.H, R.FPS
SW, SH = D.SW, D.SH
PURPLE, DEEP, T3, WHITE = R.PURPLE, R.DEEP, R.T3, R.WHITE
INK = (20, 14, 30)
cache = D.cache
cached = D.cached


# ------------------------------------------------------------------ helpers
def word_sprite(word, size, hl, color=WHITE, wt="Bold", shadow=True):
    """A word with a soft shadow; highlighted words sit on a purple rounded box."""
    def mk():
        f = R.font(wt, size)
        tw = int(f.getlength(word)) + 2
        padx, pady = (int(size * 0.22), int(size * 0.12)) if hl else (0, 0)
        w, h = tw + 2 * padx + 40, int(size * 1.32) + 2 * pady + 40
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if hl:
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([20, 20 + int(size * 0.10), w - 20, h - 20 - int(size * 0.02)], radius=int(size * 0.22),
                                fill=PURPLE + (255,))
        elif shadow and sum(color) > 400:
            m = Image.new("L", (w, h), 0)
            ImageDraw.Draw(m).text((20, 20 + pady), word, font=f, fill=200)
            m = m.filter(ImageFilter.GaussianBlur(size * 0.10))
            sh = Image.new("RGBA", (w, h), (10, 4, 22, 0))
            sh.putalpha(m)
            im = Image.alpha_composite(im, sh)
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).text((20 + padx, 20 + pady), word, font=f, fill=255)
        tx = Image.new("RGBA", (w, h), tuple(color) + (0,))
        tx.putalpha(m)
        return Image.alpha_composite(im, tx)
    return cached(("ws", word, size, hl, tuple(color), wt, shadow), mk)


def rich_layout(text, size, max_w, gap=1.28):
    """Split '*word*' markup into words, wrap to max_w; returns [(word, hl, x, line)], line widths, n lines."""
    def mk():
        f = R.font("Bold", size)
        toks = []
        for tok in text.split():
            hl = tok.startswith("*") or tok.endswith("*") or tok.strip("*.,?!").startswith("*")
            toks.append((tok.replace("*", ""), "*" in tok))
        # a highlight that spans several words: *sell houses* -> both words highlighted
        out, on = [], False
        for raw in text.split():
            st, en = raw.startswith("*"), raw.rstrip(".,?!").endswith("*")
            hl = on or st
            out.append((raw.replace("*", ""), hl))
            if st and not en:
                on = True
            if en:
                on = False
        sp = f.getlength(" ") * 1.05
        lines, cur, cw = [], [], 0
        for w, hl in out:
            ww = f.getlength(w) + (size * 0.44 if hl else 0)
            gap = 0 if (cur and hl and cur[-1][1]) else sp      # touching boxes read as one highlight
            if cur and cw + gap + ww > max_w:
                lines.append((cur, cw))
                cur, cw = [], 0
                gap = sp
            cur.append((w, hl, cw + (gap if cur else 0), ww))
            cw += (gap if len(cur) > 1 else 0) + ww
        lines.append((cur, cw))
        return lines
    return cached(("rl", text, size, max_w), mk)


def draw_rich(fr, t, text, size, cx, y, max_w, t0, a=1.0, stagger=0.055, gap=1.28, center=True, x0=None, color=WHITE, plain_hl=False):
    """Word-pop text: each word scales in with a little overshoot, staggered. Returns block height."""
    lines = rich_layout(text, size, max_w)
    lh = size * gap
    k = 0
    for li, (ws, lw) in enumerate(lines):
        left = (cx - lw / 2) if center else x0
        for w, hl, x, ww in ws:
            tw = t0 + k * stagger
            p = R.prog(t, tw, 0.32)
            if p > 0:
                s = max(0.01, 0.55 + 0.45 * R.back(p, 2.2)) if p < 1 else 1.0
                if plain_hl:   # illustrated look: highlighted words in purple ink, no box
                    sp = word_sprite(w, size, False, PURPLE if hl else color, shadow=False)
                else:
                    sp = word_sprite(w, size, hl, WHITE if hl else color)
                R.paste_c(fr, sp, left + x + ww / 2, y + li * lh + lh / 2, a=a * min(1, p * 2.5), s=s)
            k += 1
    return len(lines) * lh


def n_words(text):
    return len(text.split())


def pill(text, size, fill, color, padx=26, h=None, wt="Bold", spacing=4):
    def mk():
        sp = R.tsprite(text, wt, size, color, None, spacing)
        hh = h or int(size * 1.9)
        w = sp.width - 16 + 2 * padx
        im = D.rrect_sprite(w, hh, hh // 2, fill).copy()
        im.paste(sp, (padx - 8, (hh - sp.height) // 2 + 1), sp)
        return im
    return cached(("pill", text, size, tuple(fill), tuple(color), padx, h, wt), mk)


def num_badge(n, d=78):
    def mk():
        ss = 3
        im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([0, 0, d * ss - 1, d * ss - 1], fill=PURPLE + (255,))
        im = im.resize((d, d), Image.LANCZOS)
        sp = R.tsprite(str(n), "Bold", int(d * 0.52), WHITE)
        im.paste(sp, ((d - sp.width) // 2, (d - sp.height) // 2 + 2), sp)
        return im
    return cached(("nb", n, d), mk)


def row_card(n, text, w=820, h=112, size=46):
    def mk():
        im = D.rrect_sprite(w, h, 30, (255, 255, 255), alpha=245).copy()
        b = num_badge(n, 74)
        im.paste(b, (20, (h - 74) // 2), b)
        sz = size
        while R.font("Bold", sz).getlength(text) > w - 140 and sz > 30:
            sz -= 2
        sp = R.tsprite(text, "Bold", sz, INK)
        im.paste(sp, (112 - 8, (h - sp.height) // 2 + 2), sp)
        return im
    return cached(("row", n, text, w, h, size), mk)


def stamp(text, size=124, angle=-6):
    def mk():
        sp = R.tsprite(text, "Bold", size, WHITE, None, 6)
        w, h = sp.width + 70, int(size * 1.55)
        im = D.rrect_sprite(w, h, 26, PURPLE).copy()
        bd = D.rrect_sprite(w - 20, h - 20, 20, (0, 0, 0), alpha=0, outline=WHITE, ow=4)
        im.paste(bd, (10, 10), bd)
        im.paste(sp, ((w - sp.width) // 2, (h - sp.height) // 2 + 3), sp)
        return im.rotate(angle, resample=Image.BICUBIC, expand=True)
    return cached(("stamp", text, size, angle), mk)


def send_icon(d=120):
    def mk():
        ss = 4
        im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([0, 0, d * ss - 1, d * ss - 1], fill=PURPLE + (255,))
        c = d * ss
        pts = [(0.25 * c, 0.50 * c), (0.76 * c, 0.27 * c), (0.58 * c, 0.76 * c), (0.48 * c, 0.56 * c)]
        dr.polygon(pts, fill=(255, 255, 255, 255))
        dr.line([(0.48 * c, 0.56 * c), (0.76 * c, 0.27 * c)], fill=PURPLE + (255,), width=int(0.035 * c))
        return im.resize((d, d), Image.LANCZOS)
    return cached(("send", d), mk)


def heart(d=64, col=(255, 70, 110)):
    def mk():
        ss = 4
        s = d * ss
        im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        r = s * 0.27
        dr.ellipse([s * 0.5 - 2 * r + 2, s * 0.2, s * 0.5 + 2, s * 0.2 + 2 * r], fill=col + (255,))
        dr.ellipse([s * 0.5 - 2, s * 0.2, s * 0.5 + 2 * r - 2, s * 0.2 + 2 * r], fill=col + (255,))
        dr.polygon([(s * 0.5 - 2 * r + 4, s * 0.2 + r * 1.25), (s * 0.5 + 2 * r - 4, s * 0.2 + r * 1.25), (s * 0.5, s * 0.92)],
                   fill=col + (255,))
        return im.resize((d, d), Image.LANCZOS)
    return cached(("heart", d, col), mk)


def fade(t, a0, a1, din=0.2, dout=0.2):
    return min(R.prog(t, a0, din) if din else 1.0, 1 - R.prog(t, a1 - dout, dout))


# ------------------------------------------------------------------ spec
class Ctx:
    def __init__(self, spec, base):
        self.spec, self.base = spec, base
        self.total = spec["duration"]
        self.shots = []
        for i, s in enumerate(spec["shots"]):
            n0 = round(s["start"] * FPS)
            n1 = round((spec["shots"][i + 1]["start"] if i + 1 < len(spec["shots"]) else self.total) * FPS)
            self.shots.append(dict(s, n0=n0, n1=n1))
        self.scenes = spec["scenes"]
        self.cuts = [sh["start"] for sh in self.shots[1:]]


# ------------------------------------------------------------------ scenes
def s_ev(fr, t, s):
    """Expectation: on screen from frame 0 (no fade-in: the hook has to read in the first second)."""
    a = 1 - R.prog(t, s["until"] - 0.12, 0.12)
    y = s.get("y", 470)
    cx = s.get("cx", W / 2)
    mw = s.get("max_w", 960)
    dark = s.get("dark", False)
    if s.get("top"):
        R.paste_c(fr, word_sprite(s["top"], 56, False, INK if dark else WHITE), cx, y, a=a)
    p = pill(s["label"], 34, PURPLE, WHITE) if s.get("label_style") == "purple" else pill(s["label"], 34, (255, 255, 255), DEEP)
    pk = 1.0 if t > 0.25 else 0.9 + 0.1 * R.eo3(t / 0.25)
    R.paste_c(fr, p, cx, y + 100, a=a, s=pk)
    big = s["big"]
    bs = s.get("size", 128)
    lines = rich_layout(big, bs, mw)
    lw = lines[0][1]
    draw_rich(fr, t, big, bs, cx, y + 160, mw, -1.0, a=a, color=INK if dark else WHITE)
    if s.get("sub") and s.get("sub_pill"):
        R.paste_c(fr, pill(s["sub"], 40, (18, 8, 36), WHITE, padx=30), cx, y + 160 + len(lines) * bs * 1.28 + 60, a=a)
    elif s.get("sub"):
        R.paste_c(fr, word_sprite(s["sub"], 48, False, DEEP if dark else T3), cx, y + 160 + len(lines) * bs * 1.28 + 50, a=a)
    if "strike_at" in s:
        for li, (_, lwi) in enumerate(lines):
            k = R.eo3(R.prog(t, s["strike_at"] + li * 0.12, 0.28))
            if k > 0:
                x0 = cx - lwi / 2 - 20
                ln = D.rrect_sprite(max(2, int((lwi + 40) * k)), 18, 9, PURPLE)
                fr.paste(ln, (int(x0), int(y + 160 + li * bs * 1.28 + bs * 1.28 / 2 + 6)), ln)


def s_reality(fr, t, s):
    k = R.prog(t, s["at"], 0.30)
    y = s.get("y", 470)
    out = R.prog(t, s["out_at"], 0.35)
    if k > 0:
        sc = 2.4 - 1.4 * R.eo3(k) if k < 1 else 1.0
        R.paste_c(fr, stamp(s["label"]), W / 2, y, a=min(1, k * 3) * (1 - out), s=sc)
    for i, it in enumerate(s.get("items", [])):
        ti, text = it[0], it[1]
        lab = it[2] if len(it) > 2 else i + 1
        p = R.prog(t, ti, 0.30)
        if p <= 0:
            continue
        oi = R.prog(t, s["out_at"] + i * 0.04, 0.3)
        card = row_card(lab, text)
        x = 70 + card.width / 2 - (1 - R.eo3(p)) * 240 - R.eo3(oi) * 900
        sc = max(0.01, 0.7 + 0.3 * R.back(p, 2.0)) if p < 1 else 1.0
        R.paste_c(fr, card, x, s.get("rows_y", 680) + i * 128, a=min(1, p * 2.5) * (1 - oi), s=sc)


def s_big(fr, t, s):
    a = fade(t, s["at"], s["until"], 0.0, 0.18)
    if s.get("confetti_at"):
        confetti(fr, t, s["confetti_at"])
    y = s.get("y", 760)
    if s.get("small"):
        p = R.prog(t, s["at"], 0.25)
        sp = word_sprite(s["small"], 60, False, PURPLE if s.get("dark") else T3)
        R.paste_c(fr, sp, s.get("cx", W / 2), y - 70, a=a * p, s=0.8 + 0.2 * R.eo3(p))
    cx = s.get("cx", W / 2)
    col = INK if s.get("dark") else WHITE
    hgt = draw_rich(fr, t, s["text"], s.get("size", 92), cx, y, s.get("max_w", 940), s["at"] + s.get("delay", 0.08), a=a, color=col)
    if s.get("text2"):
        draw_rich(fr, t, s["text2"], s.get("size2", 84), cx, y + hgt + 30, s.get("max_w", 940), s["text2_at"], a=a, color=col)


def s_poll(fr, t, s, ctx):
    k = R.eo3(R.prog(t, s["at"], 0.35))
    a = fade(t, s["at"], s["until"], 0.0, 0.25)
    y = s.get("y", 430)
    draw_rich(fr, t, s["kicker"], 64, W / 2, y, 940, s["at"] + 0.1, a=a)
    qh = draw_rich(fr, t, s["question"], 84, W / 2, y + 95, 980, s["q_at"], a=a)
    ry = y + 95 + qh + 70
    items = s.get("items", [])
    for i, it in enumerate(items):
        lab, text = (it[0], it[1]) if isinstance(it, list) else (i + 1, it)
        p = R.prog(t, s["items_at"] + i * 0.09, 0.28)
        if p <= 0:
            continue
        card = row_card(lab, text, w=700, h=84, size=36)
        R.paste_c(fr, card, W / 2, ry + i * 96, a=a * min(1, p * 2.5), s=max(0.01, 0.75 + 0.25 * R.back(p, 2.0)) if p < 1 else 1.0)
    # comment box
    by = ry + max(0, len(items) - 1) * 96 + (210 if items else 120)
    lab_p = R.prog(t, s["box_at"], 0.3)
    if lab_p > 0:
        R.paste_c(fr, word_sprite(s["box_label"], 40, False, T3), W / 2, by - 92, a=a * lab_p)
        bw, bh = 820, 140
        pk = R.clamp(R.back(R.prog(t, s["box_at"] + 0.08, 0.42), 2.0), 0, 1.15)
        post_p = R.prog(t, s["post_at"], 0.4)
        pulse = 1.0 + 0.07 * math.sin(math.pi * min(1.0, post_p * 1.6)) if post_p > 0 else 1.0
        R.paste_c(fr, D.rrect_sprite(bw, bh, 70, (255, 255, 255)), W / 2, by, a=a, s=max(0.01, pk * pulse))
        if pk > 0.9:
            R.paste_c(fr, D.rrect_sprite(84, 84, 42, PURPLE), W / 2 - bw / 2 + 70, by, a=a)
            word = s["word"]
            n = int(round(len(word) * R.clamp((t - s["type_at"]) / max(0.1, s["type_until"] - s["type_at"]))))
            tw = 0
            if n:
                tsp = R.tsprite(word[:n], "Bold", 56, INK)
                D.paste_l(fr, tsp, W / 2 - bw / 2 + 132, by + 2, a=a)
                tw = tsp.width - 16
            if t < s["post_at"] + 0.2 and int(t * 2.4) % 2 == 0:
                R.paste_c(fr, D.rrect_sprite(5, 58, 2, PURPLE), W / 2 - bw / 2 + 132 + tw + 6, by + 2, a=a)
            pa = 0.35 + 0.65 * R.prog(t, s["type_until"] - 0.1, 0.2)
            R.paste_c(fr, R.tsprite("Post", "Bold", 40, PURPLE), W / 2 + bw / 2 - 80, by + 2, a=a * pa,
                      s=1.0 + 0.15 * math.sin(math.pi * min(1, post_p * 2)) if post_p > 0 else 1.0)
        # hearts float up after posting
        for j in range(7):
            ht = s["post_at"] + 0.08 + j * 0.13
            hp = R.prog(t, ht, 1.1)
            if 0 < hp < 1:
                hx = W / 2 + bw / 2 - 90 + math.sin(j * 1.7 + hp * 5) * 40 - j * 6
                hy = by - 50 - hp * 230
                R.paste_c(fr, heart(56 + (j % 3) * 10), hx, hy, a=a * (1 - hp) * min(1, hp * 5), s=0.6 + 0.5 * R.eo3(min(1, hp * 3)))


def s_end(fr, t, s):
    a = fade(t, s["at"], s["until"], 0.0, 0.15)
    y = s.get("y", 560)
    p = R.prog(t, s["at"] + 0.05, 0.45)
    if p > 0:
        R.paste_c(fr, send_icon(150), W / 2, y, a=a * min(1, p * 2), s=max(0.01, R.back(p, 2.2)))
    hgt = draw_rich(fr, t, s["text"], 86, W / 2, y + 120, 940, s["at"] + 0.25, a=a, color=INK if s.get("dark") else WHITE)
    lp = R.prog(t, s["logo_at"], 0.4)
    if lp > 0:
        wm = R.tsprite("AML SMART GUARD", "Bold", 64, DEEP if s.get("dark") else WHITE, None, 8)
        ly = y + 120 + hgt + 150
        R.paste_c(fr, D.rrect_sprite(wm.width + 60, 4, 2, PURPLE), W / 2, ly - 70, a=a * lp)
        R.paste_c(fr, wm, W / 2, ly + (1 - R.eo3(lp)) * 30, a=a * lp)
        R.paste_c(fr, R.tsprite(s.get("sub", "amlsmartguard.com.au"), "Medium", 40, PURPLE if s.get("dark") else T3), W / 2, ly + 78, a=a * R.prog(t, s["logo_at"] + 0.2, 0.4))


# ------------------------------------------------------------------ light "product demo" scenes (inspired by app-style ads)
LIGHT_BG = (246, 239, 235)


def light_bg():
    def mk():
        im = Image.new("RGB", (W, H), LIGHT_BG)
        g = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(g)
        d.ellipse([W * 0.35, H * 0.55, W * 1.35, H * 1.15], fill=120)
        d.ellipse([-W * 0.5, -H * 0.1, W * 0.45, H * 0.35], fill=70)
        g = g.filter(ImageFilter.GaussianBlur(160))
        im.paste(Image.new("RGB", (W, H), (214, 186, 255)), (0, 0), g)
        return im
    return cached("lightbg", mk)


def shadow_card(w, h, r=44):
    def mk():
        pad = 60
        im = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([pad, pad + 18, pad + w, pad + h + 18], radius=r, fill=70)
        m = m.filter(ImageFilter.GaussianBlur(26))
        sh = Image.new("RGBA", im.size, (65, 12, 140, 0))
        sh.putalpha(m)
        im = Image.alpha_composite(im, sh)
        card = D.rrect_sprite(w, h, r, (255, 255, 255))
        im.paste(card, (pad, pad), card)
        return im
    return cached(("scard", w, h, r), mk)


def option_pill(text, selected, w=360, h=96):
    def mk():
        if selected:
            im = D.rrect_sprite(w, h, h // 2, PURPLE).copy()
            col = WHITE
        else:
            im = D.rrect_sprite(w, h, h // 2, (242, 232, 255)).copy()
            col = DEEP
        sp = R.tsprite(text, "Bold", 38, col)
        im.paste(sp, ((w - sp.width) // 2, (h - sp.height) // 2 + 2), sp)
        return im
    return cached(("opt", text, selected, w, h), mk)


def s_check(fr, t, s):
    """App-style quiz card: progress bar, 'Step n of N', question, two answer pills, a tap that picks one."""
    a = fade(t, s["at"], s["until"], 0.25, 0.2)
    steps = s["steps"]
    cur = max([i for i, st in enumerate(steps) if t >= st["at"]] or [0])
    st = steps[cur]
    cx, cy = W / 2, s.get("y", 1020)
    cw, ch = 900, 640
    pk = R.eo3(R.prog(t, s["at"], 0.45))
    if s.get("title"):
        R.paste_c(fr, pill(s["title"], 32, (255, 255, 255), DEEP), cx, cy - ch / 2 - 90, a=a * pk)
    R.paste_c(fr, shadow_card(cw, ch), cx, cy + (1 - pk) * 120, a=a)
    x0, y0 = cx - cw / 2 + 60, cy - ch / 2 + (1 - pk) * 120
    n = len(steps)
    sw = (cw - 120 - (n - 1) * 14) / n
    for i in range(n):
        fill = 1.0 if i < cur else (R.eo3(R.prog(t, st["at"], 0.35)) if i == cur else 0.0)
        R.paste_c(fr, D.rrect_sprite(int(sw), 12, 6, (230, 214, 255)), x0 + i * (sw + 14) + sw / 2, y0 + 70, a=a)
        if fill > 0:
            fw = max(2, int(sw * fill))
            R.paste_c(fr, D.rrect_sprite(fw, 12, 6, PURPLE), x0 + i * (sw + 14) + fw / 2, y0 + 70, a=a)
    sa = R.eo3(R.prog(t, st["at"], 0.3))
    slide = (1 - sa) * 60
    lab = R.tsprite(f"Step {cur + 1} of {n}" + (f"  ·  {st['label']}" if st.get("label") else ""), "Medium", 32, (120, 100, 150))
    D.paste_l(fr, lab, x0 + slide, y0 + 140, a=a * sa)
    qf = R.font("Bold", 58)
    for li, line in enumerate(R.wrap(st["q"], qf, cw - 120)):
        D.paste_l(fr, R.tsprite(line, "Bold", 58, INK), x0 + slide, y0 + 225 + li * 72, a=a * sa)
    opts = st.get("options", s.get("options", ["My team", "My provider"]))
    picked = t >= st.get("tap_at", 1e9)
    for j, o in enumerate(opts):
        sel = picked and j == st.get("pick", 0)
        ox = cx - 195 + j * 390
        oy = y0 + ch - 120
        bump = 1.0 + 0.08 * math.sin(math.pi * R.clamp((t - st.get("tap_at", 1e9)) / 0.25)) if sel else 1.0
        R.paste_c(fr, option_pill(o, sel), ox + slide, oy, a=a * sa, s=bump)
        if j == st.get("pick", 0):
            tp = R.prog(t, st.get("tap_at", 1e9) - 0.25, 0.5)
            if 0 < tp < 1:
                rr = int(70 + 60 * tp)
                ring = cached(("ring", rr), lambda: D.rrect_sprite(rr, rr, rr // 2, (20, 14, 30), alpha=70))
                R.paste_c(fr, ring, ox + 60, oy + 10, a=a * (1 - tp))


def tick_badge(d=64):
    def mk():
        ss = 4
        im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([0, 0, d * ss - 1, d * ss - 1], fill=PURPLE + (255,))
        c = d * ss
        dr.line([(0.28 * c, 0.52 * c), (0.44 * c, 0.68 * c), (0.73 * c, 0.36 * c)], fill=(255, 255, 255, 255), width=int(0.11 * c), joint="curve")
        return im.resize((d, d), Image.LANCZOS)
    return cached(("tick", d), mk)


def s_spec(fr, t, s):
    """App-style 'what's included' card: title, progress bar that fills, rows that tick in one by one."""
    a = fade(t, s["at"], s["until"], 0.25, 0.2)
    rows = s["rows"]
    cx, cy = W / 2, s.get("y", 960)
    cw = 900
    ch = 200 + len(rows) * 96 + 40
    pk = R.eo3(R.prog(t, s["at"], 0.45))
    if s.get("title"):
        R.paste_c(fr, pill(s["title"], 32, (255, 255, 255), DEEP), cx, cy - ch / 2 - 90, a=a * pk)
    R.paste_c(fr, shadow_card(cw, ch), cx, cy + (1 - pk) * 120, a=a)
    x0, y0 = cx - cw / 2 + 60, cy - ch / 2 + (1 - pk) * 120
    done = sum(1 for r in rows if t >= r[0])
    frac = R.clamp((done + R.prog(t, rows[min(done, len(rows) - 1)][0], 0.3) * 0) / len(rows))
    bw = cw - 120
    R.paste_c(fr, D.rrect_sprite(bw, 12, 6, (230, 214, 255)), x0 + bw / 2, y0 + 70, a=a)
    if frac > 0:
        fw = max(2, int(bw * frac))
        R.paste_c(fr, D.rrect_sprite(fw, 12, 6, PURPLE), x0 + fw / 2, y0 + 70, a=a)
    if s.get("head"):
        D.paste_l(fr, R.tsprite(s["head"], "Bold", 56, INK), x0, y0 + 145, a=a)
    for i, (ti, text) in enumerate(rows):
        p = R.prog(t, ti, 0.3)
        if p <= 0:
            continue
        ry = y0 + 240 + i * 96
        bk = R.clamp(R.back(p, 2.2), 0, 1.2)
        R.paste_c(fr, tick_badge(60), x0 + 30, ry, a=a, s=max(0.01, bk))
        sz = 40
        while R.font("Bold", sz).getlength(text) > bw - 90 and sz > 28:
            sz -= 2
        D.paste_l(fr, R.tsprite(text, "Bold", sz, INK), x0 + 82 + (1 - R.eo3(p)) * 40, ry + 2, a=a * min(1, p * 2))


def confetti(fr, t, t0, n=140, seed=5):
    p = t - t0
    if p < 0 or p > 2.4:
        return
    rng = np.random.default_rng(seed)
    cols = [PURPLE, DEEP, T3, (20, 14, 30), (204, 165, 255)]
    d = ImageDraw.Draw(fr)
    for i in range(n):
        x0 = rng.uniform(0.1, 0.9) * W
        vx = rng.uniform(-420, 420)
        vy = rng.uniform(-1500, -700)
        x = x0 + vx * p
        y = H * 0.80 + vy * p + 1300 * p * p
        sz = rng.uniform(10, 22)
        ang = rng.uniform(0, 6.28) + p * rng.uniform(-8, 8)
        if not (0 <= x < W and 0 <= y < H):
            continue
        c = cols[i % len(cols)]
        dx, dy = math.cos(ang) * sz, math.sin(ang) * sz * 0.45
        d.polygon([(x - dx, y - dy), (x + dx * 0.2, y - dy * 1.6), (x + dx, y + dy), (x - dx * 0.2, y + dy * 1.6)], fill=c)


def s_score(fr, t, s):
    """Result card: label, a counting number (e.g. 4 of 6), a line, then confetti."""
    a = fade(t, s["at"], s["until"], 0.2, 0.2)
    cx, cy = W / 2, s.get("y", 900)
    pk = R.clamp(R.back(R.prog(t, s["at"], 0.5), 1.8), 0, 1.1)
    confetti(fr, t, s.get("confetti_at", s["at"] + 1.3))
    R.paste_c(fr, shadow_card(900, 620), cx, cy, a=a, s=max(0.01, pk))
    if pk < 0.95:
        return
    lab = R.tsprite(s["label"], "Medium", 36, (120, 100, 150))
    R.paste_c(fr, lab, cx, cy - 210, a=a)
    if s.get("text"):
        kk = R.clamp(R.back(R.prog(t, s["at"] + 0.3, 0.45), 2.0), 0, 1.15)
        big = R.tsprite(s["text"], "Bold", s.get("text_size", 200), PURPLE)
        big = big.resize((max(1, int(big.width * max(0.01, kk))), max(1, int(big.height * max(0.01, kk)))), Image.LANCZOS) if kk < 0.999 or kk > 1.001 else big
    else:
        k = R.eo3(R.prog(t, s["at"] + 0.3, s.get("count_dur", 1.0)))
        v = int(round(s["from"] + (s["to"] - s["from"]) * k))
        big = R.tsprite(f"{v}", "Bold", 230, PURPLE)
    of = R.tsprite(s.get("of", ""), "Bold", 80, DEEP)
    tw = big.width + of.width - 20
    R.paste_c(fr, big, cx - tw / 2 + big.width / 2, cy - 40, a=a)
    if s.get("of"):
        R.paste_c(fr, of, cx - tw / 2 + big.width - 10 + of.width / 2, cy + 20, a=a)
    if s.get("line"):
        la = R.prog(t, s["at"] + 0.3 + (0.5 if s.get("text") else s.get("count_dur", 1.0)), 0.35)
        ln = R.tsprite(s["line"], "Bold", 48, INK, 780)
        R.paste_c(fr, ln, cx, cy + 170, a=a * la)
    if s.get("note"):
        R.paste_c(fr, R.tsprite(s["note"], "Medium", 28, (140, 120, 170)), cx, cy + 270, a=a * R.prog(t, s["at"] + 0.8, 0.4))


# ------------------------------------------------------------------ LexisNexis partner mark (owner, 9 Dec 2026)
# On screen: only "Enabled by" followed by the supplied LexisNexis Risk Solutions logo, unaltered (no recolouring,
# stretching or cropping into it), on white. No other LexisNexis text on screen (no "RiskNarrative", never "Powered by").
LN_LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "lexisnexis_risk_solutions_logo.png")
LN_LEAD = "Enabled by"


def ln_logo(w):
    def mk():
        im = Image.open(LN_LOGO).convert("RGBA")
        return im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    return cached(("lnlogo", w), mk)


def partner_badge(h=84):
    """White pill: "Enabled by" + the LexisNexis Risk Solutions logo."""
    def mk():
        lh = int(h * 0.66)
        lg = Image.open(LN_LOGO).convert("RGBA")
        lg = lg.resize((round(lg.width * lh / lg.height), lh), Image.LANCZOS)
        tx = R.tsprite(LN_LEAD, "Medium", int(h * 0.32), (60, 45, 95))
        pad, gap = int(h * 0.34), int(h * 0.16)
        w = pad + tx.width - 8 + gap + lg.width + pad
        im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([20, 26, 20 + w, 26 + h], radius=h // 2, fill=60)
        sh = Image.new("RGBA", im.size, (65, 12, 140, 0))
        sh.putalpha(m.filter(ImageFilter.GaussianBlur(10)))
        im = Image.alpha_composite(im, sh)
        pill_ = D.rrect_sprite(w, h, h // 2, (255, 255, 255))
        im.paste(pill_, (20, 20), pill_)
        im.paste(tx, (20 + pad - 4, 20 + (h - tx.height) // 2), tx)
        im.paste(lg, (20 + pad + tx.width - 8 + gap, 20 + (h - lh) // 2), lg)
        return im
    return cached(("lnbadge", h), mk)


def s_partner(fr, t, s):
    """Partner card: "Enabled by" above the LexisNexis Risk Solutions logo. Nothing else on the card."""
    a = fade(t, s["at"], s["until"], 0.2, 0.2)
    cx, cy = W / 2, s.get("y", 900)
    pk = R.clamp(R.back(R.prog(t, s["at"], 0.5), 1.8), 0, 1.1)
    R.paste_c(fr, shadow_card(900, 460), cx, cy, a=a, s=max(0.01, pk))
    if pk < 0.95:
        return
    R.paste_c(fr, R.tsprite(LN_LEAD, "Medium", 44, (120, 100, 150)), cx, cy - 130, a=a)
    kk = R.clamp(R.back(R.prog(t, s["at"] + 0.3, 0.45), 2.0), 0, 1.15)
    lg = ln_logo(740)
    if abs(kk - 1) > 0.001:
        lg = lg.resize((max(1, int(lg.width * max(0.01, kk))), max(1, int(lg.height * max(0.01, kk)))), Image.LANCZOS)
    R.paste_c(fr, lg, cx, cy + 40, a=a)


def s_partnerbadge(fr, t, s):
    """Small white "Enabled by" + logo pill that pops in at x, y (centre), or left-aligned at x0."""
    a = fade(t, s["at"], s["until"], 0.0, 0.2)
    p = R.prog(t, s["at"], 0.35)
    if p <= 0:
        return
    sc = max(0.01, 0.6 + 0.4 * R.back(p, 2.4)) if p < 1 else 1.0
    b = partner_badge(s.get("h", 96))
    x = s["x0"] - 20 + b.width / 2 if "x0" in s else s.get("x", W / 2)
    R.paste_c(fr, b, x, s.get("y", 1400), a=a * min(1, p * 3), s=sc)


# ------------------------------------------------------------------ sticker / explainer scenes (inspired by illustrated "short version" ads)
def sticker_box(w, h, r=22, off=10, ow=5):
    """White box with a bold ink outline and a hard offset shadow in deep purple."""
    def mk():
        im = Image.new("RGBA", (w + off + 4, h + off + 4), (0, 0, 0, 0))
        sh = D.rrect_sprite(w, h, r, DEEP)
        im.paste(sh, (off, off), sh)
        box = D.rrect_sprite(w, h, r, (255, 255, 255), outline=INK, ow=ow)
        im.paste(box, (0, 0), box)
        return im
    return cached(("stk", w, h, r, off, ow), mk)


def draw_tick(fr, cx, cy, size, k, color=PURPLE, width=None):
    """Hand-drawn style tick drawn progressively (k 0-1)."""
    if k <= 0:
        return
    width = width or max(6, int(size * 0.16))
    p0, p1, p2 = (cx - size * 0.42, cy + size * 0.02), (cx - size * 0.12, cy + size * 0.34), (cx + size * 0.5, cy - size * 0.42)
    d = ImageDraw.Draw(fr)
    k1 = min(1, k / 0.35)
    q = (p0[0] + (p1[0] - p0[0]) * k1, p0[1] + (p1[1] - p0[1]) * k1)
    d.line([p0, q], fill=color, width=width, joint="curve")
    if k > 0.35:
        k2 = (k - 0.35) / 0.65
        q2 = (p1[0] + (p2[0] - p1[0]) * k2, p1[1] + (p2[1] - p1[1]) * k2)
        d.line([p1, q2], fill=color, width=width, joint="curve")
    r = width // 2
    for pt in ([p0, q] + ([q2] if k > 0.35 else [])):
        d.ellipse([pt[0] - r, pt[1] - r, pt[0] + r, pt[1] + r], fill=color)


def s_checklist(fr, t, s):
    """Big sticker boxes with empty checkboxes that get hand-drawn ticks."""
    a = fade(t, s["at"], s["until"], 0.0, 0.2)
    y0 = s.get("y", 560)
    if s.get("title"):
        draw_rich(fr, t, s["title"], s.get("title_size", 76), W / 2, y0 - s.get("title_gap", 190), 960, s["at"] - 1 if s.get("title_now") else s["at"], a=a, color=INK, plain_hl=s.get("plain_hl", False))
    bw, bh, gap = s.get("w", 820), s.get("h", 104), s.get("gap", 128)
    for i, it in enumerate(s["items"]):
        ta, tt, text = it[0], it[1], it[2]
        p = R.prog(t, ta, 0.32)
        if p <= 0:
            continue
        cy = y0 + i * gap
        sc = max(0.01, 0.7 + 0.3 * R.back(p, 2.2)) if p < 1 else 1.0
        box = sticker_box(bw, bh)
        R.paste_c(fr, box, W / 2 - 20 + 5, cy + 5, a=a * min(1, p * 2.5), s=sc)
        if p >= 1:
            cb = cached(("cb",), lambda: D.rrect_sprite(64, 64, 12, (255, 255, 255), outline=INK, ow=5))
            bx = W / 2 - 20 - bw / 2 + 62
            R.paste_c(fr, cb, bx, cy, a=a)
            sz = s.get("size", 46)
            while R.font("Bold", sz).getlength(text) > bw - 150 and sz > 30:
                sz -= 2
            D.paste_l(fr, R.tsprite(text, "Bold", sz, INK), bx + 62, cy + 2, a=a)
            if a > 0.5:
                draw_tick(fr, bx + 6, cy - 6, 70, R.eo3(R.prog(t, tt, 0.35)))


def chip_sprite(text, size=40):
    def mk():
        f = R.font("Bold", size)
        tw = int(f.getlength(text))
        h = int(size * 1.9)
        w = tw + h + 40
        im = sticker_box(w, h, r=16, off=6, ow=4).copy()
        tk = cached(("tkb", h), lambda: tick_badge(int(h * 0.62)))
        im.paste(tk, (int(h * 0.22), (h - tk.height) // 2), tk)
        sp = R.tsprite(text, "Bold", size, INK)
        im.paste(sp, (int(h * 0.22) + tk.width + 14 - 8, (h - sp.height) // 2 + 1), sp)
        return im
    return cached(("chip", text, size), mk)


def s_chips(fr, t, s):
    """Sticker chips that pop in one by one, left-aligned, with a little wobble."""
    a = fade(t, s["at"], s["until"], 0.0, 0.2)
    if s.get("title"):
        draw_rich(fr, t, s["title"], s.get("title_size", 84), W / 2, s.get("title_y", 380), 960, s["at"] + 0.05, a=a, color=INK, plain_hl=s.get("plain_hl", False))
    x0, y0, gap = s.get("x", 70), s.get("y", 640), s.get("gap", 96)
    for i, (ti, text) in enumerate(s["items"]):
        p = R.prog(t, ti, 0.35)
        if p <= 0:
            continue
        sp = chip_sprite(text, s.get("size", 40))
        ang = (1 - R.eo3(p)) * (8 if i % 2 else -8)
        if abs(ang) > 0.2:
            sp = sp.rotate(ang, resample=Image.BICUBIC, expand=True)
        sc = max(0.01, 0.6 + 0.4 * R.back(p, 2.4)) if p < 1 else 1.0
        cxp = W / 2 if s.get("align") == "center" else x0 + sp.width / 2
        R.paste_c(fr, sp, cxp, y0 + i * gap, a=a * min(1, p * 3), s=sc)


def doodles(fr, t, seed=11, avoid_top=False):
    """Small outline sparkles, circles and plus signs around the edges of the light canvas, gently bobbing."""
    rng = np.random.default_rng(seed)
    d = ImageDraw.Draw(fr)
    spots = [(60, 420), (1010, 360), (40, 980), (1030, 860), (90, 1560), (990, 1600), (520, 1720), (960, 1180), (130, 1280), (300, 330), (800, 1760)]
    if avoid_top:
        spots = [(60, 560), (1020, 600), (40, 980), (1030, 860), (1000, 1560), (520, 1740), (960, 1180), (40, 1300), (800, 1760), (1010, 120), (70, 110)]
    for i, (x, y) in enumerate(spots):
        kind = i % 3
        bob = math.sin(t * 1.6 + i) * 8
        y = y + bob
        col = PURPLE if i % 2 else DEEP
        r = 16 + (i % 4) * 4
        if kind == 0:   # four-point sparkle
            pts = [(x, y - r * 1.6), (x + r * 0.35, y - r * 0.35), (x + r * 1.6, y), (x + r * 0.35, y + r * 0.35),
                   (x, y + r * 1.6), (x - r * 0.35, y + r * 0.35), (x - r * 1.6, y), (x - r * 0.35, y - r * 0.35)]
            d.polygon(pts, outline=col, fill=None, width=4)
        elif kind == 1:
            d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=4)
        else:
            d.line([(x - r, y), (x + r, y)], fill=col, width=5)
            d.line([(x, y - r), (x, y + r)], fill=col, width=5)


# ------------------------------------------------------------------ app status card over footage (inspired by "waiting -> done" ads)
AMBER, GREEN = (255, 190, 60), (46, 204, 143)


def status_pill(text, col, txtcol=INK):
    def mk():
        sp = R.tsprite(text, "Bold", 28, txtcol)
        w, h = sp.width + 24, 46
        im = D.rrect_sprite(w, h, 23, col).copy()
        im.paste(sp, ((w - sp.width) // 2, (h - sp.height) // 2 + 1), sp)
        return im
    return cached(("spill", text, col, txtcol), mk)


def s_status(fr, t, s):
    """A white app card: header, client row, sent row with a status pill, result row, bottom bar. States switch over time."""
    a = fade(t, s["at"], s["until"], 0.25 if s["at"] > 0 else 0, 0.2)
    state, st_at = "pending", s["at"]
    for at, name in s["states"]:
        if t >= at:
            state, st_at = name, at
    cx, cy = W / 2 - 30, s.get("y", 1180)
    cw, ch = 780, 470
    bump = 1.0 + 0.05 * math.sin(math.pi * R.clamp((t - st_at) / 0.3)) if st_at > s["at"] else 1.0
    card = shadow_card(cw, ch, 36).copy()
    d = ImageDraw.Draw(card)
    pad = 60
    x0, y0 = pad + 40, pad + 34
    hdr = R.tsprite(s.get("title", "Client ID check"), "Bold", 36, INK)
    card.paste(hdr, (x0 - 8, y0 - 8), hdr)
    sub = R.tsprite(s.get("via", "via IDVerse"), "Medium", 26, (130, 110, 160))
    card.paste(sub, (pad + cw - 40 - sub.width + 8, y0), sub)
    rows = [("Client", s.get("client", "New client (sample)")), (s.get("sent_label", "Link sent"), s.get("sent", "9:41 am"))]
    res = s.get("result_pending", "Still waiting") if state == "pending" else s.get("result_done", "9:42 am, about 60 sec")
    rows.append(("Result", res))
    for i, (lab, val) in enumerate(rows):
        ry = y0 + 78 + i * 92
        box = D.rrect_sprite(cw - 80, 78, 18, (247, 243, 252))
        card.paste(box, (pad + 40, ry), box)
        l = R.tsprite(lab, "Medium", 22, (140, 120, 170))
        card.paste(l, (pad + 58, ry + 6), l)
        v = R.tsprite(val + ("." * (int(t * 3) % 4) if (lab == "Result" and state == "pending") else ""), "Bold", 30, INK)
        card.paste(v, (pad + 58, ry + 32), v)
        if i == 1:
            pl = status_pill(s.get("pill_pending", "Pending"), AMBER) if state == "pending" else status_pill(s.get("pill_done", "Verified"), GREEN, WHITE)
            card.paste(pl, (pad + cw - 60 - pl.width, ry + 16), pl)
    by = y0 + 78 + 3 * 92 + 4
    if state == "pending":
        bar = D.rrect_sprite(cw - 80, 56, 18, (236, 228, 246))
        card.paste(bar, (pad + 40, by), bar)
        sh_x = int(((t * 0.8) % 1.0) * (cw - 80))
        glint = D.rrect_sprite(90, 56, 18, (255, 255, 255), alpha=150)
        card.paste(glint, (pad + 40 + min(sh_x, cw - 170), by), glint)
        bt = R.tsprite(s.get("pending_bar", "Waiting for result"), "Medium", 26, (130, 110, 160))
    else:
        bar = D.rrect_sprite(cw - 80, 56, 18, PURPLE)
        card.paste(bar, (pad + 40, by), bar)
        bt = R.tsprite(s.get("done_bar", "Verified in about 60 seconds"), "Bold", 28, WHITE)
    card.paste(bt, (pad + 40 + (cw - 80 - bt.width) // 2, by + (56 - bt.height) // 2 + 1), bt)
    R.paste_c(fr, card, cx, cy, a=a, s=bump)


def s_ctapill(fr, t, s):
    a = fade(t, s["at"], s["until"], 0.3, 0.2)
    p = pill(s["text"], 34, (255, 255, 255), DEEP, padx=34, h=80, wt="Bold", spacing=0)
    R.paste_c(fr, p, s.get("x", W / 2 - 30), s.get("y", 1480), a=a, s=1.0 + 0.03 * math.sin(t * 4))



# ------------------------------------------------------------------ interactive game scenes (added 9 Dec 2026)
# Research (9 Dec 2026): interactive "guess before reveal" / quiz Reels earn more completion and comments; Instagram ranks on
# watch time + replays + sends. These scenes put a decision in front of the viewer every 3-4 s with a visible countdown,
# a reveal stamp and a running round counter, so people stay to see if they were right and comment their score.
FLAG_COL = (255, 77, 109)      # coral "flag" accent (used only for the FLAG verdict)
FINE_COL = (255, 255, 255)


def timer_sprite(num, frac, d=150):
    """Countdown bubble: white disc, depleting purple arc, big number."""
    fb = round(frac * 48) / 48
    def mk():
        ss = 3
        S = d * ss
        lw = int(S * 0.085)
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([0, 0, S - 1, S - 1], fill=(255, 255, 255, 255))
        dr.ellipse([lw, lw, S - lw, S - lw], outline=(236, 224, 255, 255), width=lw)
        if fb > 0:
            dr.arc([lw, lw, S - lw, S - lw], -90, -90 + 360 * fb, fill=PURPLE + (255,), width=lw)
        im = im.resize((d, d), Image.LANCZOS)
        sp = R.tsprite(str(num), "Bold", int(d * 0.5), DEEP)
        im.paste(sp, ((d - sp.width) // 2, (d - sp.height) // 2 + 2), sp)
        return im
    return cached(("timer", num, fb, d), mk)


def draw_timer(fr, t, t0, t1, cx, cy, a=1.0, d=150, count=3):
    """count-down (3-2-1 by default) spread evenly between t0 and t1; each number pops in."""
    if not (t0 <= t < t1 + 0.14):
        return
    n0 = max(1, int(count))
    step = (t1 - t0) / n0
    u = min(t - t0, t1 - t0 - 1e-3)
    sec = int(u / step)
    local = (u - sec * step) / step
    out = R.prog(t, t1, 0.12)
    pk = 1.0 + 0.18 * (1 - R.eo3(R.clamp(local * step / 0.22)))
    R.paste_c(fr, timer_sprite(n0 - sec, 1 - (sec + local) / n0, d), cx, cy, a=a * R.eo3(R.prog(t, t0, 0.18)) * (1 - out), s=pk * (1 - 0.4 * out))


def game_card(text, w=840, h=360, label=None):
    def mk():
        pad = 60
        base = shadow_card(w, h, 48).copy()
        f = R.font("Bold", 60)
        sz = 60
        lines = R.wrap(text, f, w - 110)
        while len(lines) > 3 and sz > 44:
            sz -= 4
            f = R.font("Bold", sz)
            lines = R.wrap(text, f, w - 110)
        lh = sz * 1.22
        top = pad + (h - len(lines) * lh) / 2 + (22 if label else 0)
        if label:
            lp = pill(label, 26, (242, 232, 255), DEEP, padx=20)
            base.paste(lp, (pad + 50, pad + 34), lp)
        for i, ln in enumerate(lines):
            sp = R.tsprite(ln, "Bold", sz, INK)
            base.paste(sp, (pad + 55 - 8, int(top + i * lh)), sp)
        return base
    return cached(("gcard", text, w, h, label), mk)


def verdict_stamp(text, col, size=92, angle=-8):
    def mk():
        txtcol = WHITE if col != FINE_COL else DEEP
        sp = R.tsprite(text, "Bold", size, txtcol, None, 6)
        w, h = sp.width + 70, int(size * 1.6)
        im = D.rrect_sprite(w, h, 26, col).copy()
        bd = D.rrect_sprite(w - 20, h - 20, 20, (0, 0, 0), alpha=0, outline=txtcol, ow=4)
        im.paste(bd, (10, 10), bd)
        im.paste(sp, ((w - sp.width) // 2, (h - sp.height) // 2 + 3), sp)
        return im.rotate(angle, resample=Image.BICUBIC, expand=True)
    return cached(("vstamp", text, col, size, angle), mk)


def s_swipe(fr, t, s):
    """'Flag or fine?' swipe game. cards: [{at, text, verdict 'flag'|'fine', decide_at, out_at, note?, label?}].
    Each card drops in, a 3-2-1 timer runs, the verdict stamp lands, the matching side pill pulses, the card flies off
    to that side and an optional note line explains why."""
    y = s.get("y", 880)
    cx = s.get("cx", 500)
    left, right = s.get("left", "FINE"), s.get("right", "FLAG IT")
    flag_txt, fine_txt = s.get("flag_stamp", "FLAG IT"), s.get("fine_stamp", "FINE")
    a_all = fade(t, s["at"], s["until"], 0.15, 0.2)
    cur = None
    for c in s["cards"]:
        if c["at"] <= t < c.get("next", c["out_at"] + 0.9):
            cur = c
    # side pills (always visible during the game)
    sy = s.get("sides_y", 1290)
    for side, txt in (("fine", left), ("flag", right)):
        x = cx - 215 if side == "fine" else cx + 215
        hot = cur is not None and cur["verdict"] == side and t >= cur["decide_at"]
        pp = R.prog(t, cur["decide_at"], 0.35) if hot else 0
        bump = 1.0 + 0.16 * math.sin(math.pi * pp) if 0 < pp < 1 else 1.0
        col = (FLAG_COL if side == "flag" else (255, 255, 255)) if hot else (255, 255, 255)
        tc = WHITE if (hot and side == "flag") else DEEP
        arrow = txt   # Poppins has no arrow glyphs
        R.paste_c(fr, pill(arrow, 40, col, tc, padx=34), x, sy, a=a_all * (1.0 if hot or cur is None or t < cur["decide_at"] else 0.55), s=bump)
    for c in s["cards"]:
        if not (c["at"] <= t < c["out_at"] + 0.6):
            continue
        pin = R.prog(t, c["at"], 0.38)
        pout = R.prog(t, c["out_at"], 0.45)
        card = game_card(c["text"], label=c.get("label"))
        dirn = 1 if c["verdict"] == "flag" else -1
        lean = 0.0
        if t >= c["decide_at"]:
            lean = 4.0 * R.eo3(R.prog(t, c["decide_at"], 0.3)) * dirn
        ang = -(lean + 22 * R.eo3(pout) * dirn) + (1 - R.eo3(pin)) * 6
        x = cx + dirn * R.eo3(pout) * 900 + lean * 6
        yy = y + (1 - R.eo3(pin)) * 520 + 40 * R.eo3(pout)
        sc = 0.86 + 0.14 * R.back(pin, 1.8) if pin < 1 else 1.0
        im = card
        if abs(ang) > 0.05:
            im = im.rotate(ang, resample=Image.BICUBIC, expand=True)
        ca = a_all * min(1, pin * 2.5) * (1 - R.eo3(pout) * 0.6)
        R.paste_c(fr, im, x, yy, a=ca, s=sc)
        stp = R.prog(t, c["decide_at"], 0.28)
        if stp > 0:
            st = verdict_stamp(flag_txt if c["verdict"] == "flag" else fine_txt, FLAG_COL if c["verdict"] == "flag" else (120, 220, 160),
                               angle=-8 - ang * 0.6)
            k = 2.2 - 1.2 * R.eo3(stp) if stp < 1 else 1.0
            R.paste_c(fr, st, x + 250 + dirn * 0, yy - 215, a=ca * min(1, stp * 3), s=k)
        # countdown above the card
        draw_timer(fr, t, c.get("timer_at", c["at"] + 0.4), c["decide_at"], cx, y - 300, a=a_all, count=s.get("count", 3))
        # note under the card once decided
        if c.get("note"):
            npg = R.prog(t, c["decide_at"] + 0.25, 0.3)
            na = npg * (1 - R.prog(t, c["out_at"] + 0.1, 0.25))
            if na > 0:
                nsp = pill(c["note"], 36, (18, 8, 36), WHITE, padx=30)
                R.paste_c(fr, nsp, cx, y + 270, a=a_all * na, s=0.9 + 0.1 * R.eo3(npg))


def s_quiz(fr, t, s):
    """Timed quiz: question, 2-4 big answer rows (A/B/C), 3-2-1 timer, reveal (right answer turns purple with a tick,
    the others fade). Keys: q, options [text...], answer (index), timer_at, reveal_at, y, optional note + note_at, kicker."""
    a = fade(t, s["at"], s["until"], 0.0, 0.2)
    y = s.get("y", 430)
    dark = s.get("dark", False)
    col = INK if dark else WHITE
    if s.get("kicker"):
        R.paste_c(fr, pill(s["kicker"], 32, PURPLE, WHITE), W / 2, y - 80, a=a)
    qh = draw_rich(fr, t, s["q"], s.get("q_size", 76), W / 2, y, 960, s["at"] + 0.05, a=a, color=col)
    ry = y + qh + 70
    rev = R.prog(t, s["reveal_at"], 0.3)
    opts = s["options"]
    for i, o in enumerate(opts):
        p = R.prog(t, s["at"] + 0.25 + i * 0.12, 0.3)
        if p <= 0:
            continue
        right = i == s["answer"]
        w, h = 840, 124
        osz = 48
        while R.font("Bold", osz).getlength(o) > w - 160 and osz > 34:
            osz -= 2
        if rev > 0 and right:
            im = D.rrect_sprite(w, h, 34, PURPLE).copy()
            sp = R.tsprite(o, "Bold", osz, WHITE)
            b = tick_badge(76)
        else:
            im = D.rrect_sprite(w, h, 34, (255, 255, 255), alpha=245).copy()
            sp = R.tsprite(o, "Bold", osz, INK)
            b = num_badge("ABCD"[i], 76)
        if s.get("sticker"):   # bold ink outline + hard offset shadow (hand-drawn sticker look)
            st = Image.new("RGBA", (w + 12, h + 14), (0, 0, 0, 0))
            sh = D.rrect_sprite(w, h, 34, SKETCH_INK)
            st.paste(sh, (12, 14), sh)
            st.paste(im, (0, 0), im)
            ol = D.rrect_sprite(w, h, 34, (0, 0, 0), alpha=0, outline=SKETCH_INK, ow=5)
            st.paste(ol, (0, 0), ol)
            im = st
        im.paste(b, (24, (h - 76) // 2), b)
        im.paste(sp, (124 - 8, (h - sp.height) // 2 + 2), sp)
        oa = 1.0 if (rev <= 0 or right) else 1 - 0.6 * rev
        bump = 1.0 + 0.10 * math.sin(math.pi * rev) if (right and 0 < rev < 1) else 1.0
        R.paste_c(fr, im, s.get("cx", 500), ry + i * 148, a=a * oa * min(1, p * 2.5), s=bump * (max(0.01, 0.75 + 0.25 * R.back(p, 2.0)) if p < 1 else 1.0))
    draw_timer(fr, t, s["timer_at"], s["reveal_at"], W / 2, ry + len(opts) * 148 + 60, a=a, count=s.get("count", 3))
    if s.get("pause_hint") and t < s["reveal_at"]:
        hp = R.prog(t, s["at"] + 0.4, 0.3)
        R.paste_c(fr, pill(s["pause_hint"], 34, (18, 8, 36), WHITE, padx=28), W / 2, ry + len(opts) * 148 + 175, a=a * hp * (0.8 + 0.2 * math.sin(t * 6)))
    if s.get("note"):
        npg = R.prog(t, s.get("note_at", s["reveal_at"] + 0.5), 0.3)
        if npg > 0:
            R.paste_c(fr, pill(s["note"], 36, (18, 8, 36), WHITE, padx=30), W / 2, ry + len(opts) * 148 + 60, a=a * npg, s=0.9 + 0.1 * R.eo3(npg))


def s_rounds(fr, t, s):
    """Round counter pill, e.g. 'ROUND 2/3' with progress dots. marks: [t_round1, t_round2, ...]."""
    a = fade(t, s["at"], s["until"], 0.2, 0.2)
    marks = s["marks"]
    n = len(marks)
    cur = max([i for i, m in enumerate(marks) if t >= m] or [0])
    lab = s.get("label", "ROUND")
    sp = pill(f"{lab} {cur + 1}/{n}", 32, (255, 255, 255), DEEP, padx=28)
    pk = R.prog(t, marks[cur], 0.3)
    R.paste_c(fr, sp, W / 2, s.get("y", 380), a=a, s=1.0 + 0.12 * math.sin(math.pi * pk) if 0 < pk < 1 else 1.0)
    for i in range(n):
        on = i <= cur
        R.paste_c(fr, D.rrect_sprite(40 if on else 18, 12, 6, PURPLE if on else (255, 255, 255), alpha=255 if on else 150),
                  W / 2 + (i - (n - 1) / 2) * 52, s.get("y", 380) + 52, a=a)


# ------------------------------------------------------------------ whole frame
def shake_off(t, ctx):
    for sh in ctx.spec.get("shakes", []):
        p = R.prog(t, sh["at"], sh.get("dur", 0.35))
        if 0 < p < 1:
            amp = sh.get("amp", 22) * (1 - p) ** 2
            return amp * math.sin(t * 97.0), amp * math.cos(t * 83.0)
    return 0.0, 0.0



# ------------------------------------------------------------------ illustrated explainer (added 10 Dec 2026)
# Modelled on the hand-drawn "short version" ad the owner shared: flat paper background, ink-and-purple illustrations
# (library in assets/illustrations/), sticker boxes that get ticked, ticked sticker tags, a big tick, a fixed button bar.
# Calm explainer pacing: one idea per scene, no quiz, no countdown, no flashes or shakes.
PAPER_BG = (233, 226, 252)
ILLUS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "illustrations")


def paper_bg():
    def mk():
        im = Image.new("RGB", (W, H), PAPER_BG)
        rng = np.random.default_rng(3)
        n = rng.normal(0, 3.0, (H // 2, W // 2)).astype(np.float32)
        g = Image.fromarray(np.clip(128 + n, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
        return Image.blend(im, Image.merge("RGB", (g, g, g)), 0.035)
    return cached("paperbg", mk)


def illus_sprite(path, w):
    """Load an illustration drawn on white, make the outer white background transparent (inner whites stay white),
    crop to the drawing and scale to width w."""
    def base():
        fp = path if os.path.isabs(path) else os.path.join(ILLUS_DIR, path)
        im = Image.open(fp).convert("RGB")
        a = np.asarray(im)
        white = (a.min(axis=2) > 232).astype(np.uint8) * 255
        m = Image.fromarray(white, "L").copy()   # copy: arrays wrapped by fromarray can be read-only
        for xy in [(0, 0), (m.width - 1, 0), (0, m.height - 1), (m.width - 1, m.height - 1),
                   (m.width // 2, 0), (0, m.height // 2), (m.width - 1, m.height // 2)]:
            if m.getpixel(xy) == 255:
                ImageDraw.floodfill(m, xy, 128)
        bgm = (np.asarray(m) == 128)
        alpha = Image.fromarray(np.where(bgm, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.2))
        out = im.convert("RGBA")
        out.putalpha(alpha)
        bb = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
        return out.crop(bb) if bb else out
    b = cached(("illusbase", path), base)
    return cached(("illus", path, int(w)), lambda: b.resize((int(w), max(1, int(b.height * w / b.width))), Image.LANCZOS))


def s_illus(fr, t, s):
    """Illustration that slides/pops in, bobs gently, slowly pushes in, and slides out.
    Keys: path, x, y (centre), w, enter ('up'|'left'|'right'|'pop'), exit ('left'|'right'|'down'|'fade'), bob, push."""
    p = R.prog(t, s["at"], s.get("in_dur", 0.45))
    q = R.prog(t, s["until"] - s.get("out_dur", 0.35), s.get("out_dur", 0.35)) if s.get("exit", "fade") else 0
    ein, eout = R.eo3(p), q * q
    lt = max(0.0, t - s["at"])
    push = 1 + s.get("push", 0.035) * min(1.0, lt / max(0.1, s["until"] - s["at"]))
    w = s.get("w", 960) * push
    sp = illus_sprite(s["path"], round(w / 6) * 6)
    x, y = s.get("x", W / 2), s.get("y", 1000) + math.sin(lt * 2.2) * s.get("bob", 6)
    en, ex = s.get("enter", "up"), s.get("exit", "fade")
    sc, a = 1.0, 1.0
    if en == "up":
        y += (1 - ein) * 700
    elif en == "left":
        x -= (1 - ein) * 1200
    elif en == "right":
        x += (1 - ein) * 1200
    else:
        sc = max(0.01, 0.6 + 0.4 * R.back(p, 2.0)) if p < 1 else 1.0
        a = min(1, p * 3)
    if ex == "left":
        x -= eout * 1300
    elif ex == "right":
        x += eout * 1300
    elif ex == "down":
        y += eout * 900
    else:
        a *= 1 - q
    R.paste_c(fr, sp, x, y, a=a, s=sc)


def s_title(fr, t, s):
    """Ink headline (+ optional sub line) for the illustrated explainer."""
    a = fade(t, s["at"], s["until"], 0.0 if s["at"] == 0 else 0.2, 0.25)
    h = draw_rich(fr, t, s["text"], s.get("size", 96), W / 2, s.get("y", 300), s.get("max_w", 960), s["at"] - (1 if s["at"] == 0 else 0), a=a, color=INK, plain_hl=s.get("plain_hl", True))
    if s.get("sub"):
        sp = R.prog(t, s["at"] + 0.35, 0.3)
        R.paste_c(fr, word_sprite(s["sub"], s.get("sub_size", 46), False, DEEP), W / 2, s.get("y", 300) + h + 40, a=a * sp)


def s_ctabar(fr, t, s):
    """Fixed button bar at the bottom (like a 'Sign up >' bar): purple pill, white text, drawn chevron; gentle pulse."""
    a = fade(t, s["at"], s["until"], 0.3, 0.25)
    bw, bh = s.get("w", 860), s.get("h", 112)
    def mk():
        im = Image.new("RGBA", (bw + 12, bh + 14), (0, 0, 0, 0))
        sh = D.rrect_sprite(bw, bh, 30, SKETCH_INK)
        im.paste(sh, (10, 12), sh)
        bar = D.rrect_sprite(bw, bh, 30, PURPLE, outline=SKETCH_INK, ow=4)
        im.paste(bar, (0, 0), bar)
        sp = R.tsprite(s["text"], "Bold", s.get("size", 42), WHITE)
        im.paste(sp, (44 - 8, (bh - sp.height) // 2 + 2), sp)
        d = ImageDraw.Draw(im)
        cx, cy = bw - 56, bh // 2
        d.line([(cx - 10, cy - 18), (cx + 8, cy), (cx - 10, cy + 18)], fill=WHITE, width=7, joint="curve")
        return im
    sp = cached(("ctabar", s["text"], bw, bh), mk)
    ph = ((t - s["at"]) % 3.0) / 3.0
    pulse = 1 + 0.025 * math.sin(math.pi * min(1, ph / 0.25)) if ph < 0.25 else 1.0
    yy = s.get("y", 1585) + (1 - R.eo3(R.prog(t, s["at"], 0.4))) * 200
    R.paste_c(fr, sp, s.get("x", 480), yy, a=a, s=pulse)


def s_bigtick(fr, t, s):
    """Big purple circle with a hand-drawn white tick (payoff beat)."""
    a = fade(t, s["at"], s["until"], 0.0, 0.25)
    p = R.prog(t, s["at"], 0.4)
    if p <= 0:
        return
    d = s.get("d", 220)
    def mk():
        im = Image.new("RGBA", (d + 14, d + 14), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([10, 12, d + 10, d + 12], fill=SKETCH_INK + (255,))
        dr.ellipse([0, 0, d, d], fill=PURPLE + (255,), outline=SKETCH_INK + (255,), width=6)
        return im
    circ = cached(("bigtick", d), mk)
    sc = max(0.01, 0.5 + 0.5 * R.back(p, 2.4)) if p < 1 else 1.0
    x, y = s.get("x", W / 2), s.get("y", 700)
    R.paste_c(fr, circ, x, y, a=a, s=sc)
    if p >= 1 and a > 0.5:
        draw_tick(fr, x - 2, y + 4, d * 0.62, R.eo3(R.prog(t, s["at"] + 0.3, 0.4)), color=WHITE, width=int(d * 0.09))


# ------------------------------------------------------------------ living sketch (added 10 Dec 2026)
# The owner wants the illustrations to MOVE like a sketch, not sit as pictures: each scene draws itself in (ink lines
# appear along an organic sweep, then the purple wash floods in), then the ElevenLabs-animated clip of that drawing plays,
# with an 8 fps "line boil" wobble the whole time, multiplied onto the paper so the white of the drawing is the paper.
import cv2
import sketchbook as SK

ANIM_DIR = os.path.join(ILLUS_DIR, "anim")


def _sketch_src(path):
    return path if os.path.isabs(path) else os.path.join(ILLUS_DIR, path)


def _content_box(rgb, margin=24):
    m = (rgb.min(axis=2) < 225).astype(np.uint8)
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return 0, 0, rgb.shape[1], rgb.shape[0]
    x0, x1 = max(0, xs.min() - margin), min(rgb.shape[1], xs.max() + margin)
    y0, y1 = max(0, ys.min() - margin), min(rgb.shape[0], ys.max() + margin)
    return x0, y0, x1, y1


def _whiten(rgb):
    """Push near-white to pure white so video compression noise vanishes when multiplied onto the paper."""
    out = rgb.astype(np.int16)
    lum = out.min(axis=2, keepdims=True)   # only pixels light in EVERY channel (paper), never saturated purple
    lift = np.clip((lum - 205) * 6, 0, 255)
    out = out + lift * (255 - out) // 255
    return np.clip(out, 0, 255).astype(np.uint8)


def sketch_frames(s):
    """Decoded RGB frames (list of uint8 arrays) for a sketchanim scene, cropped to the drawing and scaled to width w.
    Frame 0 is the still illustration (or the first video frame). Video is decoded already cropped and scaled."""
    key = ("sketchframes", s.get("image"), s.get("video"), int(s.get("w", 900)))
    def mk():
        img = np.asarray(Image.open(_sketch_src(s["image"])).convert("RGB")) if s.get("image") else None
        w = int(s.get("w", 900))
        if not s.get("video"):
            x0, y0, x1, y1 = _content_box(img)
            h = max(2, int(round((y1 - y0) * w / (x1 - x0))))
            return [_whiten(cv2.resize(np.ascontiguousarray(img[y0:y1, x0:x1]), (w, h), interpolation=cv2.INTER_AREA))]
        vp = s["video"] if os.path.isabs(s["video"]) else os.path.join(ANIM_DIR, s["video"])
        info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                               "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", vp], capture_output=True, text=True).stdout.split()
        vw, vh, dur = int(info[0]), int(info[1]), float(info[2])
        def grab(ts):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ts:.3f}", "-i", vp, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True).stdout
            return np.frombuffer(raw, np.uint8).reshape(vh, vw, 3)
        samples = [grab(0.0)] + [grab(dur * k) for k in (0.33, 0.66, 0.95)]
        if img is not None:
            img = np.asarray(Image.fromarray(img).resize((vw, vh), Image.LANCZOS))
        boxes = [_content_box(a) for a in samples + ([img] if img is not None else [])]
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        x0, y0 = x0 - x0 % 2, y0 - y0 % 2
        cw, ch = (x1 - x0) - (x1 - x0) % 2, (y1 - y0) - (y1 - y0) % 2
        h = max(2, int(round(ch * w / cw)))
        h -= h % 2
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", vp, "-vf", f"fps={FPS},crop={cw}:{ch}:{x0}:{y0},scale={w}:{h}:flags=area",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        vid = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
        first = img if img is not None else samples[0]
        frames = [_whiten(cv2.resize(np.ascontiguousarray(first[y0:y0 + ch, x0:x0 + cw]), (w, h), interpolation=cv2.INTER_AREA))]
        frames += [_whiten(f) for f in vid[1:]]
        return frames
    return cached(key, mk)


def sketch_reveal_maps(s):
    """Ink mask + organic reveal order field for the draw-on, and three boil displacement maps."""
    key = ("sketchmaps", s.get("image"), s.get("video"), int(s.get("w", 900)))
    def mk():
        f0 = sketch_frames(s)[0]
        h, w = f0.shape[:2]
        lum = f0.astype(np.float32).mean(axis=2)
        ink = (lum < 95).astype(np.float32)
        ink = cv2.GaussianBlur(ink, (3, 3), 0)
        rng = np.random.default_rng(7)
        noise = cv2.resize(rng.random((max(2, h // 60), max(2, w // 60))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        order = s.get("draw_from", "left")
        if order == "centre":
            base = np.hypot((xx - w / 2) / w, (yy - h / 2) / h) * 1.4
        elif order == "top":
            base = yy / h
        else:
            base = xx / w * 0.75 + yy / h * 0.25
        field = 0.82 * base + 0.18 * noise
        field = (field - field.min()) / (field.max() - field.min() + 1e-6)
        boils = []
        for k in range(3):
            r = np.random.default_rng(100 + k)
            amp = s.get("boil_px", 1.6)
            dx = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 9) * amp * 9
            dy = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 9) * amp * 9
            boils.append(((xx + dx).astype(np.float32), (yy + dy).astype(np.float32)))
        return ink, field, boils
    return cached(key, mk)


def s_sketchanim(fr, t, s):
    """Living sketch: draw-on reveal, then the animated clip (if any), with line boil, multiplied onto the paper.
    Keys: image (file in assets/illustrations), video (file in assets/illustrations/anim), x, y (centre), w,
    draw_on (s, default 1.2), draw_from left|top|centre, video_at (default at+draw_on), video_speed, boil (true),
    enter none|left|right|up, exit left|right|fade."""
    frames = sketch_frames(s)
    ink, field, boils = sketch_reveal_maps(s)
    don = s.get("draw_on", 1.2)
    lt = t - s["at"]
    vat = s.get("video_at", s["at"] + don)
    if len(frames) > 1 and t >= vat:
        k = int((t - vat) * FPS * s.get("video_speed", 1.0))
        if s.get("loop"):
            n = len(frames) - 1
            k = k % (2 * n) if n > 0 else 0
            k = k if k < n else 2 * n - k
        img = frames[min(1 + k, len(frames) - 1)] if k > 0 else frames[0]
    else:
        img = frames[0]
    if lt < don:   # draw-on: lines first, then the colour wash
        p = R.clamp(lt / don)
        line_p = R.clamp(p / 0.72)
        wash = R.eo3(R.clamp((p - 0.6) / 0.4))
        vis = np.clip((line_p * 1.08 - field) / 0.04, 0, 1) * ink
        white = np.float32(255)
        base = white + (img.astype(np.float32) - white) * wash
        out = base + (img.astype(np.float32) - base) * vis[..., None]
        img = np.clip(out, 0, 255).astype(np.uint8)
    if s.get("boil", True):
        mx, my = boils[int(t * 8) % 3]
        img = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    # placement + enter/exit motion
    h, w = img.shape[:2]
    x, y = s.get("x", W / 2), s.get("y", 960)
    pin = R.eo3(R.prog(t, s["at"], 0.45)) if s.get("enter", "none") != "none" else 1.0
    en = s.get("enter", "none")
    if en == "left":
        x -= (1 - pin) * 1200
    elif en == "right":
        x += (1 - pin) * 1200
    elif en == "up":
        y += (1 - pin) * 800
    q = R.prog(t, s["until"] - 0.35, 0.35)
    ex = s.get("exit", "fade")
    fade_k = 0.0
    if ex == "left":
        x -= q * q * 1300
    elif ex == "right":
        x += q * q * 1300
    else:
        fade_k = q
    if fade_k > 0:
        img = (img.astype(np.float32) + (255 - img.astype(np.float32)) * fade_k).astype(np.uint8)
    # multiply onto the frame (white = paper shows through)
    X0, Y0 = int(round(x - w / 2)), int(round(y - h / 2))
    ax0, ay0, ax1, ay1 = max(0, X0), max(0, Y0), min(W, X0 + w), min(H, Y0 + h)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    bg = np.asarray(fr)
    region = bg[ay0:ay1, ax0:ax1]
    spr = img[ay0 - Y0:ay1 - Y0, ax0 - X0:ax1 - X0]
    mixed = cv2.multiply(region, spr, scale=1.0 / 255)
    fr.paste(Image.fromarray(mixed), (ax0, ay0))


# ------------------------------------------------------------------ looks (added 10 Dec 2026)
# The owner wants George to VARY THE LOOK of Reels, like the competitor Reels he shared:
#   "sketch"  - footage turned into a purple-ink illustration on pale lilac paper (like the hand-drawn "short version" ad)
#   "bright"  - natural, bright, undimmed footage with dark ink text (like the "Still waiting on a KYC check?" ad)
#   default   - cinematic: darkened footage with white text (the original George look)
SKETCH_PAPER = (240, 234, 255)
SKETCH_INK = (37, 10, 100)
SKETCH_FILL = (196, 170, 250)


def _wash_mask(strength, y0=0.50, y1=0.64):
    def mk():
        col = np.ones(H)
        yy = np.arange(H) / H
        col = np.clip((y1 - yy) / (y1 - y0), 0, 1) * strength
        m = (np.repeat(col[:, None], W, axis=1) * 255).astype(np.uint8)
        return Image.fromarray(m, "L")
    return cached(("wash", round(strength, 2), y0, y1), mk)


def sketch_look(fr):
    small = fr.resize((W // 2, H // 2), Image.BILINEAR)
    g = np.asarray(ImageOps.grayscale(small).filter(ImageFilter.MedianFilter(3))).astype(np.float32)
    bl = np.asarray(Image.fromarray((255 - g).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4))).astype(np.float32)
    dodge = np.clip(g * 255.0 / (256.0 - bl), 0, 255)
    d = np.clip((dodge - 150.0) / 90.0, 0, 1) ** 2.2
    shade = (g < 70).astype(np.float32) * 0.45
    out = np.empty(g.shape + (3,), np.float32)
    for c in range(3):
        base = SKETCH_PAPER[c] * (1 - shade) + SKETCH_FILL[c] * shade
        out[..., c] = SKETCH_INK[c] + (base - SKETCH_INK[c]) * d
    return Image.fromarray(out.astype(np.uint8)).resize((W, H), Image.BICUBIC)


def bright_look(fr):
    fr = ImageEnhance.Brightness(fr).enhance(1.07)
    fr = ImageEnhance.Contrast(fr).enhance(1.04)
    warm = Image.new("RGB", (W, H), (255, 236, 214))
    return Image.blend(fr, warm, 0.06)


def apply_look(fr, shot):
    look = shot.get("look")
    if look == "sketch":
        fr = sketch_look(fr)
        wcol, wdef = SKETCH_PAPER, 0.85
    elif look == "bright":
        fr = bright_look(fr)
        wcol, wdef = (250, 244, 236), 0.0
    else:
        return fr
    ws = shot.get("wash", wdef)
    if ws:
        y0, y1 = shot.get("wash_y", [0.50, 0.64])
        fr.paste(Image.new("RGB", (W, H), wcol), (0, 0), _wash_mask(ws, y0, y1))
    return fr


def compose(src, t, u, shot, ctx):
    lt = t - shot["start"]
    z0, z1 = shot.get("zoom", [1.0, 1.06])
    z = z0 + (z1 - z0) * R.eio(u)
    if shot.get("punch", True) and shot["start"] > 0:
        z *= 1 + 0.10 * (1 - R.eo3(R.clamp(lt / 0.32)))
    dx, dy = shake_off(t, ctx)
    light = shot.get("bg") in ("light", "paper", "sketchbook")
    if light:
        fr = (SK.paper_bg() if shot.get("bg") == "sketchbook" else paper_bg() if shot.get("bg") == "paper" else light_bg()).copy()
        if shot.get("doodles"):
            doodles(fr, t, avoid_top=shot.get("bg") == "paper")
        if dx or dy:
            fr = fr.transform((W, H), Image.AFFINE, (1, 0, -dx, 0, 1, -dy), resample=Image.BILINEAR, fillcolor=PAPER_BG if shot.get("bg") == "paper" else LIGHT_BG)
    else:
        ww, hh = SW / z, SH / z
        cx, cy = SW / 2 + dx * SW / W / z, SH / 2 + dy * SH / H / z
        cx = min(max(cx, ww / 2), SW - ww / 2)      # keep the crop inside the frame when a shake lands on zoom ~1.0
        cy = min(max(cy, hh / 2), SH - hh / 2)
        box = (cx - ww / 2, cy - hh / 2, cx + ww / 2, cy + hh / 2)
        fr = src.resize((W, H), Image.BICUBIC, box=box)
    looked = (not light) and shot.get("look") in ("sketch", "bright")
    if looked:
        fr = apply_look(fr, shot)
        if shot.get("doodles"):
            doodles(fr, t)
    blur = None if light else shot.get("blur")
    if blur:
        k = R.eo3(R.prog(t, blur, 0.4))
        fr = D.blurred_dark(fr, k) if not looked else Image.blend(fr.filter(ImageFilter.GaussianBlur(14 * k)), Image.new("RGB", (W, H), SKETCH_PAPER if shot.get("look") == "sketch" else (250, 244, 236)), 0.55 * k)
    if not light and not looked:
        g = D.grad_overlay()
        fr.paste(g, (0, 0), g)
    dim = 0.0
    for s in ctx.scenes:
        if s["kind"] in ("ev", "reality", "big", "swipe", "quiz") and s["at"] - 0.01 <= t <= s["until"] + 0.01:
            dim = max(dim, s.get("dim", 0.5 if s["kind"] == "quiz" else 0.42 if s["kind"] == "swipe" else 0.28) * fade(t, s["at"], s["until"], 0.15 if s["at"] > 0 else 0, 0.15))
    if dim > 0 and not light and not looked:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (14, 6, 28)), dim)
    if ctx.spec.get("tag_from", 0) <= t < ctx.spec.get("tag_until", 99):
        tag = D.spr("AML SMART GUARD", "Bold", 26, WHITE, spacing=8)
        R.paste_c(fr, D.rrect_sprite(tag.width + 40, 50, 25, DEEP if light else (18, 8, 36), alpha=230 if light else 140), W / 2, 280)
        R.paste_c(fr, tag, W / 2, 280, a=0.95)
    for s in ctx.scenes:
        if not (s["at"] - 0.01 <= t <= s["until"] + 0.01):
            continue
        k = s["kind"]
        if k == "ev":
            s_ev(fr, t, s)
        elif k == "reality":
            s_reality(fr, t, s)
        elif k == "big":
            s_big(fr, t, s)
        elif k == "poll":
            s_poll(fr, t, s, ctx)
        elif k == "end":
            s_end(fr, t, s)
        elif k == "check":
            s_check(fr, t, s)
        elif k == "score":
            s_score(fr, t, s)
        elif k == "spec":
            s_spec(fr, t, s)
        elif k == "checklist":
            s_checklist(fr, t, s)
        elif k == "chips":
            s_chips(fr, t, s)
        elif k == "status":
            s_status(fr, t, s)
        elif k == "ctapill":
            s_ctapill(fr, t, s)
        elif k == "partner":
            s_partner(fr, t, s)
        elif k == "partnerbadge":
            s_partnerbadge(fr, t, s)
        elif k == "swipe":
            s_swipe(fr, t, s)
        elif k == "quiz":
            s_quiz(fr, t, s)
        elif k == "rounds":
            s_rounds(fr, t, s)
        elif k == "illus":
            s_illus(fr, t, s)
        elif k == "sketchanim":
            s_sketchanim(fr, t, s)
        elif k in ("hand", "stroke", "doodle", "tapenote", "logo", "kicker", "partnerpill"):
            if k == "logo":
                res = SK.draw_logo(fr, t, s)
            elif k == "kicker":
                res = SK.draw_kicker(fr, t, s)
            elif k == "partnerpill":
                res = SK.draw_partner_pill(fr, t, s)
            elif k == "hand":
                res = SK.draw_hand(fr, t, s)
            elif k == "stroke":
                res = SK.draw_stroke(fr, t, s)
            elif k == "doodle":
                res = SK.draw_doodle(fr, t, s)
            else:
                res = SK.draw_tape_note(fr, t, s, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "lexisnexis_risk_solutions_logo.png"))
            if res is not fr:
                fr.paste(res)
        elif k == "title":
            s_title(fr, t, s)
        elif k == "ctabar":
            pass   # drawn last, on top of everything
        elif k == "bigtick":
            s_bigtick(fr, t, s)
        elif k == "big" and s.get("confetti_at"):
            pass
    for s in ctx.scenes:
        if s["kind"] == "ctabar" and s["at"] - 0.01 <= t <= s["until"] + 0.01:
            s_ctabar(fr, t, s)
    for fl in ctx.spec.get("flashes", []):
        p = R.prog(t, fl, 0.28)
        if 0 < p < 1:
            fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), 0.85 * (1 - p) ** 1.5)
    return fr


# ------------------------------------------------------------------ footage (reuses design_reel decoding)
def render_shot(args):
    i, spec_path, out = args
    spec, base = D.load(spec_path)
    ctx = Ctx(spec, base)
    shot = ctx.shots[i]
    n = shot["n1"] - shot["n0"]
    fsz = SW * SH * 3
    light = shot.get("bg") in ("light", "paper", "sketchbook")
    dec = None if light else subprocess.Popen(D.src_cmd(shot, ctx, n), stdout=subprocess.PIPE, bufsize=fsz * 2)
    tmp = out + ".tmp.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", "-r", str(FPS), "-g", "30", "-an", "-f", "mp4", tmp], stdin=subprocess.PIPE)
    last = None
    for f in range(n):
        if light:
            src = None
        else:
            raw = dec.stdout.read(fsz)
            if len(raw) < fsz:
                raw = last
                if raw is None:
                    raise RuntimeError(f"no frames decoded for shot {i} ({shot['clip']})")
            last = raw
            src = Image.frombuffer("RGB", (SW, SH), raw, "raw", "RGB", 0, 1)
        t = (shot["n0"] + f) / FPS
        enc.stdin.write(compose(src, t, f / max(1, n - 1), shot, ctx).tobytes())
    enc.stdin.close()
    enc.wait()
    if dec:
        dec.stdout.close()
        dec.wait()
    os.rename(tmp, out)
    return out


# ------------------------------------------------------------------ audio: music bed + sound effects
SR = 48000


def music_bed(ctx):
    m = ctx.spec.get("music", {})
    bpm = m.get("bpm", 118)
    beat = 60.0 / bpm
    n = int(ctx.total * SR) + SR
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(3)
    drop, calm0, calm1, stop = m.get("drop", 2.5), m.get("calm_from", 99), m.get("calm_until", 99), m.get("stop", ctx.total)

    def add(t, sig, g):
        i = int(t * SR)
        if 0 <= i < n:
            sig = sig[: n - i]
            out[i:i + len(sig)] += sig * g

    def kick():
        d = int(0.32 * SR)
        x = np.arange(d) / SR
        f = 48 + 90 * np.exp(-x * 28)
        ph = 2 * np.pi * np.cumsum(f) / SR
        return (np.sin(ph) * np.exp(-x * 9)).astype(np.float32)

    def hat(d=0.05):
        m_ = int(d * SR)
        z = rng.standard_normal(m_).astype(np.float32)
        z = z - np.concatenate([[0], z[:-1]])          # crude high-pass
        return z * np.exp(-np.arange(m_) / (0.012 * SR)).astype(np.float32) * 0.5

    def clap():
        m_ = int(0.16 * SR)
        z = rng.standard_normal(m_).astype(np.float32)
        z = z - np.concatenate([[0], z[:-1]])
        env = np.exp(-np.arange(m_) / (0.035 * SR))
        for o in (0.0, 0.012, 0.024):
            env[int(o * SR):] += 0.0
        return z * env.astype(np.float32) * 0.6

    def tone(freq, d, kind="bass"):
        m_ = int(d * SR)
        x = np.arange(m_) / SR
        if kind == "bass":
            s = np.sin(2 * np.pi * freq * x) + 0.35 * np.sin(2 * np.pi * 2 * freq * x)
            env = np.minimum(1, x / 0.01) * np.exp(-x * 3.0)
            return np.tanh(1.6 * s * env).astype(np.float32)
        s = sum(np.sin(2 * np.pi * freq * k * x * (1 + 0.003 * k)) / k for k in range(1, 5))
        env = np.minimum(1, x / 0.08) * np.exp(-x * 1.4)
        return (s * env).astype(np.float32)

    # A minor: Am - F - C - G (one bar each)
    roots = [110.0, 87.31, 130.81, 98.0]
    chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]
    nb = int(ctx.total / beat) + 2
    for b in range(nb):
        t = b * beat
        if t >= stop:
            break
        bar, pos = b // 4, b % 4
        calm = calm0 <= t < calm1
        full = t >= drop - 0.01 and not calm
        if full:
            add(t, kick(), 0.95)
            if pos in (1, 3):
                add(t, clap(), 0.45)
        for e in (0, 0.5):
            if full or t < drop:
                add(t + e * beat, hat(), 0.22 if full else 0.12)
        r = roots[bar % 4]
        if full or calm:
            for e in (0, 0.5):
                add(t + e * beat, tone(r, beat * 0.48), 0.30 if full else 0.18)
        if pos == 0:
            for f in chords[bar % 4]:
                add(t, tone(f, beat * 4, "pad"), 0.05)
    # riser into the drop
    rd = 1.2
    m_ = int(rd * SR)
    x = np.arange(m_) / SR
    z = rng.standard_normal(m_).astype(np.float32)
    ys = np.zeros(m_, np.float32)
    a = 0.02 + 0.5 * (x / rd) ** 2
    for k in range(1, m_):
        ys[k] = ys[k - 1] + a[k] * (z[k] - ys[k - 1])
    add(drop - rd, ys * (x / rd) ** 2, 0.5)
    return out


def sfx(ctx):
    n = int(ctx.total * SR) + SR
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(7)

    def add(t, sig, g):
        i = int(t * SR)
        if 0 <= i < n:
            sig = sig[: n - i]
            out[i:i + len(sig)] += sig * g

    def whoosh(d=0.28):
        m_ = int(d * SR)
        x = np.linspace(0, 1, m_, dtype=np.float32)
        z = rng.standard_normal(m_).astype(np.float32)
        y = np.zeros(m_, np.float32)
        a = 0.04 + 0.35 * x
        for k in range(1, m_):
            y[k] = y[k - 1] + a[k] * (z[k] - y[k - 1])
        return y * np.sin(np.pi * x) ** 2

    def pop(f=620, d=0.14):
        m_ = int(d * SR)
        x = np.arange(m_, dtype=np.float32) / SR
        return (np.sin(2 * np.pi * f * (1 + 0.5 * np.exp(-x * 40)) * x) * np.exp(-x * 32)).astype(np.float32)

    def thud():
        m_ = int(0.5 * SR)
        x = np.arange(m_) / SR
        f = 40 + 120 * np.exp(-x * 30)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x * 7)
        z = rng.standard_normal(m_) * np.exp(-x * 40) * 0.4
        return np.tanh(2.2 * (s + z)).astype(np.float32)

    def tick():
        m_ = int(0.012 * SR)
        return (rng.standard_normal(m_) * np.exp(-np.arange(m_) / (0.003 * SR))).astype(np.float32)

    def ding(d=0.8):
        m_ = int(d * SR)
        x = np.arange(m_, dtype=np.float32) / SR
        return ((np.sin(2 * np.pi * 1318 * x) + 0.5 * np.sin(2 * np.pi * 1975 * x)) * np.exp(-x * 5.5)).astype(np.float32)

    w = whoosh()
    for c in ctx.cuts:
        add(c - 0.16, w, 0.5)
    for f in ctx.spec.get("flashes", []):
        add(f, thud(), 0.9)
    for s in ctx.scenes:
        if s["kind"] == "reality":
            for i, it in enumerate(s.get("items", [])):
                add(it[0], pop(560 + 70 * i), 0.8)
        if s["kind"] == "poll":
            add(s["box_at"] + 0.08, pop(480), 0.7)
            for k in range(len(s["word"])):
                add(s["type_at"] + (s["type_until"] - s["type_at"] - 0.1) * k / len(s["word"]), tick(), 0.6)
            add(s["post_at"], pop(880, 0.1), 0.9)
            add(s["post_at"] + 0.1, ding(), 0.55)
        if s["kind"] == "check":
            for st in s["steps"]:
                add(st["at"], whoosh(0.2), 0.35)
                if "tap_at" in st:
                    add(st["tap_at"], pop(760, 0.09), 0.85)
        if s["kind"] == "checklist":
            for i, it in enumerate(s["items"]):
                add(it[0], pop(520 + 50 * i, 0.1), 0.75)
                add(it[1], tick(), 0.9)
                add(it[1] + 0.05, pop(900, 0.08), 0.6)
        if s["kind"] == "chips":
            for i, (ti, _) in enumerate(s["items"]):
                add(ti, pop(640 + 40 * i, 0.1), 0.85)
        if s["kind"] == "status":
            for at, name in s["states"]:
                if at > s["at"]:
                    add(at, ding(0.5) if name != "pending" else whoosh(0.2), 0.55)
        if s["kind"] == "spec":
            for i, (ti, _) in enumerate(s["rows"]):
                add(ti, pop(600 + 60 * i, 0.1), 0.85)
        if s["kind"] == "big" and s.get("confetti_at"):
            add(s["confetti_at"], ding(), 0.7)
            add(s["confetti_at"], whoosh(0.35), 0.5)
        if s["kind"] == "partner":
            add(s["at"] + 0.05, pop(520), 0.8)
            add(s["at"] + 0.35, pop(820, 0.1), 0.8)
        if s["kind"] == "partnerbadge":
            add(s["at"], pop(700, 0.1), 0.8)
        if s["kind"] == "score" and s.get("text"):
            add(s["at"] + 0.05, pop(520), 0.8)
            add(s["at"] + 0.35, pop(820, 0.1), 0.8)
        if s["kind"] == "score" and not s.get("text"):
            add(s["at"] + 0.05, pop(520), 0.8)
            for k in range(min(30, s["to"] - s["from"])):
                add(s["at"] + 0.3 + s.get("count_dur", 1.0) * (k + 1) / max(1, min(30, s["to"] - s["from"])), tick(), 0.7)
            add(s.get("confetti_at", s["at"] + 1.3), ding(), 0.7)
            add(s.get("confetti_at", s["at"] + 1.3), whoosh(0.35), 0.5)
        if s["kind"] == "end":
            add(s["at"] + 0.05, pop(700), 0.8)
            add(s["logo_at"], ding(), 0.6)
        if s["kind"] == "swipe":
            for c in s["cards"]:
                add(c["at"], whoosh(0.24), 0.55)
                add(c["at"] + 0.3, pop(520, 0.1), 0.6)
                t0, t1 = c.get("timer_at", c["at"] + 0.4), c["decide_at"]
                nn = max(1, int(s.get("count", 3)))
                for k in range(nn):
                    add(t0 + k * (t1 - t0) / nn, pop(980, 0.07), 0.55)
                    add(t0 + k * (t1 - t0) / nn, tick(), 0.8)
                add(t1, thud(), 0.75 if c["verdict"] == "flag" else 0.4)
                add(t1 + 0.02, ding(0.5) if c["verdict"] == "fine" else pop(300, 0.2), 0.6)
                add(c["out_at"], whoosh(0.3), 0.6)
        if s["kind"] == "quiz":
            nn = max(1, int(s.get("count", 3)))
            for k in range(nn):
                add(s["timer_at"] + k * (s["reveal_at"] - s["timer_at"]) / nn, pop(980, 0.07), 0.55)
                add(s["timer_at"] + k * (s["reveal_at"] - s["timer_at"]) / nn, tick(), 0.8)
            for i in range(len(s["options"])):
                add(s["at"] + 0.25 + i * 0.12, pop(560 + 60 * i, 0.09), 0.6)
            add(s["reveal_at"], ding(), 0.7)
            add(s["reveal_at"], thud(), 0.45)
        if s["kind"] == "illus":
            add(s["at"], whoosh(0.3), 0.45)
        if s["kind"] in ("hand", "stroke", "doodle"):
            dur = s.get("write", 0.9) if s["kind"] == "hand" else s.get("dur", 0.5 if s["kind"] == "stroke" else 0.7)
            for k in range(max(1, int(dur / 0.07))):
                add(s["at"] + k * 0.07, tick(), 0.10 + 0.05 * (k % 3))
        if s["kind"] == "sketchanim":
            add(s["at"], whoosh(0.3), 0.35)
            dn = s.get("draw_on", 1.2)
            for k in range(int(dn / 0.09)):   # pencil scratching while it draws
                add(s["at"] + k * 0.09, tick(), 0.12 + 0.06 * (k % 3))
        if s["kind"] == "bigtick":
            add(s["at"], pop(620, 0.12), 0.7)
            add(s["at"] + 0.3, ding(), 0.6)
        if s["kind"] == "rounds":
            for m in s["marks"][1:]:
                add(m, pop(760, 0.09), 0.6)
        if s["kind"] == "ev" and "strike_at" in s:
            add(s["strike_at"], whoosh(0.22), 0.6)
    return out


def build_audio(ctx, wd, out):
    mus, fx = music_bed(ctx), sfx(ctx)
    mix = np.tanh(mus * 0.55 * 0.9) * 0.55 + np.tanh(fx * 0.9) * 0.45
    tot = ctx.total
    raw = os.path.join(wd, "mix.wav")
    with wave.open(raw, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
                    f"afade=t=out:st={tot - 0.6:.2f}:d=0.6,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad=whole_dur={tot:.3f},atrim=0:{tot:.3f}",
                    "-ac", "2", "-c:a", "aac", "-b:a", "192k", out], check=True)


# ------------------------------------------------------------------ commands
def cmd_frames(spec_path, times):
    spec, base = D.load(spec_path)
    ctx = Ctx(spec, base)
    wd = os.path.join(base, "work")
    os.makedirs(wd, exist_ok=True)
    for t in times:
        f = int(round(t * FPS))
        shot = next((s for s in ctx.shots if s["n0"] <= f < s["n1"]), ctx.shots[-1])
        local = (f - shot["n0"]) / FPS
        if shot.get("bg") in ("light", "paper", "sketchbook"):
            src = None
        else:
            raw = subprocess.run(D.src_cmd(shot, ctx, 1, t0=local, one=True), capture_output=True).stdout
            src = Image.frombuffer("RGB", (SW, SH), raw, "raw", "RGB", 0, 1)
        fr = compose(src, f / FPS, (f - shot["n0"]) / max(1, shot["n1"] - shot["n0"] - 1), shot, ctx)
        p = os.path.join(wd, f"v_{t:06.2f}.png")
        fr.save(p)
        print("saved", p)


def cmd_render(spec_path):
    spec, base = D.load(spec_path)
    ctx = Ctx(spec, base)
    wd = os.path.join(base, "work")
    if os.path.isdir(wd):
        shutil.rmtree(wd)
    os.makedirs(wd)
    for s in ctx.shots:
        if s.get("bg"):
            continue
        path = os.path.join(base, spec.get("clips_dir", "clips"), s["clip"])
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                 capture_output=True, text=True).stdout.strip() or 0)
        if s["src0"] + (s["n1"] - s["n0"]) / FPS > d - 0.05:
            print(f"WARNING: {s['clip']} too short for its slot")
    jobs = [(i, os.path.abspath(spec_path), os.path.join(wd, f"shot{i:02d}.mp4")) for i in range(len(ctx.shots))]
    with Pool(min(4, os.cpu_count() or 2)) as pool:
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
    if cmd == "frames":
        cmd_frames(sys.argv[2], [float(x) for x in sys.argv[3:]])
    elif cmd == "render":
        cmd_render(sys.argv[2])
    else:
        sys.exit(__doc__)
