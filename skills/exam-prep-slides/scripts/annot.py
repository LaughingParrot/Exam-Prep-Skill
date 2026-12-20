"""Clarifying annotations drawn on top of an original slide.

place()         finds free space on the rendered slide for a Note-style box (same look as N(...)) and a straight arrow
                to the target. Returns None, with a reason, when the box or arrow would cover anything on the slide;
                assemble.py then inserts an IDEA slide after that slide instead.
draw_overlay()  draws the target outline, the arrow and the note box onto a reportlab canvas the size of the slide.

All coordinates are PDF points with the origin at the TOP-LEFT of the slide (pdfplumber convention).
"""
import math
from types import SimpleNamespace
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from reportlab.lib.colors import HexColor
from render import Note

ACCENT = '#E08A1E'               # outline and arrow; the box itself keeps Note's pale orange look
WIDTHS = [260, 230, 200, 170, 140]   # box widths tried, widest first (a wide box wraps to fewer lines)
MAX_LINES = 4                    # longer than this is not a "short note": use an idea slide
PAD = 5                          # clear space always kept around existing slide content
ROOMY = 16                       # extra clearance that is preferred: a box with less is allowed but scores worse
MARGIN = 14                      # clear space kept from the slide edge
TARGET_PAD = 3                   # outline sits this far outside the target
MIN_ARROW, MAX_ARROW = 22, 260   # arrow length range, so the head is visible and the box stays close
STEP = 4                         # grid step when searching for a box position
TAG = 46                         # corner tag triangle at the top-right


def _note_size(text, w):
    """(paragraph height, line count) of a Note with outer width w. The drawn box is (w-8) x (height+4)."""
    n = Note(text); p = n.para(None, w - 16); _, h = p.wrap(w - 16, 1000)
    return h, len(p.blPara.lines)


def _ink(page, extra):
    """Mask (L image, 255 = something is there) of the rendered slide, at 1 px per point."""
    img = page.to_image(resolution=72).original.convert('RGB')
    bg = max(img.getcolors(maxcolors=img.width * img.height))[1]          # most common colour = background
    diff = ImageChops.difference(img, Image.new('RGB', img.size, bg))
    r, g, b = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 40 else 0)
    d = ImageDraw.Draw(mask); W, H = mask.size
    d.polygon([(W - TAG, 0), (W, 0), (W, TAG)], fill=255)                  # corner tag
    for kind, geo in extra:                                                # earlier annotations on this slide
        if kind == 'rect': d.rectangle(geo, fill=255)
        else: d.line(geo, fill=255, width=3)
    return mask


def _integral(mask):
    w, h = mask.size; data = mask.tobytes()
    S = [[0] * (w + 1) for _ in range(h + 1)]
    for y in range(h):
        run = 0; base = y * w; up = S[y]; cur = S[y + 1]
        for x in range(w):
            if data[base + x]: run += 1
            cur[x + 1] = up[x + 1] + run
    return S


def _free(S, x0, y0, x1, y1):
    return S[y1][x1] - S[y0][x1] - S[y1][x0] + S[y0][x0] == 0


def _locate(page, target):
    if isinstance(target, str):
        hits = page.search(target, regex=False, case=False)
        if not hits: raise ValueError(f'annotation target text {target!r} not found on slide; give a (x0, top, x1, bottom) box instead')
        h = hits[0]; return (h['x0'], h['top'], h['x1'], h['bottom'])
    return tuple(float(v) for v in target)


def _nearest(rect, p):
    return (min(max(p[0], rect[0]), rect[2]), min(max(p[1], rect[1]), rect[3]))


