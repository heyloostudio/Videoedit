#!/usr/bin/env python3
"""
Genera un video horizontal (1920x1080, 25 s) por cada tienda de stores.csv:
carrusel de fotos de Santa con movimiento + "PHOTOS CON SANTA / FREE",
nombre de la tienda, fecha y hora.

Uso:
    python3 make_santa_post.py                 # todas las tiendas
    python3 make_santa_post.py --only "Tienda 1"
    python3 make_santa_post.py --preview       # un PNG por tienda (rápido)

Fotos: pon las fotos de Santa (jpg/png) en ./photos.
Si una tienda tiene su propia carpeta ./photos/<nombre de tienda>/ se usan esas.
"""
import argparse
import csv
import math
import random
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "fonts"
W, H = 1920, 1080
FPS = 30
DURATION = 25.0
FRAMES = int(FPS * DURATION)

RED = (176, 18, 32)
RED_DARK = (110, 8, 18)
GREEN = (14, 82, 52)
GOLD = (243, 196, 82)
CREAM = (255, 248, 236)
WHITE = (255, 255, 255)

# Panel de fotos (izquierda)
PX, PY, PW, PH = 90, 110, 980, 860
BORDER = 18


def font(name, size, weight=None):
    f = ImageFont.truetype(str(FONTS / name), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- fotos
def load_photos(store):
    own = ROOT / "photos" / store
    folder = own if own.is_dir() else ROOT / "photos"
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in exts) if folder.is_dir() else []
    imgs = []
    for p in files:
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        imgs.append(cover(im, int(PW * 1.18), int(PH * 1.18)))
    if not imgs:
        imgs = placeholder_photos()
        print("  (sin fotos en ./photos — usando marcadores de posición)")
    return imgs


