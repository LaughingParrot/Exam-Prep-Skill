"""Build the study kit from config.py: the study copy of the slides (PDF) and the question index (xlsx).

usage:  python3 build.py CONFIG.py --check      validate config.py against the slides, draw every inserted page in a throwaway folder,
                                          and print the plan; nothing is written
        python3 build.py CONFIG.py OUT_DIR      build, verify and publish

Pipeline. Each stage reads only what the stages before it produced; OUT_DIR changes only if every stage succeeds.
  1. PLAN     plan.load + resolve: config.py checked as a whole against the slide map of `scan.py slides`
  2. DRAW     in a private temporary folder: legend, solve sets, idea slides, notes on original slides, corner tags
  3. MERGE    original slides + overlays + inserted pages; page labels; bookmarks
  4. VERIFY   the merged PDF: page count; every original slide in place with its text and label; every bookmark on its slide;
              glyphs and shaping; stated totals; typed versions of the sources up to date. An error stops the build here.
  5. PUBLISH  the PDF, the index workbook (index.py) and build.json (hashes of every input and product, the plan's counts and the
              verification report), moved into OUT_DIR together (base.Staging), build.json last.
The study copy: every original slide unchanged underneath, with a KEY / SKIM / SKIP corner tag and any notes; a legend after slide 1;
after each topic's anchor slide its solve set (summary, then each question and its solution, SOLVE tag); IDEA slides after slides
whose note did not fit. Page labels: original slides keep their number; inserted pages are <slide>-S<k> (legend, solve pages) and
<slide>-I<k> (idea slides). Bookmarks: the chapters at the top level, every original bookmark under its chapter, a red
"Solve: <topic>" entry for each solve set.
"""
import argparse
import contextlib
import os
import re
import shutil
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from typing import Optional

import pdfplumber
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.colors import HexColor, white

import index
import looks
import pages
import plan as planning
import typeset as ts
from base import Report, Staging, UserError, chapter_of, cli, file_hash, load_json, one_line, pages_text, range_text, save_json, shown_path, status
from diagram import Diagram
from elements import Note, Table, Text, walk
from notes import draw as draw_note, place as place_note, text_size as note_size
from plan import TAGS, stated
from slide import CORNER_TAG, SHRUNK, Slide, flow
from slidemap import SlideMap
from typeddoc import typed_path

TAG_FONT = 7.5                       # label size of a corner tag, points
MAX_PLACES = 3                       # places listed in a label or footer; more are counted and left to the index
FOOTER_CHARS = 150                   # a question's footer takes one line up to this length, two lines beyond it


@contextlib.contextmanager
def _declared_at(where):
    """A UserError raised while drawing names the config.py line that declared the content."""
    try:
        yield
    except UserError as e:
        raise UserError(f'{where}: {e}') from None


# ---------------------------------------------------------------------------------------------------- labels and footers

def asked(plan, p):
    """Where a place is, in a few words: 'Tutorial 3, Q2', 'Final 2024, Q7(b)', 'Slide 32'. The
    name and the label are escaped (typeset.literal): they are shown as typed, whatever characters they hold."""
    s = plan.sources[p.source]
    if s.kind == 'slides':
        plain = p.label.strip().lower() in (str(p.page), f'slide {p.page}', f'p.{p.page}')
        return f'Slide {p.page}' + ('' if plain else f', {ts.literal(p.shown)}')
    return ts.literal(f'{s.name}, {p.shown}')


def marks_of(p):
    """' [6 marks]' for a place, or '' when it states none."""
    return f' [{p.marks:g} mark{"" if p.marks == 1 else "s"}]' if p.marks is not None else ''


def label(plan, q):
    """The question's label on its slide: where it was asked (the newest place first), with the marks printed there."""
    first = asked(plan, q.places[0]) + marks_of(q.places[0])
    more = [asked(plan, p) for p in q.places[1:]]
    if len(more) > MAX_PLACES - 1:
        more = more[:MAX_PLACES - 1] + [f'{len(q.places) - MAX_PLACES} more']
    return first + (f' (also {"; ".join(more)})' if more else '')


