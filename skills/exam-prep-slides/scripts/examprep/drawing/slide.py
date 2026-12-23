"""An inserted slide (a solve page, an idea slide, the legend) in the look of the slide it follows, and the flow of
elements over slides.

Slide   one page: frame() draws the background, bands, logos, title, source lines and footnote; the content is then
        drawn in LOGICAL points (the page scaled to a height of 540), so a size means the same on 4:3, 16:9 and larger
        exports
flow()  lays a list of elements over as many slides as needed
"""

from examprep.drawing import typeset as ts
from examprep.drawing.colours import col, hexstr, luminance, readable
from examprep.drawing.elements import Break, Surface, Text, is_heading
from examprep.drawing.templates import TEMPLATES

LOGICAL_H = 540
CORNER_TAG = 46  # side of the KEY / SKIM / SKIP / SOLVE / IDEA triangle in a slide's top-right corner, points
FOOTER_INK, FOOTER_SIZE = '#6B6B6B', 7.5
MIN_BODY, MAX_BODY = 14, 20  # body size of inserted slides: readable, and dense enough for solutions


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


class Slide(Surface):
    """One inserted slide. After frame() content is drawn in logical points: x from 0 to w_logical, y from 540 (top)
    down; x0 / x1 bound the content, y is the next free line and ybot the lowest one (above the footer)."""

    def __init__(self, c, tpl, title, footer=(), footnote=None):
        """c = the canvas; tpl = the name of a registered template (templates.py); title = the slide's title;
        footer = source lines for the small print; footnote = one line above them, or None."""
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
        # the colour behind the content: the fill, or for a picture background the opposite of the body text that reads
        # on it
        self.ground = self.t['background'] or (
            ('#000000' if luminance(self.body) > 0.5 else '#FFFFFF') if self.t['background_image'] else '#FFFFFF'
        )
        self.size = max(MIN_BODY, min(MAX_BODY, self.t['size'] / self.k))
        self.ybot = 0

    def caption(self, x, y, text, size):
        """A caption above a table or diagram: bold, in the deck's accent colour (or black or white where that is hard
        to read)."""
        self.write(x, y, text, self.font_for(bold=True), size, readable(hexstr(self.t['accent']), self.ground))

    def frame(self):
        """Draw everything but the content: page size, background, bands, logos, title, footer lines and footnote. From
        here on the canvas works in logical points."""
        self.c.setPageSize((self.W, self.H))
        self._draw_ground()
        self._draw_title()
        self._draw_footer()
        self.c.scale(self.k, self.k)

    def _draw_ground(self):
        """The background (a picture or a colour), then the bands and logos copied from the deck."""
        c, t, H = self.c, self.t, self.H
        if t['background_image']:
            c.drawImage(t['background_image'], 0, 0, self.W, H)
        else:
            c.setFillColor(col(t['background'] or '#FFFFFF'))
            c.rect(0, 0, self.W, H, stroke=0, fill=1)
        for x, top, w, h, fill in t['rects']:
            c.setFillColor(col(fill))
            c.rect(x, H - top - h, w, h, stroke=0, fill=1)
        for path, x, top, w, h in t['images']:
            c.drawImage(path, x, H - top - h, w, h, mask='auto')

    def _draw_title(self):
        """The title keeps its vertical centre and shrinks until it fits the width; a logo level with it ends its
        line."""
        t, W, k = self.t, self.W, self.k
        font = ts.styled(t['tfont'], t['tbold'], t['titalic'])
        left = t['tx'] or t['margin_l']
        band = (t['ttop'] - t['tsize'] * 0.2, t['ttop'] + t['tsize'] * 1.2)
        level = [
            x
            for x, top, _, h, _ in t['rects']
            if x > left + W * 0.3 and top < band[1] and top + h > band[0] and h < self.H * 0.5
        ]
        level += [x for _, x, top, _, h in t['images'] if x > left + W * 0.3 and top < band[1] and top + h > band[0]]
        right = min(level, default=W - t['margin_r'] + 8 * k) - 8 * k
        if t['title_right']:
            right = min(right, t['title_right'] - 8 * k)
        size = fit(self.title, font, t['tsize'], right - left, smallest=14 * k)
        tw = ts.width(self.title, font, size)
        x = {'c': (left + right) / 2 - tw / 2, 'r': right - tw}.get(t['talign'], left)
        self.write(x, self.H - (t['ttop'] + t['tsize'] * 0.5) - size * 0.35, self.title, font, size, t['tcolor'])

    def _draw_footer(self):
        """The source lines and the footnote, bottom-up; sets ybot, the lowest point content may reach. The source lines
        go in the strip under the deck's bottom rule when they fit there (where the deck prints its own footer), else
        just above any bottom band copied from the deck; the footnote goes above the band."""
        c, t, W, H, k = self.c, self.t, self.W, self.H, self.k
        bands = [top for _, top, _, _, _ in t['rects']] + [top for _, _, top, _, _ in t['images']]
        bottom = [top for top in bands if top > H * 0.85] + ([t['foot_top']] if t['foot_top'] else [])
        y = (H - min(bottom) + 3) if bottom else 8 * k
        size, room, ink = FOOTER_SIZE * k, W - 60 * k, readable(FOOTER_INK, self.ground, 4.5)
        zone, lead = t['foot_zone'], size * 1.3
        if zone and self.footer and len(self.footer) * lead <= zone[1] - zone[0] - 2 * k:
            block = (len(self.footer) - 1) * lead + size  # cap height of the top line to descenders of the last
            low = H - (zone[0] + zone[1]) / 2 - block / 2 + 0.25 * size
            for i, line in enumerate(reversed(self.footer)):
                self.write(30 * k, low + i * lead, clip(line, 'Sans', size, zone[2] - 38 * k), 'Sans', size, ink)
        else:
            for line in reversed(self.footer):
                self.write(30 * k, y, clip(line, 'Sans', size, room), 'Sans', size, ink)
                y += lead
        if self.footnote:
            y += 2 * k
            self.write(30 * k, y, clip(self.footnote, 'Sans-I', size, room), 'Sans-I', size, ink)
            y += size + 3 * k
            c.setStrokeColor(col('#9A9A9A'))
            c.setLineWidth(0.4)
            c.line(30 * k, y, 140 * k, y)
        self.ybot = (y + 4 * k) / k + 6

    def room(self):
        """The height left for content, in logical points."""
        return self.y - self.ybot


