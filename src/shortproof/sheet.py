"""One picture that shows the whole video: frames, times, covered areas, loudness and problems.

An AI agent can't watch a video, but it can open this. Drawn without any imaging library.
"""
import subprocess
from concurrent.futures import ThreadPoolExecutor

from .media import MediaError, tool
from .rules import COVERED

INK, PAPER, GREY, RED, AMBER, BLUE, WAVE = (
    (240, 240, 240), (24, 25, 28), (130, 132, 138), (255, 77, 77), (255, 184, 61), (90, 200, 250), (120, 170, 255),
)
DIM = bytes(int(v * 0.5) for v in range(256))

# 5x7 letters, one number per row, highest bit on the left
_F = {
    "0": "14 17 19 21 25 17 14", "1": "4 12 4 4 4 4 14", "2": "14 17 1 2 4 8 31", "3": "31 2 4 2 1 17 14",
    "4": "2 6 10 18 31 2 2", "5": "31 16 30 1 1 17 14", "6": "6 8 16 30 17 17 14", "7": "31 1 2 4 8 8 8",
    "8": "14 17 17 14 17 17 14", "9": "14 17 17 15 1 2 12", "A": "14 17 17 31 17 17 17", "B": "30 17 17 30 17 17 30",
    "C": "14 17 16 16 16 17 14", "D": "28 18 17 17 17 18 28", "E": "31 16 16 30 16 16 31", "F": "31 16 16 30 16 16 16",
    "G": "14 17 16 23 17 17 15", "H": "17 17 17 31 17 17 17", "I": "14 4 4 4 4 4 14", "J": "7 2 2 2 2 18 12",
    "K": "17 18 20 24 20 18 17", "L": "16 16 16 16 16 16 31", "M": "17 27 21 21 17 17 17", "N": "17 17 25 21 19 17 17",
    "O": "14 17 17 17 17 17 14", "P": "30 17 17 30 16 16 16", "Q": "14 17 17 17 21 18 13", "R": "30 17 17 30 20 18 17",
    "S": "15 16 16 14 1 1 30", "T": "31 4 4 4 4 4 4", "U": "17 17 17 17 17 17 14", "V": "17 17 17 17 17 10 4",
    "W": "17 17 17 21 21 21 10", "X": "17 17 10 4 10 17 17", "Y": "17 17 17 10 4 4 4", "Z": "31 1 2 4 8 16 31",
    ".": "0 0 0 0 0 12 12", ":": "0 12 12 0 12 12 0", "-": "0 0 0 31 0 0 0", "%": "24 25 2 4 8 19 3",
    "/": "0 1 2 4 8 16 0", "+": "0 4 4 31 4 4 0", "(": "2 4 8 8 8 4 2", ")": "8 4 2 2 2 4 8", ",": "0 0 0 0 12 4 8", " ": "0 0 0 0 0 0 0",
}
FONT = {k: [int(x) for x in v.split()] for k, v in _F.items()}


class Canvas:
    def __init__(self, width, height, colour=PAPER):
        self.w, self.h = width, height
        self.px = bytearray(bytes(colour) * (width * height))

    def box(self, x, y, w, h, colour):
        x0, x1 = max(0, x), min(self.w, x + w)
        if x1 <= x0:
            return
        line = bytes(colour) * (x1 - x0)
        for row in range(max(0, y), min(self.h, y + h)):
            at = (row * self.w + x0) * 3
            self.px[at : at + len(line)] = line

    def frame(self, x, y, w, h, colour, thick=2):
        for a in ((x, y, w, thick), (x, y + h - thick, w, thick), (x, y, thick, h), (x + w - thick, y, thick, h)):
            self.box(*a, colour)

    def dim(self, x, y, w, h):
        for row in range(y, y + h):
            at = (row * self.w + x) * 3
            self.px[at : at + w * 3] = self.px[at : at + w * 3].translate(DIM)

    def paste(self, x, y, w, h, rgb):
        for row in range(h):
            at = ((y + row) * self.w + x) * 3
            self.px[at : at + w * 3] = rgb[row * w * 3 : (row + 1) * w * 3]

    def text(self, x, y, words, colour=INK, size=2):
        for letter in words.upper():
            for r, bits in enumerate(FONT.get(letter, FONT["-"])):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        self.box(x + c * size, y + r * size, size, size, colour)
            x += 6 * size
        return x

    def save(self, path):
        done = subprocess.run(
            [tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.w}x{self.h}", "-i", "-",
             "-frames:v", "1", "-q:v", "3", "-update", "1", str(path)],
            input=bytes(self.px), capture_output=True,
        )
        if done.returncode:
            raise MediaError(f"could not write {path}: {done.stderr.decode(errors='replace').strip()[-200:]}")


