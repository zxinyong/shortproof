import contextlib
import io
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from shortproof import cli
from shortproof.checks import FIX, LOOK, OK, check, clock
from shortproof.media import Media, MediaError, read
from tests.clips import make

FULL = "volume=0dB,afade=t=out:st=5.4:d=0.6"
BROKEN = {
    # name: (how the clip is made, the check that must notice it, how bad)
    "black-start": (dict(vf="drawbox=c=black:t=fill:enable='lt(t,0.4)'"), "black", FIX),
    "one-black-frame": (dict(vf="drawbox=c=black:t=fill:enable='lt(n,1)'"), "black", FIX),
    "black-hole": (dict(vf="drawbox=c=black:t=fill:enable='between(t,3,3.7)'"), "black", LOOK),
    "frozen-end": (dict(vf="trim=end=3,tpad=stop_mode=clone:stop_duration=3"), "frozen", FIX),
    "one-ear": (dict(af="pan=stereo|c0=c0|c1=0*c1," + FULL), "sound", FIX),
    "quiet": (dict(af="volume=-24dB," + FULL), "sound", LOOK),
    "silent-track": (dict(sound="anullsrc=r=48000:cl=stereo:d={d}"), "sound", FIX),
    "no-sound": (dict(sound=None), "sound", LOOK),
    "late-start": (dict(af="volume=0:enable='lt(t,1.2)'," + FULL), "silence", LOOK),
    "hole-in-sound": (dict(af="volume=0:enable='between(t,2,4)'," + FULL), "silence", LOOK),
    "silent-end": (dict(af="volume=0:enable='gt(t,4)'"), "silence", LOOK),
    "cut-word": (dict(af="volume=0:enable='between(mod(t,1.5),1.05,1.4)'"), "ending", LOOK),
    "sideways": (dict(picture="testsrc2=s=1920x1080:r=30:d={d}"), "shape", FIX),
    "small": (dict(picture="testsrc2=s=360x640:r=30:d={d}"), "shape", FIX),
    "square": (dict(picture="testsrc2=s=1080x1080:r=30:d={d}"), "shape", LOOK),
    "bars": (dict(picture="testsrc2=s=1080x608:r=30:d={d}", vf="pad=1080:1920:0:656:black"), "bars", LOOK),
    "index-at-end": (dict(faststart=False), "format", FIX),
    "15-fps": (dict(picture="testsrc2=s=1080x1920:r=15:d={d}"), "format", FIX),
    "flashing": (dict(vf="drawbox=c=white:t=fill:enable='between(t,2,4)*lt(mod(n,6),3)',"
                         "drawbox=c=black:t=fill:enable='between(t,2,4)*gte(mod(n,6),3)'"), "flashes", FIX),
    "still-opening": (dict(vf="trim=start=1,setpts=PTS-STARTPTS,tpad=start_mode=clone:start_duration=1.2"), "opening", LOOK),
}


