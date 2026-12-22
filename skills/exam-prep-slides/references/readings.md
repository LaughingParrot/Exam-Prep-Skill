# Readings and verification (scan.py)

`scan.py` reads each document once. Pages with a text layer are read exactly from the PDF. For a page without one (a scan, a photo, handwriting, a slide exported as a picture), the model views its contact sheet and writes a **reading**. Every run then merges the readings, verifies everything, and ends with `STATUS: CLEAN` or a list of what is left.

## Slide readings: `WORK/slide_reads.json`
One entry per slide number, for the slides that `titles.txt` marks `[NO TEXT]`. Contact sheets are in `WORK/sheets/slides_read_*.png`. `--per-sheet 4` is enough for titles; `--per-sheet 1` suits small print.
```json
{"12": {"title": "<title as printed>",
        "kind": "content",
        "lines": [{"text": "<title as printed>", "role": "title", "box": [0.20, 0.05, 0.63, 0.15]},
                  {"text": "<first point as printed>", "role": "bullet", "box": [0.08, 0.27, 0.49, 0.34]}],
        "title_color": "#1F3864",
        "diagram": "<what is drawn, in the slide's own terms>",
        "background": "<plain colour, picture, bands>",
        "note": "<what the slide is for>",
        "checked": false},
 "accept": {"<code>": "<why this finding is fine>"}}
```
| Field | Meaning |
|---|---|
| `lines` | Every printed line, in reading order, with its `text` exactly as printed (`?` for a word that cannot be read), its `role`, and its `box`. |
| `role` | One of `title`, `heading`, `body`, `bullet`, `caption`, `label`, `header`, `footer`. The default is `body`. |
| `box` | `[x0, top, x1, bottom]` as fractions (0 to 1) of the slide from its top-left. It need not be exact. A line without a box has no position, so a note cannot target it by text. |
| `kind` | `content`, `divider`, `agenda`, `summary` or `admin`. If left out, it is guessed from the title. |
| `title_color` | The title's colour, if it is not black. The font and body colour are not recorded, so check the look with `--style`. |
| `diagram`, `note` | One sentence each, in the slide's own terms. They feed `--suggest` and tagging. |
| `force` | A slide that has a text layer keeps its PDF text, title and boxes, and only `kind`, `diagram`, `background` and `note` are taken from the reading, unless `"force": true`. Use `force` for a garbled text layer. |
| `checked` | `true` = the model looked at the slide's review sheet and accepts the reading. A slide the model read stays a warning until it is checked. |
| `accept` | Findings with no page (see the codes below), each accepted with a reason. |

To describe the picture on a slide that has text, add `diagram` or `note` to its entry. `--sheets 12,15` makes contact sheets for those slides.

## Typed documents: `WORK/typed/<id>_reads.json`
`<id>` is the file name without its extension. `scan.py docs` writes `WORK/typed/<id>.txt` and `<id>.json`: the text of every page plus an identification **profile**, which holds hints only (heading lines, years, dates, course codes, answer words, question count, stated total). Pages without a text layer get contact sheets `WORK/sheets/<id>_read_*.png`; type them here:
```json
{"2": {"text": "Q3. <question as printed>\n<cell> | <cell> | <cell>\n[FIGURE: <what the figure shows>]", "checked": true},
 "accept": {"q-start": "book excerpt: exercises start at 7.10"}}
```
- Type the page exactly as printed, in reading order:
  - one table row per line, cells joined by ` | `;
  - a figure as `[FIGURE: what it shows]`;
  - a word that cannot be read as `[?]`.
- A page with a text layer keeps the PDF's text unless `"force": true`. A blank page needs no entry.
- A page with a text layer that also holds a figure (a picture, or a drawing beyond table rules) gets `"figures": ["what the figure shows", ...]`: each is added to the typed text as a `[FIGURE: …]` line. When the drawing is only decoration, a box around text or a reference sheet that no question asks about, set `"checked": true` instead. A student's handwriting on a scan is not a figure or a key: type it as `(handwritten on the scan, not printed: ...)`, or leave it out.
- Review sheets `WORK/sheets/<id>_review_*.png` show each page beside its typed text.

## Verification codes
| Code | Level | Meaning | What to do |
|---|---|---|---|
| `unread` | error | No text layer and no reading. | Read or type the page. (A slide or page with no ink is `blank`, an info: a blank slide is tagged SKIP; a blank page needs no entry.) |
| `review` | warn | The model read the page. | View its review sheet; set `"checked": true` when it matches. |
| `garbled` | warn | The text layer has unreadable characters. | Read the page from its picture, with `"force": true`. |
| `ocr` | warn | A document page is a scan with a text layer made by OCR software. Such text can hold wrong words and scrambled tables and still look readable. | Compare it with its picture; set `"checked": true` when it matches, else type the page with `"force": true`. |
| `spacing` | warn | The words of the text layer run together (several runs of 25 or more letters without a space; scripts written without spaces, such as Chinese, Japanese and Thai, are not counted). | Type the page from its picture, with `"force": true`. |
| `unreadable` | warn | `?` or `[?]` in a reading. | Look again at a higher `--dpi`. |
| `no-title` | warn | A content slide reading has no title line. | Add it, or check the slide. |
| `overlap` | warn | Two line boxes overlap. | Fix the misplaced box. |
| `ink-outside` | warn | Ink lies outside every line box (the blue box on the review sheet). | Add the missing lines, or describe the figure in `diagram`. |
| `mostly-picture` | warn | A slide with a text layer is mostly a picture. | Describe it in `diagram` or `note`. |
| `odd-size` | warn | A stray page (fewer than 3 in a row) has a size other than the deck's. Sections of 3 or more pages in another size (a deck joined from 16:9 and 4:3 sessions) are only noted once, as info `sizes`. | Check it; accept with `checked`. |
| `differs` | warn | A forced reading matches the text layer under 85 %. | Decide which is right. |
| `sparse` | warn | Far less typed text than the page's ink suggests. | Type the missing part (a column, table or caption). |
| `q-start`, `q-gap`, `q-repeat` | warn | Question numbers do not run 1, 2, 3 … | Find the missing page or the double-typed page, or `accept` with a reason (an excerpt, a choice of sections). |
| `marks-total` | warn | The printed marks (`[6]`, `(6 marks)`, `[3M+3M = 6M]`) do not add up to the total stated in a page header (`MM: 57`, `M.M. 40`, `Max. Marks`, `Maximum Marks`, `Full Marks`, `Total Marks`; a bare `[50]` is not a total). A file with two papers states their sum. | Find the missed mark, or `accept` with a reason (marks given by a rule such as "Q1 to Q20 are 1M each", an answer key that repeats marks, a choice of questions). |
| `figure` | warn | A page with a text layer holds a picture or drawing that its typed text does not describe. | Add `"figures": [...]`, or `"checked": true` when it is decoration. |

`build.py` adds its own checks: `page-count`, `label`, `changed`, `bookmark` (errors that stop publishing) and `shrunk` (content scaled until it is hard to read), `glyphs`, `shaping`, `marks-total`, `unread-slides`, `not-typed`, `typed-stale`, `typed-incomplete`, `figure` (warnings). Its `figure` warning names a page whose typed text holds a `[FIGURE: …]` while no question asked or answered on it draws a `Diagram` or `Table`: redraw the figure in the question (R6). They are listed in `OUT/build.json`.
