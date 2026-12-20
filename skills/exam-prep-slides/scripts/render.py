"""Draw inserted slides (solve pages and idea slides) in the look of the slides around them.

A slide is drawn in two layers:
  1. the frame, in real page points: background, copied bands and logos, the title, the small source footer;
  2. the content, in LOGICAL points: the page is scaled so its height is always 540, so element sizes mean the same
     on 4:3 (720x540), 16:9 (960x540) or any larger export (e.g. 1280x720).

Elements (all have height(s, w), draw(s, x, y, w) -> height used, and optionally split(s, w, room) -> (a, b)):
  Text  Note  Gap  Code  Table  Row  Diagram          (OS-specific diagrams live in elements_os.py)
flow() lays a list of elements over as many slides as needed.
"""
import math

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph

from fonts import SPECIAL, fix, styled
from templates import TEMPLATES, register_template   # noqa: F401  (register_template re-exported for configs)

LOGICAL_H = 540
NOTE_INK, NOTE_FILL, NOTE_EDGE = '#B45F06', '#FFF6EA', '#F0C28A'
FOOTER_INK = '#6B6B6B'
MIN_BODY, MAX_BODY = 14, 20        # body text of inserted slides stays readable and dense enough for solutions


def col(c):
    """Colour from '#RRGGBB', a ReportLab colour or None (-> black)."""
    if c is None:
        return black
    return c if isinstance(c, Color) else HexColor(c)


def P(text, font, size, color, lead=None, align=TA_LEFT, indent=0, first=0):
    """A wrapped paragraph (ReportLab mini-markup allowed: <b>, <i>, <super>, <font color=...>)."""
    style = ParagraphStyle('p', fontName=font, fontSize=size, leading=lead or size * 1.22, textColor=col(color),
                           alignment=align, leftIndent=indent, firstLineIndent=first)
    return Paragraph(fix(text), style)


def fit(text, font, size, width, smallest=6):
    """Largest size <= size at which text fits in width."""
    while pdfmetrics.stringWidth(text, font, size) > width and size > smallest:
        size -= 0.5
    return size


# ---------------------------------------------------------------------------------------------------- the slide

class Slide:
    """One inserted slide. After frame(), content is drawn in logical points: x from 0 to self.w_logical,
    y from 540 (top) down; self.x0/x1 bound the content and self.y is the next free line."""

    def __init__(self, c, tpl, title, footer, footnote=None):
        self.c, self.tpl, self.t = c, tpl, TEMPLATES[tpl]
        self.title, self.footer, self.footnote = title, footer, footnote
        self.W, self.H = self.t['page']
        self.k = self.H / LOGICAL_H                     # real points per logical point
        self.w_logical = self.W / self.k
        self.x0 = self.t['margin_l'] / self.k
        self.x1 = self.w_logical - self.t['margin_r'] / self.k
        self.y = LOGICAL_H - self.t['content_top'] / self.k
        self.font = self.t['font']
        self.body = self.t['body']
        self.size = max(MIN_BODY, min(MAX_BODY, self.t['size'] / self.k))
        self.ybot = 0                                   # set by frame()

    def font_for(self, bold=False, italic=False, family=None):
        return styled(family or self.font, bold, italic)

    def frame(self):
        c, t, W, H = self.c, self.t, self.W, self.H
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

        # title: keep its vertical centre, shrink it until it fits the width
        font = styled(t['tfont'], t['tbold'], t['titalic'])
        left = t.get('tx') or t['margin_l']
        size = fit(self.title, font, t['tsize'], W - left - t['margin_r'], smallest=14 * self.k)
        base = H - (t['ttop'] + t['tsize'] * 0.5) - size * 0.35
        c.setFillColor(col(t['tcolor']))
        c.setFont(font, size)
        if t['talign'] == 'c':
            c.drawCentredString(W / 2, base, self.title)
        elif t['talign'] == 'r':
            c.drawRightString(W - t['margin_r'], base, self.title)
        else:
            c.drawString(left, base, self.title)

        # source footer, just above any bottom band copied from the deck
        bottom_decor = [top for _, top, _, _, _ in t['rects'] if top > H * 0.85] + \
                       [top for _, _, top, _, _ in t['images'] if top > H * 0.85]
        fy = (H - min(bottom_decor) + 3) if bottom_decor else 8 * self.k
        fsize = 7.5 * self.k
        c.setFont('Sans', fsize)
        c.setFillColor(col(FOOTER_INK))
        txt = self.footer
        while pdfmetrics.stringWidth(txt, 'Sans', fsize) > W - 60 * self.k and len(txt) > 10:
            txt = txt[:-2]
        c.drawString(30 * self.k, fy, txt)
        top_of_footer = fy + fsize + 4 * self.k
        if self.footnote:
            c.setStrokeColor(col('#9A9A9A'))
            c.setLineWidth(0.4)
            c.line(30 * self.k, fy + 21 * self.k, 140 * self.k, fy + 21 * self.k)
            c.setFont('Sans-I', fsize)
            c.drawString(30 * self.k, fy + 12 * self.k, self.footnote)
            top_of_footer = fy + 24 * self.k
        self.ybot = top_of_footer / self.k + 6

        c.scale(self.k, self.k)                       # from here on: logical points

    def room(self):
        return self.y - self.ybot


