# Writing the CONFIG module (config.py)

`assemble.py` and `build_index.py` both load one Python file. Keep it in the working directory, next to nothing else.

```python
import sys; sys.path.insert(0, '<skill>/scripts')
from helpers import *            # T Q B Hd N AI X add U annotate + element classes and helpers
from render import register_template

SLIDES = '/mnt/user-data/uploads/<slides>.pdf'
OUT_NAME = 'OS-Slides with solve pages.pdf'          # optional
INDEX_NAME = 'OS question index.xlsx'             # optional
ORDER = ['25-26 S2', '25-26 S1', '24-25 S2']      # newest first
PAPERS = {'25-26 S2': dict(qfile='25-26_S2_.pdf', kfile='25-26_S2_A.pdf', date='06-05-2026', weight=3), ...}
#   any source works: only qfile (the file name) is required. The key is the title shown in the footer; give kfile, date and
#   weight only if the source has them, e.g.  'Tutorial 3': dict(qfile='tut3.pdf')
TOPICS = {'mlpaging': dict(name='Multilevel Paging', slides=(484, 489)), ...}
#   slides = (first, last) original slides that teach it; anchor = the slide the solve pages follow (default: last);
#   a topic not in the slides gives only anchor=<page>. Its chapter is the one holding the anchor (bm='title' overrides).
CHAPTERS = [('Introduction', 1), ('Processes', 23), ...]   # optional: only when the agreed chapters differ
#   from the top-level bookmarks (SKILL.md step 2). Flat list, no hierarchy.
TPL = {489: 'brown'}                              # optional: template overrides per anchor page (see below)
RANGES = [(612, 640, 'X')]                        # optional: tag corrections, K=KEY S=SKIM X=SKIP
SLIDE_MAP = 'work/_slide_map.json'                # optional: reuse the map inspect_slides.py made (default OUT/_slide_map.json)
```

## Templates
Every inserted slide copies the slide it follows, read from the slide map (`scripts/templates.py`): page size,
background colour or picture, coloured bands and logos at the top and bottom, title font, size, colour, position and
alignment, body font, size and colour, first- and second-level bullets, and the style of the nearest table. Anything
the anchor lacks comes from the nearest slide that has it. Check with `inspect_slides.py --style <pages>`.

