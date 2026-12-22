"""Elements: what the questions, answers and notes on inserted slides are made of.

config.py builds them (references/content.md); slide.flow() lays them on slides; notes.py draws a Note on an original slide.
  Text Note Gap Break Code Table Columns   and Diagram (diagram.py): the elements, subclasses of El
  walk()     every element of a list, those inside Columns included
  marker()   the list marker a text starts with
  cut_text() a text cut in two where its first part fits
  P          a wrapped paragraph with mini-markup, equations and font fallback; every element that wraps text uses it
  Surface    what elements draw on: a canvas and a body font. slide.Slide adds the deck's look and the room left
"""
import copy
import math
import re

from reportlab.lib.colors import black
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph

import typeset as ts
from base import UserError
from looks import col, hexstr, readable
from reading import NO_SPACE_SCRIPT

NOTE_INK, NOTE_FILL, NOTE_EDGE = '#B45F06', '#FFF6EA', '#F0C28A'


class P(Paragraph):
    """A wrapped paragraph: ReportLab mini-markup (<b> <i> <super> <sub>, &lt;) and $...$ equations. It is laid out for the width
    it is wrapped in: an equation wider than that is scaled down to fit, the lines move apart so that the highest equation clears the
    line above it (its descenders, or the deepest equation) by LINE_GAP, and the first line gets room above it for an equation
    that rises higher than the font."""
    LINE_GAP = 0.3       # least clear space between two lines with equations, in em: what plain text leaves (1.22 em leading)

    def __init__(self, text, font, size, color, align=TA_LEFT, indent=0, first=0):
        """text = the markup; font, size, color = its style; align = a ReportLab TA_* constant; indent = left indent of every line and first = the
        first line's offset from it, in points."""
        self.source = (text, font, size, hexstr(color), align, indent, first)
        self._layout(None)

    def _layout(self, room):
        """Build the paragraph for a line width of room points (None = not known yet: equations keep their natural size)."""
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
        """ReportLab's layout step: (width, height) of the text in avail_w, laid out again when the width changed."""
        room = avail_w - self.source[5]
        if room != self.room:
            self._layout(room)
        w, h = Paragraph.wrap(self, avail_w, avail_h)
        return w, h + self.lift              # drawOn(x, bottom) draws the lines from bottom + h up, leaving lift free above them


class Surface:
    """Where elements draw: a canvas and the body font. An element needs no more to draw a note on an original slide
    (notes.py); Slide adds the deck's look and the room left."""

    def __init__(self, c, font='Sans'):
        """c = a ReportLab canvas; font = the body family ('Sans', 'Serif' or 'Mono')."""
        self.c, self.font = c, font

    def font_for(self, bold=False, italic=False):
        """Name of the body font in this style."""
        return ts.styled(self.font, bold, italic)

    def write(self, x, y, text, font, size, ink, align='l'):
        """One line of text (mini-markup and equations) in colour ink, baseline at y; align as in typeset.draw."""
        self.c.setFillColor(col(ink))
        ts.draw(self.c, x, y, text, font, size, hexstr(ink), align)


class El:
    """An element of an inserted slide: the base class of everything q= and a= hold. A new element subclasses it and defines
      height(s, w)      -> the height it needs at width w
      draw(s, x, y, w)  -> the height used, after drawing it with its top-left corner at (x, y), y pointing up
      split(s, w, room) -> (part that fits in room, rest), only if it can continue on the next slide
      cut(s, w, room)   -> the same for an element too tall for a whole slide, where split() finds no good place
      walk()            -> itself and what it holds, only if it holds other elements
    s is the Slide (its look s.t, its body size s.size and its canvas s.c); lengths are logical points."""

    def height(self, s, w):
        """The height the element needs at width w."""
        raise NotImplementedError

    def draw(self, s, x, y, w):
        """Draw the element with its top-left corner at (x, y); return the height used."""
        raise NotImplementedError

    def split(self, s, w, room):
        """(part that fits in room, rest), or None when the element cannot continue on the next slide."""
        return None

    def cut(self, s, w, room):
        """(part that fits in room, rest) of an element taller than an empty slide, cut anywhere rather than shrunk until nobody can
        read it; None when that is impossible."""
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


_PIECE = re.compile(r'(?<!\\)\$.+?(?<!\\)\$|<[^<>]*>|&\w+;|\s+|[^\s<$&]+|.', re.S)       # an equation, a tag, an entity, spaces, a word