# ---------------------------------------------------------------------------------------------------- elements

class El:
    def height(self, s, w):
        raise NotImplementedError

    def draw(self, s, x, y, w):
        raise NotImplementedError

    def split(self, s, w, room):
        return None


class Text(El):
    """A paragraph. size=None uses the deck's body size; bullet=True draws the deck's bullet (level lvl 0 or 1)."""

    def __init__(self, text, size=None, bold=False, color=None, italic=False, indent=0, bullet=None, lvl=0, after=4,
                 align='l'):
        self.text, self.size, self.bold, self.color, self.italic = text, size, bold, color, italic
        self.indent, self.bullet, self.lvl, self.after, self.align = indent, bullet, lvl, after, align

    def _size(self, s):
        return self.size or s.size

    def _para(self, s):
        left = self.indent + self.lvl * 24 + (20 if self.bullet else 0)
        return P(self.text, s.font_for(self.bold, self.italic), self._size(s), self.color or s.body, indent=left,
                 align=TA_CENTER if self.align == 'c' else TA_LEFT)

    def height(self, s, w):
        return self._para(s).wrap(w, 10000)[1] + self.after

    def draw(self, s, x, y, w):
        p = self._para(s)
        h = p.wrap(w, 10000)[1]
        p.drawOn(s.c, x, y - h)
        if self.bullet:
            first = self.lvl == 0
            ch = s.t['bullet'] if first else s.t['bullet2']
            size = self._size(s) * (0.7 if ch in '●■' else 1)
            font = 'DV' if ch in SPECIAL or ord(ch) > 0x2000 else 'Sans'
            s.c.setFillColor(col(s.t['bcolor'] if first else s.t['b2color']))
            s.c.setFont(font, size)
            s.c.drawString(x + self.indent + self.lvl * 24 + 2, y - self._size(s) * 0.95, ch)
        return h + self.after


class Note(El):
    """Concise side note (▸) for a missing step or a slip, in a soft orange box."""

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
    def __init__(self, h=6):
        self.h = h

    def height(self, s, w):
        return self.h

    def draw(self, s, x, y, w):
        return self.h


class Code(El):
    """Monospaced lines (pseudo-code, traces). A line starting with ** is bold. cols > 1 flows lines into columns."""

    def __init__(self, text, size=13, cols=1, box=True):
        self.lines = text.strip('\n').split('\n')
        self.size, self.cols, self.box = size, cols, box

    def _lead(self):
        return self.size * 1.25

    def height(self, s, w):
        return math.ceil(len(self.lines) / self.cols) * self._lead() + 10

    def split(self, s, w, room):
        n = int((room - 10) / self._lead()) * self.cols
        if n < 3 * self.cols:
            return None
        part = lambda ls: Code('\n'.join(ls), self.size, self.cols, self.box)
        return part(self.lines[:n]), part(self.lines[n:])

    def draw(self, s, x, y, w):
        c, h = s.c, self.height(s, w)
        if self.box:
            c.setFillColor(col('#F7F7F7'))
            c.setStrokeColor(col('#D0D0D0'))
            c.setLineWidth(0.5)
            c.rect(x, y - h + 2, w, h - 2, stroke=1, fill=1)
        c.setFillColor(black)                         # the code box is always light
        per = math.ceil(len(self.lines) / self.cols)
        for i, line in enumerate(self.lines):
            column, row = divmod(i, per)
            bold = line.startswith('**')
            c.setFont('Mono-B' if bold else 'Mono', self.size)
            c.drawString(x + 8 + column * w / self.cols, y - 6 - (row + 1) * self._lead() + self.size * 0.25,
                         line[2:] if bold else line)
        return h


