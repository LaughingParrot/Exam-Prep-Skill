"""scan.py: read every document once, verify the reading, and keep the result for the other steps.

    python3 scan.py slides SLIDES.pdf WORK [--sheets PAGES] [--style PAGES] [--check | --chapters] [--suggest TEXT]
    python3 scan.py docs   WORK FILE.pdf [FILE.pdf ...]

One pipeline for both commands; run the command again after every change until it prints STATUS: CLEAN.
  1. READ     text layers are read exactly from the PDF (positions, fonts and colours for slides; layout text for documents)
  2. MODEL    pages without text are rendered into contact sheets (WORK/sheets/*_read_*.png); the model views them and writes its
              reading into WORK/slide_reads.json or WORK/typed/<id>_reads.json (formats: references/readings.md)
  3. MERGE    the readings are merged, so later steps treat them like text read from the PDF
  4. VERIFY   automatic checks (base.Report); pages with a doubt get review sheets (WORK/sheets/*_review_*.png), and the model
              fixes the reading or accepts the page with "checked": true
Products in WORK: _slide_map.json (cache, keyed by the PDF's content hash), titles.txt, slides_verification.json, chapters.json,
typed/<id>.json and .txt (typed version, with an identification profile), typed/<id>_verification.json, sheets/.

Sections:  1 helpers   2 sheets   3 SlideMap   4 SlideVerifier   5 chapters   6 TypedDoc   7 DocVerifier   8 command line
SlideMap is what build.py and plan.py use. Slide coordinates are PDF points from the top-left.
"""
import argparse
import difflib
import glob
import math
import os
import re
import statistics
import tempfile
import textwrap
import unicodedata
from collections import Counter

import pdfplumber
from PIL import Image, ImageChops, ImageDraw, ImageFont
from pypdf import PdfReader

from base import Report, UserError, atomic_write, cli, file_hash, load_json, pdf_pages, save_image, save_json, status
from typeset import family_of

# ---------------------------------------------------------------------------------------------------- 1. helpers

TITLE_ZONE, EDGE_ZONE = 0.33, 0.08      # the title is looked for in the top third; running headers and footers in the outer 8 %
FIGURE_SHARE, FIGURE_SHAPES = 0.02, 6   # pictures covering 2 % of a slide or a page, or 6 drawn shapes, between its edges, are a figure
REPEATED = 3                            # a line printed on this many slides is the deck's boilerplate (course name, instructor, footer)
REPEATED_LINES = 3                      # a cover slide prints at least this many boilerplate lines
SPREAD = 10                             # ... that recur together this many slides apart (a slide built up step by step repeats lines nearby)
BULLETS = '•●○◦▪■□►▸➢➤✓✔-–—*·'
UNREADABLE = r'\(cid:\d+\)|[\ufffd\ue000-\uf8ff\U000f0000-\U0010fffd]'   # glyphs with no text: (cid:n), replacement and private-use characters
LEAD_UNREADABLE = re.compile(r'^\s*(?:' + UNREADABLE + r')\s*', re.M)           # one at the start of a line is a bullet drawn with a symbol font
# The Symbol font (Windows "Symbol", "SymbolMT") places its glyphs at U+F020-U+F0FF: Greek, maths and arrows. Decoded with the
# Adobe Symbol encoding, a slide's Σ, δ, ∈, ⊆, → read as themselves instead of as unreadable private-use characters.
_SYM_GREEK = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz',
                      'ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖαβχδεφγηιϕκλμνοπθρστυϖωξψζ'))
_SYM_OTHER = {0x22: '∀', 0x24: '∃', 0x27: '∋', 0x2A: '∗', 0x2D: '−', 0x40: '≅', 0x5C: '∴', 0x5E: '⊥', 0x7E: '∼',
              0xA1: 'ϒ', 0xA2: '′', 0xA3: '≤', 0xA4: '⁄', 0xA5: '∞', 0xA6: 'ƒ', 0xA7: '♣', 0xA8: '♦', 0xA9: '♥', 0xAA: '♠',
              0xAB: '↔', 0xAC: '←', 0xAD: '↑', 0xAE: '→', 0xAF: '↓', 0xB0: '°', 0xB1: '±', 0xB2: '″', 0xB3: '≥', 0xB4: '×',
              0xB5: '∝', 0xB6: '∂', 0xB7: '•', 0xB8: '÷', 0xB9: '≠', 0xBA: '≡', 0xBB: '≈', 0xBC: '…', 0xC0: 'ℵ', 0xC1: 'ℑ',
              0xC2: 'ℜ', 0xC3: '℘', 0xC4: '⊗', 0xC5: '⊕', 0xC6: '∅', 0xC7: '∩', 0xC8: '∪', 0xC9: '⊃', 0xCA: '⊇', 0xCB: '⊄',
              0xCC: '⊂', 0xCD: '⊆', 0xCE: '∈', 0xCF: '∉', 0xD0: '∠', 0xD1: '∇', 0xD2: '®', 0xD3: '©', 0xD4: '™', 0xD5: '∏',
              0xD6: '√', 0xD7: '⋅', 0xD8: '¬', 0xD9: '∧', 0xDA: '∨', 0xDB: '⇔', 0xDC: '⇐', 0xDD: '⇑', 0xDE: '⇒', 0xDF: '⇓',
              0xE0: '◊', 0xE1: '〈', 0xE5: '∑', 0xF1: '〉', 0xF2: '∫'}
SYMBOL_FONT = {0xF000 + ord(k): v for k, v in _SYM_GREEK.items()}
SYMBOL_FONT.update({0xF000 + k: v for k, v in _SYM_OTHER.items()})
SYMBOL_FONT.update({0xF000 + k: chr(k) for k in b'!#%&()+,./0123456789:;<=>?[]_{|}'})


def _symbol_decoded(text, chars):
    """text with the private-use codes of the Symbol font turned into the characters they show, when chars use that font."""
    if any('symbol' in ch['fontname'].lower() for ch in chars):
        return text.translate(SYMBOL_FONT)
    return text


STOP = set('''a an the and or of to in on for with by from at as is are was were be been being this that these those it its which what
when where who how why not no yes can will would should could may might must do does did has have had into than then there their them
they we you your our us he she his her i if else so such each any all both either neither over under per via also more most less least
only just very same other another between within without about above below up down out one two three four five six seven eight nine
ten first second third use used using given find show let following example examples slide slides figure fig chapter module unit
lecture part section page'''.split())
ADMIN = re.compile(r'^\s*(thank|questions?\b|q\s*&\s*a|any questions|references?|bibliography|acknowledg)', re.I)
AGENDA = re.compile(r"^\s*((today'?s|today’s|lecture|session)\s+)?(agenda|outline|contents|table of contents|overview|plan of (the )?(talk|lecture)"
                    r"|points? to be covered|topics?( to be)? covered|learning (objectives|outcomes))\b", re.I)
SUMMARY = re.compile(r'^\s*(summary|recap|review|conclusions?|key takeaways)\b', re.I)
KINDS = ('content', 'divider', 'agenda', 'summary', 'admin')
ROLES = ('title', 'heading', 'body', 'bullet', 'caption', 'label', 'header', 'footer')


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
    lone = [l for l in lines if l['bullet'] and len(re.sub(r'\s', '', l['text'])) <= 2]
    for b in lone:
        mid = (b['top'] + b['bottom']) / 2
        right = [l for l in lines if l not in lone and abs((l['top'] + l['bottom']) / 2 - mid) < b['size'] * 0.5 and 0 <= l['x0'] - b['x1'] < b['size'] * 3]
        if right:
            t = min(right, key=lambda l: l['x0'])
            t.update(text=f"{b['bullet']} {t['text']}", x0=b['x0'], bullet=b['bullet'], bullet_color=b['bullet_color'])
            lines.remove(b)
        else:
            b['text'] = b['bullet']
    return lines


