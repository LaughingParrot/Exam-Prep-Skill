"""The checks of what was read.

Verifier holds what slides and documents share; SlideVerifier checks a SlideMap and DocVerifier a TypedDoc. run()
returns a core.report.Report. Every finding has a code, listed with what to do about it in references/readings.md.
"""

import difflib
import re
import statistics
import textwrap
from collections import Counter

from PIL import Image, ImageChops, ImageDraw

from examprep.core.images import PageImages, ink_mask, ink_share
from examprep.core.report import Report
from examprep.reading.sheets import GAP, captioned, sheet_font, write_sheets
from examprep.reading.text import LONG_RUN, area, garbled, normal, run_together
from examprep.reading.typeddoc import TypedDoc


class Verifier:
    """What the checks of slides and of documents share. A subclass checks one reading (a SlideMap or a TypedDoc, which
    give checked() and accepted) in run() -> Report, and draws the pages the model should look at in
    review_tiles(images, dpi)."""

    GARBLED = 0.03  # share of unreadable characters that marks a broken text layer
    RUN_TOGETHER = 3  # this many runs of joined words (and 2 % of the words) on a page make its text unreadable
    FIX = ''  # what to do about a page whose text layer cannot be used

    def __init__(self, name, reading):
        """name = what is checked; reading = a SlideMap or a TypedDoc (its checked() pages and accepted codes)."""
        self.report = Report(name, reading.checked(), reading.accepted)

    def run(self):
        """Run every check and return the Report."""
        raise NotImplementedError

    def review_tiles(self, images, dpi=72):
        """Yield (page, picture) for each page to compare with its reading."""
        raise NotImplementedError

    def sheets(self, images, folder, prefix, dpi, per_sheet):
        """The review sheets folder/<prefix>_review_*.png."""
        return write_sheets(self.review_tiles(images, dpi), folder, f'{prefix}_review', per_sheet)

    def _text_layer(self, n, text):
        """A text layer that is garbled (unreadable characters) or whose words run together."""
        if not text:
            return
        broken = garbled(text)
        if broken >= 3 or broken / len(text) > self.GARBLED:
            self.report.add('warn', n, 'garbled', f'the text layer has unreadable characters: {self.FIX}')
        runs, words = run_together(text)
        if len(runs) >= self.RUN_TOGETHER and len(runs) > 0.02 * words:
            self.report.add(
                'warn',
                n,
                'spacing',
                f'{len(runs)} runs of {LONG_RUN}+ letters without a space (e.g. {runs[0][:40]!r}): the words of '
                f'the text layer run together; {self.FIX}',
            )

    def _to_review(self, read_by_model, has_text):
        """Pages to look at: every page the model read, and every page with an open warning or error that has text to
        compare."""
        return sorted(set(read_by_model) | {n for n in self.report.open_pages() if has_text(n)})


