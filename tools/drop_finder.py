#!/usr/bin/env python3
"""
Drop finder: Shorts candidates from an instrumental or DJ mix, where there is
no speech for clip_finder.py to read.

It measures short-term loudness (EBU R128, 3 s window) once per second with
ffmpeg, then finds the moments where energy jumps: a quieter stretch (the
breakdown) followed by a louder one (the drop). Those are the moments that
hold a scroll on a music clip. It keeps the biggest jumps, at least --spacing
seconds apart, and prints a cut window per drop that starts a few seconds
BEFORE the drop, so the payoff lands inside the first seconds of the Short
instead of after a slow build nobody waits for.

What it does NOT do: judge musical quality or whether the visuals at that
moment are strong. Listen to every candidate and look at its frames (the
printed contact-sheet command) before cutting. Loudness finds energy, not taste.

Usage:
    python3 tools/drop_finder.py mix.mp4 [--top 8] [--spacing 240] [--lead 6] [--length 30]
        [--min-rise 3] [--vertical crop|blur]

  --lead     seconds of build-up kept before the drop (default 6)
  --length   clip length in seconds (default 30; Shorts allow up to 180)
  --vertical print cut commands that reframe 16:9 to 9:16:
               crop  fills the screen; right when the subject sits centre frame (most DJ/performer shots)
               blur  keeps the whole frame small in the middle over a blurred copy; only when
                     the edges matter (wide scenes, on-screen text). Look at the frames first.

Needs ffmpeg on PATH. About 20 s of analysis per hour of audio.
Only cut music you own or have licensed for this use.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

LINE = re.compile(r"t:\s*([\d.]+).*?S:\s*(-?[\d.]+|-inf|nan)")


def short_term(path: str) -> list:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn",
                        "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    bins = {}
    for ln in r.stderr.splitlines():
        m = LINE.search(ln)
        if not m:
            continue
        t = float(m.group(1))
        v = m.group(2)
        val = -70.0 if v in ("-inf", "nan") else max(float(v), -70.0)
        bins.setdefault(int(t), []).append(val)
    out = [sum(v) / len(v) for _, v in sorted(bins.items())]
    # The 3 s short-term window reads near-silence while it fills: copy the first full reading back.
    if len(out) > 4:
        out[:3] = [out[3]] * 3
    return out


def fmt(s: float) -> str:
    s = int(max(0, s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def main():
    ap = argparse.ArgumentParser(description="Find breakdown->drop moments in a music mix.")
    ap.add_argument("file")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--spacing", type=float, default=240, help="minimum seconds between picks")
    ap.add_argument("--lead", type=float, default=6)
    ap.add_argument("--length", type=float, default=30)
    ap.add_argument("--min-rise", type=float, default=3.0, help="smallest jump in LU worth reporting")
    ap.add_argument("--vertical", choices=["crop", "blur"])
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        print("FAIL  ffmpeg not found on PATH. Install FFmpeg, then re-run.")
        return 1
    if not os.path.isfile(a.file):
        print(f"FAIL  {a.file} not found.")
        return 1

    sec = short_term(a.file)
    if len(sec) < 60:
        print("FAIL  Under a minute of measurable audio: nothing to clip.")
        return 1
    heard = sorted(v for v in sec if v > -60)
    if not heard:
        print("FAIL  The audio is silent.")
        return 1
    med = heard[len(heard) // 2]

    def avg(lo, hi):
        xs = sec[max(0, lo):min(len(sec), hi)]
        return sum(xs) / len(xs) if xs else -70.0

    jumps = []
    for i in range(14, len(sec) - 10):
        after, before = avg(i, i + 8), avg(i - 12, i - 2)
        # A real drop lands at or above the mix's typical level, not a rise from silence to quiet.
        if after >= med - 1.5:
            jumps.append((after - before, i))
    jumps.sort(reverse=True)
    kept = []
    for rise, i in jumps:
        if rise < a.min_rise or len(kept) >= a.top:
            break
        if all(abs(i - k) >= a.spacing for _, k in kept):
            kept.append((rise, i))
    kept.sort(key=lambda x: x[1])

    quiet = sum(1 for v in sec if -60 < v < med - 12)
    silent = sum(1 for v in sec if v <= -60)
    print(f"Analysed {fmt(len(sec))} of audio. Typical short-term loudness {med:.1f} LUFS "
          f"(range {heard[0]:.1f} to {heard[-1]:.1f}).")
    if silent:
        print(f"  NOTE  {silent}s of near-silence (gaps between tracks or a dead end?).")
    print(f"  {quiet}s sit more than 12 LU below typical (deep breakdowns or transitions).\n")
    if not kept:
        print(f"No jump of {a.min_rise} LU or more. A steady mix has no obvious drop: pick moments by ear, "
              "or lower --min-rise.")
        return 0

    base = os.path.splitext(os.path.basename(a.file))[0][:40].strip().replace(" ", "_")
    base = re.sub(r"[^\w.-]", "", base) or "mix"
    vf = {
        None: "",
        "crop": ' -vf "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos"',
        "blur": (' -vf "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,'
                 'boxblur=20:5[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"'),
    }[a.vertical]
    print(f"{len(kept)} drops, biggest energy jumps at least {a.spacing:.0f}s apart:\n")
    for n, (rise, i) in enumerate(kept, 1):
        start = max(0, min(i - a.lead, len(sec) - a.length))
        end = min(start + a.length, len(sec))
        print(f"[{n}] drop at {fmt(i)}  +{rise:.1f} LU   clip {fmt(start)} -> {fmt(end)}")
        print(f"    cut:  ffmpeg -ss {start:.0f} -t {end - start:.0f} -i \"{a.file}\"{vf} -c:v libx264 -crf 20 "
              f"-preset veryfast -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart {base}_drop{n:02d}.mp4")
    print(f"\n    frames: ffmpeg -ss {max(0, kept[0][1] - a.lead):.0f} -t {a.length:.0f} -i \"{a.file}\" "
          "-vf \"fps=1/3,scale=320:-2,tile=5x2\" -frames:v 1 drop01_sheet.jpg   (repeat per drop)")
    if a.vertical == "crop":
        print("\n    crop keeps the centre ~32% of a 16:9 frame: check nothing important (logo, visualizer, text) "
              "falls off the sides, and that bottom overlays clear the bottom ~25% the app UI covers.")
    print("\nNext: listen to each drop, check its frames, keep the 3-5 strongest, add a hook overlay "
          "(track name, mood, or a question), and fade the audio out over the last ~1.5 s or end on a bar line. "
          "Cut from the master export, not a platform download: a 720p source cropped to 9:16 is upscaled about 2.7x and looks soft. "
          "Run media_check.py --platform shorts on each export.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
