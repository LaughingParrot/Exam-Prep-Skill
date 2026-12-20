"""Marks used for the weightage, including questions whose source states no marks.

A question with stated marks keeps them. A question without marks carries a size set by the AI ('small' | 'mid' |
'big', judged from the size and depth of its solution) and gets the marks typical of that size:

  1. Every question with stated marks is sorted into small / mid / big by tertiles of the stated marks, across all
     attached sources (the lowest third is small, the highest third big).
  2. Each size's marks = the median of the stated marks in that group (e.g. small 2, mid 5, big 10).
  3. A size with no stated question borrows the nearest size's marks. If no source states any marks, defaults are used
     (small 2, mid 5, big 10) and the scale is labelled as a default.

apply(U) fills u['size'], u['est'] (marks estimated from size, None when marks are stated) and u['m'] (the combined
marks used in every share and ranking), and returns (table, info) for the 'Marks scale' sheet."""
from statistics import median

CATS = ('small', 'mid', 'big')
DEFAULT = {'small': 2, 'mid': 5, 'big': 10}


def apply(U):
    stated = sorted(u['marks'] for u in U if u['marks'] is not None); n = len(stated)
    lo = stated[int((n - 1) / 3)] if n else None; hi = stated[int(2 * (n - 1) / 3)] if n else None
    def cat(m): return 'small' if m <= lo else 'mid' if m <= hi else 'big'
    groups = {c: [] for c in CATS}
    for m in stated: groups[cat(m)].append(m)
    vals = [median(groups[c]) if groups[c] else None for c in CATS]; basis = []
    for i, c in enumerate(CATS):
        if vals[i] is not None: basis.append(f'median of {len(groups[c])} stated-marks question(s) ({min(groups[c]):g}-{max(groups[c]):g} marks)')
        elif n:
            j = min((k for k in range(3) if vals[k] is not None), key=lambda k: (abs(k - i), k)); basis.append(f'no stated question this size; same as {CATS[j]}')
        else: basis.append('default scale: no source states any marks')
    if not n: vals = [DEFAULT[c] for c in CATS]
    else:
        have = [k for k in range(3) if vals[k] is not None]
        for i in range(3):
            if vals[i] is None: vals[i] = vals[min(have, key=lambda k: (abs(k - i), k))]
    for i in (1, 2): vals[i] = max(vals[i], vals[i - 1])                      # bigger sizes never score fewer marks
    table = dict(zip(CATS, vals))
    for u in U:
        if u['marks'] is not None: u['size'] = cat(u['marks']); u['est'] = None; u['m'] = u['marks']
        else:
            if u.get('size') not in CATS: raise ValueError(f"{u['paper']} {u['q']}: no marks stated; give size='small'|'mid'|'big'")
            u['est'] = table[u['size']]; u['m'] = u['est']
    return table, list(zip(CATS, vals, basis))