def with_label(elements, text):
    """The question's elements with its label in bold in front: inside the first paragraph when it is plain text, else on a line of its own."""
    head = elements[0] if elements else None
    if isinstance(head, Text) and not head.bullet and not head.ai and not head.bold:
        return [head.prefixed(f'<b>{text}.</b> ')] + list(elements[1:])
    return [Text(f'<b>{text}</b>', after=6)] + list(elements)


def footer(plan, q):
    """The source line(s) of a question's slides: every place it was asked (newest source first) with its file and page, then where
    its answer is. One line when both parts are short."""

    def where(p):
        s = plan.sources[p.source]
        file = '' if s.name == s.stem or s.kind == 'slides' else f' – {ts.literal(os.path.basename(s.file))}'
        return f'{asked(plan, p)}{(f" [{p.marks:g} m]" if p.marks is not None else "")}{file} p.{p.page}' if s.kind != 'slides' else asked(plan, p)

    places = [where(p) for p in q.places]
    if len(places) > MAX_PLACES:
        places = places[:MAX_PLACES - 1] + [f'{len(places) - MAX_PLACES + 1} more in the question index']
    question = ('Asked in: ' if len(q.places) > 1 else 'Question: ') + ' · '.join(places)
    if q.by == 'ai':
        answer = 'Answer: solved by AI*'
    else:
        s = plan.sources[q.answer.source]
        answer = f'Answer: {ts.literal(os.path.splitext(os.path.basename(s.answers))[0])} {pages_text(q.answer.pages)}' + (' + AI-completed steps*' if q.by == 'key+ai' else '')
    return [f'{question}   |   {answer}'] if len(question) + len(answer) <= FOOTER_CHARS else [question, answer]


def footnote(q):
    """The footnote that explains the * of an AI answer or an AI-completed one; None for an official answer."""
    return {'ai': '* Solved by AI: no source answers it. The method is the one these slides teach.',
            'key+ai': '* Lines marked * were completed by AI; everything else is the official answer.'}.get(q.by)


# ---------------------------------------------------------------------------------------------------- 2. DRAW

@dataclass
class Insert:
    """A run of SOLVE pages after one slide: pages start .. start+count-1 of the solve canvas, the bookmark that opens them (None:
    none of their own), the chapter it sits under, and the topic whose solve set they hold."""
    start: int
    count: int
    bookmark: Optional[str]
    chapter: Optional[str]
    topic: Optional[str] = None


@dataclass
class Drawn:
    """What Drawing.draw made: the runs of solve pages after each slide, each question's solve pages, the note overlay page and the
    idea slides of each annotated slide, and the corner-tag page of each (tag, page size)."""
    groups: dict          # {slide: [Insert]}, in the order they follow the slide
    spans: dict           # {question id: (first, last) page of the solve canvas}
    overlay: dict         # {slide: page of the notes canvas}
    idea: dict            # {slide: (first page of the ideas canvas, count)}
    tags_at: dict         # {(tag, w, h): page of the tags canvas}


