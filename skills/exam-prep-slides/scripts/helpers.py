"""Helpers for writing question units. Import with:  from helpers import *
add(paper, q, marks, topic, qp, akp, Q_elements, A_elements, ai=False|'part'|True, hint=None)
  marks = None when the source states no marks: then give size='small'|'mid'|'big' (judge it from the size and depth of
          the solution). marks.py turns the size into marks, calibrated on the stated marks of the other questions.
  qp  = page of the question paper;  akp = list of answer-key pages ([] if the key has no answer)
  ai  = False: official key transcribed;  'part': key + AI-completed lines (mark them with <super>*</super>);  True: solved by AI
  After add(), U[-1]['A2'] = [...] adds a second solution slide group."""
from render import Text, Note, Gap, Code, Table, Frames, DiskChart, Raid, Addr, SegDiag, Buddy, Graph, Row
from solve_lib import replace, moves, buddy, raid_dp_peel

def T(s, size=16, **k): return Text(s, size=size, **k)
def Q(s, size=18, **k): return Text(s, size=size, **k)
def B(s, size=16, lvl=0, **k): return Text(s, size=size, bullet=True, lvl=lvl, **k)
def Hd(s, size=16): return Text(s, size=size, bold=True, after=3)
def N(s): return Note(s)
def AI(s, size=16): return Text(s + '<super>*</super>', size=size)
X = '⊕'

ANNOTS = []
def annotate(page, target, text, idea=None, title=None, tpl=None, idea_only=False):
    """Clarify a thin ORIGINAL slide (only where a missing step/reason would block an exam answer).
      page     original slide number
      target   (x0, top, x1, bottom) in points from the slide's top-left, or a string to find on the slide
      text     the note (one to three short lines), drawn in the N(...) look with an outline + arrow at the target
      idea     list of elements for the IDEA slide inserted after the slide when the note does not fit
               (no free space, or it would cover something); defaults to a slide holding `text`
      title    idea slide title (default: first words of text);  tpl: template for the idea slide
      idea_only=True skips the note and inserts the idea slide directly."""
    ANNOTS.append(dict(page=page, target=target, text=text, idea=idea, title=title, tpl=tpl, idea_only=idea_only))

U = []
def add(paper, q, marks, topic, qp, akp, Qe, Ae, ai=False, hint=None, size=None):
    if marks is None and size not in ('small', 'mid', 'big'):
        raise ValueError(f"{paper} {q}: no marks stated; give size='small'|'mid'|'big'")
    U.append(dict(paper=paper, q=q, marks=marks, size=size, topic=topic, qp=qp, akp=akp, Q=Qe, A=Ae, ai=ai, hint=hint))

def moves_table(start, seq, size=11, title=None, cum=False):
    rows = [['From', 'To', 'Moved'] + (['Cumulative'] if cum else [])]; c = 0
    for a, b, d in moves(start, seq):
        c += d; rows.append([a, b, d] + ([c] if cum else []))
    rows.append(['', 'Total', sum(d for _, _, d in moves(start, seq))] + ([''] if cum else []))
    return Table(rows, size=size, boldrows=[len(rows) - 1], title=title, rowh=size * 1.45)

def raid_grid(cols, rows, failed, p=None):
    p = p or len(cols)
    grid = [[f'{c}{i}' for c in cols] for i in range(1, rows + 1)]
    diag = [[None] * len(cols) for _ in range(rows)]
    for k in range(1, p + 1):
        for j, c in enumerate(cols):
            r = ((j - k + 1) % p) + 1
            if r <= rows: diag[r - 1][j] = k
    return Raid(cols, grid, failed, diag)

def dp_eqs(cols, rows, ndp, p=None):
    p = p or len(cols); E = {}
    for i in range(1, rows + 1): E[f'P{i}'] = [f'{c}{i}' for c in cols]
    for k in range(1, ndp + 1):
        E[f'DP{k}'] = [f'{c}{((j - k + 1) % p) + 1}' for j, c in enumerate(cols) if ((j - k + 1) % p) + 1 <= rows] + [f'DP{k}']
    return E

def peel_lines(E, unknown, rowpar='P'):
    st, left = raid_dp_peel(E, unknown); out = []
    for i, (nm, x, others) in enumerate(st, 1):
        out.append(f'{i}. From {nm}:  {x} = ' + f' {X} '.join(others))
    return out

def banker_rows(names, avail, alloc, need, order):
    rows = [['Step', 'Work (available) before', 'Need', 'Allocation', 'Work after']]
    w = list(avail)
    for i in order:
        after = [a + b for a, b in zip(w, alloc[i])]
        rows.append([names[i], ' '.join(map(str, w)), ' '.join(map(str, need[i])), ' '.join(map(str, alloc[i])), ' '.join(map(str, after))])
        w = after
    return rows

