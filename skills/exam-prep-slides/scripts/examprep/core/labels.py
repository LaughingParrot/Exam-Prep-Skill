"""Page numbers and labels as text: parsing ranges, shortening lists, finding a page's chapter, sorting labels."""

import re


def page_range(spec):
    """(first, last) from (a, b), [a, b], 'pp. 12-18', 'p.12' or None."""
    if spec is None:
        return None
    if isinstance(spec, (tuple, list)):
        return int(spec[0]), int(spec[-1])
    nums = [int(n) for n in re.findall(r'\d+', str(spec))]
    return (nums[0], nums[-1]) if nums else None


def range_text(r):
    """'pp. a-b' or 'p. a'."""
    if not r:
        return ''
    return f'p. {r[0]}' if r[0] == r[1] else f'pp. {r[0]}-{r[1]}'


def pages_text(ps):
    """'p.3', 'p.3–5' or 'p.3, 7'."""
    if not ps:
        return ''
    ps = sorted(ps)
    if len(ps) > 1 and ps[-1] - ps[0] == len(ps) - 1:
        return f'p.{ps[0]}–{ps[-1]}'
    return 'p.' + ', '.join(map(str, ps))


def chapter_of(page, chapters):
    """Title of the chapter in [(title, first page)] that holds the page; None before the first chapter."""
    found = None
    for title, start in chapters:
        if start <= page:
            found = title
    return found


def one_line(text):
    """text without control characters: a bookmark's title may hold a line break or a vertical tab."""
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', text).strip()


def natural(label):
    """Sort key that orders 'Q2' before 'Q10' and '4(a)' before '4(b)'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(label))]
