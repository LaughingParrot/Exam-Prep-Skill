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

import pdfplumber
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

import index
import plan as planning
import render
import typeset as ts
from base import Report, Staging, UserError, chapter_of, cli, file_hash, load_json, pages_text, range_text, save_json, status
from notes import draw as draw_note, place as place_note
from plan import TAGS
from render import Note, Table, Text, flow
from scan import SlideMap, doc_id

TAG_SIZE, TAG_FONT = 46, 7.5         # corner triangle side and label size, points
MAX_PLACES = 3                       # places listed in a footer; more are counted and left to the index


@contextlib.contextmanager
def _declared_at(where):
    """A UserError raised while drawing names the config.py line that declared the content."""
    try:
        yield
    except UserError as e:
        raise UserError(f'{where}: {e}') from None


# ---------------------------------------------------------------------------------------------------- footers

def place_line(plan, p):
    """'Q3 [5 m] – Final Exam, May 2025 – final_2025.pdf p.2': label (a bare number gets Q), marks and title/date only as the source states them."""
    s = plan.sources[p.source]
    return ' – '.join(filter(None, [p.shown + (f' [{p.marks:g} m]' if p.marks is not None else ''), s.heading, f'{os.path.basename(s.file)} p.{p.page}']))


def footer(plan, q):
    """Source lines of a question's slides: every place it was asked (newest source first), then where its answer is."""
    lines = [place_line(plan, p) for p in q.places]
    if len(lines) > MAX_PLACES:
        lines = lines[:MAX_PLACES - 1] + [f'… and {len(lines) - MAX_PLACES + 1} more places: see the question index']
    lines = [('Asked in: ' if len(q.places) > 1 else 'Question: ') + lines[0]] + ['                ' + l for l in lines[1:]]
    if q.by == 'ai':
        return lines + ['Answer: solved by AI*']
    s = plan.sources[q.answer.source]
    return lines + [f'Answer: {os.path.basename(s.answers)} {pages_text(q.answer.pages)}' + (' + AI-completed steps*' if q.by == 'key+ai' else '')]


def footnote(q):
    return {'ai': '* Solved by AI: no source answers it. The method is the one these slides teach.',
            'key+ai': '* Lines marked * were completed by AI; everything else is the official answer.'}.get(q.by)


# ---------------------------------------------------------------------------------------------------- 2. DRAW

