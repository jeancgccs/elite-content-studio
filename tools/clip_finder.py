#!/usr/bin/env python3
"""
Clip finder: turns a long-form transcript into short-form clip CANDIDATES.
It does the countable work; you (Claude) do the judging.

What it does:
  - splits the transcript into sentences and builds every window that starts on a
    sentence start, ends on a sentence end, and fits --min/--max seconds
  - measures each window: duration, speaking pace, filler share, longest pause,
    whether it ends on a finished sentence
  - flags what makes a clip fail on its own: an opening that needs earlier
    context ("as I said", "so going back", a bare "he/it/that" with nothing to
    point to), an unfinished ending, filler-heavy delivery, dead air
  - notes cheap hook signals in the first sentence (question, number, "you",
    contrarian words, first-hand experience)
  - keeps the best non-overlapping windows, at least --spacing seconds apart, and
    prints cut points padded off the word edges (first word -0.10 s, last word +0.30 s)

What it does NOT do: decide which clip is good. Hook strength, emotional
intensity, and whether the payoff lands need meaning, so score the candidates
with the rubric in references/promotion-repurposing.md ("Clip scoring rubric").
The keep order below is a transparent sort (fewest red flags, then most hook
signals, then nearest the 25-40 s sweet spot), not a quality score.

Usage:
    python3 tools/clip_finder.py transcript.json [--min 15] [--max 60] [--top 12]
        [--spacing 90] [--source video.mp4] [--json]

Input: openai-whisper / faster-whisper / WhisperX JSON with word timestamps, or
SRT/VTT (word times then estimated; boundaries are +/-0.3 s, so check the cut).
With --source, also prints frame-accurate ffmpeg cut commands.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transcript_io import fmt, load, sentences  # noqa: E402

FILLER_WORDS = {"um", "uh", "erm", "er", "uhm", "hmm", "mm", "ah"}
FILLER_PHRASES = ["you know", "i mean", "kind of", "sort of", "like i said"]
CONTEXT_OPENERS = [
    r"as i (said|mentioned|showed|explained)", r"like i (said|mentioned)",
    r"(going|coming|getting) back to", r"as we (saw|discussed|covered)",
    r"(earlier|before) (i|we) (said|mentioned|talked)", r"(the|that) (other|last|previous) (one|thing|point)",
    r"which (is|was) why", r"and (then|so) ", r"so anyway",
]
BARE_STARTS = {"and", "but", "so", "because", "which", "also", "then", "or",
               "he", "she", "they", "it", "this", "that", "those", "these", "him", "her", "them"}
HOOK_WORDS = {"never", "stop", "wrong", "mistake", "myth", "secret", "nobody", "truth",
              "actually", "worst", "best", "why", "how", "biggest", "only", "don't", "nobody's"}
FIRST_HAND = re.compile(r"\bi (tested|tried|spent|lost|made|built|quit|learned|found|asked|bought)\b")


def norm(s: str) -> str:
    return re.sub(r"[^\w\s']", "", s.lower())


def analyze(win: list, all_words: list, pos: dict) -> dict:
    words = [w for s in win for w in s["words"]]
    start, end = words[0]["start"], words[-1]["end"]
    dur = end - start
    text = " ".join(w["text"] for w in words)
    low = " " + norm(text) + " "
    first = norm(win[0]["text"])

    fillers = sum(1 for w in words if norm(w["text"]) in FILLER_WORDS)
    fillers += sum(low.count(f" {p} ") for p in FILLER_PHRASES)
    gaps = [b["start"] - a["end"] for a, b in zip(words, words[1:])]
    longest_gap = max(gaps) if gaps else 0.0
    dead = sum(g for g in gaps if g > 0.7)

    flags, hooks = [], []
    for pat in CONTEXT_OPENERS:
        if re.match(pat, first):
            flags.append("opens on earlier context")
            break
    first_tok = first.split()[0] if first.split() else ""
    if first_tok in BARE_STARTS and "opens on earlier context" not in flags:
        flags.append(f"opens on '{first_tok}' (needs a referent?)")
    if not win[-1]["complete"]:
        flags.append("ends mid-thought")
    if words and fillers / len(words) > 0.06:
        flags.append(f"filler-heavy ({fillers}/{len(words)} words)")
    if dur and dead / dur > 0.15:
        flags.append(f"dead air {dead:.1f}s")

    if "?" in win[0]["text"]:
        hooks.append("question")
    if re.search(r"\d", win[0]["text"]) or re.search(
            r"\b(one|two|three|five|ten|hundred|thousand|million)\b", first):
        hooks.append("number")
    if re.search(r"\byou(r|'re)?\b", first):
        hooks.append("addresses 'you'")
    if HOOK_WORDS & set(first.split()):
        hooks.append("contrast/stakes word")
    if FIRST_HAND.search(first):
        hooks.append("first-hand")

    # Pad off the word edges, never into the neighbouring words.
    i0 = pos[id(words[0])]
    i1 = pos[id(words[-1])]
    prev_end = all_words[i0 - 1]["end"] if i0 > 0 else 0.0
    next_start = all_words[i1 + 1]["start"] if i1 + 1 < len(all_words) else end + 1.0
    cut_in = max(prev_end, start - 0.10, 0.0)
    cut_out = min(next_start, end + 0.30)

    return {"start": round(cut_in, 2), "end": round(cut_out, 2), "duration": round(cut_out - cut_in, 1),
            "words": len(words), "wpm": round(len(words) / dur * 60) if dur else 0,
            "longest_pause": round(longest_gap, 2), "flags": flags, "hooks": hooks,
            "first_line": win[0]["text"], "last_line": win[-1]["text"],
            "text": text}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("transcript")
    ap.add_argument("--min", type=float, default=15)
    ap.add_argument("--max", type=float, default=60)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--spacing", type=float, default=90,
                    help="minimum seconds between kept clips' starts (variety)")
    ap.add_argument("--source", help="video file, to print ffmpeg cut commands")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    d = load(a.transcript)
    words, ss = d["words"], sentences(d["words"])
    pos = {id(w): i for i, w in enumerate(words)}
    cands = []
    for i in range(len(ss)):
        for j in range(i, len(ss)):
            dur = ss[j]["end"] - ss[i]["start"]
            if dur > a.max:
                break
            if dur >= a.min:
                cands.append(analyze(ss[i:j + 1], words, pos))

    sweet = lambda c: abs(c["duration"] - 32.5) if not 25 <= c["duration"] <= 40 else 0  # noqa: E731
    cands.sort(key=lambda c: (len(c["flags"]), -len(c["hooks"]), sweet(c), c["start"]))
    kept = []
    for c in cands:
        if len(kept) >= a.top:
            break
        if any(c["start"] < k["end"] and k["start"] < c["end"] for k in kept):
            continue
        if any(abs(c["start"] - k["start"]) < a.spacing for k in kept):
            continue
        kept.append(c)
    kept.sort(key=lambda c: c["start"])

    if a.json:
        print(json.dumps({"estimated_word_times": d["estimated"], "candidates": kept}, indent=2))
        return 0

    total = words[-1]["end"]
    print(f"Transcript: {fmt(total)}, {len(words)} words, {len(ss)} sentences "
          f"(word times {'ESTIMATED from cues, check each cut by ear' if d['estimated'] else 'from the transcriber'})")
    print(f"Windows {a.min:.0f}-{a.max:.0f}s considered: {len(cands)}. Kept {len(kept)} "
          f"non-overlapping, >= {a.spacing:.0f}s apart.\n")
    if not kept:
        print("No window fits. Try --min 10 or --max 90, or check the transcript has punctuation.")
        return 1
    for n, c in enumerate(kept, 1):
        status = "CLEAN" if not c["flags"] else "CHECK"
        print(f"[{n}] {status}  {fmt(c['start'])} -> {fmt(c['end'])}  ({c['duration']}s, {c['wpm']} wpm, "
              f"longest pause {c['longest_pause']}s)")
        print(f"    opens: \"{c['first_line'][:110]}\"")
        print(f"    ends:  \"{c['last_line'][-110:]}\"")
        if c["hooks"]:
            print(f"    hook signals: {', '.join(c['hooks'])}")
        for f in c["flags"]:
            print(f"    FLAG: {f}")
        if a.source:
            base = os.path.splitext(os.path.basename(a.source))[0]
            print(f"    cut:  ffmpeg -ss {c['start']} -to {c['end']} -i \"{a.source}\" "
                  f"-c:v libx264 -crf 18 -preset veryfast -c:a aac -b:a 192k \"{base}_clip{n:02d}.mp4\"")
        print()
    print("Next: read each candidate's full text (--json), score it with the clip rubric in "
          "references/promotion-repurposing.md, and present the top picks with a hook overlay line.")
    print("CLEAN = no countable red flag. It says nothing about whether the clip is interesting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
