"""Where the chapters of a deck start: a check of its bookmarks, and a proposal when the bookmarks are wrong.

check_bookmarks()  the person says the top-level bookmarks are the chapters: do they point at existing slides, in order?
audit()            the person says they are not: propose chapters from what the slides show (signals()).
Both only report. The person agrees the chapters, and config.py records them (CHAPTERS).
"""

import re
from collections import Counter

from examprep.reading.text import words

CUE = re.compile(
    r'^\s*(?:(?:module|chapter|unit|lecture|lec|part|week|session|topic|chapitre|partie|s[ée]ance|kapitel|teil|woche'
    r'|cap[íi]tulo|tema|unidad|semana)\s*[-:#.]?\s*(?:[0-9]+|[ivxlc]+\b|[a-h]\b)|第\s*[0-9一二三四五六七八九十百]+\s*[章节節讲講回課课])',
    re.I,
)
NEAR, PERSIST = (
    3,
    3,
)  # a bookmark this close to a boundary sits on it; a header or title style must last this long to count
STRONG = ('cue', 'header', 'divider')


def check_bookmarks(smap):
    """When the user says the bookmarks are the chapters: each top-level bookmark points at an existing slide, in
    order."""
    problems, last = [], 0
    for title, p in smap.outline:
        if not 1 <= p <= smap.n:
            problems.append(f'"{title}" points to page {p}; the deck has {smap.n} slides')
        elif p < last:
            problems.append(f'"{title}" (p.{p}) comes before the previous bookmark (p.{last})')
        last = max(last, p)
    return problems


def _similar(a, b):
    """Share of the words of title a that are in title b."""
    wanted = set(words(a))
    return len(wanted & set(words(b))) / len(wanted) if wanted else 0.0


def _changes(values, n):
    """Pages where the value differs from the page before and then stays for PERSIST pages."""
    return {
        p
        for p in range(2, n + 1)
        if values.get(p)
        and values[p] != values.get(p - 1)
        and all(values.get(q) == values[p] for q in range(p, min(n, p + PERSIST - 1) + 1))
    }


def signals(smap):
    """{page: {signal: True}}: strong = cue (a 'Module 3' style title), divider, header (a running header changes);
    medium = renumber (the printed slide number restarts), style (the title style changes)."""
    sig, headers, styles, last_no = {p: {} for p in range(1, smap.n + 1)}, {}, {}, None
    for p in range(1, smap.n + 1):
        rec = smap.page(p)
        if CUE.match(smap.title(p)):
            sig[p]['cue'] = True
        if rec['kind'] == 'divider' and p > 1:
            sig[p]['divider'] = True
        headers[p] = re.sub(r'\d+', '#', rec['header']).strip() or None
        if rec['title'] and rec['title']['size']:
            styles[p] = (rec['title']['font'], round(rec['title']['size']), rec['title']['color'])
        if rec['slide_no'] is not None:
            if last_no is not None and rec['slide_no'] <= 2 < last_no:
                sig[p]['renumber'] = True
            last_no = rec['slide_no']
    for p in _changes(headers, smap.n):
        sig[p]['header'] = True
    for p in _changes(styles, smap.n):
        sig[p]['style'] = True
    return {p: s for p, s in sig.items() if s}


def audit(smap):
    """Proposed chapters when the user says the bookmarks are wrong and no handout lists the chapters. Trusts the
    bookmarks unless the slides clearly disagree. Returns dict(unit, rows=[dict(status, page, title, reason)],
    chapters=[(title, page)]), status one of keep, move (the title is on a nearby slide that starts a chapter), sub
    (bookmarks finer than chapters), add (a chapter start with no bookmark), broken (no such page), none (no bookmarks
    and no signal)."""
    n, bookmarks, sig = smap.n, list(smap.outline), signals(smap)
    counts = Counter(k for s in sig.values() for k in s if k in STRONG)
    on_marks = Counter(
        k for _, b in bookmarks for p in range(b - NEAR, b + NEAR + 1) for k in sig.get(p, {}) if k in STRONG
    )
    kinds = [k for k, c in counts.most_common() if c >= 2]
    unit = on_marks.most_common(1)[0][0] if on_marks else (kinds[0] if kinds else None)
    bounds = sorted(p for p, s in sig.items() if unit in s) if unit else []
    finer = False
    if unit and len(bounds) >= 2 and bookmarks:
        stretches = Counter(sum(1 for b in bounds if b <= p) for _, p in bookmarks)
        finer = (
            sum(1 for _, p in bookmarks if any(p in (q, q + 1) for q in bounds)) < len(bookmarks) / 2
            and max(stretches.values()) >= 2
        )
    rows = []
    for title, p in bookmarks:
        if not 1 <= p <= n:
            rows.append(dict(status='broken', page=None, title=title, reason=f'points to page {p}, the deck has {n}'))
        elif finer:
            rows.append(
                dict(
                    status='sub',
                    page=p,
                    title=title,
                    reason=f'finer than the chapters marked by "{unit}" slides: kept as a sub-bookmark',
                )
            )
        else:
            here = _similar(title, smap.title(p))
            best = max(
                ((_similar(title, smap.title(q)), q) for q in range(max(1, p - NEAR), min(n, p + NEAR) + 1) if q != p),
                default=(0, p),
            )
            if unit and here < 0.5 and best[0] >= 0.6 and best[1] in bounds and p not in bounds:
                rows.append(
                    dict(
                        status='move',
                        page=best[1],
                        title=title,
                        reason=f'title found on p.{best[1]}, which starts a chapter ({unit}); bookmark was p.{p}',
                    )
                )
            else:
                rows.append(dict(status='keep', page=p, title=title, reason=''))
    shifts = Counter(r['page'] - p for r, (_, p) in zip(rows, bookmarks) if r['status'] == 'move')
    if shifts and shifts.most_common(1)[0][1] >= max(2, len(bookmarks) // 2):
        for r in rows:
            if r['status'] == 'move':
                r['reason'] += f' (most bookmarks are off by {shifts.most_common(1)[0][0]:+d} pages)'
    used = [r['page'] for r in rows if r['status'] in ('keep', 'move')]
    for b in bounds:
        if not any(abs(b - q) <= NEAR for q in used):
            rows.append(
                dict(
                    status='add',
                    page=b,
                    title=smap.title(b) or f'Chapter at p.{b}',
                    reason=f'starts with a "{unit}" signal and has no bookmark',
                )
            )
            used.append(b)
    if not bookmarks and not bounds:
        rows.append(
            dict(
                status='none',
                page=None,
                title='',
                reason='no bookmarks and no clear chapter signal: ask the user where the chapters start',
            )
        )
    rows.sort(key=lambda r: (r['page'] is None, r['page'] or 0))
    return dict(
        unit=unit, rows=rows, chapters=[(r['title'], r['page']) for r in rows if r['status'] in ('keep', 'move', 'add')]
    )
