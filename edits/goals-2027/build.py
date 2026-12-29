"""Girly, flowery animated text over the 2027 reel, placed above the head: a typewriter
hook, then 7 scrapbook notes. Picture timing is untouched; the sound effects are
synthesised here and mixed over the original audio.

usage: python3 build.py <source.mp4> <output.mp4>
"""
import math, multiprocessing, os, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import flowers

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, FRAMES, SR = 1080, 1920, 30, 603, 44100
WHITE, BLUSH, PINK, DEEP = (255, 255, 255), (255, 208, 224), (255, 182, 210), (186, 28, 98)
SCALE = 0.76       # overall size of the hook and the notes
OX, LH = 120, 800  # they are laid out on a layer with side margins, then scaled
CARD = (100, 192, 980, 478)     # the note: under the app's top bar, above the head

HOOK_END = 3.0
# start, end, small lead, BIG WORD, handwriting
POINTS = [
    (3.00, 5.70, "A clinic full of", "PATIENTS,", "and a heart full of patience"),
    (5.70, 8.05, "So many", "RECOVERIES", "that I lose count"),
    (8.05, 10.40, "Lots of", "SUCCESS,", "and lots of money"),
    (10.40, 12.95, "People who", "RESPECT ME", "and recognise my work"),
    (12.95, 15.60, "Patients who say", "THANK YOU", "on their own two feet"),
    (15.60, 18.05, "And always", "BARAKAH,", "from Allah in all I do"),
    (18.05, 20.20, "Unlimited", "CAT CUDDLES,", "ameen 🐱"),
]
TYPED = "MANIFESTATIONS"
# uneven, human key timing (seconds), with small hesitations like the reference
KEYS = [.13, .24, .33, .45, .54, .72, .81, .90, 1.01, 1.18, 1.27, 1.36, 1.46, 1.57]


def font(kind, size, cache={}):
    k = (kind, size)
    if k not in cache:
        f = ImageFont.truetype(f"{HERE}/fonts/" + {
            "didone": "Oranienbaum-Regular.ttf", "script": "ImperialScript-Regular.ttf",
            "sans": "Montserrat.ttf"}[kind], size)
        if kind == "sans":
            f.set_variation_by_axes([600])
        cache[k] = f
    return cache[k]


def fit(kind, text, size, maxw):
    while font(kind, size).getlength(text) > maxw:
        size -= 2
    return size


P = 60  # sprite padding


def text(kind, s, size, fill, fill2=None, bold=0, shadow=True):
    """Text sprite with soft shadow. Returns (image, advance). Baseline at y = P + size."""
    f = font(kind, size)
    w = math.ceil(f.getlength(s))
    dim = (w + 2 * P, int(size * 1.45) + 2 * P)
    m = Image.new("L", dim)
    ImageDraw.Draw(m).text((P, P + size), s, font=f, fill=255, anchor="ls", stroke_width=bold)
    im = Image.new("RGBA", dim)
    for r, o, dy in ((16, 1.0, 8), (5, .85, 4)) if shadow else ():
        sh = Image.new("RGBA", dim, (34, 6, 20, 0))
        sh.putalpha(m.filter(ImageFilter.GaussianBlur(r)).point(lambda v: min(255, int(v * o * 1.3))))
        im.alpha_composite(sh, (0, dy))
    if fill2:
        g = np.zeros((dim[1], dim[0], 3))
        t = np.clip((np.arange(dim[1]) - (P + size * .35)) / (size * .65), 0, 1)[:, None, None]
        g[:] = np.array(fill) * (1 - t) + np.array(fill2) * t
        ink = Image.fromarray(g.astype("uint8")).convert("RGBA")
    else:
        ink = Image.new("RGBA", dim, fill + (255,))
    ink.putalpha(m)
    im.alpha_composite(ink)
    return im, w


def emoji(ch, size):
    f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)
    im = Image.new("RGBA", (136, 136))
    ImageDraw.Draw(im).text((0, 0), ch, font=f, embedded_color=True)
    im = im.crop(im.getbbox())
    return im.resize((size, round(size * im.height / im.width)), Image.LANCZOS)