class Drawing:
    """Every inserted page and overlay, drawn into the run's private temporary folder."""
    CANVASES = ('solve', 'notes', 'ideas', 'tags')

    def __init__(self, plan, smap, src, tmp):
        """plan = the resolved plan; smap = its SlideMap; src = a PdfReader of the slides; tmp = the folder for the PDFs drawn here."""
        self.plan, self.smap, self.src, self.tmp = plan, smap, src, tmp
        self.paths = {k: os.path.join(tmp, f'{k}.pdf') for k in self.CANVASES}
        self.log = []                                    # (level, page, code, message) for the verification report

    def draw(self):
        """Draw everything into self.paths: the legend and solve sets (solve), notes (notes), idea slides (ideas), corner tags (tags)."""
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
        return looks.sized(name, self.size(page)) if name else looks.from_map(self.smap, page, self.tmp)

    def legend(self, c):
        """The legend follows slide 1, but slide 1 is usually a cover (white title on a band, content far down): it takes the look of
        the first slide a solve set follows, a regular content slide."""
        anchors = [t.anchor for k, t in self.plan.topics.items() if self.plan.solve_set(k)]
        s = Slide(c, self.template(min(anchors, default=1)), 'How to use this copy', ['Inserted page – the original slides are unchanged; corner tags were added on top.'])
        s.frame()
        y, x = s.y - 6, s.x0 + 20
        for tag, (colour, meaning) in TAGS.items():
            _triangle(c, x, y, 38, colour, tag, 26, 12)
            used = Text(f'<b>{tag}</b> – {meaning}', size=14).draw(s, x + 56, y - 8, s.x1 - x - 56)
            y -= max(44, used + 14)                  # a meaning that wraps (a narrow page) pushes the next row down
        w = s.x1 - x
        text = ('Inserted slides copy the look of the slides around them. Each question is written once, starts with where it was asked, '
                'and is followed by its solution; the small footer gives the files and pages of the question and of its answer. '
                'Answers marked * were completed or solved by AI.')
        if any(self.plan.on_slide(q) is not None for q in self.plan.questions):
            text += ' A slide that sets an exercise is followed by its solution.'
        if self.plan.notes:
            text += ' Orange ▸ notes with an arrow explain a step a slide leaves out; an IDEA slide follows when a longer explanation is needed.'
        fitting = [size for size in (14, 13, 12, 11, 10, 9) if Text(text, size=size).height(s, w) <= y - 4 - s.ybot]
        Text(text, size=fitting[0] if fitting else 8).draw(s, x, y - 4, w)
        c.showPage()

    def _summary(self, tq):
        """The head of a solve set: in how many exam papers (and other sources) the topic was asked, the marks the sources state
        and their share, and the latest source; then one row per place, a question's places grouped."""
        plan = self.plan
        places = [p for q in tq for p in q.places]
        used = sorted({p.source for p in places}, key=lambda s: plan.sources[s].rank)
        exams = [s for s in plan.sources.values() if s.kind == 'exam']
        parts = []
        if exams:
            asked_in = [s for s in used if plan.sources[s].kind == 'exam']
            parts.append(f'Asked in <b>{len(asked_in)}/{len(exams)}</b> exam papers' if asked_in else 'Not asked in the exam papers')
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
                rows.append([asked(plan, p), len(q.places) if i == 0 else '', f'{p.marks:g}' if p.marks is not None else '–',
                             {'key': 'Key', 'key+ai': 'Key + AI*', 'ai': 'AI*'}[q.by] if i == 0 else ''])
            if len(q.places) > 1:
                spans.update({(first, 1): (len(q.places), 1), (first, 3): (len(q.places), 1)})
        return [Text(' · '.join(parts), size=18), Table(rows, size=13, spans=spans)]

    def _question(self, c, tpl, q, title, solution_title):
        """A question's slides and its solution's slides. Returns the page count."""
        plan, lines, n = self.plan, footer(self.plan, q), 0
        with _declared_at(q.where):
            if q.q:
                n += flow(c, tpl, title, with_label(q.q, label(plan, q)) + ([Note('Hint: ' + q.hint)] if q.hint else []), lines)
            n += flow(c, tpl, solution_title + ('*' if q.by == 'ai' else ''), q.a, lines, footnote(q))
        return n

    def solve_sets(self, c):
        """Draws, after the legend (page 0 of this canvas): each topic's solve set, and the solution of every question
        asked on a slide. Returns {slide: [Insert]} in the order they follow the slide, and {question id: (first page, last page)}."""
        plan, idx, groups, spans = self.plan, 1, {}, {}
        for q in plan.questions:                          # solutions of the exercises the slides set, right after their slide
            page = plan.on_slide(q)
            if page is None:
                continue
            start = idx
            idx += self._question(c, self.template(page), q, f'Exercise on slide {page}', f'Solution to the exercise on slide {page}')
            spans[q.id] = (start, idx - 1)
            groups.setdefault(page, []).append(Insert(start, idx - start, f'Solution: slide {page}', plan.topics[q.topic].chapter))
        for key, t in plan.topics.items():
            tq = plan.solve_set(key)
            if not tq:
                continue
            tpl = self.template(t.anchor)
            start = idx
            idx += flow(c, tpl, f'Solve Set: {t.name}', self._summary(tq),
                        [f'Inserted solve set – exam papers first, newest first. Topic slides: {range_text(t.range) or t.anchor}.'],
                        '* AI = completed or solved by AI (not in any official answer).' if any(q.by != 'key' for q in tq) else None)
            groups.setdefault(t.anchor, []).append(Insert(start, 0, f'Solve: {t.name}', t.chapter, key))
            for q in tq:
                first = idx
                idx += self._question(c, tpl, q, f'Solve: {t.name}', f'Solution: {t.name}')
                spans[q.id] = (first, idx - 1)
            groups[t.anchor][-1].count = idx - start
        return groups, spans

    def annotations(self):
        """Notes on original slides (one overlay page per annotated slide, canvas notes) and IDEA slides for notes that do not fit
        (canvas ideas). Returns {slide: overlay page}, {slide: (first idea page, count)}."""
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
                size = note_size(looks.TEMPLATES[looks.from_map(self.smap, page, self.tmp)]['size'])     # follows the slide's own body text
                for a in by_page[page]:
                    pl, why = (None, 'an idea slide was asked for') if a.idea_only else place_note(doc, page, a.box, a.text, taken, size)
                    if pl:
                        draw_note(ov, pl)
                        taken += pl['obstacles']
                        drew = True
                        self.log.append(('info', page, 'note', f'note placed ({a.where})'))
                        continue
                    self.log.append(('info', page, 'idea', f'note not placed ({why}): IDEA slide inserted ({a.where})'))
                    with _declared_at(a.where):
                        n_idea += flow(ideas, self.template(page, a.look), f'Idea: {a.title or self.slide_title(page)}', a.idea or [Text(a.text, size=18)],
                                       [f'Inserted idea slide – explains slide {page}'])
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
    """A right triangle in the top-right corner of the square at (x, y) (top-left, PDF coordinates) with its label at 45°."""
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


