"""Everything that is read from the file. No opinions here, only measurements.

One look at the picture and one at the sound, both with ffmpeg, side by side.
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from array import array
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


class MediaError(Exception):
    """The file can't be read, or ffmpeg is missing."""


def tool(name):
    """Path of ffmpeg or ffprobe. SHORTPROOF_FFMPEG_DIR wins over PATH."""
    folder = os.environ.get("SHORTPROOF_FFMPEG_DIR")
    if folder:
        path = os.path.join(folder, name)
        if os.path.exists(path) or os.path.exists(path + ".exe"):
            return path
    path = shutil.which(name)
    if not path:
        raise MediaError(
            f"{name} was not found. Install ffmpeg (https://ffmpeg.org/download.html) "
            "or point SHORTPROOF_FFMPEG_DIR at its folder."
        )
    return path


def run(*args, timeout=600):
    return subprocess.run(
        [str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )


@dataclass
class Media:
    path: str
    size_bytes: int = 0
    container: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    codec: str = ""
    pixel_format: str = ""
    transfer: str = ""
    fps: float = 0.0
    fps_average: float = 0.0
    video_duration: float = 0.0
    index_first: Optional[bool] = None  # is the index (moov) before the data? None: not an mp4/mov
    has_audio: bool = False
    audio_codec: str = ""
    audio_channels: int = 0
    audio_duration: float = 0.0
    loudness: Optional[float] = None  # LUFS, None when it could not be measured
    peak: Optional[float] = None  # dBTP
    channel_levels: List[float] = field(default_factory=list)  # RMS in dB, one per channel
    silences: List[Tuple[float, float]] = field(default_factory=list)  # start, length
    black: List[Tuple[float, float]] = field(default_factory=list)
    frozen: List[Tuple[float, float]] = field(default_factory=list)
    brightness: List[Tuple[float, float]] = field(default_factory=list)  # time, mean luma 0..255
    change: List[Tuple[float, float]] = field(default_factory=list)  # time, mean difference to the frame before
    picture_area: Optional[Tuple[float, float, float, float]] = None  # left, top, right, bottom without black bars, 0..1
    ears: List[List[float]] = field(default_factory=list)  # loudness of every 50 ms in dB, left and right (or one list)
    levels: List[float] = field(default_factory=list)  # the louder ear of every 50 ms


def _ratio(text):
    try:
        a, b = str(text).split("/")
        return float(a) / float(b) if float(b) else 0.0
    except ValueError:
        return 0.0


def _float(value, default=0.0):
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def index_first(path):
    """True if an mp4/mov can start playing before it is fully loaded (moov before mdat)."""
    with open(path, "rb") as f:
        end = f.seek(0, 2)
        at = 0
        seen_type = False
        while at + 8 <= end:
            f.seek(at)
            size, kind = struct.unpack(">I4s", f.read(8))
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
            elif size == 0:
                size = end - at
            if kind == b"ftyp":
                seen_type = True
            if kind == b"moov":
                return True
            if kind == b"mdat":
                return False
            if size < 8 or (at == 0 and not seen_type and kind not in (b"wide", b"free", b"skip", b"pnot")):
                return None
            at += size
    return None


def _probe(path):
    done = run(tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", path)
    try:
        info = json.loads(done.stdout or "{}")
    except json.JSONDecodeError:
        info = {}
    streams = info.get("streams", [])
    video = next(
        (s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None
    )
    if not video:
        reason = (done.stderr or "").strip().splitlines()
        raise MediaError(f"no video in {path}" + (f" ({reason[-1]})" if reason else ""))
    return info.get("format", {}), video, next((s for s in streams if s.get("codec_type") == "audio"), None)


def _picture(path):
    # small pictures are enough for all of this and keep it fast
    chain = (
        "scale=180:-2:flags=area,format=yuv420p,freezedetect=n=0.0008:d=2,cropdetect=limit=24:round=2:reset=0,"
        "signalstats,metadata=mode=print:file=-"
    )
    return run(tool("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-map", "0:v:0", "-an", "-vf", chain, "-f", "null", "-")


def _levels(path, ears, rate=8000, step=0.05):
    """How loud the sound is, in dB, for every 50 milliseconds: one list for each ear (or one for mono)."""
    done = subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", str(ears), "-ar", str(rate), "-f", "s16le", "-"],
        capture_output=True,
        timeout=600,
    )
    samples = array("h")
    samples.frombytes(done.stdout[: len(done.stdout) // (2 * ears) * 2 * ears])
    if sys.byteorder == "big":
        samples.byteswap()
    size = int(rate * step)
    out = []
    for ear in range(ears):
        one, levels = samples[ear::ears], []
        for at in range(0, len(one), size):
            part = one[at : at + size]
            if len(part) < size // 4:
                break
            mean = sum(x * x for x in part) / len(part)
            levels.append(round(10 * math.log10(mean / 32768**2), 1) if mean > 0 else -99.0)
        out.append(levels)
    return out


def _sound(path):
    chain = "silencedetect=n=-45dB:d=0.4,astats=measure_overall=none:measure_perchannel=RMS_level,ebur128=peak=true"
    return run(
        tool("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-vn", "-af", chain, "-f", "null", "-"
    )


def _events(text, start, length, total):
    """Pairs of start and length. An event that is still open at the end runs to the end."""
    starts = [float(x) for x in re.findall(start + r"[:=] ?(-?[\d.]+)", text)]
    lengths = [float(x) for x in re.findall(length + r"[:=] ?([\d.]+)", text)]
    out = []
    for i, at in enumerate(starts):
        at = max(0.0, at)
        out.append((at, lengths[i] if i < len(lengths) else max(0.0, total - at)))
    return out


def read(path):
    if not os.path.isfile(path):
        raise MediaError(f"no such file: {path}")
    form, video, audio = _probe(path)
    m = Media(path=str(path), size_bytes=os.path.getsize(path), container=form.get("format_name", ""))
    m.duration = _float(form.get("duration")) or _float(video.get("duration"))
    m.width, m.height = int(video.get("width", 0)), int(video.get("height", 0))
    turn = next((abs(int(_float(d["rotation"]))) for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if turn % 180 == 90:  # filmed on a phone: the file is lying on its side and says so
        m.width, m.height = m.height, m.width
    m.codec, m.pixel_format = video.get("codec_name", ""), video.get("pix_fmt", "")
    m.transfer = video.get("color_transfer", "")
    m.fps, m.fps_average = _ratio(video.get("r_frame_rate")), _ratio(video.get("avg_frame_rate"))
    m.video_duration = _float(video.get("duration")) or m.duration
    if "mp4" in m.container or "mov" in m.container:
        m.index_first = index_first(path)

    with ThreadPoolExecutor(3) as pool:
        looking = pool.submit(_picture, path)
        listening = pool.submit(_sound, path) if audio else None
        levels = pool.submit(_levels, path, 2 if int(audio.get("channels", 1)) > 1 else 1) if audio else None
        picture = looking.result()
        sound = listening.result() if listening else None
        m.ears = levels.result() if levels else []
        m.levels = [max(both) for both in zip(*m.ears)]
    if picture.returncode:
        reason = (picture.stderr or "").strip().splitlines()
        raise MediaError(f"ffmpeg could not play the picture of {path}" + (f" ({reason[-1]})" if reason else ""))
    _per_frame(m, picture.stdout)

    if audio:
        m.has_audio, m.audio_codec = True, audio.get("codec_name", "")
        m.audio_channels = int(audio.get("channels", 0))
        m.audio_duration = _float(audio.get("duration")) or m.duration
        text = sound.stderr or ""
        loud = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", text, re.M)
        peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", text, re.M)
        m.loudness = float(loud[-1]) if loud else None
        m.peak = _float(peak[-1], -99.0) if peak else None
        m.channel_levels = [_float(x, -99.0) for x in re.findall(r"RMS level dB: (-?[\d.]+|-inf|nan)", text)][: m.audio_channels or None]
        m.silences = _events(text, "silence_start", "silence_duration", m.audio_duration)
    return m


def _per_frame(m, text):
    """Turn ffmpeg's list of numbers per frame into lists of (time, value)."""
    at, now, dark, bars, freezes, lengths = 0.0, {}, [], {}, [], []

    def close():
        if "YAVG" in now:
            m.brightness.append((at, now["YAVG"]))
            m.change.append((at, now.get("YDIF", 0.0)))
            dark.append((at, now["YAVG"] < 20 and now.get("YHIGH", 0) < 24))

    for line in text.splitlines():
        if line.startswith("frame:"):
            close()
            now = {}
            found = re.search(r"pts_time:(-?[\d.]+)", line)
            at = float(found.group(1)) if found else at
            continue
        name, _, value = line.partition("=")
        if name.startswith("lavfi.signalstats."):
            now[name[18:]] = _float(value)
        elif name.startswith("lavfi.cropdetect."):
            bars[name[17:]] = _float(value)
        elif name == "lavfi.freezedetect.freeze_start":
            freezes.append(_float(value))
        elif name == "lavfi.freezedetect.freeze_duration":
            lengths.append(_float(value))
    close()
    frame = 1 / m.fps_average if m.fps_average else 1 / 30
    m.frozen = [(a, lengths[i] if i < len(lengths) else max(0.0, m.video_duration - a)) for i, a in enumerate(freezes)]
    start = None
    for t, is_dark in dark + [(dark[-1][0] + frame if dark else 0.0, False)]:
        if is_dark and start is None:
            start = t
        elif not is_dark and start is not None:
            m.black.append((start, t - start))
            start = None
    if m.width and {"x1", "x2", "y1", "y2"} <= set(bars) and bars["x2"] > bars["x1"] and bars["y2"] > bars["y1"]:
        small_w, small_h = 180, max(2, round(m.height * 180 / m.width / 2) * 2)
        m.picture_area = (
            bars["x1"] / small_w, bars["y1"] / small_h, (bars["x2"] + 1) / small_w, (bars["y2"] + 1) / small_h,
        )


def alike(path, duration):
    """How alike the first and the last picture are, 0 to 1."""
    done = run(
        tool("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-sseof", "-0.3", "-i", path, "-filter_complex",
        "[0:v]trim=end_frame=1,scale=180:320,setsar=1,format=gray,setpts=0[a];"
        "[1:v]trim=end_frame=1,scale=180:320,setsar=1,format=gray,setpts=0[b];[a][b]ssim",
        "-f", "null", "-",
    )
    found = re.search(r"All:([\d.]+)", done.stderr)
    return float(found.group(1)) if found and duration > 1 else None