# ---------------------------------------------------------------- easing
clamp = lambda x: min(max(x, 0.0), 1.0)
out3 = lambda x: 1 - (1 - clamp(x)) ** 3


def back(x, k=1.5):
    x = clamp(x) - 1
    return 1 + (k + 1) * x ** 3 + k * x ** 2


def put(dst, im, x, y, a=1.0):
    if a <= .004:
        return
    if a < 1:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    x, y = round(x) + (dst.width - W) // 2, round(y)
    box = (max(0, -x), max(0, -y), min(im.width, dst.width - x), min(im.height, dst.height - y))
    if box[0] < box[2] and box[1] < box[3]:
        dst.alpha_composite(im.crop(box), (max(0, x), max(0, y)))


def bloom(dst, im, cx, cy, p, a, sway=0.0):
    """Flower opening: scales up while it untwists, then sways gently."""
    if p <= 0:
        return
    sc = max(.05, back(p))
    q = im.rotate(-50 * (1 - out3(p)) + sway, Image.BICUBIC)
    if abs(sc - 1) > .003:
        q = q.resize((max(1, round(im.width * sc)),) * 2, Image.BICUBIC)
    put(dst, q, cx - q.width / 2, cy - q.height / 2, a * clamp(p * 4))


def wipe(dst, im, x, y, p, a):
    """Reveal left to right as if being written."""
    if p <= 0:
        return
    if p < 1:
        xs = np.arange(im.width)
        edge = p * (im.width + 90)
        m = np.clip((edge - xs) / 90, 0, 1)
        arr = np.asarray(im).copy()
        arr[..., 3] = (arr[..., 3] * m[None, :]).astype("uint8")
        im = Image.fromarray(arr, "RGBA")
    put(dst, im, x, y, a)


def glow(top, bottom):
    m = Image.new("L", (W + 2 * OX, LH))
    ImageDraw.Draw(m).rounded_rectangle((60 + OX, top, W - 60 + OX, bottom), 130, fill=120)
    return m.filter(ImageFilter.GaussianBlur(75))


def shade(dst, m, a):
    d = Image.new("RGBA", m.size, (40, 10, 26, 0))
    d.putalpha(m.point(lambda v: int(v * a)))
    dst.alpha_composite(d)


# ---------------------------------------------------------------- scenes
class Hook:
    def __init__(s):
        s.size = fit("didone", TYPED, 160, 800)
        s.f = font("didone", s.size)
        s.x = (W - s.f.getlength(TYPED)) / 2 + 14
        s.y = 362
        s.typed = [text("didone", TYPED[:i + 1], s.size, WHITE)[0] for i in range(len(TYPED))]
        s.my = text("sans", "MY", 50, WHITE)
        s.yr = text("script", "for 2027", 150, WHITE, BLUSH, bold=1)
        s.job = text("sans", "AS A PHYSIOTHERAPIST", 42, WHITE)
        s.flower = flowers.cluster(440, 1)
        s.small = flowers.lily(180, 9, flowers.PINK, .3)
        s.glow = glow(190, 560)

    def draw(s, dst, t):
        a = 1 - clamp((t - (HOOK_END - .2)) / .2)
        sway = 2.2 * math.sin(t * 1.7)
        shade(dst, s.glow, a)
        bloom(dst, s.flower, 130, 365, .55 + t / .5, a, sway)
        bloom(dst, s.small, 945, 480, (t - .25) / .6, a, -sway * 1.4)
        put(dst, s.my[0], (W - s.my[1]) / 2 - P, s.y - s.size * .74 - 22 - 50 - P, a)
        n = sum(t >= k for k in KEYS)
        if n:
            put(dst, s.typed[n - 1], s.x - P, s.y - s.size - P, a)
        # caret: solid while typing, then blinks twice
        if t < KEYS[-1] + .1 or (t < 2.5 and int((t - KEYS[-1]) / .22) % 2 == 0):
            cx = s.x + (s.f.getlength(TYPED[:n]) if n else 0) + 7
            c = Image.new("RGBA", (6, int(s.size * .98)), WHITE + (255,))
            put(dst, c, cx, s.y - s.size * .84, a)
        put(dst, s.yr[0], (W - s.yr[1]) / 2 - P, s.y + 112 - 150 - P, a)
        put(dst, s.job[0], (W - s.job[1]) / 2 - P, s.y + 180 - 42 - P, a)


