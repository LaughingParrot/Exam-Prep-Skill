# Architecture (for maintaining and extending the skill)

## Modules
`scripts/` holds four files that are run or imported from outside, and the package `examprep/` that does the work:

- **Command lines:** `scan.py` (read and verify), `build.py` (check, draw, publish) and `feedback.py` (prepare an issue).
- **Facade:** `plan.py`, the one name a `config.py` imports.
- **Package:** `core` ← `reading` and `drawing` ← `planning` ← `output`. `core` uses no other package, and nothing but `build.py` uses `output`.

Imports run only upward in this table (a module uses the ones above it); there are no cycles. Every module, class and function has a docstring that states its arguments, its result and its errors: read those for detail.

| Module | Responsibility | Public interface |
|---|---|---|
| `core/errors.py` | How a run fails. | `UserError`, `cli` |
| `core/files.py` | Checked PDFs, atomic writes, JSON, hashes, the staging folder. | `pdf_pages`, `atomic_write`, `save_json`, `load_json`, `file_hash`, `shown_path`, `Staging` |
| `core/images.py` | Pages as pictures; ink and background. | `page_image`, `PageImages`, `render_page`, `ink_mask`, `ink_share`, `save_image` |
| `core/report.py` | Verification reports and the STATUS line. | `Report` of `Finding`s, `status` |
| `core/labels.py` | Page numbers and labels as text. | `page_range`, `range_text`, `pages_text`, `chapter_of`, `one_line`, `natural` |
| `core/dates.py` | Dates as documents print them, in several languages, and which part is the day. | `readings`, `settle`, `YEAR` |
| `core/privacy.py` | Masks personal data in text somebody may publish. | `mask` |
| `reading/pages.py` | Rotated, cropped and offset pages: the page as shown and as stored. The text of every page, quickly. | `upright`, `size`, `onto`, `texts` |
| `reading/text.py` | What reading a slide and reading a document share: words of any script, word gaps, unreadable characters, figures, blank pages, the shape of a readings file. | `words`, `normal`, `run_together`, `word_gap`, `symbol_decoded`, `garbled`, `area`, `has_figure`, `is_blank`, `check_readings` |
| `drawing/typeset.py` | Fonts with fallback (PDF standard fonts, then ZapfDingbats, STIX, then a font installed on the machine) and LaTeX equations. | `styled`, `family_of`, `style_of`, `width`, `draw`, `markup`, `literal`, `rise`, `depth`, `Canvas`, `MISSING`, `UNSHAPED` |
| `drawing/colours.py` | Colour conversion, brightness, readable ink. | `col`, `hexstr`, `luminance`, `readable` |
| `drawing/templates.py` | Templates: what an inserted slide looks like. | `register_template`, `sized`, `describe`, `TEMPLATES` |
| `drawing/measure.py` | Templates measured from the deck. | `from_map` |
| `drawing/elements.py` | The elements inserted slides are made of. | `El` → `Text Note Gap Break Code`, `Surface`, `P`, `walk`, `marker`, `cut_text`, `is_heading` |
| `drawing/tables.py` | The elements that arrange other content. | `El` → `Table Columns` |
| `drawing/diagram.py` | The `Diagram` element: layout, edge routing, labels. | `El` → `Diagram` |
| `drawing/slide.py` | One inserted slide, and the flow of elements over slides. | `Surface` → `Slide`, `flow`, `fit`, `clip`, `CORNER_TAG`, `SHRUNK` |
| `drawing/notes.py` | Places a note on an original slide without covering anything. | `place`, `draw`, `text_size` |
| `reading/slide_kinds.py` | What a title says about its slide, in several languages. | `kind_of`, `terms` |
| `reading/slide_text.py` | One slide read from its text layer. | `read_slide` |
| `reading/slidemap.py` | The slide map: one read of every slide, cached; slide suggestions. | `SlideMap.open` |
| `reading/chapters.py` | The check of the bookmarks, and the proposal of chapters when they are wrong. | `check_bookmarks`, `audit`, `signals` |
| `reading/typeddoc.py` | The typed version of a question or answer document, and its identification profile. | `TypedDoc.open`, `doc_id`, `typed_path` |
| `reading/sheets.py` | Contact and review sheets. | `write_sheets`, `captioned`, `LAYOUT` |
| `reading/verify.py` | The checks of every reading. | `Verifier` → `SlideVerifier`, `DocVerifier` |
| `planning/records.py` | The records a config declares, the fixed vocabularies, the settings. | `Source`, `Place`, `Answer`, `Topic`, `Question`, `Annotation`, `TAGS`, `stated` |
| `planning/config_api.py` | The functions config.py calls, and the run of a config. | `__all__`, `execute` |
| `planning/plan.py` | Validation of the whole plan, derived values (order, weights, marks, chapters, tags). | `load` → `Plan`, `Plan.resolve(smap)`, the queries `places_of`, `questions_of`, `solve_set`, `on_slide`, `tag_counts` |
| `output/captions.py` | The words around a question: label, places, marks, footer, footnote. | `label`, `with_label`, `asked`, `marks_of`, `footer`, `footnote` |
| `output/kit.py` | DRAW: every inserted page and overlay, drawn once. | `Drawing` → `Drawn` |
| `output/merge.py` | MERGE: one PDF, with page labels and bookmarks. | `merge`, `all_bookmarks` |
| `output/checks.py` | VERIFY: the merged PDF and the plan's content. | `verify`, `undrawn_figures`, `shrunk_content` |
| `output/index.py` | The question index workbook. | `write(plan, layout, path)`, `IndexWorkbook` |
| `output/publish.py` | PUBLISH: one whole build. | `build`, `rehearse` |
| `plan.py` | What config.py imports: `from plan import *`. | the config API |
| `scan.py` | Command line: `slides` and `docs`. | `cmd_slides`, `cmd_docs` |
| `build.py` | Command line: `--check`, or a build. | `main` |
| `feedback.py` | Command line: a masked report and a filled-in issue link. It sends nothing. | `report`, `link` |

