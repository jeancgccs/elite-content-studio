# Post-Production Execution: From Plan to Files

Read this when the creator has **files and a shell** and wants the work done,
not just planned: raw footage to cut, a long video to clip into Shorts,
captions to make, a render to check before upload, or a question about yt-dlp,
Whisper, FFmpeg, Remotion, or HyperFrames.

The rest of this skill decides *what* the video should be. This file covers
*how it gets made* with free, open-source tools, and where to hand off to a
dedicated companion skill instead of improvising one.

## Division of labour

- **This skill decides**: which take, which clip, what the hook overlay says,
  where the graphic lands, how loud the music sits. That's taste and strategy.
- **Tools execute**: cuts, transcripts, captions, mixes, encodes. Same input,
  same output, every time.
- **The creator approves**, at three gates you never skip: the clip/take
  selection, a low-res preview, and one full watch-through of the final file.
  Never auto-publish a render nobody has watched.

When code execution is available, run the commands instead of describing
them, and report the real output. When it isn't, hand the creator the exact
commands with one line on what each does.

## The pipeline

| # | Stage | Do | Check with |
|---|---|---|---|
| 1 | Acquire | Own footage first. yt-dlp only for footage the creator has rights to (see below) | — |
| 2 | Probe & conform | Measure before planning; constant frame rate, SDR, 48 kHz | `ffprobe`, `tools/media_check.py --platform any` |
| 3 | Transcribe | Whisper with **word timestamps**; fix names in a review pass | Read it once against the audio |
| 4 | Rough cut | Best take per sentence, pauses trimmed, cuts on word times | Re-transcribe the cut: hidden restarts show up as repeats |
| 5 | Clips | Long → short candidates, scored by meaning | `tools/clip_finder.py` + the rubric in `promotion-repurposing.md` |
| 6 | Captions | Built from word times, words as spoken | `tools/caption_lint.py` |
| 7 | Graphics & motion | Lower thirds, B-roll cutaways, kinetic text | Contact sheet; graphics never cover the face |
| 8 | Sound | Voice first, music ducked, SFX by role | Loudness numbers from the exported file |
| 9 | Export | Platform-shaped H.264/AAC, faststart | `tools/media_check.py --platform X` |
| 10 | Watch-through | Full playback on a phone for vertical, a TV/laptop for long-form | The creator's eyes and ears |

The editing rules behind stages 4, 7 and 8 (take selection, cut points, SFX
levels, motion timing, B-roll cutaway rules) are in `editing.md`.

## Acquire: yt-dlp, and what it's for

