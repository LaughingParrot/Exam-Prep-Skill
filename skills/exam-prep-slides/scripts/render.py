"""Inserted slides (solve pages, idea slides, the legend) drawn in the look of the original slide they follow.

1. Templates   A template is a dict describing a look; positions are PDF points from the slide's top-left.
                 page (w, h) | background '#RRGGBB' or None, background_image path or None | rects [(x, top, w, h, '#RRGGBB')] bands
                 images [(png, x, top, w, h)] logos | tfont tbold titalic tsize tcolor talign ttop tx  title (ttop = top of its text)
                 font size body  body text | bullet bcolor bullet2 b2color  bullets of level 0 and 1 | content_top margin_l margin_r
                 accent  colour of element titles | table dict(font, size, color, header_fill, grid)
               from_map() measures one from the slide map, register_template() adds one by hand, sized() fits one to a page size.
2. Slide       one inserted page: frame (background, bands, title, source footer lines, footnote), then content in LOGICAL points
               (the page is scaled to a height of 540, so sizes mean the same on 4:3, 16:9 or larger exports).
3. Elements    Text Note Gap Break Code Table Columns Diagram. Each has height(s, w) and draw(s, x, y, w) -> height used; Code and
               Table also split(s, w, room) -> (part, rest) to continue on the next slide.
4. flow()      lays a list of elements over as many slides as needed.
"""
import math
from collections import Counter
import os

from reportlab.lib.colors import Color, HexColor, black
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph

import typeset as ts
from base import UserError