# ---------------------------------------------------------------------------------------------------- 3. MERGE

def merge(plan, d, drawn):
    """The study copy as a PdfWriter, from the original slides (d.src) and what d drew. Returns (writer, {slide: output index},
    {solve page: output index}, [label of each output page])."""
    overlay, idea, tags_at, groups = drawn.overlay, drawn.idea, drawn.tags_at, drawn.groups
    solve = PdfReader(d.paths['solve'])
    ov_pages = PdfReader(d.paths['notes']).pages if overlay else []
    idea_pages = PdfReader(d.paths['ideas']).pages if idea else []
    tag_pages = PdfReader(d.paths['tags']).pages
    w, kinds, out_page, solve_at = PdfWriter(), [], {}, {}

    def add(page, kind, slide, tag):
        pg = w.add_page(page)
        pw, ph = (round(v, 1) for v in pages.size(pg))
        key = (tag, pw, ph) if (tag, pw, ph) in tags_at else min((k for k in tags_at if k[0] == tag), key=lambda k: abs(k[1] - pw) + abs(k[2] - ph))
        pg.merge_transformed_page(tag_pages[tags_at[key]], Transformation().translate(pw - key[1], ph - key[2]).transform(pages.onto(pg)))
        kinds.append((kind, slide))
        return len(w.pages) - 1

    for i, page in enumerate(d.src.pages, 1):
        out_page[i] = add(page, 'o', i, plan.tags[i])
        if i in overlay:
            w.pages[out_page[i]].merge_transformed_page(ov_pages[overlay[i]], pages.onto(page))
        if i == 1:
            solve_at[0] = len(w.pages)
            w.add_page(solve.pages[0])                   # the legend: no corner tag
            kinds.append(('S', 1))
        if i in idea:
            first, count = idea[i]
            for k in range(first, first + count):
                add(idea_pages[k], 'I', i, 'IDEA')
        for g in groups.get(i, []):
            for k in range(g.start, g.start + g.count):
                solve_at[k] = add(solve.pages[k], 'S', i, 'SOLVE')
    names = _labels(w, kinds)
    _bookmarks(plan, d.src, w, out_page, groups, solve_at)
    w.page_mode = '/UseOutlines'
    return w, out_page, solve_at, names


