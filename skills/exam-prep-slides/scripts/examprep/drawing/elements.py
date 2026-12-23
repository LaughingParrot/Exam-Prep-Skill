"""Elements: what the questions, answers and notes on inserted slides are made of.

config.py builds them (references/content.md); slide.flow() lays them on slides; notes.py draws a Note on an original
slide.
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

from examprep.core.errors import UserError
from examprep.drawing import typeset as ts
from examprep.drawing.colours import col, hexstr
from examprep.reading.text import NO_SPACE_SCRIPT

NOTE_INK, NOTE_FILL, NOTE_EDGE = '#B45F06', '#FFF6EA', '#F0C28A'


class P(Paragraph):
    """A wrapped paragraph: ReportLab mini-markup (<b> <i> <super> <sub>, &lt;) and $...$ equations. It is laid out for
    the width it is wrapped in: an equation wider than that is scaled down to fit, the lines move apart so that the
    highest equation clears the line above it (its descenders, or the deepest equation) by LINE_GAP, and the first line
    gets room above it for an equation that rises higher than the font."""

    LINE_GAP = (
        0.3  # least clear space between two lines with equations, in em: what plain text leaves (1.22 em leading)
    )

    def __init__(self, text, font, size, color, align=TA_LEFT, indent=0, first=0):
        """text = the markup; font, size, color = its style; align = a ReportLab TA_* constant; indent = left indent of
        every line and first = the first line's offset from it, in points."""
        self.source = (text, font, size, hexstr(color), align, indent, first)
        self._layout(None)

    def _layout(self, room):
        """Build the paragraph for a line width of room points (None = not known yet: equations keep their natural
        size)."""
        text, font, size, color, align, indent, first = self.source
        self.room = room
        above = max(ts.rise(text, size, room), pdfmetrics.getAscent(font, size))
        below = max(ts.depth(text, size, room), -pdfmetrics.getDescent(font, size))
        lead = max(size * 1.22, above + below + self.LINE_GAP * size)
        style = ParagraphStyle(
            'p',
            fontName=font,
            fontSize=size,
            leading=lead,
            textColor=col(color),
            alignment=align,
            leftIndent=indent,
            firstLineIndent=first,
        )
        try:
            Paragraph.__init__(self, ts.markup(text, size, color, room), style)
        except ValueError as e:
            why = str(e).split('caused exception')[-1].strip()
            raise UserError(
                f'the markup of this text is broken ({why}): {text[:80]!r}. Close every <b>, <i>, <sub>, <super> in '
                'order, and write a literal < as &lt; and & as &amp;'
            ) from None
        self.lift = max(0.0, ts.rise(text, size, room) - pdfmetrics.getAscent(font, size))

    def wrap(self, avail_w, avail_h):
        """ReportLab's layout step: (width, height) of the text in avail_w, laid out again when the width changed."""
        room = avail_w - self.source[5]
        if room != self.room:
            self._layout(room)
        w, h = Paragraph.wrap(self, avail_w, avail_h)
        return w, h + self.lift  # drawOn(x, bottom) draws the lines from bottom + h up, leaving lift free above them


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
    """An element of an inserted slide: the base class of everything q= and a= hold. A new element subclasses it and
    defines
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
        """(part that fits in room, rest) of an element taller than an empty slide, cut anywhere rather than shrunk
        until nobody can read it; None when that is impossible."""
        return None

    def walk(self):
        """This element and every element inside it."""
        yield self


def walk(elements):
    """Every element of a list, and every element inside them (the columns of Columns)."""
    for e in elements:
        yield from e.walk()


_ENUM = r'(?:[A-Za-z]|[ivx]{1,5}|[IVX]{1,5}|\d{1,3}(?:\.\d{1,3})*)'
MARKER = re.compile(
    r'(?:[(\[（]\s*'
    + _ENUM
    + r'\s*[)\]）]|'
    + _ENUM
    + r'[.)．、]|[\u2460-\u24ff\u2776-\u2793]|[一二三四五六七八九十]+[、．.])(?=\s|$)'
)


def marker(text):
    """The list marker a text starts with, as printed ('(a)', 'ii.', '3)', '①', '二、'), or ''. Markup tags are
    skipped."""
    m = MARKER.match(re.sub(r'<[^>]*>', '', text).lstrip())
    return m.group() if m else ''


_PIECE = re.compile(
    r'(?<!\\)\$.+?(?<!\\)\$|<[^<>]*>|&\w+;|\s+|[^\s<$&]+|.', re.S
)  # an equation, a tag, an entity, spaces, a word


def cut_text(text, fits):
    """(head, tail) of a text, head being the longest part for which fits(head) is true; None when not even its first
    word fits. The cut is between two words (between two characters where a script has no spaces); markup open at the
    cut is closed and opened again."""
    places, tags = [], []  # [(position, tags open there)]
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
        return text[:end].rstrip() + ''.join(
            '</' + re.match(r'<(\w+)', tag).group(1) + '>' for tag in reversed(still_open)
        )

    low, high = 0, len(places)  # the first `low` places fit
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(head(places[middle - 1])) else (low, middle - 1)
    if not low or not text[places[low - 1][0] :].strip():
        return None
    end, still_open = places[low - 1]
    return head(places[low - 1]), ''.join(still_open) + text[end:]


class Text(El):
    """A paragraph; T, B, H and AI in config.py make one.
    text          mini-markup (<b> <i> <super> <sub>) and $...$ equations
    size          points; None uses the deck's body size
    bold italic color align ('l' or 'c')   its style; color None uses the deck's body colour
    bullet, lvl   draw the deck's bullet of level lvl (0 or 1), unless the text starts with its own list marker ('(a)',
                  'ii.', '3)'): the marker then stands in the bullet's place and wrapped lines hang under the text after
                  it, so an option is never marked twice
    indent after  extra space to the left and below, in points
    ai            the line was completed by AI: it ends with *, which the font already draws raised"""

    HANG = 20  # indent of a bullet's text

    def __init__(
        self,
        text,
        size=None,
        bold=False,
        italic=False,
        color=None,
        bullet=False,
        lvl=0,
        indent=0,
        after=4,
        align='l',
        ai=False,
    ):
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
        if self.marker:  # the marker hangs where the bullet would be; wrapped lines align after it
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
            s.write(
                x + self.indent + self.lvl * 24 + 2, y - size * 0.95, ch, 'Sans', size * (0.7 if ch in '●■' else 1), ink
            )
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
    """Monospaced lines: program code, pseudocode, step-by-step traces, ledgers. The text is shown exactly as typed;
    only equations ($...$) are typeset, and a line starting with ** is bold.
      text  the lines    size  points    cols > 1 flows the lines into columns    box  draw the light box behind them"""

    AFTER = 8  # space below the box
    PAD = 13  # box height beyond its lines: about equal room above the first line and below the last one's descenders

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
        return Code('\n'.join(self.lines[:n]), self.size, self.cols, self.box), Code(
            '\n'.join(self.lines[n:]), self.size, self.cols, self.box
        )

    def draw(self, s, x, y, w):
        """The box, then the lines, column by column."""
        c, h = s.c, self.height(s, w)
        if self.box:
            c.setFillColor(col('#F7F7F7'))
            c.setStrokeColor(col('#D0D0D0'))
            c.setLineWidth(0.5)
            c.rect(x, y - h + self.AFTER, w, h - self.AFTER, stroke=1, fill=1)
        c.setFillColor(black)  # the box is always light
        per = math.ceil(len(self.lines) / self.cols)
        for i, line in enumerate(self.lines):
            column, row = divmod(i, per)
            bold = line.startswith('**')
            ts.draw(
                c,
                x + 8 + column * w / self.cols,
                y - 6 - (row + 1) * self._lead() + self.size * 0.25,
                line[2:] if bold else line,
                'Mono-B' if bold else 'Mono',
                self.size,
                literal=True,
            )
        return h