def _style_of(lines):
    """(font, size, colour) of most of the text: counted by characters, so short lines (bullets, labels) do not outvote it."""
    count = Counter()
    for l in lines:
        count[(l['font'], l['size'], l['color'])] += len(l['text'])
    return count.most_common(1)[0][0]


def _terms(text):
    return Counter(w for w in re.findall(r'[a-zA-Z][a-zA-Z\-]{2,}', text.lower()) if w not in STOP)


def _kind(title):
    return 'admin' if ADMIN.search(title) else 'agenda' if AGENDA.search(title) else 'summary' if SUMMARY.search(title) else 'content'


def _align(x0, x1, w):
    mid = (x0 + x1) / 2
    return 'c' if abs(mid - w / 2) < w * 0.06 else ('r' if mid > w * 0.6 else 'l')


def _garbled(text):
    """Count of unreadable characters (UNREADABLE), except one that starts a line: that is a bullet."""
    return len(re.findall(UNREADABLE, LEAD_UNREADABLE.sub('', text)))


def _normal(text):
    """Letters and digits only, lower case: the form in which two readings of one text are compared."""
    return re.sub(r'[^0-9a-z]+', '', unicodedata.normalize('NFKC', text).lower())


def _accepted(reads, where):
    """The "accept" field of a readings file: {finding code: reason} for findings about the whole document."""
    acc = reads.get('accept') or {}
    if not isinstance(acc, dict) or not all(isinstance(v, str) and v.strip() for v in acc.values()):
        raise UserError(f'{where}: "accept" must be {{"code": "reason it is fine"}}')
    return acc


# ---------------------------------------------------------------------------------------------------- 2. rendering and sheets

LAYOUT = {1: (1, 1), 2: (1, 2), 4: (2, 2)}     # tiles per sheet -> (columns, rows)
GAP = 6


class PageImages:
    """Renders the pages of one PDF. Use as a context manager."""

    def __init__(self, pdf_path):
        self.pdf_path, self.doc = pdf_path, None

    def __enter__(self):
        self.doc = pdfplumber.open(self.pdf_path)
        return self

    def __exit__(self, *exc):
        self.doc.close()

    def render(self, n, dpi=72):
        return self.doc.pages[n - 1].to_image(resolution=dpi).original.convert('RGB')


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                    # old Pillow: one fixed size
        return ImageFont.load_default()


