# Converting a new state's teacher guides into the app

Goal: an operator (a person + Claude Code) hands over a state's Teacher Guide PDFs and gets a
mobile web app with every lesson placed under the right week/day/chapter/heading, each linked to
its original page, plus a report showing what was checked. Expect every state to look different.

## What is reusable vs. what each state needs

| Step | Reusable as is | Per state (expected work) |
|---|---|---|
| Render pages | `engine/render.py` | — |
| Text layer + legacy fonts | `engine/textlayer.py`, `engine/fonts/` | A new legacy font may need a decoder rule (measure with reconcile) |
| Structure audit | — | **~1–2 h**: look at contact sheets + a few pages, write `state.json` (documents, guides, page ranges) and one `guides/<subject>.profile.json` per layout family |
| Transcription | `engine/jobs.py`, `engine/prompts/transcribe.md` | Run the job sheets with vision subagents (Claude Code) — compute, not people |
| Assembly | `engine/assemble.py` (profile-driven: keys, grouping, continuation, restarts) | Nothing, if the profile names the keys correctly |
| Checks | `engine/verify.py` (sequence, duplicates, numbering, minutes, coverage, plan cross-check) | Set `checks` in the profile (`week-day` or `chapter-days` today; add a new sequence type only if a state uses another calendar) |
| Source misprints | mechanism in `assemble.py`/`verify.py` | Confirm each flagged anomaly on the page image and record it in `anomalies.json` |
| App | `app/` (one runtime and one layout for all states) | `brand` block in `state.json` (colours, logos), `print_colors` and labels in profiles — see “Colours and logos” |
| Review report | `engine/review.py` | Optional: a person ticks placements |

## Steps

1. **Collect PDFs** in one folder (outside the repo). `set TG_SOURCES=<folder>` or pass `--sources`.
2. **Create `states/<state>/state.json`**: copy `states/haryana/state.json`; list `documents`
   (file names) and `guides` (grade, subject, profile, page ranges: `plan`, `lessons`, `guide`).
   One PDF can hold several guides (Haryana Hindi G1 also holds Balvatika-3).
   Optional `groupNames` on a guide gives numbered groups a printed name, e.g. week → the
   textbook lesson taught that week (`{"1": "चित्र चार्ट (परिवार)", …}`); the app shows
   "सप्ताह 1 · चित्र चार्ट (परिवार)". Copy each name exactly as printed in that week's lessons:
   `verify.py` blocks publishing if the name is not found there. A week that teaches two lessons
   lists both, joined by " · " (UP: "रानी भी · मिठाई"); each part must be printed in that week.
3. **Render**: `python engine/render.py <state>`. Look at contact sheets of each guide
   (`_work/wsheet.py` style) to find where lessons start/end and how a page marks its place.
4. **Write the profile(s)** (`states/<state>/guides/*.profile.json`):
   - `hierarchy.keys`: the printed location keys, in order (e.g. `["week","day"]`, `["chapter","days"]`).
   - `hierarchy.group_by`: the key that groups lessons in the app.
   - `layout_notes`: plain sentences telling the transcriber exactly how this guide prints those
     keys, its heading levels, columns, boxes to ignore or keep. **This is where layout knowledge
     goes — never in code.**
   - `checks`: `key_pattern`, `sequence`, `days_per_week`, `expect_one_unit_per_lesson_page`.
5. **Pilot**: `python engine/jobs.py <state> --guide <id> --pages <2 typical pages> --tag=-pilot`,
   run one transcriber, read the JSON, adjust `layout_notes`. Delete the pilot JSON if the notes changed a lot.