def cut_text(text, fits):
    """(head, tail) of a text, head being the longest part for which fits(head) is true; None when not even its first word fits. The
    cut is between two words (between two characters where a script has no spaces); markup open at the cut is closed and opened again."""
    places, tags = [], []                                # [(position, tags open there)]
    for m in _PIECE.finditer(text):
        piece = m.group()
        if piece.startswith('</') and tags:
            tags = tags[:-1]
        elif re.match(r'<\w', piece) and not piece.endswith('/>'):
            tags = tags + [piece]
        elif piece.isspace():
            places.append((m.end(), tags))
        elif not piece.startswith('$'):
            places += [(m.start() + i, tags) for i, ch in enumerate(piece) if i and NO_SPACE_SCRIPT.match(ch)]

    def head(place):
        end, still_open = place
        return text[:end].rstrip() + ''.join('</' + re.match(r'<(\w+)', tag).group(1) + '>' for tag in reversed(still_open))

    low, high = 0, len(places)                           # the first `low` places fit
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(head(places[middle - 1])) else (low, middle - 1)
    if not low or not text[places[low - 1][0]:].strip():
        return None
    end, still_open = places[low - 1]
    return head(places[low - 1]), ''.join(still_open) + text[end:]


class Text(El):
    """A paragraph; T, B, H and AI in config.py make one.
      text          mini-markup (<b> <i> <super> <sub>) and $...$ equations
      size          points; None uses the deck's body size
      bold italic color align ('l' or 'c')   its style; color None uses the deck's body colour
      bullet, lvl   draw the deck's bullet of level lvl (0 or 1), unless the text starts with its own list marker ('(a)', 'ii.', '3)'): the
                    marker then stands in the bullet's place and wrapped lines hang under the text after it, so an option is never marked twice
      indent after  extra space to the left and below, in points
      ai            the line was completed by AI: it ends with *, which the font already draws raised"""

    HANG = 20               # indent of a bullet's text

    def __init__(self, text, size=None, bold=False, italic=False, color=None, bullet=False, lvl=0, indent=0, after=4, align='l', ai=False):
        """See the class for the arguments. Raises a UserError when text is not a string."""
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
        """The paragraph in the style of Slide s, indented for its bullet or its own list marker."""
        size, font = self.size or s.size, s.font_for(self.bold, self.italic)
        left, first = self.indent + self.lvl * 24 + (self.HANG if self.bullet else 0), 0
        if self.marker:                       # the marker hangs where the bullet would be; wrapped lines align after it
            hang = min(max(self.HANG, ts.width(self.marker + ' ', font, size)), 3 * self.HANG)
            left, first = self.indent + self.lvl * 24 + 2 + hang, -hang
        return P(self.text, font, size, self.color or s.body, TA_CENTER if self.align == 'c' else TA_LEFT, left, first)

    def height(self, s, w):
        """The wrapped text and the space after it."""
        return self._para(s).wrap(w, 10000)[1] + self.after

    def _with_text(self, text):
        """A copy with another text."""
        new = copy.copy(self)
        new.text = text
        return new

    def cut(self, s, w, room):
        """Cut between two words; the rest of a bullet hangs where the bullet's text does, without a second bullet."""
        parts = cut_text(self.text, lambda t: self._with_text(t).height(s, w) <= room)
        if not parts:
            return None
        rest = self._with_text(parts[1])
        rest.indent, rest.bullet, rest.marker = self.indent + (self.HANG if self.bullet else 0), False, ''
        return self._with_text(parts[0]), rest

    def draw(self, s, x, y, w):
        """The wrapped text, with the deck's bullet unless the text has its own marker."""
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


def is_heading(e):
    """A bold paragraph that is not a bullet: a sub-heading, which belongs with the element after it."""
    return isinstance(e, Text) and e.bold and not e.bullet


class Note(El):
    """A short side note (▸) in a pale orange box: a missing step, a reason, or a slip in the key."""

    def __init__(self, text, size=12.5):
        """text = mini-markup and equations; size = points."""
        self.text, self.size = text, size

    def _para(self, s):
        """The note as a paragraph, with its ▸."""
        return P('▸ ' + self.text, s.font_for(italic=True), self.size, NOTE_INK)

    def height(self, s, w):
        """The wrapped text and the box around it."""
        return self._para(s).wrap(w - 16, 10000)[1] + 8

    def cut(self, s, w, room):
        """Cut between two words: two boxes."""
        parts = cut_text(self.text, lambda t: Note(t, self.size).height(s, w) <= room)
        return parts and tuple(Note(t, self.size) for t in parts)

    def draw(self, s, x, y, w):
        """The box, then the text."""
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
        """h = the space, in logical points."""
        self.h = h

    def height(self, s, w):
        """The space."""
        return self.h

    def draw(self, s, x, y, w):
        """Draws nothing; uses the space."""
        return self.h