LOGICAL_H = 540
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
    it is wrapped in: an equation wider than that is scaled down to fit, the line height grows to the tallest equation, and the
    first line gets room above it for an equation that rises higher than the font."""

    def __init__(self, text, font, size, color, align=TA_LEFT, indent=0):
        self.source = (text, font, size, hexstr(color), align, indent)
        self._layout(None)

    def _layout(self, room):
        text, font, size, color, align, indent = self.source
        self.room = room
        lead = max(size * 1.22, ts.tallest(text, size, room) + 3)
        style = ParagraphStyle('p', fontName=font, fontSize=size, leading=lead, textColor=col(color), alignment=align, leftIndent=indent)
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
    content_top=95, margin_l=40, margin_r=40, accent='#1F3864', table=DEFAULT_TABLE,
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
                              rects=[(x * sx, y * sy, w * sx, h * sy, c) for x, y, w, h, c in t['rects']],
                              images=[(p, x * sx, y * sy, w * sx, h * sy) for p, x, y, w, h in t['images']])
    return key


def _nearest(smap, n, test, reach=40):
    """The record of the slide closest to n (n itself first) for which test(record) is true, or None."""
    for d in range(reach + 1):
        for k in (n - d, n + d) if d else (n,):
            if 1 <= k <= smap.n and test(smap.page(k)):
                return smap.page(k)
    return None


def _render(pdf_path, page_no, dpi):
    import pdfplumber
    with pdfplumber.open(pdf_path) as doc:
        return doc.pages[page_no - 1].to_image(resolution=dpi).original.convert('RGB')


def _background(pdf_path, p, tmp):
    """(solid colour or None, background picture path or None) of a slide."""
    img = _render(pdf_path, p['page'], 36)
    w, h = img.size
    border = [img.getpixel((x, y)) for x in range(0, w, 3) for y in (int(h * 0.5), h - 2)] + [img.getpixel((x, y)) for y in range(0, h, 3) for x in (1, w - 2)]
    common, count = max(((c, border.count(c)) for c in set(border)), key=lambda x: x[1])
    if count / len(border) > 0.6:
        hexc = '#%02X%02X%02X' % common
        return (None if hexc in ('#FFFFFF', '#FEFEFE') else hexc), None
    if any((i['x1'] - i['x0']) * (i['bottom'] - i['top']) > 0.6 * p['w'] * p['h'] for i in p['images']):
        from pypdf import PdfReader                  # a full-slide picture: take the embedded image itself
        imgs = PdfReader(pdf_path).pages[p['page'] - 1].images
        if imgs:
            best = max(imgs, key=lambda i: len(i.data))
            path = os.path.join(tmp, f'bg_{p["page"]}{os.path.splitext(best.name)[1] or ".png"}')
            with open(path, 'wb') as fh:
                fh.write(best.data)
            return None, path
    return '#%02X%02X%02X' % common, None


def _decor(pdf_path, p, tmp, background):
    """Bands and logos near the top and bottom edges, which slides of one look repeat."""
    rects, images = [], []
    top_band, bottom_band = p['h'] * 0.25, p['h'] * 0.85
    for r in p['rects']:
        w, h = r['x1'] - r['x0'], r['bottom'] - r['top']
        if r['fill'] and r['fill'] != background and w * h <= 0.5 * p['w'] * p['h'] and (r['bottom'] <= top_band or r['top'] >= bottom_band):
            rects.append((r['x0'], r['top'], w, h, r['fill']))
    small = [i for i in p['images'] if (i['x1'] - i['x0']) * (i['bottom'] - i['top']) < 0.25 * p['w'] * p['h'] and (i['bottom'] <= top_band or i['top'] >= bottom_band)]
    if small:
        dpi = 200
        img, k = _render(pdf_path, p['page'], dpi), dpi / 72
        for j, i in enumerate(small):
            path = os.path.join(tmp, f'logo_{p["page"]}_{j}.png')
            img.crop((int(i['x0'] * k), int(i['top'] * k), int(i['x1'] * k), int(i['bottom'] * k))).save(path)
            images.append((path, i['x0'], i['top'], i['x1'] - i['x0'], i['bottom'] - i['top']))
    return rects, images


def _table_style(smap, n):
    """Style of the table on the nearest slide that has one (the defaults if the deck has none)."""
    p = _nearest(smap, n, lambda q: q['tables'])
    style = dict(DEFAULT_TABLE)
    if not p:
        return style
    t = p['tables'][0]
    inside = [l for l in p['lines'] if l['top'] >= t['top'] - 1 and l['bottom'] <= t['bottom'] + 1]
    if inside:
        style.update(font=inside[0]['font'], size=inside[0]['size'], color=inside[-1]['color'])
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
    return _nearest(smap, n, lambda q: q['source'] == 'text' and test(q)) or _nearest(smap, n, test)


def from_map(smap, n, tmp):
    """Template copying slide n's look; anything slide n lacks comes from the nearest slide that has it. Crops go to tmp."""
    name = f'auto:{n}'
    if name in TEMPLATES:
        return name
    p = smap.page(n)
    titled = lambda q: q['title'] and q['title']['size']
    tsrc = _measured(smap, n, lambda q: titled(q) and (q is p or q['kind'] == 'content'))
    bsrc = _measured(smap, n, lambda q: _prose(q) and q['bullets']) or _measured(smap, n, _prose)     # bulleted text, not diagram labels
    look = dict(page=(p['w'], p['h']))
    if tsrc:
        t = tsrc['title']
        look.update(tfont=t['font'], tbold=t['bold'], titalic=t['italic'], tsize=t['size'], tcolor=t['color'], talign=t['align'], ttop=t['top'], tx=t['x0'])
    if bsrc:
        prose = _prose(bsrc)
        weight = Counter()
        for l in prose:
            weight[(l['font'], l['size'], l['color'])] += len(l['text'])
        font, size, colour = weight.most_common(1)[0][0]
        left = min(l['x0'] for l in prose)
        look.update(font=font, size=size, body=colour, content_top=min(l['top'] for l in prose), margin_l=max(14, left - 4), margin_r=max(14, left - 4))
    elif tsrc:
        look['content_top'] = tsrc['title']['bottom'] + p['h'] * 0.06
    for level, char, colour in ((0, 'bullet', 'bcolor'), (1, 'bullet2', 'b2color')):
        src = _measured(smap, n, lambda q: any(b['level'] == level for b in q['bullets']))
        if src:
            b = next(b for b in src['bullets'] if b['level'] == level)
            look.update({char: b['char'], colour: b['color'] or look.get('body', '#000000')})
    bg, bg_img = _background(smap.pdf, p, tmp)
    rects, images = _decor(smap.pdf, p if p['source'] == 'text' else (_measured(smap, n, lambda q: True)), tmp, bg)   # a picture slide has no drawn bands
    accent = look.get('tcolor', '#1F3864')
    if accent in ('#000000', '#FFFFFF') and rects:
        accent = rects[0][4]
    look.update(background=bg, background_image=bg_img, rects=rects, images=images, accent=accent, table=_table_style(smap, n))
    return register_template(name, **look)


