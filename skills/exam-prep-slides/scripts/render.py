"""Inserted slides (solve pages, idea slides, the legend) drawn in the look of the original slide they follow.

1. Templates   A template is a dict describing a look; positions are PDF points from the slide's top-left.
                 page (w, h) | background '#RRGGBB' or None, background_image path or None | rects [(x, top, w, h, '#RRGGBB')] bands
                 images [(png, x, top, w, h)] logos | tfont tbold titalic tsize tcolor talign ttop tx  title (ttop = top of its text)
                 font size body  body text | bullet bcolor bullet2 b2color  bullets of level 0 and 1 | content_top margin_l margin_r
                 accent  colour of element titles | table dict(font, size, color, header_fill, grid)
               from_map() measures one from the slide map, register_template() adds one by hand, sized() fits one to a page size.
2. Slide       one inserted page: frame (background, bands, title, source footer lines, footnote), then content in LOGICAL points
               (the page is scaled to a height of 540, so sizes mean the same on 4:3, 16:9 or larger exports).
3. Elements    Text Note Gap Break Code Table Columns Diagram (subclasses of El). Each has height(s, w) and draw(s, x, y, w) -> height
               used; Code, Table and Columns also split(s, w, room) -> (part, rest) to continue on the next slide; walk(elements)
               reaches the elements inside Columns too. Slide is a Surface: a note on an original slide draws on a bare Surface.
4. flow()      lays a list of elements over as many slides as needed.
"""
import copy
import math
import os
import re
from collections import Counter

from PIL import Image, ImageChops
from reportlab.lib.colors import Color, HexColor, black
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph

import typeset as ts
from base import UserError, render_page

LOGICAL_H = 540
CORNER_TAG = 46                    # side of the KEY / SKIM / SKIP / SOLVE / IDEA triangle in a slide's top-right corner, points
NOTE_INK, NOTE_FILL, NOTE_EDGE = '#B45F06', '#FFF6EA', '#F0C28A'
FOOTER_INK, FOOTER_SIZE = '#6B6B6B', 7.5
MIN_BODY, MAX_BODY = 14, 20        # body size of inserted slides: readable, and dense enough for solutions


def col(c):
    """Colour from '#RRGGBB', a ReportLab colour, or None (black)."""
    if c is None:
        return black
    return c if isinstance(c, Color) else HexColor(c)


def hexstr(c):
    if c is None:
        return '#000000'
    if isinstance(c, str):
        return c
    return '#%02X%02X%02X' % tuple(round(v * 255) for v in (c.red, c.green, c.blue))


def _luminance(c):
    c = col(c)
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.red, c.green, c.blue)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def readable(ink, ground, ratio=3):
    """ink, or black or white if ink is hard to read on ground (contrast under ratio:1; small print needs 4.5)."""
    a, b = sorted((_luminance(ink), _luminance(ground)))
    if (b + 0.05) / (a + 0.05) >= ratio:
        return ink
    return '#000000' if _luminance(ground) > 0.18 else '#FFFFFF'


class P(Paragraph):
    """A wrapped paragraph: ReportLab mini-markup (<b> <i> <super> <sub>, &lt;) and $...$ equations. It is laid out for the width
    it is wrapped in: an equation wider than that is scaled down to fit, the lines move apart so that the highest equation clears the
    line above it (its descenders, or the deepest equation) by LINE_GAP, and the first line gets room above it for an equation
    that rises higher than the font."""
    LINE_GAP = 0.3       # least clear space between two lines with equations, in em: what plain text leaves (1.22 em leading)

    def __init__(self, text, font, size, color, align=TA_LEFT, indent=0, first=0):
        self.source = (text, font, size, hexstr(color), align, indent, first)
        self._layout(None)

    def _layout(self, room):
        text, font, size, color, align, indent, first = self.source
        self.room = room
        above = max(ts.rise(text, size, room), pdfmetrics.getAscent(font, size))
        below = max(ts.depth(text, size, room), -pdfmetrics.getDescent(font, size))
        lead = max(size * 1.22, above + below + self.LINE_GAP * size)
        style = ParagraphStyle('p', fontName=font, fontSize=size, leading=lead, textColor=col(color), alignment=align, leftIndent=indent,
                               firstLineIndent=first)
        try:
            Paragraph.__init__(self, ts.markup(text, size, color, room), style)
        except ValueError as e:
            why = str(e).split('caused exception')[-1].strip()
            raise UserError(f'the markup of this text is broken ({why}): {text[:80]!r}. Close every <b>, <i>, <sub>, <super> in order, '
                            'and write a literal < as &lt; and & as &amp;') from None
        self.lift = max(0.0, ts.rise(text, size, room) - pdfmetrics.getAscent(font, size))

    def wrap(self, avail_w, avail_h):
        room = avail_w - self.source[5]
        if room != self.room:
            self._layout(room)
        w, h = Paragraph.wrap(self, avail_w, avail_h)
        return w, h + self.lift              # drawOn(x, bottom) draws the lines from bottom + h up, leaving lift free above them


def fit(text, font, size, width, smallest=6):
    """Largest size <= size at which one line fits the width."""
    while ts.width(text, font, size) > width and size > smallest:
        size -= 0.5
    return size


def clip(text, font, size, width):
    """The line cut with '…' so that it fits the width."""
    if ts.width(text, font, size) <= width:
        return text
    while text and ts.width(text + '…', font, size) > width:
        text = text[:-1]
    return text + '…'


# ---------------------------------------------------------------------------------------------------- 1. templates

DEFAULT_TABLE = dict(font='Sans', size=None, color='#000000', header_fill='#E8EDF4', grid='#7F7F7F')
BASE = dict(
    page=(720, 540), background=None, background_image=None, rects=[], images=[],
    tfont='Sans', tbold=False, titalic=False, tsize=32, tcolor='#000000', talign='c', ttop=34, tx=None,
    font='Sans', size=18, body='#000000', bullet='•', bcolor='#000000', bullet2='–', b2color='#000000',
    content_top=95, margin_l=40, margin_r=40, accent='#1F3864', table=DEFAULT_TABLE, title_right=None, foot_top=None, foot_zone=None,
)
TEMPLATES = {}


def register_template(name, **look):
    """Add or replace a template: the neutral defaults (BASE, 720 x 540) overridden by `look` (fields in the module docstring)."""
    unknown = set(look) - set(BASE)
    if unknown:
        raise UserError(f'template {name!r}: unknown fields {sorted(unknown)}; allowed: {sorted(BASE)}')
    t = dict(BASE, **look)
    t['table'] = dict(DEFAULT_TABLE, **(look.get('table') or {}))
    TEMPLATES[name] = t
    return name


register_template('plain')


def sized(name, page_size):
    """Name of the template `name` fitted to page_size (registered on first use)."""
    if name not in TEMPLATES:
        known = ', '.join(sorted(k for k in TEMPLATES if '@' not in k and not k.startswith('auto:')))
        raise UserError(f'unknown template {name!r}; known: {known}. Register it with register_template(...), or drop look() to copy the deck.')
    t = TEMPLATES[name]
    if tuple(round(v) for v in page_size) == tuple(round(v) for v in t['page']):
        return name
    key = f'{name}@{round(page_size[0])}x{round(page_size[1])}'
    if key not in TEMPLATES:
        sx, sy = page_size[0] / t['page'][0], page_size[1] / t['page'][1]
        k = min(sx, sy)
        TEMPLATES[key] = dict(t, page=tuple(page_size), tsize=t['tsize'] * k, ttop=t['ttop'] * sy, content_top=t['content_top'] * sy,
                              margin_l=t['margin_l'] * sx, margin_r=t['margin_r'] * sx, size=t['size'] * k, tx=t['tx'] * sx if t['tx'] else None,
                              title_right=t['title_right'] * sx if t['title_right'] else None,
                              foot_top=t['foot_top'] * sy if t['foot_top'] else None,
                              foot_zone=(t['foot_zone'][0] * sy, t['foot_zone'][1] * sy, t['foot_zone'][2] * sx) if t['foot_zone'] else None,
                              rects=[(x * sx, y * sy, w * sx, h * sy, c) for x, y, w, h, c in t['rects']],
                              images=[(p, x * sx, y * sy, w * sx, h * sy) for p, x, y, w, h in t['images']])
    return key


def _nearest_slide(smap, n, test, reach=40):
    """The record of the slide closest to n (n itself first) for which test(record) is true, or None."""
    for d in range(reach + 1):
        for k in (n - d, n + d) if d else (n,):
            if 1 <= k <= smap.n and test(smap.page(k)):
                return smap.page(k)
    return None


def _background(pdf_path, p, tmp):
    """(solid colour or None, background picture path or None) of a slide."""
    img = render_page(pdf_path, p['page'], 36)
    w, h = img.size
    border = [img.getpixel((x, y)) for x in range(0, w, 3) for y in (int(h * 0.5), h - 2)] + [img.getpixel((x, y)) for y in range(0, h, 3) for x in (1, w - 2)]
    common, count = max(((c, border.count(c)) for c in set(border)), key=lambda x: x[1])
    if count / len(border) > 0.6:
        hexc = '#%02X%02X%02X' % common
        return (None if hexc in ('#FFFFFF', '#FEFEFE') else hexc), None
    if any((i['x1'] - i['x0']) * (i['bottom'] - i['top']) > 0.6 * p['w'] * p['h'] for i in p['images']):
        path = _slide_picture(pdf_path, p['page'], tmp)     # a full-slide picture: take the embedded image itself
        if path:
            return None, path
    return '#%02X%02X%02X' % common, None


_PICTURES = {}