class Break(El):
    """Start a new slide here (the title gets ' (contd.)')."""

    def height(self, s, w):
        """None: slide.flow handles a break before it is drawn."""
        return 0

    def draw(self, s, x, y, w):
        """Draws nothing."""
        return 0


class Code(El):
    """Monospaced lines: program code, pseudocode, step-by-step traces, ledgers. The text is shown exactly as typed; only equations ($...$)
    are typeset, and a line starting with ** is bold.
      text  the lines    size  points    cols > 1 flows the lines into columns    box  draw the light box behind them"""

    AFTER = 8           # space below the box
    PAD = 13            # box height beyond its lines: about equal room above the first line and below the last one's descenders

    def __init__(self, text, size=13, cols=1, box=True):
        """See the class for the arguments."""
        self.lines = text.strip('\n').split('\n')
        self.size, self.cols, self.box = size, cols, box

    def _lead(self):
        """Distance between two baselines."""
        return self.size * 1.25

    def height(self, s, w):
        """The lines of the longest column, and the box."""
        return math.ceil(len(self.lines) / self.cols) * self._lead() + self.PAD + self.AFTER

    def split(self, s, w, room):
        """Cut between two lines; at least 3 lines per column stay on this slide."""
        n = int((room - self.PAD - self.AFTER) / self._lead()) * self.cols
        if n < 3 * self.cols:
            return None
        return Code('\n'.join(self.lines[:n]), self.size, self.cols, self.box), Code('\n'.join(self.lines[n:]), self.size, self.cols, self.box)

    def draw(self, s, x, y, w):
        """The box, then the lines, column by column."""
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
        """See the class for the arguments. Raises a UserError for an empty grid, or a span, fill, width or header count that does not fit it."""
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
        """A table with this one's settings and other content."""
        return Table(rows, self.size, self.header, spans, fills, self.colw, boldrows, self.fcb, title, self.align)

    def _covered(self):
        """The cells hidden under a merged cell: {(row, col)}."""
        out = set()
        for (r, c), (nr, nc) in self.spans.items():
            out |= {(r + i, c + j) for i in range(nr) for j in range(nc)} - {(r, c)}
        return out

    def _font(self, s, bold):
        """The table's font on Slide s: the deck's own table font, else the body font."""
        return ts.styled(s.t['table']['font'] or s.font, bold)

    def _cell_font(self, s, r, i):
        """The font of cell (r, i): bold in header rows, boldrows and a bold first column."""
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
            if sum(ws) <= w + 0.5:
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
        """The rows, the caption and the space below."""
        size, _, hs = self._layout(s, w)
        return sum(hs) + self.AFTER + self._cap(size)

    def split(self, s, w, room):
        """Cut between two rows, never through a merged cell or just under the header; the rest repeats the header rows."""
        size, _, hs = self._layout(s, w)
        left, n = room - self.AFTER - self._cap(size), 0
        while n < len(hs) and hs[n] <= left:
            left -= hs[n]
            n += 1
        if n == len(hs) - 1 and n > self.header + 2:        # never one row alone on the next slide
            n -= 1
        while n > self.header + 1 and any(r < n < r + nr for (r, _), (nr, _) in self.spans.items()):
            n -= 1
        return None if n <= self.header + 1 or n >= len(self.rows) else self._split_at(n)

    def cut(self, s, w, room):
        """Cut above the first row that does not fit, or through the first row when it is taller than the slide: each of its cells
        continues in the next part. None for a row with a cell merged over several rows."""
        size, ws, hs = self._layout(s, w)
        h, left = self.header, room - self.AFTER - self._cap(size) - sum(hs[:self.header])
        same = copy.copy(self)                               # both parts keep this text size and these columns
        same.size, same.colw = size, ws
        n = h
        while n < len(hs) and sum(hs[h:n + 1]) <= left:
            n += 1
        tall = [(r, nr) for (r, _), (nr, _) in self.spans.items() if nr > 1]
        while n > h and any(r < n < r + nr for r, nr in tall):
            n -= 1
        if h < n < len(hs):
            return same._split_at(n)
        if n == len(hs) or left < 3 * size * 1.55 or any(r <= h < r + nr for r, nr in tall):
            return None
        heads, tails = [], []
        for i, v in enumerate(self.rows[h]):
            red, font = '!' if v.startswith('!') else '', self._cell_font(s, h, i)
            width = sum(ws[i:i + self.spans.get((h, i), (1, 1))[1]]) - 2 * self.PAD

            def fits(t, font=font, width=width):
                return P(t, font, size, '#000000').wrap(width, 10000)[1] + size * 0.6 <= left

            parts = (v, '') if not v or fits(v[len(red):]) else cut_text(v[len(red):], fits)
            if not parts:
                return None
            heads.append(parts[0] if parts[0] == v else red + parts[0])
            tails.append(parts[1] and red + parts[1])
        same.rows = self.rows[:h] + [heads, tails] + self.rows[h + 1:]

        def after(cells):
            """A {(row, col): value} with row h standing twice."""
            return {(r + shift, c): v for (r, c), v in cells.items() for shift in ((0, 1) if r == h else (int(r > h),))}

        same.spans, same.fills = after(self.spans), after(self.fills)
        same.boldrows = {r for r, _ in after({(r, 0): True for r in self.boldrows})}
        return same._split_at(h + 1)

    def _split_at(self, n):
        """(rows above row n, the header rows and the rows from n on) as two tables."""
        h = self.header

        def moved(r):
            return r - n + h

        top = self._copy(self.rows[:n], {k: v for k, v in self.fills.items() if k[0] < n}, [r for r in self.boldrows if r < n], {k: v for k, v in self.spans.items() if k[0] < n}, self.title)
        fills = {k: v for k, v in self.fills.items() if k[0] < h}
        fills.update({(moved(r), c): v for (r, c), v in self.fills.items() if r >= n})
        spans = {k: v for k, v in self.spans.items() if k[0] < h}
        spans.update({(moved(r), c): v for (r, c), v in self.spans.items() if r >= n})
        rest = self._copy(self.rows[:h] + self.rows[n:], fills, [r for r in self.boldrows if r < h] + [moved(r) for r in self.boldrows if r >= n], spans, None)
        return top, rest

    def draw(self, s, x, y, w):
        """The caption, then every cell: fill, border, text."""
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
    """Two columns of elements side by side.
      left, right  the elements of each column    split  the left column's share of the width    gap  points between the columns
    Too tall for the slide, both columns continue together on the next one."""

    def __init__(self, left, right, split=0.5, gap=14):
        """See the class for the arguments."""
        self.left, self.right, self.share, self.gap = left, right, split, gap

    def _ws(self, w):
        """The widths of the left and the right column."""
        return w * self.share - self.gap / 2, w * (1 - self.share) - self.gap / 2

    def walk(self):
        """The columns themselves, then every element of both."""
        yield self
        yield from walk(self.left + self.right)

    def height(self, s, w):
        """The height of the taller column."""
        a, b = self._ws(w)
        return max(sum(e.height(s, a) for e in self.left), sum(e.height(s, b) for e in self.right))

    @staticmethod
    def _take(els, s, w, room, cut):
        """(head, tail) of a column: the elements that fit in room, the last of them split when it can be (or cut, if cut)."""
        used = 0
        for i, e in enumerate(els):
            h = e.height(s, w)
            if used + h <= room + 0.5:
                used += h
                continue
            parts = e.split(s, w, room - used) or (e.cut(s, w, room - used) if cut else None)
            head, tail = (els[:i] + [parts[0]], [parts[1]] + els[i + 1:]) if parts else (els[:i], els[i:])
            while head and is_heading(head[-1]):            # a heading stays with what it heads
                tail.insert(0, head.pop())
            return head, tail
        return els, []

    def split(self, s, w, room):
        """Both columns cut at the same height: what fits stays on this slide, the rest continues side by side on the next."""
        return self._cut_both(s, w, room, False)

    def cut(self, s, w, room):
        """As split(), also through an element that is itself taller than the slide."""
        return self._cut_both(s, w, room, True)

    def _cut_both(self, s, w, room, cut):
        """(what fits, the rest) as two Columns, or None when one column would run ahead of the other."""
        a, b = self._ws(w)
        (lh, lt), (rh, rt) = self._take(self.left, s, a, room, cut), self._take(self.right, s, b, room, cut)
        if not (lh or rh) or not (lt or rt) or (self.left and not lh) or (self.right and not rh):
            return None                                   # the two columns move on together, never one ahead of the other
        return Columns(lh, rh, self.share, self.gap), Columns(lt, rt, self.share, self.gap)

    def draw(self, s, x, y, w):
        """Both columns from the same top line."""
        a, b = self._ws(w)
        yy = y
        for e in self.left:
            yy -= e.draw(s, x, yy, a)
        yy = y
        for e in self.right:
            yy -= e.draw(s, x + a + self.gap, yy, b)
        return self.height(s, w)
