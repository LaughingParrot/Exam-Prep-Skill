"""The config API: the functions config.py calls to declare a study plan, and execute(), which runs a config.

config.py begins with  `from plan import *`  (reference: references/config.md) and declares
  settings   SLIDES, WORK, OUTPUT_PDF, OUTPUT_INDEX, CHAPTERS
  records    source()  topic()  question() with At() places and Key() answers  annotate()  look()  retag()
             register_template()
             A source of kind 'slides' is the lecture deck itself: a question asked on a slide (an exercise the slides
             set) is solved right after that slide instead of in its topic's solve set.
  elements   T B H N AI  and  Text Note Gap Break Code Table Columns Diagram

A declaration never raises for a wrong value: it records the problem with its config.py line, so that every problem of a
config is reported together.
"""

import importlib.util
import os
import sys
import traceback

from examprep.core import dates
from examprep.core.errors import UserError
from examprep.core.labels import page_range
from examprep.drawing.diagram import Diagram
from examprep.drawing.elements import Break, Code, El, Gap, Note, Text, walk
from examprep.drawing.tables import Columns, Table
from examprep.drawing.templates import register_template
from examprep.planning.records import BY, KINDS, SIZES, SLIDE_TAGS, Annotation, Answer, Place, Question, Source, Topic

# What `from plan import *` gives a config
__all__ = [
    'source',
    'topic',
    'At',
    'Key',
    'question',
    'annotate',
    'look',
    'retag',
    'register_template',
    'T',
    'B',
    'H',
    'N',
    'AI',
    'Text',
    'Note',
    'Gap',
    'Break',
    'Code',
    'Table',
    'Columns',
    'Diagram',
]


class _Registry:
    """What one run of config.py declared, and every problem found on the way. execute() starts a fresh one for each
    config."""

    def __init__(self, path=''):
        """path = the config file, so that problems can cite its lines."""
        self.path = os.path.normcase(os.path.abspath(path)) if path else ''
        self.sources, self.topics, self.questions, self.notes, self.looks, self.retags, self.problems = (
            {},
            {},
            [],
            [],
            {},
            [],
            [],
        )


_R = _Registry()


def _where():
    """'config.py:LINE' of the config line that called the API."""
    f = sys._getframe(2)
    while f is not None and os.path.normcase(os.path.abspath(f.f_code.co_filename)) != _R.path:
        f = f.f_back
    return f'{os.path.basename(_R.path) or "config"}:{f.f_lineno}' if f else os.path.basename(_R.path) or 'config'


def _bad(where, msg):
    """Record a problem of the record declared at `where` (_where)."""
    _R.problems.append(f'{where}: {msg}')