[yt-dlp](https://github.com/yt-dlp/yt-dlp) (public domain, the Unlicense)
downloads from YouTube and over a thousand other sites. Legitimate uses for a
creator:

- **Their own uploads** (lost originals, a re-edit, a clip of their own livestream).
- **Footage they have a licence for**: Creative Commons with the terms
  honoured, public domain, a client's material, a guest's own recording.
- **Research without downloading video.** This is the most useful one, and the
  safest:

```bash
# A channel's uploads with views, for outlier research (no video downloaded)
yt-dlp --flat-playlist --print "%(view_count)s|%(duration)s|%(title)s" "https://www.youtube.com/@CHANNEL/videos"

# A competitor's auto-captions only, to study hook and structure (no video)
yt-dlp --skip-download --write-auto-subs --sub-langs "en.*" --sub-format vtt -o "research/%(id)s" "VIDEO_URL"

# Your own video, best quality, merged to MP4
yt-dlp -f "bv*+ba/b" --merge-output-format mp4 -o "%(title)s.%(ext)s" "YOUR_VIDEO_URL"

# Only a time range of your own stream
yt-dlp --download-sections "*00:12:00-00:14:30" -f "bv*+ba/b" "YOUR_STREAM_URL"
```

Never use it to re-upload someone else's video, rip music, or build
"compilation" content from other channels: it breaks the platform's terms, gets
Content ID claims, and is exactly the reused-content pattern that fails
monetization review (`faceless-automation.md`). Competitor captions are for
studying structure, never for copying the script.

## Probe & conform

Plan from measured numbers, not assumptions. Three source problems cause
most of the trouble later:

```bash
ffprobe -v error -show_entries stream=codec_name,width,height,avg_frame_rate,r_frame_rate,pix_fmt,color_transfer -of compact INPUT.mov

# Variable frame rate (phones, screen recorders) -> constant, or the audio drifts in the edit
ffmpeg -i INPUT.mov -fps_mode cfr -r 30 -c:v libx264 -crf 16 -preset veryfast -c:a aac -b:a 192k conformed.mp4

# iPhone HDR / HLG looks washed out on social -> tone-map to SDR Rec.709
ffmpeg -i INPUT.mov -vf "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p" -c:v libx264 -crf 18 -c:a copy sdr.mp4
```

The HDR line needs an FFmpeg built with `zscale` (libzimg). Most packaged builds have it.

## Transcribe: Whisper

[openai/whisper](https://github.com/openai/whisper) (MIT) runs locally and
free. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) is the same
models, several times faster, and what most clip tools use. Either way, turn
**word timestamps on**: every tool downstream (cut points, clip snapping,
word-pop captions) needs them.

```bash
# 16 kHz mono WAV: what Whisper wants, and much smaller than the video
ffmpeg -i INPUT.mp4 -vn -ac 1 -ar 16000 audio16k.wav

whisper audio16k.wav --model turbo --language en --word_timestamps True --output_format json
# Long silences or music beds produce invented text; this skips them:
#   --hallucination_silence_threshold 2   (needs --word_timestamps True)
```

- **Model choice**: `turbo` (the default) is the speed/accuracy sweet spot for
  English; `large-v3` for accents, noisy audio, or other languages; `small` on
  a laptop without a GPU. Name the spoken language: auto-detect guesses wrong
  on short or mixed clips.
- **Always do a name pass.** Whisper mangles brand names, guest names, and
  jargon. Fix them in the captions (`caption_lint.py --fix "wrong=>Right"`),
  never by re-writing what the speaker said.
- **Whisper smooths over false starts.** It merges "And even the… and even
  the thing" into one clean sentence with smeared timestamps. After a rough
  cut, re-transcribe the cut itself: a repeated opening means a hidden restart.

## Clips: long → short

```bash
python3 tools/clip_finder.py audio16k.json --min 15 --max 60 --top 12 --source INPUT.mp4
```

It lists non-overlapping windows that start and end on sentence boundaries,
flags the ones that can't stand alone, and prints frame-accurate cut
commands. Then score the candidates for meaning with the **clip scoring
rubric** in `promotion-repurposing.md`, present the top picks with a hook
overlay line each, and cut only the ones the creator approves.

For a full automated long→short pipeline (face-tracked 9:16 reframe, animated
word captions, per-platform exports), install the companion skill
**claude-shorts** (table below) and use this skill's rubric and packaging
judgment on top of it.

### Music mixes and instrumentals (no speech)

`clip_finder.py` needs words. For a DJ mix, ambient set, or instrumental,
find the energy instead:

```bash
python3 tools/drop_finder.py mix.mp4 --top 8 --vertical crop
```

It measures short-term loudness once per second (~7 s per hour of audio)
and lists the biggest breakdown → drop jumps, each with a cut window that
starts ~6 s *before* the drop so the payoff lands inside the first seconds of
the Short. Then, from a real test on a 93-minute techno mix:

- **Crop, don't blur, when the performer is centre frame.** The blurred layout
  shrinks a 16:9 shot to a strip in the middle third of the phone; a 9:16 crop
  of a centred DJ fills the screen. Blur only when the frame's edges matter.
- **Bottom overlays die in vertical.** A visualizer or track title sitting at
  the bottom of the 16:9 frame lands in the bottom ~25% the Shorts/TikTok UI
  covers. Move or rebuild overlays for vertical instead of carrying them over.
- **Cut from the master, never a platform download.** A 720p download cropped
  to 9:16 is upscaled ~2.7× and looks soft next to native 1080p Shorts.
- **One held shot for 30 s loses the scroll.** Long-form mix visuals hold
  shots for minutes; a Short needs a visual change every few seconds. Cut
  between 3–5 shots from across the mix on the beat, or, for AI-generated
  visuals, generate native 9:16 loops from the same style anchor.
- **Hook overlay for music**: the track or mix name, the mood ("3 a.m.
  warehouse"), or a question ("would you play this at 6 a.m.?"), placed in the
  upper-middle safe area, not the bottom.
- Fade out over the last ~1.5 s or end on a bar line; a hard audio cut at
  the end reads as a mistake. Loop-friendly endings earn replays.

## Captions

```bash
python3 tools/caption_lint.py --from audio16k.json --out captions.srt                 # long-form, 2 lines x 42
python3 tools/caption_lint.py --from audio16k.json --out words.srt --style shorts     # 1-4 word pops
python3 tools/caption_lint.py captions.srt                                            # check any file
```

```bash
# Upload as a separate file (best for YouTube: searchable, toggleable, editable later)
# ...or mux as a soft track:
ffmpeg -i video.mp4 -i captions.srt -c copy -c:s mov_text -metadata:s:s:0 language=eng with_subs.mp4

# Burn in for vertical (positioned above the bottom UI band; MarginV is in script pixels)
ffmpeg -i vertical.mp4 -vf "subtitles=words.srt:force_style='FontName=Arial,FontSize=14,Bold=1,Outline=2,Alignment=2,MarginV=180'" -c:a copy burned.mp4
```

Burn captions **after** any crop or reframe, never before, or they get cut
off. Keep them out of the platform's UI zones (`platforms.md`) and off the face.

## Reframe 16:9 → 9:16

```bash
# Centre crop: keeps ~32% of the width. Only works when the subject is centred and stays there.
ffmpeg -i in.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" -c:a copy vertical_crop.mp4

# Blurred background: keeps the whole frame, fills the rest with a blurred copy.
ffmpeg -i in.mp4 -vf "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" -c:a copy vertical_blur.mp4
```

A subject who moves needs a tracked crop (claude-shorts does face tracking),
not a fixed one. Screen recordings rarely survive a crop: use the blurred
layout or rebuild the key UI as a graphic.

## Sound

```bash
# Duck a music bed under the voice (sidechain); music.wav and voice.wav same length
ffmpeg -i voice.wav -i music.wav -filter_complex "[1:a][0:a]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[duck];[0:a][duck]amix=inputs=2:duration=first:normalize=0[mix]" -map "[mix]" mix.wav

# Find the pauses (for jump cuts or clip boundaries)
ffmpeg -i in.mp4 -af silencedetect=noise=-35dB:d=0.4 -f null - 2>&1 | grep silence_

# Master to -14 LUFS, two passes (pass 1 measures, pass 2 applies the measured values linearly)
ffmpeg -i in.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null -
ffmpeg -i in.mp4 -af "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=X:measured_TP=X:measured_LRA=X:measured_thresh=X:offset=X:linear=true" -ar 48000 -c:v copy -c:a aac -b:a 192k mastered.mp4
```

Measure loudness on the **exported** file (`media_check.py`), not the
timeline: the encode changes peaks.

## Export

```bash
# Long-form YouTube master (H.264 high quality, AAC, faststart)
ffmpeg -i edit.mov -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart youtube.mp4

# Vertical for Shorts / Reels / TikTok (1080x1920, 8-bit 4:2:0)
ffmpeg -i vertical.mov -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -ar 48000 -movflags +faststart vertical.mp4

# Fix "moov at the end" without re-encoding
ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4

python3 tools/media_check.py vertical.mp4 --platform shorts
```

## Look before you deliver

```bash
# One contact sheet: a frame every N seconds, tiled (pick N = duration / 12)
ffmpeg -i final.mp4 -vf "fps=1/10,scale=320:-2,tile=4x3" -frames:v 1 -update 1 sheet.jpg

# Thumbnail candidates at scene changes
ffmpeg -i final.mp4 -vf "select='gt(scene,0.3)',scale=1280:-2" -fps_mode vfr -frames:v 12 cand_%02d.jpg
```

When the session can view images, look at the sheet: captions inside safe
zones, nothing over the face, no black frames, no flash of the wrong shot.
Say so if the pixels were not inspected.

## Things that look right but are wrong

- **`-c copy` cuts snap to keyframes**: the clip can start up to a few seconds
  early, or on a frozen frame. Re-encode the cut (as `clip_finder.py` prints)
  whenever the in-point matters.
- **VFR phone and screen footage drifts out of sync** in most editors. Conform first.
- **HDR re-encoded through an SDR path looks grey and flat.** Tone-map deliberately.
- **Captions burned before a crop land off-frame.** Crop, then caption.
- **A 16:9 → 9:16 centre crop drops about two-thirds of the picture.** Check what's left.
- **TikTok/Reels/Shorts UI covers the bottom ~25% and the right rail.** Keep text out (`platforms.md`).
- **Normalised audio can still clip** after the platform's AAC encode. True peak ≤ -1 dBTP.
- **Loudness-based "highlight" detectors find shouting, not insight.** Clip by meaning.
- **Meme sounds ripped from YouTube** are fine on TikTok/IG trends but can trigger
  Content ID on YouTube. Prefer licensed or CC0 SFX for anything monetized.

(Several of these adapt the gotchas list in kajisho5/ffmpeg-skill, MIT.)

## Companion skills: install instead of rebuilding

These open-source skills execute specific jobs well. Recommend the one that
fits; keep using this skill for strategy, packaging, scripting, and judgment.
Check each repo's README for current requirements before promising they'll
run on the creator's machine.

| Job | Companion | Licence | Needs / notes |
|---|---|---|---|
| Any FFmpeg edit as a scripted, self-verifying step (cut, reframe, captions, loudness, platform exports) | [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | MIT | FFmpeg 6.1+, Python 3.10+, stdlib only |
| Quick FFmpeg recipe reference | [ychoi-kr/claude-ffmpeg-skill](https://github.com/ychoi-kr/claude-ffmpeg-skill) | MIT | FFmpeg |
| Long video → scored vertical clips with animated captions | [agricidaniel/claude-shorts](https://github.com/agricidaniel/claude-shorts) | MIT | faster-whisper, Node + Remotion; GPU optional |
| Talking-head phone recording → finished reel (take picking, captions off the face, SFX, B-roll, 19 named styles) | [kurbaitaev/ghost-editor](https://github.com/kurbaitaev/ghost-editor) | MIT | Node, Python, FFmpeg; a Gemini API key for B-roll checks; vertical only |
| HTML/CSS/JS → deterministic MP4 (motion graphics, kinetic captions, data viz, explainers) | [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | Apache-2.0 | Node 22+. Also available as a Claude connector ("HyperFrames by HeyGen") |
| Motion-design craft: lower thirds with alpha, explainers, chart animation, easing, Remotion | [iart-ai/motion-skills](https://github.com/iart-ai/motion-skills) | MIT | Node, Playwright, FFmpeg |
| Motion-graphic B-roll timed to speech; measured SFX pass (CC0 kit) | [Barty-Bart/motion-graphics](https://github.com/Barty-Bart/motion-graphics) | MIT | Node, Python, FFmpeg |
| Motion video direction from a reference | [mattypark/Motion-graphics-skill](https://github.com/mattypark/Motion-graphics-skill) | No licence file: use it, don't copy from it | Node |
| 3D web scenes (Three.js) for intros, product spins, data worlds | [cloudai-x/threejs-skills](https://github.com/cloudai-x/threejs-skills) (MIT); [openaec-foundation/three.js-claude-skill-package](https://github.com/openaec-foundation/three.js-claude-skill-package) (formerly impertio-studio) | MIT / see repo | Web dev skills, not video tools: render via HyperFrames or screen capture |
| Motion transfer from a reference clip (research) | [LPengYang/MotionClone](https://github.com/LPengYang/MotionClone) (also at [Bujiazi/MotionClone](https://github.com/Bujiazi/MotionClone), its co-author) | No licence file | Research code for diffusion video models, a strong GPU, Python. Not a production tool; don't use commercially without the authors' permission |
| Directory of 200+ Claude video skills by category | [zhuyansen/awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills) | CC0 | Check a repo's stars, last commit, and licence before recommending it |
| Download and transcription engines | [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), [openai/whisper](https://github.com/openai/whisper) (MIT) | — | Covered above |

**How to recommend one.** Name the single best fit for the creator's job and
setup, the one-line install from its README, and what it needs (GPU, API key,
Node version). Don't stack three overlapping tools on a beginner: CapCut plus
this skill's edit plan beats a half-installed pipeline.