def describe(name):
    """One line describing a template, for scan.py --style."""
    t = TEMPLATES[name]
    return (f'title {t["tfont"]} {t["tsize"]:g}pt {t["tcolor"]} bold={t["tbold"]} align={t["talign"]} top={t["ttop"]:g} | body {t["font"]} {t["size"]:g}pt {t["body"]} | '
            f'bullets {t["bullet"]} {t["bcolor"]} / {t["bullet2"]} {t["b2color"]} | background {t["background_image"] or t["background"]} | '
            f'{len(t["rects"])} bands, {len(t["images"])} logos | table {t["table"]}')


# ---------------------------------------------------------------------------------------------------- 2. the slide

class Slide:
    """One inserted slide. After frame() content is drawn in logical points: x from 0 to w_logical, y from 540 (top) down;
    x0 / x1 bound the content, y is the next free line and ybot the lowest one (above the footer)."""

    def __init__(self, c, tpl, title, footer=(), footnote=None):
        self.c, self.t = c, TEMPLATES[tpl]
        self.title, self.footer, self.footnote = title, list(footer), footnote
        self.W, self.H = self.t['page']
        self.k = self.H / LOGICAL_H
        self.w_logical = self.W / self.k
        self.x0 = self.t['margin_l'] / self.k
        self.x1 = self.w_logical - self.t['margin_r'] / self.k
        self.y = LOGICAL_H - self.t['content_top'] / self.k
        self.font, self.body = self.t['font'], self.t['body']
        # the colour behind the content: the fill, or for a picture background the opposite of the body text that reads on it
        self.ground = self.t['background'] or (('#000000' if _luminance(self.body) > 0.5 else '#FFFFFF') if self.t['background_image'] else '#FFFFFF')
        self.size = max(MIN_BODY, min(MAX_BODY, self.t['size'] / self.k))
        self.ybot = 0

    def font_for(self, bold=False, italic=False):
        return ts.styled(self.font, bold, italic)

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
        size = fit(self.title, font, t['tsize'], W - left - t['margin_r'], smallest=14 * k)
        base = H - (t['ttop'] + t['tsize'] * 0.5) - size * 0.35
        tw = ts.width(self.title, font, size)
        tx = W / 2 - tw / 2 if t['talign'] == 'c' else (W - t['margin_r'] - tw if t['talign'] == 'r' else left)
        c.setFillColor(col(t['tcolor']))
        ts.draw(c, tx, base, self.title, font, size, hexstr(t['tcolor']))

        # footer lines (sources), bottom-up, just above any bottom band copied from the deck; the footnote above them
        bottom = [top for _, top, _, _, _ in t['rects'] if top > H * 0.85] + [top for _, _, top, _, _ in t['images'] if top > H * 0.85]
        y = (H - min(bottom) + 3) if bottom else 8 * k
        fs, room, ink = FOOTER_SIZE * k, W - 60 * k, readable(FOOTER_INK, self.ground, 4.5)
        c.setFillColor(col(ink))
        for line in reversed(self.footer):
            ts.draw(c, 30 * k, y, clip(line, 'Sans', fs, room), 'Sans', fs, ink)
            y += fs * 1.3
        if self.footnote:
            y += 2 * k
            ts.draw(c, 30 * k, y, clip(self.footnote, 'Sans-I', fs, room), 'Sans-I', fs, ink)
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
    def height(self, s, w):
        raise NotImplementedError

    def draw(self, s, x, y, w):
        raise NotImplementedError

    def split(self, s, w, room):
        return None


