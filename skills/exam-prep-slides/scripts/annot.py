"""Clarifying notes drawn on top of an original slide.

place()         finds free space on the rendered slide for a note box (the look of N(...)) and a straight arrow to
                the target. Tries every position and several box widths; returns (None, reason) when the note is too
                long or would cover anything on the slide, and assemble.py inserts an IDEA slide after it instead.
draw_overlay()  draws the target outline, the arrow and the note onto a canvas the size of the slide.

Coordinates are PDF points from the slide's TOP-LEFT (pdfplumber convention).
"""
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from reportlab.lib.colors import HexColor

from fonts import styled
from render import Note

ACCENT = '#E08A1E'                 # outline and arrow; the box keeps Note's pale orange look
WIDTHS = [260, 230, 200, 170, 140]  # box widths tried, widest first (a wide box needs fewer lines)
MAX_LINES = 4                      # a longer note is not a "short note": use an idea slide
PAD = 5                            # clear space always kept around slide content
ROOMY = 16                         # extra clearance preferred (a tighter box is allowed but scores worse)
MARGIN = 14                        # clear space kept from the slide edge
TARGET_PAD = 3                     # the outline sits this far outside the target
MIN_ARROW, MAX_ARROW = 22, 260     # arrow length range: the head stays visible and the box stays close
STEP = 4                           # grid step of the position search
TAG = 46                           # the corner tag triangle at the top-right
TRIES = 4000                       # best-scoring positions whose arrow path is checked


class _Pen:
    """The little a Note needs from a slide: a canvas and a font."""

    def __init__(self, c=None, family='Sans'):
        self.c, self.family = c, family

    def font_for(self, bold=False, italic=False, family=None):
        return styled(family or self.family, bold, italic)


def _note_size(text, w):
    """(paragraph height, line count) of a note of outer width w. The drawn box is (w - 8) x (height + 4)."""
    p = Note(text)._para(_Pen())
    _, h = p.wrap(w - 16, 10000)
    return h, len(p.blPara.lines)


def _ink(page, extra):
    """Mask (255 = something drawn) of the rendered slide at 1 px per point, plus the corner tag and earlier notes."""
    img = page.to_image(resolution=72).original.convert('RGB')
    background = max(img.getcolors(maxcolors=img.width * img.height))[1]
    r, g, b = ImageChops.difference(img, Image.new('RGB', img.size, background)).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 40 else 0)
    d = ImageDraw.Draw(mask)
    w = mask.size[0]
    d.polygon([(w - TAG, 0), (w, 0), (w, TAG)], fill=255)
    for kind, geo in extra:
        if kind == 'rect':
            d.rectangle(geo, fill=255)
        else:
            d.line(geo, fill=255, width=3)
    return mask


def _integral(mask):
    """Summed-area table: _free() then tests any rectangle in constant time."""
    w, h = mask.size
    data = mask.tobytes()
    table = [[0] * (w + 1) for _ in range(h + 1)]
    for y in range(h):
        run, row, up = 0, table[y + 1], table[y]
        for x in range(w):
            run += 1 if data[y * w + x] else 0
            row[x + 1] = up[x + 1] + run
    return table


def _free(table, x0, y0, x1, y1):
    return table[y1][x1] - table[y0][x1] - table[y1][x0] + table[y0][x0] == 0


def locate(page, target):
    """(x0, top, x1, bottom) of the target: a box as given, or the first match of a text on the slide."""
    if isinstance(target, str):
        hits = page.search(target, regex=False, case=False)
        if not hits:
            raise ValueError(f'annotation target text {target!r} not found on slide {page.page_number}; '
                             'give a (x0, top, x1, bottom) box instead')
        return hits[0]['x0'], hits[0]['top'], hits[0]['x1'], hits[0]['bottom']
    return tuple(float(v) for v in target)


def _nearest(rect, p):
    return min(max(p[0], rect[0]), rect[2]), min(max(p[1], rect[1]), rect[3])


def _candidates(text, tp, pw, ph, near, roomy, sx, sy):
    """All free box positions with an arrow of allowed length, best (short arrow, wide box, roomy) first."""
    out = []
    for w in WIDTHS:
        h, lines = _note_size(text, w)
        if lines > MAX_LINES:
            continue
        bw, bh = w - 8, h + 4
        for top in range(MARGIN, int(ph - MARGIN - bh), STEP):
            for left in range(MARGIN, int(pw - MARGIN - bw), STEP):
                px = (int(left * sx), int(top * sy), int((left + bw) * sx) + 1, int((top + bh) * sy) + 1)
                if not _free(near, *px):
                    continue
                dx = max(tp[0] - (left + bw), left - tp[2], 0)
                dy = max(tp[1] - (top + bh), top - tp[3], 0)
                length = math.hypot(dx, dy)
                if not MIN_ARROW <= length <= MAX_ARROW:
                    continue
                score = length + 0.15 * (WIDTHS[0] - w) + 0.25 * min(dx, dy) + (0 if _free(roomy, *px) else 60)
                out.append((score, w, left, top, bw, bh))
    return sorted(out)