def _labels(w, kinds):
    """Set the page labels from [(kind 'o' | 'S' | 'I', slide)] and return each page's label."""
    names, count = [], {}
    for kind, slide in kinds:
        if kind == 'o':
            count = {'S': 0, 'I': 0}
            names.append(str(slide))
        else:
            count[kind] += 1
            names.append(f'{slide}-{kind}{count[kind]}')
    i = 0
    while i < len(kinds):
        j, (kind, slide) = i, kinds[i]
        if kind == 'o':
            while j + 1 < len(kinds) and kinds[j + 1][0] == 'o' and kinds[j + 1][1] == kinds[j][1] + 1:
                j += 1
            w.set_page_label(i, j, style='/D', start=slide)
        else:
            while j + 1 < len(kinds) and kinds[j + 1] == kinds[i]:
                j += 1
            w.set_page_label(i, j, style='/D', prefix=f'{slide}-{kind}', start=int(names[i].rsplit(kind, 1)[1]))
        i = j + 1
    return names


def all_bookmarks(reader):
    """[(title, page)] of every bookmark at any depth, in order; broken destinations are left out."""
    out = []

    def walk(items):
        for b in items:
            if isinstance(b, list):
                walk(b)
            else:
                try:
                    out.append((one_line(b.title), reader.get_destination_page_number(b) + 1))
                except Exception:
                    pass

    walk(reader.outline)
    return out


def _bookmarks(plan, src, w, out_page, groups, solve_at):
    """Write the bookmarks: chapters, every original bookmark under its chapter, the legend, and one red entry per solve set."""
    top = {title: w.add_outline_item(title=title, page_number=out_page[p]) for title, p in plan.chapters}

    def parent(p):
        return top.get(chapter_of(p, plan.chapters))

    chapters = set(plan.chapters)
    for title, p in all_bookmarks(src):
        if (title, p) not in chapters and p in out_page:
            w.add_outline_item(title=title, page_number=out_page[p], parent=parent(p))
    w.add_outline_item(title='How to use this copy (legend)', page_number=out_page[1] + 1, parent=parent(1), color=(0.1, 0.4, 0.1))
    for slide, inserts in sorted(groups.items()):
        for g in inserts:
            if g.bookmark:
                w.add_outline_item(title=g.bookmark, page_number=solve_at[g.start], parent=top.get(g.chapter) or parent(slide), color=(0.7, 0, 0))


# ---------------------------------------------------------------------------------------------------- 4. VERIFY

def _word_counts(text):
    """How often each word occurs in a text."""
    return Counter(re.findall(r'\w+', text or ''))


def verify(plan, smap, src, out_path, out_page, expected, log):
    """Check the merged study copy before it is published. Returns a base.Report: an error stops the build, a warning is for the
    person to fix or be told about.
      src       the original slides (PdfReader)         out_path  the merged PDF
      out_page  {slide: index of its page in the copy}  expected  how many pages the copy must have
      log       (level, page, code, message) findings collected while drawing"""
    rep = Report('build')
    _verify_copy(rep, src, plan.slides, out_path, out_page, expected)
    _verify_text(rep)
    _verify_sources(rep, plan)
    if smap.unread():
        rep.add('warn', None, 'unread-slides', f'{len(smap.unread())} slides have no text and no reading (first: {smap.unread()[:8]}): run scan.py slides until CLEAN')
    for msg in undrawn_figures(plan):
        rep.add('warn', None, 'figure', msg)
    for finding in log:
        rep.add(*finding)
    return rep