6. **Transcribe all**: `python engine/jobs.py <state> --guide <id> --part plan` and `--part lessons`,
   then give each job sheet to a vision subagent (prompt used for Haryana: "Read the job sheet …
   follow it exactly … use only Read and Write"). ~10 pages per agent, run many in parallel.
   Re-running `jobs.py` only lists pages still missing.
7. **Pipeline**: `python engine/pipeline.py <state>` (textlayer → assemble → reconcile → verify →
   publish → review). Publishing refuses guides with errors.
7b. **Independent placement checks** (`engine/crosscheck.py`, run by verify): each lesson's keys are
   compared with signals that did not come from its transcription —
   - **re-read**: `python engine/jobs.py <state> --guide <id> --kind keys`, give the sheets to fresh
     vision agents told not to open other JSON; they read only the location marks
     (`work/keys/`). Any disagreement is an error.
   - **PDF text**: `checks.textlayer_keys` in the profile (regex per key; `max_y` limits it to the
     header band; `pick: "odd-color"` takes the one tab printed in a different colour).
   - **number echo**: `checks.key_echo` — numbers in the lesson text that repeat its keys (Haryana
     worksheets "अभ्यास-पत्रक 13.x" in week 13). A mismatch the PDF text also prints is a source
     reference and becomes a note; otherwise a warning to compare with the page.
   - **printed page numbers** follow the PDF pages; an isolated outlier is flagged, a lasting jump
     in the source numbering is reported as a jump.
   - **reference reading**: if another project already mapped the same PDFs (UP: the archived
     teacher-guide-navigator), store its page→keys map as `states/<state>/reference/<guide>.json`
     (`{"source": "…", "pages": {"<doc>:<page>": [{"week": "1", "day": "4"}, …]}}`). Only placement
     is taken from it, never text. Any disagreement is an error.
   - **pictures**: `figures.py` must end with 0 unplaced; any text-only picture note left without a
     crop needs a targeted `x###.json` box (same format as the picture pass).
7c. **Preparation lists (तैयारी)**: after the lessons are assembled,
   `python engine/jobs.py <state> --guide <id> --kind materials --batch 16` (7 for long lessons) and give
   each sheet to a text-only agent ("Read the job sheet … use only Read and Write"). They list the
   TLM and book pages each lesson names; `engine/materials.py` (in the pipeline) keeps only items whose
   name and quote occur in that lesson's own text, so nothing invented reaches teachers. The app shows
   them as the lesson's “तैयारी” card (with a tick list) and on Today for the next lesson.
8. **Fix every error** (and look at warnings): open the page image; either fix the transcription
   JSON (re-run that page) or, if the page itself is misprinted, add an entry to
   `states/<state>/anomalies.json` with evidence (and a `keys` correction + teacher-facing `notice`
   if placement depends on it). Re-run the pipeline.
9. **Deploy** `build/<state>/site/` (see README).
10. **Optional human review**: share `…/review/index.html`; reviewers tick lessons and download a
    JSON; drop it in `states/<state>/reviews/` and re-run `engine/review.py`.

## Colours and logos (the guide's look, as data)

Every state uses the same app and the same layout. What changes is data, so teachers see the
colours and logos they know from the printed guide. No colour is written in `app/` or `engine/`.

- **State brand** — `state.json` → `brand`: `colors.brand` (app header, Today card, buttons),
  `colors.accent` (current tab, day badge), `logos` (header), `footerLogos`, `department`.
  Optional: `brand-tint`, `accent-tint`, `brand-ink` (links), `on-brand`/`on-accent` (text on those
  colours). Anything left out is derived (pale tints, white or dark text, whichever reads better).
- **Printed colours** — `guides/<family>.profile.json` → `print_colors`, sampled from the page images
  (a colour picker on `build/<state>/site/pages/<doc>/pNNN.webp`; note the pages in `source`):
  - `lesson_band`: the band at the top of a lesson page (chapter band). Leave it out if print changes
    it from week to week; the lesson banner then uses the state brand.
  - `sections`: `[{"heading": "<printed heading, or its start>", "color": "#…", "tint": "#…"}]` —
    the period/block band and the pale colour behind its steps. A section takes the entry whose
    heading its own heading starts with (longest first), so one profile can cover several guides.
  - `default_section`: for sections that match no heading. Without it they use the app's
    rotating neutral palette.
  - A guide in `state.json` can carry its own `print_colors` to override its profile's keys.
- **Readability is checked, not assumed**: `publish.py` (via `engine/theme.py`) computes text colour on
  every band and refuses to publish if any text falls below WCAG AA contrast (4.5:1). Fix the data;
  if the printed text colour is not readable on screen (e.g. white on Haryana's orange), let the app
  pick dark text — the band colour stays as printed.
- The browser bar colour, install name, app icon colour (`manifest`, `icon.svg`) and the fallback
  section colours (`--band-1…5`, derived from `brand` and `accent`) come from the same data.
- **State picker**: every deployed state appears in a “राज्य” dropdown in the header.
  `deploy_pages.py` writes `/states.json` (id + `label` from each `state.json`); the app reads
  `../states.json` and opens `../<id>/`. The root page reopens the state the phone used last.
  To try it locally: `python engine/deploy_pages.py --dry-run` and serve `build/_gh-pages`.

## Lessons from UP (Dec 2026)

- The UP PDFs came from the archived inspiration repo's git history (`git cat-file blob HEAD:curricula/…`);
  the files are not in its working tree. Checksums match its manifest.
- The inspiration repo's lesson text is **condensed/reworded** in places (e.g. Math G1 p19), so it was
  not imported. Text was re-transcribed from the pages; that repo is used only as a placement reference.
- Logos were cut from the vector art on a guide cover (crisp at any size) rather than from
  third-party logo sites with unclear licences.
- Math prints days 4–6 of each week on one page (three units); Class 3 prints no “दिवस 4” — the
  block's own line “चौथे दिन …” is the printed evidence for day 4.

## Lessons from Haryana (Nov 2026)

- Math PDFs had **no text layer at all** (text drawn as vector outlines); Hindi G2/G3 used the
  legacy **Walkman-Chanakya** font; Hindi G1 mostly outlines. Vision transcription was the only
  path that works for every page; the text layer is a checker.
- The decoded text layer is **not** automatically more accurate: on Hindi G2 the bold Chanakya
  font decoded लेखन as लेऽन. Keep `textlayer_policy` at `check` unless the text layer is clean Unicode.
- The sequence check catches real source misprints: Hindi G3 pp139–142 print “सप्ताह-11” inside
  week 20; Math G3 p90 repeats “Day 1-2 / 3-4”. Both are recorded in `anomalies.json`.
- A day can span two pages with no keys on the second page; a column can start mid-block; a page
  can repeat headings for each column. The profile notes + assembly rules handle these.

## Lessons from the Haryana audits (Nov 2026)

- A blind content audit (random sample, word by word against 4× renders) found 0 placement errors
  but ~3% of strings differing from print (nukta dropped, misprints "fixed", a few missing words) and
  a systematic assembly bug (a full-width band printed across all columns was attached to no lesson).
- Run a **proofreading pass** (`jobs.py --kind proofread`) after transcription. Give proofreaders the
  sharp quarter bands (`render.py --quarters`): with half-page images some proofreaders "corrected"
  correct text (अवधारणा → अवधारण, पत्रक → पत्र). Settle any disagreement between passes on a
  high-resolution render, never by majority.
- Repeated template lines (e.g. a multigrade line printed identically on every page) are a cheap
  consistency check: if transcriptions disagree, look at the print once and fix all.
- Then run a fresh blind audit (docs/AUDIT_BRIEFS.md) with a new random seed and report the measured rate.