Override only when the automatic look is wrong. Built-in presets (720 × 540, scaled to the deck's size): `arial`,
`calibri`, `brown`, `green`, `blue`. A hand-made look starts from the defaults:

```python
register_template('navy', tfont='Sans', tbold=True, tsize=32, tcolor='#1F3864', talign='c', ttop=30,
                  font='Sans', size=18, body='#000000', bullet='●', bcolor='#1F3864', content_top=95,
                  background='#FFFFFF', images=[('/path/logo_crop.png', 519, 0, 176, 58)],  # (png, x, top, w, h)
                  rects=[(0, 102, 186, 4, '#FCB017')],                                     # (x, top, w, h, colour)
                  table=dict(font='Sans', header_fill='#DCE6F1', grid='#7F7F7F'))
TPL = {489: 'navy'}
```
All positions are points from the slide's top-left. Fonts are families: `Sans` (Arial metrics), `Serif` (Times),
`Cal` (Calibri), `Mono`; bold and italic are separate flags.

## Question units
```python
P = '25-26 S2'
add(P, 'Q2', 16, 'mlpaging', 1, [2, 3],            # source, label, marks (None if not stated; then size=), topic, question page, answer pages
    [Q('question text …'), Q('A) … B) …')],         # question slide(s)
    [T('answer line as written in the key'), N('side instruction'), Addr(...)],   # solution slide(s)
    ai=False, hint='one-line intuition shown on the question slide', taught=[476, 478])
U[-1]['A2'] = [...]                                 # optional second solution group ("contd.")
```
- `taught=[pages]`: original slides outside the topic's range that this question needs. Find them with
  `inspect_slides.py --suggest "question text"` and keep only the ones that really teach it. With the topic's
  `slides=` they decide the KEY / SKIM / SKIP tags.
- Footer = file name, question number and pages; the source title, date and marks appear only when given.
- **No marks stated:** pass `marks=None, size='small'|'mid'|'big'`. Judge the size from the size and depth of the solution,
  comparing with the questions of the marked sources. `marks.py` turns each size into marks from the stated marks of
  all sources (tertiles; each size = the median of its group, e.g. small 2, mid 5, big 10). If no source states any
  marks, the AI's size still decides and the default scale 2 / 5 / 10 is used and labelled as a default.
  The index sheet shows `Marks (stated)`, `Size`, `Marks (estimated from size)` and `Marks (combined)`, plus a
  `Marks scale` sheet. All shares and rankings use the combined marks; stated marks are never changed.
- `ai=False`: everything is transcribed from the official key. `ai='part'`: key + AI lines, each AI line ends
  with `<super>*</super>` (use `AI(text)`). `ai=True` or `akp=[]`: solved by AI; title gets `*` and a footnote.
- Keep the question's structure: same wording, sub-parts, order and given data; tables with the same rows, columns,
  merged cells and blank cells; diagrams with the same boxes, labels and arrows.
- Text uses ReportLab mini-markup: `<b>`, `<i>`, `<super>`, `<sub>`; escape `<` as `&lt;`.
- Text size defaults to the deck's body size (kept between 14 and 20 pt); pass a size only to change it.
- Content flows onto extra "(contd.)" slides automatically; tables and code split by rows.

## Annotations on original slides
```python
annotate(2, (268, 183, 314, 312), 'Short note: the missing step or reason.',          # slide, target box, note text
         idea=[T('Why …', 20), B('Step 1 …', 18)], title='Short idea title')   # used only if the note does not fit
annotate(7, 'text found on the slide', 'Note text.')                                  # target as a string to search for
```
- `target` is `(x0, top, x1, bottom)` in points, origin at the slide's top-left. The slide map holds every text line's
  box (`lines` of each page in `_slide_map.json`), or give a string found on the slide.
- The note is drawn like `N(...)` with an orange outline round the target and a straight arrow. `annot.place()` renders
  the slide and chooses the spot, so there are no x/y arguments. The note, outline and arrow never cover slide content.
- When no spot works (or the text is over four lines) the build prints `note not placed` and inserts an IDEA slide
  after the slide instead, from `idea=` (default: a slide holding the note text). `idea_only=True` forces this.
- Several notes on one slide are placed one after another and avoid each other.
- Idea slides copy the annotated slide's look (or `tpl='name'`). Solve pages for the same anchor follow them.
  Idea pages are labelled `<slide>-I<k>`; solve pages keep `<slide>-S<k>` and are numbered separately.
- An annotated slide is always tagged KEY: a question depends on it.
- Corner tags and their colours are fixed in `scripts/tags.py` (KEY, SKIM, SKIP, SOLVE, IDEA); configs do not change them.

## Elements (all from helpers)
| Element | Use |
|---|---|
| `Q(text)` / `T(text)` / `B(text, lvl=0|1)` / `Hd(text)` | question text, answer text, bullet in the deck's style, bold sub-heading |
| `N(text)` | concise side instruction box (▸) – for missing steps or key slips, never to change the key's answer |
| `AI(text)` | answer line completed by AI (adds *) |
| `Table(rows, size, header=1, spans={(r,c):(rows,cols)}, fills={(r,c):'#hex'}, boldrows=[...], title=)` | any grid, in the deck's table style; merged cells via `spans`; `''` or `None` cells stay blank; a cell starting with `!` is red |
| `Diagram(nodes, edges, h=200)` | flowchart or boxes-and-arrows figure: `nodes={'a': dict(at=(x, y), text='…', shape='box'|'round'|'circle'|'diamond'|'ellipse')}` with x, y from 0 to 1; `edges=[('a', 'b', 'label'), …]` or dicts with `dashed=True` |
| `Code(text, size, cols=1|2)` | pseudocode / C code / XOR equations |
| `Row([left elements], [right elements], split)` | two columns |
| `Gap(h)` | vertical space |
| `Frames(refs, n, 'LRU'|'FIFO'|'OPT'|'MRU', title=)` | page-replacement trace computed from the string |
| `moves_table(start, seq, size, title, cum=False)` + `DiskChart(start, seq, lo, hi, title, h)` | disk scheduling |
| `Addr([(label,bits),…], ['×8',…], '×2¹³', names=[...])` | multilevel paging translation diagram |
| `SegDiag()` | selector → descriptor → base + offset |
| `Buddy(totalKB, buddy(totalKB, [('req','A',632), ('rel','A'), …]))` | buddy-system memory states |
| `raid_grid(cols, rows, failed_set, p=None)` + `dp_eqs(...)` + `peel_lines(eqs, unknowns)` | RAID DP grid, equations, recovery chain |
| `Graph(nodes{name:(x,y,'P'|'R',instances)}, edges)` | resource-allocation graph |
| `banker_rows(names, avail, alloc, need, order)` | Banker safety table rows |

Glyphs ⊕ ⇒ ∴ ⌈ ⌉ ✗ → ≤ ≥ are switched to DejaVu automatically (`SPECIAL` in `scripts/fonts.py`); everything else uses
Liberation (Arial/Times metrics) or Carlito (Calibri metrics), with the Windows/macOS originals as fallbacks.
