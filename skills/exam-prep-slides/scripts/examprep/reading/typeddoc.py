"""The typed version of a document that holds questions or answers, and hints for identifying the document.

TypedDoc.open(pdf, work) is the entry point. It reads the text layer, merges WORK/typed/<id>_reads.json (what the model
typed from pages without a usable text layer) and writes WORK/typed/<id>.json and <id>.txt, which the model reads and
build.py checks.
"""

import os
import re
import textwrap
from collections import Counter

import pdfplumber

from examprep.core.errors import UserError
from examprep.core.files import atomic_write, file_hash, load_json, pdf_pages, save_json
from examprep.core.images import PageImages
from examprep.reading.text import area, check_readings, garbled, has_figure, is_blank, symbol_decoded, word_gap


def doc_id(pdf_path):
    """The id of a document's typed version: its file name without extension, made file-system safe."""
    return re.sub(r'[^\w.-]+', '_', os.path.splitext(os.path.basename(pdf_path))[0])


def typed_path(work_dir, pdf_path):
    """Where the typed version of a document is kept."""
    return os.path.join(work_dir, 'typed', doc_id(pdf_path) + '.json')


class TypedDoc:
    """The typed version of a document that holds questions or answers: the text of every page, read from the text layer
    or typed by the model, plus a profile of hints for identifying the document (its file name may say nothing about
    it).

    pages[i] = {page, source: 'text' | 'model' | 'blank' | 'none', text, layer}; 'none' = no text layer and no reading
    yet."""

    MIN_CHARS = 40  # a page with less text has no usable text layer, unless it is not a picture (_short_but_whole)
    SCAN = (
        0.85  # a page with text whose pictures cover this share is a scan: its text layer was guessed by OCR software
    )
    ALLOWED = {'text', 'figures', 'force', 'checked'}  # fields of a reading
    QNUM_Q = re.compile(
        r'^\s*(?:(?i:question)|Q)\s*\.?\s*(\d{1,3})\b', re.M
    )  # a capital Q: "q0 is the initial state" is a state
    QNUM_BARE = re.compile(r'^\s*(\d{1,3})\s*[.)]\s+\S', re.M)
    UNIT = r'(?:marks?|m|points?|pts?|分|点)'
    MARKS = re.compile(
        r'\[\s*(\d+(?:\.\d+)?)\s*' + UNIT + r'?\s*\]|[(（]\s*(\d+(?:\.\d+)?)\s*' + UNIT + r'\s*[)）]'
        r'|\[[^]\n=]{1,30}=\s*(\d+(?:\.\d+)?)\s*' + UNIT + r'?\s*\]',
        re.I,
    )  # [6], (6 marks), [3M+3M = 6M]
    TOTAL = re.compile(
        r'(?:\bM\.?\s?M\b\.?|(?i:\bmax(?:imum)?\.?\s*marks|\bfull\s*marks|\btotal\s*(?:marks|points|score)'
        r'|\bbar[èe]me)|满分|总分|満点)\s*[:=\-：]?\s*(\d+(?:\.\d+)?)'
    )  # MM: 57, M.M. 40, Max. Marks 60, Full Marks, Total Marks; never a bare [50]
    HEADER_LINES = 12  # a stated total is read from the first lines of a page: the paper's header
    ANSWER_WORDS = re.compile(
        r'\b(answer key|answers?|solutions?|marking scheme|marking key|scheme of evaluation|corrig[ée]s?|r[ée]ponses?|'
        r'soluci[oó]n(?:es)?|respuestas?|l[öo]sungen?)\b|(参考答案|答案|解答|解答例)',
        re.I,
    )

    def __init__(self, pdf_path, work_dir):
        """Use TypedDoc.open(), which also reads the PDF. work_dir = the WORK folder."""
        self.pdf, self.id = os.path.abspath(pdf_path), doc_id(pdf_path)
        self.work, self.folder = work_dir, os.path.join(work_dir, 'typed')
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
                    doc.pages.append(
                        dict(
                            page=i,
                            source='text' if usable else 'none',
                            text=text if usable else '',
                            layer=text,
                            checked=False,
                            figure=figure,
                            figures=[],
                            scan=usable and cls._pictured(page) >= cls.SCAN,
                        )
                    )
        except Exception as e:
            raise UserError(
                f'document {pdf_path}: the PDF cannot be read page by page ({type(e).__name__}: {e}): ask for a fresh '
                'export'
            ) from None
        if os.path.exists(doc.reads_path):
            doc.notes = doc.merge(load_json(doc.reads_path, 'typed readings'))
        pending = [p for p in doc.pages if p['source'] == 'none']
        if pending:
            with PageImages(doc.pdf) as images:
                for p in pending:
                    if is_blank(images.page(p['page'])):
                        p['source'] = 'blank'
        doc.write()
        return doc

    @staticmethod
    def _short_but_whole(page, text):
        """A short text layer is the whole page (a last question, a one-line answer) when the page is not mostly a
        picture: on a scan, a few characters are only a stamped page number or header over the photographed text."""
        return bool(re.search(r'\w{2}', text)) and TypedDoc._pictured(page) < 0.3 and not garbled(text)

    @staticmethod
    def _pictured(page):
        """Share of the page that pictures cover."""
        return sum(area(i) for i in page.images) / (float(page.width) * float(page.height))

    @staticmethod
    def _layer_text(page):
        """The text layer of a pdfplumber page, laid out as printed so that tables stay readable."""
        tolerance = word_gap(page.chars)
        kw = {'x_tolerance': tolerance} if tolerance else {}
        try:
            text = page.extract_text(layout=True, **kw) or ''
        except Exception:  # layout mode fails on some pages: plain text instead
            text = page.extract_text(**kw) or ''
        text = symbol_decoded(text, page.chars)
        text = textwrap.dedent('\n'.join(ln.rstrip() for ln in text.splitlines()))
        return re.sub(r'\n{3,}', '\n\n', text).strip('\n')

    def merge(self, reads):
        """Merge <id>_reads.json (format: references/readings.md). Returns notes for the user; raises UserError for a
        malformed reading. A page with a text layer keeps its text unless "force" is true."""
        self.accepted, entries = check_readings(reads, f'{self.id}_reads.json', 'page', len(self.pages), self.ALLOWED)
        notes = []
        for n, r, bad in entries:
            figures = r.get('figures', [])
            if not (isinstance(figures, list) and all(isinstance(f, str) and f.strip() for f in figures)):
                raise bad(
                    '"figures" must be a list of descriptions, one per figure: ["what it shows, with every label"]'
                )
            p = self.pages[n - 1]
            p['checked'] = bool(r.get('checked'))
            p['figures'] = [f.strip() for f in figures]
            if 'text' not in r:
                continue
            if not isinstance(r['text'], str) or not r['text'].strip():
                raise bad('"text" must be the typed page')
            if p['source'] == 'text' and not r.get('force'):
                notes.append(
                    f'{self.id} page {n} has a text layer: its text stays as read from the PDF (use "force": true to '
                    'replace it)'
                )
                continue
            p['text'], p['source'] = r['text'].strip('\n'), 'model'
        return notes

    def checked(self):
        """The pages accepted with "checked": true."""
        return {p['page'] for p in self.pages if p['checked']}

    def pending(self):
        """The pages that still have to be typed."""
        return [p['page'] for p in self.pages if p['source'] == 'none']

    @staticmethod
    def typed(p):
        """A page's typed text: its text, then each figure the model described as [FIGURE: ...]."""
        return '\n'.join([p['text']] + [f'[FIGURE: {f}]' for f in p['figures']]) if p['figures'] else p['text']

    def text(self):
        """The whole typed document."""
        return '\n'.join(self.typed(p) for p in self.pages)

    def profile(self):
        """Hints for identifying the document; the model confirms them by reading it. File names can be meaningless."""
        text = self.text()
        first = next((p['text'] for p in self.pages if p['text']), '')
        total = self.stated_total()
        return dict(
            heading=[ln.strip() for ln in first.splitlines() if ln.strip()][:4],
            years=sorted(
                {int(y) for y in re.findall(r'(?<![\d.])(?:19|20)\d\d(?![\d.])', text)}
            ),  # not \b: '2024年' has no word boundary
            dates=sorted(set(re.findall(r'(?<!\d)\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)?\d\d(?!\d)', text)))[:5],
            course_codes=[
                c for c, _ in Counter(re.findall(r'\b[A-Z]{2,5}\s?[A-Z]?\s?\d{3,4}[A-Z]?\b', text)).most_common(3)
            ],
            answer_words=sorted({(a or b).lower() for a, b in self.ANSWER_WORDS.findall(text)}),
            questions=len(self.QNUM_Q.findall(text)) or len(self.QNUM_BARE.findall(text)),
            stated_total=total[0] if total else None,
        )

    def stated_total(self):
        """(total, how it was found) from the headers of the pages, or None. A header repeated on later pages counts
        once; a file that holds several papers (MM: 56, then MM: 24) states their sum."""
        found = []
        for p in self.pages:
            head = '\n'.join([ln for ln in self.typed(p).splitlines() if ln.strip()][: self.HEADER_LINES])
            m = self.TOTAL.search(head)
            if m and (not found or float(m.group(1)) != found[-1]):
                found.append(float(m.group(1)))
        return (sum(found), ' + '.join(f'{x:g}' for x in found)) if found else None

    def write(self):
        """Save the typed version: WORK/typed/<id>.json for build.py, <id>.txt for the reader."""
        save_json(
            typed_path(self.work, self.pdf),
            dict(
                id=self.id,
                file=os.path.basename(self.pdf),
                hash=file_hash(self.pdf),
                complete=not self.pending(),
                profile=self.profile(),
                pages=[dict(page=p['page'], source=p['source'], text=self.typed(p)) for p in self.pages],
            ),
        )
        atomic_write(
            os.path.join(self.folder, f'{self.id}.txt'),
            ''.join(f"=== page {p['page']} ({p['source']}) ===\n{self.typed(p)}\n\n" for p in self.pages),
        )
