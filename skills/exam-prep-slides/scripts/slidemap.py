"""The slide map: one careful read of every slide of the lecture deck, cached and reused by every later step.

SlideMap.open(pdf, work) is the entry point. It reads the deck once (read_slide), keeps the result in WORK/_slide_map.json keyed by
the PDF's content hash, and merges WORK/slide_reads.json, in which the model writes what it read from slides without a text layer.

Slide coordinates are PDF points from the slide's top-left. A slide with no text and no ink is blank: its kind is 'admin', it is
tagged SKIP and needs no reading.
"""
import math
import os
import re
from collections import Counter

import pdfplumber
from pypdf import PdfReader

import pages as page_geometry
from base import UserError, file_hash, load_json, pdf_pages, save_json
from reading import EDGE_ZONE, LEAD_UNREADABLE, UNREADABLE, area, check_readings, has_figure, is_blank, symbol_decoded, word_gap, words
from typeset import family_of, style_of

TITLE_ZONE = 0.33                       # the title is looked for in the top third
REPEATED = 3                            # a line printed on this many slides is the deck's boilerplate (course name, instructor, footer)
REPEATED_LINES = 3                      # a cover slide prints at least this many boilerplate lines
SPREAD = 10                             # ... that recur together this many slides apart (a slide built up step by step repeats lines nearby)
BULLETS = '•●○◦▪■□►▸➢➤✓✔-–—*·'
PAGE_NO = re.compile(r'\d{1,4}')        # a line that is only this is a printed slide number
KINDS = ('content', 'divider', 'agenda', 'summary', 'admin')
ROLES = ('title', 'heading', 'body', 'bullet', 'caption', 'label', 'header', 'footer')

# ---------------------------------------------------------------------------------------------------- what a title says

# A slide's kind from its title, in the languages decks are most often written in; the model corrects any other with "kind" in
# slide_reads.json or with retag(). A word that also starts ordinary titles ("Reference frames", "Overview of glycolysis",
# "Question types") counts only when it is the whole title, apart from _TAIL.
_TAIL = r"(?:\s*(?:(?:and|&|et|y|und)\s+\w+|\([^)]*\)|(?:of|for)\s+(?:today|(?:the|this|today'?s)\s+(?:lecture|talk|session|class|day|course|module|chapter|unit))|[?!.:…？！]+))*\s*$"
ADMIN = re.compile(r'^\s*(?:(?:thank\s*you|thanks|any\s+questions|acknowledg|bibliogra|merci\b|remerciements|gracias\b|agradecimientos|danke\b|vielen\s+dank|danksagung'
                   r'|literaturverzeichnis|grazie\b|obrigad|谢谢|謝謝|致谢|参考文献|參考文獻|ありがとう|ご清聴|質疑応答)'
                   r'|(?:questions?|q\s*&\s*a|references?(?:\s+\d+)?|r[ée]f[ée]rences|referencias|literatur|fragen|preguntas)' + _TAIL + ')', re.I)
AGENDA = re.compile(r"^\s*(?:(?:today['’]?s|lecture|session|class|course)\s+(?:agenda|outline|contents|overview|plan)\b|table\s+of\s+contents|plan\s+of\s+(?:the\s+)?(?:talk|lecture)"
                    r"|points?\s+to\s+be\s+covered|topics?\s+(?:to\s+be\s+)?covered|learning\s+(?:objectives|outcomes|goals)|plan\s+du\s+(?:cours|chapitre)|ordre\s+du\s+jour"
                    r"|objectifs\s+d['’]apprentissage|objetivos\s+de\s+aprendizaje|lernziele|目录|目錄|目次|大纲|大綱|学习目标|學習目標|アジェンダ"
                    r"|(?:agenda|outline|contents|overview|topics\s+covered|sommaire|plan|[íi]ndice|contenidos?|inhalt|inhaltsverzeichnis|gliederung|[üu]bersicht)" + _TAIL + ")", re.I)