class Drawing:
    """Every inserted page and overlay, drawn into the run's private temporary folder."""

    def __init__(self, plan, smap, src, tmp):
        self.plan, self.smap, self.src, self.tmp = plan, smap, src, tmp
        self.log = []                                    # (level, page, code, message) for the verification report

    def size(self, page):
        box = self.src.pages[page - 1].mediabox
        return float(box.width), float(box.height)

    def template(self, page, name=None):
        """The look of slides inserted after `page`: `name`, look(page, ...), or measured from the slide map."""
        name = name or self.plan.looks.get(page, (None,))[0]
        return render.sized(name, self.size(page)) if name else render.from_map(self.smap, page, self.tmp)

    def legend(self, c):
        """The legend follows slide 1, but slide 1 is usually a cover (white title on a band, content far down): it takes the look of
        the first slide a solve set follows, a regular content slide."""
        anchors = [t.anchor for k, t in self.plan.topics.items() if self.plan.questions_of(k)]
        s = render.Slide(c, self.template(min(anchors, default=1)), 'How to use this copy', ['Inserted page – the original slides are unchanged; corner tags were added on top.'])
        s.frame()
        y, x = s.y - 6, s.x0 + 20
        for tag, (colour, meaning) in TAGS.items():
            _triangle(c, x, y, 38, colour, tag, 26, 12)
            used = Text(f'<b>{tag}</b> – {meaning}', size=14).draw(s, x + 56, y - 8, s.x1 - x - 56)
            y -= max(44, used + 14)                  # a meaning that wraps (a narrow page) pushes the next row down
        w = s.x1 - x
        text = ('Inserted slides copy the look of the slides around them. Each question is written once and followed by its solution; the small footer '
                'lists every place it was asked (newest source first) and where its answer is. Answers marked * were completed or solved by AI.')
        if self.plan.notes:
            text += ' Orange ▸ notes with an arrow explain a step a slide leaves out; an IDEA slide follows when a longer explanation is needed.'
        Text(text, size=14).draw(s, x, y - 4, w)
        c.showPage()

    def solve_sets(self, c):
        """Returns {anchor: [(topic, first page, count)]} and {question id: (first page, last page)}, pages counted in this canvas
        (page 0 is the legend)."""
        plan, idx, groups, spans = self.plan, 1, {}, {}
        all_marks = sum(p.used for q in plan.questions for p in q.places) or 1
        for key, t in plan.topics.items():
            tq = plan.questions_of(key)
            if not tq:
                continue
            tpl, start = self.template(t.anchor), idx
            places = [p for q in tq for p in q.places]
            marks, est = sum(p.used for p in places), any(p.estimate is not None for p in places)
            used = sorted({p.source for p in places}, key=lambda s: plan.sources[s].rank)
            rows = [['Asked in', 'Times', 'Marks', 'Answer']] + [
                [f'{plan.sources[q.places[0].source].name} {q.places[0].shown}', len(q.places),
                 ('≈' if any(p.estimate is not None for p in q.places) else '') + f'{q.total:g}', {'key': 'Key', 'key+ai': 'Key + AI*', 'ai': 'AI*'}[q.by]] for q in tq]
            summary = [Text(f'Asked at <b>{len(places)}</b> place(s) in <b>{len(used)}/{len(plan.sources)}</b> sources · <b>{"≈" if est else ""}{marks:g}</b> marks '
                            f'({100 * marks / all_marks:.1f}% of all marks)' + (' · ≈ = estimated from question size' if est else '') + f' · newest: <b>{plan.sources[used[0]].name}</b>', size=18),
                       Table(rows, size=13)]
            idx += flow(c, tpl, f'Solve Set: {t.name}', summary, [f'Inserted solve set – newest source first. Topic slides: {range_text(t.range) or t.anchor}.'],
                        '* AI = completed or solved by AI (not in any official answer).' if any(q.by != 'key' for q in tq) else None)
            for q in tq:
                first, lines = idx, footer(plan, q)
                with _declared_at(q.where):
                    idx += flow(c, tpl, f'Solve: {t.name}', q.q + ([Note('Hint: ' + q.hint)] if q.hint else []), lines)
                    idx += flow(c, tpl, f"Solution: {t.name}{'*' if q.by == 'ai' else ''}", q.a, lines, footnote(q))
                spans[q.id] = (first, idx - 1)
            groups.setdefault(t.anchor, []).append((key, start, idx - start))
        return groups, spans

    def annotations(self, ov_path, idea_path):
        """Notes on original slides (one overlay page per annotated slide) and IDEA slides for notes that do not fit.
        Returns {slide: overlay page}, {slide: (first idea page, count)}."""
        by_page = {}
        for a in self.plan.notes:
            by_page.setdefault(a.page, []).append(a)
        if not by_page:
            return {}, {}
        ov, ideas = canvas.Canvas(ov_path), canvas.Canvas(idea_path)
        overlay, idea, n_ov, n_idea = {}, {}, 0, 0
        with pdfplumber.open(self.plan.slides) as doc:
            for page in sorted(by_page):
                ov.setPageSize(self.size(page))
                taken, drew, start = [], False, n_idea
                for a in by_page[page]:
                    pl, why = (None, 'an idea slide was asked for') if a.idea_only else place_note(doc, page, a.box, a.text, taken)
                    if pl:
                        draw_note(ov, pl)
                        taken += pl['obstacles']
                        drew = True
                        self.log.append(('info', page, 'note', f'note placed ({a.where})'))
                        continue
                    self.log.append(('info', page, 'idea', f'note not placed ({why}): IDEA slide inserted ({a.where})'))
                    with _declared_at(a.where):
                        n_idea += flow(ideas, self.template(page, a.look), f"Idea: {a.title or ' '.join(a.text.split()[:6])}", a.idea or [Text(a.text, size=18)],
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

    def corner_tags(self, path):
        """One overlay page per (tag, page size). Returns {(tag, w, h): page index}."""
        sizes = sorted({tuple(round(v, 1) for v in self.size(p)) for p in range(1, len(self.src.pages) + 1)})
        c, at = canvas.Canvas(path), {}
        for w, h in sizes:
            for tag, (colour, _) in TAGS.items():
                c.setPageSize((w, h))
                _triangle(c, w - TAG_SIZE, h, TAG_SIZE, colour, tag, TAG_SIZE - 15, 15)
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

def merge(plan, d, solve_path, overlay, ov_path, idea, idea_path, tags_at, tags_path, groups):
    """The study copy as a PdfWriter. Returns (writer, {slide: output index}, {solve page: output index}, [label of each output page])."""
    solve = PdfReader(solve_path)
    ov_pages = PdfReader(ov_path).pages if overlay else []
    idea_pages = PdfReader(idea_path).pages if idea else []
    tag_pages = PdfReader(tags_path).pages
    w, kinds, out_page, solve_at = PdfWriter(), [], {}, {}

    def add(page, kind, slide, tag):
        pg = w.add_page(page)
        box = pg.mediabox
        pw, ph = round(float(box.width), 1), round(float(box.height), 1)
        key = (tag, pw, ph) if (tag, pw, ph) in tags_at else min((k for k in tags_at if k[0] == tag), key=lambda k: abs(k[1] - pw) + abs(k[2] - ph))
        pg.merge_transformed_page(tag_pages[tags_at[key]], Transformation().translate(pw - key[1], ph - key[2]))
        kinds.append((kind, slide))
        return len(w.pages) - 1

    for i, page in enumerate(d.src.pages, 1):
        out_page[i] = add(page, 'o', i, plan.tags[i])
        if i in overlay:
            w.pages[out_page[i]].merge_page(ov_pages[overlay[i]])
        if i == 1:
            solve_at[0] = len(w.pages)
            w.add_page(solve.pages[0])                   # the legend: no corner tag
            kinds.append(('S', 1))
        if i in idea:
            first, count = idea[i]
            for k in range(first, first + count):
                add(idea_pages[k], 'I', i, 'IDEA')
        for _, start, count in groups.get(i, []):
            for k in range(start, start + count):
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
                    out.append((b.title, reader.get_destination_page_number(b) + 1))
                except Exception:
                    pass
    walk(reader.outline)
    return out


def _bookmarks(plan, src, w, out_page, groups, solve_at):
    top = {title: w.add_outline_item(title=title, page_number=out_page[p]) for title, p in plan.chapters}
    parent = lambda p: top.get(chapter_of(p, plan.chapters))
    chapters = set(plan.chapters)
    for title, p in all_bookmarks(src):
        if (title, p) not in chapters and p in out_page:
            w.add_outline_item(title=title, page_number=out_page[p], parent=parent(p))
    w.add_outline_item(title='How to use this copy (legend)', page_number=out_page[1] + 1, parent=parent(1), color=(0.1, 0.4, 0.1))
    for anchor, sets in sorted(groups.items()):
        for key, start, _ in sets:
            t = plan.topics[key]
            w.add_outline_item(title=f'Solve: {t.name}', page_number=solve_at[start], parent=top.get(t.chapter) or parent(anchor), color=(0.7, 0, 0))


# ---------------------------------------------------------------------------------------------------- 4. VERIFY

def _words(text):
    return Counter(re.findall(r'\w+', text or ''))


def verify(plan, smap, src, out_path, out_page, expected, log):
    rep = Report('build')
    out = PdfReader(out_path)
    if len(out.pages) != expected:
        rep.add('error', None, 'page-count', f'the PDF has {len(out.pages)} pages, {expected} were expected')
    labels = out.page_labels
    for i, j in out_page.items():
        if labels[j] != str(i):
            rep.add('error', i, 'label', f'slide {i} is labelled {labels[j]!r}')
        lost = _words(src.pages[i - 1].extract_text()) - _words(out.pages[j].extract_text())
        if lost:
            rep.add('error', i, 'changed', f'text of the original slide is missing in the study copy: {sorted(lost)[:8]}')
    landed = set(all_bookmarks(out))
    for title, p in all_bookmarks(src):
        if p in out_page and (title, out_page[p] + 1) not in landed:
            rep.add('error', p, 'bookmark', f'bookmark {title!r} does not open slide {p}')
    if ts.MISSING:
        rep.add('warn', None, 'glyphs', f"no font on this machine can draw {''.join(sorted(ts.MISSING))!r}: they show as empty boxes; write them in LaTeX ($...$), use other characters, or install a font that has them")
    if ts.UNSHAPED:
        rep.add('warn', None, 'shaping', f"{''.join(sorted(ts.UNSHAPED))!r} belong to a script that needs text shaping (Arabic, Hebrew, Indic, Thai ...): they are drawn as separate letters, left to right; tell the user, or write those words in transliteration")
    for s in plan.sources.values():
        if s.total is not None:
            stated = sum(p.marks for q in plan.questions for p in q.places if p.source == s.id and p.marks is not None)
            if abs(stated - s.total) > 0.01:
                rep.add('warn', None, 'marks-total', f'{s.id}: the stated marks of its places add up to {stated:g}, the document states {s.total:g}: a question or a mark is missing (or the paper offers a choice)')
    if smap.unread():
        rep.add('warn', None, 'unread-slides', f'{len(smap.unread())} slides have no text and no reading (first: {smap.unread()[:8]}): run scan.py slides until CLEAN')
    for s in plan.sources.values():
        for f in filter(None, {s.file, s.key}):
            typed = os.path.join(plan.work, 'typed', doc_id(f) + '.json')
            if not os.path.exists(typed):
                rep.add('warn', None, 'not-typed', f'{f} has no typed version: run scan.py docs {plan.work} ... with it')
                continue
            d = load_json(typed, 'typed version')
            if d.get('hash') != file_hash(plan.file(f)):
                rep.add('warn', None, 'typed-stale', f'{f} changed after it was typed: run scan.py docs again')
            elif not d.get('complete'):
                rep.add('warn', None, 'typed-incomplete', f'{f} has pages that are not typed yet: finish scan.py docs')
    for level, page, code, msg in log:
        rep.add(level, page, code, msg)
    return rep


# ---------------------------------------------------------------------------------------------------- 5. PUBLISH and the command

def _inputs(plan):
    """Hashes of everything the build read."""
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
        files[os.path.relpath(path, plan.work)] = path
    return {k: dict(path=os.path.abspath(v), sha256_16=file_hash(v)) for k, v in files.items() if os.path.exists(v)}


def rehearse(plan, smap):
    """Draw every inserted page into a throwaway folder: what --check runs, so content that cannot be drawn (an equation
    outside the LaTeX subset, broken markup) is reported before a build."""
    with tempfile.TemporaryDirectory(prefix='exam-prep-check-') as tmp:
        d = Drawing(plan, smap, PdfReader(plan.slides), tmp)
        c = canvas.Canvas(os.path.join(tmp, 'solve.pdf'))
        d.legend(c)
        d.solve_sets(c)
        c.save()
        d.annotations(os.path.join(tmp, 'notes.pdf'), os.path.join(tmp, 'ideas.pdf'))


def _check_targets(plan, out_dir):
    """The products must not replace an input (OUT_DIR next to the inputs with an input's name)."""
    inputs = {os.path.normcase(os.path.abspath(v['path'])): k for k, v in _inputs(plan).items()}
    for name in (plan.output_pdf, plan.output_index, 'build.json'):
        target = os.path.normcase(os.path.abspath(os.path.join(out_dir, name)))
        if target in inputs:
            raise UserError(f'{os.path.join(out_dir, name)} is an input ({inputs[target]}): publishing would overwrite it; choose another OUT_DIR or output name')


def build(plan, smap, out_dir):
    _check_targets(plan, out_dir)
    with tempfile.TemporaryDirectory(prefix='exam-prep-') as tmp:
        paths = {k: os.path.join(tmp, f'{k}.pdf') for k in ('solve', 'notes', 'ideas', 'tags', 'out')}
        src = PdfReader(plan.slides)
        d = Drawing(plan, smap, src, tmp)
        c = canvas.Canvas(paths['solve'])
        d.legend(c)
        groups, spans = d.solve_sets(c)
        c.save()
        overlay, idea = d.annotations(paths['notes'], paths['ideas'])
        tags_at = d.corner_tags(paths['tags'])
        w, out_page, solve_at, names = merge(plan, d, paths['solve'], overlay, paths['notes'], idea, paths['ideas'], tags_at, paths['tags'], groups)
        with open(paths['out'], 'wb') as fh:
            w.write(fh)
        n_solve, n_idea = len(PdfReader(paths['solve']).pages) - 1, sum(n for _, n in idea.values())
        rep = verify(plan, smap, src, paths['out'], out_page, smap.n + 1 + n_solve + n_idea, d.log)
        rep.show()
        if rep.of('error'):
            raise UserError('the study copy failed verification (errors above); nothing was published and OUT_DIR is unchanged')
        layout = dict(question={qid: dict(first=solve_at[f] + 1, last=solve_at[l] + 1, label_first=names[solve_at[f]], label_last=names[solve_at[l]]) for qid, (f, l) in spans.items()},
                      chapter_page={t: out_page[p] + 1 for t, p in plan.chapters},
                      solve_set={key: dict(label=names[solve_at[start]], page=solve_at[start] + 1) for sets in groups.values() for key, start, _ in sets})
        counts = dict(slides=smap.n, solve_pages=n_solve, idea_slides=n_idea, total_pages=len(w.pages), notes_placed=sum(1 for e in d.log if e[2] == 'note'),
                      **{t: list(plan.tags.values()).count(t) for t in planning.SLIDE_TAGS})
        with Staging(out_dir, manifest='build.json') as st:
            shutil.copyfile(paths['out'], st.path(plan.output_pdf))
            sheets = index.write(plan, layout, st.path(plan.output_index))
            products = {n: file_hash(st.path(n)) for n in (plan.output_pdf, plan.output_index)}
            save_json(st.path('build.json'), dict(built=time.strftime('%Y-%m-%d %H:%M:%S'), inputs=_inputs(plan), products=products, counts=counts, report=rep.as_dict()))
    print(f"tags: {counts['KEY']} KEY, {counts['SKIM']} SKIM, {counts['SKIP']} SKIP | solve pages {n_solve} | idea slides {n_idea} | {counts['total_pages']} pages")
    print(f'published -> {os.path.join(out_dir, plan.output_pdf)}, {os.path.join(out_dir, plan.output_index)} {sheets}, build.json')
    todo = [f'{f.code}: {f.message}' for f in rep.of('warn')]
    status(todo, 'the study copy and the index are built and verified')


def main():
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
        status(todo, 'config.py is valid and fits the slides')
        return
    build(plan, smap, a.out)


if __name__ == '__main__':
    cli(main)