def _slide_picture(pdf_path, page_no, tmp):
    """The background of a slide whose background is a picture, as a PNG; None if it has no picture.
    With pdfium (which pdfplumber already uses), the slide is drawn without its text and without every object smaller than a quarter of the
    slide (and every picture smaller than 60% of it), at any depth: what is left is the picture together with anything laid over it
    (a faded white wash, a tint), as the slide shows it.
    Without pdfium, the largest embedded picture is taken as it is stored."""
    key = (os.path.abspath(pdf_path), page_no, tmp)
    if key in _PICTURES:
        return _PICTURES[key]
    path = os.path.join(tmp, f'bg_{page_no}.png')
    try:
        import pypdfium2 as pdfium
        import pypdfium2.raw as raw
        doc = pdfium.PdfDocument(pdf_path)
        try:
            page = doc[page_no - 1]
            W, H = page.get_size()
            box = lambda o: o.get_bounds() if hasattr(o, 'get_bounds') else o.get_pos()        # pypdfium2 5 / 4
            share = lambda o: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(box(o)) / (W * H)
            objs = list(page.get_objects(max_depth=8))
            if not any(o.type == raw.FPDF_PAGEOBJ_IMAGE and share(o) >= 0.6 for o in objs):
                _PICTURES[key] = None
                return None
            # a picture smaller than the background picture is content (a pasted diagram), as is everything small
            drop = [o for o in objs if o.type != raw.FPDF_PAGEOBJ_FORM and (o.type == raw.FPDF_PAGEOBJ_TEXT or share(o) < 0.25
                                                                              or (o.type == raw.FPDF_PAGEOBJ_IMAGE and share(o) < 0.6))]
            for o in reversed(drop):
                if o.level == 0:
                    page.remove_obj(o)
                else:
                    raw.FPDFFormObj_RemoveObject(o.container.raw, o.raw)
            page.render(scale=2).to_pil().convert('RGB').save(path)
        finally:
            doc.close()
    except (ImportError, AttributeError):
        from pypdf import PdfReader
        imgs = PdfReader(pdf_path).pages[page_no - 1].images
        if not imgs:
            _PICTURES[key] = None
            return None
        best = max(imgs, key=lambda i: len(i.data))
        path = os.path.join(tmp, f'bg_{page_no}{os.path.splitext(best.name)[1] or ".png"}')
        with open(path, 'wb') as fh:
            fh.write(best.data)
    _PICTURES[key] = path
    return path


def _near(smap, p, reach=4):
    """The slides around slide p, without it."""
    return [smap.page(k) for k in range(p['page'] - reach, p['page'] + reach + 1) if 1 <= k <= smap.n and k != p['page']]


def _repeats(smap, p, picture, tmp):
    """True if a nearby slide has the same background picture. A full-slide picture found on one slide only is that slide's content
    (an infographic, a photo, a scan), and text over it could not be read."""
    small = lambda path: Image.open(path).convert('L').resize((64, 48))
    mine, near = small(picture), _near(smap, p)
    for q in near:
        other = _slide_picture(smap.pdf, q['page'], tmp) if q['images'] else None
        if other and sum(ImageChops.difference(mine, small(other)).histogram()[32:]) < 0.05 * 64 * 48:
            return True
    return not near


def _ground_slide(smap, n, tmp):
    """The slide whose background slide n's look takes: n, or the nearest content slide if n is covered by a picture of its own."""
    def usable(q):
        picture = _background(smap.pdf, q, tmp)[1]
        return not picture or _repeats(smap, q, picture, tmp)
    p = smap.page(n)
    return p if usable(p) else _nearest_slide(smap, n, lambda q: q['kind'] == 'content' and usable(q))


def _decor(pdf_path, p, tmp, background, near=()):
    """Bands and logos near the top and bottom edges, which slides of one look repeat. A band or small image counts only when a
    nearby slide (near) has one in the same place: a diagram drawn from small pieces can reach the edge bands too."""
    rects, images = [], []
    top_band, bottom_band = p['h'] * 0.25, p['h'] * 0.85
    same = lambda i, j: all(abs(i[k] - j[k]) < 3 for k in ('x0', 'top', 'x1', 'bottom'))
    for r in p['rects']:
        w, h = r['x1'] - r['x0'], r['bottom'] - r['top']
        if (r['fill'] and r['fill'] != background and w * h <= 0.5 * p['w'] * p['h'] and (r['bottom'] <= top_band or r['top'] >= bottom_band)
                and (not near or any(same(r, j) for q in near for j in q['rects']))):
            rects.append((r['x0'], r['top'], w, h, r['fill']))
    small = [i for i in p['images'] if (i['x1'] - i['x0']) * (i['bottom'] - i['top']) < 0.25 * p['w'] * p['h'] and (i['bottom'] <= top_band or i['top'] >= bottom_band)
             and (not near or any(same(i, j) for q in near for j in q['images']))]
    if small:
        dpi = 200
        img, k = render_page(pdf_path, p['page'], dpi), dpi / 72
        for j, i in enumerate(small):
            path = os.path.join(tmp, f'logo_{p["page"]}_{j}.png')
            img.crop((int(i['x0'] * k), int(i['top'] * k), int(i['x1'] * k), int(i['bottom'] * k))).save(path)
            images.append((path, i['x0'], i['top'], i['x1'] - i['x0'], i['bottom'] - i['top']))
    return rects, images


def _table_style(smap, n):
    """Style of the table on the nearest slide that has one (the defaults if the deck has none)."""
    p = _nearest_slide(smap, n, lambda q: q['tables'])
    style = dict(DEFAULT_TABLE)
    if not p:
        return style
    t = p['tables'][0]
    inside = [l for l in p['lines'] if l['top'] >= t['top'] - 1 and l['bottom'] <= t['bottom'] + 1]
    if inside:
        font = inside[0]['font']            # a table in a code face is program output: ours then take the body font
        style.update(font=None if font.startswith('Mono') else font, size=inside[0]['size'], color=inside[-1]['color'])
    row_h = (t['bottom'] - t['top']) / max(1, t['rows'])
    for r in p['rects']:
        if r['fill'] and r['top'] >= t['top'] - 1 and r['bottom'] <= t['top'] + row_h + 1 and r['x1'] - r['x0'] > 10:
            style['header_fill'] = r['fill']
        if r['stroke'] and t['top'] - 1 <= r['top'] <= t['bottom']:
            style['grid'] = r['stroke']
    return style


def _prose(q):
    """A slide's running text: below its title, above its footer, outside its tables (a centred table would make a narrow column)."""
    def in_table(l):
        return any(t['x0'] - 2 <= l['x0'] and l['x1'] <= t['x1'] + 2 and t['top'] - 2 <= l['top'] and l['bottom'] <= t['bottom'] + 2 for t in q['tables'])
    return [l for l in q['lines'] if l.get('role', 'body') not in ('title', 'header', 'footer') and (not q['title'] or l['top'] > q['title']['bottom'])
            and l['top'] < q['h'] * 0.92 and not in_table(l)]


def _measured(smap, n, test):
    """The nearest slide passing test whose style was measured from its text layer; a slide the model read has no measured fonts or
    colours, so it is used only when no slide has a text layer."""
    return _nearest_slide(smap, n, lambda q: q['source'] == 'text' and test(q)) or _nearest_slide(smap, n, test)


def _ink_right(png, w, h, top, size):
    """Where a logo baked into a background picture starts, level with the title: the leftmost run of inked columns in the right half
    of the title band (None if there is none)."""
    im = Image.open(png).convert('L')
    kx, ky = im.width / w, im.height / h
    band = im.crop((int(w * 0.5 * kx), int(max(0, top - size * 0.2) * ky), im.width, int(min(h, top + size * 1.2) * ky)))
    px, bw, bh = band.load(), band.width, band.height
    inked = [sum(px[x, y] < 160 for y in range(bh)) > 0.08 * bh for x in range(bw)]
    run = max(2, int(4 * kx))
    for x in range(bw - run):
        if all(inked[x:x + run]):
            return w * 0.5 + x / kx
    return None


RULE = 0.02          # a bottom band at most this share of the page high is a rule: the deck's footer sits in the strip below it
FOOT_ZONE = 12       # points: the least height of that strip


def _foot_zone(top, bottom, right, w):
    """(top, bottom, right) of the strip under a bottom rule where footer lines go, or None when it is too low, or a logo or
    other content starts in its left 40%."""
    return (top, bottom, right) if bottom - top >= FOOT_ZONE and right >= 0.4 * w else None


