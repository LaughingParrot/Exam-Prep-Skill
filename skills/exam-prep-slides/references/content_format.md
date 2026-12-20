# Writing the CONFIG module (config.py)

`assemble.py` and `build_index.py` both load one Python file. Keep it in the working directory, next to nothing else.

```python
import sys; sys.path.insert(0, '<skill>/scripts')
from helpers import *            # T Q B Hd N AI X add U annotate + element classes and helpers
from render import register_template, HexColor

SLIDES = '/mnt/user-data/uploads/<slides>.pdf'
OUT_NAME = 'OS-Slides with solve pages.pdf'          # optional
INDEX_NAME = 'OS question index.xlsx'             # optional
ORDER = ['25-26 S2', '25-26 S1', '24-25 S2']      # newest first
PAPERS = {'25-26 S2': dict(qfile='25-26_S2_.pdf', kfile='25-26_S2_A.pdf', date='06-05-2026', weight=3), ...}
#   any source works: only qfile (the file name) is required. The key is the title shown in the footer; give kfile, date and
#   weight only if the source has them, e.g.  'Tutorial 3': dict(qfile='tut3.pdf')
TOPICS = {'mlpaging': dict(bm='8__Memory_Management', name='Multilevel Paging', slides='pp. 484-489', anchor=489), ...}
#   bm must equal a top-level bookmark title exactly; anchor = solve pages go right AFTER this original slide
TPL = {489: 'arial', 556: 'green', ...}           # template per anchor (see below)
RANGES = [(1, 3, 'X'), (4, 22, 'S'), (472, 491, 'K'), ...]   # cover every page 1..N ; K=KEY S=SKIM X=SKIP
VIDEOS = {'mlpaging': 'https://www.youtube.com/results?search_query=gate+smashers+multilevel+paging'}
THIN = {'mlpaging', 'raiddp'}                     # topics the slides explain poorly (video needed)
```

## Templates
Built in (render.TEMPLATES): `arial` (black centred Arial title), `brown` (bold brown title, ● bullets),
`calibri`, `green` (bold green title, magenta accent), `blue` (bold blue title), `bits` (left serif title plus
images/rects). Match each anchor slide by measuring it with `inspect_slides.py --style`. New look:

```python
register_template('navy', top=95, font='Sans', tfont='Sans-B', tsize=32, tcolor=HexColor('#1F3864'), talign='c', ty=45,
                  bullet='●', bcolor=HexColor('#1F3864'),
                  images=[('/path/logo_crop.png', 519, 482, 176, 58)],      # (png, x, y, w, h) in points, y from bottom
                  rects=[(0, 434, 186, 4, '#FCB017')])                       # coloured bars
```
To copy a logo or footer band: render the slide with `pdftoppm -r 300`, crop the region (points × 300/72) with PIL,
and put it in `images` at the same position.

## Question units
```python
P = '25-26 S2'
add(P, 'Q2', 16, 'mlpaging', 1, [2, 3],            # paper, label, marks (None if not stated; then size=), topic, question page, answer-key pages
    [Q('question text …', 16), Q('A) … B) …', 15)],  # question slide(s)
    [T('answer line as written in the key'), N('side instruction'), Addr(...)],   # solution slide(s)
    ai=False, hint='one-line intuition shown on the question slide')
U[-1]['A2'] = [...]                                 # optional second solution group ("contd.")
```
- Footer = file name, question number and pages; the paper key (title), date and marks appear only when given.
- **No marks stated:** pass `marks=None, size='small'|'mid'|'big'`. Judge the size from the size and depth of the solution,
  comparing with the questions of the marked sources. `marks.py` turns each size into marks from the stated marks of
  all sources (tertiles; each size = the median of its group, e.g. small 2, mid 5, big 10). If no source states any
  marks, the AI's size still decides and the default scale 2 / 5 / 10 is used and labelled as a default.
  The index sheet shows `Marks (stated)`, `Size`, `Marks (estimated from size)` and `Marks (combined)`, plus a
  `Marks scale` sheet. All shares and rankings use the combined marks; stated marks are never changed.
- `ai=False`: everything is transcribed from the official key. `ai='part'`: key + AI lines, each AI line ends
  with `<super>*</super>` (use `AI(text)`). `ai=True` or `akp=[]`: solved by AI; title gets `*` and a footnote.
- Text uses ReportLab mini-markup: `<b>`, `<i>`, `<super>`, `<sub>`; escape `<` as `&lt;`.
- Content flows onto extra "(contd.)" slides automatically; tables and code split by rows.

## Annotations on original slides
```python
annotate(2, (268, 183, 314, 312), 'Short note: the missing step or reason.',          # slide, target box, note text
         idea=[T('Why …', 20), B('Step 1 …', 18)], title='Short idea title')   # used only if the note does not fit
annotate(7, 'text found on the slide', 'Note text.')                                  # target as a string to search for
```
- `target` is `(x0, top, x1, bottom)` in points, origin at the slide's top-left (the same boxes `pdfplumber` reports).
- The note is drawn like `N(...)` with an orange outline round the target and a straight arrow. `annot.place()` renders
  the slide and chooses the spot, so there are no x/y arguments. The note, outline and arrow never cover slide content.
- When no spot works (or the text is over four lines) the build prints `note not placed` and inserts an IDEA slide
  after the slide instead, from `idea=` (default: a slide holding the note text). `idea_only=True` forces this.
- Several notes on one slide are placed one after another and avoid each other.
- Idea slides use the template of the nearest `TPL` anchor, or `tpl='name'`. Solve pages for the same anchor
  follow them. Idea pages are labelled `<slide>-I<k>`; solve pages keep `<slide>-S<k>` and are numbered separately.
- Corner tags and their colours are fixed in `scripts/tags.py` (KEY, SKIM, SKIP, SOLVE, IDEA); configs do not change them.

## Elements (all from helpers / render)
| Element | Use |
|---|---|
| `Q(text, size)` / `T(text, size)` / `B(text, size, lvl)` / `Hd(text)` | question text, answer text, bullet, bold sub-heading |
| `N(text)` | concise side instruction box (▸) – for missing steps or key slips, never to change the key's answer |
| `AI(text)` | answer line completed by AI (adds *) |
| `Table(rows, size, title=, fills={(r,c):'#hex'}, boldrows=[...])` | any grid; a cell starting with `!` is red |
| `Code(text, size, cols=1|2)` | pseudocode / C code / XOR equations |
| `Row([left elements], [right elements], split)` | two columns |
| `Frames(refs, n, 'LRU'|'FIFO'|'OPT'|'MRU', title=)` | page-replacement trace computed from the string |
| `moves_table(start, seq, size, title, cum=False)` + `DiskChart(start, seq, lo, hi, title, h)` | disk scheduling |
| `Addr([(label,bits),…], ['×8',…], '×2¹³', names=[...])` | multilevel paging translation diagram |
| `SegDiag()` | selector → descriptor → base + offset |
| `Buddy(totalKB, buddy(totalKB, [('req','A',632), ('rel','A'), …]))` | buddy-system memory states |
| `raid_grid(cols, rows, failed_set, p=None)` + `dp_eqs(...)` + `peel_lines(eqs, unknowns)` | RAID DP grid, equations, recovery chain |
| `Graph(nodes{name:(x,y,'P'|'R',instances)}, edges)` | resource-allocation graph |
| `banker_rows(names, avail, alloc, need, order)` | Banker safety table rows |

Glyphs ⊕ ⇒ ∴ ⌈ ⌉ ✗ are switched to DejaVu automatically; everything else uses Liberation (Arial/Times
metrics) or Carlito (Calibri metrics).