def paper():
    """Blush note with a scalloped lace edge and a thin inner line."""
    k, (x0, y0, x1, y1) = 3, CARD
    w, h, m, r = x1 - x0, y1 - y0, 40, 13
    mask = Image.new("L", ((w + 2 * m) * k, (h + 2 * m) * k))
    d = ImageDraw.Draw(mask)
    d.rectangle([v * k for v in (m, m, m + w, m + h)], fill=255)
    nx, ny = round(w / 22), round(h / 22)
    edge = [(m + w * i / nx, y) for i in range(nx + 1) for y in (m, m + h)]
    edge += [(x, m + h * i / ny) for i in range(ny + 1) for x in (m, m + w)]
    for x, y in edge:
        d.ellipse([v * k for v in (x - r, y - r, x + r, y + r)], fill=255)
    for x, y in edge:                                   # eyelets
        d.ellipse([v * k for v in (x - 3.6, y - 3.6, x + 3.6, y + 3.6)], fill=0)
    size = (w + 2 * m, h + 2 * m)
    mask = mask.resize(size, Image.LANCZOS)
    yy = np.linspace(0, 1, size[1])[:, None, None]
    col = np.array((255, 247, 249)) * (1 - yy) + np.array((255, 221, 233)) * yy
    col = np.repeat(col, size[0], 1) + np.random.default_rng(1).normal(0, 2.2, (size[1], size[0], 1))
    ink = Image.fromarray(np.clip(col, 0, 255).astype("uint8")).convert("RGBA")
    ImageDraw.Draw(ink).rounded_rectangle((m + 16, m + 16, m + w - 16, m + h - 16), 12, outline=(244, 160, 192), width=2)
    ink.putalpha(mask)
    out = Image.new("RGBA", size)
    sh = Image.new("RGBA", size, (30, 6, 18, 0))
    sh.putalpha(mask.filter(ImageFilter.GaussianBlur(11)).point(lambda v: int(v * .6)))
    out.alpha_composite(sh, (0, 9))
    out.alpha_composite(ink)
    return out, (x0 - m, y0 - m)


