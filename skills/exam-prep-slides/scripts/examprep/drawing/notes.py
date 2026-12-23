"""Notes drawn on an original slide: a short ▸ note (the look of elements.Note), an outline round the target and a
straight arrow.

place(doc, page_no, target_box, text, taken, size)  renders the slide, finds free space and returns the best placement,
                                                    or
                                               (None, reason) when the note is too long or every position would cover
                                               something. build.py then inserts an IDEA slide after the slide instead.
text_size(body)                                the note's text size on a slide whose body text is `body` points.
draw(c, placement)                             draws a placement on a canvas the size of the slide.
Coordinates are PDF points from the slide's top-left.
"""

import math

from PIL import ImageDraw, ImageFilter
from reportlab.lib.colors import HexColor

from examprep.core.images import ink_mask, page_image
from examprep.drawing.elements import Note, Surface
from examprep.drawing.slide import CORNER_TAG

ACCENT = '#E08A1E'  # outline and arrow; the box keeps Note's pale orange look
WIDTHS = [
    260,
    230,
    200,
    170,
    140,
]  # box widths tried, widest first (a wide box needs fewer lines), for text of BASE_SIZE
BASE_SIZE = 12.5  # Note's own text size; widths scale with the size actually used
NOTE_TEXT, MAX_SIZE = 0.65, 18  # a note's text is this share of the slide's body size, between BASE_SIZE and MAX_SIZE
MAX_LINES = 4  # a longer note is not a short note: use an idea slide
PAD, ROOMY, MARGIN = (
    5,
    16,
    14,
)  # clear space kept round slide content, extra clearance preferred, space from the slide edge
TARGET_PAD = 3  # the outline sits this far outside the target
MIN_ARROW, MAX_ARROW = 22, 260  # arrow length: the head stays visible and the box stays close
STEP = 4  # grid step of the position search
TRIES = 4000  # best-scoring positions whose arrow path is checked
INK = 40  # a pixel this far from the slide's background colour, in any channel, is content to keep clear


def text_size(body):
    """Size of a note's text on a slide whose body text is `body` points."""
    return min(max(body * NOTE_TEXT, BASE_SIZE), MAX_SIZE)


def _note_size(text, w, size):
    """(paragraph height, line count) of a note of outer width w."""
    p = Note(text, size)._para(Surface(None))
    _, h = p.wrap(w - 16, 10000)
    return h, len(p.blPara.lines)


def _ink(page, taken):
    """Mask (255 = something drawn) of the rendered slide at 1 px per point, plus the corner tag and earlier notes."""
    mask = ink_mask(page_image(page, 72), INK, colour=True)
    d = ImageDraw.Draw(mask)
    d.polygon([(mask.width - CORNER_TAG, 0), (mask.width, 0), (mask.width, CORNER_TAG)], fill=255)
    for kind, geo in taken:
        if kind == 'rect':
            d.rectangle(geo, fill=255)
        else:
            d.line(geo, fill=255, width=3)
    return mask


def _integral(mask):
    """Summed-area table, so that any rectangle is tested for ink in constant time."""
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
    """True when the box (x0, y0, x1, y1) of the summed table holds no ink."""
    return table[y1][x1] - table[y0][x1] - table[y1][x0] + table[y0][x0] == 0


def _clamp(p, rect):
    """The point of rect (x0, y0, x1, y1) nearest to p."""
    return min(max(p[0], rect[0]), rect[2]), min(max(p[1], rect[1]), rect[3])


def _widths(size):
    """The box widths to try for a note set at size points, in points."""
    return [round(w * size / BASE_SIZE) for w in WIDTHS]


