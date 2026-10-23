"""Render the edited explainer: tightened cuts, punch-in zooms, motion graphics,
captions (when captions.json exists), sound design and loudness-normalised audio.

usage: python3 build.py <source.mov> <work_dir> <output.mp4>
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
GOLD, INK, WHITE = (255, 194, 75), (20, 18, 24), (255, 255, 255)
BLACK_F = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
SEMI_F = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"

# Kept source ranges (seconds) with zoom and face position (source pixels).
# Dead air between them is removed; a new camera setup gets a flash + whoosh.
SEGMENTS = [
    dict(s=0.30, e=2.89, z=1.18, fx=630, fy=676),
    dict(s=3.79, e=7.57, z=1.20, fx=620, fy=760, cam=True),
    dict(s=8.23, e=11.47, z=1.34, fx=620, fy=760),
    dict(s=11.88, e=13.32, z=1.12, fx=510, fy=760, cam=True),
    dict(s=13.55, e=16.90, z=1.26, fx=510, fy=760),
    dict(s=16.90, e=23.42, z=1.15, fx=620, fy=760, cam=True),
    dict(s=23.82, e=28.00, z=1.30, fx=610, fy=760),
    dict(s=28.00, e=32.08, z=1.18, fx=610, fy=760),
    dict(s=32.24, e=33.53, z=1.32, fx=610, fy=760),
]
# Finger-count badges, at the source time each finger goes up.
BADGES = [(19.40, "1"), (20.40, "2"), (21.40, "3")]
BADGES_OFF = 23.0
END_CARD = 2.6

CFG = {}
if os.path.exists(os.path.join(HERE, "config.json")):
    CFG = json.load(open(os.path.join(HERE, "config.json")))

# ---------------------------------------------------------------- timeline
t0 = 0.0
for seg in SEGMENTS:
    seg["o"] = t0
    t0 += seg["e"] - seg["s"]
MAIN = t0
TOTAL = MAIN + END_CARD


def out_t(src):
    for seg in SEGMENTS:
        if seg["s"] <= src < seg["e"]:
            return seg["o"] + src - seg["s"]
    best = min(SEGMENTS, key=lambda g: min(abs(src - g["s"]), abs(src - g["e"])))
    return best["o"] if abs(src - best["s"]) < abs(src - best["e"]) else best["o"] + best["e"] - best["s"]


def ease_out_back(x, k=1.7):
    x = min(max(x, 0), 1) - 1
    return 1 + (k + 1) * x ** 3 + k * x ** 2


def ease_out(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def font(path, size, cache={}):
    if (path, size) not in cache:
        cache[(path, size)] = ImageFont.truetype(path, size)
    return cache[(path, size)]


# ---------------------------------------------------------------- graphics
def shadowed(layer, blur=14, alpha=110, offset=(0, 8)):
    """Return layer with a soft drop shadow underneath."""
    a = layer.split()[3].point(lambda v: v * alpha // 255)
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh, offset)
    out.alpha_composite(layer)
    return out


def badge_img(label, d=124):
    pad = 40
    im = Image.new("RGBA", (d + 2 * pad, d + 2 * pad), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse([pad, pad, pad + d, pad + d], fill=WHITE)
    dr.ellipse([pad + 7, pad + 7, pad + d - 7, pad + d - 7], fill=GOLD)
    dr.text((pad + d / 2, pad + d / 2 + 2), label, font=font(BLACK_F, 70), fill=INK, anchor="mm")
    return shadowed(im)


BADGE_IMGS = {lbl: badge_img(lbl) for _, lbl in BADGES}


def paste_scaled(canvas, img, cx, cy, scale, alpha=1.0):
    if scale <= 0.02 or alpha <= 0.01:
        return
    w, h = max(1, int(img.width * scale)), max(1, int(img.height * scale))
    im = img.resize((w, h), Image.BICUBIC)
    if alpha < 1:
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    canvas.alpha_composite(im, (int(cx - w / 2), int(cy - h / 2)))


def draw_badges(ov, src_t, t):
    for i, (bt, lbl) in enumerate(BADGES):
        if src_t < bt:
            continue
        k = (t - out_t(bt)) * FPS
        off = (t - out_t(BADGES_OFF)) * FPS
        alpha = 1.0 if off < 0 else max(0.0, 1 - off / 8)
        scale = ease_out_back(k / 9) * (1 - 0.3 * max(0, min(off / 8, 1)))
        paste_scaled(ov, BADGE_IMGS[lbl], 120, 600 + i * 150, scale, alpha)


def draw_progress(ov, t):
    dr = ImageDraw.Draw(ov)
    dr.rectangle([0, 0, W, 9], fill=(0, 0, 0, 90))
    dr.rectangle([0, 0, int(W * min(t / MAIN, 1)), 9], fill=GOLD + (255,))


def draw_flash(ov, t):
    for seg in SEGMENTS:
        if seg.get("cam") and 0 <= t - seg["o"] < 5 / FPS:
            a = int(110 * (1 - (t - seg["o"]) * FPS / 5))
            ov.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, a)))


# --- optional hook title (config.json: {"title": "...", "title_accent": "word"})
def draw_title(ov, t):
    text = CFG.get("title")
    if not text or t > 2.6:
        return
    k = t * FPS
    alpha = 1.0 if t < 2.3 else max(0, 1 - (t - 2.3) / 0.3)
    f = font(BLACK_F, 78)
    lines = wrap(text.upper(), f, 900)
    lh = 96
    blk = Image.new("RGBA", (W, lh * len(lines) + 80), (0, 0, 0, 0))
    dr = ImageDraw.Draw(blk)
    for i, ln in enumerate(lines):
        y = 40 + i * lh
        tw = dr.textlength(ln, font=f)
        dr.rounded_rectangle([W / 2 - tw / 2 - 26, y - 6, W / 2 + tw / 2 + 26, y + lh - 4], 18,
                             fill=(GOLD if i == len(lines) - 1 else WHITE) + (255,))
        dr.text((W / 2, y + lh / 2 - 4), ln, font=f, fill=INK, anchor="mm")
    paste_scaled(ov, shadowed(blk), W / 2, 330, ease_out_back(k / 10), alpha)


def wrap(text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        cand = (cur + " " + w_).strip()
        if f.getlength(cand) <= maxw or not cur:
            cur = cand
        else:
            lines.append(cur); cur = w_
    return lines + [cur] if cur else lines


# --- word-by-word captions (captions.json: [{"w":..,"s":src_start,"e":src_end}, ...])
CAPS = []
cap_path = os.path.join(HERE, "captions.json")
if os.path.exists(cap_path):
    words = [dict(w, os=out_t(w["s"]), oe=out_t(w["e"])) for w in json.load(open(cap_path))]
    chunk = []
    for w_ in words:
        if chunk and (len(chunk) == 3 or w_["s"] - chunk[-1]["e"] > 0.35):
            CAPS.append(chunk); chunk = []
        chunk.append(w_)
    if chunk:
        CAPS.append(chunk)
HIGHLIGHT = {w.lower() for w in CFG.get("keywords", [])}


def draw_captions(ov, t):
    for ci, ch in enumerate(CAPS):
        end = CAPS[ci + 1][0]["os"] if ci + 1 < len(CAPS) else ch[-1]["oe"] + 0.4
        if not (ch[0]["os"] <= t < min(end, ch[-1]["oe"] + 0.6)):
            continue
        f = font(BLACK_F, 84)
        txt = [w["w"].strip().upper() for w in ch]
        space = f.getlength(" ")
        widths = [f.getlength(x) for x in txt]
        total = sum(widths) + space * (len(txt) - 1)
        blk = Image.new("RGBA", (int(total) + 80, 170), (0, 0, 0, 0))
        dr = ImageDraw.Draw(blk)
        x = 40
        for w, x_txt, wd in zip(ch, txt, widths):
            active = w["os"] <= t < (w["oe"] + 0.05)
            key = x_txt.strip(".,!?").lower() in HIGHLIGHT
            if active:
                dr.rounded_rectangle([x - 14, 30, x + wd + 14, 140], 18, fill=GOLD + (255,))
            dr.text((x, 85), x_txt, font=f, anchor="lm",
                    fill=INK if active else (GOLD if key else WHITE),
                    stroke_width=0 if active else 9, stroke_fill=INK)
            x += wd + space
        k = (t - ch[0]["os"]) * FPS
        paste_scaled(ov, shadowed(blk, 10, 120), W / 2, 1400, 0.85 + 0.15 * ease_out_back(k / 5))
        return


# --- end card
def end_card(bg, t):
    k = t - MAIN
    frame = bg.copy()
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    handle = CFG.get("handle", "")
    head = font(BLACK_F, 96)
    a1 = ease_out(k / 0.35)
    dr.text((W / 2, 720 + 40 * (1 - a1)), "FOUND THIS", font=head, fill=WHITE + (int(255 * a1),), anchor="mm")
    dr.text((W / 2, 830 + 40 * (1 - a1)), "HELPFUL?", font=head, fill=GOLD + (int(255 * a1),), anchor="mm")
    pill = Image.new("RGBA", (620, 170), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle([20, 20, 600, 150], 65, fill=GOLD)
    pd.text((310, 86), "+  FOLLOW", font=font(BLACK_F, 64), fill=INK, anchor="mm")
    paste_scaled(ov, shadowed(pill), W / 2, 1060, ease_out_back((k - 0.35) / 0.3))
    sub = f"{handle}  ·  save & share" if handle else "save it  ·  share it"
    a2 = ease_out((k - 0.7) / 0.3)
    dr.text((W / 2, 1210), sub, font=font(SEMI_F, 46), fill=(235, 235, 235, int(255 * a2)), anchor="mm")
    frame.alpha_composite(ov)
    return frame


# ---------------------------------------------------------------- video
def crop_zoom(img, seg, p, kf):
    z = seg["z"] * (1 + 0.035 * p)  # slow push-in through the shot
    z *= 1 + 0.07 * (1 - ease_out(kf / 7))  # settle after the cut
    cw, ch = W / z, H / z
    left = min(max(seg["fx"] - cw / 2, 0), W - cw)
    top = min(max(seg["fy"] - ch * 0.36, 0), H - ch)
    return img.resize((W, H), Image.BICUBIC, box=(left, top, left + cw, top + ch))


def render_video(src, out_path):
    dec = subprocess.Popen(
        ["ffmpeg", "-v", "quiet", "-i", src, "-vf",
         f"scale={W}:{H},fps={FPS},eq=contrast=1.06:saturation=1.10:gamma=1.02",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-pix_fmt", "yuv420p", out_path], stdin=subprocess.PIPE)
    nbytes = W * H * 3
    i = out_frames = 0
    last = None
    seg_iter = iter(SEGMENTS)
    seg = next(seg_iter)
    while True:
        buf = dec.stdout.read(nbytes)
        if len(buf) < nbytes:
            break
        src_t = i / FPS
        i += 1
        while seg and src_t >= seg["e"]:
            seg = next(seg_iter, None)
        if seg is None:
            break
        if src_t < seg["s"]:
            continue
        t = out_frames / FPS
        img = Image.frombuffer("RGB", (W, H), buf)
        frame = crop_zoom(img, seg, (src_t - seg["s"]) / (seg["e"] - seg["s"]),
                          (t - seg["o"]) * FPS).convert("RGBA")
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_flash(ov, t)
        draw_progress(ov, t)
        draw_badges(ov, src_t, t)
        draw_title(ov, t)
        draw_captions(ov, t)
        frame.alpha_composite(ov)
        enc.stdin.write(frame.tobytes())
        last = frame
        out_frames += 1
    dec.stdout.close(); dec.kill(); dec.wait()
    # end card over a blurred, darkened freeze of the last frame
    bg = last.filter(ImageFilter.GaussianBlur(22))
    bg = Image.blend(bg, Image.new("RGBA", (W, H), (10, 8, 14, 255)), 0.45)
    for n in range(int(END_CARD * FPS)):
        t = MAIN + n / FPS
        k = min(1, n / 8)
        fr = Image.blend(last, bg, k) if k < 1 else bg
        enc.stdin.write(end_card(fr, t).tobytes())
    enc.stdin.close(); enc.wait()


# ---------------------------------------------------------------- audio
def render_audio(src, sfx_dir, out_path):
    cues = []  # (file, out time, gain dB)
    for seg in SEGMENTS:
        if seg.get("cam"):
            cues.append(("whoosh.wav", seg["o"] - 0.22, -6))
    for bt, _ in BADGES:
        cues.append(("ding.wav", out_t(bt), -9))
        cues.append(("pop.wav", out_t(bt), -8))
    if CFG.get("title"):
        cues.append(("pop.wav", 0.0, -6))
    cues.append(("riser.wav", MAIN - 0.8, -10))
    cues.append(("whoosh.wav", MAIN - 0.1, -5))
    cues.append(("pop.wav", MAIN + 0.35, -4))
    cues.append(("ding.wav", MAIN + 0.4, -10))

    inputs = ["-i", src, "-i", os.path.join(sfx_dir, "music.wav")]
    for f, _, _ in cues:
        inputs += ["-i", os.path.join(sfx_dir, f)]
    fc = []
    for n, seg in enumerate(SEGMENTS):
        d = seg["e"] - seg["s"]
        fc.append(f"[0:a]atrim={seg['s']}:{seg['e']},asetpts=PTS-STARTPTS,aresample=48000,"
                  f"aformat=channel_layouts=stereo,afade=t=in:d=0.012,afade=t=out:st={d - 0.012:.3f}:d=0.012[v{n}]")
    fc.append("".join(f"[v{n}]" for n in range(len(SEGMENTS))) +
              f"concat=n={len(SEGMENTS)}:v=0:a=1,highpass=f=85,"
              "equalizer=f=250:t=q:w=1.2:g=-2,equalizer=f=3200:t=q:w=1.0:g=3,"
              "acompressor=threshold=-22dB:ratio=3:attack=5:release=90:makeup=3,"
              f"loudnorm=I=-15:TP=-2:LRA=7,apad=whole_dur={TOTAL}[voice]")
    fc.append("[voice]asplit=2[vo][vk]")
    fc.append(f"[1:a]atrim=0:{TOTAL},volume=-21dB,afade=t=out:st={TOTAL - 1.2}:d=1.2[mus0]")
    fc.append("[mus0][vk]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=300[mus]")
    for n, (_, at, g) in enumerate(cues):
        ms = max(0, int(at * 1000))
        fc.append(f"[{n + 2}:a]volume={g}dB,adelay={ms}|{ms}[c{n}]")
    fc.append("[vo][mus]" + "".join(f"[c{n}]" for n in range(len(cues))) +
              f"amix=inputs={len(cues) + 2}:normalize=0:duration=first,"
              f"atrim=0:{TOTAL},loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[out]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc),
                    "-map", "[out]", "-c:a", "pcm_s16le", out_path], check=True)


if __name__ == "__main__":
    src, work, out = sys.argv[1:4]
    os.makedirs(work, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(HERE, "sfx.py"), work, str(TOTAL + 1)], check=True)
    render_audio(src, work, os.path.join(work, "audio.wav"))
    render_video(src, os.path.join(work, "video.mp4"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(work, "video.mp4"),
                    "-i", os.path.join(work, "audio.wav"), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
    print(f"done: {out}  ({TOTAL:.2f}s)")