def _verify_copy(rep, src, slides_path, out_path, out_page, expected):
    """R1: every original slide is in the copy with its number as label and all its text, and every bookmark opens its slide. The
    texts are compared as pdfium reads them; a slide that seems to have lost words is read again with pypdf before it is reported."""
    out, before, after = PdfReader(out_path), pages.texts(slides_path), pages.texts(out_path)
    if len(out.pages) != expected:
        rep.add('error', None, 'page-count', f'the PDF has {len(out.pages)} pages, {expected} were expected')
    labels = out.page_labels
    for i, j in out_page.items():
        if labels[j] != str(i):
            rep.add('error', i, 'label', f'slide {i} is labelled {labels[j]!r}')
        lost = _word_counts(before[i - 1]) - _word_counts(after[j])
        if lost:
            lost = _word_counts(src.pages[i - 1].extract_text()) - _word_counts(out.pages[j].extract_text())
        if lost:
            rep.add('error', i, 'changed', f'text of the original slide is missing in the study copy: {sorted(lost)[:8]}')
    landed = set(all_bookmarks(out))
    for title, p in all_bookmarks(src):
        if p in out_page and (title, out_page[p] + 1) not in landed:
            rep.add('error', p, 'bookmark', f'bookmark {title!r} does not open slide {p}')


def _verify_text(rep):
    """Characters that typeset could not draw, or could draw only letter by letter, and content too small to read."""
    for msg in shrunk_content():
        rep.add('warn', None, 'shrunk', msg)
    if ts.MISSING:
        rep.add('warn', None, 'glyphs', f"no font on this machine can draw {''.join(sorted(ts.MISSING))!r}: they show as empty boxes; write them in LaTeX ($...$), use other characters, or install a font that has them")
    if ts.UNSHAPED:
        rep.add('warn', None, 'shaping', f"{''.join(sorted(ts.UNSHAPED))!r} belong to a script that needs text shaping (Arabic, Hebrew, Indic, Thai ...): they are drawn as separate letters, left to right; tell the user, or write those words in transliteration")


def _verify_sources(rep, plan):
    """Each source's marks add up to the total it states, and its files have a complete, current typed version (scan.py docs)."""
    for s in plan.sources.values():
        marks = stated(plan.places_of(s.id))
        if s.total is not None and abs(marks - s.total) > 0.01:
            rep.add('warn', None, 'marks-total', f'{s.id}: the stated marks of its places add up to {marks:g}, the document states {s.total:g}: a question or a mark is missing (or the paper offers a choice)')
    for s in plan.sources.values():
        if s.kind == 'slides':                            # the deck is read through the slide map, not typed
            continue
        for f in sorted(filter(None, {s.file, s.key})):
            typed = typed_path(plan.work, f)
            if not os.path.exists(typed):
                rep.add('warn', None, 'not-typed', f'{plan.shown(f)} has no typed version: run scan.py docs {plan.shown(plan.work)} ... with it')
                continue
            d = load_json(typed, 'typed version')
            if d.get('hash') != file_hash(plan.file(f)):
                rep.add('warn', None, 'typed-stale', f'{plan.shown(f)} changed after it was typed: run scan.py docs again')
            elif not d.get('complete'):
                rep.add('warn', None, 'typed-incomplete', f'{plan.shown(f)} has pages that are not typed yet: finish scan.py docs')


def shrunk_content():
    """What was scaled down until it is hard to read, one message for each slide title (slide.SHRUNK)."""
    smallest = {}
    for title, k in SHRUNK:
        smallest[title] = min(k, smallest.get(title, 1))
    return [f'{title!r}: something is taller than a slide and cannot be cut, so it is drawn at {k:.0%} of its size: divide it into smaller elements' for title, k in smallest.items()]