class SlideVerifier(Verifier):
    """Checks that every slide was read properly. run() -> Report; review_tiles() -> the slides the model should look
    at."""

    FIX = 'read the slide from its picture and use "force": true'
    SECTION = 3  # pages in a row of one size that make a section of the deck, not a stray page
    PICTURE = 0.5  # share of the slide covered by images that marks a mostly-picture slide
    BACKGROUND = 0.85  # a picture covering more of the slide is its background (a template's watermark), not content
    OUTSIDE = 0.15  # share of a read slide's ink outside every line box that suggests missing text or figures
    OUTSIDE_DRAWN = 0.5  # the same when the reading describes a diagram

    def __init__(self, smap):
        """smap = the slidemap.SlideMap to check."""
        super().__init__('slides', smap)
        self.smap = smap
        self.outside = {}  # page -> box (fractions) of ink outside every line box

    def run(self):
        """Check every slide: unread and blank slides, the text layer, pictures without a description, and the
        readings."""
        smap, rep = self.smap, self.report
        self._sizes()
        for p in smap.pages:
            n = p['page']
            if p.get('blank') and not p['lines']:
                rep.add('info', n, 'blank', 'blank slide: tagged SKIP')
            elif not p['lines']:
                rep.add(
                    'error',
                    n,
                    'unread',
                    'no text layer and no reading: view its contact sheet and add it to slide_reads.json',
                )
            if p['source'] == 'text' and p['lines']:
                self._text_layer(n, '\n'.join(ln['text'] for ln in p['lines']))
                self._pictured(p)
        with PageImages(smap.pdf) as images:
            for p in smap.pages:
                if p['source'] == 'model':
                    self._reading(p, images)
        return rep

    def _sizes(self):
        """Page sizes. A deck assembled from several sessions or sources has sections of different sizes (16:9, then
        4:3): each section of SECTION pages or more is reported once as info. A short run of another size is a stray
        page: warn."""
        runs = []  # [(width, height), first page, last page]
        for p in self.smap.pages:
            size = (round(p['w']), round(p['h']))
            if runs and runs[-1][0] == size:
                runs[-1][2] = p['page']
            else:
                runs.append([size, p['page'], p['page']])
        if len(runs) == 1:
            return
        common = Counter(s for s, a, b in runs for _ in range(b - a + 1)).most_common(1)[0][0]
        for size, a, b in runs:
            if size != common and b - a + 1 < self.SECTION:
                for n in range(a, b + 1):
                    self.report.add(
                        'warn',
                        n,
                        'odd-size',
                        (
                            f'page size {size[0]}x{size[1]} differs from the deck ({common[0]}x{common[1]}): a stray '
                            'page, or an export of mixed sizes'
                        ),
                    )
        sections = ', '.join(
            f'{a}-{b}: {w}x{h}' if a != b else f'{a}: {w}x{h}' for (w, h), a, b in runs if b - a + 1 >= self.SECTION
        )
        if sections:
            self.report.add(
                'info',
                None,
                'sizes',
                (
                    f'the deck has sections of different page sizes (slides {sections}); inserted pages take the size '
                    'of their slide'
                ),
            )

    def _pictured(self, p):
        """A slide that is mostly a picture, with little text: what it shows needs a description."""
        n, whole = p['page'], p['w'] * p['h']
        pictured = sum(a for a in map(area, p['images']) if a < self.BACKGROUND * whole) / whole
        if pictured >= self.PICTURE and len(p['lines']) <= 3 and not (p['read'] and p['read']['diagram']):
            self.report.add(
                'warn',
                n,
                'mostly-picture',
                (
                    'mostly a picture with little text: if it shows a diagram, table or formula, describe it in '
                    '"diagram" or "note"'
                ),
            )

    def _reading(self, p, images):
        """Check a slide read by the model: accepted, titled, readable, its boxes apart from each other and covering the
        ink."""
        n, rep, lines = p['page'], self.report, p['lines']
        rep.add(
            'warn',
            n,
            'review',
            'read by the model: view its review sheet; if the boxes and text match the slide, set "checked": true',
        )
        if p['kind'] == 'content' and not p['title']:
            rep.add(
                'warn',
                n,
                'no-title',
                'the reading has no title line (role "title"): add it, or accept the slide with "checked": true',
            )
        unread = [ln['text'] for ln in lines if '?' in ln['text']]
        if unread:
            rep.add(
                'warn',
                n,
                'unreadable',
                f'{len(unread)} line(s) contain "?" (words that could not be read), e.g. {unread[0][:40]!r}',
            )
        boxed = [ln for ln in lines if not ln.get('approx')]
        if len(boxed) < len(lines):
            rep.add(
                'info',
                n,
                'no-boxes',
                (
                    f'{len(lines) - len(boxed)} line(s) have no box: they have no position, and ink coverage is not '
                    'checked'
                ),
            )
        for i, a in enumerate(boxed):
            for b in boxed[i + 1 :]:
                if self._overlap(a, b) > 0.5:
                    rep.add(
                        'warn',
                        n,
                        'overlap',
                        f'boxes of {a["text"][:25]!r} and {b["text"][:25]!r} overlap: one of them is misplaced',
                    )
        if boxed and len(boxed) >= max(1, len(lines) // 2):
            self._coverage(p, boxed, images.render(n, 36))

    @staticmethod
    def _overlap(a, b):
        """Share of the smaller of two line boxes that lies inside the other, 0 to 1."""
        w = min(a['x1'], b['x1']) - max(a['x0'], b['x0'])
        h = min(a['bottom'], b['bottom']) - max(a['top'], b['top'])
        if w <= 0 or h <= 0:
            return 0
        return (
            w * h / min((a['x1'] - a['x0']) * (a['bottom'] - a['top']), (b['x1'] - b['x0']) * (b['bottom'] - b['top']))
        )

    def _coverage(self, p, boxed, img):
        """Is there drawing or text outside every line the model wrote down?"""
        k, pad = img.width / p['w'], 8
        covered = Image.new('L', img.size, 0)
        draw = ImageDraw.Draw(covered)
        for ln in boxed:
            draw.rectangle(
                ((ln['x0'] - pad) * k, (ln['top'] - pad) * k, (ln['x1'] + pad) * k, (ln['bottom'] + pad) * k), fill=255
            )
        mask = ink_mask(img)
        rest = ImageChops.multiply(mask, ImageChops.invert(covered))
        total, left = mask.histogram()[255], rest.histogram()[255]
        share = left / max(total, 1)
        drawn = bool(p['read'] and p['read']['diagram'])
        if share > (self.OUTSIDE_DRAWN if drawn else self.OUTSIDE) and left / (img.width * img.height) > 0.004:
            x0, t, x1, b = rest.getbbox()
            self.outside[p['page']] = (x0 / img.width, t / img.height, x1 / img.width, b / img.height)
            self.report.add(
                'warn',
                p['page'],
                'ink-outside',
                f'{share:.0%} of the ink lies outside every line box (x {x0 / img.width:.0%}-{x1 / img.width:.0%}, '
                f'y {t / img.height:.0%}-{b / img.height:.0%}): text or a figure may be missing'
                + ('' if drawn else '; describe a diagram in "diagram"'),
            )

    def review_tiles(self, images, dpi=72):
        """[(page, image)] for every slide the model read and every slide with a warning: red numbered boxes are the
        reading's lines, a blue box is ink no line covers."""
        pages = self._to_review(
            [p['page'] for p in self.smap.pages if p['source'] == 'model'], lambda n: self.smap.page(n)['lines']
        )
        tiles = []
        for n in pages:
            p, img = self.smap.page(n), images.render(n, dpi)
            k, draw, font = img.width / p['w'], ImageDraw.Draw(img), sheet_font(max(11, img.height // 40))
            for i, ln in enumerate(p['lines'], 1):
                if p['source'] == 'model' and not ln.get('approx'):
                    draw.rectangle(
                        (ln['x0'] * k, ln['top'] * k, ln['x1'] * k, ln['bottom'] * k), outline='#C00000', width=2
                    )
                    draw.text((ln['x0'] * k + 2, ln['top'] * k + 1), str(i), fill='#C00000', font=font)
            if n in self.outside:
                x0, t, x1, b = self.outside[n]
                draw.rectangle(
                    (x0 * img.width, t * img.height, x1 * img.width, b * img.height), outline='#0050C8', width=3
                )
            tiles.append((n, captioned(img, f'p.{n}')))
        return tiles


class DocVerifier(Verifier):
    """Checks that a document was typed completely and plausibly. run() -> Report; review_tiles() -> each page beside
    its typed text."""

    FIX = 'type the page from its picture and use "force": true'
    SPARSE = 0.3  # typed characters per unit of ink below this share of the document's median suggests skipped text
    SIMILAR = 0.85  # least similarity between a forced reading and the text layer it replaced

    def __init__(self, doc):
        """doc = the typeddoc.TypedDoc to check."""
        super().__init__(doc.id, doc)
        self.doc = doc

    def run(self):
        """Check every page (unread, blank, typed by the model, made by OCR, undescribed figures, the text itself), then
        the document: text density, question numbers, marks."""
        for p in self.doc.pages:
            n = p['page']
            if p['source'] == 'none':
                self.report.add(
                    'error',
                    n,
                    'unread',
                    'no text layer and no reading: view its contact sheet and type it into the reads file',
                )
            elif p['source'] == 'blank':
                self.report.add('info', n, 'blank', 'blank page')
            elif p['source'] == 'model':
                self.report.add(
                    'warn',
                    n,
                    'review',
                    (
                        'typed by the model: view its review sheet (page left, typed text right); if they match, set '
                        '"checked": true'
                    ),
                )
            if p['source'] == 'text' and p['scan']:
                self.report.add(
                    'warn',
                    n,
                    'ocr',
                    'a scan whose text layer was made by OCR software, which misreads words and scrambles tables '
                    'without a sign: '
                    'compare it with the picture on its review sheet; set "checked": true if it matches, else '
                    f'{self.FIX}',
                )
            if p['source'] == 'text' and p['figure'] and not p['figures']:
                self.report.add(
                    'warn',
                    n,
                    'figure',
                    'the page has a picture or a drawing that its text layer does not hold (a diagram, a graph, an '
                    'answer '
                    'written as an image): describe each in "figures" with every label, or set "checked": true if it '
                    'is only decoration',
                )
            self._text_layer(n, p['text'])
            self._typed(p)
        self._density()
        self._questions()
        self._marks()
        return self.report

    def _typed(self, p):
        """Words typed as [?], and a forced reading that differs much from the text layer it replaced."""
        n, text = p['page'], p['text']
        if not text:
            return
        if text.count('[?]'):
            self.report.add(
                'warn', n, 'unreadable', f"{text.count('[?]')} word(s) typed as [?]: look at the picture again"
            )
        if p['source'] == 'model' and len(p['layer'].strip()) >= TypedDoc.MIN_CHARS:
            same = difflib.SequenceMatcher(None, normal(p['layer']), normal(text), autojunk=False).ratio()
            if same < self.SIMILAR:
                self.report.add(
                    'warn', n, 'differs', f'the typed page matches its text layer only {same:.0%}: check which is right'
                )

    def _density(self):
        """Typed characters per unit of ink: a typed page far below the document's median probably skipped some text."""
        typed = [p for p in self.doc.pages if p['text']]
        if len(typed) < 3:
            return
        with PageImages(self.doc.pdf) as images:
            ratio = {
                p['page']: len(re.sub(r'\s', '', p['text']))
                / max(ink_share(ink_mask(images.render(p['page'], 36))), 0.002)
                for p in typed
            }
        median = statistics.median(ratio.values())
        for p in typed:
            if p['source'] == 'model' and ratio[p['page']] < self.SPARSE * median:
                self.report.add(
                    'warn',
                    p['page'],
                    'sparse',
                    (
                        'far less text than its ink suggests: part of the page (a column, a table, a caption) may be '
                        'missing'
                    ),
                )

    def _questions(self):
        """Question numbers run 1, 2, 3 ... (a new run may start at 1, e.g. a second section). Book pages and excerpts
        start elsewhere: accept that with "accept": {"q-start": "reason"}."""
        text = self.doc.text()
        nums = [int(x) for x in self.doc.QNUM_Q.findall(text)]
        if len(nums) < 2:
            nums = [int(x) for x in self.doc.QNUM_BARE.findall(text)]
        if not nums:
            self.report.add(
                'info',
                None,
                'no-questions',
                'no question numbers found (Q1 / 1.): fine for answers without numbers, or unnumbered questions',
            )
            return
        runs = [[nums[0]]]
        for x in nums[1:]:
            if x < runs[-1][-1]:
                runs.append([x])
            else:
                runs[-1].append(x)
        for r in runs:
            if r[0] != 1:
                self.report.add(
                    'warn',
                    None,
                    'q-start',
                    f'a run of questions starts at {r[0]}, not 1: a missing first page, or an excerpt',
                )
            dup = sorted({x for x in r if r.count(x) > 1})
            if dup:
                self.report.add(
                    'warn',
                    None,
                    'q-repeat',
                    (
                        f'question number(s) {dup} appear twice in one run: a page typed twice, or a sub-part taken '
                        'for a question'
                    ),
                )
            gaps = [x for a, b in zip(r, r[1:]) for x in range(a + 1, b)]
            if gaps:
                self.report.add(
                    'warn', None, 'q-gap', f'question number(s) {gaps} are missing between {r[0]} and {r[-1]}'
                )

    def _marks(self):
        """Compare the marks printed next to questions with the total the document states."""
        marks = [float(next(x for x in m if x)) for m in self.doc.MARKS.findall(self.doc.text())]
        total = self.doc.stated_total()
        states = (
            f'the document states {total[1]}' + (f' = {total[0]:g} (more than one paper)' if '+' in total[1] else '')
            if total
            else ''
        )
        if marks and total and abs(sum(marks) - total[0]) > 0.01:
            self.report.add(
                'warn',
                None,
                'marks-total',
                f'the marks printed next to questions add up to {sum(marks):g}, but {states}: a mark missed, '
                'written in a form not recognised, counted twice, or a page missing (or a choice of questions)',
            )
        elif marks:
            self.report.add(
                'info',
                None,
                'marks',
                f'{len(marks)} marks found, adding up to {sum(marks):g}' + (f' ({states})' if total else ''),
            )
        elif total:
            self.report.add('info', None, 'marks', f'no marks printed next to questions; {states}')

    def review_tiles(self, images, dpi=72):
        """[(page, image)]: each page the model typed or that has a warning, the original left and the typed text
        right."""
        pages = self._to_review(
            [p['page'] for p in self.doc.pages if p['source'] == 'model'], lambda n: self.doc.pages[n - 1]['text']
        )
        return [
            (n, captioned(self._beside(images.render(n, dpi), self.doc.pages[n - 1]['text']), f'p.{n}')) for n in pages
        ]

    @staticmethod
    def _beside(img, text):
        """The page picture and its typed text side by side, the text in the largest size that fits."""
        for size in (16, 13, 11, 9, 8):  # the largest type at which the text fits
            font = sheet_font(size)
            cols = max(20, int(img.width / (size * 0.6)))
            rows = [
                r
                for line in text.splitlines()
                for r in (textwrap.wrap(line, cols, replace_whitespace=False, drop_whitespace=False) or [''])
            ]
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
