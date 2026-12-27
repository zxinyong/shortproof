# shortproof

**Proofread a short video before you post it.** One command checks the finished file and draws the whole video as one picture, so a person, or an AI agent that can't watch video, sees what is wrong.

![Contact sheet of a broken clip: black start, frozen ending, captions under the app's buttons](docs/broken.jpg)

That clip looked finished. The tool that made it said it was. This is what `shortproof` said:

```text
noodles.mp4: 10.5 s, 1080x1920, 30 fps, h264 + aac

FIX   Almost all the sound is in the left ear
      Anyone who has only the other earbud in hears nothing. On a laptop you would never notice.
      ffmpeg -i in.mp4 -c:v copy -af pan="stereo|c0=c0|c1=c0" out.mp4
FIX   It opens on a black screen (0.47 s)
      That is the first thing people see, and it can become the cover.
      ffmpeg -ss 0.47 -i in.mp4 -c:v libx264 -crf 18 -c:a aac out.mp4
FIX   The picture stands still for the last 2.1 s
      Usually the sound was longer than the pictures.
      Cut the end, or add pictures.
OK    1080x1920; no black bars; 10.5 s; h264, 30 frames a second, 2 MB; -18 LUFS, peak -2.3 dBTP; no holes in the sound; the sound comes to an end; something happens in the first second; no fast flashing of the whole picture; first and last picture are 0% alike

3 to fix, 0 to look at. Now open noodles.sheet.jpg: numbers can't tell whether the picture makes sense.
```

## Why

Video tools and AI agents render a file, report success and move on. Nobody looks. Then the Short opens on a black screen, plays in one ear only, stands still for the last two seconds, or carries its captions exactly where TikTok puts its buttons.

It happened to us. One of our own Shorts was blocked worldwide, because it was longer than a minute and had a claimed song in it. That is why this exists.

## Install

You need Python 3.9 or newer and [ffmpeg](https://ffmpeg.org/download.html). Nothing else is installed.

```bash
pipx install git+https://github.com/zxinyong/shortproof
```

Or run it once, without installing (with [uv](https://docs.astral.sh/uv/)):

```bash
uvx --from git+https://github.com/zxinyong/shortproof shortproof my-video.mp4
```

## Use

```bash
shortproof my-video.mp4                      # checks for YouTube Shorts, TikTok and Instagram Reels
shortproof my-video.mp4 --platform youtube   # only one of them
shortproof my-video.mp4 --json               # for a program or an agent
shortproof out/*.mp4 --strict                # stop a pipeline for warnings, too
```

A one-minute video takes about six seconds on a small laptop. Your file never leaves your computer and is never changed.

`FIX` means it is wrong. `LOOK` means it may be on purpose: open that moment and decide. The exit code is 0 when there is nothing to fix, 1 when there is, and 2 when a file could not be read.

## In GitHub Actions

When a workflow renders your videos, this stops a broken one before it is uploaded. The result also appears on the summary page of the run.

```yaml
- uses: zxinyong/shortproof@v0.1.0
  with:
    video: out/*.mp4
- uses: actions/upload-artifact@v6   # keeps the contact sheets, so you can look at them
  if: always()
  with:
    name: contact-sheets
    path: out/*.sheet.jpg
```

`platform` (`youtube`, `tiktok`, `instagram`) and `strict: true` work here, too.

## What it checks

| Check | It tells you when | Where the rule comes from |
|---|---|---|
| `black` | the video opens on black (even a single frame), goes black, or ends on black | our opinion |
| `frozen` | the picture stands still for more than two seconds, or the ending is stuck | our opinion |
| `sound` | there is no sound, it is silent, it plays in one ear only, it is much too quiet or too loud, or it ends early | our opinion: no platform publishes a loudness number |
| `silence` | nothing is heard at the start, there is a hole in the middle, or the end is silent | our opinion |
| `ending` | a voice without music stops at full volume, so the last word may be cut off | our opinion |
| `flashes` | the whole picture flashes more than three times a second, which can trigger seizures | [WCAG 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold) |
| `length` | it is too long or too short, or it is **over a minute, where one claimed song blocks a Short worldwide** | [YouTube](https://support.google.com/youtube/answer/15424877), [Instagram](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media), [TikTok](https://developers.tiktok.com/doc/content-posting-api-media-requirements) |
| `format` | the codec, colours, frame rate, size or index position will cause trouble | the same pages |
| `shape`, `bars` | it is sideways, small or not 9:16, or black bars are part of the picture | [YouTube](https://support.google.com/youtube/answer/15424877), our opinion |
| `opening` | hardly anything moves in the first second | our opinion |
| `loop` | how alike the first and the last picture are (only a remark) | |

Every finding carries its source, in `--json` too. Limits live in one small file, [`rules.py`](src/shortproof/rules.py). They were read on 27 December 2026. If a page has changed, please tell us.

**The contact sheet** shows 24 moments with their times, the first and the last picture, every moment where something was found (red or yellow), and the loudness from start to end. The dark edge is the part that buttons, caption and account name can cover. It follows [Meta's advice for Reels](https://www.facebook.com/business/ads-guide/update/video/instagram-reels): 14% at the top, 35% at the bottom, 6% at the sides.

## Give it to your AI agent

An agent can't watch a video, but it can run a command and open a picture. [`skills/shortproof/SKILL.md`](skills/shortproof/SKILL.md) tells it when to do that and what to do with the answer. It works with any agent that reads skill files. For Claude Code:

```bash
git clone https://github.com/zxinyong/shortproof
mkdir -p ~/.claude/skills && cp -R shortproof/skills/shortproof ~/.claude/skills/
```

Then ask for a video as you always do. The agent checks its own work before it tells you that it is done.

In a render script, one line is enough:

```bash
npx remotion render MyShort out/short.mp4 && shortproof out/short.mp4 || exit 1
```

## What it can't do

- It doesn't know whether your video is good. It finds faults, not taste.
- It doesn't recognise copyrighted music. It only warns you at the length where a claim hurts most.
- It counts flashes of the whole picture, not of small areas. It is not a medical test.
- It doesn't read captions. Look at the dark edge of the sheet for those.
- Under music it can't hear whether the last word is whole. The last picture often shows it: a caption that stops in the middle of a sentence.

## Help

The best help is a clip that it judged wrongly: [open an issue](https://github.com/zxinyong/shortproof/issues/new/choose). [CONTRIBUTING.md](CONTRIBUTING.md) shows how to add a check in about 15 lines.

MIT licence.
