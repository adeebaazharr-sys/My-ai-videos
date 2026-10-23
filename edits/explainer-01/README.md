# Explainer 01: edit

Rebuilds the edited vertical explainer from the original phone recording.

```
python3 build.py <original.mov> <work_dir> <output.mp4>
```

Needs `ffmpeg`, Python 3, `numpy` and `Pillow`. All sound effects and the music bed are synthesised by `sfx.py`, so the edit uses no third-party audio.

## What the edit does
- Removes dead air (≈34s → ≈30.5s of speech) and adds punch-in zooms that crop out the ceiling, with a slow push-in on every shot.
- Adds a white flash and a whoosh on each camera change (3.8s, 11.9s, 16.9s in the source).
- Adds numbered badges with a pop and a ding, synced to the 1-2-3 finger count.
- Adds a progress bar and a closing card ("Found this helpful? + Follow").
- Voice: high-pass, EQ, compression and loudness normalisation to −14 LUFS. The music bed ducks under the voice.

## Adding text (once the script is known)
- `captions.json`: word timings in **source** time, `[{"w": "word", "s": 1.20, "e": 1.48}, ...]`.
  The build turns these into word-by-word captions with the active word highlighted.
- `config.json`: `{"title": "hook title", "handle": "@yourhandle", "keywords": ["words", "to", "colour"]}`.