class Table(El):
    """A grid copied cell for cell from the question or answer (blank cells stay blank).
      rows       list of rows (lists of str / numbers / None)
      header     number of header rows (shaded, bold, repeated when the table continues on the next slide)
      spans      {(row, col): (n_rows, n_cols)} merged cells; the covered cells' values are ignored
      colw       column widths (logical points); default: fit the text
      fills      {(row, col): '#hex'} cell shading; (row, -1) shades the whole row
      boldrows   rows in bold;  firstcol_bold  bold first column
      '!text'    a cell starting with ! is drawn in red (a key value or a slip)
      Font and colours follow the deck's own tables (template 'table'), else the defaults."""

    def __init__(self, rows, size=14, header=1, colw=None, fills=None, boldrows=(), align='c', title=None, maxw=None,
                 firstcol_bold=False, rowh=None, spans=None):
        self.rows = [['' if v is None else str(v) for v in r] for r in rows]
        width = max(len(r) for r in self.rows)
        self.rows = [r + [''] * (width - len(r)) for r in self.rows]
        self.size, self.header, self.colw, self.fills = size, header, colw, dict(fills or {})
        self.boldrows, self.align, self.title, self.maxw = set(boldrows), align, title, maxw
        self.fcb, self.rowh, self.spans = firstcol_bold, rowh, dict(spans or {})

    def _copy(self, rows, fills, boldrows, spans, title):
        return Table(rows, self.size, self.header, self.colw, fills, boldrows, self.align, title, self.maxw, self.fcb,
                     self.rowh, spans)

    def _covered(self):
        """Cells hidden under a merged cell."""
        out = set()
        for (r, c), (nr, nc) in self.spans.items():
            out |= {(r + i, c + j) for i in range(nr) for j in range(nc)} - {(r, c)}
        return out

    def _font(self, s, bold):
        fam = s.t['table']['font'] or s.font
        return styled(fam, bold)

    def _natural(self, s):
        """Column widths that fit each column's text (merged cells left out)."""
        n = len(self.rows[0])
        ws = [24.0] * n
        font = self._font(s, True)
        for r, row in enumerate(self.rows):
            for i, v in enumerate(row):
                if (r, i) in self.spans and self.spans[(r, i)][1] > 1:
                    continue
                ws[i] = max(ws[i], pdfmetrics.stringWidth(v.lstrip('!'), font, self.size) + 12)
        return ws

    def _layout(self, s, w):
        """(font size, column widths) for the available width."""
        if self.colw:
            return self.size, list(self.colw)
        ws, limit = self._natural(s), self.maxw or w
        if sum(ws) <= limit:
            return self.size, ws
        k = limit / sum(ws)
        return max(8, self.size * k), [x * k for x in ws]

    def _rh(self, s, w):
        return self.rowh or self._layout(s, w)[0] * 1.55

    def _title_h(self):
        return 18 if self.title else 0

    def height(self, s, w):
        return len(self.rows) * self._rh(s, w) + 8 + self._title_h()

    def split(self, s, w, room):
        n = int((room - 8 - self._title_h()) / self._rh(s, w))
        crosses = lambda k: any(r < k < r + nr for (r, _), (nr, _) in self.spans.items())
        while n > self.header + 1 and crosses(n):
            n -= 1
        if n <= self.header + 1 or n >= len(self.rows):
            return None
        h = self.header
        top = self._copy(self.rows[:n], {k: v for k, v in self.fills.items() if k[0] < n},
                         [r for r in self.boldrows if r < n], {k: v for k, v in self.spans.items() if k[0] < n},
                         self.title)
        moved = lambda r: r - n + h
        fills = {k: v for k, v in self.fills.items() if k[0] < h}
        fills.update({(moved(r), c): v for (r, c), v in self.fills.items() if r >= n})
        spans = {k: v for k, v in self.spans.items() if k[0] < h}
        spans.update({(moved(r), c): v for (r, c), v in self.spans.items() if r >= n})
        rest = self._copy(self.rows[:h] + self.rows[n:], fills,
                          [r for r in self.boldrows if r < h] + [moved(r) for r in self.boldrows if r >= n], spans, None)
        return top, rest

    def draw(self, s, x, y, w):
        c, style = s.c, s.t['table']
        fs, ws = self._layout(s, w)
        rh = self._rh(s, w)
        x0 = x + (w - sum(ws)) / 2 if self.align == 'c' else x
        yy = y
        if self.title:
            c.setFont(s.font_for(bold=True), fs + 1)
            c.setFillColor(col(s.t['accent']))
            c.drawString(x0, yy - fs - 2, self.title)
            yy -= 18
        covered = self._covered()
        lefts = [x0 + sum(ws[:i]) for i in range(len(ws))]
        for r, row in enumerate(self.rows):
            for i, v in enumerate(row):
                if (r, i) in covered:
                    continue
                nr, nc = self.spans.get((r, i), (1, 1))
                cw, ch = sum(ws[i:i + nc]), rh * nr
                cx, top = lefts[i], yy - r * rh
                fill = self.fills.get((r, i)) or self.fills.get((r, -1)) or (style['header_fill'] if r < self.header else None)
                if fill:
                    c.setFillColor(col(fill))
                    c.rect(cx, top - ch, cw, ch, stroke=0, fill=1)
                c.setStrokeColor(col(style['grid']))
                c.setLineWidth(0.5)
                c.rect(cx, top - ch, cw, ch, stroke=1, fill=0)
                if not v:
                    continue
                bold = r < self.header or r in self.boldrows or (self.fcb and i == 0)
                font = ('DV-B' if bold else 'DV') if any(ch_ in SPECIAL for ch_ in v) else self._font(s, bold)
                red = v.startswith('!')
                text = v[1:] if red else v
                size = fit(text, font, fs, cw - 4)
                c.setFillColor(col('#C00000' if red else style['color']))
                c.setFont(font, size)
                c.drawCentredString(cx + cw / 2, top - ch / 2 - size * 0.35, text)
        return self.height(s, w)


