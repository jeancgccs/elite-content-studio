# Phase 6: Editing Direction

Produce an edit plan an editor (or the creator at midnight) can execute without
guessing. Reference the script's timestamps and retention beats — the edit's job
is to protect and amplify the retention architecture the script designed.

## Edit plan format

```
## Edit Plan: [video title]
**Runtime target**: [mm:ss] | **Pace**: [cuts every ~Xs baseline]
**Software**: [creator's NLE — tailor terminology to it]

### Global treatments
- Captions: [style, when]
- Color: [grade direction]
- Music: [tracks by section, with the emotional function of each]
- Sound design: [SFX families, mix notes]

### Timeline (by script section)
[mm:ss] Section — cut rhythm, zooms, graphics, b-roll coverage, music cue, notes
```

## Cutting principles

- **Kill dead air ruthlessly**: breaths, "um"s, restarts, and the half-second
  pauses between sentences. Jump cuts are the native grammar of YouTube — but vary
  them with angle changes and b-roll so the rhythm doesn't hypnotize.
- **Cut on motion or meaning**, not on a timer. Baseline pace by genre:
  high-energy entertainment 1.5–3s per cut; teaching 4–8s; storytelling breathes
  longer where emotion needs room.
- **First 30 seconds get triple attention**: tightest cuts, best b-roll, no logo
  intros. Most abandonment happens here; the edit either confirms the click or loses it.
- **Punch-in zooms** (10–20%) on key sentences substitute for a second camera and
  re-focus attention. Alternate in/out; never zoom on every line.
- **The J-cut and L-cut** (audio leads or trails the picture) make transitions
  feel professional and keep momentum across scene changes.

## Take selection & cut points (raw multi-take footage)

Most creators record a sentence, dislike it, say it again, and warm up as
they go. The raw file is the script read two or three times over. Pick one
version of each sentence and lay them back to back:

1. Get the intended script (or rebuild it from the fullest take); number the sentences.
2. Tag every transcript segment with the sentence it attempts, or `x` for
   restarts and mutters ("okay, again").
3. Per sentence, pick the take that is **fluent and later** (people warm up)
   and matches the meaning; the live wording usually beats the written one.
4. **Keep one-breath runs whole**: when sentences 5–8 came out in one good
   pass, use the run as one piece. One cut beats four.
5. **Cut on word times, not waveforms by eye**: in ≈ first word − 0.10–0.15 s,
   out ≈ last word + 0.20–0.30 s, never into the next spoken word. A word
   Whisper says lasted three seconds is hiding a restart; find the real sound
   with `silencedetect` (`post-production.md`).
6. **Pauses**: under ~0.5 s are the speaker's rhythm, keep them; over ~1 s,
   cut and hide the jump with a punch-in or angle change.
7. **Blinks and quick glances stay.** Cover only real look-aways (eyes off
   lens > ~0.5 s) with the cheapest fix: trim, punch in, hold a graphic. One
   audited reel hid every flagged blip behind B-roll and left the speaker on
   screen a third of the time; that kills the trust a face builds.
8. **Nothing appears that wasn't said.** A joke in the script the speaker
   never delivered doesn't show up as a caption or card; say so in the handover.

(Adapted from kurbaitaev/ghost-editor and mariagorskikh/talking-head-reel, MIT.)

## Retention edits

- At every scripted retention beat, make the edit do something: graphic pops in,
  music shifts, cut to b-roll, zoom, or silence.
- **Payoff protection**: when the video's biggest moment arrives, slow down —
  wider shot, music drop or swell, let it land. Rushing the payoff wastes the
  whole build.
- Trim the ending hard: the moment the content is done, get to the bridge and
  end screen. Long goodbyes crater average view duration.

## Captions & text

- Short-form: always-on captions, 1–4 words at a time, synced to speech, safe-zone
  aware (see `platforms.md` for zones). Emphasize keywords with color/scale — one
  accent color, consistent.
- Long-form: on-screen text for key numbers, steps, and quotes only; lower thirds
  for names/sources; keep every text element inside title-safe margins and on
  screen long enough to read twice.
- Upload real subtitle files (or edit auto-captions) — accessibility and
  search indexing both benefit.

## Graphics, memes & motion

- Graphics must earn their place: clarify a number, map a concept, or land a joke.
  Style-match the brand palette from `production.md`.
- Meme/reaction inserts: genre-dependent — great for gaming/commentary, jarring
  for premium educational brands. Match the channel's register; when in doubt, less.
- Everything enters on the spoken word that names it (not before) and
  everything exits; lingering graphics read as clutter.
- **Never invent numbers in a graphic.** Charts, prices, and results show the
  creator's real figures, or relative bars and labels taken from the script,
  marked as illustrative.

### B-roll and motion cutaways