def _arrow_clear(pb, pt, tp, thin, size, sx, sy):
    """True if the arrow from the box (pb) to the target (pt) crosses nothing outside the target."""
    length = math.hypot(pt[0] - pb[0], pt[1] - pb[1])
    n = max(1, int(length / 1.5))
    for i in range(n + 1):
        x = pb[0] + (pt[0] - pb[0]) * i / n
        y = pb[1] + (pt[1] - pb[1]) * i / n
        if tp[0] - 4 <= x <= tp[2] + 4 and tp[1] - 4 <= y <= tp[3] + 4:
            continue
        if thin[min(int(x * sx), size[0] - 1), min(int(y * sy), size[1] - 1)]:
            return False
    return True


def place(pdf, page_no, target, text, extra=()):
    """Find a spot for the note. pdf: path or open pdfplumber PDF; target: box or text on the slide;
    extra: obstacles of earlier notes on the same slide. Returns (placement, None) or (None, reason)."""
    import pdfplumber
    own = isinstance(pdf, str)
    doc = pdfplumber.open(pdf) if own else pdf
    try:
        page = doc.pages[page_no - 1]
        pw, ph = float(page.width), float(page.height)
        x0, y0, x1, y1 = locate(page, target)
        tp = (x0 - TARGET_PAD, y0 - TARGET_PAD, x1 + TARGET_PAD, y1 + TARGET_PAD)
        if _note_size(text, WIDTHS[0])[1] > MAX_LINES:
            return None, f'the note is longer than {MAX_LINES} lines'
        ink = _ink(page, extra)
        sx, sy = ink.width / pw, ink.height / ph
        near = _integral(ink.filter(ImageFilter.MaxFilter(2 * PAD + 1)))
        roomy = _integral(ink.filter(ImageFilter.MaxFilter(2 * ROOMY + 1)))
        thin = ink.filter(ImageFilter.MaxFilter(3)).load()
        for _, w, left, top, bw, bh in _candidates(text, tp, pw, ph, near, roomy, sx, sy)[:TRIES]:
            box = (left, top, left + bw, top + bh)
            pt = _nearest(tp, ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            pb = _nearest(box, pt)
            if math.hypot(pt[0] - pb[0], pt[1] - pb[1]) < MIN_ARROW or not _arrow_clear(pb, pt, tp, thin, ink.size, sx, sy):
                continue
            obstacles = [('rect', (box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2)), ('rect', tp),
                         ('line', (pb[0], pb[1], pt[0], pt[1]))]
            return dict(page=page_no, pw=pw, ph=ph, x=left - 4, top=top, w=w, box=box, target=tp, arrow=(pb, pt),
                        text=text, obstacles=obstacles), None
        return None, 'no free space for the note and its arrow without covering slide content'
    finally:
        if own:
            doc.close()


def draw_overlay(c, pl):
    """Draw one placed note on canvas c (page size = the slide's size)."""
    ph, accent = pl['ph'], HexColor(ACCENT)
    c.saveState()
    x0, y0, x1, y1 = pl['target']
    c.setStrokeColor(accent)
    c.setLineWidth(1.6)
    c.roundRect(x0, ph - y1, x1 - x0, y1 - y0, 4, stroke=1, fill=0)
    (bx, by), (tx, ty) = pl['arrow']
    length = math.hypot(tx - bx, ty - by)
    ux, uy = (tx - bx) / length, (ty - by) / length
    hl, hw = 9, 4                                   # arrow head length and half width
    c.line(bx, ph - by, tx - ux * (hl - 1), ph - (ty - uy * (hl - 1)))
    c.setFillColor(accent)
    head = c.beginPath()
    head.moveTo(tx, ph - ty)
    head.lineTo(tx - ux * hl - uy * hw, ph - (ty - uy * hl + ux * hw))
    head.lineTo(tx - ux * hl + uy * hw, ph - (ty - uy * hl - ux * hw))
    head.close()
    c.drawPath(head, stroke=0, fill=1)
    Note(pl['text']).draw(_Pen(c), pl['x'], ph - pl['top'], pl['w'])
    c.restoreState()
