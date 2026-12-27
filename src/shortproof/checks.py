"""Every check: measurements in, findings out. Nothing here touches a file."""
from dataclasses import asdict, dataclass, field
from typing import List

from . import rules

FIX, LOOK, OK = "fix", "look", "ok"


@dataclass
class Finding:
    id: str
    level: str  # fix: wrong, change it. look: may be on purpose, go and see. ok: nothing found
    title: str
    why: str = ""
    how: str = ""  # a way to repair it
    at: List[float] = field(default_factory=list)  # seconds into the video, for the contact sheet
    source: str = rules.HOUSE

    def as_dict(self):
        return asdict(self)


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def spans(pairs, most=4):
    text = ", ".join(f"{clock(a)} for {n:.1f} s" for a, n in pairs[:most])
    return text + (f" and {len(pairs) - most} more" if len(pairs) > most else "")


def shape(m, platforms):
    if m.width > m.height:
        yield Finding(
            "shape", FIX, f"The picture lies on its side: {m.width}x{m.height}",
            "Shorts, Reels and TikTok are upright. YouTube only treats square or vertical videos as Shorts.",
            "Crop or lay it out again as 1080x1920.", source=rules.YT_SHORTS,
        )
        return
    if min(m.width, m.height) < 720:
        yield Finding(
            "shape", FIX, f"The picture is small: {m.width}x{m.height}", "It will look soft on a phone.",
            "Render at 1080x1920. Making a small file bigger afterwards does not bring the detail back.",
        )
    elif abs(m.width / m.height - 9 / 16) > 0.01:
        yield Finding(
            "shape", LOOK, f"{m.width}x{m.height} is not 9:16", "It does not fill a phone; the app puts bars around it.",
            "Render at 1080x1920 if you want the whole screen.",
        )
    elif m.width < 1080:
        yield Finding("shape", LOOK, f"{m.width}x{m.height}: below 1080x1920", "Fine, but not as sharp as it could be.")
    else:
        yield Finding("shape", OK, f"{m.width}x{m.height}")


def bars(m, platforms):
    if not m.picture_area:
        return
    left, top, right, bottom = m.picture_area
    if (bottom - top) < 0.94 or (right - left) < 0.94:
        edges = [n for n, x in (("top", top), ("bottom", 1 - bottom), ("left", left), ("right", 1 - right)) if x > 0.03]
        yield Finding(
            "bars", LOOK, f"Black bars are part of the picture ({', '.join(edges)})",
            f"The picture itself uses only {(bottom - top) * (right - left):.0%} of the screen.",
            "Zoom in, or put something in that space.", at=[m.duration / 2],
        )
    else:
        yield Finding("bars", OK, "no black bars")


def length(m, platforms):
    bad = False
    for key in platforms:
        p = rules.PLATFORMS[key]
        if m.duration > p["longest"] + 0.05 or m.duration < p["shortest"]:
            bad = True
            limit = f"at most {p['longest']} s" if m.duration > p["longest"] else f"at least {p['shortest']} s"
            yield Finding("length", FIX, f"{m.duration:.1f} s does not fit {p['name']} ({limit})", source=p["source"])
    if "youtube" in platforms and 60 < m.duration <= 180:
        bad = True
        yield Finding(
            "length", LOOK, f"{m.duration:.1f} s: over a minute, so any claimed music blocks it on YouTube",
            "A Short longer than one minute with an active Content ID claim is blocked worldwide, not just demonetised.",
            "Use music you own or a licence that covers YouTube, or stay under 60 s.", source=rules.YT_SHORTS,
        )
    if not bad:
        yield Finding("length", OK, f"{m.duration:.1f} s")


