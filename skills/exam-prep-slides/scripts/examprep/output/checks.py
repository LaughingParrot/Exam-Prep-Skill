"""VERIFY: the checks of the merged PDF and of the plan's content.

verify() returns a core.report.Report; an error in it stops publishing. The codes are listed in references/readings.md.
"""

import os
import re
from collections import Counter

from pypdf import PdfReader

from examprep.core.files import file_hash, load_json
from examprep.core.report import Report
from examprep.drawing import typeset as ts
from examprep.drawing.diagram import Diagram
from examprep.drawing.elements import walk
from examprep.drawing.slide import SHRUNK
from examprep.drawing.tables import Table
from examprep.output.merge import all_bookmarks
from examprep.planning.records import stated
from examprep.reading import pages
from examprep.reading.typeddoc import typed_path


def _word_counts(text):
    """How often each word occurs in a text."""
    return Counter(re.findall(r'\w+', text or ''))


def verify(plan, smap, src, out_path, out_page, expected, log):
    """Check the merged study copy before it is published. Returns a core.report.Report: an error stops the build, a
    warning is for the person to fix or be told about.
      src       the original slides (PdfReader)         out_path  the merged PDF
      out_page  {slide: index of its page in the copy}  expected  how many pages the copy must have
      log       (level, page, code, message) findings collected while drawing"""
    rep = Report('build')
    _verify_copy(rep, src, plan.slides, out_path, out_page, expected)
    _verify_text(rep)
    _verify_sources(rep, plan)
    if smap.unread():
        rep.add(
            'warn',
            None,
            'unread-slides',
            (
                f'{len(smap.unread())} slides have no text and no reading (first: {smap.unread()[:8]}): run scan.py '
                'slides until CLEAN'
            ),
        )
    for msg in undrawn_figures(plan):
        rep.add('warn', None, 'figure', msg)
    for finding in log:
        rep.add(*finding)
    return rep


def _verify_copy(rep, src, slides_path, out_path, out_page, expected):
    """R1: every original slide is in the copy with its number as label and all its text, and every bookmark opens its
    slide. The texts are compared as pdfium reads them; a slide that seems to have lost words is read again with pypdf
    before it is reported."""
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
            rep.add(
                'error', i, 'changed', f'text of the original slide is missing in the study copy: {sorted(lost)[:8]}'
            )
    landed = set(all_bookmarks(out))
    for title, p in all_bookmarks(src):
        if p in out_page and (title, out_page[p] + 1) not in landed:
            rep.add('error', p, 'bookmark', f'bookmark {title!r} does not open slide {p}')


def _verify_text(rep):
    """Characters that typeset could not draw, or could draw only letter by letter, and content too small to read."""
    for msg in shrunk_content():
        rep.add('warn', None, 'shrunk', msg)
    if ts.MISSING:
        rep.add(
            'warn',
            None,
            'glyphs',
            (
                f"no font on this machine can draw {''.join(sorted(ts.MISSING))!r}: they show as empty boxes; write "
                "them in LaTeX ($...$), use other characters, or install a font that has them"
            ),
        )
    if ts.UNSHAPED:
        rep.add(
            'warn',
            None,
            'shaping',
            (
                f"{''.join(sorted(ts.UNSHAPED))!r} belong to a script that needs text shaping (Arabic, Hebrew, Indic, "
                "Thai ...): they are drawn as separate letters, left to right; tell the user, or write those words in "
                "transliteration"
            ),
        )


def _verify_sources(rep, plan):
    """Each source's marks add up to the total it states, and its files have a complete, current typed version (scan.py
    docs)."""
    for s in plan.sources.values():
        marks = stated(plan.places_of(s.id))
        if s.total is not None and abs(marks - s.total) > 0.01:
            rep.add(
                'warn',
                None,
                'marks-total',
                (
                    f'{s.id}: the stated marks of its places add up to {marks:g}, the document states {s.total:g}: a '
                    'question or a mark is missing (or the paper offers a choice)'
                ),
            )
    for s in plan.sources.values():
        if s.kind == 'slides':  # the deck is read through the slide map, not typed
            continue
        for f in sorted(filter(None, {s.file, s.key})):
            typed = typed_path(plan.work, f)
            if not os.path.exists(typed):
                rep.add(
                    'warn',
                    None,
                    'not-typed',
                    f'{plan.shown(f)} has no typed version: run scan.py docs {plan.shown(plan.work)} ... with it',
                )
                continue
            d = load_json(typed, 'typed version')
            if d.get('hash') != file_hash(plan.file(f)):
                rep.add(
                    'warn', None, 'typed-stale', f'{plan.shown(f)} changed after it was typed: run scan.py docs again'
                )
            elif not d.get('complete'):
                rep.add(
                    'warn',
                    None,
                    'typed-incomplete',
                    f'{plan.shown(f)} has pages that are not typed yet: finish scan.py docs',
                )


def shrunk_content():
    """What was scaled down until it is hard to read, one message for each slide title (slide.SHRUNK)."""
    smallest = {}
    for title, k in SHRUNK:
        smallest[title] = min(k, smallest.get(title, 1))
    return [
        (
            f'{title!r}: something is taller than a slide and cannot be cut, so it is drawn at {k:.0%} of its size: '
            'divide it into smaller elements'
        )
        for title, k in smallest.items()
    ]


def _draws(elements):
    """True if the elements redraw a figure: a Diagram or a Table (inside Columns too)."""
    return any(isinstance(e, (Diagram, Table)) for e in walk(elements))


def undrawn_figures(plan):
    """Pages of a source or answer file whose typed version holds a [FIGURE: ...] while no question asked or answered on
    that page redraws anything: a figure the questions need was probably left out (R6)."""
    typed, out = {}, []

    def text(f, page):
        if f not in typed:
            path = typed_path(plan.work, f)
            typed[f] = (
                {p['page']: p.get('text') or '' for p in load_json(path, 'typed version')['pages']}
                if os.path.exists(path)
                else {}
            )
        return typed[f].get(page, '')

    pages = {}  # (file, page) -> [questions asked or answered there]; a key often repeats the question's figure
    for q in plan.questions:
        for p in q.places:
            pages.setdefault((plan.sources[p.source].file, p.page), []).append(q)
        if q.answer:
            for k in q.answer.pages:
                pages.setdefault((plan.sources[q.answer.source].answers, k), []).append(q)
    for (f, page), uses in sorted(pages.items()):
        if '[FIGURE' in text(f, page).upper() and not any(_draws(q.q + q.a) for q in uses):
            ids = ', '.join(sorted({q.id for q in uses}))
            out.append(
                f'{os.path.basename(f)} p.{page} has a figure ([FIGURE: ...] in its typed version), but none of its '
                f'questions ({ids}) '
                'redraws one: draw it with Diagram or Table in the question or answer it belongs to (R6)'
            )
    return out
