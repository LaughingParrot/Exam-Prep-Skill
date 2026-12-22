# Writing questions and answers: elements, equations, looks

Questions (`q=`) and answers (`a=`) are lists of elements. Each element is drawn in the look of the slide that the solve set follows. Long content continues on extra "(contd.)" slides by itself; tables and code split by rows.

## Elements
| Element | Use |
|---|---|
| `T(text, size=None)` | A paragraph. `size=None` uses the deck's body size, kept between 14 and 20 pt. |
| `B(text, lvl=0)` | A bullet in the deck's bullet style; `lvl=1` for a sub-bullet. Text that starts with its own list marker (`(a)`, `ii.`, `3)`, `①`) shows that marker in the bullet's place, with wrapped lines hanging under the text. |
| `H(text)` | A bold sub-heading (sub-parts, "Argument for", "Step 2"). |
| `N(text)` | A short ▸ side note in a pale orange box: a missing step, a reason, or a slip in the key. Never a replacement for the key's answer. |
| `AI(text)` | A line completed by AI (ends with *). Use it only with `by='key+ai'`. |
| `Table(rows, size=14, header=1, spans=None, fills=None, colw=None, boldrows=(), firstcol_bold=False, title=None)` | Any grid, in the deck's table style. `spans={(row, col): (n_rows, n_cols)}` merges cells. `''` or `None` cells stay blank. `fills={(row, col): '#hex'}` shades a cell, `(row, -1)` a whole row. A cell that starts with `!` is red. A table wider than the slide is set a little smaller; if that is not enough, its long cells wrap. `colw` gives column widths in points (a slide is about 720 wide), not ratios; it is rarely needed. |
| `Diagram(nodes, edges, h=None, size=None, title=None)` | Boxes and arrows: automata, graphs, flowcharts, trees, timelines, cycles, organisation charts. `nodes={'id': dict(at=(x, y), text='...', shape='box'\|'round'\|'circle'\|'diamond'\|'ellipse'\|'none')}`, with x and y from 0 to 1 across and down. **Give `at=` for every node or for none:** with none, the nodes are laid out by themselves in columns from the start node(s), wrapping into rows when wide, and are circles named by their id unless `text=` and `shape=` say otherwise; `h` is then computed (with `at=` it defaults to 200). `edges=[('a', 'b', 'label'), ...]` or `dict(a=, b=, label=, dashed=True, arrow=False)`; `arrow=False` draws an undirected line. Edges between the same two nodes in the same style become one arrow with the labels joined (`0, 1`; long labels stack). `\n` breaks a text into lines. Text follows the deck's body size unless `size=` is given; edge labels take the deck's accent colour. Nodes sit on the slide's background, outlined in the deck's accent; `fill=` and `color=` override that. Automata: `double=True` draws an accepting state, `start='left'` (or top/right/bottom) an entry arrow; an edge with `a == b` is a self-loop, placed away from the node's other edges unless `side=` says otherwise. An edge curves around nodes in its way and away from its reverse edge; `bend=` fixes its curve. Labels move along their edge to stay clear of each other. With `at=`, every node and loop must lie inside the area (width × `h`) and clear of the others: text sized to the deck can need a larger `h`. |
| `Code(text, size=13, cols=1)` | Monospaced lines: program code, pseudocode, step-by-step traces, ledgers, journal entries. A line that starts with `**` is bold. |
| `Columns(left, right, split=0.5)` | Two columns of elements side by side. Too tall for the slide, both columns continue together on the next one. Put large diagrams one after another rather than side by side. |
| `Gap(h)` | Vertical space. |
| `Break()` | Start a new slide here. |

Text takes mini-markup: `<b>`, `<i>`, `<super>`, `<sub>`, also in table cells, diagram labels and titles. Close every tag, in order. Write a literal `<` as `&lt;` and `&` as `&amp;`. `Code` is the exception: it shows its text exactly as typed.

**Page flow.** A sub-heading (`H`) never ends a slide: it moves on with what it heads, together with a short lead-in paragraph and the figure, table or code that follows. An element that cannot split and is at most a quarter too tall for the room left is scaled down to fit there.

A table row shorter than the others ends in blank cells. Spans, fills, `colw` and diagram nodes and edges must fit the grid or the diagram, and diagram nodes must not overlap, or the config check names the line.

## Writing for any subject
Keep the source's structure (SKILL.md R7). Then pick the elements that match the kind of question:
- **Numerical problems** (finance, physics, statistics, engineering): one line per step, each step in LaTeX. Put the result last, and show tables of working with `Table`. Compute every number in `checks.py` (R12).
- **Long-answer and essay questions** (history, law, literature, management): use `H` for each part of the argument and `B` for points. Keep the key's or model answer's order. A marking scheme becomes a `Table` (point | marks).
- **Short-answer and definition questions:** one `T` per answer line.
- **Multiple choice:** `T` for the stem and one `B` per option, exactly as printed. The answer names the option and gives the reason in one line.
- **Diagrams** (processes, cycles, structures, timelines, circuits drawn as blocks): use `Diagram` with the source's boxes, labels and arrows in the same arrangement.
- **Automata and graphs** (DFA, NFA, PDA, Turing machine, state machines, graphs): a state diagram drawn with `Diagram` without `at=`, as the keys draw them, built from the same transition table that `checks.py` tests. A transition table is extra, and only where the keys give one or the question asks for it.
- **Code, algorithms, accounts:** `Code` for the listing, the trace, or the journal and ledger lines.
- **Case studies and passages:** put the passage in `T` (or `Code` when line numbers matter) on the question slide, and only the questions' answers on the solution slide.
- **Sub-parts:** `H('(a)')`, then the elements of that sub-part. To keep sub-parts on separate slides, put `Break()` between them.
- **AI answers** (`by='ai'`, `AI(...)`): written as the course's keys are, in their form and at their depth. Give the result and the one idea that gets there; do not restate the question, list what the slides say, or add a summary.