def _draws(elements):
    """True if the elements redraw a figure: a Diagram or a Table (inside Columns too)."""
    return any(isinstance(e, (Diagram, Table)) for e in walk(elements))


def undrawn_figures(plan):
    """Pages of a source or answer file whose typed version holds a [FIGURE: ...] while no question asked or answered on that page
    redraws anything: a figure the questions need was probably left out (R6)."""
    typed, out = {}, []

    def text(f, page):
        if f not in typed:
            path = typed_path(plan.work, f)
            typed[f] = {p['page']: p.get('text') or '' for p in load_json(path, 'typed version')['pages']} if os.path.exists(path) else {}
        return typed[f].get(page, '')

    pages = {}                       # (file, page) -> [questions asked or answered there]; a key often repeats the question's figure
    for q in plan.questions:
        for p in q.places:
            pages.setdefault((plan.sources[p.source].file, p.page), []).append(q)
        if q.answer:
            for k in q.answer.pages:
                pages.setdefault((plan.sources[q.answer.source].answers, k), []).append(q)
    for (f, page), uses in sorted(pages.items()):
        if '[FIGURE' in text(f, page).upper() and not any(_draws(q.q + q.a) for q in uses):
            ids = ', '.join(sorted({q.id for q in uses}))
            out.append(f'{os.path.basename(f)} p.{page} has a figure ([FIGURE: ...] in its typed version), but none of its questions ({ids}) '
                       'redraws one: draw it with Diagram or Table in the question or answer it belongs to (R6)')
    return out


# ---------------------------------------------------------------------------------------------------- 5. PUBLISH and the command

def _input_files(plan):
    """{role: path} of every file a build reads; a readings file that does not exist is listed too."""
    files = {'config': plan.path, 'slides': plan.slides}
    for s in plan.sources.values():
        files[f'source {s.id}'] = plan.file(s.file)
        if s.key:
            files[f'answers {s.id}'] = plan.file(s.key)
    typed = os.path.join(plan.work, 'typed')
    readings = [os.path.join(plan.work, 'slide_reads.json')]
    if os.path.isdir(typed):
        readings += [os.path.join(typed, f) for f in sorted(os.listdir(typed)) if f.endswith('_reads.json')]
    for path in readings:
        files[shown_path(path, plan.work)] = path
    return files


def _inputs(plan):
    """{role: dict(path, sha256_16)} of every file the build read: config.py, the slides, sources, answers and readings. Paths are
    relative to config.py's folder (a file elsewhere by its name only), so build.json says nothing about the computer it was made on."""
    files = _input_files(plan)
    return {k: dict(path=plan.shown(v), sha256_16=file_hash(v)) for k, v in files.items() if os.path.exists(v)}


def rehearse(plan, smap):
    """Draw every inserted page into a throwaway folder: what --check runs, so content that cannot be drawn (an equation
    outside the LaTeX subset, broken markup) is reported before a build."""
    with tempfile.TemporaryDirectory(prefix='exam-prep-check-') as tmp:
        Drawing(plan, smap, PdfReader(plan.slides), tmp).draw()


def _check_targets(plan, out_dir):
    """The products must not replace an input (OUT_DIR next to the inputs with an input's name)."""
    inputs = {os.path.normcase(os.path.abspath(path)): role for role, path in _input_files(plan).items() if os.path.exists(path)}
    for name in (plan.output_pdf, plan.output_index, 'build.json'):
        target = os.path.normcase(os.path.abspath(os.path.join(out_dir, name)))
        if target in inputs:
            raise UserError(f'{os.path.join(out_dir, name)} is an input ({inputs[target]}): publishing would overwrite it; choose another OUT_DIR or output name')


def _layout(plan, drawn, out_page, solve_at, names):
    """Where everything is in the study copy, for the index workbook (index.IndexWorkbook explains the fields)."""
    return dict(
        question={qid: dict(first=solve_at[a] + 1, last=solve_at[b] + 1, label_first=names[solve_at[a]], label_last=names[solve_at[b]]) for qid, (a, b) in drawn.spans.items()},
        chapter_page={title: out_page[p] + 1 for title, p in plan.chapters},
        solve_set={g.topic: dict(label=names[solve_at[g.start]], page=solve_at[g.start] + 1) for inserts in drawn.groups.values() for g in inserts if g.topic})