class Text(El):
    """A paragraph. size=None uses the deck's body size. bullet=True draws the deck's bullet of level lvl (0 or 1).
    ai=True marks a line completed by AI (it ends with a superscript *)."""

    def __init__(self, text, size=None, bold=False, italic=False, color=None, bullet=False, lvl=0, indent=0, after=4, align='l', ai=False):
        self.text = text + ('<super>*</super>' if ai else '')
        self.size, self.bold, self.italic, self.color, self.bullet, self.lvl = size, bold, italic, color, bullet, lvl
        self.indent, self.after, self.align, self.ai = indent, after, align, ai

    def _para(self, s):
        left = self.indent + self.lvl * 24 + (20 if self.bullet else 0)
        return P(self.text, s.font_for(self.bold, self.italic), self.size or s.size, self.color or s.body, TA_CENTER if self.align == 'c' else TA_LEFT, left)

    def height(self, s, w):
        return self._para(s).wrap(w, 10000)[1] + self.after

    def draw(self, s, x, y, w):
        p = self._para(s)
        h = p.wrap(w, 10000)[1]
        p.drawOn(s.c, x, y - h)
        if self.bullet:
            first = self.lvl == 0
            ch = s.t['bullet'] if first else s.t['bullet2']
            size = self.size or s.size
            ink = s.t['bcolor'] if first else s.t['b2color']
            s.c.setFillColor(col(ink))
            ts.draw(s.c, x + self.indent + self.lvl * 24 + 2, y - size * 0.95, ch, 'Sans', size * (0.7 if ch in '●■' else 1), ink)
        return h + self.after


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
      colw      column widths (logical points)               boldrows rows in bold; firstcol_bold bold first column
      title     caption above the table                      a cell starting with ! is drawn in red (a key value or a slip)
    Font and colours follow the deck's own tables."""
    AFTER = 14          # space below the grid: a following line of formulas rises above its text

    def __init__(self, rows, size=14, header=1, spans=None, fills=None, colw=None, boldrows=(), firstcol_bold=False, title=None, align='c', maxw=None, rowh=None):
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
        if not (isinstance(header, int) and 0 <= header <= n):
            raise UserError(f'Table: header must be the number of header rows (0-{n}), got {header!r}')
        self.size, self.header, self.spans, self.fills, self.colw = size, header, dict(spans or {}), dict(fills or {}), colw
        self.boldrows, self.fcb, self.title, self.align, self.maxw, self.rowh = set(boldrows), firstcol_bold, title, align, maxw, rowh

    def _copy(self, rows, fills, boldrows, spans, title):
        return Table(rows, self.size, self.header, spans, fills, self.colw, boldrows, self.fcb, title, self.align, self.maxw, self.rowh)

    def _covered(self):
        out = set()
        for (r, c), (nr, nc) in self.spans.items():
            out |= {(r + i, c + j) for i in range(nr) for j in range(nc)} - {(r, c)}
        return out

    def _font(self, s, bold):
        return ts.styled(s.t['table']['font'] or s.font, bold)

    def _layout(self, s, w):
        """(font size, column widths) for the available width."""
        if self.colw:
            return self.size, list(self.colw)
        ws, font = [24.0] * len(self.rows[0]), self._font(s, True)
        for r, row in enumerate(self.rows):
            for i, v in enumerate(row):
                if self.spans.get((r, i), (1, 1))[1] == 1:
                    ws[i] = max(ws[i], ts.width(v.lstrip('!'), font, self.size) + 12)
        limit = self.maxw or w
        if sum(ws) <= limit:
            return self.size, ws
        k = limit / sum(ws)
        return max(8, self.size * k), [x * k for x in ws]

    def _cap(self, s, w):
        """Room for the caption: its line, and a gap clear of its descenders above the grid."""
        return self._layout(s, w)[0] + 11 if self.title else 0

    def _rh(self, s, w):
        return self.rowh or self._layout(s, w)[0] * 1.55

    def height(self, s, w):
        return len(self.rows) * self._rh(s, w) + self.AFTER + self._cap(s, w)

    def split(self, s, w, room):
        n = int((room - self.AFTER - self._cap(s, w)) / self._rh(s, w))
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
        fs, ws = self._layout(s, w)
        rh = self._rh(s, w)
        x0 = x + (w - sum(ws)) / 2 if self.align == 'c' else x
        if self.title:
            accent = readable(hexstr(s.t['accent']), s.ground)
            c.setFillColor(col(accent))
            ts.draw(c, x0, y - fs - 1, self.title, s.font_for(bold=True), fs + 1, accent)
            y -= self._cap(s, w)
        covered, lefts = self._covered(), [x0 + sum(ws[:i]) for i in range(len(ws))]
        for r, row in enumerate(self.rows):
            for i, v in enumerate(row):
                if (r, i) in covered:
                    continue
                nr, nc = self.spans.get((r, i), (1, 1))
                cw, ch, cx, top = sum(ws[i:i + nc]), rh * nr, lefts[i], y - r * rh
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
                font = self._font(s, r < self.header or r in self.boldrows or (self.fcb and i == 0))
                text, ink = (v[1:], '#C00000') if v.startswith('!') else (v, style['color'])
                ink = readable(ink, ground)
                size = fit(text, font, fs, cw - 4)
                c.setFillColor(col(ink))
                ts.draw(c, cx + cw / 2, top - ch / 2 - size * 0.35, text, font, size, ink, 'c')
        return self.height(s, w)