## Equations (LaTeX)
Every formula is LaTeX between `$...$`, typeset by `typeset.py` with matplotlib's mathtext, so no TeX install is needed. Use raw strings (`r'...'`) so backslashes survive, and `\$` for a literal dollar sign. Equations work in `T`, `B`, `H`, `N`, `AI`, table cells, diagram labels, titles and notes. A formula wider than its column is scaled down to fit.

| What | Write |
|---|---|
| Fractions, roots, powers, indices | `\frac{a}{b}`, `\sqrt{x}`, `\sqrt[3]{x}`, `x_{i}^{2}` |
| Sums, products, integrals, limits | `\sum_{i=1}^{n}`, `\prod`, `\int_0^1 f(x)\,dx`, `\lim_{x \to 0}` |
| Greek letters | `\alpha`, `\beta`, `\Delta`, `\sigma`, `\mu`, `\lambda` |
| Relations | `\leq`, `\geq`, `\neq`, `\approx`, `\equiv`, `\propto`, `\in`, `\subseteq` |
| Operators and logic | `\times`, `\cdot`, `\pm`, `\cup`, `\cap`, `\neg`, `\wedge`, `\vee`, `\oplus` |
| Arrows | `\rightarrow`, `\Rightarrow`, `\leftrightarrow`, `\rightleftharpoons` |
| Words inside a formula | `\mathrm{NPV}`, `\mathrm{mol}` |
| Brackets that grow | `\left( \frac{a}{b} \right)`, `\lfloor x \rfloor`, `\lceil x \rceil` |

These are converted automatically: `\text{..}`, `\operatorname{..}`, `\dfrac`, `\tfrac`, `\bmod`, `\pmod{..}`, `\implies`, `\iff`, `\le`, `\ge`, `\ne`, `\to`, `\xrightarrow{..}`, `\xleftarrow{..}`, `\land`, `\lor`, `\&`, `#`, `%`, and the typed characters `° ± × ÷ · µ ¬ ¹ ² ³ ¼ ½ ¾`. Other typed characters (£, é, ß) are fine too; such a formula is set in STIX instead of Computer Modern.

Not supported: `\begin{align}` and other environments, `\boxed`, `\cancel`, `\underbrace`. The build stops and names the equation; rewrite it, for example with one equation per line.

## Looks (templates)
Every inserted slide copies its anchor slide's look, measured from the slide map. Check it with `scan.py slides SLIDES.pdf work --style <slides>`. Only when the measured look is wrong, register a look and assign it with `look(slide, name)`:
```python
register_template('mine', tfont='Serif', tbold=True, tsize=32, tcolor='#8B0000', talign='l', ttop=40,
                  font='Sans', size=18, body='#222222', bullet='■', bcolor='#8B0000', content_top=100,
                  background='#FDF6E3', rects=[(0, 520, 960, 20, '#8B0000')], images=[('logo.png', 820, 10, 120, 40)],
                  table=dict(font='Sans', header_fill='#E6C9A8', grid='#8B0000'))
look(46, 'mine')
```
| Field | Meaning |
|---|---|
| `page` | `(width, height)` in points. A look made for 720 × 540 is scaled to the deck's size. |
| `background`, `background_image` | A fill `'#RRGGBB'`, or the path of a full-slide picture. |
| `rects`, `images` | Bands `(x, top, w, h, '#RRGGBB')` and logos `(png, x, top, w, h)`, in points from the top-left. |
| `tfont tbold titalic tsize tcolor talign ttop tx` | The title: family, bold, italic, size, colour, alignment (`'l'`, `'c'`, `'r'`), top of its text, left edge. |
| `font size body` | Body family, size and colour. |
| `bullet bcolor bullet2 b2color` | Bullet characters and colours, levels 0 and 1. |
| `content_top margin_l margin_r` | The content area. |
| `accent` | The colour of table and diagram titles. |
| `table` | `dict(font, size, color, header_fill, grid)`. |

The families are `Sans` (Helvetica), `Serif` (Times) and `Mono` (Courier): the PDF standard fonts, which need no install. A deck in any other typeface is matched to the closest family. A character those fonts lack is drawn automatically with another font: Greek, Cyrillic, arrows and ✓ ✗ with the symbol fonts; ₹, Chinese, Japanese, Korean, Indic and other scripts with a font installed on the machine. If the build reports `glyphs` (no font on the machine has a character), write it in LaTeX or with other characters. If it reports `shaping`, Arabic, Hebrew, Indic or Thai text is drawn as separate letters, left to right: write it in transliteration, or tell the user which slides show it.