- **Density**, agreed with the creator up front: light 2–4 per minute (only
  the strongest moments), medium 4–7 (default), heavy (most lines, short face gaps).
- **Full-frame cutaway** (3–10 s) when the line describes something to *see*:
  a product, a process, a number, a comparison. Then give the face back.
- **Don't cut away** in the first second of the hook, or on personal,
  emotional, or opinion lines: that's where the face does the work.
- Leave **at least ~2 s of face** between cutaways.
- When the frame has empty space (picture-in-picture, a split), a panel in
  that space can run long because the speaker stays visible.
- Pace changes to speech: one visual change per spoken beat, roughly
  0.4–1.2 s apart.

### Motion timing

| Element | Duration | Easing |
|---|---|---|
| Small pop (chip, icon, tick) | 150–250 ms | ease-out |
| Card or list item reveal | 300–500 ms | ease-out (expo feel) |
| Headline / full-screen text | 500–800 ms | ease-out |
| Camera push or pan | 0.8–2 s | ease-in-out |
| Number count-up | 0.6–1.2 s | ease-out |
| Any exit | ~70% of its entrance | ease-in |

- Enter with ease-out (fast then settling), leave with ease-in; move things
  already on screen with ease-in-out. Linear motion looks mechanical.
- Longer travel gets more time, but less than proportionally (≈ square root
  of the distance), so big moves don't drag.
- Staggered groups: keep the whole stagger under ~0.8 s.
- **Lower thirds**: in under a second, a still hold of 4–6 s, out in ~0.5 s;
  text on its own backing (it must read over any footage); inside title-safe
  (5–6% from every edge); name ~50–80 px tall at 1080p, role about half; first
  and last frames empty so it never pops in the edit. Deliver with alpha
  (ProRes 4444 `.mov` for NLEs, WebM for OBS/browsers).

(Timing guidance adapted from iart-ai/motion-skills and Barty-Bart/motion-graphics, MIT.)

## Audio mix

- Dialogue is king: music beds 15–25 dB under voice; duck music automatically or
  manually on every spoken line.
- Target loudness around -14 LUFS integrated for online platforms; peaks ≤ -1 dB.
- De-noise lightly (aggressive NR sounds underwater), EQ: high-pass ~80 Hz,
  gentle presence boost 2–5 kHz, then light compression for consistency.
- Sound effects mixed low — felt, not noticed.

### SFX levels and density

Normalize the voice first, then set every effect **relative to the voice's
peak level**, by role (measured starting points, adjust by ear):

| Role | Level vs. voice peak |
|---|---|
| UI tick, pop, click | −14 dB |
| Whoosh, swipe | −12 dB |
| Impact, text slam | −8 dB |
| Meme / reaction sound | −3 dB, in a pause |

- **Density**: about 6–12 subtle sounds per minute and 1–3 meme/reaction
  sounds per minute at most; never the same meme sound twice in one video.
- **Rotate variants** (whoosh-1/2/3) so a run of pops doesn't machine-gun one sample.
- **Leave most cuts dry.** A sound on every cut is the cheap-edit signature.
- **A reaction lands ON or just AFTER the punchline, in the pause**, never
  before it. Let the take run on 0.6–1 s so the sound has air, and trim the
  sound's tail before the next word.
- Priority is voice > SFX > music: the bed sits under the effects and ducks
  8–12 dB further under speech.
- **Licensing**: meme sounds ripped from YouTube are common on TikTok/IG trend
  edits but can trigger Content ID on YouTube. For anything monetized, use
  licensed or CC0 libraries (Kenney, Freesound CC0, Mixkit's free licence) and
  keep a credits list.

(Levels and density from kurbaitaev/ghost-editor and Barty-Bart/motion-graphics, MIT.)

## Color

- Correct first (white balance, exposure, skin tones), grade second (mood).
- One consistent look per channel; save it as a preset/LUT for every video.
- Skin tones are the reference — stylize backgrounds, protect faces.

## Music timing

- Map music sections to script sections before fine cutting; cut picture to the
  music's phrase boundaries where possible — edits that land on beats feel "expensive".
- Change or drop the track at major section changes as an invisible pattern interrupt.

## Editing QA checklist

- [ ] First 30s: no intro bloat, promise confirmed visually
- [ ] Every scripted retention beat has a corresponding edit event
- [ ] No stretch >20s without visual change (long-form)
- [ ] Captions accurate, on-brand, inside safe zones
- [ ] Audio: voice clear, music ducked, ~-14 LUFS, no clipping
- [ ] Payoff moment given room to land
- [ ] Ending cuts to bridge + end screen within seconds of content finishing
- [ ] Caption file passes `tools/caption_lint.py`; names checked against the audio
- [ ] Exported file passes `tools/media_check.py` for its platform (loudness
      and true peak measured on the export, not the timeline)
- [ ] One full watch-through of the final file, on the device it's made for