class Point:
    """A scrapbook note glides in, the big word pops up letter by letter,
    the last line writes itself, and flowers bloom on the corners."""
    INK, ROSE1, ROSE2 = (128, 34, 78), (236, 72, 138), (168, 18, 86)
    note = None

    def __init__(s, i, start, end, lead, key, tail):
        Point.note = Point.note or paper()
        s.s, s.e, s.last, s.dir = start, end, end > 20, -1 if i % 2 == 0 else 1
        s.tilt = 1.3 * s.dir
        s.lead = text("sans", lead, 42, s.INK, shadow=False)
        size = fit("didone", key, 146, 700)
        f = font("didone", size)
        x0 = (W - f.getlength(key)) / 2
        s.size, s.ky = size, 372
        s.letters = [(text("didone", c, size, s.ROSE1, s.ROSE2, shadow=False)[0], x0 + f.getlength(key[:j]))
                     for j, c in enumerate(key) if c != " "]
        cat = "🐱" in tail
        tail = tail.replace("🐱", "").strip()
        s.ts = fit("script", tail, 90, 690)
        s.tail = text("script", tail, s.ts, s.INK, bold=1, shadow=False)
        s.cat = emoji("🐱", 74) if cat else None
        s.tx = (W - s.tail[1] - (90 if cat else 0)) / 2
        s.num = flowers.blossom(176, 60 + i)
        ImageDraw.Draw(s.num).text((88, 86), str(i + 1), font=font("didone", 92), fill=DEEP, anchor="mm",
                                   stroke_width=5, stroke_fill=(255, 244, 248))
        s.big = flowers.lily(230, 40 + i, flowers.ROSE if i % 2 else flowers.PINK, i * .5)
        s.mini = flowers.blossom(96, 80 + i, rot=i)

    def draw(s, dst, t):
        u = t - s.s
        if u < 0 or t >= s.e:
            return
        lv = 0 if s.last else clamp((t - s.e + .22) / .22)
        a = (1 - lv) * clamp(u / .12)
        c = Image.new("RGBA", (W + 2 * OX, LH))
        c.alpha_composite(Point.note[0], (Point.note[1][0] + OX, Point.note[1][1]))
        p = out3((u - .18) / .3)
        put(c, s.lead[0], (W - s.lead[1]) / 2 - P, 254 - 42 - P + 14 * (1 - p), p)
        for j, (im, x) in enumerate(s.letters):
            q = (u - .28 - j * .04) / .32
            if q <= 0:
                continue
            sc = max(.05, back(q, 2.2))
            if abs(sc - 1) > .004:                      # grows from its baseline
                z = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.BICUBIC)
            else:
                z = im
            put(c, z, x - P + (im.width - z.width) / 2, s.ky - (P + s.size) * sc, clamp(q * 3))
        q = clamp((u - .60) / .55)
        ty = 446
        wipe(c, s.tail[0], s.tx - P, ty - s.ts - P, q * q * (3 - 2 * q), 1)
        if s.cat and u > .85:
            n = max(1, round(74 * max(.05, back((u - .85) / .4, 2.4))))
            k = s.cat.resize((n, n), Image.LANCZOS)
            put(c, k, s.tx + s.tail[1] + 55 - n / 2, ty - 22 - n / 2)
        sway = 3 * math.sin(t * 1.7)
        lx, rx = (112, 968) if s.dir < 0 else (968, 112)
        bloom(c, s.num, lx, 222, (u - .10) / .45, 1, sway)
        bloom(c, s.big, rx - 14 * s.dir, 414, (u - .22) / .5, 1, -sway)
        bloom(c, s.mini, rx - 6 * s.dir, 282, (u - .36) / .45, 1, sway)
        g = 1 - back(u / .5, 1.1)
        c = c.rotate(s.tilt + 7 * g * s.dir + .35 * math.sin(t * 2.1), Image.BICUBIC, center=(W / 2 + OX, 335))
        put(dst, c, s.dir * 620 * g - OX, -70 * lv * lv, a)


class Petals:
    """A few loose petals drifting down the sides, away from the face."""
    def __init__(s):
        r = np.random.default_rng(4)
        s.p = [dict(im=flowers.loose(int(r.integers(38, 62)), i), x=(r.uniform(20, 170) if i % 2 else r.uniform(900, 1050)),
                    y=r.uniform(0, H), v=r.uniform(130, 210), ph=r.uniform(0, 6), w=r.uniform(40, 90)) for i in range(8)]

    def draw(s, dst, t):
        for p in s.p:
            y = (p["y"] + p["v"] * t) % (H + 200) - 100
            im = p["im"].rotate(p["w"] * t + p["ph"] * 57, Image.BICUBIC, expand=True)
            put(dst, im, p["x"] + 28 * math.sin(t * 1.3 + p["ph"]), y, .85)


