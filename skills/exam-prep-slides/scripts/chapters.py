"""Chapters: the flat, top-level list [(title, first page)] that groups the slides (bookmark tree and index sheets).

chapter_list(cfg)  the chapters the build uses: cfg.CHAPTERS if set, else the deck's top-level bookmarks.
audit(m)           checks the bookmarks against the slide map and proposes a chapter list. Run it only when the
                   user says the bookmarks are wrong or missing and no handout gives the chapters (SKILL.md).

How the audit decides (it trusts the existing bookmarks unless the slides clearly say otherwise):
  1. Boundary signals per slide
       strong  a chapter cue in the title ("Module 3", "Chapter 2", "Unit IV", "Lecture 5", "Part B", "Week 2")
               a divider slide (big title, almost no body)
               a running header that changes and then stays for at least 3 slides
       medium  the visible slide number restarts;  the title style (font, size, colour) changes and stays
       (weak signals such as an agenda slide or a change of vocabulary are never used alone)
  2. The chapter unit: the kind of strong signal the bookmarks already sit on, or, with no bookmarks, the most
     frequent kind of strong signal (it must occur at least twice). One unit for the whole deck.
  3. Each bookmark is kept unless
       - its page does not exist                                      -> broken
       - its title is on a slide 1-3 pages away that carries the unit's signal, and its own page does not
                                                                      -> move
       - most bookmarks are not on a boundary (or the slide after it) and two or more fall between the same two
         boundaries: the bookmarks are finer than chapters (e.g. the topics of one module)
                                                                      -> sub, all of them (kept under their chapter)
  4. A unit boundary with no bookmark within 3 pages                  -> add  (title = the slide title)
  Rows other than keep are shown to the user once; the accepted list is saved in config.py as CHAPTERS.
"""
import re
from collections import Counter

from pypdf import PdfReader

from slide_map import page as map_page, title_text

CUE = re.compile(r'^\s*(module|chapter|unit|lecture|lec|part|week|session|topic)\s*[-:#.]?\s*([0-9]+|[ivxlc]+\b|[a-h]\b)',
                 re.I)
NEAR = 3            # pages: a bookmark this close to a boundary counts as sitting on it
PERSIST = 3         # pages a running header or title style must last to count as a change


# ---------------------------------------------------------------------------------------------------- for the build

def top_bookmarks(pdf_path):
    """[(title, page)] of the deck's top-level bookmarks."""
    r = PdfReader(pdf_path)
    return [(b.title, r.get_destination_page_number(b) + 1) for b in r.outline if not isinstance(b, list)]


def chapter_list(cfg):
    """Chapters for the build: cfg.CHAPTERS (checked list) else the top-level bookmarks, sorted by page."""
    chapters = cfg.CHAPTERS or top_bookmarks(cfg.SLIDES)
    if not chapters:
        raise SystemExit('The deck has no bookmarks and config.py sets no CHAPTERS: run inspect_slides.py --chapters '
                         'and save the agreed list as CHAPTERS = [(title, first_page), ...].')
    return sorted(((t, int(p)) for t, p in chapters), key=lambda x: x[1])


# ---------------------------------------------------------------------------------------------------- signals

def _words(s):
    return set(re.findall(r'[a-z0-9]{3,}', s.lower()))


def _similar(a, b):
    """Share of the bookmark title's words found in the slide title (0..1)."""
    wa = _words(a)
    return len(wa & _words(b)) / len(wa) if wa else 0.0


def _persistent_changes(values, n):
    """Pages where values[p] differs from values[p-1] and stays the same for PERSIST pages."""
    out = set()
    for p in range(2, n + 1):
        v = values.get(p)
        if v and v != values.get(p - 1) and all(values.get(q) == v for q in range(p, min(n, p + PERSIST - 1) + 1)):
            out.add(p)
    return out


def signals(m):
    """{page: {'cue'|'divider'|'header'|'renumber'|'style': True}} for every slide with a boundary signal."""
    n = m['n']
    sig = {p: {} for p in range(1, n + 1)}
    headers, styles = {}, {}
    last_no = None
    for p in range(1, n + 1):
        rec = map_page(m, p)
        title = title_text(m, p)
        if CUE.match(title):
            sig[p]['cue'] = True
        if rec['kind'] == 'divider' and p > 1:
            sig[p]['divider'] = True
        headers[p] = re.sub(r'\d+', '#', rec['header']).strip() or None
        if rec['title'] and rec['title']['size']:
            t = rec['title']
            styles[p] = (t['font'], round(t['size']), t['color'])
        if rec['slide_no'] is not None:
            if last_no is not None and rec['slide_no'] <= 2 < last_no:
                sig[p]['renumber'] = True
            last_no = rec['slide_no']
    for p in _persistent_changes(headers, n):
        sig[p]['header'] = True
    for p in _persistent_changes(styles, n):
        sig[p]['style'] = True
    return {p: s for p, s in sig.items() if s}


