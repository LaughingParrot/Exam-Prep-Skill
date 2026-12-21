# Architecture (for maintaining and extending the skill)

## Modules
Imports run only downward in this table; there are no cycles.

| Module | Responsibility | Public interface |
|---|---|---|
| `base.py` | User errors, verification reports, atomic writes, staging, hashing, page-number text. | `UserError`, `cli`, `Report`, `status`, `pdf_pages`, `atomic_write`, `save_json`, `load_json`, `save_image`, `file_hash`, `Staging`, `page_range`, `range_text`, `pages_text`, `chapter_of`, `natural` |
| `typeset.py` | Fonts with fallback (PDF standard fonts, then ZapfDingbats, STIX, then a font installed on the machine) and LaTeX equations. | `styled`, `family_of`, `width`, `draw`, `markup`, `tallest`, `rise`, `MISSING`, `UNSHAPED` |
| `render.py` | Templates (looks), the inserted-slide frame, elements, page flow. | `register_template`, `sized`, `from_map`, `describe`, `Slide`, `Text Note Gap Break Code Table Columns Diagram`, `flow` |
| `notes.py` | Places a note on an original slide without covering anything. | `place`, `draw` |
| `scan.py` | Reading and verification of slides and documents; chapter audit; slide suggestions. Command line. | `SlideMap`, `SlideVerifier`, `TypedDoc`, `DocVerifier`, `audit`, `check_bookmarks`, `doc_id` |
| `plan.py` | The config API, validation of the whole plan, derived values (order, weights, marks, chapters, tags). | `load` → `Plan`, `Plan.resolve(smap)`; the config API (`__all__`); `TAGS` |
| `index.py` | The question index workbook. | `write(plan, layout, path)` |
| `build.py` | Draw, merge, verify and publish the study kit. Command line. | `build`, `rehearse`, `verify`, `merge`, `Drawing` |

## Data flow
```
SLIDES.pdf ──scan.py slides──► WORK/_slide_map.json (+ slide_reads.json) ──► SlideMap ─┐
FILE.pdf … ──scan.py docs───► WORK/typed/<id>.txt|json (+ <id>_reads.json)  (read by   │
                                                                             the model) │
config.py ──plan.load──► Plan ──resolve(SlideMap)──► chapters, tags ─────────────────────┤
                                                                                         ▼
                        build.py: DRAW (render, notes) → MERGE (pypdf) → VERIFY → PUBLISH
                                                                                         │
                     OUT/<OUTPUT_PDF>, OUT/<OUTPUT_INDEX> (index.py), OUT/build.json ◄───┘
```

## Transaction guarantees (ACID)
- **Atomic.**
  - Products are written into a staging folder inside OUT and moved into place only when the whole build succeeded (`base.Staging`).
  - Before moving anything, every target is checked to be replaceable, so a file open in a viewer stops the build with nothing changed.
  - Single files are written to a temporary name and renamed (`atomic_write`).
- **Consistent.**
  - Every input PDF is opened through `base.pdf_pages`, which turns a missing, empty, non-PDF, password-locked or damaged file into a `UserError`.
  - `plan.load` and `Plan.resolve` validate the whole config, and report every problem together with its config.py line, before anything is drawn. This includes pages past the end of a source or answer file, output names, and element arguments.
  - `build.py --check` also rehearses the drawing (`build.rehearse`), so content that cannot be drawn is reported before a build.
  - A build never publishes over one of its own inputs.
  - `build.verify` checks the merged PDF; an error stops publishing.
  - `build.json` records the SHA-256 (first 16 hex digits) of every input and product, the counts and the verification report.
  - Products are reproducible: the same inputs give byte-identical files, so equal hashes mean equal products.
- **Isolated.**
  - Intermediate PDFs and cropped images live in a per-run temporary folder.
  - The slide map cache and the equation images are keyed by content hash and by a version (`SlideMap.VERSION`, `typeset.RENDERER`), so a changed input or a changed renderer never hits a stale cache. Raise the version whenever a change alters what is cached.
  - `plan.load` executes config.py against a fresh registry.
- **Durable.** Every file is flushed and fsynced before it is renamed into place.

## Conventions
- **Coordinates.** On slides they are PDF points from the top-left; `render` converts at drawing time. Inserted-slide content uses logical points, with the page scaled to a height of 540.
- **Errors.** A problem in the user's inputs raises `UserError` with a message that says what to do; `cli` prints it without a traceback. Anything else is a bug and keeps its traceback.
- **Reports.** Every check adds a `Finding(level, page, code, message)` to a `Report`.
  - `error` must be fixed.
  - `warn` is fixed, or accepted: `checked` for a page, `accept` with a reason for a whole document.
  - `info` needs nothing.
  - Every command ends with `base.status`.
- **No subject knowledge in code.** Subject-specific content belongs in config.py and `checks.py`, never in the scripts.

## How a look is measured (`render.from_map`)
- Each part of a look comes from the anchor slide when the anchor has it, otherwise from the nearest slide that does (`_nearest`).
- Fonts and colours come only from slides read from their text layer (`_measured`). A slide the model read has no measured style, so it is used only when no slide has a text layer.
- The body style and margins come from running text (`_prose`): lines below the title, above the footer and outside tables, preferring a slide with bullets. A centred table or diagram labels would otherwise give a narrow column or a small size. Styles are counted by characters, so a one-character bullet line never sets the body colour.
- Bands and logos of a picture slide come from the nearest measured slide.
- The legend after slide 1 takes the look of the first anchor, because slide 1 is usually a cover.
- On extraction (`scan.read_slide`), a bullet drawn apart from its text (`_join_bullets`) is joined to the line beside it.

## Extending
- **A new element** (for example a chart or a chemical structure):
  - Subclass `render.El` with `height(s, w)` and `draw(s, x, y, w)`, plus `split(s, w, room)` if it can continue on the next slide.
  - Use `typeset.draw` and `typeset.width` for one-line text and `render.P` for paragraphs. They give the same mini-markup, equations and font fallback everywhere.
  - Validate the arguments in `__init__` and raise `UserError`: the error then cites the config.py line.
  - A problem that shows only at drawing time (sizes, overlaps, as in `Diagram._fits`) raises `UserError` in `draw`: `build.py --check` rehearses every page, so it is reported with the config.py line before a build.
  - Export it from `plan.__all__`, and document it in `references/content.md`.
- **A new check on a reading:** add a method to `SlideVerifier` or `DocVerifier` that calls `report.add(level, page, code, message)`, and document the code in `references/readings.md`.
- **A new check on the build:** add it to `build.verify`. Use `error` only when publishing the PDF would break a rule in SKILL.md.
- **A new source kind:** add it to `plan.KINDS`, and describe it in `references/config.md`.
- **A new index sheet:** add it to `index.write`, using only data in `Plan` and `layout`.
- **Weights, the marks scale, tag rules:** change `Plan._weights`, `Plan._marks` and `Plan._tags`. Their docstrings, SKILL.md R5 and R13, and `references/config.md` must say the same thing.
- **Tags** themselves are fixed (SKILL.md R2). Change `plan.TAGS` only together with the legend text and the docs.