def cover(im, w, h):
    r = max(w / im.width, h / im.height)
    im = im.resize((math.ceil(im.width * r), math.ceil(im.height * r)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def placeholder_photos(n=6):
    out = []
    palette = [(120, 20, 30), (20, 70, 50), (90, 30, 60), (30, 50, 90), (130, 70, 20), (40, 80, 80)]
    f = font("Anton-Regular.ttf", 110)
    for i in range(n):
        w, h = int(PW * 1.18), int(PH * 1.18)
        im = Image.new("RGB", (w, h), palette[i % len(palette)])
        d = ImageDraw.Draw(im)
        for k in range(0, w + h, 60):
            d.line([(k, 0), (k - h, h)], fill=tuple(min(255, c + 18) for c in palette[i % len(palette)]), width=20)
        txt = f"FOTO SANTA {i + 1}"
        bb = d.textbbox((0, 0), txt, font=f)
        d.text(((w - bb[2]) / 2, (h - bb[3]) / 2), txt, font=f, fill=(255, 255, 255))
        out.append(im)
    return out


# ---------------------------------------------------------------- capas estáticas
def make_background():
    bg = Image.new("RGB", (W, H), RED)
    d = ImageDraw.Draw(bg)
    # degradado radial suave
    grad = Image.radial_gradient("L").resize((W * 2, H * 2))
    grad = grad.crop((W // 2 + 300, H // 2, W // 2 + 300 + W, H // 2 + H))
    dark = Image.new("RGB", (W, H), RED_DARK)
    bg = Image.composite(dark, bg, grad)
    d = ImageDraw.Draw(bg)
    # rayas diagonales sutiles (bastón de caramelo)
    stripes = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(stripes)
    for k in range(-H, W + H, 120):
        sd.polygon([(k, 0), (k + 40, 0), (k + 40 - H, H), (k - H, H)], fill=18)
    bg.paste(Image.new("RGB", (W, H), WHITE), (0, 0), stripes)
    # franjas verde/dorado arriba y abajo
    d = ImageDraw.Draw(bg)
    for y0, y1 in ((0, 26), (H - 26, H)):
        d.rectangle([0, y0, W, y1], fill=GREEN)
    d.rectangle([0, 26, W, 32], fill=GOLD)
    d.rectangle([0, H - 32, W, H - 26], fill=GOLD)
    return bg


def make_frame_shadow():
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    d.rounded_rectangle([PX - BORDER + 14, PY - BORDER + 22, PX + PW + BORDER + 14, PY + PH + BORDER + 22],
                        radius=36, fill=(0, 0, 0, 140))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    d = ImageDraw.Draw(sh)
    d.rounded_rectangle([PX - BORDER, PY - BORDER, PX + PW + BORDER, PY + PH + BORDER], radius=36, fill=CREAM + (255,))
    d.rounded_rectangle([PX - 6, PY - 6, PX + PW + 6, PY + PH + 6], radius=26, fill=GOLD + (255,))
    return sh


def photo_mask():
    m = Image.new("L", (PW, PH), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, PW - 1, PH - 1], radius=22, fill=255)
    return m


def fit_font(draw, text, name, max_w, start, weight=None, min_size=40):
    size = start
    while size > min_size:
        f = font(name, size, weight)
        if draw.textbbox((0, 0), text, font=f)[2] <= max_w:
            return f
        size -= 4
    return font(name, min_size, weight)


def text_layer(text, f, fill, shadow=True, stroke=0, stroke_fill=None):
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bb = tmp.textbbox((0, 0), text, font=f, stroke_width=stroke)
    pad = 30
    w, h = bb[2] - bb[0] + pad * 2, bb[3] - bb[1] + pad * 2
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if shadow:
        s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(s).text((pad - bb[0] + 4, pad - bb[1] + 8), text, font=f, fill=(0, 0, 0, 150),
                               stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
        layer = Image.alpha_composite(layer, s.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(layer).text((pad - bb[0], pad - bb[1]), text, font=f, fill=fill,
                               stroke_width=stroke, stroke_fill=stroke_fill)
    return layer


def make_badge():
    size = 300
    b = Image.new("RGBA", (size + 40, size + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    cx = cy = (size + 40) / 2
    pts = []
    for i in range(48):
        r = size / 2 if i % 2 == 0 else size / 2 - 16
        a = math.pi * 2 * i / 48
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    sh = Image.new("RGBA", b.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon([(x + 6, y + 10) for x, y in pts], fill=(0, 0, 0, 120))
    b = Image.alpha_composite(b, sh.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(b)
    d.polygon(pts, fill=GOLD)
    d.ellipse([cx - 118, cy - 118, cx + 118, cy + 118], outline=RED_DARK, width=5)
    f = font("Anton-Regular.ttf", 120)
    bb = d.textbbox((0, 0), "FREE", font=f)
    d.text((cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2 - 6), "FREE", font=f, fill=RED_DARK)
    return b


def build_text(store, date, hour):
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    max_w = 700
    L = {}
    L["photos"] = text_layer("Photos con", font("GreatVibes-Regular.ttf", 140), CREAM)
    L["santa"] = text_layer("SANTA", font("Anton-Regular.ttf", 230), WHITE)
    L["badge"] = make_badge()
    L["store"] = text_layer(store.upper(), fit_font(probe, store.upper(), "Montserrat[wght].ttf", max_w, 72, 800),
                            GOLD)
    L["date"] = text_layer(date, fit_font(probe, date, "Montserrat[wght].ttf", max_w - 80, 52, 600), WHITE)
    L["hour"] = text_layer(hour, fit_font(probe, hour, "Montserrat[wght].ttf", max_w - 80, 52, 600), WHITE)
    return L


def icon_calendar(size=56):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([2, 8, size - 2, size - 2], radius=8, fill=CREAM)
    d.rectangle([2, 8, size - 2, 22], fill=GREEN)
    d.rounded_rectangle([2, 8, size - 2, 24], radius=8, fill=GREEN)
    for x in (14, size - 18):
        d.rounded_rectangle([x, 2, x + 5, 16], radius=2, fill=GOLD)
    for r in range(2):
        for c in range(3):
            x, y = 12 + c * 12, 30 + r * 11
            d.rectangle([x, y, x + 7, y + 6], fill=RED)
    return im


def icon_clock(size=56):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([2, 2, size - 2, size - 2], fill=CREAM, outline=GREEN, width=5)
    c = size / 2
    d.line([(c, c), (c, 14)], fill=RED, width=5)
    d.line([(c, c), (c + 13, c + 6)], fill=RED, width=5)
    d.ellipse([c - 4, c - 4, c + 4, c + 4], fill=GREEN)
    return im


# ---------------------------------------------------------------- nieve
class Snow:
    def __init__(self, n=170, seed=7):
        rnd = random.Random(seed)
        self.flakes = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(2, 7), rnd.uniform(40, 120),
                        rnd.uniform(0, 6.28), rnd.uniform(0.4, 1.0)) for _ in range(n)]

    def draw(self, img, t):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for x0, y0, r, speed, ph, a in self.flakes:
            y = (y0 + speed * t) % (H + 20) - 10
            x = (x0 + 30 * math.sin(t * 0.8 + ph)) % W
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, int(200 * a)))
        img.alpha_composite(layer)


# ---------------------------------------------------------------- composición
def paste_anim(frame, layer, x, y, t, start, dur=0.7, dx=0, dy=60, center=False):
    p = ease_out((t - start) / dur)
    if p <= 0:
        return
    lay = layer
    if p < 1:
        a = lay.getchannel("A").point(lambda v: int(v * p))
        lay = lay.copy()
        lay.putalpha(a)
    if center:
        x -= layer.width // 2
    frame.alpha_composite(lay, (int(x + dx * (1 - p)), int(y + dy * (1 - p))))


def photo_at(photos, t):
    n = len(photos)
    slot = DURATION / n
    fade = min(0.9, slot * 0.3)
    i = min(int(t / slot), n - 1)
    local = t - i * slot

    def kb(idx, lt):
        im = photos[idx]
        # Ken Burns: alterna zoom-in / zoom-out y paneo
        z = 1.0 + 0.15 * (lt / slot if idx % 2 == 0 else 1 - lt / slot)
        z = max(1.0, min(z, 1.15))
        cw, ch = im.width / z, im.height / z
        dirx = [1, -1, 0, 1, -1, 0][idx % 6]
        diry = [0, 1, -1, -1, 0, 1][idx % 6]
        mx, my = (im.width - cw) / 2, (im.height - ch) / 2
        prog = max(-0.5, min(0.5, lt / slot - 0.5))
        cx = mx + dirx * mx * prog * 1.6
        cy = my + diry * my * prog * 1.6
        cx = max(0, min(im.width - cw, cx))
        cy = max(0, min(im.height - ch, cy))
        return im.resize((PW, PH), Image.BILINEAR, box=(cx, cy, cx + cw, cy + ch))

    cur = kb(i, local)
    if i < n - 1 and local > slot - fade:
        nxt = kb(i + 1, local - slot)
        a = ease_in_out((local - (slot - fade)) / fade)
        cur = Image.blend(cur, nxt, a)
    return cur


def render_store(store, date, hour, out_dir, preview=False):
    photos = load_photos(store)
    bg = make_background().convert("RGBA")
    bg.alpha_composite(make_frame_shadow())
    mask = photo_mask()
    L = build_text(store, date, hour)
    cal, clk = icon_calendar(), icon_clock()
    snow = Snow()

    RX = 1130  # columna derecha
    RCX = RX + 360

    def frame_at(t):
        fr = bg.copy()
        fr.paste(photo_at(photos, t), (PX, PY), mask)
        paste_anim(fr, L["photos"], RCX, 80, t, 0.2, center=True, dy=-40)
        paste_anim(fr, L["santa"], RCX, 225, t, 0.5, center=True)
        # badge FREE con pulso
        if t >= 1.0:
            p = ease_out((t - 1.0) / 0.6)
            pulse = 1 + 0.05 * math.sin((t - 1.0) * 3.2)
            s = max(0.05, p * (1.25 - 0.25 * p) * pulse)
            b = L["badge"].resize((int(L["badge"].width * s), int(L["badge"].height * s)), Image.BICUBIC)
            b = b.rotate(-12 + 4 * math.sin(t * 1.5), resample=Image.BICUBIC, expand=True)
            fr.alpha_composite(b, (int(PX + PW - 10 - b.width / 2), int(PY + 20 - b.height / 2)))
        # divisor
        if t >= 1.3:
            p = ease_out((t - 1.3) / 0.6)
            d = ImageDraw.Draw(fr)
            half = int(300 * p)
            d.rounded_rectangle([RCX - half, 575, RCX + half, 583], radius=4, fill=GOLD)
        paste_anim(fr, L["store"], RCX, 600, t, 1.6, center=True)
        # fecha y hora con iconos
        for key, icon, y, st in (("date", cal, 745, 2.1), ("hour", clk, 850, 2.5)):
            lay = L[key]
            total = icon.width + 18 + lay.width - 60
            x0 = RCX - total // 2
            p = ease_out((t - st) / 0.7)
            if p > 0:
                off = int(-80 * (1 - p))
                ic = icon.copy()
                ic.putalpha(ic.getchannel("A").point(lambda v: int(v * p)))
                fr.alpha_composite(ic, (x0 + off, y + 28))
            paste_anim(fr, lay, x0 + icon.width + 18 - 30, y, t, st, dx=-80, dy=0)
        snow.draw(fr, t)
        # fade in/out global
        fade = min(1.0, t / 0.4, (DURATION - t) / 0.6)
        if fade < 1:
            fr = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), fr, max(0.0, fade))
        return fr.convert("RGB")

    name = slug(store)
    if preview:
        p = out_dir / f"{name}_preview.png"
        frame_at(8.0).save(p)
        return p

    out = out_dir / f"{name}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-"]
    music = ROOT / "music.mp3"
    if music.exists():
        cmd += ["-i", str(music), "-filter_complex",
                f"[1:a]atrim=0:{DURATION},afade=t=out:st={DURATION - 2}:d=2[a]", "-map", "0:v", "-map", "[a]",
                "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-t", str(DURATION), str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(FRAMES):
        proc.stdin.write(frame_at(k / FPS).tobytes())
        if k % 150 == 0:
            print(f"  {store}: {k / FPS:4.1f}s / {DURATION:.0f}s", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg falló")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(ROOT / "stores.csv"))
    ap.add_argument("--out", default=str(ROOT / "output"))
    ap.add_argument("--only", help="renderizar solo la tienda cuyo nombre contenga este texto")
    ap.add_argument("--preview", action="store_true", help="solo un PNG por tienda")
    a = ap.parse_args()
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(a.csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if a.only and a.only.lower() not in r["tienda"].lower():
            continue
        print(f"→ {r['tienda']}")
        print("  listo:", render_store(r["tienda"].strip(), r["fecha"].strip(), r["hora"].strip(), out_dir, a.preview))


if __name__ == "__main__":
    main()