SUMMARY = re.compile(r'^\s*(?:(?:summary|recap|review|conclusions?|key\s+takeaways|r[ée]sum[ée]|r[ée]capitulatif|resumen|conclusi[oó]n(?:es)?|zusammenfassung|fazit)\b'
                     r'|总结|總結|小结|小結|まとめ)', re.I)
STOP = set('''a an the and or of to in on for with by from at as is are was were be been being this that these those it its which what
when where who how why not no yes can will would should could may might must do does did has have had into than then there their them
they we you your our us he she his her i if else so such each any all both either neither over under per via also more most less least
only just very same other another between within without about above below up down out one two three four five six seven eight nine
ten first second third use used using given find show let following example examples slide slides figure fig chapter module unit
lecture part section page'''.split())


def kind_of(title):
    """The kind a slide's title states: 'admin' (thanks, questions, references), 'agenda', 'summary', else 'content'."""
    for kind, pattern in (('admin', ADMIN), ('agenda', AGENDA), ('summary', SUMMARY)):
        if pattern.search(title):
            return kind
    return 'content'


def terms(text):
    """Counter of the key terms of a text: its words without the STOP words."""
    return Counter(w for w in words(text) if w not in STOP)


# ---------------------------------------------------------------------------------------------------- lines of a slide

def _hex(color):
    """pdfplumber colour (grey, RGB or CMYK) -> '#RRGGBB', or None."""
    if color is None:
        return None
    if isinstance(color, (int, float)):
        color = (color,)
    try:
        c = [float(v) for v in color]
    except (TypeError, ValueError):
        return None
    if len(c) == 1:
        rgb = (c[0],) * 3
    elif len(c) == 3:
        rgb = c
    elif len(c) == 4:
        rgb = tuple((1 - v) * (1 - c[3]) for v in c[:3])
    else:
        return None
    return '#' + ''.join(f'{max(0, min(255, round(v * 255))):02X}' for v in rgb)


def _line_style(chars):
    """Most common font, size and colour of a line's visible characters."""
    vis = [ch for ch in chars if ch['text'].strip()] or chars
    font = Counter(ch['fontname'] for ch in vis).most_common(1)[0][0]
    fam, bold, italic = family_of(font)
    return dict(font=fam, pdf_font=font.split('+')[-1], bold=bold, italic=italic, size=Counter(round(ch['size'], 1) for ch in vis).most_common(1)[0][0],
                color=Counter(_hex(ch.get('non_stroking_color')) for ch in vis).most_common(1)[0][0] or '#000000')


def _bullet(line):
    """(bullet character, its colour) if the line starts with a bullet, else (None, None)."""
    chars = [ch for ch in line['chars'] if ch['text'].strip()]
    if not chars:
        return None, None
    first = chars[0]
    symbol_font = any(k in first['fontname'].lower() for k in ('wingding', 'symbol', 'webding', 'dingbat')) or re.fullmatch(UNREADABLE, first['text'])
    if 'symbol' in first['fontname'].lower() and not re.fullmatch(UNREADABLE, first['text']):
        symbol_font = False                              # a decoded Symbol character (∈, Σ) is text; its bullet decodes to •
    if first['text'] in BULLETS or symbol_font:
        return ('•' if symbol_font else first['text']), _hex(first.get('non_stroking_color'))
    return None, None


def _join_bullets(lines):
    """A bullet drawn apart from its text (in its own font, often a dingbat) is extracted as a line of its own: join it to the text
    that starts just right of it on the same row, so the line keeps its bullet and the bullet's colour does not count as text."""
    lone = [ln for ln in lines if ln['bullet'] and len(re.sub(r'\s', '', ln['text'])) <= 2]
    for b in lone:
        mid = (b['top'] + b['bottom']) / 2
        right = [ln for ln in lines if ln not in lone and abs((ln['top'] + ln['bottom']) / 2 - mid) < b['size'] * 0.5 and 0 <= ln['x0'] - b['x1'] < b['size'] * 3]
        if right:
            t = min(right, key=lambda ln: ln['x0'])
            t.update(text=f"{b['bullet']} {t['text']}", x0=b['x0'], bullet=b['bullet'], bullet_color=b['bullet_color'])
            lines.remove(b)
        else:
            b['text'] = b['bullet']
    return lines


