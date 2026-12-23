"""The question index workbook, written from the resolved plan and from where build.py put each solve page.

Sheets
  Chapters     per chapter: places asked, marks, share, recent-weighted share, priority, first PDF page, KEY / SKIM /
               SKIP slide counts
  Topics       per topic, highest recent-weighted share first: the same, plus where its solve set starts
  <chapter>    one row per question: topic, slides to read, every place it was asked, marks, answer source, solve pages
  Places       the ledger: one row per place a question was asked (source, label, page, marks stated / size / estimated
               / used, weight)
  Sources      one row per source: what it is, its weight and why, its answer file, marks found against the total it
               states, doubts
  Marks scale  the marks each size stands for, and why
  Slide guide  runs of KEY / SKIM / SKIP slides
Marks are the marks used (stated, else estimated from the size). Recent-weighted shares multiply each place's marks by
its source's weight.
"""

import datetime
import io
import re
import zipfile
from itertools import groupby

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill

from examprep.core.labels import pages_text, range_text
from examprep.planning.records import SLIDE_TAGS, TAGS, stated

HEAD_FILL = PatternFill('solid', fgColor='F3F3F3')


def _priority(share, chapter):
    """The study priority that a recent-weighted share (in percent) of a chapter (chapter=True) or a topic stands
    for."""
    if share <= 0:
        return '5 - Skip (never asked)'
    steps = (10, 3, 1) if chapter else (6, 2, 1)
    return (
        '1 - Must do'
        if share >= steps[0]
        else '2 - High'
        if share >= steps[1]
        else '3 - Medium'
        if share >= steps[2]
        else '4 - Low'
    )


def _percent(ws, cols):
    """Show the numbers of the columns named in cols ('EF' = E and F) as percentages; the header row stays."""
    for c in cols:
        for cell in ws[c][1:]:
            cell.number_format = '0.0%'


