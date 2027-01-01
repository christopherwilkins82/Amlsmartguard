#!/usr/bin/env python3
"""Build graphics for the AMLSG AI news presenter Reel (1080x1920)."""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, "/home/claude/amlsmartguard/tools")
import post_engine as PE

W, H = 1080, 1920
OUT = "/home/claude/anchor/gfx"
os.makedirs(OUT, exist_ok=True)
PURP = (134, 56, 236)
DEEP = (40, 12, 108)
LILAC = (204, 165, 255)
WHITE = (255, 255, 255)
RED = (230, 45, 60)
f = PE.font


def pill(d, x, y, text, size, fg, bg, dot=None, pad=22):
    fo = f(size, 700)
    tw = sum(d.textlength(c, font=fo) + 0.08 * size for c in text)
    dw = size * 0.9 if dot else 0
    h = size + 26
    d.rounded_rectangle([x, y, x + tw + pad * 2 + dw, y + h], radius=10, fill=bg)
    if dot:
        r = size * 0.28
        d.ellipse([x + pad, y + h / 2 - r, x + pad + 2 * r, y + h / 2 + r], fill=dot)
    PE.tracked(d, (x + pad + dw, y + 12), text, fo, fg, 0.08)
    return tw + pad * 2 + dw


def lower_third(d, y, small, big):
    # small white strip with kicker, then purple headline bar
    fo_s = f(26, 650)
    fo_b = f(50, 800)
    sw = sum(d.textlength(c, font=fo_s) + 0.1 * 26 for c in small) + 44
    d.rectangle([40, y, 40 + sw, y + 48], fill=WHITE)
    d.rectangle([40, y, 50, y + 48], fill=PURP)
    PE.tracked(d, (66, y + 10), small, fo_s, DEEP, 0.1)
    bw = d.textlength(big, font=fo_b) + 60
    d.rectangle([40, y + 48, 40 + bw, y + 48 + 80], fill=DEEP)
    d.rectangle([40, y + 48 + 76, 40 + bw, y + 48 + 80], fill=PURP)
    d.text((70, y + 48 + 40), big, font=fo_b, fill=WHITE, anchor="lm")


def logo_small(img):
    lg = Image.open("/home/claude/amlsmartguard/assets/logo_white.png").convert("RGBA")
    h = 40
    lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS)
    # soft dark backing for legibility
    back = Image.new("RGBA", (lg.width + 36, h + 28), (20, 8, 50, 150))
    bm = Image.new("L", back.size, 0)
    ImageDraw.Draw(bm).rounded_rectangle([0, 0, back.width - 1, back.height - 1], radius=14, fill=255)
    img.paste(back, (36, 132), bm)
    img.paste(lg, (54, 146), lg)


def overlay(tag, tagdot, small, big, name):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    logo_small(img)
    d.text((40, 212), "AI-generated presenter", font=f(22, 500), fill=(255, 255, 255, 210))
    pill(d, W - 330 if tag == "BREAKING NEWS" else W - 190, 140, tag, 28, WHITE, RED, dot=tagdot)
    lower_third(d, 1170, small, big)
    img.save(f"{OUT}/{name}.png")


def ticker():
    items = ["AML SMART GUARD", "CLIENT ID CHECKS", "SANCTIONS, PEP AND ADVERSE MEDIA SCREENING",
             "ALERTS INVESTIGATED BY OUR OWN COMPLIANCE TEAM", "ONGOING MONITORING", "AUDIT-READY RECORDS",
             "24/7 SUPPORT", "ENABLED BY LEXISNEXIS RISK SOLUTIONS"]
    text = "   •   ".join(items) + "   •   "
    fo = f(30, 650)
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    tw = int(tmp.textlength(text, font=fo))
    strip = Image.new("RGBA", (tw * 2, 60), (20, 8, 60, 235))
    d = ImageDraw.Draw(strip)
    for k in range(2):
        d.text((k * tw, 30), text, font=fo, fill=WHITE, anchor="lm")
    strip.save(f"{OUT}/ticker.png")
    # fixed label box on the left of the ticker
    lab = Image.new("RGBA", (190, 60), PURP + (255,))
    ImageDraw.Draw(lab).text((95, 30), "AML NEWS", font=f(28, 800), fill=WHITE, anchor="mm")
    lab.save(f"{OUT}/ticker_label.png")
    return tw


def caption(text, name, hl=()):
    img = Image.new("RGBA", (W, 220), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fo = f(64, 820)
    words = text.upper().split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fo) > W - 140 and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    lines.append(cur)
    y = 110 - (len(lines) * 74) / 2
    for ln in lines:
        x = (W - d.textlength(ln, font=fo)) / 2
        for w in ln.split():
            col = LILAC if w.strip(".,'") in hl else WHITE
            d.text((x, y), w, font=fo, fill=col, stroke_width=6, stroke_fill=(15, 5, 35))
            x += d.textlength(w + " ", font=fo)
        y += 74
    img.save(f"{OUT}/{name}.png")


def timed(chunks, t0, t1):
    """Spread chunks over [t0,t1] by character length."""
    tot = sum(len(c) for c in chunks)
    out, t = [], t0
    for c in chunks:
        dt = (t1 - t0) * len(c) / tot
        out.append((c, round(t, 2), round(t + dt, 2)))
        t += dt
    return out


