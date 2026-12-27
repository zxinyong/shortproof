import argparse
import glob
import json
import os
import sys

from . import __version__
from .checks import FIX, LOOK, check
from .media import MediaError, alike, read
from .rules import PLATFORMS
from .sheet import draw

ABOUT = """Proofread a short video before you post it.

It measures the finished file (picture, sound, format, length), says what to fix and why,
and draws one contact sheet, so you or an AI agent can see the whole video in one picture."""


def parser():
    p = argparse.ArgumentParser(
        prog="shortproof", description=ABOUT, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit code: 0 nothing to fix, 1 something to fix, 2 a file could not be read.",
    )
    p.add_argument("video", nargs="+", help="the finished file, as you would post it, or a pattern such as \"out/*.mp4\"")
    p.add_argument("-p", "--platform", action="append", choices=[*PLATFORMS, "all"], help="where it goes (default: all three)")
    p.add_argument("--json", action="store_true", help="print the result for a program or an agent")
    p.add_argument("--sheet", metavar="FILE", help="where to put the contact sheet (default: next to the video, name.sheet.jpg)")
    p.add_argument("--no-sheet", action="store_true", help="don't draw it")
    p.add_argument("--frames", type=int, default=24, metavar="N", help="pictures on the sheet (default 24)")
    p.add_argument("--strict", action="store_true", help="exit with 1 for things to look at, too")
    p.add_argument("--ignore", action="append", default=[], metavar="CHECK", help="leave out a check, for example --ignore loop")
    p.add_argument("--version", action="version", version=f"shortproof {__version__}")
    return p


def files(names):
    """Fill in patterns. Most shells do that themselves; Windows and GitHub Actions don't."""
    found = []
    for name in names:
        found += [name] if os.path.exists(name) else sorted(glob.glob(name, recursive=True)) or [name]
    return list(dict.fromkeys(found))


def look_at(path, args, platforms):
    media = read(path)
    try:
        same = alike(path, media.duration)
    except Exception:  # only a remark, never worth stopping for
        same = None
    found = [f for f in check(media, platforms, same) if f.id not in args.ignore]
    sheet = None
    if not args.no_sheet:
        sheet = args.sheet or os.path.splitext(path)[0] + ".sheet.jpg"
        draw(media, found, sheet, max(4, min(args.frames, 96)))
    return media, found, sheet


def as_text(path, media, found, sheet):
    kind = " + ".join(x for x in (media.codec, media.audio_codec) if x)
    lines = [f"{os.path.basename(path)}: {media.duration:.1f} s, {media.width}x{media.height}, {media.fps_average:.0f} fps, {kind}", ""]
    for f in found:
        if f.level in (FIX, LOOK):
            lines.append(f"{f.level.upper():5} {f.title}")
            lines += [f"      {x}" for x in (f.why, f.how) if x]
            if f.source.startswith("http"):
                lines.append(f"      {f.source}")
    fix, see = (sum(f.level == x for f in found) for x in (FIX, LOOK))
    fine = [f.title for f in found if f.level not in (FIX, LOOK)]
    if fine:
        lines.append("OK    " + "; ".join(fine))
    lines += ["", f"{fix} to fix, {see} to look at." + (f" Now open {sheet}: numbers can't tell whether the picture makes sense." if sheet else "")]
    return "\n".join(lines)


def main(argv=None):
    args = parser().parse_args(argv)
    args.video = files(args.video)
    platforms = tuple(PLATFORMS) if not args.platform or "all" in args.platform else tuple(dict.fromkeys(args.platform))
    if args.sheet and len(args.video) > 1:
        parser().error("--sheet works with one video at a time")
    code, results = 0, []
    for path in args.video:
        try:
            media, found, sheet = look_at(path, args, platforms)
        except MediaError as problem:
            code = 2
            results.append({"file": path, "error": str(problem)})
            if not args.json:
                print(f"shortproof: {problem}", file=sys.stderr)
            continue
        levels = {f.level for f in found}
        if FIX in levels or (args.strict and LOOK in levels):
            code = max(code, 1)
        if args.json:
            results.append({
                "file": path, "ok": FIX not in levels, "platforms": list(platforms), "sheet": sheet,
                "video": {"seconds": round(media.duration, 2), "width": media.width, "height": media.height,
                          "fps": round(media.fps_average, 2), "codec": media.codec, "audio": media.audio_codec or None,
                          "lufs": media.loudness, "peak_db": media.peak, "megabytes": round(media.size_bytes / 1048576, 1)},
                "findings": [f.as_dict() for f in found],
            })
        else:
            print(as_text(path, media, found, sheet))
            if path != args.video[-1]:
                print()
    if args.json:
        print(json.dumps(results[0] if len(results) == 1 else results, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
