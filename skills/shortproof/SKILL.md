---
name: shortproof
description: Check a finished vertical video (YouTube Short, TikTok, Instagram Reel) before saying it is done or posting it. Use after rendering, editing, cutting or downloading a short video, or when someone asks why a clip looks or sounds wrong.
---

# Proofread a short video

You can't watch a video. Rendering without an error says nothing about black frames, sound in one ear, a frozen ending or captions under the app's buttons. So check the file, then look at it.

1. Run it on the finished file, the one that will be posted:

   ```bash
   shortproof out/video.mp4 --json
   ```

   If the command is missing: `uvx --from git+https://github.com/zxinyong/shortproof shortproof out/video.mp4 --json`. It needs ffmpeg. Ask before you install anything.

2. **Open the contact sheet** (the path is in `sheet`) and look at every picture. The numbers can't tell you whether the picture makes sense. Go through these:
   - Does the first picture show what the video is about?
   - Are captions or faces in the dark edge? The app's buttons and text can cover that part.
   - Is anything missing, doubled, cut off, stretched or empty?
   - Does the caption in the last picture end a sentence? If not, the voice is probably cut off, too.
   - Do two pictures in a row look the same although the story went on?

   To see one moment large: `ffmpeg -ss 12.4 -i out/video.mp4 -frames:v 1 look.jpg`

3. Act on the findings:
   - `fix`: repair the source and render again. `how` often holds a command. Don't hide a finding with `--ignore`.
   - `look`: go to the seconds in `at` and decide whether it was meant. If it was, say so in one sentence.

4. Run it again on the new file, until nothing is left to fix. Then report what you found, what you changed and what you left on purpose.

Never call a video finished because the render ended without an error. If you could not run the check or open the sheet, say that.
