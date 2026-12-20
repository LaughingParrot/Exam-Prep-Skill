"""Marks used for the weightage, including questions whose source states no marks.

A question with stated marks keeps them. A question without marks carries a size set by the AI ('small' | 'mid' |
'big', judged from the size and depth of its solution) and gets the marks typical of that size:

  1. Every question with stated marks is sorted into small / mid / big by tertiles of the stated marks, across all
     attached sources (the lowest third is small, the highest third big).
  2. Each size's marks = the median of the stated marks in that group (e.g. small 2, mid 5, big 10).
  3. A size with no stated question borrows the nearest size's marks. If no source states any marks, defaults are used
     (small 2, mid 5, big 10) and the scale is labelled as a default.

apply(U) fills u['size'], u['est'] (marks estimated from size, None when marks are stated) and u['m'] (the combined
marks used in every share and ranking), and returns (table, info) for the 'Marks scale' sheet.
"""
from statistics import median

CATS = ('small', 'mid', 'big')
DEFAULT = {'small': 2, 'mid': 5, 'big': 10}


def _nearest_known(values, i):
    """Index of the size nearest to i that has a value (the smaller size on a tie)."""
    return min((k for k in range(len(values)) if values[k] is not None), key=lambda k: (abs(k - i), k))


def apply(U):
    stated = sorted(u['marks'] for u in U if u['marks'] is not None)
    n = len(stated)
    lo = stated[(n - 1) // 3] if n else None
    hi = stated[2 * (n - 1) // 3] if n else None

    def size_of(m):
        return 'small' if m <= lo else 'mid' if m <= hi else 'big'

    groups = {c: [m for m in stated if size_of(m) == c] for c in CATS} if n else {c: [] for c in CATS}
    values = [median(groups[c]) if groups[c] else None for c in CATS]
    basis = []
    for i, c in enumerate(CATS):
        if values[i] is not None:
            g = groups[c]
            basis.append(f'median of {len(g)} stated-marks question(s) ({min(g):g}-{max(g):g} marks)')
        elif n:
            basis.append(f'no stated question this size; same as {CATS[_nearest_known(values, i)]}')
        else:
            basis.append('default scale: no source states any marks')
    if n:
        values = [v if v is not None else values[_nearest_known(values, i)] for i, v in enumerate(values)]
    else:
        values = [DEFAULT[c] for c in CATS]
    for i in (1, 2):                                       # a bigger size never scores fewer marks
        values[i] = max(values[i], values[i - 1])
    table = dict(zip(CATS, values))

    for u in U:
        if u['marks'] is not None:
            u['size'], u['est'], u['m'] = size_of(u['marks']), None, u['marks']
        elif u.get('size') in CATS:
            u['est'] = u['m'] = table[u['size']]
        else:
            raise ValueError(f"{u['paper']} {u['q']}: no marks stated; give size='small'|'mid'|'big'")
    return table, list(zip(CATS, values, basis))