def _publish(plan, out_dir, pdf, layout, counts, rep):
    """Write the products into a staging folder and move them into out_dir together, build.json last. Returns the sheet names."""
    with Staging(out_dir, manifest='build.json') as st:
        shutil.copyfile(pdf, st.path(plan.output_pdf))
        sheets = index.write(plan, layout, st.path(plan.output_index))
        products = {n: file_hash(st.path(n)) for n in (plan.output_pdf, plan.output_index)}
        save_json(st.path('build.json'), dict(built=time.strftime('%Y-%m-%d %H:%M:%S'), inputs=_inputs(plan), products=products, counts=counts, report=rep.as_dict()))
    return sheets


def build(plan, smap, out_dir):
    """Draw, merge, verify and publish the study kit of a resolved plan into out_dir (created if needed), and print the outcome.
    Raises a UserError, with out_dir unchanged, when a product would replace an input or the study copy fails verification."""
    _check_targets(plan, out_dir)
    with tempfile.TemporaryDirectory(prefix='exam-prep-') as tmp:
        d = Drawing(plan, smap, PdfReader(plan.slides), tmp)
        drawn = d.draw()
        w, out_page, solve_at, names = merge(plan, d, drawn)
        pdf = os.path.join(tmp, 'out.pdf')
        with open(pdf, 'wb') as fh:
            w.write(fh)
        n_solve, n_idea = len(PdfReader(d.paths['solve']).pages) - 1, sum(n for _, n in drawn.idea.values())     # the legend is not a solve page
        rep = verify(plan, smap, d.src, pdf, out_page, smap.n + 1 + n_solve + n_idea, d.log)
        rep.show()
        if rep.of('error'):
            raise UserError('the study copy failed verification (errors above); nothing was published and OUT_DIR is unchanged')
        counts = dict(slides=smap.n, solve_pages=n_solve, idea_slides=n_idea, total_pages=len(w.pages), notes_placed=sum(1 for e in d.log if e[2] == 'note'),
                      **plan.tag_counts())
        sheets = _publish(plan, out_dir, pdf, _layout(plan, drawn, out_page, solve_at, names), counts, rep)
    print(f"tags: {counts['KEY']} KEY, {counts['SKIM']} SKIM, {counts['SKIP']} SKIP | solve pages {n_solve} | idea slides {n_idea} | {counts['total_pages']} pages")
    print(f'published -> {os.path.join(out_dir, plan.output_pdf)}, {os.path.join(out_dir, plan.output_index)} {sheets}, build.json')
    status([f'{f.code}: {f.message}' for f in rep.of('warn')], 'the study copy and the index are built and verified')


def main():
    """Parse the command line; validate and rehearse (--check), or build."""
    ap = argparse.ArgumentParser(description='Build the study kit from config.py (see the top of build.py).')
    ap.add_argument('config')
    ap.add_argument('out', nargs='?', help='output folder')
    ap.add_argument('--check', action='store_true', help='validate config.py against the slides, rehearse the drawing, print the plan; write nothing')
    a = ap.parse_args()
    if not a.check and not a.out:
        ap.error('give OUT_DIR, or --check')
    plan = planning.load(a.config)
    smap = SlideMap.open(plan.slides, plan.work)
    plan.resolve(smap)
    if a.check:
        rehearse(plan, smap)
        print(plan.summary())
        todo = [f'{len(smap.unread())} slides are not read yet: run scan.py slides until CLEAN'] if smap.unread() else []
        todo += undrawn_figures(plan) + shrunk_content()
        status(todo, 'config.py is valid and fits the slides')
        return
    build(plan, smap, a.out)


if __name__ == '__main__':
    cli(main)
