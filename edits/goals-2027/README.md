# 2027 reel: animated text

```
python3 build.py <source.mp4> <output.mp4>          # full render, about a minute on 4 cores
python3 build.py <source.mp4> <prefix> 2.2 5 19.6   # still previews at those seconds
```

Needs `ffmpeg`, Python 3, `numpy`, `Pillow` and Noto Color Emoji.

- Hook (0-3s): typewriter reveal with a cursor and key clicks.
- Seven points (3-20s): lace-edged pink notes, with a paper swish and a sparkle. Wording and timing are in `POINTS`.
- Flowers are drawn by `flowers.py` and all sounds are synthesised in `build.py`.
- Fonts (SIL Open Font License): Oranienbaum, Imperial Script, Montserrat.