def file_format(m, platforms):
    bad = False
    if m.index_first is False:
        bad = True
        yield Finding(
            "format", FIX if "instagram" in platforms else LOOK, "The file's index is at the end (no fast start)",
            "Instagram's publishing API asks for it at the front, and YouTube recommends it.",
            "ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4", source=rules.INSTAGRAM_API,
        )
    if m.codec not in ("h264", "hevc"):
        bad = True
        yield Finding(
            "format", FIX if "instagram" in platforms else LOOK, f"Video codec is {m.codec}, not H.264 or HEVC",
            "Instagram accepts only these two.", "ffmpeg -i in -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac out.mp4",
            source=rules.INSTAGRAM_API,
        )
    if m.pixel_format and not m.pixel_format.startswith(("yuv420p", "yuvj420p", "nv12", "p010")):
        bad = True
        yield Finding(
            "format", FIX, f"Colours are stored as {m.pixel_format}", "Many phones can't play anything but 4:2:0.",
            "Add -pix_fmt yuv420p when you encode.", source=rules.INSTAGRAM_API,
        )
    if m.transfer in ("smpte2084", "arib-std-b67"):
        bad = True
        yield Finding(
            "format", LOOK, "The video is HDR", "Apps convert it in their own way, so colours can look washed out.",
            "Convert it to normal (SDR, BT.709) colours yourself and check them.",
        )
    if m.fps and m.fps_average and abs(m.fps - m.fps_average) / m.fps > 0.02:
        bad = True
        yield Finding(
            "format", LOOK, f"The frame rate changes ({m.fps_average:.1f} on average, {m.fps:.1f} stated)",
            "Sound and picture can drift apart after the app converts it. Screen recordings do this.",
            "ffmpeg -i in.mp4 -vf fps=30 -c:a copy out.mp4",
        )
    for key in platforms:
        p = rules.PLATFORMS[key]
        if p["fps"] and m.fps_average and not p["fps"][0] - 0.05 <= m.fps_average <= p["fps"][1] + 0.05:
            bad = True
            yield Finding(
                "format", FIX, f"{m.fps_average:.1f} frames a second does not fit {p['name']} ({p['fps'][0]} to {p['fps'][1]})",
                source=p["source"],
            )
        if p["megabytes"] and m.size_bytes > p["megabytes"] * 1024 * 1024:
            bad = True
            yield Finding(
                "format", FIX, f"{m.size_bytes / 1048576:.0f} MB is too big for {p['name']} ({p['megabytes']} MB)",
                how="Encode with a higher -crf (20 to 23).", source=p["source"],
            )
    if not bad:
        yield Finding("format", OK, f"{m.codec}, {m.fps_average:.0f} frames a second, {m.size_bytes / 1048576:.0f} MB")


def sound(m, platforms):
    if not m.has_audio:
        yield Finding("sound", LOOK, "There is no sound track", "Fine if you add a sound in the app. A mistake otherwise.")
        return
    heard = [x for x in m.channel_levels if x > -60]
    if not heard or (m.loudness is not None and m.loudness < -50):
        yield Finding("sound", FIX, "The sound track is silent", "There is a track, but nothing on it.", at=[0.0])
        return
    if len(m.channel_levels) == 2 and abs(m.channel_levels[0] - m.channel_levels[1]) > 12:
        side = "left" if m.channel_levels[0] > m.channel_levels[1] else "right"
        yield Finding(
            "sound", FIX, f"Almost all the sound is in the {side} ear", "Anyone who has only the other earbud in hears nothing. On a laptop you would never notice.",
            f"ffmpeg -i in.mp4 -c:v copy -af pan=\"stereo|c0=c{int(side == 'right')}|c1=c{int(side == 'right')}\" out.mp4",
        )
    if m.audio_duration < m.video_duration - 0.5:
        yield Finding(
            "sound", LOOK, f"The sound stops {m.video_duration - m.audio_duration:.1f} s before the picture", at=[m.audio_duration],
        )
    if m.loudness is not None and not -18 <= m.loudness <= -11:
        quiet = m.loudness < -18
        yield Finding(
            "sound", LOOK, f"{'Quiet' if quiet else 'Very loud'}: {m.loudness:.0f} LUFS",
            "Next to other videos it will sound weak, and people don't turn it up, they swipe." if quiet
            else "Apps turn loud videos down, so all you get is squashed sound.",
            "ffmpeg -i in.mp4 -c:v copy -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 48000 out.mp4",
        )
    if m.peak is not None and m.peak > -0.3:
        yield Finding(
            "sound", LOOK, f"The loudest point is {m.peak:+.1f} dBTP, right at the limit", "It can crackle after the app compresses it.",
            "Turn it down until the peak is at -1 dBTP or lower.",
        )
    yield Finding("sound", OK, f"{m.loudness:.0f} LUFS, peak {m.peak:.1f} dBTP" if m.loudness is not None else "has sound")


