"""The slide map: one careful read of every slide of the lecture deck, cached and reused by every later step.

SlideMap.open(pdf, work) is the entry point. It reads the deck once (read_slide), keeps the result in
WORK/_slide_map.json keyed by the PDF's content hash, and merges WORK/slide_reads.json, in which the model writes what
it read from slides without a text layer.

Slide coordinates are PDF points from the slide's top-left. A slide with no text and no ink is blank: its kind is
'admin', it is tagged SKIP and needs no reading.
"""

import math
import os
import re
from collections import Counter

import pdfplumber
from pypdf import PdfReader

from examprep.core.errors import UserError
from examprep.core.files import file_hash, load_json, pdf_pages, save_json
from examprep.reading import pages as page_geometry
from examprep.reading.slide_kinds import KINDS, kind_of, terms
from examprep.reading.slide_text import bullet_levels, line_align, printed_number, read_slide, running_lines
from examprep.reading.text import check_readings

REPEATED = 3  # a line printed on this many slides is the deck's boilerplate (course name, instructor, footer)
REPEATED_LINES = 3  # a cover slide prints at least this many boilerplate lines
SPREAD = 10  # ... that recur together this many slides apart (a slide built up step by step repeats lines nearby)
ROLES = ('title', 'heading', 'body', 'bullet', 'caption', 'label', 'header', 'footer')