def _grab(path, at, w, h):
    done = subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-ss", f"{at:.3f}", "-i", str(path), "-map", "0:v:0", "-frames:v", "1", "-vf",
         f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x18191c",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
    )
    return done.stdout if len(done.stdout) == w * h * 3 else None


def times(media, findings, count):
    """Evenly spread pictures, with the first and the last one, plus every moment something was found."""
    last = max(0.0, media.video_duration - 1.5 / (media.fps_average or 30))
    spread = {round(last * i / (count - 1), 2): None for i in range(count)}
    order = {"fix": 0, "look": 1}
    marks = sorted((order[f.level], min(max(0.0, t), last), f.id) for f in findings if f.level in order for t in f.at)
    for level, t, name in marks[:count]:
        near = min(spread, key=lambda s: abs(s - t))
        if abs(near - t) > last / (count - 1) / 6:
            near = round(t, 2)
            spread[near] = None
        if spread[near] is None:
            spread[near] = (level, name)
    while len(spread) > count:  # make room: drop the plain picture with the closest neighbours
        t = sorted(spread)
        plain = [i for i in range(1, len(t) - 1) if spread[t[i]] is None]
        if not plain:
            break
        del spread[t[min(plain, key=lambda i: t[i + 1] - t[i - 1])]]
    return sorted(spread.items())


def draw(media, findings, out, count=24, columns=8, covered=True):
    w = 180
    h = 320 if media.height >= media.width else 102
    shown = times(media, findings, count)
    rows = -(-len(shown) // columns)
    gap, label, head, foot = 6, 22, 34, 116
    c = Canvas(columns * (w + gap) + gap, head + rows * (h + label + gap) + foot)
    x = c.text(gap, 10, f"{media.duration:.1f} S  {media.width}X{media.height}  ", INK)
    if covered:
        c.text(x, 10, "DARK EDGE: BUTTONS AND CAPTION CAN COVER IT", GREY)
    with ThreadPoolExecutor(4) as pool:
        pictures = list(pool.map(lambda s: _grab(media.path, s[0], w, h), shown))
    top, bottom, left, right = COVERED
    for i, ((t, mark), rgb) in enumerate(zip(shown, pictures)):
        x, y = gap + i % columns * (w + gap), head + i // columns * (h + label + gap)
        colour = (RED, AMBER)[mark[0]] if mark else None
        c.text(x + 2, y + 4, f"{t:.1f}" + (f" {mark[1]}" if mark else ""), colour or GREY)
        y += label
        if rgb:
            c.paste(x, y, w, h, rgb)
            if covered and media.height > media.width:
                a, b, l, r = round(h * top), round(h * bottom), round(w * left), round(w * right)
                for area in ((x, y, w, a), (x, y + h - b, w, b), (x, y + a, l, h - a - b), (x + w - r, y + a, r, h - a - b)):
                    c.dim(*area)
        else:
            c.box(x, y, w, h, (50, 20, 20))
        if colour:
            c.frame(x, y, w, h, colour, 3)

    # the sound, from left to right, with a mark for every problem
    y, tall, wide = c.h - foot + 8, foot - 16, c.w - 2 * gap
    c.box(gap, y, wide, tall, (34, 36, 41))
    if media.levels:
        part = tall // len(media.ears)
        for ear, levels in enumerate(media.ears):
            for col in range(wide):
                level = levels[int(col / wide * len(levels))]
                size = round(max(0.0, min(1.0, (level + 60) / 60)) * (part - 4))
                c.box(gap + col, y + ear * part + (part - size) // 2, 1, max(1, size), WAVE)
            if len(media.ears) == 2:
                c.box(gap, y + ear * part + 2, 18, 20, PAPER)
                c.text(gap + 4, y + ear * part + 5, "LR"[ear], INK)
    else:
        c.text(gap + 8, y + tall // 2 - 7, "NO SOUND TRACK", RED)
    for t, mark in shown:
        if mark and media.duration:
            c.box(gap + int(min(t / media.duration, 0.998) * wide), y, 3, tall, (RED, AMBER)[mark[0]])
    c.save(out)
    return out