def silence(m, platforms):
    if not m.has_audio or not [x for x in m.channel_levels if x > -60]:
        return
    end = m.video_duration
    quiet = [(a, min(n, end - a)) for a, n in m.silences if a < end]
    start = [q for q in quiet if q[0] < 0.05 and q[1] >= 0.5]
    tail = [q for q in quiet if q[0] + q[1] > end - 0.15 and q[1] >= 1.0 and q not in start]
    middle = [q for q in quiet if q[1] >= 1.5 and q not in start and q not in tail]
    if start:
        yield Finding(
            "silence", LOOK, f"Nothing can be heard for the first {start[0][1]:.1f} s",
            "The first second decides whether people stay.", "Start with a sound or the first word.", at=[0.0],
        )
    if middle:
        yield Finding(
            "silence", LOOK, f"Complete silence at {spans(middle)}", "Real pauses still have music or room sound under them. "
            "A hole like this is often a lost clip.", at=[q[0] for q in middle],
        )
    if tail:
        yield Finding(
            "silence", LOOK, f"The last {tail[0][1]:.1f} s are silent", "People think it is over and leave before the end.",
            "Cut the end, or let the music run to the last frame.", at=[tail[0][0]],
        )
    if not (start or middle or tail):
        yield Finding("silence", OK, "no holes in the sound")


