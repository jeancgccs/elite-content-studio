#!/usr/bin/env python3
"""
Shared transcript loader for clip_finder.py and caption_lint.py.

Reads, without third-party packages:
  - openai-whisper JSON (`whisper file --word_timestamps True --output_format json`)
  - faster-whisper / WhisperX-style JSON: {"segments": [{"start","end","text","words":[{"word","start","end"}]}]}
    (also WhisperX's top-level "word_segments")
  - SRT and WebVTT subtitle files (cue level only: word times are spread evenly
    across each cue and flagged as estimated, roughly +/-0.3 s)

Everything comes back as a flat list of words: {"text", "start", "end"} in seconds,
sorted, plus a flag saying whether word times are real or estimated.

Not a CLI on its own; `python3 tools/transcript_io.py FILE` prints a summary for debugging.
"""
import json
import re
import sys

TS_RE = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def _ts(s: str) -> float:
    m = TS_RE.search(s)
    if not m:
        raise ValueError(f"bad timestamp: {s!r}")
    h, mi, se, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def _words_from_cue(text: str, start: float, end: float) -> list:
    toks = text.split()
    if not toks:
        return []
    # Spread by character length so long words get more time than "a".
    weights = [len(t) + 1 for t in toks]
    total = sum(weights)
    out, t = [], start
    for tok, w in zip(toks, weights):
        d = (end - start) * w / total
        out.append({"text": tok, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out


def _parse_subs(raw: str) -> list:
    words = []
    blocks = re.split(r"\n\s*\n", raw.replace("\r\n", "\n").replace("\r", "\n"))
    for b in blocks:
        lines = [ln for ln in b.strip().split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if idx is None:
            continue
        a, _, z = lines[idx].partition("-->")
        start, end = _ts(a), _ts(z.split()[0] if z.split() else z)
        text = " ".join(lines[idx + 1:])
        text = re.sub(r"<[^>]+>", "", text)  # VTT/SRT inline tags
        words.extend(_words_from_cue(text, start, end))
    return words


def _parse_json(data) -> tuple:
    words, estimated = [], False
    if isinstance(data, dict) and data.get("word_segments") and not any(
            s.get("words") for s in data.get("segments", [])):
        segs = [{"words": data["word_segments"]}]
    else:
        segs = data.get("segments", []) if isinstance(data, dict) else data
    for seg in segs:
        ws = seg.get("words") or []
        good = [w for w in ws if w.get("start") is not None and w.get("end") is not None]
        if good:
            for w in good:
                txt = (w.get("word") or w.get("text") or "").strip()
                if txt:
                    words.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})
        elif seg.get("text") and seg.get("start") is not None:
            estimated = True
            words.extend(_words_from_cue(seg["text"], float(seg["start"]), float(seg["end"])))
    return words, estimated


def load(path: str) -> dict:
    """Return {"words": [...], "estimated": bool, "source": path}."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    low = path.lower()
    if low.endswith((".srt", ".vtt")) or raw.lstrip().startswith("WEBVTT"):
        words, est = _parse_subs(raw), True
    else:
        words, est = _parse_json(json.loads(raw))
    words.sort(key=lambda w: w["start"])
    if not words:
        raise ValueError(f"{path}: no timed words found. Transcribe with word timestamps "
                         "(openai-whisper: --word_timestamps True; faster-whisper: word_timestamps=True).")
    return {"words": words, "estimated": est, "source": path}


END_PUNCT = (".", "?", "!", "…")


def sentences(words: list, max_gap: float = 1.2) -> list:
    """Group words into sentences: split after end punctuation, or at a pause
    longer than max_gap when the transcript has no punctuation."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        ends = w["text"].rstrip('"\')]”’').endswith(END_PUNCT)
        gap = (nxt["start"] - w["end"]) if nxt else 0
        if nxt is None or ends or gap > max_gap:
            out.append({"words": cur, "start": cur[0]["start"], "end": cur[-1]["end"],
                        "text": " ".join(x["text"] for x in cur), "complete": ends})
            cur = []
    return out


def fmt(t: float, ms: bool = False) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if ms:
        return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"
    return f"{int(h)}:{int(m):02d}:{int(s):02d}" if h else f"{int(m)}:{int(s):02d}"


if __name__ == "__main__":
    d = load(sys.argv[1])
    ss = sentences(d["words"])
    print(f"{len(d['words'])} words, {len(ss)} sentences, "
          f"{fmt(d['words'][-1]['end'])} long, word times {'ESTIMATED' if d['estimated'] else 'real'}")
