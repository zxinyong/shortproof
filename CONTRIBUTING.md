# Contributing

Run the tests (they make their own small clips with ffmpeg, in about 15 seconds):

```bash
PYTHONPATH=src python -m unittest
```

If ffmpeg is not on your PATH, set `SHORTPROOF_FFMPEG_DIR` to its folder.

## Add a check

1. **Measure.** If the number isn't there yet, add it to `Media` in [`media.py`](src/shortproof/media.py). Keep it to the one pass over the picture and the one over the sound. A second pass makes every run slower.
2. **Judge.** Write a function in [`checks.py`](src/shortproof/checks.py) that takes the measurements and yields a `Finding`, and add it to `ALL`:

   ```python
   def too_fast(m, platforms):
       if m.fps_average > 60:
           yield Finding("speed", LOOK, f"{m.fps_average:.0f} frames a second", "why it matters", "how to repair it")
   ```

3. **Prove it.** Add a broken clip to `BROKEN` in [`test_shortproof.py`](tests/test_shortproof.py). One more test makes sure that the good clip still passes and that no other check starts to complain.

## What belongs here

- `fix` is for things that are wrong for everybody. Anything that somebody could want on purpose is `look`.
- A limit of a platform needs a link to that platform's own page. Everything else is marked as our opinion.
- No dependencies besides Python and ffmpeg.
- Words a creator understands: what is wrong, why it matters, how to repair it.