STRONG = ('cue', 'header', 'divider')


def _unit(sig, bookmarks):
    """The strong signal kind that marks chapters in this deck, or None."""
    counts = Counter(k for s in sig.values() for k in s if k in STRONG)
    if bookmarks:
        on = Counter(k for _, b in bookmarks for p in range(b - NEAR, b + NEAR + 1) for k in sig.get(p, {})
                     if k in STRONG)
        if on:
            return on.most_common(1)[0][0]
    kinds = [k for k, c in counts.most_common() if c >= 2]
    return kinds[0] if kinds else None


# ---------------------------------------------------------------------------------------------------- the audit

def audit(m):
    """Proposed chapters as rows dict(status, page, title, reason); status is keep, move, add, sub or broken.
    The chapter list is [(title, page)] of the rows whose status is keep, move or add."""
    n = m['n']
    bookmarks = [(t, p) for t, p in m['outline']]
    sig = signals(m)
    unit = _unit(sig, bookmarks)
    bounds = sorted(p for p, s in sig.items() if unit in s) if unit else []
    near = lambda p, pages: any(abs(p - q) <= NEAR for q in pages)
    on = lambda p, pages: any(p in (q, q + 1) for q in pages)       # on the boundary or the slide after it
    rows = []

    # bookmarks finer than the unit: several bookmarks inside one stretch between two boundaries
    finer = False
    if unit and len(bounds) >= 2 and bookmarks:
        stretches = Counter(sum(1 for b in bounds if b <= p) for _, p in bookmarks)
        on_bounds = sum(1 for _, p in bookmarks if on(p, bounds))
        finer = on_bounds < len(bookmarks) / 2 and max(stretches.values()) >= 2

    for title, p in bookmarks:
        if not 1 <= p <= n:
            rows.append(dict(status='broken', page=None, title=title, reason=f'points to page {p}, the deck has {n}'))
            continue
        if finer:
            rows.append(dict(status='sub', page=p, title=title,
                             reason=f'finer than the chapters marked by "{unit}" slides: kept as a sub-bookmark'))
            continue
        here = _similar(title, title_text(m, p))
        best = max(((_similar(title, title_text(m, q)), q) for q in range(max(1, p - NEAR), min(n, p + NEAR) + 1)
                    if q != p), default=(0, p))
        if unit and here < 0.5 and best[0] >= 0.6 and best[1] in bounds and p not in bounds:
            rows.append(dict(status='move', page=best[1], title=title,
                             reason=f'title found on p.{best[1]}, which starts a chapter ({unit}); bookmark was p.{p}'))
        else:
            rows.append(dict(status='keep', page=p, title=title, reason=''))

    # systematic offset: most moves by the same distance -> say so once
    shifts = Counter(r['page'] - p for r, (_, p) in zip(rows, bookmarks) if r['status'] == 'move')
    if shifts and shifts.most_common(1)[0][1] >= max(2, len(bookmarks) // 2):
        d = shifts.most_common(1)[0][0]
        for r in rows:
            if r['status'] == 'move':
                r['reason'] += f' (most bookmarks are off by {d:+d} pages)'

    used = [r['page'] for r in rows if r['status'] in ('keep', 'move')]
    for b in bounds:
        if not near(b, used):
            rows.append(dict(status='add', page=b, title=title_text(m, b) or f'Chapter at p.{b}',
                             reason=f'starts with a "{unit}" signal and has no bookmark'))
            used.append(b)
    if not bookmarks and not bounds:
        rows.append(dict(status='none', page=None, title='', reason='no bookmarks and no clear chapter signal: '
                         'ask the user for the chapter starts'))
    rows.sort(key=lambda r: (r['page'] is None, r['page'] or 0))
    return dict(unit=unit, rows=rows, chapters=[(r['title'], r['page']) for r in rows
                                                if r['status'] in ('keep', 'move', 'add')])


def check_pages(m):
    """Light check when the user says the bookmarks are right: each top-level bookmark points at an existing page,
    in page order. Returns a list of problems (empty if none)."""
    problems, last = [], 0
    for title, p in m['outline']:
        if not 1 <= p <= m['n']:
            problems.append(f'"{title}" points to page {p}; the deck has {m["n"]} pages')
        elif p < last:
            problems.append(f'"{title}" (p.{p}) comes before the previous bookmark (p.{last})')
        last = max(last, p)
    return problems