def cut_off(m, platforms):
    """A last word that is chopped shows as sound at full level right up to the last frame.

    Under music nearly every short ends like that. In 82 clips with music this warning came 66 times and was right 5 times,
    so it is only given when the sound has real pauses: a voice alone.
    """
    if len(m.levels) < 60:
        return
    normal, last = sorted(m.levels)[len(m.levels) // 2], max(m.levels[-3:])  # the last 150 milliseconds
    loud = sorted(m.levels)[len(m.levels) * 3 // 4]
    pauses = sum(x < loud - 20 for x in m.levels) / len(m.levels)
    if last > normal - 3 and last > -30 and pauses < 0.08:
        yield Finding("ending", OK, "the sound runs on to the last frame (under music, numbers can't tell whether the last word is whole)")
    elif last > normal - 3 and last > -30:
        yield Finding(
            "ending", LOOK, "The voice stops at full volume on the last frame", "The last word is probably cut off.",
            "Listen to the last second.",
            at=[max(0.0, m.duration - 0.4)],
        )
    else:
        yield Finding("ending", OK, "the sound comes to an end")


def black(m, platforms):
    start = [b for b in m.black if b[0] < 0.02]
    end = [b for b in m.black if b[0] + b[1] > m.video_duration - 0.05 and b not in start and b[1] >= 0.3]
    middle = [b for b in m.black if b not in start and b not in end and b[1] >= 0.4]
    if start:
        yield Finding(
            "black", FIX, f"It opens on a black screen ({start[0][1]:.2f} s)",
            "That is the first thing people see, and it can become the cover.",
            f"ffmpeg -ss {start[0][1]:.2f} -i in.mp4 -c:v libx264 -crf 18 -c:a aac out.mp4", at=[0.0],
        )
    if middle:
        yield Finding("black", LOOK, f"Black screen at {spans(middle)}", "Often a clip that did not load.", at=[b[0] for b in middle])
    if end:
        yield Finding("black", LOOK, f"It ends on {end[0][1]:.1f} s of black", "It breaks the loop.", "Cut it.", at=[end[0][0]])
    if not (start or middle or end):
        yield Finding("black", OK, "no black screens")


def frozen(m, platforms):
    end = [f for f in m.frozen if f[0] + f[1] > m.video_duration - 0.1]
    middle = [f for f in m.frozen if f not in end]
    if end:
        yield Finding(
            "frozen", FIX if end[0][1] < m.video_duration * 0.9 else LOOK,
            f"The picture stands still for the last {end[0][1]:.1f} s" if end[0][1] < m.video_duration * 0.9 else "The picture never moves",
            "Usually the sound was longer than the pictures.", "Cut the end, or add pictures.", at=[min(end[0][0] + 1, m.duration - 0.1)],
        )
    if middle:
        yield Finding(
            "frozen", LOOK, f"Nothing moves at {spans(middle)}", "Fine for a planned pause. Otherwise a clip got stuck.",
            at=[f[0] + 0.5 for f in middle],
        )
    if not m.frozen:
        yield Finding("frozen", OK, "the picture keeps moving")


def opening(m, platforms):
    first = [v for t, v in m.change if 0 < t <= 1.0]
    rest = sorted(v for t, v in m.change if t > 1.0)
    if len(first) < 5 or len(rest) < 30:
        return
    if sum(first) / len(first) < 0.25 and rest[len(rest) // 2] > 0.5:
        yield Finding(
            "opening", LOOK, "Hardly anything moves in the first second", "The rest of the video moves more than its opening.",
            "Start in the middle of the action.", at=[0.0, 1.0],
        )
    else:
        yield Finding("opening", OK, "something happens in the first second")


def _light(luma):
    """Mean luma (16 to 235) as relative luminance, 0 to 1."""
    v = min(1.0, max(0.0, (luma - 16) / 219))
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def flashes(m, platforms):
    """Counts light-dark-light swings of the whole picture. Small flashing areas are not measured."""
    turns, way, low, high = [], 0, None, None
    for t, y in m.brightness:
        v = _light(y)
        if low is None:
            low = high = v
        low, high = min(low, v), max(high, v)
        if way >= 0 and high - v >= 0.1 and v < 0.8:
            if way or high - v >= 0.1:
                turns.append(t)
            way, low, high = -1, v, v
        elif way <= 0 and v - low >= 0.1 and low < 0.8:
            turns.append(t)
            way, low, high = 1, v, v
    worst, start = 0, 0.0
    for i, t in enumerate(turns):
        n = sum(1 for x in turns[i:] if x < t + 1)
        if n > worst:
            worst, start = n, t
    if worst > 6:
        yield Finding(
            "flashes", FIX, f"The whole picture flashes {worst // 2} times within one second, at {clock(start)}",
            "More than three flashes a second can trigger seizures in people with photosensitive epilepsy.",
            "Slow the flashes down or make them weaker.", at=[start], source=rules.WCAG_FLASHES,
        )
    else:
        yield Finding("flashes", OK, "no fast flashing of the whole picture", source=rules.WCAG_FLASHES)


def loop(m, platforms, alike=None):
    if alike is not None:
        yield Finding("loop", OK, f"first and last picture are {alike:.0%} alike" + (" (it loops)" if alike > 0.6 else ""))


ALL = [shape, bars, length, file_format, sound, silence, cut_off, black, frozen, opening, flashes]


def check(m, platforms=("youtube", "tiktok", "instagram"), alike=None):
    found = [f for test in ALL for f in test(m, platforms)] + list(loop(m, platforms, alike))
    return sorted(found, key=lambda f: (FIX, LOOK, OK).index(f.level))
