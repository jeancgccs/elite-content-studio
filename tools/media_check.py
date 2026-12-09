#!/usr/bin/env python3
"""
Media check: is this rendered file ready to upload? Measures the file with
ffprobe/ffmpeg and prints pass/fail lines with tips, never a single score.

Checks: container, video codec and pixel format (8-bit 4:2:0 plays everywhere),
shape and resolution for the platform, frame rate (and variable frame rate),
HDR transfer (looks washed out if a platform tone-maps it badly), audio present
and encoded as AAC, sample rate, channels, "faststart" (moov atom before the
media data, so playback and upload processing can start before the whole file
arrives), duration against the platform's limits, integrated loudness (LUFS)
and true peak (dBTP), and silent audio.

Platforms: youtube (long-form), shorts, tiktok, reels, any (no shape rules).
Length limits drift; they are checked as guidance and labeled with the date
they were last verified. Re-verify in each platform's help pages when it matters.

Loudness: YouTube and most social apps turn loud uploads DOWN to roughly
-14 LUFS but do not turn quiet ones up, so mastering much louder buys nothing
and costs dynamics, and much quieter just plays quiet. Peaks at or under -1 dBTP
leave headroom for the platform's AAC re-encode.

Usage:
    python3 tools/media_check.py final.mp4 [--platform youtube|shorts|tiktok|reels|any] [--target-lufs -14]

Needs ffmpeg and ffprobe on PATH. Exit code 1 if any check FAILS.
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys

VERIFIED = "2026-12"
PLATFORMS = {
    # shape: "landscape" | "vertical" | None. max_s: hard cap; soft_s: past this, reach drops (guidance)
    "youtube": {"shape": "landscape", "min_short_side": 1080, "max_s": 12 * 3600, "soft_s": None},
    "shorts": {"shape": "vertical", "min_short_side": 1080, "max_s": 180, "soft_s": None},
    "tiktok": {"shape": "vertical", "min_short_side": 1080, "max_s": 600, "soft_s": 180},
    "reels": {"shape": "vertical", "min_short_side": 1080, "max_s": 1200, "soft_s": 180},
    "any": {"shape": None, "min_short_side": 0, "max_s": None, "soft_s": None},
}
LIMIT_NOTES = {
    "shorts": "Shorts cap is 3 min; longer vertical uploads become regular videos",
    "tiktok": "every account can post 3 min, some 10 min",
    "reels": "Reels over 3 min are not recommended to non-followers (upload cap 20 min)",
}


def run(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path: str) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or "ffprobe failed")
    return json.loads(r.stdout)


def loudness(path: str) -> dict:
    """EBU R128 integrated loudness, LRA and true peak via ffmpeg's ebur128 scanner.
    (loudnorm measures the same thing but upsamples to 192 kHz: several times slower
    on hour-long files.)"""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn",
             "-af", "ebur128=peak=true", "-f", "null", "-"])
    summary = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else ""
    if not summary:
        return {}

    def grab(label):
        m = re.search(label + r":\s+(-?inf|-?[\d.]+)", summary)
        if not m:
            return None
        return float("-inf") if "inf" in m.group(1) else float(m.group(1))

    out = {"input_i": grab("I"), "input_lra": grab("LRA"), "input_tp": grab("Peak")}
    if out["input_i"] is None:
        return {}
    out["input_lra"] = out["input_lra"] if out["input_lra"] is not None else 0.0
    out["input_tp"] = out["input_tp"] if out["input_tp"] is not None else float("-inf")
    return out


def moov_first(path: str):
    """True if 'moov' precedes 'mdat' at the top level (faststart). None if not MP4/MOV."""
    try:
        with open(path, "rb") as f:
            while True:
                head = f.read(8)
                if len(head) < 8:
                    return None
                size, kind = struct.unpack(">I4s", head)
                kind = kind.decode("latin-1")
                if size == 1:
                    size = struct.unpack(">Q", f.read(8))[0]
                    body = size - 16
                elif size == 0:
                    return None if kind != "mdat" else False
                else:
                    body = size - 8
                if kind == "moov":
                    return True
                if kind == "mdat":
                    return False
                f.seek(body, 1)
    except (OSError, struct.error):
        return None


def frac(s: str) -> float:
    try:
        n, d = s.split("/")
        return float(n) / float(d) if float(d) else 0.0
    except (ValueError, AttributeError):
        return 0.0


def main():
    ap = argparse.ArgumentParser(description="Pre-upload media check.")
    ap.add_argument("file")
    ap.add_argument("--platform", choices=PLATFORMS, default="youtube")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--no-loudness", action="store_true", help="skip the loudness pass (about 20 s per hour of audio)")
    a = ap.parse_args()

    if not (shutil.which("ffprobe") and shutil.which("ffmpeg")):
        print("FAIL  Tools: ffmpeg/ffprobe not found on PATH. Install FFmpeg (ffmpeg.org, `brew install ffmpeg`, "
              "`sudo apt install ffmpeg`, `winget install ffmpeg`), then re-run. Nothing was checked.")
        return 1
    if not os.path.isfile(a.file):
        print(f"FAIL  File: {a.file} not found.")
        return 1

    p = PLATFORMS[a.platform]
    info = probe(a.file)
    fmt_ = info.get("format", {})
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    au = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    rows = []

    def add(status, label, detail):
        rows.append((status, label, detail))

    ext = os.path.splitext(a.file)[1].lower()
    add("PASS" if ext in (".mp4", ".mov", ".m4v") else "WARN", "Container",
        f"{ext or 'no extension'} ({fmt_.get('format_name', '?')})"
        + ("" if ext in (".mp4", ".mov", ".m4v") else ". MP4 (H.264 + AAC) is the safe default for every platform."))

    dur = float(fmt_.get("duration", 0) or 0)
    if v is None:
        add("FAIL", "Video stream", "None found. Platforms reject audio-only uploads (make an audiogram or static-image video).")
    else:
        codec, pix = v.get("codec_name", "?"), v.get("pix_fmt", "?")
        add("PASS" if codec in ("h264", "hevc", "av1", "vp9", "prores") else "WARN", "Video codec",
            f"{codec} {v.get('profile', '')}".strip()
            + (". ProRes is a master format: fine for YouTube, too big for phone apps; export H.264 for social."
               if codec == "prores" else ""))
        add("PASS" if pix in ("yuv420p", "yuvj420p") else "WARN", "Pixel format",
            pix + ("" if pix in ("yuv420p", "yuvj420p") else
                   ". Anything other than 8-bit 4:2:0 (10-bit, 4:2:2, 4:4:4) can play wrong or be re-encoded badly on phones; export yuv420p for social."))
        w, h = int(v.get("width", 0)), int(v.get("height", 0))
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = abs(int(sd["rotation"]))
        if rot in (90, 270):
            w, h = h, w
        shape = "vertical" if h > w else ("landscape" if w > h else "square")
        ratio = w / h if h else 0
        want = p["shape"]
        if want is None:
            add("PASS", "Shape", f"{w}x{h} ({shape}).")
        elif want == shape:
            exact = abs(ratio - (9 / 16 if want == "vertical" else 16 / 9)) < 0.01
            add("PASS" if exact else "WARN", "Shape",
                f"{w}x{h} ({shape})" + ("" if exact else
                                      f", ratio {ratio:.3f}, not exactly {'9:16' if want == 'vertical' else '16:9'}: expect bars or a crop."))
        else:
            sev = "FAIL" if a.platform == "shorts" and shape == "landscape" else "WARN"
            add(sev, "Shape", f"{w}x{h} is {shape}; {a.platform} wants {want}. Reframe (crop/pad) before uploading.")
        short_side = min(w, h)
        if p["min_short_side"]:
            add("PASS" if short_side >= p["min_short_side"] else "WARN", "Resolution",
                f"short side {short_side}px" + ("" if short_side >= p["min_short_side"] else
                                               f"; {p['min_short_side']}px or more looks sharp after the platform's re-encode."))
        afr, rfr = frac(v.get("avg_frame_rate", "0/1")), frac(v.get("r_frame_rate", "0/1"))
        vfr = afr and rfr and abs(afr - rfr) / rfr > 0.02
        add("WARN" if (vfr or afr > 61 or (afr and afr < 23)) else "PASS", "Frame rate",
            f"{afr:.3f} fps" + (" -- looks VARIABLE (phone/screen recording?): conform to constant fps before editing, or audio drifts" if vfr else "")
            + (" -- unusual rate; 24/25/30/50/60 are safe" if (afr > 61 or (afr and afr < 23)) else ""))
        trc = v.get("color_transfer", "")
        if trc in ("smpte2084", "arib-std-b67"):
            add("WARN", "HDR", f"transfer {trc} (HDR). Fine on YouTube with HDR metadata; on social apps it often looks washed out. "
                "Export an SDR (Rec.709) version for social.")

    if au is None:
        add("WARN", "Audio stream", "None. Intended? Silent uploads lose the sound-on audience, and some apps add their own music.")
    else:
        ac = au.get("codec_name", "?")
        add("PASS" if ac == "aac" else "WARN", "Audio codec",
            ac + ("" if ac == "aac" else ". AAC is the universal choice in MP4."))
        sr = int(au.get("sample_rate", 0) or 0)
        add("PASS" if sr in (44100, 48000) else "WARN", "Sample rate", f"{sr} Hz" + ("" if sr in (44100, 48000) else "; use 48 kHz."))
        ch = int(au.get("channels", 0) or 0)
        add("PASS" if ch in (1, 2) else "WARN", "Channels",
            f"{ch}" + (" (mono)" if ch == 1 else "")
            + (" -- surround: platforms downmix it; check the stereo fold-down" if ch > 2 else ""))

    mf = moov_first(a.file)
    if mf is not None:
        add("PASS" if mf else "WARN", "Faststart",
            "moov before media data." if mf else "moov is at the END. Re-mux with `ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4` (lossless, seconds).")

    if dur:
        lim, soft = p["max_s"], p["soft_s"]
        note = LIMIT_NOTES.get(a.platform, "")
        if lim and dur > lim:
            add("FAIL", "Duration", f"{dur:.1f}s exceeds the {a.platform} limit of {lim}s ({note}; verified {VERIFIED}).")
        elif soft and dur > soft:
            add("WARN", "Duration", f"{dur:.1f}s. {note} (verified {VERIFIED}).")
        else:
            add("PASS", "Duration", f"{dur:.1f}s.")

    if au is not None and not a.no_loudness:
        L = loudness(a.file)
        if not L:
            add("WARN", "Loudness", "Could not measure (ffmpeg ebur128 gave no reading).")
        else:
            i, tp = L["input_i"], L["input_tp"]
            if i < -50:
                add("FAIL", "Loudness", f"{i:.1f} LUFS: the audio track is effectively SILENT. Wrong track exported or muted?")
            else:
                diff = i - a.target_lufs
                if abs(diff) <= 1.0:
                    add("PASS", "Loudness", f"{i:.1f} LUFS integrated (target {a.target_lufs:g}, LRA {L['input_lra']:.1f} LU).")
                elif diff > 1.0:
                    add("WARN", "Loudness", f"{i:.1f} LUFS: {diff:.1f} LU hotter than {a.target_lufs:g}. The platform will turn it down; "
                        "you gain nothing and lose punch. Master to the target.")
                else:
                    add("WARN", "Loudness", f"{i:.1f} LUFS: {-diff:.1f} LU quieter than {a.target_lufs:g}. It will play quiet next to other videos; "
                        "raise with a limiter, not plain gain.")
                add("PASS" if tp <= -1.0 else "WARN", "True peak",
                    f"{tp:.1f} dBTP" + ("" if tp <= -1.0 else ". Over -1 dBTP can clip after the platform's AAC re-encode: lower the limiter ceiling."))

    print(f"Media check ({a.platform}): {a.file}")
    for status, label, detail in rows:
        print(f"  {status:4}  {label}: {detail}")
    fails = sum(1 for r in rows if r[0] == "FAIL")
    warns = sum(1 for r in rows if r[0] == "WARN")
    print(f"\n{fails} FAIL, {warns} WARN. This checks the file, not the edit: watch it once, start to finish, before publishing.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