def _candidates(text, size, tp, pw, ph, near, roomy, sx, sy):
    """Every free box position with an arrow of allowed length; best first (short arrow, wide box, roomy)."""
    out, widest = [], _widths(size)[0]
    for w in _widths(size):
        h, lines = _note_size(text, w, size)
        if lines > MAX_LINES:
            continue
        bw, bh = w - 8, h + 4
        for top in range(MARGIN, int(ph - MARGIN - bh), STEP):
            for left in range(MARGIN, int(pw - MARGIN - bw), STEP):
                px = (int(left * sx), int(top * sy), int((left + bw) * sx) + 1, int((top + bh) * sy) + 1)
                if not _free(near, *px):
                    continue
                dx, dy = max(tp[0] - (left + bw), left - tp[2], 0), max(tp[1] - (top + bh), top - tp[3], 0)
                length = math.hypot(dx, dy)
                if MIN_ARROW <= length <= MAX_ARROW:
                    out.append(
                        (
                            length + 0.15 * (widest - w) + 0.25 * min(dx, dy) + (0 if _free(roomy, *px) else 60),
                            w,
                            left,
                            top,
                            bw,
                            bh,
                        )
                    )
    return sorted(out)


def _arrow_clear(pb, pt, tp, thin, size, sx, sy):
    """True if the arrow from the box (pb) to the target (pt) crosses nothing outside the target."""
    n = max(1, int(math.hypot(pt[0] - pb[0], pt[1] - pb[1]) / 1.5))
    for i in range(n + 1):
        x, y = pb[0] + (pt[0] - pb[0]) * i / n, pb[1] + (pt[1] - pb[1]) * i / n
        if tp[0] - 4 <= x <= tp[2] + 4 and tp[1] - 4 <= y <= tp[3] + 4:
            continue
        if thin[min(int(x * sx), size[0] - 1), min(int(y * sy), size[1] - 1)]:
            return False
    return True


def place(doc, page_no, target, text, taken=(), size=BASE_SIZE):
    """Placement of a note on slide page_no of an open pdfplumber document. target = (x0, top, x1, bottom); taken =
    obstacles of earlier notes on the same slide. Returns (placement, None) or (None, reason)."""
    page = doc.pages[page_no - 1]
    pw, ph = float(page.width), float(page.height)
    tp = (target[0] - TARGET_PAD, target[1] - TARGET_PAD, target[2] + TARGET_PAD, target[3] + TARGET_PAD)
    if _note_size(text, _widths(size)[0], size)[1] > MAX_LINES:
        return None, f'the note is longer than {MAX_LINES} lines'
    ink = _ink(page, taken)
    sx, sy = ink.width / pw, ink.height / ph
    near = _integral(ink.filter(ImageFilter.MaxFilter(2 * PAD + 1)))
    roomy = _integral(ink.filter(ImageFilter.MaxFilter(2 * ROOMY + 1)))
    thin = ink.filter(ImageFilter.MaxFilter(3)).load()
    for _, w, left, top, bw, bh in _candidates(text, size, tp, pw, ph, near, roomy, sx, sy)[:TRIES]:
        box = (left, top, left + bw, top + bh)
        pt = _clamp(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), tp)
        pb = _clamp(pt, box)
        if math.hypot(pt[0] - pb[0], pt[1] - pb[1]) < MIN_ARROW or not _arrow_clear(pb, pt, tp, thin, ink.size, sx, sy):
            continue
        obstacles = [
            ('rect', (box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2)),
            ('rect', tp),
            ('line', (pb[0], pb[1], pt[0], pt[1])),
        ]
        return dict(
            ph=ph, x=left - 4, top=top, w=w, target=tp, arrow=(pb, pt), text=text, size=size, obstacles=obstacles
        ), None
    return None, 'no free space for the note and its arrow without covering slide content'


def draw(c, pl):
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
    hl, hw = 9, 4  # arrow head length and half width
    c.line(bx, ph - by, tx - ux * (hl - 1), ph - (ty - uy * (hl - 1)))
    c.setFillColor(accent)
    head = c.beginPath()
    head.moveTo(tx, ph - ty)
    head.lineTo(tx - ux * hl - uy * hw, ph - (ty - uy * hl + ux * hw))
    head.lineTo(tx - ux * hl + uy * hw, ph - (ty - uy * hl - ux * hw))
    head.close()
    c.drawPath(head, stroke=0, fill=1)
    Note(pl['text'], pl['size']).draw(Surface(c), pl['x'], ph - pl['top'], pl['w'])
    c.restoreState()