class SlideMap:
    """One careful read of every slide, cached and reused by every later step.

    pages[i] is the record of slide i+1: text lines (position, font, size, colour), title, running header and footer,
    slide number, key terms, kind (content, divider, agenda, summary, admin), body style, bullets, images, filled
    shapes, tables, and source = 'text' (read from the PDF) or 'model' (from slide_reads.json). outline = the top-level
    bookmarks [(title, page)]. pdf = the file to measure and render slides from: the deck, or its upright copy
    (pages.upright); positions are those of the slide as it is shown."""

    VERSION = 12

    def __init__(self, pdf, digest, outline, pages, median_title_size):
        """Use SlideMap.open(), or from_pdf() for the text layer alone. pages = the records of read_slide; outline =
        [(title, page)]."""
        self.pdf, self.digest, self.outline, self.pages, self.median_title_size = (
            pdf,
            digest,
            outline,
            pages,
            median_title_size,
        )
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
                except Exception:  # a bookmark with a broken destination
                    outline.append((b.title, 0))
        try:
            with pdfplumber.open(shown) as doc:
                pages = [read_slide(page, i) for i, page in enumerate(doc.pages, 1)]
        except Exception as e:
            raise UserError(
                f'slides {pdf_path}: the PDF cannot be read page by page ({type(e).__name__}: {e}): ask for a fresh '
                'export'
            ) from None
        sizes = sorted(p['title']['size'] for p in pages if p['title'] and p['title']['size'])
        median = sizes[len(sizes) // 2] if sizes else 0
        cls._dividers(pages, median)
        return cls(os.path.abspath(shown), file_hash(pdf_path), outline, pages, median)

    @staticmethod
    def _dividers(pages, median):
        """Mark divider slides: nothing to learn, only a title. A content slide with a figure (a picture or a drawing
        between the edges) is never one. A divider is either
          - a title and at most two lines (a large title, or no other text), or
          - a cover: no title, or a title printed on many slides (the course name), and a block of at least
            REPEATED_LINES lines that also stands together on REPEATED - 1 other slides at least SPREAD slides away
            (course name, instructor, contact: the deck's other covers), with no more lines of its own than that (at
            most 3).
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
            plain = not p['title'] or count[norm(p['title']['text'])] >= REPEATED  # no title, or the course name as one
            if p['title'] and not plain and p['n_body'] <= 2 and (big or p['n_body'] == 0):
                p['kind'] = 'divider'
                continue
            mine = text[p['page']]
            if not plain or len(mine) < REPEATED_LINES:
                continue
            twins = [
                q for q, lines in text.items() if abs(q - p['page']) >= SPREAD and len(mine & lines) >= REPEATED_LINES
            ]
            shared = set().union(*(mine & text[q] for q in twins)) if len(twins) >= REPEATED - 1 else set()
            if len(shared) >= REPEATED_LINES and len(mine - shared) <= min(3, len(shared)):
                p['kind'] = 'divider'

    @classmethod
    def open(cls, pdf_path, work_dir):
        """The map of this PDF: the cache in work_dir when its content hash matches (else built and saved), with
        work_dir/slide_reads.json merged in. The cache holds only what the PDF says, so editing the readings never
        rebuilds it."""
        pdf_pages(pdf_path, 'slides')
        cache = os.path.join(work_dir, '_slide_map.json')
        smap, digest = None, file_hash(pdf_path)
        try:
            shown = page_geometry.upright(pdf_path, work_dir, digest)
        except Exception as e:
            raise UserError(
                f'slides {pdf_path}: a page cannot be read ({type(e).__name__}: {e}): ask for a fresh export'
            ) from None
        if os.path.exists(cache):
            d = load_json(cache, 'slide map cache')
            if d.get('version') == cls.VERSION and d.get('hash') == digest:
                smap = cls(
                    os.path.abspath(shown), digest, [tuple(o) for o in d['outline']], d['pages'], d['median_title_size']
                )
        if smap is None:
            smap = cls.from_pdf(pdf_path, shown)
            save_json(
                cache,
                dict(
                    version=cls.VERSION,
                    hash=digest,
                    n=smap.n,
                    outline=smap.outline,
                    median_title_size=smap.median_title_size,
                    pages=smap.pages,
                ),
                indent=0,
            )
        reads = os.path.join(work_dir, 'slide_reads.json')
        if os.path.exists(reads):
            smap.notes = smap.merge(load_json(reads, 'slide readings'))
        return smap

    # ---- the model's readings
    ALLOWED = {
        'title',
        'kind',
        'lines',
        'title_color',
        'diagram',
        'background',
        'note',
        'force',
        'checked',
    }  # fields of a reading

    def merge(self, reads):
        """Merge slide_reads.json (format: references/readings.md). Returns notes for the user; raises UserError for a
        malformed reading. A slide with a text layer keeps its PDF text, title and boxes unless "force" is true."""
        self.accepted, entries = check_readings(reads, 'slide_reads.json', 'slide', self.n, self.ALLOWED)
        notes = []
        for n, r, bad in entries:
            if r.get('kind') is not None and r['kind'] not in KINDS:
                raise bad(f'kind must be one of {KINDS}, got {r["kind"]!r}')
            for f in ('title', 'diagram', 'background', 'note'):
                if r.get(f) is not None and not isinstance(r[f], str):
                    raise bad(f'"{f}" must be text, got {r[f]!r}')
            if r.get('title_color') is not None and not (
                isinstance(r['title_color'], str) and re.fullmatch(r'#[0-9A-Fa-f]{6}', r['title_color'])
            ):
                raise bad(f'"title_color" must be "#RRGGBB", got {r["title_color"]!r}')
            if r.get('lines') is not None and not isinstance(r['lines'], list):
                raise bad(f'"lines" must be a list of {{"text", "role", "box"}} objects, got {r["lines"]!r}')
            p = self.pages[n - 1]
            if r.get('lines') or r.get('title'):
                lines = self._lines(r, p['w'], p['h'], bad)  # validated even when the text layer is kept
                if p['source'] == 'text' and p['lines'] and not r.get('force'):
                    notes.append(
                        f'slide {n} has a text layer: its text, title and boxes stay as read from the PDF (use '
                        '"force": true to replace them)'
                    )
                else:
                    self._set_text(p, r, lines)
            if r.get('kind'):
                p['kind'] = r['kind']
            p['read'] = dict(
                diagram=r.get('diagram') or '',
                background=r.get('background') or '',
                note=r.get('note') or '',
                checked=bool(r.get('checked')),
            )
            p['terms'] = dict(
                terms(
                    ' '.join([ln['text'] for ln in p['lines']] + [p['read']['diagram'], p['read']['note']])
                ).most_common(40)
            )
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
                if not (
                    isinstance(box, (list, tuple))
                    and len(box) == 4
                    and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in box)
                    and box[0] < box[2]
                    and box[1] < box[3]
                ):
                    raise bad(
                        'box must be [x0, top, x1, bottom], fractions 0-1 of the slide, x0 < x1 and top < bottom; '
                        f'got {box}'
                    )
                x0, top, x1, bottom = box[0] * w, box[1] * h, box[2] * w, box[3] * h
            elif role == 'title':
                x0, top, x1, bottom = w * 0.1, h * 0.04, w * 0.9, h * 0.14
            else:
                x0, top, x1, bottom = w * 0.08, h * (0.2 + 0.06 * row), w * 0.92, h * (0.25 + 0.06 * row)
                row += 1
            lines.append(
                dict(
                    text=str(ln['text']).strip(),
                    x0=round(x0, 1),
                    top=round(top, 1),
                    x1=round(x1, 1),
                    bottom=round(bottom, 1),
                    bullet='•' if role == 'bullet' else None,
                    bullet_color=None,
                    font='Sans',
                    pdf_font='',
                    bold=role in ('title', 'heading'),
                    italic=False,
                    size=max(8.0, min(72.0, round((bottom - top) / 1.2, 1))),
                    color='#000000',
                    role=role,
                    approx=box is None,
                )
            )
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
            p['title'] = dict(
                text=' '.join(ln['text'] for ln in titles),
                size=max(ln['size'] for ln in titles),
                font='Sans',
                pdf_font='',
                bold=True,
                italic=False,
                color=r.get('title_color') or '#000000',
                top=min(ln['top'] for ln in titles),
                bottom=max(ln['bottom'] for ln in titles),
                x0=x0,
                x1=x1,
                align=line_align(x0, x1, p['w']),
            )
        p['header'] = ' | '.join(ln['text'] for ln in lines if ln['role'] == 'header')
        p['footer'] = running_lines([ln for ln in lines if ln['role'] == 'footer'])
        p['slide_no'] = printed_number(edge)
        p['n_body'] = len(body)
        p['body'] = (
            dict(font='Sans', size=Counter(ln['size'] for ln in body).most_common(1)[0][0], color='#000000')
            if body
            else None
        )
        p['bullets'] = bullet_levels(body, plain=True)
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
        """Slides with no text at all, not even a reading, that are not blank: the model must read them from contact
        sheets."""
        return [p['page'] for p in self.pages if not p['lines'] and not p.get('blank')]

    def checked(self):
        """The slides whose reading was accepted with "checked": true."""
        return {p['page'] for p in self.pages if p['read'] and p['read'].get('checked')}

    def suggest(self, text, k=8):
        """[(page, score, title)]: slides most likely to teach the question `text`, best first. Shared key terms, rare
        terms weigh more. A shortlist to review, not an answer."""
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
            s = sum(math.log(1 + self.n / (1 + self._df[t])) * min(q[t], 3) for t in q if t in p['terms']) + 0.5 * sum(
                1 for t in q if t in title.lower()
            )
            if s > 0:
                out.append((p['page'], round(s, 2), title))
        return sorted(out, key=lambda x: -x[1])[:k]

    def find_text(self, n, text):
        """Box (x0, top, x1, bottom) of the first positioned line of slide n that contains `text` (case-insensitive), or
        None."""
        t = text.lower()
        for ln in self.page(n)['lines']:
            if t in ln['text'].lower() and not ln.get('approx'):
                return (ln['x0'], ln['top'], ln['x1'], ln['bottom'])
        return None