class Columns(El):
    """Two columns of elements side by side; split = the left column's share of the width."""

    def __init__(self, left, right, split=0.5, gap=14):
        self.left, self.right, self.share, self.gap = left, right, split, gap

    def _ws(self, w):
        return w * self.share - self.gap / 2, w * (1 - self.share) - self.gap / 2

    def height(self, s, w):
        a, b = self._ws(w)
        return max(sum(e.height(s, a) for e in self.left), sum(e.height(s, b) for e in self.right))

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
    """Boxes and arrows: flowcharts, trees, graphs, timelines, cycles.
      nodes  {id: dict(at=(x, y), text='...', shape='box'|'round'|'circle'|'diamond'|'ellipse'|'none', w=, h=, fill='#hex', bold=False)}
             at = centre, from 0 to 1 across and down the diagram's area; text='' stays blank, as in the source
      edges  [(a, b)] or [(a, b, label)] or dict(a=, b=, label=, dashed=False, color=)
      h      height in logical points; it must contain every node.  size  text size.  title  caption above."""

    SHAPES = ('box', 'round', 'circle', 'diamond', 'ellipse', 'none')

    def __init__(self, nodes, edges=(), h=200, size=11, title=None):
        if not (isinstance(nodes, dict) and nodes):
            raise UserError('Diagram: nodes must be a non-empty {id: dict(at=(x, y), text=...)}')
        for n, nd in nodes.items():
            at = nd.get('at') if isinstance(nd, dict) else None
            if not (isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in at)):
                raise UserError(f'Diagram: node {n!r} needs at=(x, y) with x and y from 0 to 1, got {at!r}')
            if nd.get('shape', 'box') not in self.SHAPES:
                raise UserError(f'Diagram: node {n!r}: shape must be one of {self.SHAPES}, got {nd.get("shape")!r}')
        self.nodes, self.h, self.size, self.title = nodes, h, size, title
        self.edges = []
        for e in edges:
            e = e if isinstance(e, dict) else dict(a=e[0], b=e[1], label=e[2] if len(e) > 2 else '') if isinstance(e, (list, tuple)) and len(e) >= 2 else None
            if e is None or e.get('a') not in nodes or e.get('b') not in nodes:
                raise UserError(f'Diagram: an edge must join two declared nodes ({", ".join(map(repr, nodes))}), got {e!r}')
            self.edges.append(e)

    def height(self, s, w):
        return self.h + 6 + (self.size + 14 if self.title else 0)

    def _box(self, s, n, x, y, w):
        """(centre x, centre y, half width, half height, shape) of a node."""
        nd = self.nodes[n]
        lines = str(nd.get('text', '')).split('\n')
        cx, cy, shape = x + nd['at'][0] * w, y - nd['at'][1] * self.h, nd.get('shape', 'box')
        bw = nd.get('w') or max(36, max(ts.width(t, s.font_for(), self.size) for t in lines) + 16)
        bh = nd.get('h') or max(24, len(lines) * self.size * 1.25 + 10)
        if shape == 'diamond':
            bw, bh = nd.get('w') or bw * 1.5, nd.get('h') or bh * 1.6
        if shape == 'circle':
            bw = bh = max(bw, bh)
        return cx, cy, bw / 2, bh / 2, shape

    SLACK = 4           # points a box may pass the area's edge or touch another box

    def _fits(self, boxes, x, y, w):
        """Every box inside the diagram's area and clear of the others; build.py --check reports this with the config line."""
        k = self.SLACK
        for n, (cx, cy, hw, hh, _) in boxes.items():
            if cx - hw < x - k or cx + hw > x + w + k or cy + hh > y + k or cy - hh < y - self.h - k:
                raise UserError(f'Diagram: node {n!r} does not fit in the diagram ({w:.0f} x {self.h:.0f} pt): move it inward, shorten its text '
                                f'(a line break is \\n), or raise h')
        ids = list(boxes)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                (ax, ay, aw, ah, _), (bx, by, bw, bh, _) = boxes[a], boxes[b]
                if abs(ax - bx) < aw + bw - k and abs(ay - by) < ah + bh - k:
                    raise UserError(f'Diagram: nodes {a!r} and {b!r} overlap: move them apart, or shorten their text (a line break is \\n)')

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

    def draw(self, s, x, y, w):
        c = s.c
        if self.title:
            accent = readable(hexstr(s.t['accent']), s.ground)
            c.setFillColor(col(accent))
            ts.draw(c, x, y - self.size - 2, self.title, s.font_for(bold=True), self.size + 2, accent)
            y -= self.size + 14
        boxes = {n: self._box(s, n, x, y, w) for n in self.nodes}
        self._fits(boxes, x, y, w)
        for e in self.edges:
            a, b = boxes[e['a']], boxes[e['b']]
            (x1, y1), (x2, y2) = self._edge_point(a, b[:2]), self._edge_point(b, a[:2])
            ink = e.get('color') or s.body
            c.setStrokeColor(col(ink))
            c.setFillColor(col(ink))
            c.setLineWidth(1)
            c.setDash(4, 3) if e.get('dashed') else c.setDash()
            c.line(x1, y1, x2, y2)
            c.setDash()
            ang = math.atan2(y2 - y1, x2 - x1)
            head = c.beginPath()
            head.moveTo(x2, y2)
            head.lineTo(x2 - 8 * math.cos(ang - 0.35), y2 - 8 * math.sin(ang - 0.35))
            head.lineTo(x2 - 8 * math.cos(ang + 0.35), y2 - 8 * math.sin(ang + 0.35))
            head.close()
            c.drawPath(head, stroke=0, fill=1)
            if e.get('label'):
                mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                lw = ts.width(e['label'], s.font_for(), self.size - 1)
                c.setFillColor(col(s.ground))
                c.rect(mx - lw / 2 - 2, my - 4, lw + 4, self.size + 1, stroke=0, fill=1)
                ink = readable(ink, s.ground)
                c.setFillColor(col(ink))
                ts.draw(c, mx, my - 1, e['label'], s.font_for(), self.size - 1, hexstr(ink), 'c')
        for n, (cx, cy, hw, hh, shape) in boxes.items():
            nd = self.nodes[n]
            fill = nd.get('fill') or s.ground                # the deck's own boxes sit on its background, outlined in its accent
            c.setStrokeColor(col(readable(hexstr(s.t['bcolor']), fill)))
            c.setFillColor(col(fill))
            c.setLineWidth(1)
            if shape == 'box':
                c.rect(cx - hw, cy - hh, 2 * hw, 2 * hh, stroke=1, fill=1)
            elif shape == 'round':
                c.roundRect(cx - hw, cy - hh, 2 * hw, 2 * hh, min(hh, 10), stroke=1, fill=1)
            elif shape in ('circle', 'ellipse'):
                c.ellipse(cx - hw, cy - hh, cx + hw, cy + hh, stroke=1, fill=1)
            elif shape == 'diamond':
                p = c.beginPath()
                p.moveTo(cx, cy + hh)
                p.lineTo(cx + hw, cy)
                p.lineTo(cx, cy - hh)
                p.lineTo(cx - hw, cy)
                p.close()
                c.drawPath(p, stroke=1, fill=1)
            lines = str(nd.get('text', '')).split('\n')
            ink, font = readable(nd.get('color') or s.body, fill), s.font_for(bold=nd.get('bold', False))
            c.setFillColor(col(ink))
            top = cy + (len(lines) - 1) * self.size * 0.62
            for i, line in enumerate(lines):
                ts.draw(c, cx, top - i * self.size * 1.25 - self.size * 0.35, line, font, self.size, ink, 'c')
        return self.height(s, w)


# ---------------------------------------------------------------------------------------------------- 4. page flow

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
            if h <= s.room() + 0.5:
                s.y -= e.draw(s, s.x0, s.y, w)
                queue.pop(0)
                placed += 1
                continue
            parts = e.split(s, w, s.room())
            if parts:
                s.y -= parts[0].draw(s, s.x0, s.y, w)
                queue[0] = parts[1]
            elif placed == 0:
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