def place(pdf, page_no, target, text, extra=()):
    """Find a spot for the annotation. pdf: path or an open pdfplumber PDF; target: (x0, top, x1, bottom) or a string
    to find on the slide; extra: obstacles from earlier annotations on the same slide.
    Returns (placement, None) or (None, reason)."""
    import pdfplumber
    own = isinstance(pdf, str); doc = pdfplumber.open(pdf) if own else pdf
    try:
        page = doc.pages[page_no - 1]; pw, ph = float(page.width), float(page.height)
        tx0, ty0, tx1, ty1 = _locate(page, target)
        tp = (tx0 - TARGET_PAD, ty0 - TARGET_PAD, tx1 + TARGET_PAD, ty1 + TARGET_PAD)
        if _note_size(text, WIDTHS[0])[1] > MAX_LINES:
            return None, f'the note is longer than {MAX_LINES} lines'
        ink = _ink(page, extra); sx = ink.width / pw; sy = ink.height / ph
        S = _integral(ink.filter(ImageFilter.MaxFilter(2 * PAD + 1))); S2 = _integral(ink.filter(ImageFilter.MaxFilter(2 * ROOMY + 1)))
        thin = ink.filter(ImageFilter.MaxFilter(3)).load()
        cands = []
        for w in WIDTHS:
            h, lines = _note_size(text, w)
            if lines > MAX_LINES: continue
            bw, bh = w - 8, h + 4
            for top in range(MARGIN, int(ph - MARGIN - bh), STEP):
                for left in range(MARGIN, int(pw - MARGIN - bw), STEP):
                    if not _free(S, int(left * sx), int(top * sy), int((left + bw) * sx) + 1, int((top + bh) * sy) + 1): continue
                    dx = max(tp[0] - (left + bw), left - tp[2], 0); dy = max(tp[1] - (top + bh), top - tp[3], 0)
                    L = math.hypot(dx, dy)
                    if not MIN_ARROW <= L <= MAX_ARROW: continue
                    roomy = _free(S2, int(left * sx), int(top * sy), int((left + bw) * sx) + 1, int((top + bh) * sy) + 1)
                    cands.append((L + 0.15 * (WIDTHS[0] - w) + 0.25 * min(dx, dy) + (0 if roomy else 60), w, left, top, bw, bh, h))
        cands.sort()
        for _, w, left, top, bw, bh, h in cands[:4000]:
            box = (left, top, left + bw, top + bh)
            pt = _nearest(tp, ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            pb = _nearest(box, pt); L = math.hypot(pt[0] - pb[0], pt[1] - pb[1])
            if L < MIN_ARROW: continue
            ok = True; n = int(L / 1.5)
            for i in range(n + 1):
                x = pb[0] + (pt[0] - pb[0]) * i / n; y = pb[1] + (pt[1] - pb[1]) * i / n
                if tp[0] - 4 <= x <= tp[2] + 4 and tp[1] - 4 <= y <= tp[3] + 4: continue   # arrow may enter the target
                if thin[min(int(x * sx), ink.width - 1), min(int(y * sy), ink.height - 1)]: ok = False; break
            if not ok: continue
            pl = dict(page=page_no, pw=pw, ph=ph, x=left - 4, top=top, w=w, box=box, target=tp, arrow=(pb, pt), text=text)
            pl['obstacles'] = [('rect', (box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2)), ('rect', tp), ('line', (pb[0], pb[1], pt[0], pt[1]))]
            return pl, None
        return None, 'no free space on the slide for the note and its arrow without covering slide content'
    finally:
        if own: doc.close()


def draw_overlay(c, pl):
    """Draw the annotation on canvas c, whose page size is the slide's size."""
    ph = pl['ph']; acc = HexColor(ACCENT)
    c.saveState()
    x0, y0, x1, y1 = pl['target']
    c.setStrokeColor(acc); c.setLineWidth(1.6); c.roundRect(x0, ph - y1, x1 - x0, y1 - y0, 4, stroke=1, fill=0)
    (bx, by), (tx, ty) = pl['arrow']; L = math.hypot(tx - bx, ty - by); ux, uy = (tx - bx) / L, (ty - by) / L
    hl, hw = 9, 4                                                          # arrow head length and half-width
    c.line(bx, ph - by, tx - ux * (hl - 1), ph - (ty - uy * (hl - 1)))
    c.setFillColor(acc)
    p = c.beginPath(); p.moveTo(tx, ph - ty)
    p.lineTo(tx - ux * hl - uy * hw, ph - (ty - uy * hl + ux * hw)); p.lineTo(tx - ux * hl + uy * hw, ph - (ty - uy * hl - ux * hw)); p.close()
    c.drawPath(p, stroke=0, fill=1)
    Note(pl['text']).draw(SimpleNamespace(c=c), pl['x'], ph - pl['top'], pl['w'])
    c.restoreState()
