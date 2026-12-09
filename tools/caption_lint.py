#!/usr/bin/env python3
"""
Caption lint: build caption files from a word-timed transcript, or check an
existing SRT/VTT against readability rules. Pass/fail lines with tips, no score.

BUILD  (--from transcript.json --out captions.srt|.vtt):
  long-form: up to 2 lines x 42 chars, 1-7 s per cue, breaks at sentence ends,
             commas and pauses (>0.5 s); timing from real word times
  shorts:    1-4 words per cue, one line, for burned-in word-pop captions
  Words are written as transcribed. Only --drop-fillers removes um/uh/erm.
  Fix misheard names afterwards with --fix "wrong=>Right" (repeatable); never
  rewrite what the speaker said to make a line fit.

CHECK  (captions.srt|.vtt):
  reading speed (characters per second, spaces excluded), characters per line,
  lines per cue, cue duration, overlaps, out-of-order cues, empty cues

Defaults follow common broadcast/streaming practice (Netflix-style English
guidance: 42 chars/line, 2 lines, 5/6 s to 7 s, ~17-20 CPS). They are
readability conventions, not platform rules: YouTube accepts files that break them.

Usage:
    python3 tools/caption_lint.py --from words.json --out captions.srt [--style longform|shorts] [--drop-fillers]
    python3 tools/caption_lint.py captions.srt [--style longform|shorts] [--cps 17]

Exit code 1 if any check FAILS.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transcript_io import END_PUNCT, TS_RE, _ts, fmt, load  # noqa: E402

FILLERS = {"um", "uh", "erm", "er", "uhm", "hmm", "mm"}
STYLES = {
    "longform": {"chars": 42, "lines": 2, "min": 0.83, "max": 7.0, "cps": 17, "cps_fail": 22},
    "shorts": {"chars": 20, "lines": 1, "min": 0.25, "max": 2.5, "cps": 22, "cps_fail": 30},
}


def stamp(t: float, vtt: bool) -> str:
    s = fmt(t, ms=True)
    return s if vtt else s.replace(".", ",")


def wrap(text: str, width: int, lines: int) -> list:
    words, out, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        out.append(cur)
    if len(out) == 2 and lines == 2:  # balance two lines (bottom-heavy pyramid reads easier)
        allw = text.split()
        best = min(range(1, len(allw)), key=lambda k: abs(len(" ".join(allw[:k])) - len(" ".join(allw[k:]))))
        a, b = " ".join(allw[:best]), " ".join(allw[best:])
        if max(len(a), len(b)) <= width:
            out = [a, b]
    return out


def build(words: list, st: dict, style: str) -> list:
    cues, cur = [], []
    cap = st["chars"] * st["lines"]

    def flush():
        if cur:
            cues.append({"start": cur[0]["start"], "end": cur[-1]["end"],
                         "text": " ".join(w["text"] for w in cur)})
            cur.clear()

    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else None
        if cur:
            joined = len(" ".join(x["text"] for x in cur)) + 1 + len(w["text"])
            too_long = joined > cap or (w["end"] - cur[0]["start"]) > st["max"]
            if style == "shorts":
                too_long = too_long or len(cur) >= 4
            if too_long:
                flush()
        cur.append(w)
        txt = w["text"]
        gap = (nxt["start"] - w["end"]) if nxt else 99
        span = w["end"] - cur[0]["start"]
        if style == "shorts":
            if txt.endswith(END_PUNCT + (",",)) or gap > 0.35:
                flush()
        elif txt.endswith(END_PUNCT) or gap > 0.5 or (txt.endswith((",", ";", ":")) and span > 2.5):
            flush()
    flush()

    # Hold each cue on screen a little longer when the next one isn't right behind it.
    for i, c in enumerate(cues):
        nxt_start = cues[i + 1]["start"] if i + 1 < len(cues) else c["end"] + 2
        want = max(c["end"], c["start"] + st["min"])
        c["end"] = round(min(want + (0.3 if style == "longform" else 0.05), nxt_start - 0.04), 3)
        if c["end"] <= c["start"]:
            c["end"] = round(c["start"] + 0.1, 3)
        c["lines"] = wrap(c["text"], st["chars"], st["lines"])
    return cues


def write(cues: list, path: str):
    vtt = path.lower().endswith(".vtt")
    with open(path, "w", encoding="utf-8") as f:
        if vtt:
            f.write("WEBVTT\n\n")
        for n, c in enumerate(cues, 1):
            if not vtt:
                f.write(f"{n}\n")
            f.write(f"{stamp(c['start'], vtt)} --> {stamp(c['end'], vtt)}\n")
            f.write("\n".join(c["lines"]) + "\n\n")


def parse(path: str) -> list:
    raw = open(path, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for b in re.split(r"\n\s*\n", raw):
        lines = [ln for ln in b.strip().split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        a, _, z = lines[idx].partition("-->")
        if not TS_RE.search(a) or not TS_RE.search(z):
            cues.append({"bad": lines[idx]})
            continue
        body = [re.sub(r"<[^>]+>", "", ln) for ln in lines[idx + 1:]]
        cues.append({"start": _ts(a), "end": _ts(z), "lines": body})
    return cues


def check(cues: list, st: dict, cps_limit: float) -> list:
    rows = []

    def add(status, label, detail):
        rows.append((status, label, detail))

    bad = [c for c in cues if "bad" in c]
    cues = [c for c in cues if "bad" not in c]
    if bad:
        add("FAIL", "Timestamps", f"{len(bad)} unreadable timing line(s), first: {bad[0]['bad']!r}")
    if not cues:
        add("FAIL", "Cues", "No cues found.")
        return rows
    add("PASS", "Cues", f"{len(cues)} cues, {fmt(cues[0]['start'])} to {fmt(cues[-1]['end'])}.")

    def where(c):
        return fmt(c["start"])

    empty = [c for c in cues if not "".join(c["lines"]).strip()]
    add("FAIL" if empty else "PASS", "Empty cues", f"{len(empty)}" + (f", first at {where(empty[0])}" if empty else ""))

    order = [c for p, c in zip(cues, cues[1:]) if c["start"] < p["start"]]
    overlap = [c for p, c in zip(cues, cues[1:]) if c["start"] < p["end"] - 0.001]
    add("FAIL" if order else "PASS", "Cue order", f"{len(order)} out of order" + (f", first at {where(order[0])}" if order else ""))
    add("WARN" if overlap else "PASS", "Overlaps",
        f"{len(overlap)} cues start before the previous ends" + (f", first at {where(overlap[0])}. Players stack them; fine only for two speakers." if overlap else ""))

    neg = [c for c in cues if c["end"] <= c["start"]]
    if neg:
        add("FAIL", "Duration", f"{len(neg)} cues end before they start, first at {where(neg[0])}.")
    short = [c for c in cues if 0 < c["end"] - c["start"] < st["min"]]
    long_ = [c for c in cues if c["end"] - c["start"] > st["max"]]
    add("WARN" if short else "PASS", f"Min duration {st['min']}s",
        f"{len(short)} too brief to read" + (f", first at {where(short[0])}" if short else ""))
    add("WARN" if long_ else "PASS", f"Max duration {st['max']}s",
        f"{len(long_)} linger" + (f", first at {where(long_[0])}. Split at a pause." if long_ else ""))

    wide = [c for c in cues if any(len(ln) > st["chars"] for ln in c["lines"])]
    tall = [c for c in cues if len(c["lines"]) > st["lines"]]
    add("WARN" if wide else "PASS", f"Line length <= {st['chars']}",
        f"{len(wide)} cues over" + (f", first at {where(wide[0])}: {max(wide[0]['lines'], key=len)!r}" if wide else ""))
    add("FAIL" if tall else "PASS", f"Lines per cue <= {st['lines']}",
        f"{len(tall)} cues over" + (f", first at {where(tall[0])}. Extra lines cover the picture (and the platform UI on shorts)." if tall else ""))

    def cps(c):
        d = c["end"] - c["start"]
        return len("".join(c["lines"]).replace(" ", "")) / d if d > 0 else 0

    fast = [c for c in cues if cps(c) > cps_limit]
    vfast = [c for c in cues if cps(c) > st["cps_fail"]]
    share = len(fast) / len(cues)
    status = "FAIL" if len(vfast) / len(cues) > 0.05 else ("WARN" if share > 0.10 else "PASS")
    worst = max(cues, key=cps)
    add(status, f"Reading speed <= {cps_limit:g} CPS",
        f"{len(fast)}/{len(cues)} cues over ({share:.0%}); fastest {cps(worst):.1f} CPS at {where(worst)}. "
        + ("Hold cues longer or split the text across more cues." if status != "PASS" else ""))
    return rows


def main():
    ap = argparse.ArgumentParser(description="Build or check caption files.")
    ap.add_argument("captions", nargs="?", help="SRT/VTT to check")
    ap.add_argument("--from", dest="src", help="word-timed transcript to build from")
    ap.add_argument("--out", help="output .srt or .vtt (with --from)")
    ap.add_argument("--style", choices=STYLES, default="longform")
    ap.add_argument("--cps", type=float, help="reading-speed limit (default by style)")
    ap.add_argument("--drop-fillers", action="store_true")
    ap.add_argument("--fix", action="append", default=[], help='"wrong=>Right" spelling fix, repeatable')
    a = ap.parse_args()
    st = STYLES[a.style]
    cps_limit = a.cps or st["cps"]

    if a.src:
        if not a.out:
            ap.error("--from needs --out file.srt|file.vtt")
        d = load(a.src)
        words = d["words"]
        if a.drop_fillers:
            words = [w for w in words if re.sub(r"[^\w]", "", w["text"].lower()) not in FILLERS]
        for fx in a.fix:
            wrong, _, right = fx.partition("=>")
            for w in words:
                w["text"] = re.sub(rf"\b{re.escape(wrong)}\b", right, w["text"], flags=re.I)
        cues = build(words, st, a.style)
        write(cues, a.out)
        print(f"Wrote {a.out}: {len(cues)} cues ({a.style})"
              + (" -- word times were ESTIMATED from cue text, check sync by eye" if d["estimated"] else ""))
        target = a.out
    elif a.captions:
        target = a.captions
    else:
        ap.error("give a caption file to check, or --from TRANSCRIPT --out FILE")

    rows = check(parse(target), st, cps_limit)
    print(f"\nCaption check ({a.style}): {target}")
    for status, label, detail in rows:
        print(f"  {status:4}  {label}: {detail}")
    fails = sum(1 for r in rows if r[0] == "FAIL")
    print(f"\n{fails} FAIL, {sum(1 for r in rows if r[0] == 'WARN')} WARN. "
          "Read the captions against the audio once: no check catches a misheard word.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