class Row(El):
    """Two columns of elements side by side; split = share of the width for the left column."""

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
    """A flowchart or any boxes-and-arrows figure, copied from the question or answer.
      nodes  {id: dict(at=(x, y), text='...', shape='box'|'round'|'circle'|'diamond'|'ellipse'|'none',
                       w=None, h=None, fill='#FFFFFF')}   at = position of the centre, 0..1 across and down
      edges  [(from, to)] or [(from, to, label)] or dicts dict(a=, b=, label=, dashed=False, color=)
      h      height in logical points;  size  text size;  title  optional caption above
    Blank nodes (text='') stay blank, as in the source."""

    def __init__(self, nodes, edges=(), h=200, size=11, title=None):
        self.nodes, self.h, self.size, self.title = nodes, h, size, title
        self.edges = []
        for e in edges:
            if isinstance(e, dict):
                self.edges.append(e)
            else:
                self.edges.append(dict(a=e[0], b=e[1], label=e[2] if len(e) > 2 else ''))

    def height(self, s, w):
        return self.h + 6 + (18 if self.title else 0)

    def _box(self, s, n, x, y, w, h):
        """(centre x, centre y, half width, half height, shape) of a node."""
        nd = self.nodes[n]
        cx, cy = x + nd['at'][0] * w, y - nd['at'][1] * h
        shape = nd.get('shape', 'box')
        tw = max((pdfmetrics.stringWidth(t, s.font_for(), self.size) for t in str(nd.get('text', '')).split('\n')),
                 default=0)
        lines = max(1, len(str(nd.get('text', '')).split('\n')))
        bw = nd.get('w') or max(36, tw + 16)
        bh = nd.get('h') or max(24, lines * self.size * 1.25 + 10)
        if shape == 'diamond':
            bw, bh = nd.get('w') or bw * 1.5, nd.get('h') or bh * 1.6
        if shape == 'circle':
            bw = bh = max(bw, bh)
        return cx, cy, bw / 2, bh / 2, shape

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
            c.setFont(s.font_for(bold=True), self.size + 2)
            c.setFillColor(col(s.t['accent']))
            c.drawString(x, y - self.size - 2, self.title)
            y -= 18
        boxes = {n: self._box(s, n, x, y, w, self.h) for n in self.nodes}
        for e in self.edges:
            a, b = boxes[e['a']], boxes[e['b']]
            x1, y1 = self._edge_point(a, b[:2])
            x2, y2 = self._edge_point(b, a[:2])
            ink = col(e.get('color') or s.body)
            c.setStrokeColor(ink)
            c.setFillColor(ink)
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
                lw = pdfmetrics.stringWidth(e['label'], s.font_for(), self.size - 1)
                c.setFillColor(col(s.t['background'] or '#FFFFFF'))
                c.rect(mx - lw / 2 - 2, my - 4, lw + 4, self.size + 1, stroke=0, fill=1)
                c.setFillColor(ink)
                c.setFont(s.font_for(), self.size - 1)
                c.drawCentredString(mx, my - 1, e['label'])
        for n, (cx, cy, hw, hh, shape) in boxes.items():
            nd = self.nodes[n]
            c.setStrokeColor(col(s.body))
            c.setFillColor(col(nd.get('fill', '#FFFFFF')))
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
            c.setFillColor(col(nd.get('color', '#000000')))
            c.setFont(s.font_for(bold=nd.get('bold', False)), self.size)
            top = cy + (len(lines) - 1) * self.size * 0.62
            for i, line in enumerate(lines):
                c.drawCentredString(cx, top - i * self.size * 1.25 - self.size * 0.35, line)
        return self.height(s, w)


# ---------------------------------------------------------------------------------------------------- page flow

def flow(c, tpl, title, footer, elements, footnote=None):
    """Lay the elements on as many slides as needed (title gets ' (contd.)' after the first). Returns the slide count.
    An element too tall for an empty slide that cannot split is scaled down to fit."""
    pages, queue, first = 0, list(elements), True
    while queue or first:
        s = Slide(c, tpl, title + ('' if first else ' (contd.)'), footer, footnote)
        s.frame()
        w = s.x1 - s.x0
        placed = 0
        while queue:
            e = queue[0]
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
