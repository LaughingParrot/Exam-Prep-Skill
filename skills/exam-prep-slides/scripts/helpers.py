"""What config.py uses to write question units and annotations:  from helpers import *

Text shortcuts (size=None means the deck's own body size, kept between 14 and 20 pt):
  T(text)  plain text         Q(text)  question text        B(text, lvl=0|1)  bullet in the deck's bullet style
  Hd(text) bold heading       N(text)  ▸ side note           AI(text)  a line completed by AI (gets a * mark)
Elements: Text Note Gap Code Table Row Diagram (render.py) and the OS diagrams of elements_os.py.

add(paper, q, marks, topic, qp, akp, Q_elements, A_elements, ai=False, hint=None, size=None, taught=None)
  marks   as stated by the source, or None; then give size='small'|'mid'|'big' (judged from the solution's size)
  qp      page of the question in the question file;  akp  answer-key pages ([] if the key has no answer)
  ai      False: official key transcribed;  'part': key + AI-completed lines (marked *);  True: solved by AI
  taught  original slide pages that teach what this question needs (besides the topic's slides); they decide the
          KEY / SKIM tags (tagging.py). inspect_slides.py --suggest "question text" lists likely pages.
  After add(), U[-1]['A2'] = [...] adds a second solution group.

annotate(page, target, text, idea=None, title=None, tpl=None, idea_only=False)  see its docstring.
"""
from render import Text, Note, Gap, Code, Table, Row, Diagram   # noqa: F401
from elements_os import Frames, DiskChart, Raid, Addr, SegDiag, Buddy, Graph   # noqa: F401
from solve_lib import replace, moves, buddy, raid_dp_peel   # noqa: F401

X = '⊕'


def T(s, size=None, **k):
    return Text(s, size=size, **k)


def Q(s, size=None, **k):
    return Text(s, size=size, **k)


def B(s, size=None, lvl=0, **k):
    return Text(s, size=size, bullet=True, lvl=lvl, **k)


def Hd(s, size=None):
    return Text(s, size=size, bold=True, after=3)


def N(s):
    return Note(s)


def AI(s, size=None):
    return Text(s + '<super>*</super>', size=size)


# ---------------------------------------------------------------------------------------------------- units

U = []


def add(paper, q, marks, topic, qp, akp, Qe, Ae, ai=False, hint=None, size=None, taught=None):
    if marks is None and size not in ('small', 'mid', 'big'):
        raise ValueError(f"{paper} {q}: no marks stated; give size='small'|'mid'|'big'")
    U.append(dict(paper=paper, q=q, marks=marks, size=size, topic=topic, qp=qp, akp=list(akp), Q=Qe, A=Ae, ai=ai,
                  hint=hint, taught=sorted(set(taught or []))))


ANNOTS = []


def annotate(page, target, text, idea=None, title=None, tpl=None, idea_only=False):
    """Clarify a thin ORIGINAL slide, only where a missing step or reason would block an exam answer.
      page      original slide number
      target    (x0, top, x1, bottom) in points from the slide's top-left, or a text to find on the slide
      text      the note (one to three short lines), drawn like N(...) with an outline and arrow at the target
      idea      elements of the IDEA slide inserted after the slide when the note does not fit (no free space,
                or it would cover something); default: a slide holding `text`
      title     idea slide title (default: the first words of text);  tpl: template of the idea slide
      idea_only True skips the note and inserts the idea slide directly."""
    ANNOTS.append(dict(page=page, target=target, text=text, idea=idea, title=title, tpl=tpl, idea_only=idea_only))


# ---------------------------------------------------------------------------------------------------- OS helpers

def moves_table(start, seq, size=11, title=None, cum=False):
    """Disk head movements as a table: From, To, Moved (and Cumulative), with the total."""
    rows, total = [['From', 'To', 'Moved'] + (['Cumulative'] if cum else [])], 0
    for a, b, d in moves(start, seq):
        total += d
        rows.append([a, b, d] + ([total] if cum else []))
    rows.append(['', 'Total', total] + ([''] if cum else []))
    return Table(rows, size=size, boldrows=[len(rows) - 1], title=title, rowh=size * 1.45)


def raid_grid(cols, rows, failed, p=None):
    """Raid element for an EVENODD / diagonal-parity layout: strips coloured by diagonal."""
    p = p or len(cols)
    grid = [[f'{c}{i}' for c in cols] for i in range(1, rows + 1)]
    diag = [[None] * len(cols) for _ in range(rows)]
    for k in range(1, p + 1):
        for j in range(len(cols)):
            r = ((j - k + 1) % p) + 1
            if r <= rows:
                diag[r - 1][j] = k
    return Raid(cols, grid, failed, diag)


def dp_eqs(cols, rows, ndp, p=None):
    """Row-parity and diagonal-parity equations {name: [strips]}."""
    p = p or len(cols)
    eqs = {f'P{i}': [f'{c}{i}' for c in cols] for i in range(1, rows + 1)}
    for k in range(1, ndp + 1):
        eqs[f'DP{k}'] = [f'{c}{((j - k + 1) % p) + 1}' for j, c in enumerate(cols)
                         if ((j - k + 1) % p) + 1 <= rows] + [f'DP{k}']
    return eqs


def peel_lines(eqs, unknown):
    """Recovery steps as text lines: 'k. From EQ:  x = a ⊕ b ...'."""
    steps, _ = raid_dp_peel(eqs, unknown)
    return [f'{i}. From {name}:  {x} = ' + f' {X} '.join(others) for i, (name, x, others) in enumerate(steps, 1)]


def banker_rows(names, avail, alloc, need, order):
    """Banker's algorithm safety-check rows for a Table, following the given order."""
    rows = [['Step', 'Work (available) before', 'Need', 'Allocation', 'Work after']]
    work = list(avail)
    for i in order:
        after = [a + b for a, b in zip(work, alloc[i])]
        rows.append([names[i], ' '.join(map(str, work)), ' '.join(map(str, need[i])), ' '.join(map(str, alloc[i])),
                     ' '.join(map(str, after))])
        work = after
    return rows