SHRINK = 0.75  # an element that cannot split and misses the room left by at most this share is scaled into it
LEGIBLE = 0.6  # content scaled below this share of its size is hard to read: build.py warns (SHRUNK)
SHRUNK = []  # [(slide title, scale)] of everything flow() had to scale below LEGIBLE
LEAD_IN = 80  # points: short paragraphs between a heading and a figure belong with both


def _scales(queue, i=0):
    """Whether element i may be scaled into the room left on a slide that already holds something. A line of text with
    more to come goes to the next slide instead: scaled, it would stand out among its neighbours (one option of a list
    smaller than the others)."""
    return not isinstance(queue[i], Text) or i + 1 == len(queue) or isinstance(queue[i + 1], Break)


def _keeps(s, w, queue):
    """Whether the heading queue[0] may stay at the foot of this slide: what it heads must start here too. It heads the
    next element, or – when short paragraphs lead in to a figure, table or code – those paragraphs and that element
    together."""
    h, i = queue[0].height(s, w), 1
    lead = 0.0
    while (
        i < len(queue)
        and isinstance(queue[i], Text)
        and not is_heading(queue[i])
        and lead + queue[i].height(s, w) <= LEAD_IN
    ):
        lead += queue[i].height(s, w)
        i += 1
    if i >= len(queue) or isinstance(queue[i], (Break, Text)) or i == 1:
        i, lead = 1, 0.0  # no figure after a short lead-in: the heading keeps with the next element
    if i >= len(queue) or isinstance(queue[i], Break):
        return True
    nxt, room = queue[i], s.room() - h - lead
    share = SHRINK if _scales(queue, i) else 1  # flow() scales a near fit into the room
    return nxt.height(s, w) * share <= room + 0.5 or nxt.split(s, w, room) is not None


def _draw_scaled(s, e, w, k):
    """Draw element e at the slide's current line, scaled by k to fit the room left."""
    s.c.saveState()
    s.c.translate(s.x0, s.y)
    s.c.scale(k, k)
    e.draw(s, 0, 0, w / k)
    s.c.restoreState()


def flow(c, tpl, title, elements, footer=(), footnote=None):
    """Lay elements on as many slides as needed and return how many were used.
      c         the canvas            tpl       name of a registered template
      title     every slide's title; those after the first add ' (contd.)'
      elements  a list of elements.El, drawn from the top down
      footer    source lines at the bottom of every slide    footnote  one line above them, or None
    An element that does not fit is split, or moved to the next slide. One that misses the room by little (SHRINK) and
    cannot split is scaled down. One much taller than a whole slide is cut (El.cut); what cannot be cut either is
    scaled, and listed in SHRUNK when that makes it hard to read."""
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
            if placed and is_heading(e) and not _keeps(s, w, queue):
                break  # a heading at the foot of a slide moves on with what it heads
            if h <= s.room() + 0.5:
                s.y -= e.draw(s, s.x0, s.y, w)
                queue.pop(0)
                placed += 1
                continue
            parts = e.split(s, w, s.room())
            if not parts and not placed and s.room() / h < SHRINK:
                parts = e.cut(s, w, s.room())
            if parts:
                s.y -= parts[0].draw(s, s.x0, s.y, w)
                queue[0] = parts[1]
            elif placed == 0 or (
                _scales(queue) and s.room() / h >= SHRINK
            ):  # alone on its slide, or only a little too tall
                if s.room() / h < LEGIBLE:
                    SHRUNK.append((title, s.room() / h))
                _draw_scaled(s, e, w, s.room() / h)
                queue.pop(0)
            break
        c.showPage()
        pages += 1
        first = False
    return pages