class BrokenClips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        jobs = {name: recipe for name, (recipe, _, _) in BROKEN.items()}
        jobs["good"] = {}
        jobs["loop"] = dict(af="volume=0dB")
        with ThreadPoolExecutor(4) as pool:
            files = pool.map(lambda n: make(cls.tmp.name, n + ".mp4", **jobs[n]), jobs)
            cls.path = dict(zip(jobs, files))
        cls.media = {n: read(p) for n, p in cls.path.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def levels(self, name):
        out = {}
        for f in check(self.media[name]):
            out.setdefault(f.id, f.level)  # sorted: the worst one of each check comes first
        return out

    def test_a_good_clip_passes_everything(self):
        self.assertEqual({k: v for k, v in self.levels("good").items() if v != OK}, {})

    def test_music_that_runs_to_the_end_is_no_fault(self):
        self.assertEqual(self.levels("loop")["ending"], OK)

    def test_every_fault_is_noticed(self):
        for name, (_, wanted, level) in BROKEN.items():
            with self.subTest(name):
                self.assertEqual(self.levels(name).get(wanted), level)

    def test_nothing_else_is_called_broken(self):
        # one fault must not set off alarms in other checks
        allowed = {"silent-track": {"silence"}, "small": {"format"}}
        for name, (_, wanted, _) in BROKEN.items():
            with self.subTest(name):
                others = {k for k, v in self.levels(name).items() if v == FIX and k != wanted}
                self.assertLessEqual(others, allowed.get(name, set()))

    def test_command_line(self):
        def call(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(list(args))
            return code, out.getvalue(), err.getvalue()

        code, out, _ = call(self.path["good"])
        self.assertEqual(code, 0)
        sheet = os.path.splitext(self.path["good"])[0] + ".sheet.jpg"
        self.assertGreater(os.path.getsize(sheet), 20000)
        self.assertIn(sheet, out)

        code, out, _ = call(self.path["black-start"], "--json", "--no-sheet")
        result = json.loads(out)
        self.assertEqual((code, result["ok"], result["sheet"]), (1, False, None))
        self.assertEqual(result["findings"][0]["id"], "black")
        self.assertEqual(result["video"]["width"], 1080)

        self.assertEqual(call(self.path["quiet"], "--no-sheet")[0], 0)
        self.assertEqual(call(self.path["quiet"], "--no-sheet", "--strict")[0], 1)
        self.assertEqual(call(self.path["black-start"], "--no-sheet", "--ignore", "black")[0], 0)
        code, _, err = call("not-there.mp4")
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_patterns(self):
        here = os.path.join(self.tmp.name, "patterns")
        os.makedirs(here)
        for name in ("b.mp4", "a.mp4", "a[1].mp4", "note.txt"):
            open(os.path.join(here, name), "w").close()
        every, one = os.path.join(here, "*.mp4"), os.path.join(here, "a[1].mp4")
        self.assertEqual([os.path.basename(f) for f in cli.files([every])], ["a.mp4", "a[1].mp4", "b.mp4"])
        self.assertEqual(cli.files([one, one]), [one])  # a real file wins over a pattern, and nothing is read twice
        self.assertEqual(cli.files(["not-there-*.mp4"]), ["not-there-*.mp4"])  # so that the error names it

    def test_the_index_only_matters_where_a_platform_says_so(self):
        found = {f.id: f.level for f in check(self.media["index-at-end"], ("youtube",)) if f.level != OK}
        self.assertEqual(found, {"format": LOOK})


class Numbers(unittest.TestCase):
    """Rules that need no file."""

    def media(self, **more):
        base = dict(path="x.mp4", duration=30.0, video_duration=30.0, width=1080, height=1920, codec="h264",
                    pixel_format="yuv420p", fps=30.0, fps_average=30.0, index_first=True, size_bytes=10_000_000)
        return Media(**{**base, **more})

    def found(self, m, name, platforms=("youtube", "tiktok", "instagram")):
        return [(f.level, f.title) for f in check(m, platforms) if f.id == name]

    def test_length(self):
        self.assertEqual(self.found(self.media(), "length")[0][0], OK)
        self.assertEqual(self.found(self.media(duration=75.0), "length")[0][0], LOOK)  # claimed music blocks it
        self.assertEqual(self.found(self.media(duration=75.0), "length", ("tiktok",))[0][0], OK)
        self.assertEqual(self.found(self.media(duration=200.0), "length")[0][0], FIX)
        self.assertEqual(self.found(self.media(duration=2.0), "length", ("instagram",))[0][0], FIX)

    def test_size_and_frame_rate(self):
        self.assertEqual(self.found(self.media(size_bytes=400 * 2**20), "format", ("instagram",))[0][0], FIX)
        self.assertEqual(self.found(self.media(size_bytes=400 * 2**20), "format", ("tiktok",))[0][0], OK)
        self.assertEqual(self.found(self.media(fps=60.0, fps_average=41.0), "format")[0][0], LOOK)
        self.assertEqual(self.found(self.media(fps=23.976, fps_average=23.976), "format")[0][0], OK)

    def test_every_finding_says_why_or_names_a_page(self):
        bad = self.media(duration=901.0, width=1920, height=1080, codec="vp9", index_first=False, transfer="smpte2084")
        for f in check(bad):
            self.assertTrue(f.level == OK or f.why or f.source.startswith("https://"), f.title)

    def test_clock(self):
        self.assertEqual((clock(0), clock(9.96), clock(75.5)), ("0:00.0", "0:10.0", "1:15.5"))

    def test_not_a_video(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "notes.mp4")
            with open(path, "w") as f:
                f.write("this is not a video")
            with self.assertRaises(MediaError):
                read(path)


if __name__ == "__main__":
    unittest.main()