def _number(v):
    """True for a positive number."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _elements(v):
    """True for a non-empty list of elements."""
    return isinstance(v, (list, tuple)) and v and all(isinstance(e, El) for e in v)


def _ai_lines(elements):
    """True if any element (inside Columns too) is an AI-completed line."""
    return any(getattr(e, 'ai', False) for e in walk(elements))


def source(
    id, file, kind, *, name=None, title=None, date=None, key=None, for_course=None, weight=None, total=None, unsure=None
):
    """Declare a document that holds questions (references/config.md, Sources).
    id          short handle used only in config.py       file    its PDF, relative to config.py
    kind        one of KINDS; 'slides' = the lecture deck itself, for the exercises it sets
    name        the short name the study copy shows, at most NAME_MAX characters; default: the file name without its
                extension
    title date  exactly as printed, or left out; the date decides the order, its 4-digit year the weight
    key         the answer file when it is separate       for_course  made for this course? default: yes, except for a
                book
    weight      overrides the recency weight              total   the total marks it states
    unsure      a sentence on any doubt about it; shown in the index workbook"""
    w = _where()
    if name is not None and not (isinstance(name, str) and name.strip()):
        _bad(w, f'source {id!r}: name must be a short text, such as the file name or "Tutorial 3"')
    if id in _R.sources:
        _bad(w, f'source {id!r} is declared twice')
    if kind not in KINDS:
        _bad(w, f'source {id!r}: kind must be one of {KINDS}, got {kind!r}')
    if date is not None and not dates.YEAR.search(str(date)):
        _bad(
            w,
            (
                f'source {id!r}: date {date!r} has no 4-digit year; write the date as the document prints it, or leave '
                'it out'
            ),
        )
    if weight is not None and not _number(weight):
        _bad(w, f'source {id!r}: weight must be a positive number')
    if total is not None and not _number(total):
        _bad(w, f'source {id!r}: total must be the positive total of marks the document states')
    _R.sources[id] = Source(
        id,
        file,
        kind,
        name.strip() if isinstance(name, str) and name.strip() else None,
        title,
        None if date is None else str(date),
        key,
        kind != 'book' if for_course is None else bool(for_course),
        weight,
        total,
        unsure,
        w,
    )


def topic(key, name, *, slides=None, anchor=None, chapter=None):
    """Declare a topic (references/config.md, Topics). Solve sets appear in the order topics are declared.
      key      handle for question()                         name     the heading the study copy shows
      slides   (first, last) original slides that teach it   anchor   the slide its solve set follows; default: last
      chapter  a chapter title; default: the chapter that holds the anchor
    A topic the slides do not teach gives only anchor=."""
    w = _where()
    if key in _R.topics:
        _bad(w, f'topic {key!r} is declared twice')
    r = page_range(slides)
    if slides is not None and (not r or r[0] > r[1]):
        _bad(w, f'topic {key!r}: slides must be (first, last) with first <= last, got {slides!r}')
    if r is None and anchor is None:
        _bad(w, f'topic {key!r}: give slides=(first, last), or anchor=<slide> for a topic the slides do not teach')
    _R.topics[key] = Topic(key, name, r, anchor if anchor is not None else (r[1] if r else None), chapter, w)


def At(source, label, page, marks=None):
    """A place where a question is asked; question() takes a list of them.
    source  a source id    label  the question's label as printed ('Q3', '4(b)')
    page    its page in the source file    marks  the marks printed there, or None"""
    if not isinstance(page, int) or page < 1:
        _bad(_where(), f'At({source!r}, {label!r}): page must be a page number of the source file')
        page = 1  # the problem is recorded; the other checks still need a number
    if marks is not None and not _number(marks):
        _bad(
            _where(), f'At({source!r}, {label!r}): marks must be a positive number, or None when the source states none'
        )
    return Place(source, str(label), page, marks)


def Key(source, pages):
    """Where the official answer is: Key(source id, page or [pages] in that source's answer file)."""
    pages = [pages] if isinstance(pages, int) else list(pages)
    if not pages or not all(isinstance(p, int) and p >= 1 for p in pages):
        _bad(_where(), f'Key({source!r}, ...): pages must be page numbers')
        pages = [1]
    return Answer(source, pages)


def question(topic, asked, q, a, *, answer=None, by='key', size=None, hint=None, taught=()):
    """Declare a question ONCE, with every place it was asked (references/config.md, Questions).
    topic   a topic key              asked  [At(...), ...], one per source
    q, a    lists of elements: the question and its solution; q=None only for an exercise that stands on a slide
    answer  Key(source, pages): where the official answer is
    by      'key' transcribed | 'key+ai' transcribed, completed with AI(...) lines | 'ai' no source answers it (then no
            answer=)
    size    'small' | 'mid' | 'big', judged from the solution; needed when a place states no marks
    hint    a one-line intuition for the question slide
    taught  slides outside the topic's range that the question needs"""
    w = _where()
    if isinstance(asked, Place):
        asked = [asked]
    if not isinstance(asked, (list, tuple)) or not asked or not all(isinstance(p, Place) for p in asked):
        _bad(w, 'asked must be a list of At(...) places')
        asked = []
    if not _elements(a) or not (q is None or _elements(q)):
        _bad(
            w,
            (
                'q and a must be non-empty lists of elements (T, B, Table, ...); q=None only for a question asked on a '
                'slide'
            ),
        )
    if by not in BY:
        _bad(w, f'by must be one of {BY}, got {by!r}')
    if by == 'ai' and answer is not None:
        _bad(w, "by='ai' means no source answers it: drop answer=, or set by='key'")
    if by != 'ai' and not isinstance(answer, Answer):
        _bad(w, f"by={by!r} needs answer=Key(source, pages); a question no source answers is by='ai'")
    if _elements(a):
        if by == 'key+ai' and not _ai_lines(a):
            _bad(w, "by='key+ai' but no line is marked: write each AI-completed line with AI(...)")
        if by == 'key' and _ai_lines(a):
            _bad(w, "AI(...) lines in an answer transcribed from the key: set by='key+ai'")
    if size is not None and size not in SIZES:
        _bad(w, f'size must be one of {SIZES}, got {size!r}')
    if size is None and any(p.marks is None for p in asked):
        _bad(
            w, f"a place states no marks: give size={'|'.join(SIZES)!r}, judged from the size and depth of the solution"
        )
    _R.questions.append(
        Question(topic, list(asked), list(q or []), list(a or []), answer, by, size, hint, sorted(set(taught)), w)
    )


def annotate(page, target, text, *, idea=None, title=None, look=None, idea_only=False):
    """Put a short note on an original slide, for a step an asked question needs and the slide leaves out (SKILL.md
    R10).
    page    the slide     target  what the note points at: (x0, top, x1, bottom) in points from the top-left, or a text
            on the slide
    text    the note      idea    elements of the IDEA slide that follows instead when the note fits nowhere; default:
            the note's text
    title   the IDEA slide's title after 'Idea: '; default: the slide's own      look  its template
    idea_only=True inserts the IDEA slide without trying the note"""
    w = _where()
    if not (
        isinstance(target, str)
        or (isinstance(target, (tuple, list)) and len(target) == 4 and target[0] < target[2] and target[1] < target[3])
    ):
        _bad(w, 'target must be (x0, top, x1, bottom) with x0 < x1 and top < bottom, or a text found on the slide')
    if idea is not None and not _elements(idea):
        _bad(w, 'idea must be a list of elements')
    _R.notes.append(Annotation(page, target, text, idea, title, look, idea_only, w))


def look(page, name):
    """Slides inserted after `page` use template `name` instead of the look measured from the deck."""
    _R.looks[page] = (name, _where())


def retag(first, last, tag):
    """Correct the tag of original slides first..last to KEY, SKIM or SKIP."""
    w = _where()
    if tag not in SLIDE_TAGS:
        _bad(w, f'retag: tag must be one of {SLIDE_TAGS}, got {tag!r}')
    if not (isinstance(first, int) and isinstance(last, int) and 1 <= first <= last):
        _bad(w, 'retag: give first <= last slide numbers')
    _R.retags.append((first, last, tag, w))


def T(text, size=None, **k):
    """Text: a paragraph of the question or the answer."""
    return Text(text, size=size, **k)


def B(text, lvl=0, size=None, **k):
    """A bullet in the deck's bullet style (lvl 0 or 1)."""
    return Text(text, size=size, bullet=True, lvl=lvl, **k)


def H(text, size=None):
    """A bold sub-heading."""
    return Text(text, size=size, bold=True, after=3)


def N(text):
    """A short side note (▸): a missing step, a reason, or a slip in the key. Never a replacement for the key's
    answer."""
    return Note(text)


def AI(text, size=None, **k):
    """A line completed by AI; it ends with *."""
    return Text(text, size=size, ai=True, **k)


def execute(path):
    """Run config.py. Returns (its module, the registry of what it declared). Every call starts from a fresh registry,
    so nothing carries over from another config. Raises a UserError when the file does not run."""
    global _R
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise UserError(f'{path}: no such config file')
    _R = _Registry(path)
    folder = os.path.dirname(path)
    if folder not in sys.path:
        sys.path.insert(0, folder)  # config.py may import checks.py from its folder
    spec = importlib.util.spec_from_file_location('config', path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except SyntaxError as e:
        raise UserError(f'{os.path.basename(path)}:{e.lineno}: {e.msg}') from None
    except Exception as e:  # an element that rejects its arguments raises UserError: no type name then
        frames = [
            f for f in traceback.extract_tb(e.__traceback__) if os.path.normcase(os.path.abspath(f.filename)) == _R.path
        ]
        kind = '' if isinstance(e, UserError) else f'{type(e).__name__}: '
        raise UserError(f'{os.path.basename(path)}:{frames[-1].lineno if frames else "?"}: {kind}{e}') from None
    return module, _R