# ---------------------------------------------------------------- typewriter
def clicks(path):
    rng = np.random.default_rng(3)
    x = np.zeros(int(SR * FRAMES / FPS))
    n = int(SR * .13)
    t = np.arange(n) / SR
    for i, k in enumerate(KEYS):
        def burst(at, dec, lo, hi, g):
            z = np.fft.rfft(rng.standard_normal(n))
            fr = np.fft.rfftfreq(n, 1 / SR)
            z[(fr < lo) | (fr > hi)] = 0
            b = np.fft.irfft(z, n)
            b *= np.where(t >= at, np.exp(-np.clip(t - at, 0, 1) / dec), 0)
            return g * b / np.abs(b).max()
        det = rng.uniform(.93, 1.07)
        s = burst(0, .0035, 2200, 13000, 1.0)                     # type bar strikes the paper
        s += burst(.001, .014, 700, 3200, .55)                    # body
        s += burst(.052 + rng.uniform(-.006, .006), .004, 2500, 9000, .30)   # key returns
        s += .45 * np.sin(2 * np.pi * 165 * det * t) * np.exp(-t / .018)      # desk thud
        s += .10 * np.sin(2 * np.pi * 2850 * det * t) * np.exp(-t / .025)     # metal ring
        a = int(k * SR)
        x[a:a + n] += s * rng.uniform(.8, 1.0)
    x *= .80 / np.abs(x).max()
    # points: a soft paper swish, then a little ascending sparkle
    for i, pt in enumerate(POINTS):
        n = int(SR * .30)
        t = np.arange(n) / SR
        z = np.fft.rfft(rng.standard_normal(n))
        fr = np.fft.rfftfreq(n, 1 / SR)
        z *= np.exp(-((np.log2(np.maximum(fr, 1) / 3200)) / .9) ** 2)
        b = np.fft.irfft(z, n) * np.sin(np.pi * (t / .30) ** .7) ** 2
        a = int((pt[0] - .03) * SR)
        x[a:a + n] += .30 * b / np.abs(b).max()
        for j, hz in enumerate((1568, 1976, 2349, 3136)):
            a = int((pt[0] + .28 + j * .065) * SR)
            t = np.arange(min(int(SR * .7), len(x) - a)) / SR
            x[a:a + len(t)] += .13 * np.exp(-t / .16) * np.minimum(t / .002, 1) * (
                np.sin(2 * np.pi * hz * t) + .25 * np.sin(2 * np.pi * hz * 2.76 * t) * np.exp(-t / .05))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    src, dst = sys.argv[1:3]
    hook, petals = Hook(), Petals()
    points = [Point(i, *p) for i, p in enumerate(POINTS)]
    keys = os.path.join(tempfile.mkdtemp(), "keys.wav")
    clicks(keys)

    def frame(t):
        im = Image.new("RGBA", (W, H))
        petals.draw(im, t)
        layer = Image.new("RGBA", (W + 2 * OX, LH))
        if t < HOOK_END:
            hook.draw(layer, t)
        for p in points:
            p.draw(layer, t)
        layer = layer.resize((round(layer.width * SCALE), round(LH * SCALE)), Image.LANCZOS)
        put(im, layer, (W - layer.width) / 2, 365 * (1 - SCALE))
        return im

    def render(i):
        return frame(i / FPS).tobytes()

    if len(sys.argv) > 3:       # stills only: times to render
        for t in sys.argv[3:]:
            bg = subprocess.run(["ffmpeg", "-v", "error", "-ss", t, "-i", src, "-frames:v", "1", "-f", "rawvideo",
                                 "-pix_fmt", "rgba", "-"], capture_output=True).stdout
            im = Image.frombytes("RGBA", (W, H), bg)
            im.alpha_composite(frame(float(t)))
            im.convert("RGB").save(f"{dst}_{float(t):05.2f}.png")
        sys.exit()
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgba",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", keys, "-filter_complex",
         "[0:v]scale=in_range=full:out_range=tv,format=yuv420p[v];"
         "[1:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[t];"
         "[v][t]overlay=format=yuv420,format=yuv420p[o];"
         # music dips under the typing, then comes back
         "[0:a]volume='if(lt(t,1.75),0.42,if(lt(t,2.35),0.42+0.50*(t-1.75)/0.6,0.92))':eval=frame[m];"
         "[2:a]pan=stereo|c0=c0|c1=c0[k];"
         "[m][k]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=0[a]",
         "-map", "[o]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-c:v", "libx264", "-crf", "18",
         "-preset", "medium", "-color_range", "tv", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", dst],
        stdin=subprocess.PIPE)
    with multiprocessing.get_context("fork").Pool(os.cpu_count()) as pool:
        for raw in pool.imap(render, range(FRAMES), chunksize=2):
            p.stdin.write(raw)
    p.stdin.close()
    sys.exit(p.wait())
