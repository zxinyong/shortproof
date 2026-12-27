"""Small test videos, made on the spot with ffmpeg. Nothing is downloaded."""
import os
import subprocess

from shortproof.media import tool

PICTURE = "testsrc2=s=1080x1920:r=30:d={d}"
VOICE = "aevalsrc='0.35*sin(2*PI*220*t)*(0.55+0.45*cos(2*PI*3*t))|0.35*sin(2*PI*220*t)*(0.55+0.45*cos(2*PI*3*t))':s=48000:d={d}"


def make(folder, name, picture=PICTURE, sound=VOICE, d=6, vf=None, af="afade=t=out:st=5.4:d=0.6", extra=(), faststart=True):
    out = os.path.join(folder, name)
    cmd = [tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", picture.format(d=d)]
    if sound:
        cmd += ["-f", "lavfi", "-i", sound.format(d=d)]
    if vf:
        cmd += ["-vf", vf]
    if sound and af:
        cmd += ["-af", af]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000"]
    cmd += ["-movflags", "+faststart"] if faststart else []
    done = subprocess.run([*cmd, *extra, out], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr[-600:])
    return out
