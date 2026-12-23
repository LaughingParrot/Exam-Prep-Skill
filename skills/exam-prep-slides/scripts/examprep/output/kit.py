"""DRAW: every inserted page and every overlay of the study copy, drawn once into a private temporary folder.

Drawing.draw() makes the legend, the solve sets, the idea slides, the notes and the corner tags, and returns them as
Drawn. `build.py --check` only draws (a rehearsal); a build goes on to merge what was drawn.
"""

import contextlib
import os
from dataclasses import dataclass

import pdfplumber
from reportlab.lib.colors import HexColor, white

from examprep.core.errors import UserError
from examprep.core.labels import range_text
from examprep.drawing import typeset as ts
from examprep.drawing.elements import Note, Text
from examprep.drawing.measure import from_map
from examprep.drawing.notes import draw as draw_note, place as place_note, text_size as note_size
from examprep.drawing.slide import CORNER_TAG, Slide, flow
from examprep.drawing.tables import Table
from examprep.drawing.templates import TEMPLATES, sized
from examprep.output.captions import asked, footer, footnote, label, with_label
from examprep.planning.records import TAGS, stated
from examprep.reading import pages

TAG_FONT = 7.5  # label size of a corner tag, points


@contextlib.contextmanager
def _declared_at(where):
    """A UserError raised while drawing names the config.py line that declared the content."""
    try:
        yield
    except UserError as e:
        raise UserError(f'{where}: {e}') from None


@dataclass
class Insert:
    """A run of SOLVE pages after one slide: pages start .. start+count-1 of the solve canvas, the bookmark that opens
    them (None: none of their own), the chapter it sits under, and the topic whose solve set they hold."""

    start: int
    count: int
    bookmark: str | None
    chapter: str | None
    topic: str | None = None


@dataclass
class Drawn:
    """What Drawing.draw made: the runs of solve pages after each slide, each question's solve pages, the note overlay
    page and the idea slides of each annotated slide, and the corner-tag page of each (tag, page size)."""

    groups: dict  # {slide: [Insert]}, in the order they follow the slide
    spans: dict  # {question id: (first, last) page of the solve canvas}
    overlay: dict  # {slide: page of the notes canvas}
    idea: dict  # {slide: (first page of the ideas canvas, count)}
    tags_at: dict  # {(tag, w, h): page of the tags canvas}