def _slide_no(lines):
    """The printed slide number: the first of the lines that is only a number, or None."""
    return next((int(ln['text']) for ln in lines if PAGE_NO.fullmatch(ln['text'])), None)


def _running(lines):
    """Running header or footer lines as one text, without a printed slide number."""
    return ' | '.join(ln['text'] for ln in lines if not PAGE_NO.fullmatch(ln['text']))


def _bullet_levels(body, plain=False):
    """The bullets of a slide's body lines: level 1 when indented past the first bullet, else 0. plain=True records the model's
    reading, which knows no bullet characters or colours."""
    bullets = []
    for ln in body:
        if ln['bullet']:
            level = 0 if not bullets else (1 if ln['x0'] > bullets[0]['x0'] + 8 else 0)
            bullets.append(dict(char='•' if plain else ln['bullet'], color=None if plain else ln['bullet_color'], x0=ln['x0'], level=level, size=ln['size']))
    return bullets


def _align(x0, x1, w):
    """Alignment of a line from x0 to x1 on a page of width w: 'l', 'c' or 'r'."""
    mid = (x0 + x1) / 2
    return 'c' if abs(mid - w / 2) < w * 0.06 else ('r' if mid > w * 0.6 else 'l')


def _box(o):
    """x0, top, x1 and bottom of a pdfplumber object, rounded for the cache."""
    return {k: round(o[k], 1) for k in ('x0', 'top', 'x1', 'bottom')}


def _read_lines(page):
    """The text lines of a pdfplumber page: text, box, bullet and its colour, font, size and colour. Symbol-font characters are
    decoded, the page's own word gap is used when its text has no spaces, and a bullet drawn apart is joined to its text."""
    tolerance, lines = word_gap(page.chars), []
    for raw in page.extract_text_lines(return_chars=True, **({'x_tolerance': tolerance} if tolerance else {})):
        raw['text'] = symbol_decoded(raw['text'], raw['chars'])
        for ch in raw['chars']:
            ch['text'] = symbol_decoded(ch['text'], [ch])
        if raw['text'].strip():
            bullet, colour = _bullet(raw)
            text = LEAD_UNREADABLE.sub('• ' if bullet else '', raw['text'].strip(), count=1)
            lines.append(dict(text=text, **_box(raw), bullet=bullet, bullet_color=colour, **_line_style(raw['chars'])))
    return _join_bullets(lines)


def _title_lines(lines, ph):
    """The lines of the slide's title: the largest text in the top third, several lines if it wraps; [] if there is none."""
    zone = [ln for ln in lines if ph * 0.01 < ln['top'] < ph * TITLE_ZONE]
    if not zone:
        return []
    size = max(ln['size'] for ln in zone)
    largest = sorted((ln for ln in zone if ln['size'] >= size - 0.5), key=lambda ln: ln['top'])
    group = largest[:1]
    for ln in largest[1:]:
        if ln['top'] - group[-1]['bottom'] < size * 0.8:
            group.append(ln)
    return group


def _title_record(group, pw):
    """The title as the map stores it, from its lines: joined text, the first line's style, the box and the alignment."""
    if not group:
        return None
    first, x0, x1 = group[0], min(ln['x0'] for ln in group), max(ln['x1'] for ln in group)
    return dict(text=' '.join(ln['text'] for ln in group), size=max(ln['size'] for ln in group), **{k: first[k] for k in ('font', 'pdf_font', 'bold', 'italic', 'color')},
                top=min(ln['top'] for ln in group), bottom=max(ln['bottom'] for ln in group), x0=x0, x1=x1, align=_align(x0, x1, pw))