def main():
    overlay("BREAKING NEWS", None, "AML SMART GUARD NEWS DESK", "AML CHECKS, DONE FOR YOU", "ovA")
    overlay("LIVE", WHITE, "LIVE CROSS", "MORE THAN AML SOFTWARE", "ovR")
    tw = ticker()
    caps = {}
    A = timed(["Breaking news for Australian businesses", "now covered by AML laws.",
               "You don't have to do it all yourself.", "AML Smart Guard runs your client checks,",
               "and its own compliance team", "investigates the alerts.", "Let's cross to Claire."], 0.2, 12.35)
    R = [("Thanks. This is more", 0.9, 2.0), ("than AML software.", 2.0, 3.2), ("It's technology,", 3.2, 4.4),
         ("backed by a specialist compliance team.", 4.4, 6.9)] + \
        timed(["ID checks, screening,", "ongoing monitoring", "and audit-ready records,"], 7.0, 11.2) + \
        [("all in one place.", 11.4, 12.8)]
    hl = {"AML", "SMART", "GUARD", "COMPLIANCE", "TEAM", "SOFTWARE.", "ALERTS", "RECORDS", "CHECKS", "SPECIALIST"}
    for seg, lst in (("A", A), ("R", R)):
        caps[seg] = []
        for i, (c, a, b) in enumerate(lst):
            n = f"cap{seg}{i}"
            caption(c, n, hl)
            caps[seg].append([n, a, b])
    json.dump({"caps": caps, "ticker_w": tw}, open(f"{OUT}/timing.json", "w"), indent=1)

    # product section: comparison table reveal (uses the compare layout, purple)
    spec = {"style": "compare", "bg": "purple", "label": "Managed AML vs software-only",
            "headline": "More than just\n*AML software.*", "sub": "Technology backed by a specialist compliance team.",
            "rows": [{"text": "Identity verification", "left": True}, {"text": "Business verification tools", "left": True},
                     {"text": "Complex business investigations"}, {"text": "Alert investigation"},
                     {"text": "Transaction monitoring reviews"}, {"text": "Specialist compliance support"}]}
    PE.render_compare(spec, f"{OUT}/compare.png")
    cmp = Image.open(f"{OUT}/compare.png").convert("RGB")
    c0 = np.array(cmp.getpixel((5, 5)), float); c1 = np.array(cmp.getpixel((W - 5, cmp.height - 5)), float)
    yy, xx = np.mgrid[0:H, 0:W]
    tt = np.clip((xx / W) * 0.35 + (yy / H) * 0.65, 0, 1)[..., None]
    bg = Image.fromarray((c0 * (1 - tt) + c1 * tt).astype("uint8"))
    y0 = (H - cmp.height) // 2 - 60
    # feather the pasted card edges into the gradient
    fade = Image.new("L", (W, cmp.height), 255)
    fd = ImageDraw.Draw(fade)
    for k in range(80):
        a = int(255 * k / 80)
        fd.line([(0, k), (W, k)], fill=a); fd.line([(0, cmp.height - 1 - k), (W, cmp.height - 1 - k)], fill=a)
    fr = f"{OUT}/p"
    os.makedirs(fr, exist_ok=True)
    nf = 105  # 3.5 s
    for i in range(nf):
        t = i / 30
        k = min(1, t / 2.2)
        k = 1 - (1 - k) ** 3
        reveal = int(420 + (cmp.height - 420) * k)
        im = bg.copy()
        im.paste(cmp.crop((0, 0, W, reveal)), (0, y0), fade.crop((0, 0, W, reveal)))
        im.save(f"{fr}/{i:04d}.png")
    # end card
    img = Image.new("RGB", (W, H), DEEP)
    px = np.zeros((H, W, 3))
    yy, xx = np.mgrid[0:H, 0:W]
    t = (yy / H) * 0.7 + (xx / W) * 0.3
    top, bot = np.array([30, 8, 80]), np.array([110, 45, 210])
    px = top * (1 - t[..., None]) + bot * t[..., None]
    img = Image.fromarray(px.astype("uint8"))
    d = ImageDraw.Draw(img, "RGBA")
    lg = Image.open("/home/claude/amlsmartguard/assets/logo_white.png").convert("RGBA")
    lh = 110
    lg = lg.resize((int(lg.width * lh / lg.height), lh), Image.LANCZOS)
    img.paste(lg, ((W - lg.width) // 2, 520), lg)
    for i, (txt, sz, wt, col, y) in enumerate([
            ("One platform. One service. One solution.", 42, 500, (255, 255, 255, 230), 700),
            ("Book a free", 64, 700, WHITE, 860), ("15-minute AML check-in", 72, 800, LILAC, 940),
            ("amlsmartguard.com.au", 46, 600, WHITE, 1080)]):
        d.text((W / 2, y), txt, font=f(sz, wt), fill=col, anchor="mt")
    d.rounded_rectangle([150, 1060, W - 150, 1150], radius=45, outline=(255, 255, 255, 160), width=3)
    # Enabled by LexisNexis badge (white version), centred
    mark = Image.open("/home/claude/amlsmartguard/assets/lexisnexis_rs_white.png").convert("RGBA")
    mh = 50
    mark = mark.resize((int(mark.width * mh / mark.height), mh), Image.LANCZOS)
    fo = f(26, 500)
    tw2 = d.textlength("Enabled by", font=fo)
    bw = 30 + tw2 + 16 + mark.width + 30
    bx, by = (W - bw) / 2, 1250
    d.rounded_rectangle([bx, by, bx + bw, by + 84], radius=42, fill=(255, 255, 255, 20), outline=(255, 255, 255, 150), width=2)
    d.text((bx + 30, by + 42), "Enabled by", font=fo, fill=WHITE, anchor="lm")
    img.paste(mark, (int(bx + 30 + tw2 + 16), int(by + 17)), mark)
    d.text((W / 2, 1390), "AI-generated presenters. General information only.", font=f(22, 400), fill=(255, 255, 255, 170), anchor="mt")
    img.save(f"{OUT}/end.png")
    print("gfx done")


if __name__ == "__main__":
    main()
