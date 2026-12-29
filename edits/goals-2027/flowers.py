"""Pink lilies, blossoms and petals drawn from scratch (no third-party art)."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def _noise(rng, n, cells):
    g = Image.fromarray((rng.random((cells[1], cells[0])) * 255).astype("uint8"))
    return np.asarray(g.resize((n, n), Image.BICUBIC), float) / 255


def _over(dst, rgb, a):
    a = a[..., None]
    dst[..., :3] = dst[..., :3] * (1 - a) + rgb * a
    dst[..., 3:] = dst[..., 3:] + a * (1 - dst[..., 3:])


def petal(cv, cx, cy, ang, L, width, bend, rng, pal, start=.03, lily=True):
    n = cv.shape[0]
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    dx, dy = xx - cx, yy - cy
    u = (dx * math.cos(ang) + dy * math.sin(ang)) / L
    v = (-dx * math.sin(ang) + dy * math.cos(ang)) / L - bend * np.clip(u, 0, 1.2) ** 2
    uc = np.clip(u, 1e-4, 1)
    prof = (uc ** .75 * (1 - uc) ** .55 / .478) if lily else (uc ** .9 * (1 - uc ** 4) ** .5 / .72)
    ruffle = 1 + .05 * np.sin(uc * 21 + rng.random() * 6) * uc + .03 * np.sin(uc * 47 + rng.random() * 6)
    w = width * prof * ruffle + 1e-5
    s = v / w
    edge = (1 - np.abs(s)) * w * L
    a = np.clip(edge, 0, 1.6) / 1.6 * ((u > start) & (u < 1))
    deep, mid, pale = (np.array(c, float) for c in pal)
    # deep throat and midrib fading to pale margins
    m = np.clip(.95 * np.abs(s) ** 1.3 + .30 * uc - .05, 0, 1)[..., None]
    col = mid * (1 - m) + pale * m
    t = np.clip(1.0 - uc * 2.6, 0, 1)[..., None] ** 1.2
    col = col * (1 - t) + deep * t
    rib = np.exp(-(s / .07) ** 2) * (1 - uc) ** .5
    col = col * (1 - .38 * rib[..., None]) + deep * .38 * rib[..., None]
    veins = .5 + .5 * np.sin(s * 26 + 2.2 * np.sin(uc * 5))
    light = .93 + .07 * veins * np.sin(np.pi * uc) + .13 * np.sin(s * 2.2 + .6) * np.sin(np.pi * uc)
    light -= .07 * np.exp(-edge / (.018 * L)) * (s < 0)
    light += .07 * (_noise(rng, n, (14, 14)) - .5)
    col = np.clip(col * light[..., None], 0, 255)
    if lily:
        for _ in range(26):
            pu, ps = rng.uniform(.16, .52), rng.uniform(-.6, .6)
            d = ((u - pu) / .008) ** 2 + ((s - ps) * w / .006) ** 2
            f = (np.exp(-d) * .75)[..., None]
            col = col * (1 - f) + deep * .72 * f
    # contact shadow on the petals underneath
    sh = Image.fromarray((a * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(L * .035))
    sh = np.roll(np.asarray(sh, float) / 255, int(L * .018), 0) * .42 * (cv[..., 3] > .5)
    cv[..., :3] *= (1 - sh * np.array([.55, .85, .7])[None, None, :].reshape(1, 1, 3).mean())[..., None]
    _over(cv, col, a)


PINK = [(176, 22, 88), (240, 98, 156), (255, 214, 228)]
ROSE = [(150, 16, 72), (226, 70, 132), (255, 190, 212)]
BLUSH = [(222, 78, 132), (255, 158, 192), (255, 232, 240)]


def sticker(im, w=5):
    """Thin white cut-out edge plus soft shadow, like a scrapbook sticker."""
    n = im.size[0]
    a = im.getchannel("A")
    edge = a.filter(ImageFilter.MaxFilter(2 * w + 1)).filter(ImageFilter.GaussianBlur(1.2))
    out = Image.new("RGBA", im.size)
    sh = Image.new("RGBA", im.size, (30, 0, 14, 0))
    sh.putalpha(edge.filter(ImageFilter.GaussianBlur(n * .018)).point(lambda v: int(v * .55)))
    out.alpha_composite(sh, (0, int(n * .012)))
    wh = Image.new("RGBA", im.size, (255, 246, 249, 0))
    wh.putalpha(edge)
    out.alpha_composite(wh)
    out.alpha_composite(im)
    return out


def _img(cv):
    c = cv.copy()
    c[..., 3] *= 255
    return Image.fromarray(np.clip(c, 0, 255).astype("uint8"), "RGBA")


def lily(size, seed=1, pal=PINK, rot=0.0):
    n = size * 2
    rng = np.random.default_rng(seed)
    cv = np.zeros((n, n, 4))
    c = n / 2
    for layer, (off, wd) in enumerate([(math.pi / 3, .20), (0, .255)]):
        for k in range(3):
            ang = rot + off + k * 2 * math.pi / 3 + rng.uniform(-.1, .1)
            sq = 1 - .13 * abs(math.sin(ang))
            petal(cv, c, c, ang, n * .455 * sq * rng.uniform(.95, 1.03), wd, rng.uniform(-.14, .14), rng, pal)
    im = _img(cv)
    d = ImageDraw.Draw(im)
    for k in range(6):
        ang = rot + .3 + k * math.pi / 3 + rng.uniform(-.2, .2)
        r = n * rng.uniform(.17, .22)
        pts = [(c + r * t * math.cos(ang + .25 * t), c + r * t * math.sin(ang + .25 * t)) for t in np.linspace(0, 1, 14)]
        d.line(pts, fill=(255, 226, 214, 255), width=max(2, n // 130), joint="curve")
        x, y = pts[-1]
        q = ang + .25 + math.pi / 2
        e = n * .021
        d.line([(x - e * math.cos(q), y - e * math.sin(q)), (x + e * math.cos(q), y + e * math.sin(q))],
               fill=(150, 62, 38, 255), width=max(3, n // 55))
    return sticker(im, max(2, n // 190)).resize((size, size), Image.LANCZOS)


def blossom(size, seed=1, pal=BLUSH, rot=-math.pi / 2):
    n = size * 3
    rng = np.random.default_rng(seed)
    cv = np.zeros((n, n, 4))
    for k in range(5):
        petal(cv, n / 2, n / 2, rot + k * 2 * math.pi / 5, n * .44, .40, 0, rng, pal, start=.0, lily=False)
    return sticker(_img(cv), max(2, n // 90)).resize((size, size), Image.LANCZOS)


def loose(size, seed=1, pal=BLUSH):
    n = size * 3
    rng = np.random.default_rng(seed)
    cv = np.zeros((n, n, 4))
    petal(cv, n * .08, n / 2, 0, n * .84, .30, .08, rng, pal, start=0, lily=False)
    return _img(cv).resize((size, size), Image.LANCZOS)


def cluster(size, seed=1):
    """Two lilies and a few blossoms, the bouquet behind the text."""
    im = Image.new("RGBA", (size, size))
    s = lambda f: int(size * f)
    for f, (x, y) in [(blossom(s(.27), seed + 5), (.56, .16)), (blossom(s(.21), seed + 6, rot=.4), (.02, .56)),
                      (lily(s(.62), seed, ROSE, .5), (.20, .30)), (lily(s(.60), seed + 1, PINK, -.25), (.06, .0)),
                      (blossom(s(.19), seed + 7, rot=.9), (.12, .66))]:
        im.alpha_composite(f, (s(x), s(y)))
    return im