def _read_tables(page):
    """The boxes and row counts of the ruled tables on a page; the slide's background or a band is not a table."""
    if len(page.rects) + len(page.lines) < 6:
        return []
    found = []
    for t in page.find_tables():
        box = dict(zip(('x0', 'top', 'x1', 'bottom'), t.bbox))
        if area(box) <= 0.7 * float(page.width) * float(page.height) and len(t.rows) >= 2:
            found.append(dict(_box(box), rows=len(t.rows)))
    return found


def read_slide(page, page_no):
    """The record of one slide, read from its text layer and drawn objects (a pdfplumber page). Its fields are what
    SlideMap.pages holds: page, w, h, blank, title, lines, header, footer, slide_no, body (the dominant text style), bullets, n_body
    (number of body lines), images, rects, tables, figure, kind, terms, source ('text') and read (None: no reading merged yet)."""
    pw, ph = float(page.width), float(page.height)
    lines = _read_lines(page)
    heading = _title_lines(lines, ph)
    title, in_title = _title_record(heading, pw), {id(ln) for ln in heading}
    header = [ln for ln in lines if ln['bottom'] < ph * EDGE_ZONE and id(ln) not in in_title]
    footer = [ln for ln in lines if ln['top'] > ph * (1 - EDGE_ZONE)]
    edges = {id(ln) for ln in header + footer}
    body = [ln for ln in lines if id(ln) not in in_title | edges]
    style = style_of(body)
    rects = [dict(_box(r), fill=_hex(r.get('non_stroking_color')) if r.get('fill') else None, stroke=_hex(r.get('stroking_color')) if r.get('stroke') else None)
             for r in page.rects if r.get('fill') or r.get('stroke')]
    blank = not lines and is_blank(page)
    return dict(page=page_no, w=round(pw, 1), h=round(ph, 1), blank=blank, title=title, lines=lines, header=' | '.join(ln['text'] for ln in header),
                footer=_running(footer), slide_no=_slide_no(reversed(header + footer)), body=dict(zip(('font', 'size', 'color'), style)) if style else None,
                bullets=_bullet_levels(body), n_body=len(body), images=[_box(i) for i in page.images], rects=rects, tables=_read_tables(page),
                figure=has_figure(page), kind='admin' if blank else kind_of(title['text'] if title else ''),
                terms=dict(terms(' '.join(ln['text'] for ln in lines)).most_common(40)), source='text', read=None)


# ---------------------------------------------------------------------------------------------------- the map