def labelled(img, text):
    """Copy of the image with `text` boxed in its top-left corner."""
    img = img.copy()
    draw = ImageDraw.Draw(img)
    font = _font(max(14, img.height // 18))
    box = draw.textbbox((6, 4), text, font=font)
    draw.rectangle((box[0] - 4, box[1] - 2, box[2] + 4, box[3] + 2), fill='white', outline='#C00000')
    draw.text((6, 4), text, fill='#C00000', font=font)
    return img


def write_sheets(tiles, folder, prefix, per_sheet):
    """Tile [(page, image)] into folder/prefix_001.png ...; earlier sheets with this prefix are removed. Returns [(path, [pages])]."""
    cols = LAYOUT[per_sheet][0]
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(folder, f'{prefix}_*.png')):
        os.remove(old)
    made = []
    for start in range(0, len(tiles), per_sheet):
        group = tiles[start:start + per_sheet]
        w, h = max(t.width for _, t in group), max(t.height for _, t in group)
        used_cols, used_rows = min(cols, len(group)), -(-len(group) // cols)      # no empty tiles on a short last sheet
        sheet = Image.new('RGB', (used_cols * w + (used_cols - 1) * GAP, used_rows * h + (used_rows - 1) * GAP), '#808080')
        for k, (_, tile) in enumerate(group):
            sheet.paste(tile, ((k % cols) * (w + GAP), (k // cols) * (h + GAP)))
        path = os.path.join(folder, f'{prefix}_{start // per_sheet + 1:03d}.png')
        save_image(sheet, path)
        made.append((path, [n for n, _ in group]))
    return made


def ink_mask(img, threshold=60):
    """White where a pixel differs clearly from the page's background (its most common grey level)."""
    gray = img.convert('L')
    hist = gray.histogram()
    background = max(range(256), key=hist.__getitem__)
    return ImageChops.difference(gray, Image.new('L', gray.size, background)).point(lambda v: 255 if v > threshold else 0)


def ink_share(mask):
    return mask.histogram()[255] / (mask.width * mask.height)


# ---------------------------------------------------------------------------------------------------- 3. SlideMap

def has_figure(page, tables=()):
    """True if a page holds a figure between its edges: pictures covering FIGURE_SHARE of it (a background picture does not count),
    or FIGURE_SHAPES drawn shapes outside the boxes `tables` (whose ruling is a table, read as text)."""
    pw, ph = float(page.width), float(page.height)
    area = lambda o: (o['x1'] - o['x0']) * (o['bottom'] - o['top'])
    inside = lambda o: (ph * EDGE_ZONE < o['top'] and o['bottom'] < ph * (1 - EDGE_ZONE) and area(o) < 0.6 * pw * ph
                        and not any(t[0] - 2 <= o['x0'] and o['x1'] <= t[2] + 2 and t[1] - 2 <= o['top'] and o['bottom'] <= t[3] + 2 for t in tables))
    pictured = sum(area(i) for i in page.images if inside(i)) / (pw * ph)
    drawn = sum(1 for o in list(page.rects) + list(page.lines) + list(page.curves) if inside(o))
    return pictured >= FIGURE_SHARE or drawn >= FIGURE_SHAPES


def read_slide(page, page_no):
    """Everything the map records about one slide that has a text layer."""
    pw, ph = float(page.width), float(page.height)
    lines = []
    for ln in page.extract_text_lines(return_chars=True):
        ln['text'] = _symbol_decoded(ln['text'], ln['chars'])
        for ch in ln['chars']:
            ch['text'] = _symbol_decoded(ch['text'], [ch])
        if ln['text'].strip():
            bullet, bcolor = _bullet(ln)
            text = LEAD_UNREADABLE.sub('• ' if bullet else '', ln['text'].strip(), count=1)
            lines.append(dict(text=text, x0=round(ln['x0'], 1), top=round(ln['top'], 1), x1=round(ln['x1'], 1), bottom=round(ln['bottom'], 1),
                              bullet=bullet, bullet_color=bcolor, **_line_style(ln['chars'])))

    lines = _join_bullets(lines)
    title, title_ids = None, set()                      # the largest text in the top third (several lines if it wraps)
    zone = [l for l in lines if ph * 0.01 < l['top'] < ph * TITLE_ZONE]
    if zone:
        size = max(l['size'] for l in zone)
        tl = sorted([l for l in zone if l['size'] >= size - 0.5], key=lambda l: l['top'])
        group = [tl[0]]
        for l in tl[1:]:
            if l['top'] - group[-1]['bottom'] < size * 0.8:
                group.append(l)
        g = group[0]
        x0, x1 = min(l['x0'] for l in group), max(l['x1'] for l in group)
        title = dict(text=' '.join(l['text'] for l in group), size=size, font=g['font'], pdf_font=g['pdf_font'], bold=g['bold'], italic=g['italic'], color=g['color'],
                     top=g['top'], bottom=group[-1]['bottom'], x0=x0, x1=x1, align=_align(x0, x1, pw))
        title_ids = {id(l) for l in group}

    header = [l for l in lines if l['bottom'] < ph * EDGE_ZONE and id(l) not in title_ids]
    footer = [l for l in lines if l['top'] > ph * (1 - EDGE_ZONE)]
    body = [l for l in lines if id(l) not in title_ids and l not in header and l not in footer]
    slide_no = next((int(l['text']) for l in reversed(header + footer) if re.fullmatch(r'\d{1,4}', l['text'])), None)
    body_style = None
    if body:
        f, s, c = _style_of(body)
        body_style = dict(font=f, size=s, color=c)
    bullets = []
    for l in body:
        if l['bullet']:
            level = 0 if not bullets else (1 if l['x0'] > bullets[0]['x0'] + 8 else 0)
            bullets.append(dict(char=l['bullet'], color=l['bullet_color'], x0=l['x0'], level=level, size=l['size']))

    box = lambda o: dict(x0=round(o['x0'], 1), top=round(o['top'], 1), x1=round(o['x1'], 1), bottom=round(o['bottom'], 1))
    images = [box(i) for i in page.images]
    rects = [dict(box(r), fill=_hex(r.get('non_stroking_color')) if r.get('fill') else None, stroke=_hex(r.get('stroking_color')) if r.get('stroke') else None)
             for r in page.rects if r.get('fill') or r.get('stroke')]
    figure = has_figure(page)
    tables = []
    if len(page.rects) + len(page.lines) >= 6:
        for t in page.find_tables():
            x0, top, x1, bottom = t.bbox
            if (x1 - x0) * (bottom - top) <= 0.7 * pw * ph and len(t.rows) >= 2:          # not the background or a band
                tables.append(dict(x0=round(x0, 1), top=round(top, 1), x1=round(x1, 1), bottom=round(bottom, 1), rows=len(t.rows)))
    return dict(page=page_no, w=round(pw, 1), h=round(ph, 1), title=title, lines=lines, header=' | '.join(l['text'] for l in header),
                footer=' | '.join(l['text'] for l in footer if not re.fullmatch(r'\d{1,4}', l['text'])), slide_no=slide_no, body=body_style,
                bullets=bullets, n_body=len(body), images=images, rects=rects, tables=tables, figure=figure, kind=_kind(title['text'] if title else ''),
                terms=dict(_terms(' '.join(l['text'] for l in lines)).most_common(40)), source='text', read=None)


class SlideMap:
    """One careful read of every slide, cached and reused by every later step.

    pages[i] is the record of slide i+1: text lines (position, font, size, colour), title, running header and footer, slide number,
    key terms, kind (content, divider, agenda, summary, admin), body style, bullets, images, filled shapes, tables, and
    source = 'text' (read from the PDF) or 'model' (from slide_reads.json). outline = the top-level bookmarks [(title, page)]."""
    VERSION = 8

    def __init__(self, pdf, digest, outline, pages, median_title_size):
        self.pdf, self.digest, self.outline, self.pages, self.median_title_size = pdf, digest, outline, pages, median_title_size
        self.n = len(pages)
        self.notes, self.accepted = [], {}
        self._df = None

    @classmethod
    def from_pdf(cls, pdf_path):
        reader = PdfReader(pdf_path)
        outline = []
        for b in reader.outline:
            if not isinstance(b, list):
                try:
                    outline.append((b.title, reader.get_destination_page_number(b) + 1))
                except Exception:                        # a bookmark with a broken destination
                    outline.append((b.title, 0))
        try:
            with pdfplumber.open(pdf_path) as doc:
                pages = [read_slide(page, i) for i, page in enumerate(doc.pages, 1)]
        except Exception as e:
            raise UserError(f'slides {pdf_path}: the PDF cannot be read page by page ({type(e).__name__}: {e}): ask for a fresh export') from None
        sizes = sorted(p['title']['size'] for p in pages if p['title'] and p['title']['size'])
        median = sizes[len(sizes) // 2] if sizes else 0
        cls._dividers(pages, median)
        return cls(os.path.abspath(pdf_path), file_hash(pdf_path), outline, pages, median)

    @staticmethod
    def _dividers(pages, median):
        """Mark divider slides: nothing to learn, only a title. A content slide with a figure (a picture or a drawing between the
        edges) is never one. A divider is either
          - a title and at most two lines (a large title, or no other text), or
          - a cover: no title, or a title printed on many slides (the course name), and a block of at least REPEATED_LINES lines
            that also stands together on REPEATED - 1 other slides at least SPREAD slides away (course name, instructor, contact:
            the deck's other covers), with no more lines of its own than that (at most 3).
        Lines without a word of three letters (a symbol, an index, a date) count for neither."""
        norm = lambda t: re.sub(r'\s+', ' ', t).strip().casefold()
        wordy = lambda t: re.search(r'[^\W\d_]{3}', t)
        text = {p['page']: {norm(l['text']) for l in p['lines'] if wordy(l['text'])} for p in pages}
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
        if os.path.exists(cache):
            d = load_json(cache, 'slide map cache')
            if d.get('version') == cls.VERSION and d.get('hash') == digest:
                smap = cls(os.path.abspath(pdf_path), digest, [tuple(o) for o in d['outline']], d['pages'], d['median_title_size'])
        if smap is None:
            smap = cls.from_pdf(pdf_path)
            save_json(cache, dict(version=cls.VERSION, hash=digest, n=smap.n, outline=smap.outline, median_title_size=smap.median_title_size, pages=smap.pages), indent=0)
        reads = os.path.join(work_dir, 'slide_reads.json')
        if os.path.exists(reads):
            smap.notes = smap.merge(load_json(reads, 'slide readings'))
        return smap

    # ---- the model's readings
    ALLOWED = {'title', 'kind', 'lines', 'title_color', 'diagram', 'background', 'note', 'force', 'checked'}

    def merge(self, reads):
        """Merge slide_reads.json (format: references/readings.md). Returns notes for the user; raises UserError for a malformed reading.
        A slide with a text layer keeps its PDF text, title and boxes unless "force" is true."""
        if not isinstance(reads, dict):
            raise UserError('slide_reads.json must be an object: {"<slide number>": {reading}, "accept": {...}}')
        self.accepted = _accepted(reads, 'slide_reads.json')
        notes = []
        for key, r in reads.items():
            if key == 'accept':
                continue
            if not key.isdigit() or not 1 <= int(key) <= self.n:
                raise UserError(f'slide_reads.json: {key!r} is not a slide number of this deck (1-{self.n})')
            n, bad = int(key), lambda msg: UserError(f'slide_reads.json, slide {key}: {msg}')
            if not isinstance(r, dict):
                raise bad(f'a reading is an object {{"title": ..., "lines": [...], ...}}; got {r!r}')
            if set(r) - self.ALLOWED:
                raise bad(f'unknown fields {sorted(set(r) - self.ALLOWED)}; allowed: {sorted(self.ALLOWED)}')
            if r.get('kind') is not None and r['kind'] not in KINDS:
                raise bad(f'kind must be one of {KINDS}, got {r["kind"]!r}')
            for f in ('title', 'diagram', 'background', 'note'):
                if r.get(f) is not None and not isinstance(r[f], str):
                    raise bad(f'"{f}" must be text, got {r[f]!r}')
            for f in ('force', 'checked'):
                if f in r and not isinstance(r[f], bool):
                    raise bad(f'"{f}" must be true or false, got {r[f]!r}')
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
            p['terms'] = dict(_terms(' '.join([l['text'] for l in p['lines']] + [p['read']['diagram'], p['read']['note']])).most_common(40))
        self._df = None
        return notes

    @staticmethod
    def _lines(r, w, h, bad):
        """The reading's lines as map lines. A line without a box gets an even stack and approx=True (no position)."""
        given = list(r.get('lines') or [])
        if r.get('title') and not any(l.get('role') == 'title' for l in given):
            given.insert(0, dict(text=r['title'], role='title'))
        lines, row = [], 0
        for l in given:
            if not isinstance(l, dict) or set(l) - {'text', 'box', 'role'} or not str(l.get('text', '')).strip():
                raise bad(f'a line is {{"text": ..., "box": [x0, top, x1, bottom], "role": ...}}; got {l!r}')
            role, box = l.get('role', 'body'), l.get('box')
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
            lines.append(dict(text=str(l['text']).strip(), x0=round(x0, 1), top=round(top, 1), x1=round(x1, 1), bottom=round(bottom, 1), bullet='•' if role == 'bullet' else None,
                              bullet_color=None, font='Sans', pdf_font='', bold=role in ('title', 'heading'), italic=False, size=max(8.0, min(72.0, round((bottom - top) / 1.2, 1))),
                              color='#000000', role=role, approx=box is None))
        return lines

    @staticmethod
    def _set_text(p, r, lines):
        """Replace a slide's text, title, header, footer, body style, bullets and kind by the model's reading."""
        titles = [l for l in lines if l['role'] == 'title']
        body = [l for l in lines if l['role'] not in ('title', 'header', 'footer')]
        edge = [l for l in lines if l['role'] in ('header', 'footer')]
        p['lines'], p['title'] = lines, None
        if titles:
            x0, x1 = min(l['x0'] for l in titles), max(l['x1'] for l in titles)
            p['title'] = dict(text=' '.join(l['text'] for l in titles), size=max(l['size'] for l in titles), font='Sans', pdf_font='', bold=True, italic=False,
                              color=r.get('title_color') or '#000000', top=min(l['top'] for l in titles), bottom=max(l['bottom'] for l in titles), x0=x0, x1=x1, align=_align(x0, x1, p['w']))
        p['header'] = ' | '.join(l['text'] for l in lines if l['role'] == 'header')
        p['footer'] = ' | '.join(l['text'] for l in lines if l['role'] == 'footer' and not re.fullmatch(r'\d{1,4}', l['text']))
        p['slide_no'] = next((int(l['text']) for l in edge if re.fullmatch(r'\d{1,4}', l['text'])), None)
        p['n_body'] = len(body)
        p['body'] = dict(font='Sans', size=Counter(l['size'] for l in body).most_common(1)[0][0], color='#000000') if body else None
        p['bullets'] = []
        for l in body:
            if l['bullet']:
                level = 0 if not p['bullets'] else (1 if l['x0'] > p['bullets'][0]['x0'] + 8 else 0)
                p['bullets'].append(dict(char='•', color=None, x0=l['x0'], level=level, size=l['size']))
        p['kind'] = _kind(p['title']['text'] if p['title'] else '')
        if p['kind'] == 'content' and p['title'] and not body and not r.get('diagram'):
            p['kind'] = 'divider'
        p['source'] = 'model'

    # ---- queries
    def page(self, n):
        return self.pages[n - 1]

    def title(self, n):
        t = self.page(n)['title']
        return t['text'] if t else ''

    def unread(self):
        """Slides with no text at all, not even a reading: the model must read them from contact sheets."""
        return [p['page'] for p in self.pages if not p['lines']]

    def checked(self):
        return {p['page'] for p in self.pages if p['read'] and p['read'].get('checked')}

    def suggest(self, text, k=8):
        """[(page, score, title)]: slides most likely to teach the question `text`, best first. Shared key terms, rare terms weigh more.
        A shortlist to review, not an answer."""
        q = _terms(text)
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
        for l in self.page(n)['lines']:
            if t in l['text'].lower() and not l.get('approx'):
                return (l['x0'], l['top'], l['x1'], l['bottom'])
        return None


# ---------------------------------------------------------------------------------------------------- 4. SlideVerifier

class SlideVerifier:
    """Checks that every slide was read properly. run() -> Report; review_tiles() -> the slides the model should look at."""
    GARBLED = 0.03        # share of unreadable characters that marks a broken text layer
    PICTURE = 0.5         # share of the slide covered by images that marks a mostly-picture slide
    BACKGROUND = 0.85     # a picture covering more of the slide is its background (a template's watermark), not content
    OUTSIDE = 0.15        # share of a read slide's ink outside every line box that suggests missing text or figures
    OUTSIDE_DRAWN = 0.5   # the same when the reading describes a diagram

    def __init__(self, smap):
        self.smap = smap
        self.report = Report('slides', smap.checked(), smap.accepted)
        self.outside = {}                                # page -> box (fractions) of ink outside every line box

    def run(self):
        smap, rep = self.smap, self.report
        sizes = Counter((round(p['w']), round(p['h'])) for p in smap.pages)
        common = sizes.most_common(1)[0][0]
        for p in smap.pages:
            n = p['page']
            if not p['lines']:
                rep.add('error', n, 'unread', 'no text layer and no reading: view its contact sheet and add it to slide_reads.json')
            if (round(p['w']), round(p['h'])) != common:
                rep.add('warn', n, 'odd-size', f'page size {p["w"]:g}x{p["h"]:g} differs from the deck ({common[0]}x{common[1]})')
            if p['source'] == 'text' and p['lines']:
                self._text_layer(p)
        with PageImages(smap.pdf) as images:
            for p in smap.pages:
                if p['source'] == 'model':
                    self._reading(p, images)
        return rep

    def _text_layer(self, p):
        n, text = p['page'], '\n'.join(l['text'] for l in p['lines'])
        broken = _garbled(text)
        if text and (broken >= 3 or broken / len(text) > self.GARBLED):
            self.report.add('warn', n, 'garbled', 'the text layer has unreadable characters: read the slide from its picture and use "force": true')
        area = p['w'] * p['h']
        pictured = sum(a for a in ((i['x1'] - i['x0']) * (i['bottom'] - i['top']) for i in p['images']) if a < self.BACKGROUND * area) / area
        if pictured >= self.PICTURE and len(p['lines']) <= 3 and not (p['read'] and p['read']['diagram']):
            self.report.add('warn', n, 'mostly-picture', 'mostly a picture with little text: if it shows a diagram, table or formula, describe it in "diagram" or "note"')

    def _reading(self, p, images):
        n, rep, lines = p['page'], self.report, p['lines']
        rep.add('warn', n, 'review', 'read by the model: view its review sheet; if the boxes and text match the slide, set "checked": true')
        if p['kind'] == 'content' and not p['title']:
            rep.add('warn', n, 'no-title', 'the reading has no title line (role "title"): add it, or accept the slide with "checked": true')
        unread = [l['text'] for l in lines if '?' in l['text']]
        if unread:
            rep.add('warn', n, 'unreadable', f'{len(unread)} line(s) contain "?" (words that could not be read), e.g. {unread[0][:40]!r}')
        boxed = [l for l in lines if not l.get('approx')]
        if len(boxed) < len(lines):
            rep.add('info', n, 'no-boxes', f'{len(lines) - len(boxed)} line(s) have no box: they have no position, and ink coverage is not checked')
        for i, a in enumerate(boxed):
            for b in boxed[i + 1:]:
                if self._overlap(a, b) > 0.5:
                    rep.add('warn', n, 'overlap', f'boxes of {a["text"][:25]!r} and {b["text"][:25]!r} overlap: one of them is misplaced')
        if boxed and len(boxed) >= max(1, len(lines) // 2):
            self._coverage(p, boxed, images.render(n, 36))

    @staticmethod
    def _overlap(a, b):
        w = min(a['x1'], b['x1']) - max(a['x0'], b['x0'])
        h = min(a['bottom'], b['bottom']) - max(a['top'], b['top'])
        if w <= 0 or h <= 0:
            return 0
        return w * h / min((a['x1'] - a['x0']) * (a['bottom'] - a['top']), (b['x1'] - b['x0']) * (b['bottom'] - b['top']))

    def _coverage(self, p, boxed, img):
        """Is there drawing or text outside every line the model wrote down?"""
        k, pad = img.width / p['w'], 8
        covered = Image.new('L', img.size, 0)
        draw = ImageDraw.Draw(covered)
        for l in boxed:
            draw.rectangle(((l['x0'] - pad) * k, (l['top'] - pad) * k, (l['x1'] + pad) * k, (l['bottom'] + pad) * k), fill=255)
        mask = ink_mask(img)
        rest = ImageChops.multiply(mask, ImageChops.invert(covered))
        total, left = mask.histogram()[255], rest.histogram()[255]
        share = left / max(total, 1)
        drawn = bool(p['read'] and p['read']['diagram'])
        if share > (self.OUTSIDE_DRAWN if drawn else self.OUTSIDE) and left / (img.width * img.height) > 0.004:
            x0, t, x1, b = rest.getbbox()
            self.outside[p['page']] = (x0 / img.width, t / img.height, x1 / img.width, b / img.height)
            self.report.add('warn', p['page'], 'ink-outside', f'{share:.0%} of the ink lies outside every line box (x {x0 / img.width:.0%}-{x1 / img.width:.0%}, '
                            f'y {t / img.height:.0%}-{b / img.height:.0%}): text or a figure may be missing' + ('' if drawn else '; describe a diagram in "diagram"'))

    def review_tiles(self, images, dpi=72):
        """[(page, image)] for every slide the model read and every slide with a warning: red numbered boxes are the reading's lines,
        a blue box is ink no line covers."""
        pages = sorted({p['page'] for p in self.smap.pages if p['source'] == 'model'} | {n for n in self.report.open_pages() if self.smap.page(n)['lines']})
        tiles = []
        for n in pages:
            p, img = self.smap.page(n), images.render(n, dpi)
            k, draw, font = img.width / p['w'], ImageDraw.Draw(img), _font(max(11, img.height // 40))
            for i, l in enumerate(p['lines'], 1):
                if p['source'] == 'model' and not l.get('approx'):
                    draw.rectangle((l['x0'] * k, l['top'] * k, l['x1'] * k, l['bottom'] * k), outline='#C00000', width=2)
                    draw.text((l['x0'] * k + 2, l['top'] * k + 1), str(i), fill='#C00000', font=font)
            if n in self.outside:
                x0, t, x1, b = self.outside[n]
                draw.rectangle((x0 * img.width, t * img.height, x1 * img.width, b * img.height), outline='#0050C8', width=3)
            tiles.append((n, labelled(img, f'p.{n}')))
        return tiles


# ---------------------------------------------------------------------------------------------------- 5. chapters

CUE = re.compile(r'^\s*(module|chapter|unit|lecture|lec|part|week|session|topic)\s*[-:#.]?\s*([0-9]+|[ivxlc]+\b|[a-h]\b)', re.I)
NEAR, PERSIST = 3, 3     # a bookmark this close to a boundary sits on it; a header or title style must last this long to count
STRONG = ('cue', 'header', 'divider')


def check_bookmarks(smap):
    """When the user says the bookmarks are the chapters: each top-level bookmark points at an existing slide, in order."""
    problems, last = [], 0
    for title, p in smap.outline:
        if not 1 <= p <= smap.n:
            problems.append(f'"{title}" points to page {p}; the deck has {smap.n} slides')
        elif p < last:
            problems.append(f'"{title}" (p.{p}) comes before the previous bookmark (p.{last})')
        last = max(last, p)
    return problems


def _words(s):
    return set(re.findall(r'[a-z0-9]{3,}', s.lower()))


def _similar(a, b):
    """Share of the words of title a that are in title b."""
    wa = _words(a)
    return len(wa & _words(b)) / len(wa) if wa else 0.0


def _changes(values, n):
    """Pages where the value differs from the page before and then stays for PERSIST pages."""
    return {p for p in range(2, n + 1) if values.get(p) and values[p] != values.get(p - 1) and all(values.get(q) == values[p] for q in range(p, min(n, p + PERSIST - 1) + 1))}


def signals(smap):
    """{page: {signal: True}}: strong = cue (a 'Module 3' style title), divider, header (a running header changes);
    medium = renumber (the printed slide number restarts), style (the title style changes)."""
    sig, headers, styles, last_no = {p: {} for p in range(1, smap.n + 1)}, {}, {}, None
    for p in range(1, smap.n + 1):
        rec = smap.page(p)
        if CUE.match(smap.title(p)):
            sig[p]['cue'] = True
        if rec['kind'] == 'divider' and p > 1:
            sig[p]['divider'] = True
        headers[p] = re.sub(r'\d+', '#', rec['header']).strip() or None
        if rec['title'] and rec['title']['size']:
            styles[p] = (rec['title']['font'], round(rec['title']['size']), rec['title']['color'])
        if rec['slide_no'] is not None:
            if last_no is not None and rec['slide_no'] <= 2 < last_no:
                sig[p]['renumber'] = True
            last_no = rec['slide_no']
    for p in _changes(headers, smap.n):
        sig[p]['header'] = True
    for p in _changes(styles, smap.n):
        sig[p]['style'] = True
    return {p: s for p, s in sig.items() if s}


def audit(smap):
    """Proposed chapters when the user says the bookmarks are wrong and no handout lists the chapters. Trusts the bookmarks unless the
    slides clearly disagree. Returns dict(unit, rows=[dict(status, page, title, reason)], chapters=[(title, page)]), status one of
    keep, move (the title is on a nearby slide that starts a chapter), sub (bookmarks finer than chapters), add (a chapter start with
    no bookmark), broken (no such page), none (no bookmarks and no signal)."""
    n, bookmarks, sig = smap.n, list(smap.outline), signals(smap)
    counts = Counter(k for s in sig.values() for k in s if k in STRONG)
    on_marks = Counter(k for _, b in bookmarks for p in range(b - NEAR, b + NEAR + 1) for k in sig.get(p, {}) if k in STRONG)
    kinds = [k for k, c in counts.most_common() if c >= 2]
    unit = on_marks.most_common(1)[0][0] if on_marks else (kinds[0] if kinds else None)
    bounds = sorted(p for p, s in sig.items() if unit in s) if unit else []
    finer = False
    if unit and len(bounds) >= 2 and bookmarks:
        stretches = Counter(sum(1 for b in bounds if b <= p) for _, p in bookmarks)
        finer = sum(1 for _, p in bookmarks if any(p in (q, q + 1) for q in bounds)) < len(bookmarks) / 2 and max(stretches.values()) >= 2
    rows = []
    for title, p in bookmarks:
        if not 1 <= p <= n:
            rows.append(dict(status='broken', page=None, title=title, reason=f'points to page {p}, the deck has {n}'))
        elif finer:
            rows.append(dict(status='sub', page=p, title=title, reason=f'finer than the chapters marked by "{unit}" slides: kept as a sub-bookmark'))
        else:
            here = _similar(title, smap.title(p))
            best = max(((_similar(title, smap.title(q)), q) for q in range(max(1, p - NEAR), min(n, p + NEAR) + 1) if q != p), default=(0, p))
            if unit and here < 0.5 and best[0] >= 0.6 and best[1] in bounds and p not in bounds:
                rows.append(dict(status='move', page=best[1], title=title, reason=f'title found on p.{best[1]}, which starts a chapter ({unit}); bookmark was p.{p}'))
            else:
                rows.append(dict(status='keep', page=p, title=title, reason=''))
    shifts = Counter(r['page'] - p for r, (_, p) in zip(rows, bookmarks) if r['status'] == 'move')
    if shifts and shifts.most_common(1)[0][1] >= max(2, len(bookmarks) // 2):
        for r in rows:
            if r['status'] == 'move':
                r['reason'] += f' (most bookmarks are off by {shifts.most_common(1)[0][0]:+d} pages)'
    used = [r['page'] for r in rows if r['status'] in ('keep', 'move')]
    for b in bounds:
        if not any(abs(b - q) <= NEAR for q in used):
            rows.append(dict(status='add', page=b, title=smap.title(b) or f'Chapter at p.{b}', reason=f'starts with a "{unit}" signal and has no bookmark'))
            used.append(b)
    if not bookmarks and not bounds:
        rows.append(dict(status='none', page=None, title='', reason='no bookmarks and no clear chapter signal: ask the user where the chapters start'))
    rows.sort(key=lambda r: (r['page'] is None, r['page'] or 0))
    return dict(unit=unit, rows=rows, chapters=[(r['title'], r['page']) for r in rows if r['status'] in ('keep', 'move', 'add')])


# ---------------------------------------------------------------------------------------------------- 6. TypedDoc

def doc_id(pdf_path):
    """The id of a document's typed version: its file name without extension, made file-system safe."""
    return re.sub(r'[^\w.-]+', '_', os.path.splitext(os.path.basename(pdf_path))[0])


class TypedDoc:
    """The typed version of a document that holds questions or answers: the text of every page, read from the text layer or typed
    by the model, plus a profile of hints for identifying the document (its file name may say nothing about it).

    pages[i] = {page, source: 'text' | 'model' | 'blank' | 'none', text, layer}; 'none' = no text layer and no reading yet."""
    MIN_CHARS = 40        # a page with less text has no usable text layer, unless it is not a picture (_short_but_whole)
    BLANK = 0.0005        # a page with less ink (share of pixels) is blank. Kept low: a short handwritten key (six lines is
                          # about 0.35 %) must never pass as blank, while reading a blank page costs only one look

    def __init__(self, pdf_path, work_dir):
        self.pdf, self.id = os.path.abspath(pdf_path), doc_id(pdf_path)
        self.folder = os.path.join(work_dir, 'typed')
        self.reads_path = os.path.join(self.folder, f'{self.id}_reads.json')
        self.pages, self.notes, self.accepted = [], [], {}

    @classmethod
    def open(cls, pdf_path, work_dir):
        """Read the PDF, merge the model's readings, mark blank pages and write the typed version."""
        pdf_pages(pdf_path, 'document')
        doc = cls(pdf_path, work_dir)
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for i, page in enumerate(pdf.pages, 1):
                    text = cls._layer_text(page)
                    usable = len(text.strip()) >= cls.MIN_CHARS or cls._short_but_whole(page, text)
                    figure = usable and has_figure(page, [t.bbox for t in page.find_tables()])
                    doc.pages.append(dict(page=i, source='text' if usable else 'none', text=text if usable else '', layer=text, checked=False,
                                          figure=figure, figures=[]))
        except Exception as e:
            raise UserError(f'document {pdf_path}: the PDF cannot be read page by page ({type(e).__name__}: {e}): ask for a fresh export') from None
        if os.path.exists(doc.reads_path):
            doc.notes = doc.merge(load_json(doc.reads_path, 'typed readings'))
        pending = [p for p in doc.pages if p['source'] == 'none']
        if pending:
            with PageImages(doc.pdf) as images:
                for p in pending:
                    if ink_share(ink_mask(images.render(p['page'], 24))) < cls.BLANK:
                        p['source'] = 'blank'
        doc.write()
        return doc

    @staticmethod
    def _short_but_whole(page, text):
        """A short text layer is the whole page (a last question, a one-line answer) when the page is not mostly a picture:
        on a scan, a few characters are only a stamped page number or header over the photographed text."""
        pictured = sum((i['x1'] - i['x0']) * (i['bottom'] - i['top']) for i in page.images) / (float(page.width) * float(page.height))
        return bool(re.search(r'\w{2}', text)) and pictured < 0.3 and not _garbled(text)

    @staticmethod
    def _layer_text(page):
        try:
            text = page.extract_text(layout=True) or ''
        except Exception:                                # layout mode fails on some pages: plain text instead
            text = page.extract_text() or ''
        text = _symbol_decoded(text, page.chars)
        text = textwrap.dedent('\n'.join(l.rstrip() for l in text.splitlines()))
        return re.sub(r'\n{3,}', '\n\n', text).strip('\n')

    def merge(self, reads):
        """Merge <id>_reads.json (format: references/readings.md)."""
        where = f'{self.id}_reads.json'
        if not isinstance(reads, dict):
            raise UserError(f'{where} must be an object: {{"<page number>": {{"text": ..., "checked": true}}, "accept": {{...}}}}')
        self.accepted = _accepted(reads, where)
        notes = []
        for key, r in reads.items():
            if key == 'accept':
                continue
            if not key.isdigit() or not 1 <= int(key) <= len(self.pages):
                raise UserError(f'{where}: {key!r} is not a page number of this file (1-{len(self.pages)})')
            if not isinstance(r, dict):
                raise UserError(f'{where}, page {key}: a reading is an object {{"text": ..., "checked": true}}; got {r!r}')
            for f in ('force', 'checked'):
                if f in r and not isinstance(r[f], bool):
                    raise UserError(f'{where}, page {key}: "{f}" must be true or false, got {r[f]!r}')
            if set(r) - {'text', 'figures', 'force', 'checked'}:
                raise UserError(f'{where}, page {key}: unknown fields {sorted(set(r) - {"text", "figures", "force", "checked"})}; allowed: text, figures, force, checked')
            figures = r.get('figures', [])
            if not (isinstance(figures, list) and all(isinstance(f, str) and f.strip() for f in figures)):
                raise UserError(f'{where}, page {key}: "figures" must be a list of descriptions, one per figure: ["what it shows, with every label"]')
            p = self.pages[int(key) - 1]
            p['checked'] = bool(r.get('checked'))
            p['figures'] = [f.strip() for f in figures]
            if 'text' not in r:
                continue
            if not isinstance(r['text'], str) or not r['text'].strip():
                raise UserError(f'{where}, page {key}: "text" must be the typed page')
            if p['source'] == 'text' and not r.get('force'):
                notes.append(f'{self.id} page {key} has a text layer: its text stays as read from the PDF (use "force": true to replace it)')
                continue
            p['text'], p['source'] = r['text'].strip('\n'), 'model'
        return notes

    def checked(self):
        return {p['page'] for p in self.pages if p['checked']}

    def pending(self):
        return [p['page'] for p in self.pages if p['source'] == 'none']

    @staticmethod
    def typed(p):
        """A page's typed text: its text, then each figure the model described as [FIGURE: ...]."""
        return '\n'.join([p['text']] + [f'[FIGURE: {f}]' for f in p['figures']]) if p['figures'] else p['text']

    def text(self):
        return '\n'.join(self.typed(p) for p in self.pages)

    def profile(self):
        """Hints for identifying the document; the model confirms them by reading it. File names can be meaningless."""
        text = self.text()
        first = next((p['text'] for p in self.pages if p['text']), '')
        total = DocVerifier.TOTAL.findall(text)
        return dict(
            heading=[l.strip() for l in first.splitlines() if l.strip()][:4],
            years=sorted({int(y) for y in re.findall(r'(?<![\d.])(?:19|20)\d\d(?![\d.])', text)}),       # not \b: '2024年' has no word boundary
            dates=sorted(set(re.findall(r'(?<!\d)\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)?\d\d(?!\d)', text)))[:5],
            course_codes=[c for c, _ in Counter(re.findall(r'\b[A-Z]{2,5}\s?[A-Z]?\s?\d{3,4}[A-Z]?\b', text)).most_common(3)],
            answer_words=sorted({(a or b).lower() for a, b in DocVerifier.ANSWER_WORDS.findall(text)}),
            questions=len(DocVerifier.QNUM_Q.findall(text)) or len(DocVerifier.QNUM_BARE.findall(text)),
            stated_total=float(total[0]) if total else None)

    def write(self):
        save_json(os.path.join(self.folder, f'{self.id}.json'), dict(id=self.id, pdf=self.pdf, hash=file_hash(self.pdf), complete=not self.pending(), profile=self.profile(),
                                                                       pages=[dict(page=p['page'], source=p['source'], text=self.typed(p)) for p in self.pages]))
        atomic_write(os.path.join(self.folder, f'{self.id}.txt'), ''.join(f"=== page {p['page']} ({p['source']}) ===\n{self.typed(p)}\n\n" for p in self.pages))


# ---------------------------------------------------------------------------------------------------- 7. DocVerifier

class DocVerifier:
    """Checks that a document was typed completely and plausibly. run() -> Report; review_tiles() -> each page beside its typed text."""
    QNUM_Q = re.compile(r'^\s*Q(?:uestion)?\s*\.?\s*(\d{1,3})\b', re.I | re.M)
    QNUM_BARE = re.compile(r'^\s*(\d{1,3})\s*[.)]\s+\S', re.M)
    UNIT = r'(?:marks?|m|points?|pts?|分|点)'
    MARKS = re.compile(r'\[\s*(\d+(?:\.\d+)?)\s*' + UNIT + r'?\s*\]|[(（]\s*(\d+(?:\.\d+)?)\s*' + UNIT + r'\s*[)）]', re.I)
    TOTAL = re.compile(r'(?:max(?:imum)?\.?\s*marks|\btotal(?:\s*(?:marks|points|score))?|full\s*marks|bar[èe]me|满分|总分|満点)'
                       r'\s*[:=\-：]?\s*(\d+(?:\.\d+)?)', re.I)
    ANSWER_WORDS = re.compile(r'\b(answer key|answers?|solutions?|marking scheme|marking key|scheme of evaluation|corrig[ée]s?|r[ée]ponses?|'
                              r'soluci[oó]n(?:es)?|respuestas?|l[öo]sungen?)\b|(参考答案|答案|解答|解答例)', re.I)
    SPARSE = 0.3          # typed characters per unit of ink below this share of the document's median suggests skipped text
    SIMILAR = 0.85        # least similarity between a forced reading and the text layer it replaced

    def __init__(self, doc):
        self.doc = doc
        self.report = Report(doc.id, doc.checked(), doc.accepted)

    def run(self):
        for p in self.doc.pages:
            n = p['page']
            if p['source'] == 'none':
                self.report.add('error', n, 'unread', 'no text layer and no reading: view its contact sheet and type it into the reads file')
            elif p['source'] == 'blank':
                self.report.add('info', n, 'blank', 'blank page')
            elif p['source'] == 'model':
                self.report.add('warn', n, 'review', 'typed by the model: view its review sheet (page left, typed text right); if they match, set "checked": true')
            if p['source'] == 'text' and p['figure'] and not p['figures']:
                self.report.add('warn', n, 'figure', 'the page has a picture or a drawing that its text layer does not hold (a diagram, a graph, an answer '
                                'written as an image): describe each in "figures" with every label, or set "checked": true if it is only decoration')
            self._text(p)
        self._density()
        self._questions()
        self._marks()
        return self.report

    def _text(self, p):
        n, text = p['page'], p['text']
        if not text:
            return
        broken = _garbled(text)
        if broken >= 3 or broken / len(text) > 0.03:
            self.report.add('warn', n, 'garbled', 'the text layer has unreadable characters: type the page from its picture and use "force": true')
        if text.count('[?]'):
            self.report.add('warn', n, 'unreadable', f"{text.count('[?]')} word(s) typed as [?]: look at the picture again")
        if p['source'] == 'model' and len(p['layer'].strip()) >= TypedDoc.MIN_CHARS:
            same = difflib.SequenceMatcher(None, _normal(p['layer']), _normal(text), autojunk=False).ratio()
            if same < self.SIMILAR:
                self.report.add('warn', n, 'differs', f'the typed page matches its text layer only {same:.0%}: check which is right')

    def _density(self):
        """Typed characters per unit of ink: a typed page far below the document's median probably skipped some text."""
        typed = [p for p in self.doc.pages if p['text']]
        if len(typed) < 3:
            return
        with PageImages(self.doc.pdf) as images:
            ratio = {p['page']: len(re.sub(r'\s', '', p['text'])) / max(ink_share(ink_mask(images.render(p['page'], 36))), 0.002) for p in typed}
        median = statistics.median(ratio.values())
        for p in typed:
            if p['source'] == 'model' and ratio[p['page']] < self.SPARSE * median:
                self.report.add('warn', p['page'], 'sparse', 'far less text than its ink suggests: part of the page (a column, a table, a caption) may be missing')

    def _questions(self):
        """Question numbers run 1, 2, 3 ... (a new run may start at 1, e.g. a second section). Book pages and excerpts start elsewhere:
        accept that with "accept": {"q-start": "reason"}."""
        text = self.doc.text()
        nums = [int(x) for x in self.QNUM_Q.findall(text)]
        if len(nums) < 2:
            nums = [int(x) for x in self.QNUM_BARE.findall(text)]
        if not nums:
            self.report.add('info', None, 'no-questions', 'no question numbers found (Q1 / 1.): fine for answers without numbers, or unnumbered questions')
            return
        runs = [[nums[0]]]
        for x in nums[1:]:
            if x < runs[-1][-1]:
                runs.append([x])
            else:
                runs[-1].append(x)
        for r in runs:
            if r[0] != 1:
                self.report.add('warn', None, 'q-start', f'a run of questions starts at {r[0]}, not 1: a missing first page, or an excerpt')
            dup = sorted({x for x in r if r.count(x) > 1})
            if dup:
                self.report.add('warn', None, 'q-repeat', f'question number(s) {dup} appear twice in one run: a page typed twice, or a sub-part taken for a question')
            gaps = [x for a, b in zip(r, r[1:]) for x in range(a + 1, b)]
            if gaps:
                self.report.add('warn', None, 'q-gap', f'question number(s) {gaps} are missing between {r[0]} and {r[-1]}')

    def _marks(self):
        text = self.doc.text()
        marks = [float(a or b) for a, b in self.MARKS.findall(text)]
        totals = sorted({float(x) for x in self.TOTAL.findall(text)})
        if marks and len(totals) == 1 and abs(sum(marks) - totals[0]) > 0.01:
            self.report.add('warn', None, 'marks-total', f'the marks printed next to questions add up to {sum(marks):g}, but the document states {totals[0]:g}: a mark missed, counted twice, or a page missing (or a choice of questions)')
        elif marks:
            self.report.add('info', None, 'marks', f'{len(marks)} marks found, adding up to {sum(marks):g}' + (f' (the document states {totals[0]:g})' if totals else ''))

    def review_tiles(self, images, dpi=72):
        """[(page, image)]: each page the model typed or that has a warning, the original left and the typed text right."""
        pages = sorted({p['page'] for p in self.doc.pages if p['source'] == 'model'} | {n for n in self.report.open_pages() if self.doc.pages[n - 1]['text']})
        return [(n, labelled(self._beside(images.render(n, dpi), self.doc.pages[n - 1]['text']), f'p.{n}')) for n in pages]

    @staticmethod
    def _beside(img, text):
        for size in (16, 13, 11, 9, 8):                  # the largest type at which the text fits
            font = _font(size)
            cols = max(20, int(img.width / (size * 0.6)))
            rows = [r for line in text.splitlines() for r in (textwrap.wrap(line, cols, replace_whitespace=False, drop_whitespace=False) or [''])]
            if len(rows) * (size + 3) <= img.height:
                break
        panel = Image.new('RGB', img.size, 'white')
        draw = ImageDraw.Draw(panel)
        for i, row in enumerate(rows):
            if (i + 1) * (size + 3) > img.height:
                draw.text((4, img.height - size - 4), '... (more)', fill='#C00000', font=font)
                break
            draw.text((4, i * (size + 3) + 2), row, fill='black', font=font)
        both = Image.new('RGB', (img.width * 2 + GAP, img.height), '#808080')
        both.paste(img, (0, 0))
        both.paste(panel, (img.width + GAP, 0))
        return both


# ---------------------------------------------------------------------------------------------------- 8. command line

def _print_sheets(made, what):
    for path, group in made:
        print(f"  {path}: {what} {', '.join(map(str, group))}")


def _pages(spec, n, what):
    try:
        pages = [int(x) for x in spec.split(',')]
    except ValueError:
        raise UserError(f'{what}: give slide numbers like 3,7,9') from None
    bad = [p for p in pages if not 1 <= p <= n]
    if bad:
        raise UserError(f'{what}: {bad} are not slides of this deck (1-{n})')
    return pages


def cmd_slides(a):
    smap = SlideMap.open(a.pdf, a.work)
    titles = ''.join(f"{p['page']}: {p['kind']:8} | {'[MODEL] ' if p['source'] == 'model' else '[NO TEXT] ' if not p['lines'] else ''}"
                     f"{(smap.title(p['page']) or ' / '.join(l['text'] for l in p['lines'][:2]))[:100]}\n" for p in smap.pages)
    atomic_write(os.path.join(a.work, 'titles.txt'), titles)
    print('BOOKMARKS (top level)')
    for title, p in smap.outline:
        print(f'  {title}  p.{p}')
    print(f"titles -> {os.path.join(a.work, 'titles.txt')} ({smap.n} slides, {smap.pages[0]['w']:g} x {smap.pages[0]['h']:g} pt)")
    for note in smap.notes:
        print('NOTE:', note)

    if a.style:
        from render import describe, from_map
        with tempfile.TemporaryDirectory() as tmp:
            for n in _pages(a.style, smap.n, '--style'):
                print(f'{n}: {describe(from_map(smap, n, tmp))}')
    if a.check:
        problems = check_bookmarks(smap)
        print('BOOKMARK CHECK:', 'every bookmark points at an existing slide, in order' if not problems else f'{len(problems)} problem(s)')
        for p in problems:
            print('  ' + p)
    if a.chapters:
        res = audit(smap)
        save_json(os.path.join(a.work, 'chapters.json'), res)
        print(f"CHAPTERS (unit: {res['unit'] or 'none found'}): rows other than keep need the user's OK")
        for r in res['rows']:
            print(f"  {r['status']:6} p.{r['page'] if r['page'] else '-':<5} {r['title'][:50]:50}  {r['reason']}")
        print('CHAPTERS =', res['chapters'])
    if a.suggest:
        for page, score, title in smap.suggest(a.suggest):
            print(f'  p.{page:<5} {score:6.2f}  {title[:80]}')

    verifier = SlideVerifier(smap)
    report = verifier.run()
    save_json(os.path.join(a.work, 'slides_verification.json'), report.as_dict())
    report.show()
    folder, unread = os.path.join(a.work, 'sheets'), smap.unread()
    wanted = sorted(set(unread) | set(_pages(a.sheets, smap.n, '--sheets') if a.sheets else []))
    with PageImages(smap.pdf) as images:
        made_read = write_sheets([(n, labelled(images.render(n, a.dpi), f'p.{n}')) for n in wanted], folder, 'slides_read', a.per_sheet)
        made_review = write_sheets(verifier.review_tiles(images, a.dpi), folder, 'slides_review', a.per_sheet)
    _print_sheets(made_read, 'slides')
    _print_sheets(made_review, 'review of slides')
    todo = []
    if unread:
        todo.append(f"{len(unread)} slide(s) to read: view the slides_read sheets, write {os.path.join(a.work, 'slide_reads.json')}, run again")
    open_pages = report.open_pages(skip=('unread',))
    if open_pages or any(f.level in ('error', 'warn') and not f.page for f in report.findings):
        todo.append(f"slide(s) with errors or warnings (p.{', '.join(map(str, open_pages[:15]))}{', ...' if len(open_pages) > 15 else ''}): "
                    'look at the slides_review sheets, fix the reading or add "checked": true, run again')
    status(todo, f"{smap.n} slides: {sum(p['source'] == 'text' for p in smap.pages)} from the PDF text, {sum(p['source'] == 'model' for p in smap.pages)} read by the model", a.strict)


def cmd_docs(a):
    todo, summary, ids = [], [], {}
    for pdf in a.pdfs:
        doc = TypedDoc.open(pdf, a.work)
        if doc.id in ids:
            raise UserError(f'{pdf} and {ids[doc.id]} have the same id {doc.id!r}: rename one of them')
        ids[doc.id] = pdf
        for note in doc.notes:
            print('NOTE:', note)
        prof = doc.profile()
        print(f"IDENTIFY {doc.id} ({len(doc.pages)} pages; hints only, confirm by reading): heading {prof['heading'][:2]}, years {prof['years']}, dates {prof['dates']}, "
              f"course codes {prof['course_codes']}, answer words {prof['answer_words']}, {prof['questions']} numbered questions, stated total {prof['stated_total']}")
        verifier = DocVerifier(doc)
        report = verifier.run()
        save_json(os.path.join(doc.folder, f'{doc.id}_verification.json'), report.as_dict())
        report.show()
        folder = os.path.join(a.work, 'sheets')
        with PageImages(doc.pdf) as images:
            made_read = write_sheets([(n, labelled(images.render(n, a.dpi), f'{doc.id} p.{n}')) for n in doc.pending()], folder, f'{doc.id}_read', a.per_sheet)
            made_review = write_sheets(verifier.review_tiles(images, a.dpi), folder, f'{doc.id}_review', 1)
        _print_sheets(made_read, f'{doc.id} pages')
        _print_sheets(made_review, f'review of {doc.id} pages')
        if made_read:
            todo.append(f'{doc.id}: {len(doc.pending())} page(s) to type: view the {doc.id}_read sheets, write {doc.reads_path}, run again')
        left = [f for f in report.findings if f.level in ('error', 'warn') and f.code != 'unread']
        if left:
            todo.append(f'{doc.id}: {len(left)} error(s)/warning(s): look at the {doc.id}_review sheets; fix the reads file, add "checked": true to a page, '
                        'or "accept": {"code": "reason"} for a finding about the whole document; run again')
        summary.append(f"{doc.id} {sum(p['source'] == 'text' for p in doc.pages)} text / {sum(p['source'] == 'model' for p in doc.pages)} model / {sum(p['source'] == 'blank' for p in doc.pages)} blank")
    status(todo, f"{len(a.pdfs)} document(s): {'; '.join(summary)}; typed versions in {os.path.join(a.work, 'typed')}", a.strict)


def main():
    ap = argparse.ArgumentParser(description='Read documents once, verify the reading, keep typed versions (see the top of scan.py).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument('--per-sheet', type=int, choices=sorted(LAYOUT), default=2, help='pages per contact sheet (4 is enough for titles, 1 for small print)')
    shared.add_argument('--dpi', type=int, default=72, help='resolution of the sheets (100-130 for handwriting)')
    shared.add_argument('--strict', action='store_true', help='exit with status 1 unless everything is clean')
    s = sub.add_parser('slides', parents=[shared], help='the slide map of a lecture deck')
    s.add_argument('pdf')
    s.add_argument('work')
    s.add_argument('--sheets', help='also contact sheets of these slides (3,7,9), e.g. slides with text whose pictures you want to describe')
    s.add_argument('--style', help='print the look measured from these slides (50,62)')
    group = s.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='the user says the bookmarks are the chapters: check they point at existing slides, in order')
    group.add_argument('--chapters', action='store_true', help='the user says the bookmarks are wrong: propose chapters -> WORK/chapters.json')
    s.add_argument('--suggest', help='slides most likely to teach this question text')
    s.set_defaults(run=cmd_slides)
    d = sub.add_parser('docs', parents=[shared], help='typed versions of the documents that hold questions or answers')
    d.add_argument('work')
    d.add_argument('pdfs', nargs='+')
    d.set_defaults(run=cmd_docs)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    a.run(a)


if __name__ == '__main__':
    cli(main)