class IndexWorkbook:
    """The question index being written: one method per kind of sheet, in the order the sheets appear (write_all).

    plan    the resolved Plan
    layout  where build.py put everything:
              question      {question id: dict(first, last, label_first, label_last)}  its solve pages: PDF pages and
                            page labels
              chapter_page  {chapter title: PDF page}                                  where each chapter starts
              solve_set     {topic key: dict(label, page)}                             where each solve set starts"""

    def __init__(self, plan, layout):
        """plan = the resolved Plan; layout = where everything is in the study copy (publish._layout)."""
        self.plan, self.layout = plan, layout
        self.wb = Workbook()
        self.wb.remove(self.wb.active)
        self.places = [(q, p) for q in plan.questions for p in q.places]
        self.total = sum(p.used for _, p in self.places) or 1
        self.weighted = sum(self._weighted(p) for _, p in self.places) or 1

    # ---- shared by the sheets

    def _weighted(self, place):
        """A place's marks times the weight of its source."""
        return place.used * self.plan.sources[place.source].weight

    def _sheet(self, title, columns):
        """A new sheet with a bold, frozen header row. columns = [(heading, width)]; the title is made a valid, unused
        sheet name (Excel ignores case, keeps 'History' for itself, and allows 31 characters and no quote at either
        end)."""
        name = wanted = re.sub(r'[:\\/?*\[\]]', '-', title)[:31].strip(" '") or 'Sheet'
        taken, k = {'history'} | {n.casefold() for n in self.wb.sheetnames}, 2
        while name.casefold() in taken:
            name, k = f'{wanted[:26]} ({k})', k + 1
        ws = self.wb.create_sheet(name)
        ws.append([heading for heading, _ in columns])
        for i, (cell, (_, width)) in enumerate(zip(ws[1], columns), 1):
            cell.fill, cell.font = HEAD_FILL, Font(bold=True)
            ws.column_dimensions[ws.cell(1, i).column_letter].width = width
        ws.freeze_panes = 'A2'
        return ws

    @staticmethod
    def _row(ws, values):
        """Append a row of data: a text is stored as text, even one that starts with = like a formula or holds a
        character that Excel does not allow."""
        ws.append([ILLEGAL_CHARACTERS_RE.sub(' ', v) if isinstance(v, str) else v for v in values])
        for cell in ws[ws.max_row]:
            if cell.data_type == 'f':
                cell.data_type = 's'

    def _file(self, f):
        """A source's file as the workbook names it (Plan.shown)."""
        return self.plan.shown(f)

    def _stats(self, questions):
        """(places asked, marks, share of all marks, recent-weighted share, ids of the sources asked in) of some
        questions."""
        mine = [p for q, p in self.places if q in questions]
        marks = sum(p.used for p in mine)
        return (
            len(mine),
            marks,
            marks / self.total,
            sum(self._weighted(p) for p in mine) / self.weighted,
            {p.source for p in mine},
        )

    def _chapter(self, q):
        """Title of the chapter a question belongs to."""
        return self.plan.topics[q.topic].chapter

    def _topic_slides(self, t):
        """The slides that teach a topic, or its anchor when the slides do not teach it."""
        return range_text(t.range) or f'p. {t.anchor}'

    def _slides_to_read(self, q):
        """The topic's slides, then the slides outside them that this question also needs (taught=)."""
        t = self.plan.topics[q.topic]
        extra = [x for x in q.taught if not t.range or not t.range[0] <= x <= t.range[1]]
        return ', '.join(filter(None, [self._topic_slides(t), pages_text(extra)]))

    def _answer(self, q):
        """(where the answer is, what kind of answer it is)."""
        if q.by == 'ai':
            return 'Not answered in any source', 'Solved by AI*'
        s = self.plan.sources[q.answer.source]
        return (
            f'{self._file(s.answers)} {pages_text(q.answer.pages)}',
            'Key + AI-completed steps*' if q.by == 'key+ai' else 'Official answer',
        )

    def _solve_labels(self, q):
        """'<first label> to <last label>' of a question's solve pages."""
        at = self.layout['question'][q.id]
        return f"{at['label_first']} to {at['label_last']}"

    # ---- the sheets

    def chapters(self):
        """Weightage per chapter, with a total row and the KEY / SKIM / SKIP counts of its slides."""
        plan = self.plan
        ws = self._sheet(
            'Chapters',
            [
                ('Chapter', 40),
                ('Original slides', 14),
                ('Places asked', 12),
                ('Marks', 10),
                ('Share of all marks', 14),
                ('Recent-weighted share', 18),
                (f'Sources asked in (of {len(plan.sources)})', 18),
                ('Priority', 22),
                ('Starts at PDF page', 14),
                ('KEY / SKIM / SKIP slides', 20),
            ],
        )
        ends = [first - 1 for _, first in plan.chapters[1:]] + [plan.n]
        for (title, first), last in zip(plan.chapters, ends):
            n, marks, share, recent, used = self._stats([q for q in plan.questions if self._chapter(q) == title])
            tags = [plan.tags[p] for p in range(first, last + 1)]
            self._row(
                ws,
                [
                    title,
                    f'{first}-{last}',
                    n,
                    marks,
                    share,
                    recent,
                    len(used),
                    _priority(100 * recent, True),
                    self.layout['chapter_page'][title],
                    ' / '.join(str(tags.count(t)) for t in SLIDE_TAGS),
                ],
            )
        end = ws.max_row
        ws.append(['Total', None, f'=SUM(C2:C{end})', f'=SUM(D2:D{end})', f'=SUM(E2:E{end})', f'=SUM(F2:F{end})'])
        _percent(ws, 'EF')

    def topics(self):
        """Weightage per topic that has questions, highest recent-weighted share first, with where its solve set
        starts."""
        plan, srcs = self.plan, self.plan.sources
        ws = self._sheet(
            'Topics',
            [
                ('Topic', 36),
                ('Chapter', 30),
                ('Slides to read', 16),
                ('Questions', 10),
                ('Places asked', 12),
                ('Marks', 10),
                ('Share of all marks', 14),
                ('Recent-weighted share', 18),
                ('Sources', 10),
                ('Newest source', 26),
                ('Priority', 16),
                ('Solve set label', 14),
                ('Solve set PDF page', 14),
            ],
        )
        rows = []
        for key, t in plan.topics.items():
            asked = plan.questions_of(key)
            if not asked:
                continue
            n, marks, share, recent, used = self._stats(asked)
            newest = min((srcs[s] for s in used), key=lambda s: s.rank)
            at = self.layout['solve_set'].get(key, {})
            rows.append(
                [
                    t.name,
                    t.chapter,
                    self._topic_slides(t),
                    len(asked),
                    n,
                    marks,
                    share,
                    recent,
                    len(used),
                    newest.name,
                    _priority(100 * recent, False),
                    at.get('label', 'after its slides'),
                    at.get('page', ''),
                ]
            )
        for row in sorted(rows, key=lambda r: -r[7]):
            self._row(ws, row)
        _percent(ws, 'GH')

    def chapter(self, title):
        """One chapter's questions, one row each with every place it was asked; no sheet for a chapter without
        questions."""
        srcs, asked = self.plan.sources, [q for q in self.plan.questions if self._chapter(q) == title]
        if not asked:
            return
        ws = self._sheet(
            title,
            [
                ('Question', 10),
                ('Topic', 30),
                ('Slides to read', 16),
                ('Times asked', 11),
                ('Asked in', 60),
                ('Marks', 8),
                ('Answer source', 28),
                ('Answer type', 22),
                ('Solve pages (labels)', 20),
                ('PDF pages', 10),
            ],
        )
        for q in asked:
            source, kind = self._answer(q)
            at = self.layout['question'][q.id]
            self._row(
                ws,
                [
                    q.id,
                    self.plan.topics[q.topic].name,
                    self._slides_to_read(q),
                    len(q.places),
                    '\n'.join(
                        f'{srcs[p.source].name} {p.shown} ({self._file(srcs[p.source].file)} p.{p.page})'
                        for p in q.places
                    ),
                    q.total,
                    source,
                    kind,
                    self._solve_labels(q),
                    f"{at['first']}-{at['last']}",
                ],
            )
            ws.cell(ws.max_row, 5).alignment = Alignment(wrap_text=True, vertical='top')
        ws.append([None, None, None, None, 'Total', f'=SUM(F2:F{ws.max_row})'])

    def ledger(self):
        """Sheet 'Places': one row per place a question was asked, in source order, with how its marks were found."""
        srcs = self.plan.sources
        ws = self._sheet(
            'Places',
            [
                ('Question', 10),
                ('Chapter', 30),
                ('Topic', 30),
                ('Source', 26),
                ('File', 26),
                ('Label', 8),
                ('Page', 6),
                ('Marks stated', 12),
                ('Size', 8),
                ('Marks estimated', 14),
                ('Marks used', 11),
                ('Source weight', 12),
                ('Solve pages', 18),
            ],
        )
        for q, p in sorted(self.places, key=lambda qp: (srcs[qp[1].source].rank, qp[1].page, qp[0].id)):
            s = srcs[p.source]
            self._row(
                ws,
                [
                    q.id,
                    self._chapter(q),
                    self.plan.topics[q.topic].name,
                    s.name,
                    self._file(s.file),
                    p.shown,
                    p.page,
                    p.marks,
                    p.size,
                    p.estimate,
                    p.used,
                    s.weight,
                    self._solve_labels(q),
                ],
            )

    def sources(self):
        """Every source: what it is, its weight and why, its answers, and its marks checked against the total it
        states."""
        ws = self._sheet(
            'Sources',
            [
                ('Id', 16),
                ('Name', 24),
                ('Title', 40),
                ('File', 26),
                ('Kind', 10),
                ('Date', 12),
                ('Made for this course', 12),
                ('Weight', 8),
                ('Why this weight', 40),
                ('Answer file', 26),
                ('Places', 8),
                ('Marks stated', 12),
                ('Total the document states', 14),
                ('Check', 24),
                ('Doubts', 40),
            ],
        )
        for s in sorted(self.plan.sources.values(), key=lambda s: s.rank):
            mine = self.plan.places_of(s.id)
            marks = stated(mine)
            check = (
                ''
                if s.total is None
                else ('adds up' if abs(marks - s.total) < 0.01 else f'differs by {marks - s.total:+g}')
            )
            self._row(
                ws,
                [
                    s.id,
                    s.name,
                    s.title,
                    self._file(s.file),
                    s.kind,
                    s.date,
                    'yes' if s.for_course else 'no',
                    s.weight,
                    s.basis,
                    self._file(s.answers) if s.key else '(same file)',
                    len(mine),
                    marks,
                    s.total,
                    check,
                    s.unsure,
                ],
            )

    def marks_scale(self):
        """The marks each question size stands for, and what that is based on."""
        ws = self._sheet('Marks scale', [('Size', 10), ('Marks used', 12), ('Based on', 60)])
        for row in self.plan.scale:
            ws.append(list(row))
        ws.append([])
        ws.append(
            [
                (
                    'A place that states no marks takes the marks of its question\'s size (small / mid / big, judged '
                    'from the size and depth of the solution). Stated marks are never changed.'
                )
            ]
        )

    def slide_guide(self):
        """Runs of neighbouring slides with the same tag, and what the tag means."""
        ws = self._sheet('Slide guide', [('Original slides', 16), ('Tag', 8), ('Meaning', 80)])
        tags = self.plan.tags
        for tag, run in groupby(sorted(tags), key=tags.get):
            run = list(run)
            ws.append([f'{run[0]}-{run[-1]}' if len(run) > 1 else str(run[0]), tag, TAGS[tag][1]])

    def write_all(self):
        """Write every sheet, in the order they appear in the workbook."""
        self.chapters()
        self.topics()
        for title, _ in self.plan.chapters:
            self.chapter(title)
        self.ledger()
        self.sources()
        self.marks_scale()
        self.slide_guide()


def write(plan, layout, path):
    """Write the question index of a resolved plan to path (.xlsx); layout as in IndexWorkbook. Returns the sheet
    names."""
    book = IndexWorkbook(plan, layout)
    book.write_all()
    _save_reproducibly(book.wb, path)
    return book.wb.sheetnames


def _save_reproducibly(wb, path):
    """Save so that the same plan gives a byte-identical file (build.json's hashes then mean something): the workbook's
    created / modified times and every zip entry's time are fixed."""
    fixed = datetime.datetime(2000, 1, 1)
    wb.properties.created = wb.properties.modified = fixed
    buf = io.BytesIO()
    wb.save(buf)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as src, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == 'docProps/core.xml':
                data = re.sub(rb'(<dcterms:(?:created|modified)[^>]*>)[^<]*', rb'\g<1>2000-01-01T00:00:00Z', data)
            dst.writestr(zipfile.ZipInfo(info.filename, date_time=fixed.timetuple()[:6]), data, zipfile.ZIP_DEFLATED)
    with open(path, 'wb') as f:
        f.write(out.getvalue())