class Drawing:
    """Every inserted page and overlay, drawn into the run's private temporary folder."""

    CANVASES = ('solve', 'notes', 'ideas', 'tags')

    def __init__(self, plan, smap, src, tmp):
        """plan = the resolved plan; smap = its SlideMap; src = a PdfReader of the slides; tmp = the folder for the PDFs
        drawn here."""
        self.plan, self.smap, self.src, self.tmp = plan, smap, src, tmp
        self.paths = {k: os.path.join(tmp, f'{k}.pdf') for k in self.CANVASES}
        self.log = []  # (level, page, code, message) for the verification report

    def draw(self):
        """Draw everything into self.paths: the legend and solve sets (solve), notes (notes), idea slides (ideas),
        corner tags (tags)."""
        c = ts.Canvas(self.paths['solve'])
        self.legend(c)
        groups, spans = self.solve_sets(c)
        c.save()
        overlay, idea = self.annotations()
        return Drawn(groups, spans, overlay, idea, self.corner_tags())

    def size(self, page):
        """(width, height) of an original slide as it is shown, in points."""
        return pages.size(self.src.pages[page - 1])

    def template(self, page, name=None):
        """The look of slides inserted after `page`: `name`, look(page, ...), or measured from the slide map."""
        name = name or self.plan.looks.get(page, (None,))[0]
        return sized(name, self.size(page)) if name else from_map(self.smap, page, self.tmp)

    def legend(self, c):
        """The legend follows slide 1, but slide 1 is usually a cover (white title on a band, content far down): it
        takes the look of the first slide a solve set follows, a regular content slide."""
        anchors = [t.anchor for k, t in self.plan.topics.items() if self.plan.solve_set(k)]
        s = Slide(
            c,
            self.template(min(anchors, default=1)),
            'How to use this copy',
            ['Inserted page – the original slides are unchanged; corner tags were added on top.'],
        )
        s.frame()
        y, x = s.y - 6, s.x0 + 20
        for tag, (colour, meaning) in TAGS.items():
            _triangle(c, x, y, 38, colour, tag, 26, 12)
            used = Text(f'<b>{tag}</b> – {meaning}', size=14).draw(s, x + 56, y - 8, s.x1 - x - 56)
            y -= max(44, used + 14)  # a meaning that wraps (a narrow page) pushes the next row down
        w = s.x1 - x
        text = (
            'Inserted slides copy the look of the slides around them. Each question is written once, starts with where '
            'it was asked, '
            'and is followed by its solution; the small footer gives the files and pages of the question and of its '
            'answer. Answers marked * were completed or solved by AI.'
        )
        if any(self.plan.on_slide(q) is not None for q in self.plan.questions):
            text += ' A slide that sets an exercise is followed by its solution.'
        if self.plan.notes:
            text += (
                ' Orange ▸ notes with an arrow explain a step a slide leaves out; an IDEA slide follows when a '
                'longer explanation is needed.'
            )
        fitting = [size for size in (14, 13, 12, 11, 10, 9) if Text(text, size=size).height(s, w) <= y - 4 - s.ybot]
        Text(text, size=fitting[0] if fitting else 8).draw(s, x, y - 4, w)
        c.showPage()

    def _summary(self, tq):
        """The head of a solve set: in how many exam papers (and other sources) the topic was asked, the marks the
        sources state and their share, and the latest source; then one row per place, a question's places grouped."""
        plan = self.plan
        places = [p for q in tq for p in q.places]
        used = sorted({p.source for p in places}, key=lambda s: plan.sources[s].rank)
        exams = [s for s in plan.sources.values() if s.kind == 'exam']
        parts = []
        if exams:
            asked_in = [s for s in used if plan.sources[s].kind == 'exam']
            parts.append(
                f'Asked in <b>{len(asked_in)}/{len(exams)}</b> exam papers'
                if asked_in
                else 'Not asked in the exam papers'
            )
            others = len(used) - len(asked_in)
            if others:
                parts.append(f'<b>{others}</b> other source' + ('s' if others > 1 else ''))
        else:
            parts.append(f'Asked in <b>{len(used)}/{len(plan.sources)}</b> sources')
        marks = stated(places)
        if marks:
            share = 100 * marks / stated(p for q in plan.questions for p in q.places)
            parts.append(f'<b>{marks:g}</b> mark{"" if marks == 1 else "s"} ({share:.1f}% of all stated marks)')
        parts.append(f'latest: <b>{ts.literal(plan.sources[used[0]].name)}</b>')
        rows, spans = [['Asked in', 'Times', 'Marks', 'Answer']], {}
        for q in tq:
            first = len(rows)
            for i, p in enumerate(q.places):
                rows.append(
                    [
                        asked(plan, p),
                        len(q.places) if i == 0 else '',
                        f'{p.marks:g}' if p.marks is not None else '–',
                        {'key': 'Key', 'key+ai': 'Key + AI*', 'ai': 'AI*'}[q.by] if i == 0 else '',
                    ]
                )
            if len(q.places) > 1:
                spans.update({(first, 1): (len(q.places), 1), (first, 3): (len(q.places), 1)})
        return [Text(' · '.join(parts), size=18), Table(rows, size=13, spans=spans)]

    def _question(self, c, tpl, q, title, solution_title):
        """A question's slides and its solution's slides. Returns the page count."""
        plan, lines, n = self.plan, footer(self.plan, q), 0
        with _declared_at(q.where):
            if q.q:
                n += flow(
                    c,
                    tpl,
                    title,
                    with_label(q.q, label(plan, q)) + ([Note('Hint: ' + q.hint)] if q.hint else []),
                    lines,
                )
            n += flow(c, tpl, solution_title + ('*' if q.by == 'ai' else ''), q.a, lines, footnote(q))
        return n

    def solve_sets(self, c):
        """Draws, after the legend (page 0 of this canvas): each topic's solve set, and the solution of every question
        asked on a slide. Returns {slide: [Insert]} in the order they follow the slide, and {question id: (first page,
        last page)}."""
        plan, idx, groups, spans = self.plan, 1, {}, {}
        for q in plan.questions:  # solutions of the exercises the slides set, right after their slide
            page = plan.on_slide(q)
            if page is None:
                continue
            start = idx
            idx += self._question(
                c, self.template(page), q, f'Exercise on slide {page}', f'Solution to the exercise on slide {page}'
            )
            spans[q.id] = (start, idx - 1)
            groups.setdefault(page, []).append(
                Insert(start, idx - start, f'Solution: slide {page}', plan.topics[q.topic].chapter)
            )
        for key, t in plan.topics.items():
            tq = plan.solve_set(key)
            if not tq:
                continue
            tpl = self.template(t.anchor)
            start = idx
            idx += flow(
                c,
                tpl,
                f'Solve Set: {t.name}',
                self._summary(tq),
                [
                    (
                        'Inserted solve set – exam papers first, newest first. Topic slides: '
                        f'{range_text(t.range) or t.anchor}.'
                    )
                ],
                '* AI = completed or solved by AI (not in any official answer).'
                if any(q.by != 'key' for q in tq)
                else None,
            )
            groups.setdefault(t.anchor, []).append(Insert(start, 0, f'Solve: {t.name}', t.chapter, key))
            for q in tq:
                first = idx
                idx += self._question(c, tpl, q, f'Solve: {t.name}', f'Solution: {t.name}')
                spans[q.id] = (first, idx - 1)
            groups[t.anchor][-1].count = idx - start
        return groups, spans

    def annotations(self):
        """Notes on original slides (one overlay page per annotated slide, canvas notes) and IDEA slides for notes that
        do not fit (canvas ideas). Returns {slide: overlay page}, {slide: (first idea page, count)}."""
        by_page = {}
        for a in self.plan.notes:
            by_page.setdefault(a.page, []).append(a)
        if not by_page:
            return {}, {}
        ov, ideas = ts.Canvas(self.paths['notes']), ts.Canvas(self.paths['ideas'])
        overlay, idea, n_ov, n_idea = {}, {}, 0, 0
        with pdfplumber.open(self.smap.pdf) as doc:
            for page in sorted(by_page):
                ov.setPageSize(self.size(page))
                taken, drew, start = [], False, n_idea
                size = note_size(
                    TEMPLATES[from_map(self.smap, page, self.tmp)]['size']
                )  # follows the slide's own body text
                for a in by_page[page]:
                    pl, why = (
                        (None, 'an idea slide was asked for')
                        if a.idea_only
                        else place_note(doc, page, a.box, a.text, taken, size)
                    )
                    if pl:
                        draw_note(ov, pl)
                        taken += pl['obstacles']
                        drew = True
                        self.log.append(('info', page, 'note', f'note placed ({a.where})'))
                        continue
                    self.log.append(('info', page, 'idea', f'note not placed ({why}): IDEA slide inserted ({a.where})'))
                    with _declared_at(a.where):
                        n_idea += flow(
                            ideas,
                            self.template(page, a.look),
                            f'Idea: {a.title or self.slide_title(page)}',
                            a.idea or [Text(a.text, size=18)],
                            [f'Inserted idea slide – explains slide {page}'],
                        )
                if drew:
                    ov.showPage()
                    overlay[page], n_ov = n_ov, n_ov + 1
                if n_idea > start:
                    idea[page] = (start, n_idea - start)
        if overlay:
            ov.save()
        if idea:
            ideas.save()
        return overlay, idea

    def slide_title(self, page):
        """The slide's own title as literal text (its $, < and & are not markup), or 'slide N' when it has none."""
        title = ' '.join(self.smap.title(page).split())
        return ts.literal(title) if title else f'slide {page}'

    def corner_tags(self):
        """One overlay page per (tag, page size), canvas tags. Returns {(tag, w, h): page index}."""
        sizes = sorted({tuple(round(v, 1) for v in self.size(p)) for p in range(1, len(self.src.pages) + 1)})
        c, at = ts.Canvas(self.paths['tags']), {}
        for w, h in sizes:
            for tag, (colour, _) in TAGS.items():
                c.setPageSize((w, h))
                _triangle(c, w - CORNER_TAG, h, CORNER_TAG, colour, tag, CORNER_TAG - 15, 15)
                c.showPage()
                at[(tag, w, h)] = len(at)
        c.save()
        return at


def _triangle(c, x, y, side, colour, label, lx, ly):
    """A right triangle in the top-right corner of the square at (x, y) (top-left, PDF coordinates) with its label at
    45°."""
    c.setFillColor(HexColor(colour))
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x + side, y)
    p.lineTo(x + side, y - side)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.saveState()
    c.translate(x + lx, y - ly)
    c.rotate(-45)
    c.setFillColor(white)
    c.setFont('Sans-B', TAG_FONT)
    c.drawCentredString(0, 2, label)
    c.restoreState()