## Data flow
```
SLIDES.pdf ──scan.py slides──► WORK/_slide_map.json (+ slide_reads.json) ──► SlideMap ─┐
FILE.pdf … ──scan.py docs───► WORK/typed/<id>.txt|json (+ <id>_reads.json)  (read by   │
                                                                             the model) │
config.py ──plan.load──► Plan ──resolve(SlideMap)──► chapters, tags ─────────────────────┤
                                                                                         ▼
                        build.py: DRAW (output/kit) → MERGE (merge) → VERIFY (checks) → PUBLISH (publish)
                                                                                         │
                     OUT/<OUTPUT_PDF>, OUT/<OUTPUT_INDEX> (output/index), OUT/build.json ◄───┘
```

## Code structure
Each piece of behaviour has one definition, used everywhere it is needed:

| Shared piece | Defined in | Used by |
|---|---|---|
| Rendering a page; telling ink from background | `images.page_image`, `PageImages`, `render_page`, `ink_mask`, `ink_share` | reading (blank pages), verify and sheets, measure (backgrounds, logos), notes (free space) |
| Words, word gaps, figures, blank pages | `reading/text.py` | slide_text, slidemap, typeddoc, chapters, verify |
| The dominant text style of some lines | `typeset.style_of` | slide_text (a slide's body style), measure (a template's body style, the deck's usual one) |
| Text shown as typed, not as markup | `typeset.literal` | kit (an IDEA slide titled after its slide) |
| A canvas to draw elements on | `elements.Surface`; `slide.Slide` adds the deck's look | every element; notes draws its `Note` on a bare `Surface` |
| One line of text in a colour; a caption | `Surface.write`, `Slide.caption` | the frame, bullets, tables, diagrams |
| Elements inside elements | `El.walk`, `elements.walk` (`Columns` yields its columns) | config_api (`AI` lines), checks (figures redrawn) |
| The corner tag's size | `slide.CORNER_TAG` | kit (draws it), notes (keeps clear of it) |
| What every check of a reading does | `verify.Verifier`: the report, text-layer checks (`garbled`, `spacing`), pages to review, review sheets | `SlideVerifier`, `DocVerifier` |
| What every readings file must be | `text.check_readings`: numbers in range, known fields, `force` / `checked`, `accept` | `SlideMap.merge`, `TypedDoc.merge` |
| Places, stated marks, tag counts | `Plan.places_of`, `records.stated`, `Plan.tag_counts` | kit (summaries), checks, index (Sources sheet), `Plan.summary` |
| The name of a typed version | `typeddoc.doc_id`, `typeddoc.typed_path` | scan, checks (are the typed versions current?) |
| Every inserted page, drawn once | `Drawing.draw` → `Drawn` | `publish.build` (then merged) and `rehearse` (`--check`) |

## Transaction guarantees (ACID)
- **Atomic.**
  - Products are written into a staging folder inside OUT and moved into place only when the whole build succeeded (`files.Staging`).
  - Before moving anything, every target is checked to be replaceable, so a file open in a viewer stops the build with nothing changed.
  - Single files are written to a temporary name and renamed (`atomic_write`).
- **Consistent.**
  - Every input PDF is opened through `files.pdf_pages`, which turns a missing, empty, non-PDF, password-locked or damaged file into a `UserError`.
  - `plan.load` and `Plan.resolve` validate the whole config, and report every problem together with its config.py line, before anything is drawn. This includes pages past the end of a source or answer file, output names, and element arguments.
  - `build.py --check` also rehearses the drawing (`publish.rehearse`), so content that cannot be drawn is reported before a build.
  - A build never publishes over one of its own inputs.
  - `checks.verify` checks the merged PDF; an error stops publishing.
  - `build.json` records the SHA-256 (first 16 hex digits) of every input and product, the counts and the verification report. Paths in it are relative to config.py's folder, so it does not reveal where the files are on the computer.
  - Products are reproducible: the same inputs give byte-identical files, so equal hashes mean equal products.
- **Isolated.**
  - Intermediate PDFs and cropped images live in a per-run temporary folder.
  - The slide map cache and the equation images are keyed by content hash and by a version (`SlideMap.VERSION`, `typeset.RENDERER`), so a changed input or a changed renderer never hits a stale cache. Raise the version whenever a change alters what is cached.
  - `plan.load` executes config.py against a fresh registry.
- **Durable.** Every file is flushed and fsynced before it is renamed into place.

## Conventions
- **Coordinates.** On slides they are PDF points from the top-left; `measure` and `slide` convert at drawing time. Inserted-slide content uses logical points, with the page scaled to a height of 540.
- **Errors.** A problem in the user's inputs raises `UserError` with a message that says what to do; `cli` prints it without a traceback. Anything else is a bug and keeps its traceback.
- **Reports.** Every check adds a `Finding(level, page, code, message)` to a `Report`.
  - `error` must be fixed.
  - `warn` is fixed, or accepted: `checked` for a page, `accept` with a reason for a whole document.
  - `info` needs nothing.
  - Every command ends with `report.status`.
- **No subject knowledge in code.** Subject-specific content belongs in config.py and `checks.py`, never in the scripts. A title rule matches only titles that are boilerplate in every subject ("References", not "Reference frames").
- **No language assumed.** Text is compared through `text.words` and `text.normal`, which keep the letters of every script. Output is UTF-8 whatever the console's encoding is (`errors.cli`).
- **Nothing personal.** No file of the repository, and no product, holds a path of somebody's computer or an address (`tests/test_repository.py` checks the repository).

## Pages stored rotated, cropped or offset (`reading/pages.py`)
- Everything is measured and drawn for the page as shown: upright, lower left corner at (0, 0). When a deck has other pages, `pages.upright` writes a copy with those pages set upright into WORK; the slide map, the looks and the notes read that copy (`SlideMap.pdf`).
- The study copy is made from the original pages, which stay as stored. `pages.onto` turns the corner tag and the notes to fit each of them.
- `checks._verify_copy` compares the texts as pdfium reads them (`pages.texts`), because pypdf reads every font again on every page. A slide that seems to have lost words is read again with pypdf before it is reported.

## How a look is measured (`measure.from_map`)
- Each part of a look comes from the anchor slide when the anchor has it, otherwise from the nearest slide that does (`_nearest_slide`).
- Fonts and colours come only from slides read from their text layer (`_measured`). A slide the model read has no measured style, so it is used only when no slide has a text layer.
- The body style and margins come from running text (`_prose`): lines below the title, above the footer and outside tables, preferring a slide with bullets. A centred table or diagram labels would otherwise give a narrow column or a small size. Styles are counted by characters, so a one-character bullet line never sets the body colour.
- Bands and logos of a picture slide come from the nearest measured slide.
- The title's place and the body style are checked against the deck's usual ones (`_usual_title`, `_usual_body`: the most common style over the content slides). A slide whose largest top line is really a formula, or whose prose is a code listing or small print, does not set the look.
- Content starts no lower than just under the title, and at the title's left edge when the title is left-aligned.
- The background is the anchor slide rendered by pdfium without its text, small objects and pasted pictures (`_slide_picture`: an object is dropped when it is text, covers under a quarter of the page, or is an image under 60%). Washes and full-page photos stay. A full-page picture that no slide within ±4 repeats is that slide's content (an infographic, a scan), so the background then comes from the nearest content slide without one (`_ground_slide`, `_repeats`).
- Logos: a small image or edge rectangle counts as decoration only when the same box is on a nearby slide (`_decor`, ±4 slides), so pieces of a diagram are not copied as logos. On a picture background the title ends where ink starts in the right half of the title band (`_ink_right`), and the footer stacks above the lowest band that spans the page (`_ink_bottom`).
- When that bottom band is a thin rule (at most `RULE` of the page high) with a free strip under it, where decks print their own footer beside a logo, the footer lines go in that strip, left of the first ink (`foot_zone`: `_ink_bottom` for a picture background, `_rule_zone` for copied bands). Lines that do not fit there, and the footnote, stay above the band.
- The legend after slide 1 takes the look of the first anchor, because slide 1 is usually a cover.
- On extraction (`slide_text.read_slide`), a bullet drawn apart from its text (`_join_bullets`) is joined to the line beside it.
- A page whose text layer has no space characters (LaTeX output) is read with its own word gap (`text.word_gap`): the gaps between neighbouring characters, in em, are split into letter gaps and word gaps by Otsu's threshold. Pages with spaces, pages written in scripts without spaces, and pages with no clear word gaps keep pdfplumber's default. Text that still runs together is reported as `spacing`.
- A note on an original slide (`notes.place`) is set at `NOTE_TEXT` of that slide's body size (between 12.5 and 18 points), and its box widths grow with it.

## How slides are classified (`SlideMap._dividers`, `slide_kinds.kind_of`)
- A slide's kind is `content` unless a rule below says otherwise. A content slide with a figure (`text.has_figure`: pictures covering at least 2% of the page and under 60%, or at least 6 drawn shapes outside table boxes) is never a divider.
- **Divider, by its title:** a titled slide whose title is not boilerplate, with at most two body lines, and a big title or no body.
- **Divider, as a cover:** a slide with no title, or a title repeated on at least 3 slides, whose wordy lines (a word of 3+ letters) share at least 3 lines with at least 2 other slides that are at least 10 slides away, and that has few lines of its own. This finds lecture covers that repeat the course name, the lecturer and the institute.
- **Blank:** a slide with no text and no ink (`text.BLANK` of the page, measured on a 24-dpi render) is `kind='admin'` and is not reported as unread; the verifier notes it (`blank`, info) and `titles.txt` marks it `[BLANK]`.
- **Agenda:** a title such as "Agenda", "Outline", "Topics covered", "Learning objectives". **Summary** and **admin** come from their titles too. The title rules (`slide_kinds.ADMIN`, `slide_kinds.AGENDA`, `slide_kinds.SUMMARY`) cover several languages, and a word that also names subject matter ("references", "overview", "questions") counts only when it is the whole title.
- Tags follow the kind (`Plan._tags`): admin, agenda and divider slides are SKIP unless they carry a note; summary slides are tagged like content slides.

## How a figure is checked
- `text.has_figure` marks slides and document pages that hold a figure. `DocVerifier` warns `figure` on a page with a text layer and a figure, unless its reading has `figures` (added to the typed text as `[FIGURE: …]` lines) or `checked`.
- `checks.undrawn_figures` warns when a page whose typed text holds a `[FIGURE: …]` is a place or key page of questions that draw nothing (`Diagram` or `Table`, also inside `Columns`).

## How a diagram is laid out (`diagram.Diagram`)
- **Text size:** `DIAGRAM_TEXT` times the deck's body size (at least 12) unless `size=` is given.
- **Automatic layout** (no `at=`): breadth-first columns from the start nodes (or the first node), ordered within a column by the mean position of their neighbours; columns wrap into bands that run alternately left and right when the width holds fewer columns. `_column_xs` spaces each band's columns: a gap widens for the longest label crossing it and for the number of edges crossing it, the pitch stays under `COLUMN_MAX`, and the band is centred.
- **Rows** are laid out in two passes: the first places nodes and decides each self-loop's side, the second makes each row as tall as the loops and loop labels above and below it need (at least `ROW` apart); a column shorter than the band sits between rows instead of snapping to them.
- **Edges:** parallel edges of one style merge (`STYLE`). An edge without `bend=` bends apart from its reverse edge, else takes the first of a few bends that passes through no node and stays in the area; when none does, the one through the fewest nodes, then the least outside. A loop goes on the side farthest from the node's other edges and its start arrow.
- **Labels** are drawn last, in the accent colour. A loop's label is fixed; an edge's label takes the first point along its curve whose box overlaps no node and no label already placed, starting nearer the end with fewer edges when one end is a hub (so a hub's labels do not crowd round it).

## Page flow (`slide.flow`)
- Elements fill a slide from the top; one that does not fit splits (`split`) or moves to the next slide, which is titled "(contd.)".
- A heading (`elements.is_heading`: bold, not a bullet) is kept with what it heads (`_keeps`): the next element, or short lead-in paragraphs (up to `LEAD_IN` points) and the figure after them.
- An element that cannot split is scaled into the room left when it misses by at most `1 - SHRINK`. One much taller than an empty slide is cut (`El.cut`: a paragraph between two words, a table row through its cells); what cannot be cut is scaled, and reported as `shrunk` when that makes it hard to read (`LEGIBLE`).
- `Columns.split` cuts both columns at the same height, and only when both have something to show, so the columns move on together.

## Extending
- **A new element** (for example a chart or a chemical structure):
  - Subclass `elements.El` with `height(s, w)` and `draw(s, x, y, w)`, plus `split(s, w, room)` if it can continue on the next slide, `cut(s, w, room)` if it can be taller than a whole slide, and `walk()` if it holds other elements (as `Columns` does).
  - Draw a line of text with `s.write` and a caption with `s.caption`.
  - Use `notes.draw` and `typeset.width` for one-line text and `elements.P` for paragraphs. They give the same mini-markup, equations and font fallback everywhere.
  - Validate the arguments in `__init__` and raise `UserError`: the error then cites the config.py line.
  - A problem that shows only at drawing time (sizes, overlaps, as in `Diagram._fits`) raises `UserError` in `draw`: `build.py --check` rehearses every page, so it is reported with the config.py line before a build.
  - Export it from `config_api.__all__`, and document it in `references/content.md`.
- **A new check on a reading:** add a method to `SlideVerifier` or `DocVerifier` that calls `Report.add(level, page, code, message)`, and call it from `run`. A check that holds for slides and documents alike belongs in `Verifier`. Document the code in `references/readings.md`.
- **A new field in a readings file:** add it to the reader's `ALLOWED` and check its value in its `merge`; `check_readings` does the checks every readings file shares.
- **A new check on the build:** add it to `checks.verify`. Use `error` only when publishing the PDF would break a rule in SKILL.md.
- **A new source kind:** add it to `records.KINDS`, and describe it in `references/config.md`.
- **A new index sheet:** add a method to `IndexWorkbook` and call it from `write_all`, using only data in `Plan` and `layout`.
- **Weights, the marks scale, tag rules:** change `Plan._weights`, `Plan._marks` and `Plan._tags`. Their docstrings, SKILL.md R5 and R13, and `references/config.md` must say the same thing.
- **Tags** themselves are fixed (SKILL.md R2). Change `records.TAGS` only together with the legend text and the docs.

## Tests
The folders `tests/`, `examples/` and `.github/` are in the skill's repository (https://github.com/LaughingParrot/Exam-Prep-Skill), not in the installed package.

`python -m unittest discover tests` runs everything in about a minute. The tests make their own small course; they need only the skill's libraries.

| File | What it covers |
|---|---|
| `tests/test_outcomes.py` | Every way a run can go wrong, end to end: bad config values, damaged or locked PDFs, malformed readings, odd documents. No case may end in a traceback. Add a case for every bug fixed. |
| `tests/test_units.py` | The rules that must hold for any subject and language: slide kinds, words of every script, list markers, slide suggestions, dates, masking. |
| `tests/test_repository.py` | The repository itself: every function documented, layers without cycles and in the order above, links and names in these documents, no personal data, reproducible products. |
| `tests/test_automation.py` | The guard of the automatic fixes (`.github/scripts/check_patch.py`), and that the issue forms, the feedback link and the workflows agree. |

`python examples/build_all.py` then rebuilds the eight examples; every one must end `STATUS: CLEAN`. Compare the PDFs with the committed ones: a refactoring leaves them byte-identical.
