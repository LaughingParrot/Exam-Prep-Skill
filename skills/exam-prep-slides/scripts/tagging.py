"""Corner tag of every original slide (KEY / SKIM / SKIP, see tags.py), decided from the questions.

Each question unit says which slides teach it (add(..., taught=[pages])); a topic's slides=(a, b) count as taught
by every question of that topic (a topic with only anchor= counts its anchor slide). Then, for each slide:
  KEY   taught by at least one question worth more than SMALL marks, or carries an annotation (a question needs it)
  SKIM  taught only by small questions (<= SMALL marks), or an untaught content slide in a chapter that has questions,
        or a divider / summary slide
  SKIP  admin or agenda slides, and every slide of a chapter that no question touches
RANGES = [(first, last, 'K'|'S'|'X')] in config.py overrides the result for the pages it covers.
"""
from common import chapter_of

SMALL = 2        # questions worth this many marks or fewer only make a slide SKIM


def taught_pages(cfg):
    """{page: [question units that rely on it]} from taught= lists and topic slide ranges."""
    out = {}
    for u in cfg.U:
        pages = set(u.get('taught') or [])
        tp = cfg.TOPICS[u['topic']]
        r = tp['range'] or (tp['anchor'], tp['anchor'])
        pages |= set(range(r[0], r[1] + 1))
        for p in pages:
            out.setdefault(p, []).append(u)
    return out


def slide_tags(cfg, m, chapters):
    """{page: 'K'|'S'|'X'} for every original slide (needs marks.apply(U) to have run: uses u['m'])."""
    n = m['n'] if m else max(b for _, b, _ in cfg.RANGES)
    taught = taught_pages(cfg)
    annotated = {a['page'] for a in cfg.ANNOTS}
    asked = {chapter_of(p, chapters) for p in set(taught) | annotated}
    tags = {}
    for p in range(1, n + 1):
        kind = m['pages'][p - 1]['kind'] if m else 'content'
        us = taught.get(p, [])
        if p in annotated or any(u['m'] > SMALL for u in us):
            tags[p] = 'K'
        elif us:
            tags[p] = 'S'
        elif kind in ('admin', 'agenda') or chapter_of(p, chapters) not in asked:
            tags[p] = 'X'
        else:
            tags[p] = 'S'
    for a, b, t in cfg.RANGES or []:
        for p in range(a, b + 1):
            tags[p] = t
    return tags


def as_ranges(tags):
    """[(first, last, tag)] runs of equal tags, for the index sheet."""
    runs = []
    for p in sorted(tags):
        if runs and runs[-1][2] == tags[p] and runs[-1][1] == p - 1:
            runs[-1][1] = p
        else:
            runs.append([p, p, tags[p]])
    return [tuple(r) for r in runs]