def _ink_bottom(png, w, h):
    """(top, zone) of a band baked into the bottom of a background picture. top: the topmost row in the lowest 15% of the page
    that is coloured or dark across more than 40% of its width (None if there is none). zone: when that band is a rule (at most
    RULE of the page high), the free strip under it, down to the next such row or the page's edge and right as far as the first
    ink (a logo): (top, bottom, right) in points, or None."""
    im = Image.open(png).convert('RGB')
    kx, ky = im.width / w, im.height / h
    px = im.load()
    step = max(1, im.width // 400)
    cols = range(0, im.width, step)
    inked = lambda x, y: min(px[x, y]) < 180 or max(px[x, y]) - min(px[x, y]) > 80
    wide = lambda y: sum(1 for x in cols if inked(x, y)) > 0.4 * len(cols)
    top = next((y for y in range(int(im.height * 0.85), im.height) if wide(y)), None)
    if top is None:
        return None, None
    end = next((y for y in range(top, im.height) if not wide(y)), im.height)
    if (end - top) / ky > RULE * h:
        return top / ky, None
    stop = next((y for y in range(end, im.height) if wide(y)), im.height)
    rows = range(end + 1, stop - 1)
    right = next((x for x in cols if any(inked(x, y) for y in rows)), im.width)
    return top / ky, _foot_zone((end + 1) / ky, (stop - 1) / ky, right / kx, w)


def _rule_zone(rects, images, w, h):
    """The free strip under the lowest rule among the bands copied from the deck (as _ink_bottom's zone), or None."""
    rules = [(top, top + rh) for x, top, rw, rh, _ in rects if top > h * 0.85 and rh <= RULE * h and rw > 0.4 * w]
    if not rules:
        return None
    _, below = max(rules)
    boxes = [(x, top, bw, bh) for x, top, bw, bh, _ in rects] + [(x, top, bw, bh) for _, x, top, bw, bh in images]
    stop = min([top for x, top, bw, bh in boxes if top >= below and bw > 0.4 * w] + [h])
    right = min([x for x, top, bw, bh in boxes if top < stop and top + bh > below and bw <= 0.4 * w] + [w])
    return _foot_zone(below, stop, right, w)


_USUAL = {}


def _usual_title(smap):
    """A test for a title in the deck's most common title style (font, size and height on the page); every title passes when
    the deck has no measured titles."""
    if smap.pdf not in _USUAL:
        votes = Counter((q['title']['font'], q['title']['italic'], q['title']['bold'], round(q['title']['size']), round(q['title']['top'] / 10))
                        for q in smap.pages if q['source'] == 'text' and q['kind'] == 'content' and q['title'] and q['title']['size'])
        if votes:
            font, italic, bold, size, top = votes.most_common(1)[0][0]
            _USUAL[smap.pdf] = lambda t: (t['font'] == font and t['italic'] == italic and t['bold'] == bold and abs(t['size'] - size) <= 0.1 * size
                                          and abs(t['top'] - top * 10) <= 20)
        else:
            _USUAL[smap.pdf] = lambda t: True
    return _USUAL[smap.pdf]


def _usual_body(smap):
    """The deck's most common body text style (font, size, colour) over its measured content slides, or None."""
    key = ('body', smap.pdf)
    if key not in _USUAL:
        _USUAL[key] = ts.style_of([l for q in smap.pages if q['source'] == 'text' and q['kind'] == 'content' for l in _prose(q)])
    return _USUAL[key]


def from_map(smap, n, tmp):
    """Template copying slide n's look; anything slide n lacks comes from the nearest slide that has it. Crops go to tmp."""
    name = f'auto:{n}'
    if name in TEMPLATES:
        return name
    p = smap.page(n)
    titled = lambda q: q['title'] and q['title']['size']
    usual = _usual_title(smap)       # a slide without a real title may have a formula or a caption taken as one: copy the deck's own
    tsrc = (_measured(smap, n, lambda q: titled(q) and (q is p or q['kind'] == 'content') and usual(q['title']))
            or _measured(smap, n, lambda q: titled(q) and (q is p or q['kind'] == 'content')))
    bsrc = _measured(smap, n, lambda q: _prose(q) and q['bullets']) or _measured(smap, n, _prose)     # bulleted text, not diagram labels
    look = dict(page=(p['w'], p['h']))
    if tsrc:
        t = tsrc['title']
        look.update(tfont=t['font'], tbold=t['bold'], titalic=t['italic'], tsize=t['size'], tcolor=t['color'], talign=t['align'], ttop=t['top'], tx=t['x0'])
    if bsrc:
        prose = _prose(bsrc)
        font, size, colour = ts.style_of(prose)
        usual = _usual_body(smap)
        if usual and (font != usual[0] or abs(size - usual[1]) > 0.15 * usual[1]):
            font, size, colour = usual          # a slide set mostly in a code face or small print does not set the body text
        left = min(l['x0'] for l in prose)
        top = min(l['top'] for l in prose)
        if tsrc:                    # the measured slide may start its text low (under a picture): start just below the title
            top = min(top, tsrc['title']['bottom'] + p['h'] * 0.06)
        if tsrc and tsrc['title']['align'] == 'l':
            left = min(left, tsrc['title']['x0'])   # body text starts under the title, not at an indented block of the measured slide
        look.update(font=font, size=size, body=colour, content_top=top, margin_l=max(14, left - 4), margin_r=max(14, left - 4))
    elif tsrc:
        look['content_top'] = tsrc['title']['bottom'] + p['h'] * 0.06
    for level, char, colour in ((0, 'bullet', 'bcolor'), (1, 'bullet2', 'b2color')):
        src = _measured(smap, n, lambda q: any(b['level'] == level for b in q['bullets']))
        if src:
            b = next(b for b in src['bullets'] if b['level'] == level)
            look.update({char: b['char'], colour: b['color'] or look.get('body', '#000000')})
    ground = _ground_slide(smap, n, tmp)
    bg, bg_img = _background(smap.pdf, ground, tmp) if ground else (None, None)
    dsrc = ground if ground and ground['source'] == 'text' else _measured(smap, n, lambda q: True)          # a picture slide has no drawn bands
    rects, images = _decor(smap.pdf, dsrc, tmp, bg, _near(smap, dsrc))
    accent = look.get('tcolor', '#1F3864')
    if accent in ('#000000', '#FFFFFF') and rects:
        accent = rects[0][4]
    look.update(background=bg, background_image=bg_img, rects=rects, images=images, accent=accent, table=_table_style(smap, n))
    if bg_img and 'ttop' in look:
        look['title_right'] = _ink_right(bg_img, p['w'], p['h'], look['ttop'], look['tsize'])
    if bg_img:
        look['foot_top'], look['foot_zone'] = _ink_bottom(bg_img, p['w'], p['h'])
    else:
        look['foot_zone'] = _rule_zone(rects, images, p['w'], p['h'])
    return register_template(name, **look)


def describe(name):
    """One line describing a template, for scan.py --style."""
    t = TEMPLATES[name]
    return (f'title {t["tfont"]} {t["tsize"]:g}pt {t["tcolor"]} bold={t["tbold"]} align={t["talign"]} top={t["ttop"]:g} | body {t["font"]} {t["size"]:g}pt {t["body"]} | '
            f'bullets {t["bullet"]} {t["bcolor"]} / {t["bullet2"]} {t["b2color"]} | background {t["background_image"] or t["background"]} | '
            f'{len(t["rects"])} bands, {len(t["images"])} logos | table {t["table"]}')


# ---------------------------------------------------------------------------------------------------- 2. the slide

class Surface:
    """Where elements draw: a canvas and the body font. An element needs no more to draw a note on an original slide
    (notes.py); Slide adds the deck's look and the room left."""

    def __init__(self, c, font='Sans'):
        self.c, self.font = c, font

    def font_for(self, bold=False, italic=False):
        return ts.styled(self.font, bold, italic)

    def write(self, x, y, text, font, size, ink, align='l'):
        """One line of text (mini-markup and equations) in colour ink, baseline at y; align as in typeset.draw."""
        self.c.setFillColor(col(ink))
        ts.draw(self.c, x, y, text, font, size, hexstr(ink), align)


class Slide(Surface):
    """One inserted slide. After frame() content is drawn in logical points: x from 0 to w_logical, y from 540 (top) down;
    x0 / x1 bound the content, y is the next free line and ybot the lowest one (above the footer)."""

    def __init__(self, c, tpl, title, footer=(), footnote=None):
        self.t = TEMPLATES[tpl]
        super().__init__(c, self.t['font'])
        self.title, self.footer, self.footnote = title, list(footer), footnote
        self.W, self.H = self.t['page']
        self.k = self.H / LOGICAL_H
        self.w_logical = self.W / self.k
        self.x0 = self.t['margin_l'] / self.k
        self.x1 = self.w_logical - self.t['margin_r'] / self.k
        self.y = LOGICAL_H - self.t['content_top'] / self.k
        self.body = self.t['body']
        # the colour behind the content: the fill, or for a picture background the opposite of the body text that reads on it
        self.ground = self.t['background'] or (('#000000' if _luminance(self.body) > 0.5 else '#FFFFFF') if self.t['background_image'] else '#FFFFFF')
        self.size = max(MIN_BODY, min(MAX_BODY, self.t['size'] / self.k))
        self.ybot = 0

    def caption(self, x, y, text, size):
        """A caption above a table or diagram: bold, in the deck's accent colour (or black or white where that is hard to read)."""
        self.write(x, y, text, self.font_for(bold=True), size, readable(hexstr(self.t['accent']), self.ground))

    def frame(self):
        c, t, W, H, k = self.c, self.t, self.W, self.H, self.k
        c.setPageSize((W, H))
        if t['background_image']:
            c.drawImage(t['background_image'], 0, 0, W, H)
        else:
            c.setFillColor(col(t['background'] or '#FFFFFF'))
            c.rect(0, 0, W, H, stroke=0, fill=1)
        for x, top, w, h, fill in t['rects']:
            c.setFillColor(col(fill))
            c.rect(x, H - top - h, w, h, stroke=0, fill=1)
        for path, x, top, w, h in t['images']:
            c.drawImage(path, x, H - top - h, w, h, mask='auto')

        # title: keeps its vertical centre, shrinks until it fits the width
        font = ts.styled(t['tfont'], t['tbold'], t['titalic'])
        left = t['tx'] or t['margin_l']
        band = (t['ttop'] - t['tsize'] * 0.2, t['ttop'] + t['tsize'] * 1.2)      # a logo level with the title ends its line
        right = min([x for x, top, w, h, _ in t['rects'] if x > left + W * 0.3 and top < band[1] and top + h > band[0] and h < H * 0.5]
                    + [x for _, x, top, w, h in t['images'] if x > left + W * 0.3 and top < band[1] and top + h > band[0]],
                    default=W - t['margin_r'] + 8 * k) - 8 * k
        if t['title_right']:
            right = min(right, t['title_right'] - 8 * k)
        size = fit(self.title, font, t['tsize'], right - left, smallest=14 * k)
        base = H - (t['ttop'] + t['tsize'] * 0.5) - size * 0.35
        tw = ts.width(self.title, font, size)
        tx = (left + right) / 2 - tw / 2 if t['talign'] == 'c' else (right - tw if t['talign'] == 'r' else left)
        self.write(tx, base, self.title, font, size, t['tcolor'])

        # footer lines (sources), bottom-up: in the strip under the deck's bottom rule when they fit there (where the deck prints
        # its own footer), else just above any bottom band copied from the deck; the footnote above the band
        bottom = [top for _, top, _, _, _ in t['rects'] if top > H * 0.85] + [top for _, _, top, _, _ in t['images'] if top > H * 0.85]
        bottom += [t['foot_top']] if t['foot_top'] else []
        y = (H - min(bottom) + 3) if bottom else 8 * k
        fs, room, ink = FOOTER_SIZE * k, W - 60 * k, readable(FOOTER_INK, self.ground, 4.5)
        zone, lead = t['foot_zone'], fs * 1.3
        if zone and self.footer and len(self.footer) * lead <= zone[1] - zone[0] - 2 * k:
            block = (len(self.footer) - 1) * lead + fs                       # cap height of the top line to descenders of the last
            low = H - (zone[0] + zone[1]) / 2 - block / 2 + 0.25 * fs
            for i, line in enumerate(reversed(self.footer)):
                self.write(30 * k, low + i * lead, clip(line, 'Sans', fs, zone[2] - 38 * k), 'Sans', fs, ink)
        else:
            for line in reversed(self.footer):
                self.write(30 * k, y, clip(line, 'Sans', fs, room), 'Sans', fs, ink)
                y += lead
        if self.footnote:
            y += 2 * k
            self.write(30 * k, y, clip(self.footnote, 'Sans-I', fs, room), 'Sans-I', fs, ink)
            y += fs + 3 * k
            c.setStrokeColor(col('#9A9A9A'))
            c.setLineWidth(0.4)
            c.line(30 * k, y, 140 * k, y)
        self.ybot = (y + 4 * k) / k + 6
        c.scale(k, k)                                   # from here on: logical points

    def room(self):
        return self.y - self.ybot


# ---------------------------------------------------------------------------------------------------- 3. elements

class El:
    """An element of an inserted slide. height(s, w) and draw(s, x, y, w) -> height used, on Slide s at width w (logical points);
    split(s, w, room) -> (part that fits in room, rest) or None when it cannot continue on the next slide."""

    def height(self, s, w):
        raise NotImplementedError

    def draw(self, s, x, y, w):
        raise NotImplementedError

    def split(self, s, w, room):
        return None

    def walk(self):
        """This element and every element inside it."""
        yield self


def walk(elements):
    """Every element of a list, and every element inside them (the columns of Columns)."""
    for e in elements:
        yield from e.walk()


_ENUM = r'(?:[A-Za-z]|[ivx]{1,5}|[IVX]{1,5}|\d{1,3}(?:\.\d{1,3})*)'
MARKER = re.compile(r'(?:[(\[（]\s*' + _ENUM + r'\s*[)\]）]|' + _ENUM + r'[.)．、]|[\u2460-\u24ff\u2776-\u2793]|[一二三四五六七八九十]+[、．.])(?=\s|$)')


def marker(text):
    """The list marker a text starts with, as printed ('(a)', 'ii.', '3)', '①', '二、'), or ''. Markup tags are skipped."""
    m = MARKER.match(re.sub(r'<[^>]*>', '', text).lstrip())
    return m.group() if m else ''


class Text(El):
    """A paragraph. size=None uses the deck's body size. bullet=True draws the deck's bullet of level lvl (0 or 1), unless the text
    starts with its own list marker ('(a)', 'ii.', '3)'): the marker then stands in the bullet's place and wrapped lines hang under
    the text after it, so an option is never marked twice. ai=True marks a line completed by AI (it ends with *, which the font already draws raised)."""

    HANG = 20               # indent of a bullet's text

    def __init__(self, text, size=None, bold=False, italic=False, color=None, bullet=False, lvl=0, indent=0, after=4, align='l', ai=False):
        if not isinstance(text, str):
            raise UserError(f'a text element needs a string, got {text!r:.80}')
        self.text = text + ('*' if ai else '')
        self.size, self.bold, self.italic, self.color, self.bullet, self.lvl = size, bold, italic, color, bullet, lvl
        self.indent, self.after, self.align, self.ai = indent, after, align, ai
        self.marker = marker(text) if bullet else ''

    def prefixed(self, markup):
        """A copy that starts with `markup` (a question's label), drawn in this element's style."""
        new = copy.copy(self)
        new.text = markup + self.text
        new.marker = ''
        return new

    def _para(self, s):
        size, font = self.size or s.size, s.font_for(self.bold, self.italic)
        left, first = self.indent + self.lvl * 24 + (self.HANG if self.bullet else 0), 0
        if self.marker:                       # the marker hangs where the bullet would be; wrapped lines align after it
            hang = min(max(self.HANG, ts.width(self.marker + ' ', font, size)), 3 * self.HANG)
            left, first = self.indent + self.lvl * 24 + 2 + hang, -hang
        return P(self.text, font, size, self.color or s.body, TA_CENTER if self.align == 'c' else TA_LEFT, left, first)

    def height(self, s, w):
        return self._para(s).wrap(w, 10000)[1] + self.after

    def draw(self, s, x, y, w):
        p = self._para(s)
        h = p.wrap(w, 10000)[1]
        p.drawOn(s.c, x, y - h)
        if self.bullet and not self.marker:
            first = self.lvl == 0
            ch = s.t['bullet'] if first else s.t['bullet2']
            size = self.size or s.size
            ink = s.t['bcolor'] if first else s.t['b2color']
            s.write(x + self.indent + self.lvl * 24 + 2, y - size * 0.95, ch, 'Sans', size * (0.7 if ch in '●■' else 1), ink)
        return h + self.after


def _heading(e):
    """A bold paragraph that is not a bullet: a sub-heading, which belongs with the element after it."""
    return isinstance(e, Text) and e.bold and not e.bullet


class Note(El):
    """A short side note (▸) in a pale orange box: a missing step, a reason, or a slip in the key."""

    def __init__(self, text, size=12.5):
        self.text, self.size = text, size

    def _para(self, s):
        return P('▸ ' + self.text, s.font_for(italic=True), self.size, NOTE_INK)

    def height(self, s, w):
        return self._para(s).wrap(w - 16, 10000)[1] + 8

    def draw(self, s, x, y, w):
        p = self._para(s)
        h = p.wrap(w - 16, 10000)[1]
        s.c.setFillColor(col(NOTE_FILL))
        s.c.setStrokeColor(col(NOTE_EDGE))
        s.c.setLineWidth(0.6)
        s.c.roundRect(x + 4, y - h - 4, w - 8, h + 4, 3, stroke=1, fill=1)
        p.drawOn(s.c, x + 10, y - h - 2)
        return h + 8


class Gap(El):
    """Vertical space of h logical points."""

    def __init__(self, h=6):
        self.h = h

    def height(self, s, w):
        return self.h

    def draw(self, s, x, y, w):
        return self.h


class Break(El):
    """Start a new slide here (the title gets ' (contd.)')."""

    def height(self, s, w):
        return 0

    def draw(self, s, x, y, w):
        return 0


class Code(El):
    """Monospaced lines: program code, pseudocode, step-by-step traces, ledgers. A line starting with ** is bold.
    cols > 1 flows the lines into columns."""

    AFTER = 8           # space below the box
    PAD = 13            # box height beyond its lines: about equal room above the first line and below the last one's descenders

    def __init__(self, text, size=13, cols=1, box=True):
        self.lines = text.strip('\n').split('\n')
        self.size, self.cols, self.box = size, cols, box

    def _lead(self):
        return self.size * 1.25

    def height(self, s, w):
        return math.ceil(len(self.lines) / self.cols) * self._lead() + self.PAD + self.AFTER

    def split(self, s, w, room):
        n = int((room - self.PAD - self.AFTER) / self._lead()) * self.cols
        if n < 3 * self.cols:
            return None
        return Code('\n'.join(self.lines[:n]), self.size, self.cols, self.box), Code('\n'.join(self.lines[n:]), self.size, self.cols, self.box)

    def draw(self, s, x, y, w):
        c, h = s.c, self.height(s, w)
        if self.box:
            c.setFillColor(col('#F7F7F7'))
            c.setStrokeColor(col('#D0D0D0'))
            c.setLineWidth(0.5)
            c.rect(x, y - h + self.AFTER, w, h - self.AFTER, stroke=1, fill=1)
        c.setFillColor(black)                            # the box is always light
        per = math.ceil(len(self.lines) / self.cols)
        for i, line in enumerate(self.lines):
            column, row = divmod(i, per)
            bold = line.startswith('**')
            ts.draw(c, x + 8 + column * w / self.cols, y - 6 - (row + 1) * self._lead() + self.size * 0.25, line[2:] if bold else line, 'Mono-B' if bold else 'Mono', self.size, literal=True)
        return h


class Table(El):
    """A grid copied cell for cell from the source (blank cells stay blank).
      rows      list of rows (str, number or None)          header   number of header rows (shaded, bold, repeated on a new slide)
      spans     {(row, col): (n_rows, n_cols)} merged cells  fills    {(row, col): '#hex'}; (row, -1) shades the whole row
      colw      column widths (points, not ratios)           boldrows rows in bold; firstcol_bold bold first column
      title     caption above the table                      a cell starting with ! is drawn in red (a key value or a slip)
    A table wider than the slide is set a little smaller; if that is not enough, its long cells wrap. Font and colours follow the deck's own tables."""
    AFTER = 14          # space below the grid: a following line of formulas rises above its text
    PAD = 6             # space left and right of a cell's text
    SMALLER = 0.8       # how far the text may shrink to keep every cell on one line; past that, cells wrap at full size

    def __init__(self, rows, size=14, header=1, spans=None, fills=None, colw=None, boldrows=(), firstcol_bold=False, title=None, align='c'):
        if not (isinstance(rows, (list, tuple)) and rows and all(isinstance(r, (list, tuple)) and r for r in rows)):
            raise UserError(f'Table: rows must be a non-empty list of non-empty rows (lists of cells), got {rows!r:.80}')
        self.rows = [['' if v is None else str(v) for v in r] for r in rows]
        width = max(len(r) for r in self.rows)
        self.rows = [r + [''] * (width - len(r)) for r in self.rows]        # a short row ends in blank cells
        n = len(self.rows)
        for (r, c), span in dict(spans or {}).items():
            if not (isinstance(span, (list, tuple)) and len(span) == 2 and all(isinstance(v, int) and v >= 1 for v in span)):
                raise UserError(f'Table: spans[{(r, c)}] must be (n_rows, n_cols), each at least 1, got {span!r}')
            if not (0 <= r < n and 0 <= c < width and r + span[0] <= n and c + span[1] <= width):
                raise UserError(f'Table: the span at {(r, c)} of {span} goes outside the {n} x {width} grid')
        for (r, c) in dict(fills or {}):
            if not (0 <= r < n and -1 <= c < width):
                raise UserError(f'Table: fills[{(r, c)}] is outside the {n} x {width} grid')
        if colw is not None and len(colw) != width:
            raise UserError(f'Table: colw gives {len(colw)} widths for {width} columns')
        if colw is not None and min(colw) < 2 * self.PAD:
            raise UserError(f'Table: colw is in points (a slide is about 720 wide), not ratios, got {colw!r}')
        if not (isinstance(header, int) and 0 <= header <= n):
            raise UserError(f'Table: header must be the number of header rows (0-{n}), got {header!r}')
        self.size, self.header, self.spans, self.fills, self.colw = size, header, dict(spans or {}), dict(fills or {}), colw
        self.boldrows, self.fcb, self.title, self.align = set(boldrows), firstcol_bold, title, align

    def _copy(self, rows, fills, boldrows, spans, title):
        return Table(rows, self.size, self.header, spans, fills, self.colw, boldrows, self.fcb, title, self.align)

    def _covered(self):
        out = set()
        for (r, c), (nr, nc) in self.spans.items():
            out |= {(r + i, c + j) for i in range(nr) for j in range(nc)} - {(r, c)}
        return out

    def _font(self, s, bold):
        return ts.styled(s.t['table']['font'] or s.font, bold)

    def _cell_font(self, s, r, i):
        return self._font(s, r < self.header or r in self.boldrows or (self.fcb and i == 0))

    def _styled(self, s, v):
        """(text, colour) of a cell."""
        return (v[1:], '#C00000') if v.startswith('!') else (v, s.t['table']['color'])

    def _columns(self, s, w):
        """(font size, column widths) for the available width."""
        font = self._font(s, True)

        def widths(size, measure):
            ws = [24.0] * len(self.rows[0])
            for r, row in enumerate(self.rows):
                for i, v in enumerate(row):
                    if self.spans.get((r, i), (1, 1))[1] == 1:
                        ws[i] = max(ws[i], measure(v.lstrip('!'), font, size) + 2 * self.PAD)
            return ws

        if self.colw:
            ws = [max(given, word) for given, word in zip(self.colw, widths(self.size, ts.longest_word))]
            if sum(ws) <= w:
                return self.size, ws
        full = widths(self.size, ts.width)
        k = w / sum(full)
        if k >= 1:
            return self.size, full
        if k >= self.SMALLER:
            return self.size * k, [x * k for x in full]
        size, words = self.size, widths(self.size, ts.longest_word)
        if sum(words) >= w:                     # not even the words fit side by side
            k = w / sum(words)
            return max(8, size * k), [x * k for x in words]
        low, high = 0.0, float(w)               # the widest limit for the long columns at which the table fits; short ones keep their width
        for _ in range(30):
            cap = (low + high) / 2
            low, high = (cap, high) if sum(min(f, max(m, cap)) for f, m in zip(full, words)) <= w else (low, cap)
        return size, [min(f, max(m, low)) for f, m in zip(full, words)]

    def _cell(self, s, r, i, size, width, ground):
        """(paragraph or None, height) of a cell's text: None if it fits on one line."""
        v = self.rows[r][i]
        (text, ink), font = self._styled(s, v), self._cell_font(s, r, i)
        if ts.width(text, font, size) <= width - 2 * self.PAD * self.SMALLER + 0.5:
            return None, max(size * 1.55, ts.rise(text, size) + ts.depth(text, size) + size * 0.6)
        p = P(text, font, size, readable(ink, ground), TA_CENTER if r < self.header else TA_LEFT)
        return p, p.wrap(width - 2 * self.PAD, 10000)[1] + size * 0.6

    def _layout(self, s, w):
        """(font size, column widths, row heights) for the available width."""
        size, ws = self._columns(s, w)
        hs, covered = [size * 1.55] * len(self.rows), self._covered()
        cells = [(r, i) for r, row in enumerate(self.rows) for i, v in enumerate(row) if v and (r, i) not in covered]
        for r, i in sorted(cells, key=lambda at: self.spans.get(at, (1, 1))[0]):      # a cell over several rows takes what they already have
            nr, nc = self.spans.get((r, i), (1, 1))
            need = self._cell(s, r, i, size, sum(ws[i:i + nc]), s.ground)[1]
            hs[r + nr - 1] += max(0, need - sum(hs[r:r + nr]))
        return size, ws, hs

    def _cap(self, size):
        """Room for the caption: its line, and a gap clear of its descenders above the grid."""
        return size + 11 if self.title else 0

    def height(self, s, w):
        size, _, hs = self._layout(s, w)
        return sum(hs) + self.AFTER + self._cap(size)

    def split(self, s, w, room):
        size, _, hs = self._layout(s, w)
        left, n = room - self.AFTER - self._cap(size), 0
        while n < len(hs) and hs[n] <= left:
            left -= hs[n]
            n += 1
        if n == len(hs) - 1 and n > self.header + 2:        # never one row alone on the next slide
            n -= 1
        while n > self.header + 1 and any(r < n < r + nr for (r, _), (nr, _) in self.spans.items()):
            n -= 1
        if n <= self.header + 1 or n >= len(self.rows):
            return None
        h = self.header
        moved = lambda r: r - n + h
        top = self._copy(self.rows[:n], {k: v for k, v in self.fills.items() if k[0] < n}, [r for r in self.boldrows if r < n], {k: v for k, v in self.spans.items() if k[0] < n}, self.title)
        fills = {k: v for k, v in self.fills.items() if k[0] < h}
        fills.update({(moved(r), c): v for (r, c), v in self.fills.items() if r >= n})
        spans = {k: v for k, v in self.spans.items() if k[0] < h}
        spans.update({(moved(r), c): v for (r, c), v in self.spans.items() if r >= n})
        rest = self._copy(self.rows[:h] + self.rows[n:], fills, [r for r in self.boldrows if r < h] + [moved(r) for r in self.boldrows if r >= n], spans, None)
        return top, rest

    def draw(self, s, x, y, w):
        c, style = s.c, s.t['table']
        fs, ws, hs = self._layout(s, w)
        x0 = x + (w - sum(ws)) / 2 if self.align == 'c' else x
        if self.title:
            s.caption(x0, y - fs - 1, self.title, fs + 1)
            y -= self._cap(fs)
        covered, lefts = self._covered(), [x0 + sum(ws[:i]) for i in range(len(ws))]
        tops = [y - sum(hs[:r]) for r in range(len(hs))]
        wraps = {i for r, row in enumerate(self.rows) for i, v in enumerate(row)            # these columns are aligned left throughout
                 if r >= self.header and v and (r, i) not in covered and self._cell(s, r, i, fs, sum(ws[i:i + self.spans.get((r, i), (1, 1))[1]]), s.ground)[0]}
        for r, row in enumerate(self.rows):
            for i, v in enumerate(row):
                if (r, i) in covered:
                    continue
                nr, nc = self.spans.get((r, i), (1, 1))
                cw, ch, cx, top = sum(ws[i:i + nc]), sum(hs[r:r + nr]), lefts[i], tops[r]
                fill = self.fills.get((r, i)) or self.fills.get((r, -1)) or (style['header_fill'] if r < self.header else None)
                ground = fill or s.ground
                if fill:
                    c.setFillColor(col(fill))
                    c.rect(cx, top - ch, cw, ch, stroke=0, fill=1)
                c.setStrokeColor(col(style['grid']))
                c.setLineWidth(0.5)
                c.rect(cx, top - ch, cw, ch, stroke=1, fill=0)
                if not v:
                    continue
                para, text_h = self._cell(s, r, i, fs, cw, ground)
                if para:
                    para.drawOn(c, cx + self.PAD, top - ch / 2 - text_h / 2 + fs * 0.3)
                else:
                    text, ink = self._styled(s, v)
                    left = i in wraps and r >= self.header
                    s.write(cx + (self.PAD if left else cw / 2), top - ch / 2 - fs * 0.35, text, self._cell_font(s, r, i), fs, readable(ink, ground), 'l' if left else 'c')
        return self.height(s, w)


class Columns(El):
    """Two columns of elements side by side; split = the left column's share of the width."""

    def __init__(self, left, right, split=0.5, gap=14):
        self.left, self.right, self.share, self.gap = left, right, split, gap

    def _ws(self, w):
        return w * self.share - self.gap / 2, w * (1 - self.share) - self.gap / 2

    def walk(self):
        yield self
        yield from walk(self.left + self.right)

    def height(self, s, w):
        a, b = self._ws(w)
        return max(sum(e.height(s, a) for e in self.left), sum(e.height(s, b) for e in self.right))

    @staticmethod
    def _take(els, s, w, room):
        """(head, tail) of a column: the elements that fit in room, the last of them split when it can be."""
        used = 0
        for i, e in enumerate(els):
            h = e.height(s, w)
            if used + h <= room + 0.5:
                used += h
                continue
            parts = e.split(s, w, room - used)
            head, tail = (els[:i] + [parts[0]], [parts[1]] + els[i + 1:]) if parts else (els[:i], els[i:])
            while head and _heading(head[-1]):            # a heading stays with what it heads
                tail.insert(0, head.pop())
            return head, tail
        return els, []

    def split(self, s, w, room):
        """Both columns cut at the same height: what fits stays on this slide, the rest continues side by side on the next."""
        a, b = self._ws(w)
        (lh, lt), (rh, rt) = self._take(self.left, s, a, room), self._take(self.right, s, b, room)
        if not (lh or rh) or not (lt or rt) or (self.left and not lh) or (self.right and not rh):
            return None                                   # the two columns move on together, never one ahead of the other
        return Columns(lh, rh, self.share, self.gap), Columns(lt, rt, self.share, self.gap)

    def draw(self, s, x, y, w):
        a, b = self._ws(w)
        yy = y
        for e in self.left:
            yy -= e.draw(s, x, yy, a)
        yy = y
        for e in self.right:
            yy -= e.draw(s, x + a + self.gap, yy, b)
        return self.height(s, w)


class Diagram(El):
    """Boxes and arrows: flowcharts, trees, graphs, timelines, cycles, state diagrams.
      nodes  {id: dict(at=(x, y), text='...', shape='box'|'round'|'circle'|'diamond'|'ellipse'|'none', w=, h=, fill='#hex', bold=False,
                       double=False, start=None)}
             at = centre, from 0 to 1 across and down the diagram's area; text='' stays blank, as in the source.
             Give at= for every node, or for none: then the nodes are laid out by themselves (_auto), in columns by their distance
             from the start node along the edges, left to right; a long chain continues in a second band, right to left.
             double=True draws a second outline inside (an accepting state); start='left'|'top'|'right'|'bottom' draws an
             entry arrow from that side (a start state)
      edges  [(a, b)] or [(a, b, label)] or dict(a=, b=, label=, dashed=False, color=, bend=0, side='top', arrow=True)
             arrow=False draws a plain line (an undirected graph); a label may have several lines (\n).
             Edges between the same two nodes in the same direction and style are drawn once, their labels joined ('0, 1').
             a == b draws a self-loop on the node's side (default top; in a laid-out diagram, the side away from its neighbours);
             bend curves the edge (points, + to the left of the direction a -> b). Without bend, an edge whose reverse edge also
             exists bends by itself, so the two stay apart, and an edge that would cross another node curves around it.
      h      height in logical points; it must contain every node and loop (a laid-out diagram takes the height it needs, at least h).
      size   text size; None follows the deck's body size (DIAGRAM_TEXT of it, at least 12).  title  caption above.
      Edge labels are drawn in the deck's accent colour, so they stand apart from the lines."""

    SHAPES = ('box', 'round', 'circle', 'diamond', 'ellipse', 'none')
    SLACK = 4           # points a box may pass the area's edge or touch another box
    LOOP = 22           # how far a self-loop reaches out of its node
    SIDES = {'top': (0, 1), 'bottom': (0, -1), 'left': (-1, 0), 'right': (1, 0)}
    COLUMN = 80         # least width of a column of a laid-out diagram
    COLUMN_MAX = 150    # most width of a column: a short chain stays compact and centred instead of spreading over the slide
    ROW = 78            # height of a row of a laid-out diagram
    STYLE = ('dashed', 'color', 'bend', 'side', 'arrow')

    def __init__(self, nodes, edges=(), h=None, size=None, title=None):
        if not (isinstance(nodes, dict) and nodes and all(isinstance(nd, dict) for nd in nodes.values())):
            raise UserError('Diagram: nodes must be a non-empty {id: dict(at=(x, y), text=...)}')
        placed = [n for n, nd in nodes.items() if 'at' in nd]
        if placed and len(placed) != len(nodes):
            raise UserError(f'Diagram: give at=(x, y) for every node or for none (then they are laid out by themselves); '
                            f'missing for {[n for n in nodes if n not in placed][:5]}')
        for n, nd in nodes.items():
            at = nd.get('at')
            if placed and not (isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in at)):
                raise UserError(f'Diagram: node {n!r} needs at=(x, y) with x and y from 0 to 1, got {at!r}')
            if nd.get('shape', 'box') not in self.SHAPES:
                raise UserError(f'Diagram: node {n!r}: shape must be one of {self.SHAPES}, got {nd.get("shape")!r}')
            if nd.get('start') is not None and nd['start'] not in self.SIDES:
                raise UserError(f'Diagram: node {n!r}: start must be one of {tuple(self.SIDES)}, got {nd["start"]!r}')
        if h is not None and not (isinstance(h, (int, float)) and h > 0):
            raise UserError(f'Diagram: h must be a height in points, got {h!r}')
        if size is not None and not (isinstance(size, (int, float)) and size > 0):
            raise UserError(f'Diagram: size must be a text size in points, got {size!r}')
        self.nodes, self.size, self.size_given, self.title = nodes, size or 12, size, title
        self.auto = not placed
        self.h = h if h is not None else (0 if self.auto else 200)
        self.edges, merged, parts = [], {}, {}
        for e in edges:
            e = dict(e) if isinstance(e, dict) else dict(a=e[0], b=e[1], label=e[2] if len(e) > 2 else '') if isinstance(e, (list, tuple)) and len(e) >= 2 else None
            if e is None or e.get('a') not in nodes or e.get('b') not in nodes:
                raise UserError(f'Diagram: an edge must join two declared nodes ({", ".join(map(repr, nodes))}), got {e!r}')
            if e.get('side') is not None and e['side'] not in self.SIDES:
                raise UserError(f'Diagram: edge {e["a"]!r} -> {e["b"]!r}: side must be one of {tuple(self.SIDES)}, got {e["side"]!r}')
            key = (e['a'], e['b']) + tuple(str(e.get(k)) for k in self.STYLE)
            if key in merged:                                   # one arrow per pair and style, labels joined
                labels = parts[key]
                labels += [str(e['label'])] if e.get('label') else []
                short = all(len(x) <= 3 and '\n' not in x for x in labels)            # symbols ('0, 1, 2'); longer labels stack
                merged[key]['label'] = (', ' if short else '\n').join(labels)
                continue
            merged[key], parts[key] = e, [str(e['label'])] if e.get('label') else []
            self.edges.append(e)
        self._cache = {}

    # ---- layout

    def _levels(self):
        """Columns of the automatic layout: breadth-first distance from the start nodes (those with start=, else those nothing
        points to, else the first), each column ordered by where the nodes pointing into it sit."""
        out = {n: [] for n in self.nodes}
        into = {n: [] for n in self.nodes}
        for e in self.edges:
            if e['a'] != e['b']:
                out[e['a']].append(e['b'])
                into[e['b']].append(e['a'])
        roots = [n for n, nd in self.nodes.items() if nd.get('start')] or [n for n in self.nodes if not into[n]] or [next(iter(self.nodes))]
        level, queue = {}, list(roots)
        for r in roots:
            level[r] = 0
        while True:
            while queue:
                n = queue.pop(0)
                for m in out[n]:
                    if m not in level:
                        level[m] = level[n] + 1
                        queue.append(m)
            rest = [n for n in self.nodes if n not in level]
            if not rest:
                break
            level[rest[0]] = max(level.values()) + 1                  # an unconnected part starts a new column
            queue = [rest[0]]
        cols = [[] for _ in range(max(level.values()) + 1)]
        for n in self.nodes:
            cols[level[n]].append(n)
        for i in range(1, len(cols)):                                 # barycentre ordering, one sweep
            pos = {n: j for j, n in enumerate(cols[i - 1])}
            def centre(n, i=i, pos=pos):
                src = [pos[m] for m in into[n] if m in pos]
                return sum(src) / len(src) if src else len(pos)
            cols[i].sort(key=centre)
        return cols

    def _auto(self, w):
        """{node: (x, y)} as fractions, the height and {node: default loop side} of the automatic layout for width w.
        Two passes: the columns and rows give each loop its side; then each row is as tall as the loops and labels above and
        below its nodes need, so a loop's label takes room only on the side it is drawn."""
        cols = self._levels()
        side = self.LOOP + self.size + 6                              # room for a loop or an entry arrow at either end of a row
        per_band = max(1, min(len(cols), int((w - 2 * side) // self.COLUMN)))
        bands = [cols[i:i + per_band] for i in range(0, len(cols), per_band)]
        place = {}                                                    # node -> (x in points, band, slot within the column, slots)
        for b, band in enumerate(bands):
            xs = self._column_xs(band, w, side, per_band)
            slots = max(len(c) for c in band)
            for j, col in enumerate(band):
                x = xs[j] if b % 2 == 0 else w - xs[j]               # the next band runs back, so the chain stays short
                for i, n in enumerate(col):
                    place[n] = (x, b, i + (slots - len(col)) / 2, slots)
        rough = {n: (x / w, (sum(max(len(c) for c in bands[q]) for q in range(b)) + i + 0.5) * self.ROW) for n, (x, b, i, _) in place.items()}
        total = sum(max(len(c) for c in band) for band in bands) * self.ROW
        sides = self._loop_sides({n: (x, y / total) for n, (x, y) in rough.items()}, w, total)
        lead, radius = self.size + 1, max(12, self.size * 0.95)
        def reach(n, sd):                                             # how far a node's loop and its label stand out on side sd
            lines = [str(e.get('label') or '').count('\n') + 1 for e in self.edges
                     if e['a'] == e['b'] == n and (e.get('side') or sides.get(n, 'top')) == sd]
            return radius + (self.LOOP + max(lines) * lead + 4 if lines else 8)
        above, below = {n: reach(n, 'top') for n in self.nodes}, {n: reach(n, 'bottom') for n in self.nodes}
        at, y = {}, 0.0
        for b, band in enumerate(bands):
            slots = max(len(c) for c in band)
            mine = [n for n in place if place[n][1] == b]
            near = lambda r: [n for n in mine if abs(place[n][2] - r) < 1]      # nodes in row r, or centred next to it
            centres = []
            for r in range(slots):
                up = max([above[n] for n in near(r)] or [radius + 8])
                down = max([below[n] for n in near(r)] or [radius + 8])
                if r == 0:                                            # room for edges that curve around the outer rows
                    up = max(up, self.ROW / 2)
                if r == slots - 1:
                    down = max(down, self.ROW / 2)
                gap = max(up + down + 6, self.ROW) - (up + down)     # rows at least ROW apart, for the edges between them
                centres.append(y + up + gap / 2)
                y = centres[-1] + down + gap / 2
            for n in mine:                                            # a short column sits between rows, centred
                t = place[n][2]
                lo = min(int(t), slots - 1)
                cy = centres[lo] + (t - lo) * (centres[min(lo + 1, slots - 1)] - centres[lo])
                at[n] = place[n][0], cy
            y += 12
        h = max(self.h, y - 12 + 6)
        return {n: (x / w, cy / h) for n, (x, cy) in at.items()}, h, sides

    def _column_xs(self, band, w, side, per_band):
        """The x of each column of a band, in points, centred. Columns sit an even pitch apart (at most COLUMN_MAX); a gap widens
        for the longest label on the edges crossing it and for a fan of many edges, as far as the width allows."""
        pitch = min((w - 2 * side) / per_band, self.COLUMN_MAX)
        index = {n: j for j, col in enumerate(band) for n in col}
        need = [pitch] * (len(band) - 1)
        for j in range(len(band) - 1):
            crossing = [e for e in self.edges if {index.get(e['a']), index.get(e['b'])} == {j, j + 1}]
            longest = max([len(t) for e in crossing for t in str(e.get('label') or '').split('\n')] or [0])
            need[j] = max(pitch, longest * self.size * 0.55 + 2 * self.size + 34, 40 + 30 * len(crossing))
        total, room = sum(need), w - 2 * side - pitch                  # half a pitch of air at either end
        if total > room and total:
            need = [g * room / total for g in need]
        xs = [0.0]
        for g in need:
            xs.append(xs[-1] + g)
        shift = (w - xs[-1]) / 2
        return [x + shift for x in xs]

    def _loop_sides(self, at, w, h):
        """{node: side} for the self-loops of a laid-out diagram: the side farthest, by angle, from the node's other edges
        (top, then bottom, right and left on a tie)."""
        out = {}
        for n in {e['a'] for e in self.edges if e['a'] == e['b']}:
            others = {e['b'] if e['a'] == n else e['a'] for e in self.edges if n in (e['a'], e['b']) and e['a'] != e['b']}
            angles = [math.atan2(-(at[m][1] - at[n][1]) * h, (at[m][0] - at[n][0]) * w) for m in others]
            if self.nodes[n].get('start'):                              # the entry arrow takes its side too
                angles.append(math.atan2(*reversed(self.SIDES[self.nodes[n]['start']])))
            gap = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
            out[n] = max(('top', 'bottom', 'right', 'left'),
                         key=lambda sd: min([gap(math.atan2(*reversed(self.SIDES[sd])), a) for a in angles] or [math.pi]))
        return out

    def _geometry(self, w):
        """(positions, height, default loop sides) for width w."""
        key = round(w, 1)
        if key not in self._cache:
            self._cache[key] = self._auto(w) if self.auto else ({n: tuple(nd['at']) for n, nd in self.nodes.items()}, self.h, {})
        return self._cache[key]

    def _side(self, e, sides):
        return e.get('side') or sides.get(e['a'], 'top')

    def _text_size(self, s):
        """Follow the deck's body size unless size= was given (the layout depends on it, so a change clears the cache)."""
        size = self.size_given or max(12, round(s.size * DIAGRAM_TEXT))
        if size != self.size:
            self.size, self._cache = size, {}

    def height(self, s, w):
        self._text_size(s)
        return self._geometry(w)[1] + 6 + (self.size + 14 if self.title else 0)

    def _box(self, s, n, x, y, w, at, h):
        """(centre x, centre y, half width, half height, shape) of a node."""
        nd = self.nodes[n]
        lines = str(nd.get('text', n if self.auto else '')).split('\n')
        cx, cy, shape = x + at[n][0] * w, y - at[n][1] * h, nd.get('shape', 'circle' if self.auto else 'box')
        bw = nd.get('w') or max(36, max(ts.width(t, s.font_for(), self.size) for t in lines) + 16)
        bh = nd.get('h') or max(24, len(lines) * self.size * 1.25 + 10)
        if shape == 'diamond':
            bw, bh = nd.get('w') or bw * 1.5, nd.get('h') or bh * 1.6
        if shape == 'circle':
            bw = bh = max(bw, bh)
        return cx, cy, bw / 2, bh / 2, shape

    def _fits(self, boxes, x, y, w, h, sides):
        """Every box inside the diagram's area and clear of the others; build.py --check reports this with the config line."""
        k = self.SLACK
        loops = {}
        for e in self.edges:
            if e['a'] == e['b']:
                loops.setdefault(e['a'], set()).add(self._side(e, sides))
        hint = 'give fewer states per row, shorten their text, or a wider area' if self.auto else 'move it inward, shorten its text (a line break is \\n), or raise h'
        for n, (cx, cy, hw, hh, _) in boxes.items():
            out = {sd: (self.LOOP + self.size if sd in loops.get(n, ()) else 0) for sd in ('top', 'bottom', 'left', 'right')}
            if (cx - hw - out['left'] < x - k or cx + hw + out['right'] > x + w + k or cy + hh + out['top'] > y + k
                    or cy - hh - out['bottom'] < y - h - k):
                raise UserError(f'Diagram: node {n!r} does not fit in the diagram ({w:.0f} x {h:.0f} pt): {hint}')
        ids = list(boxes)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                (ax, ay, aw, ah, _), (bx, by, bw, bh, _) = boxes[a], boxes[b]
                if abs(ax - bx) < aw + bw - k and abs(ay - by) < ah + bh - k:
                    raise UserError(f'Diagram: nodes {a!r} and {b!r} overlap: ' + ('shorten their text, or give the diagram more width' if self.auto else
                                    'move them apart, or shorten their text (a line break is \\n)'))

    @staticmethod
    def _edge_point(box, toward):
        """Where the line from the box centre toward a point leaves the shape."""
        cx, cy, hw, hh, shape = box
        dx, dy = toward[0] - cx, toward[1] - cy
        if dx == dy == 0:
            return cx, cy
        if shape in ('circle', 'ellipse'):
            t = 1 / math.sqrt((dx / hw) ** 2 + (dy / hh) ** 2)
        elif shape == 'diamond':
            t = 1 / (abs(dx) / hw + abs(dy) / hh)
        else:
            t = min(hw / abs(dx) if dx else 1e9, hh / abs(dy) if dy else 1e9)
        return cx + dx * t, cy + dy * t

    def _curve(self, a, b, bend):
        """(start, control 1, control 2, end, label point) of the edge from box a to box b, curved by bend."""
        ax, ay, bx, by = a[0], a[1], b[0], b[1]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln                                     # the left normal of a -> b
        mid = ((ax + bx) / 2 + nx * bend * 2, (ay + by) / 2 + ny * bend * 2)
        p0, p3 = self._edge_point(a, mid if bend else b[:2]), self._edge_point(b, mid if bend else a[:2])
        c1 = (p0[0] + (mid[0] - p0[0]) * 0.66, p0[1] + (mid[1] - p0[1]) * 0.66)
        c2 = (p3[0] + (mid[0] - p3[0]) * 0.66, p3[1] + (mid[1] - p3[1]) * 0.66)
        off = math.copysign(min(abs(bend) * 0.5, 8), bend)           # a curved edge's label sits just outside its curve's middle
        lab = ((p0[0] + 3 * c1[0] + 3 * c2[0] + p3[0]) / 8 + nx * off, (p0[1] + 3 * c1[1] + 3 * c2[1] + p3[1]) / 8 + ny * off)
        return p0, c1, c2, p3, lab

    @staticmethod
    def _cost(curve, boxes, skip, area):
        """(nodes passed through, how far the curve leaves the diagram's area) of an edge's curve, sampled along it."""
        x0, y0, x1, y1 = area
        hits, out = set(), 0.0
        for i in range(1, 20):
            px, py = _bezier(curve, i / 20)
            out = max(out, x0 - px, px - x1, y0 - py, py - y1)
            hits |= {n for n, (cx, cy, hw, hh, _) in boxes.items() if n not in skip and abs(px - cx) < hw + 3 and abs(py - cy) < hh + 3}
        return len(hits), out

    def _route(self, e, boxes, pairs, area):
        """The curve of an edge between two nodes: its own bend; else apart from its reverse edge; else straight, or curved just
        enough to pass around the nodes in its way. When every bend meets a node, the one passing through the fewest nodes and
        then staying closest to the diagram's area (x0, y0, x1, y1) is taken."""
        a, b = boxes[e['a']], boxes[e['b']]
        if e.get('bend') is not None:
            return self._curve(a, b, e['bend'])
        first = 16 if (e['b'], e['a']) in pairs else 0
        best = None
        for bend in (first, first + 18, -first - 18, first + 36, -first - 36, first + 60, -first - 60, first + 90, -first - 90):
            curve = self._curve(a, b, bend)
            hits, out = self._cost(curve, boxes, (e['a'], e['b']), area)
            if not hits and out <= 0:
                return curve
            score = (hits, max(out, 0))
            if best is None or score < best[0]:
                best = (score, curve)
        return best[1]

    # ---- drawing

    def _label_box(self, s, at, lines, grow='centre'):
        """(x0, y0, x1, y1, baseline of the first line) of an edge label at `at`. Several lines stack around it, or away from the node
        for a loop's label (grow = the loop's side: 'top' stacks upward, 'bottom' downward)."""
        size, lead = self.size - 1, self.size + 1
        mx, my = at
        extra = (len(lines) - 1) * lead
        top = {'top': my + extra, 'bottom': my}.get(grow, my + extra / 2)
        lw = max(ts.width(t, s.font_for(), size) for t in lines)
        y0 = top - extra - 4
        return mx - lw / 2 - 2, y0, mx + lw / 2 + 2, y0 + len(lines) * lead, top

    def _label(self, s, at, lines, ink, grow='centre'):
        """An edge label on the background colour at `at` (see _label_box)."""
        c, size, lead = s.c, self.size - 1, self.size + 1
        x0, y0, x1, y1, top = self._label_box(s, at, lines, grow)
        c.setFillColor(col(s.ground))
        c.rect(x0, y0, x1 - x0, y1 - y0, stroke=0, fill=1)
        ink = readable(ink, s.ground)
        for i, t in enumerate(lines):
            s.write(at[0], top - i * lead - 1, t, s.font_for(), size, ink, 'c')

    def _free_spot(self, s, lab, curve, lines, taken, area, lean=0.0):
        """Where an edge label goes: its usual point, else the first point further along the curve whose box lies inside the
        diagram's area (x0, y0, x1, y1) and overlaps no label or node already there (labels of edges that fan out of one node
        would otherwise sit on each other; a curve that bends out of the area would carry its label onto the text around it).
        lean > 0 moves the label towards the end of the edge, lean < 0 towards its start: away from a node many edges meet at.
        When no point is free, the usual point is moved into the area."""
        ax0, ay0, ax1, ay1 = area
        at = lambda t: _bezier(curve, t)
        def clear(pt):
            x0, y0, x1, y1, _ = self._label_box(s, pt, lines)
            inside = ax0 <= x0 and x1 <= ax1 and ay0 <= y0 and y1 <= ay1
            return inside and not any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in taken)
        first = [at(0.5 + lean)] if lean else [lab]
        for pt in first + [at(t) for t in (0.35, 0.65, 0.25, 0.75)]:
            if clear(pt):
                return pt
        x0, y0, x1, y1, _ = self._label_box(s, lab, lines)
        return (lab[0] + max(ax0 - x0, 0) - max(x1 - ax1, 0), lab[1] + max(ay0 - y0, 0) - max(y1 - ay1, 0))

    def draw(self, s, x, y, w):
        c = s.c
        self._text_size(s)
        if self.title:
            s.caption(x, y - self.size - 2, self.title, self.size + 2)
            y -= self.size + 14
        at, h, sides = self._geometry(w)
        boxes = {n: self._box(s, n, x, y, w, at, h) for n in self.nodes}
        self._fits(boxes, x, y, w, h, sides)
        pairs = {(e['a'], e['b']) for e in self.edges}
        labels, taken = [], [(cx - hw, cy - hh, cx + hw, cy + hh) for cx, cy, hw, hh, _ in boxes.values()]
        degree = {n: sum(1 for e in self.edges if e['a'] != e['b'] and n in (e['a'], e['b'])) for n in self.nodes}
        for e in sorted(self.edges, key=lambda e: e['a'] != e['b']):   # loops first: their labels have fixed places
            ink = e.get('color') or s.body
            c.setStrokeColor(col(ink))
            c.setFillColor(col(ink))
            c.setLineWidth(1)
            c.setDash(4, 3) if e.get('dashed') else c.setDash()
            if e['a'] == e['b']:                                       # self-loop: a small arc out of one side of the node
                a = boxes[e['a']]
                cx, cy, hw, hh, _ = a
                ux, uy = self.SIDES[self._side(e, sides)]
                vx, vy = -uy, ux
                r = hh if uy else hw
                p0 = self._edge_point(a, (cx + ux * r + vx * 7, cy + uy * r + vy * 7))
                p3 = self._edge_point(a, (cx + ux * r - vx * 7, cy + uy * r - vy * 7))
                reach = r + self.LOOP
                c1 = (cx + ux * reach + vx * 16, cy + uy * reach + vy * 16)
                c2 = (cx + ux * reach - vx * 16, cy + uy * reach - vy * 16)
                half = ts.width(max(str(e.get('label') or '').split('\n'), key=len), s.font_for(), self.size - 1) / 2 + 3 if ux else 0
                lab = (cx + ux * (reach + half), cy + uy * (reach - 2) - (self.size if uy < 0 else 0) - (self.size * 0.35 if ux else 0))
            else:
                area = (x, y - h, x + w, y)
                p0, c1, c2, p3, lab = self._route(e, boxes, pairs, area)
                if e.get('label'):
                    busy = degree[e['a']] - degree[e['b']]
                    lean = 0.17 if busy >= 3 else -0.17 if busy <= -3 else 0.0
                    lab = self._free_spot(s, lab, (p0, c1, c2, p3), str(e['label']).split('\n'), taken, area, lean)
            path = c.beginPath()
            path.moveTo(*p0)
            path.curveTo(*c1, *c2, *p3)
            c.drawPath(path, stroke=1, fill=0)
            c.setDash()
            if e.get('arrow', True):
                _arrowhead(c, p3, math.atan2(p3[1] - c2[1], p3[0] - c2[0]))
            if e.get('label'):
                grow = self._side(e, sides) if e['a'] == e['b'] else 'centre'
                labels.append((lab, str(e['label']).split('\n'), e.get('color') or hexstr(s.t['accent']), grow))
                taken.append(self._label_box(s, lab, labels[-1][1], grow)[:4])
        for lab, lines, ink, grow in labels:                            # labels last, so no later edge is drawn over one
            self._label(s, lab, lines, ink, grow)
        for n, (cx, cy, hw, hh, shape) in boxes.items():                # entry arrows of start states
            side = self.nodes[n].get('start')
            if side:
                ux, uy = self.SIDES[side]
                r = hh if uy else hw
                tip = (cx + ux * r, cy + uy * r)
                tail = (tip[0] + ux * 22, tip[1] + uy * 22)
                c.setStrokeColor(col(s.body))
                c.setFillColor(col(s.body))
                c.line(*tail, *tip)
                _arrowhead(c, tip, math.atan2(tip[1] - tail[1], tip[0] - tail[0]))
        for n, (cx, cy, hw, hh, shape) in boxes.items():
            nd = self.nodes[n]
            fill = nd.get('fill') or s.ground                # the deck's own boxes sit on its background, outlined in its accent
            c.setStrokeColor(col(readable(hexstr(s.t['bcolor']), fill)))
            c.setFillColor(col(fill))
            c.setLineWidth(1)
            if shape == 'box':
                c.rect(cx - hw, cy - hh, 2 * hw, 2 * hh, stroke=1, fill=1)
                if nd.get('double'):
                    c.rect(cx - hw + 3, cy - hh + 3, 2 * hw - 6, 2 * hh - 6, stroke=1, fill=0)
            elif shape == 'round':
                c.roundRect(cx - hw, cy - hh, 2 * hw, 2 * hh, min(hh, 10), stroke=1, fill=1)
            elif shape in ('circle', 'ellipse'):
                c.ellipse(cx - hw, cy - hh, cx + hw, cy + hh, stroke=1, fill=1)
                if nd.get('double'):
                    c.ellipse(cx - hw + 3, cy - hh + 3, cx + hw - 3, cy + hh - 3, stroke=1, fill=0)
            elif shape == 'diamond':
                p = c.beginPath()
                p.moveTo(cx, cy + hh)
                p.lineTo(cx + hw, cy)
                p.lineTo(cx, cy - hh)
                p.lineTo(cx - hw, cy)
                p.close()
                c.drawPath(p, stroke=1, fill=1)
            lines = str(nd.get('text', n if self.auto else '')).split('\n')
            ink, font = readable(nd.get('color') or s.body, fill), s.font_for(bold=nd.get('bold', False))
            top = cy + (len(lines) - 1) * self.size * 0.62
            for i, line in enumerate(lines):
                s.write(cx, top - i * self.size * 1.25 - self.size * 0.35, line, font, self.size, ink, 'c')
        return self.height(s, w)


def _bezier(curve, t):
    """The point at t (0 to 1) along a cubic Bézier curve (start, control 1, control 2, end)."""
    p0, c1, c2, p3 = curve[:4]
    u = 1 - t
    return tuple(u ** 3 * p0[i] + 3 * u * u * t * c1[i] + 3 * u * t * t * c2[i] + t ** 3 * p3[i] for i in (0, 1))


def _arrowhead(c, tip, ang):
    head = c.beginPath()
    head.moveTo(*tip)
    head.lineTo(tip[0] - 8 * math.cos(ang - 0.35), tip[1] - 8 * math.sin(ang - 0.35))
    head.lineTo(tip[0] - 8 * math.cos(ang + 0.35), tip[1] - 8 * math.sin(ang + 0.35))
    head.close()
    c.drawPath(head, stroke=0, fill=1)


# ---------------------------------------------------------------------------------------------------- 4. page flow

DIAGRAM_TEXT = 0.72   # a diagram's text size as a share of the deck's body size
SHRINK = 0.75         # an element that cannot split and misses the room left by at most this share is scaled into it
LEAD_IN = 80          # points: short paragraphs between a heading and a figure belong with both


def _scales(queue, i=0):
    """Whether element i may be scaled into the room left on a slide that already holds something. A line of text with more to come
    goes to the next slide instead: scaled, it would stand out among its neighbours (one option of a list smaller than the others)."""
    return not isinstance(queue[i], Text) or i + 1 == len(queue) or isinstance(queue[i + 1], Break)


def _keeps(s, w, queue):
    """Whether the heading queue[0] may stay at the foot of this slide: what it heads must start here too. It heads the next
    element, or – when short paragraphs lead in to a figure, table or code – those paragraphs and that element together."""
    h, i = queue[0].height(s, w), 1
    lead = 0.0
    while i < len(queue) and isinstance(queue[i], Text) and not _heading(queue[i]) and lead + queue[i].height(s, w) <= LEAD_IN:
        lead += queue[i].height(s, w)
        i += 1
    if i >= len(queue) or isinstance(queue[i], Break) or isinstance(queue[i], Text) or i == 1:
        i, lead = 1, 0.0                                 # no figure after a short lead-in: the heading keeps with the next element
    if i >= len(queue) or isinstance(queue[i], Break):
        return True
    nxt, room = queue[i], s.room() - h - lead
    share = SHRINK if _scales(queue, i) else 1            # flow() scales a near fit into the room
    return nxt.height(s, w) * share <= room + 0.5 or nxt.split(s, w, room) is not None


def flow(c, tpl, title, elements, footer=(), footnote=None):
    """Lay the elements on as many slides as needed; slides after the first get ' (contd.)'. Returns the slide count.
    An element too tall for an empty slide that cannot split is scaled down to fit."""
    pages, queue, first = 0, list(elements), True
    while queue or first:
        s = Slide(c, tpl, title + ('' if first else ' (contd.)'), footer, footnote)
        s.frame()
        w, placed = s.x1 - s.x0, 0
        while queue:
            e = queue[0]
            if isinstance(e, Break):
                queue.pop(0)
                if placed:
                    break
                continue
            h = e.height(s, w)
            if placed and _heading(e) and not _keeps(s, w, queue):
                break                                    # a heading at the foot of a slide moves on with what it heads
            if h <= s.room() + 0.5:
                s.y -= e.draw(s, s.x0, s.y, w)
                queue.pop(0)
                placed += 1
                continue
            parts = e.split(s, w, s.room())
            if parts:
                s.y -= parts[0].draw(s, s.x0, s.y, w)
                queue[0] = parts[1]
            elif placed == 0 or _scales(queue) and s.room() / h >= SHRINK:   # alone on its slide, or only a little too tall: scaled down to fit here
                k = s.room() / h
                c.saveState()
                c.translate(s.x0, s.y)
                c.scale(k, k)
                e.draw(s, 0, 0, w / k)
                c.restoreState()
                queue.pop(0)
            break
        c.showPage()
        pages += 1
        first = False
    return pages