class SlideMap:
    """One careful read of every slide, cached and reused by every later step.

    pages[i] is the record of slide i+1: text lines (position, font, size, colour), title, running header and footer, slide number,
    key terms, kind (content, divider, agenda, summary, admin), body style, bullets, images, filled shapes, tables, and
    source = 'text' (read from the PDF) or 'model' (from slide_reads.json). outline = the top-level bookmarks [(title, page)].
    pdf = the file to measure and render slides from: the deck, or its upright copy (pages.upright); positions are those of the
    slide as it is shown."""
    VERSION = 12

    def __init__(self, pdf, digest, outline, pages, median_title_size):
        """Use SlideMap.open(), or from_pdf() for the text layer alone. pages = the records of read_slide; outline = [(title, page)]."""
        self.pdf, self.digest, self.outline, self.pages, self.median_title_size = pdf, digest, outline, pages, median_title_size
        self.n = len(pages)
        self.notes, self.accepted = [], {}
        self._df = None

    @classmethod
    def from_pdf(cls, pdf_path, shown=None):
        """Read the bookmarks and the text layer of every slide of a PDF, without the cache and without the readings.
        shown = the same deck with every page upright (pages.upright), when that is another file."""
        shown = shown or pdf_path
        reader = PdfReader(pdf_path)
        outline = []
        for b in reader.outline:
            if not isinstance(b, list):
                try:
                    outline.append((b.title, reader.get_destination_page_number(b) + 1))
                except Exception:                        # a bookmark with a broken destination
                    outline.append((b.title, 0))
        try:
            with pdfplumber.open(shown) as doc:
                pages = [read_slide(page, i) for i, page in enumerate(doc.pages, 1)]
        except Exception as e:
            raise UserError(f'slides {pdf_path}: the PDF cannot be read page by page ({type(e).__name__}: {e}): ask for a fresh export') from None
        sizes = sorted(p['title']['size'] for p in pages if p['title'] and p['title']['size'])
        median = sizes[len(sizes) // 2] if sizes else 0
        cls._dividers(pages, median)
        return cls(os.path.abspath(shown), file_hash(pdf_path), outline, pages, median)

    @staticmethod
    def _dividers(pages, median):
        """Mark divider slides: nothing to learn, only a title. A content slide with a figure (a picture or a drawing between the
        edges) is never one. A divider is either
          - a title and at most two lines (a large title, or no other text), or
          - a cover: no title, or a title printed on many slides (the course name), and a block of at least REPEATED_LINES lines
            that also stands together on REPEATED - 1 other slides at least SPREAD slides away (course name, instructor, contact:
            the deck's other covers), with no more lines of its own than that (at most 3).
        Lines without a word of three letters (a symbol, an index, a date) count for neither."""
        def norm(t):
            return re.sub(r'\s+', ' ', t).strip().casefold()

        def wordy(t):
            return re.search(r'[^\W\d_]{3}', t)

        text = {p['page']: {norm(ln['text']) for ln in p['lines'] if wordy(ln['text'])} for p in pages}
        count = Counter(t for lines in text.values() for t in lines)
        for p in pages:
            if p['kind'] != 'content' or p.get('figure'):
                continue
            big = p['title'] and p['title']['size'] >= median * 1.1
            plain = not p['title'] or count[norm(p['title']['text'])] >= REPEATED         # no title, or the course name as one
            if p['title'] and not plain and p['n_body'] <= 2 and (big or p['n_body'] == 0):
                p['kind'] = 'divider'
                continue
            mine = text[p['page']]
            if not plain or len(mine) < REPEATED_LINES:
                continue
            twins = [q for q, lines in text.items() if abs(q - p['page']) >= SPREAD and len(mine & lines) >= REPEATED_LINES]
            shared = set().union(*(mine & text[q] for q in twins)) if len(twins) >= REPEATED - 1 else set()
            if len(shared) >= REPEATED_LINES and len(mine - shared) <= min(3, len(shared)):
                p['kind'] = 'divider'

    @classmethod
    def open(cls, pdf_path, work_dir):
        """The map of this PDF: the cache in work_dir when its content hash matches (else built and saved), with
        work_dir/slide_reads.json merged in. The cache holds only what the PDF says, so editing the readings never rebuilds it."""
        pdf_pages(pdf_path, 'slides')
        cache = os.path.join(work_dir, '_slide_map.json')
        smap, digest = None, file_hash(pdf_path)
        try:
            shown = page_geometry.upright(pdf_path, work_dir, digest)
        except Exception as e:
            raise UserError(f'slides {pdf_path}: a page cannot be read ({type(e).__name__}: {e}): ask for a fresh export') from None
        if os.path.exists(cache):
            d = load_json(cache, 'slide map cache')
            if d.get('version') == cls.VERSION and d.get('hash') == digest:
                smap = cls(os.path.abspath(shown), digest, [tuple(o) for o in d['outline']], d['pages'], d['median_title_size'])
        if smap is None:
            smap = cls.from_pdf(pdf_path, shown)
            save_json(cache, dict(version=cls.VERSION, hash=digest, n=smap.n, outline=smap.outline, median_title_size=smap.median_title_size, pages=smap.pages), indent=0)
        reads = os.path.join(work_dir, 'slide_reads.json')
        if os.path.exists(reads):
            smap.notes = smap.merge(load_json(reads, 'slide readings'))
        return smap

    # ---- the model's readings
    ALLOWED = {'title', 'kind', 'lines', 'title_color', 'diagram', 'background', 'note', 'force', 'checked'}       # fields of a reading

    def merge(self, reads):
        """Merge slide_reads.json (format: references/readings.md). Returns notes for the user; raises UserError for a malformed reading.
        A slide with a text layer keeps its PDF text, title and boxes unless "force" is true."""
        self.accepted, entries = check_readings(reads, 'slide_reads.json', 'slide', self.n, self.ALLOWED)
        notes = []
        for n, r, bad in entries:
            if r.get('kind') is not None and r['kind'] not in KINDS:
                raise bad(f'kind must be one of {KINDS}, got {r["kind"]!r}')
            for f in ('title', 'diagram', 'background', 'note'):
                if r.get(f) is not None and not isinstance(r[f], str):
                    raise bad(f'"{f}" must be text, got {r[f]!r}')
            if r.get('title_color') is not None and not (isinstance(r['title_color'], str) and re.fullmatch(r'#[0-9A-Fa-f]{6}', r['title_color'])):
                raise bad(f'"title_color" must be "#RRGGBB", got {r["title_color"]!r}')
            if r.get('lines') is not None and not isinstance(r['lines'], list):
                raise bad(f'"lines" must be a list of {{"text", "role", "box"}} objects, got {r["lines"]!r}')
            p = self.pages[n - 1]
            if r.get('lines') or r.get('title'):
                lines = self._lines(r, p['w'], p['h'], bad)             # validated even when the text layer is kept
                if p['source'] == 'text' and p['lines'] and not r.get('force'):
                    notes.append(f'slide {n} has a text layer: its text, title and boxes stay as read from the PDF (use "force": true to replace them)')
                else:
                    self._set_text(p, r, lines)
            if r.get('kind'):
                p['kind'] = r['kind']
            p['read'] = dict(diagram=r.get('diagram') or '', background=r.get('background') or '', note=r.get('note') or '', checked=bool(r.get('checked')))
            p['terms'] = dict(terms(' '.join([ln['text'] for ln in p['lines']] + [p['read']['diagram'], p['read']['note']])).most_common(40))
        self._df = None
        return notes

    @staticmethod
    def _lines(r, w, h, bad):
        """The reading's lines as map lines. A line without a box gets an even stack and approx=True (no position)."""
        given = list(r.get('lines') or [])
        if r.get('title') and not any(isinstance(ln, dict) and ln.get('role') == 'title' for ln in given):
            given.insert(0, dict(text=r['title'], role='title'))
        lines, row = [], 0
        for ln in given:
            if not isinstance(ln, dict) or set(ln) - {'text', 'box', 'role'} or not str(ln.get('text', '')).strip():
                raise bad(f'a line is {{"text": ..., "box": [x0, top, x1, bottom], "role": ...}}; got {ln!r}')
            role, box = ln.get('role', 'body'), ln.get('box')
            if role not in ROLES:
                raise bad(f'role must be one of {ROLES}, got {role!r}')
            if box is not None:
                if not (isinstance(box, (list, tuple)) and len(box) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in box) and box[0] < box[2] and box[1] < box[3]):
                    raise bad(f'box must be [x0, top, x1, bottom], fractions 0-1 of the slide, x0 < x1 and top < bottom; got {box}')
                x0, top, x1, bottom = box[0] * w, box[1] * h, box[2] * w, box[3] * h
            elif role == 'title':
                x0, top, x1, bottom = w * 0.1, h * 0.04, w * 0.9, h * 0.14
            else:
                x0, top, x1, bottom = w * 0.08, h * (0.2 + 0.06 * row), w * 0.92, h * (0.25 + 0.06 * row)
                row += 1
            lines.append(dict(text=str(ln['text']).strip(), x0=round(x0, 1), top=round(top, 1), x1=round(x1, 1), bottom=round(bottom, 1), bullet='•' if role == 'bullet' else None,
                              bullet_color=None, font='Sans', pdf_font='', bold=role in ('title', 'heading'), italic=False, size=max(8.0, min(72.0, round((bottom - top) / 1.2, 1))),
                              color='#000000', role=role, approx=box is None))
        return lines

    @staticmethod
    def _set_text(p, r, lines):
        """Replace a slide's text, title, header, footer, body style, bullets and kind by the model's reading."""
        titles = [ln for ln in lines if ln['role'] == 'title']
        body = [ln for ln in lines if ln['role'] not in ('title', 'header', 'footer')]
        edge = [ln for ln in lines if ln['role'] in ('header', 'footer')]
        p['lines'], p['title'] = lines, None
        if titles:
            x0, x1 = min(ln['x0'] for ln in titles), max(ln['x1'] for ln in titles)
            p['title'] = dict(text=' '.join(ln['text'] for ln in titles), size=max(ln['size'] for ln in titles), font='Sans', pdf_font='', bold=True, italic=False,
                              color=r.get('title_color') or '#000000', top=min(ln['top'] for ln in titles), bottom=max(ln['bottom'] for ln in titles), x0=x0, x1=x1, align=_align(x0, x1, p['w']))
        p['header'] = ' | '.join(ln['text'] for ln in lines if ln['role'] == 'header')
        p['footer'] = _running([ln for ln in lines if ln['role'] == 'footer'])
        p['slide_no'] = _slide_no(edge)
        p['n_body'] = len(body)
        p['body'] = dict(font='Sans', size=Counter(ln['size'] for ln in body).most_common(1)[0][0], color='#000000') if body else None
        p['bullets'] = _bullet_levels(body, plain=True)
        p['kind'] = kind_of(p['title']['text'] if p['title'] else '')
        if p['kind'] == 'content' and p['title'] and not body and not r.get('diagram'):
            p['kind'] = 'divider'
        p['source'] = 'model'

    # ---- queries
    def page(self, n):
        """The record of slide n (the fields are listed in read_slide)."""
        return self.pages[n - 1]

    def title(self, n):
        """The title text of slide n; '' when it has none."""
        t = self.page(n)['title']
        return t['text'] if t else ''

    def unread(self):
        """Slides with no text at all, not even a reading, that are not blank: the model must read them from contact sheets."""
        return [p['page'] for p in self.pages if not p['lines'] and not p.get('blank')]

    def checked(self):
        """The slides whose reading was accepted with "checked": true."""
        return {p['page'] for p in self.pages if p['read'] and p['read'].get('checked')}

    def suggest(self, text, k=8):
        """[(page, score, title)]: slides most likely to teach the question `text`, best first. Shared key terms, rare terms weigh more.
        A shortlist to review, not an answer."""
        q = terms(text)
        if not q:
            return []
        if self._df is None:
            self._df = Counter()
            for p in self.pages:
                self._df.update(set(p['terms']))
        out = []
        for p in self.pages:
            if p['kind'] in ('admin', 'agenda'):
                continue
            title = (p['title'] or {}).get('text', '')
            s = sum(math.log(1 + self.n / (1 + self._df[t])) * min(q[t], 3) for t in q if t in p['terms']) + 0.5 * sum(1 for t in q if t in title.lower())
            if s > 0:
                out.append((p['page'], round(s, 2), title))
        return sorted(out, key=lambda x: -x[1])[:k]

    def find_text(self, n, text):
        """Box (x0, top, x1, bottom) of the first positioned line of slide n that contains `text` (case-insensitive), or None."""
        t = text.lower()
        for ln in self.page(n)['lines']:
            if t in ln['text'].lower() and not ln.get('approx'):
                return (ln['x0'], ln['top'], ln['x1'], ln['bottom'])
        return None
