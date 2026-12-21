"""The study plan: what config.py declares, validated as a whole, and every value derived from it.

config.py begins with  `from plan import *`  (reference: references/config.md) and declares
  settings   SLIDES, WORK, OUTPUT_PDF, OUTPUT_INDEX, CHAPTERS
  records    source()  topic()  question() with At() places and Key() answers  annotate()  look()  retag()  register_template()
             A source of kind 'slides' is the lecture deck itself: a question asked on a slide (an exercise the slides set) is
             solved right after that slide instead of in its topic's solve set.
  elements   T B H N AI  and  Text Note Gap Break Code Table Columns Diagram (render.py)

load(path)          runs config.py against a fresh registry and checks every record        -> Plan
Plan.resolve(smap)  checks the plan against the slide map; derives chapters, topic chapters, slide tags
Each step reports every problem it finds together, each with its config.py line, in one UserError. Nothing is drawn before both pass.

Derived values (each kept with its reason, for the index workbook):
  Source.name    the short name the study copy shows: name= as given, else the file name without its extension
  Source.weight  set in config.py; else 1 for material not made for this course (a book, another course); else, for material made
                 for this course, 3 for its newest year, 2 for the year before, 1 for older years, and 3 when undated (counted as recent)
  Place.used     the marks the source states, else the marks typical of the question's size (the marks scale, _marks)
  Plan.tags      KEY / SKIM / SKIP for every original slide (_tags), corrected by retag()
"""
import difflib
import importlib.util
import os
import re
import sys
import traceback
from dataclasses import dataclass
from statistics import median
from typing import Optional

from base import UserError, chapter_of, natural, page_range, pdf_pages
from render import TEMPLATES, Break, Code, Columns, Diagram, El, Gap, Note, Table, Text, register_template

__all__ = ['source', 'topic', 'At', 'Key', 'question', 'annotate', 'look', 'retag', 'register_template',
           'T', 'B', 'H', 'N', 'AI', 'Text', 'Note', 'Gap', 'Break', 'Code', 'Table', 'Columns', 'Diagram']

KINDS = ('exam', 'practice', 'tutorial', 'assignment', 'book', 'slides', 'other')
BY = ('key', 'key+ai', 'ai')
SIZES = ('small', 'mid', 'big')
DEFAULT_SCALE = {'small': 2, 'mid': 5, 'big': 10}
SMALL_MARKS = 2                     # questions worth this many marks or fewer make a slide SKIM, not KEY
NAME_MAX = 32                       # characters of a source's short name
SETTINGS = {'SLIDES': None, 'WORK': 'work', 'OUTPUT_PDF': 'Study slides.pdf', 'OUTPUT_INDEX': 'Question index.xlsx', 'CHAPTERS': None}
OLD_SETTINGS = {'PAPERS', 'ORDER', 'TOPICS', 'TPL', 'RANGES', 'OUT_NAME', 'INDEX_NAME', 'U', 'ANNOTS'}
TAGS = {                            # tag -> (colour, meaning). Fixed: never restyled or extended in a config.
    'KEY': ('#2E7D32', 'Exam topic – solved questions follow this group of slides.'),
    'SKIM': ('#F2A900', 'Little use – background, or needed only by small (1–2 mark) questions.'),
    'SKIP': ('#9E9E9E', 'No use for the exam – never asked, admin, a title-only slide, or a repeat of an earlier section.'),
    'SOLVE': ('#1565C0', 'Inserted question or solution page.'),
    'IDEA': ('#9575CD', 'Inserted idea slide – a step the slide before it leaves out, or the method a topic\'s questions share.'),
}
SLIDE_TAGS = ('KEY', 'SKIM', 'SKIP')
YEAR = re.compile(r'(?:19|20)\d\d')


# ---------------------------------------------------------------------------------------------------- records

@dataclass
class Source:
    """A document that holds questions: a past exam, practice or tutorial sheet, assignment, book pages, anything else."""
    id: str
    file: str
    kind: str
    short: Optional[str]
    title: Optional[str]
    date: Optional[str]
    key: Optional[str]
    for_course: bool
    weight: Optional[float]
    total: Optional[float]
    unsure: Optional[str]
    where: str
    basis: str = ''                  # derived: why the weight is what it is
    rank: int = 0                    # derived: position in the source order

    @property
    def year(self):
        m = YEAR.search(self.date or '')
        return int(m.group()) if m else None

    @property
    def answers(self):
        """The file that holds this source's answers."""
        return self.key or self.file

    @property
    def stem(self):
        return os.path.splitext(os.path.basename(self.file))[0]

    @property
    def name(self):
        """The short name the study copy shows: name= as given in config.py, else the file name without its extension."""
        return self.short or self.stem

    @property
    def heading(self):
        """Title and date as the document states them ('' if it states neither)."""
        return ', '.join(p for p in (self.title, self.date) if p)


@dataclass
class Place:
    """One place a question was asked: source id, question label as printed, page in the source file, marks as printed."""
    source: str
    label: str
    page: int
    marks: Optional[float] = None
    size: str = ''                   # derived: small / mid / big
    estimate: Optional[float] = None  # derived: marks from the size, when none are stated
    used: float = 0                  # derived: the marks used in every share and ranking

    @property
    def shown(self):
        """The label as the study kit shows it: a bare number gets a Q ('3' -> 'Q3')."""
        return 'Q' + self.label if self.label[:1].isdigit() else self.label


@dataclass
class Answer:
    """Where the official answer is: a source id and pages in that source's answer file."""
    source: str
    pages: list


@dataclass
class Topic:
    key: str
    name: str
    range: Optional[tuple]
    anchor: Optional[int]
    chapter: Optional[str]
    method: list
    where: str


@dataclass(eq=False)
class Question:
    topic: str
    places: list
    q: list
    a: list
    answer: Optional[Answer]
    by: str
    size: Optional[str]
    hint: Optional[str]
    taught: list
    where: str
    id: str = ''

    @property
    def marks(self):
        """The largest marks it carries at any place (decides whether its slides are KEY)."""
        return max(p.used for p in self.places)

    @property
    def total(self):
        return sum(p.used for p in self.places)


@dataclass
class Annotation:
    page: int
    target: object
    text: str
    idea: Optional[list]
    title: Optional[str]
    look: Optional[str]
    idea_only: bool
    where: str
    box: Optional[tuple] = None      # derived: the target as a box


class _Registry:
    def __init__(self, path=''):
        self.path = os.path.normcase(os.path.abspath(path)) if path else ''
        self.sources, self.topics, self.questions, self.notes, self.looks, self.retags, self.problems = {}, {}, [], [], {}, [], []


_R = _Registry()


def _where():
    """'config.py:LINE' of the config line that called the API."""
    f = sys._getframe(2)
    while f is not None and os.path.normcase(os.path.abspath(f.f_code.co_filename)) != _R.path:
        f = f.f_back
    return f'{os.path.basename(_R.path) or "config"}:{f.f_lineno}' if f else os.path.basename(_R.path) or 'config'


def _bad(where, msg):
    _R.problems.append(f'{where}: {msg}')


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _elements(v):
    return isinstance(v, (list, tuple)) and v and all(isinstance(e, El) for e in v)


def _ai_lines(elements):
    """True if any element (inside Columns too) is an AI-completed line."""
    for e in elements:
        if getattr(e, 'ai', False) or (isinstance(e, Columns) and _ai_lines(e.left + e.right)):
            return True
    return False


# ---------------------------------------------------------------------------------------------------- the config API

def source(id, file, kind, *, name=None, title=None, date=None, key=None, for_course=None, weight=None, total=None, unsure=None):
    """Declare a document that holds questions (references/config.md, Sources). name = the short name the study copy shows."""
    w = _where()
    if name is not None and not (isinstance(name, str) and name.strip()):
        _bad(w, f'source {id!r}: name must be a short text, such as the file name or "Tutorial 3"')
    if id in _R.sources:
        _bad(w, f'source {id!r} is declared twice')
    if kind not in KINDS:
        _bad(w, f'source {id!r}: kind must be one of {KINDS}, got {kind!r}')
    if date is not None and not YEAR.search(str(date)):
        _bad(w, f'source {id!r}: date {date!r} has no 4-digit year; write the date as the document prints it, or leave it out')
    if weight is not None and not _number(weight):
        _bad(w, f'source {id!r}: weight must be a positive number')
    if total is not None and not _number(total):
        _bad(w, f'source {id!r}: total must be the positive total of marks the document states')
    _R.sources[id] = Source(id, file, kind, name.strip() if isinstance(name, str) and name.strip() else None, title, None if date is None else str(date), key, kind != 'book' if for_course is None else bool(for_course), weight, total, unsure, w)


def topic(key, name, *, slides=None, anchor=None, chapter=None, method=None):
    """Declare a topic: slides = (first, last) original slides that teach it; anchor = the slide its solve set follows;
    method = elements of an IDEA slide that opens its solve set, only when it passes the method test (SKILL.md R10)."""
    w = _where()
    if method is not None and not _elements(method):
        _bad(w, f'topic {key!r}: method must be a list of elements (T, B, Table, ...)')
    if key in _R.topics:
        _bad(w, f'topic {key!r} is declared twice')
    r = page_range(slides)
    if slides is not None and (not r or r[0] > r[1]):
        _bad(w, f'topic {key!r}: slides must be (first, last) with first <= last, got {slides!r}')
    if r is None and anchor is None:
        _bad(w, f'topic {key!r}: give slides=(first, last), or anchor=<slide> for a topic the slides do not teach')
    _R.topics[key] = Topic(key, name, r, anchor if anchor is not None else (r[1] if r else None), chapter, list(method or []), w)


def At(source, label, page, marks=None):
    """A place where a question is asked: At(source id, label as printed, page in the source file, marks as printed or None)."""
    if not isinstance(page, int) or page < 1:
        _bad(_where(), f'At({source!r}, {label!r}): page must be a page number of the source file')
    if marks is not None and not _number(marks):
        _bad(_where(), f'At({source!r}, {label!r}): marks must be a positive number, or None when the source states none')
    return Place(source, str(label), page, marks)


def Key(source, pages):
    """Where the official answer is: Key(source id, page or [pages] in that source's answer file)."""
    pages = [pages] if isinstance(pages, int) else list(pages)
    if not pages or not all(isinstance(p, int) and p >= 1 for p in pages):
        _bad(_where(), f'Key({source!r}, ...): pages must be page numbers')
    return Answer(source, pages)


def question(topic, asked, q, a, *, answer=None, by='key', size=None, hint=None, taught=()):
    """Declare a question ONCE, with every place it was asked (references/config.md, Questions)."""
    w = _where()
    if isinstance(asked, Place):
        asked = [asked]
    if not isinstance(asked, (list, tuple)) or not asked or not all(isinstance(p, Place) for p in asked):
        _bad(w, 'asked must be a list of At(...) places')
        asked = []
    if not _elements(a) or not (q is None or _elements(q)):
        _bad(w, 'q and a must be non-empty lists of elements (T, B, Table, ...); q=None only for a question asked on a slide')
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
        _bad(w, f"a place states no marks: give size={'|'.join(SIZES)!r}, judged from the size and depth of the solution")
    _R.questions.append(Question(topic, list(asked), list(q or []), list(a or []), answer, by, size, hint, sorted(set(taught)), w))


def annotate(page, target, text, *, idea=None, title=None, look=None, idea_only=False):
    """A short note on an original slide (target: (x0, top, x1, bottom) in points from the top-left, or text on the slide);
    when it cannot be placed, an IDEA slide with `idea` follows the slide instead."""
    w = _where()
    if not (isinstance(target, str) or (isinstance(target, (tuple, list)) and len(target) == 4 and target[0] < target[2] and target[1] < target[3])):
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
    """A short side note (▸): a missing step, a reason, or a slip in the key. Never a replacement for the key's answer."""
    return Note(text)


def AI(text, size=None, **k):
    """A line completed by AI; it ends with a superscript *."""
    return Text(text, size=size, ai=True, **k)


# ---------------------------------------------------------------------------------------------------- loading

def load(path):
    """Run config.py against a fresh registry and return the checked Plan."""
    global _R
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise UserError(f'{path}: no such config file')
    _R = _Registry(path)
    folder = os.path.dirname(path)
    if folder not in sys.path:
        sys.path.insert(0, folder)                       # config.py may import checks.py from its folder
    spec = importlib.util.spec_from_file_location('config', path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except SyntaxError as e:
        raise UserError(f'{os.path.basename(path)}:{e.lineno}: {e.msg}') from None
    except Exception as e:                               # an element that rejects its arguments raises UserError: no type name then
        frames = [f for f in traceback.extract_tb(e.__traceback__) if os.path.normcase(os.path.abspath(f.filename)) == _R.path]
        kind = '' if isinstance(e, UserError) else f'{type(e).__name__}: '
        raise UserError(f'{os.path.basename(path)}:{frames[-1].lineno if frames else "?"}: {kind}{e}') from None
    return Plan(path, module, _R)


def _fail(what, problems):
    raise UserError(f'{what}: {len(problems)} problem(s)\n' + '\n'.join('  ' + p for p in problems))


class Plan:
    """The checked plan. After resolve(smap): chapters, tags and every topic's chapter are set."""

    def __init__(self, path, module, reg):
        self.path, self.folder = path, os.path.dirname(path)
        problems = list(reg.problems)
        for k in vars(module):
            if k in OLD_SETTINGS:
                problems.append(f'{os.path.basename(path)}: {k} belongs to the old config format; declare records with source(), topic(), question(), look(), retag() (references/config.md)')
            elif k.isupper() and k not in SETTINGS and difflib.get_close_matches(k, SETTINGS, 1, 0.8):
                problems.append(f'{os.path.basename(path)}: {k} is not a setting; did you mean {difflib.get_close_matches(k, SETTINGS, 1, 0.8)[0]}?')
        cfg = {k: getattr(module, k, default) for k, default in SETTINGS.items()}
        if not cfg['SLIDES']:
            problems.append(f'{os.path.basename(path)}: SLIDES (the lecture slides PDF) is not set')
        self.slides, self.work = (self.file(cfg['SLIDES']) if cfg['SLIDES'] else ''), self.file(cfg['WORK'])
        self.output_pdf, self.output_index, self.chapters_given = cfg['OUTPUT_PDF'], cfg['OUTPUT_INDEX'], cfg['CHAPTERS']
        self.sources, self.topics, self.questions = reg.sources, reg.topics, reg.questions
        self.notes, self.looks, self.retags = reg.notes, reg.looks, reg.retags
        problems += self._check()
        if problems:
            _fail(f'{os.path.basename(path)} is not valid', problems)
        self.warnings = [f'source {s.id!r} ({s.where}) has no question' for s in self.sources.values() if not any(p.source == s.id for q in self.questions for p in q.places)]
        self._order()
        self._weights()
        self.scale = self._marks()
        self.chapters, self.tags, self.n = [], {}, 0

    def file(self, p):
        """A path from config.py: relative paths are relative to config.py's folder."""
        return p if os.path.isabs(p) else os.path.join(self.folder, p)

    def _check(self):
        """Every check that needs no slide map."""
        out = self._check_outputs()
        name = os.path.basename(self.path)
        if self.slides and not os.path.isfile(self.slides):
            out.append(f'{name}: SLIDES {self.slides} does not exist')
        pages = {}                          # source file -> page count (None if it cannot be read)
        for s in self.sources.values():
            for what, f in (('file', s.file), ('key', s.key)):
                if not f:
                    continue
                if not os.path.isfile(self.file(f)):
                    out.append(f'{s.where}: source {s.id!r}: {what} {f!r} does not exist (paths are relative to config.py)')
                    continue
                try:
                    pages[f] = pdf_pages(self.file(f), f'source {s.id!r}: {what}')
                except UserError as e:
                    out.append(f'{s.where}: {e}')
        out += self._check_names()
        for s in self.sources.values():
            if s.kind == 'slides' and self.slides and os.path.isfile(self.file(s.file)) and os.path.isfile(self.slides) and \
                    not os.path.samefile(self.file(s.file), self.slides):
                out.append(f"{s.where}: source {s.id!r}: kind 'slides' is the lecture deck itself; its file must be SLIDES")
        seen = {}
        for q in self.questions:
            known = [p for p in q.places if p.source in self.sources]
            twice = sorted({p.source for p in known if sum(x.source == p.source for x in known) > 1})
            if twice:
                out.append(f'{q.where}: {twice[0]!r} is a place of this question more than once: places are the sources that ask the same question; '
                           'parts of one question are one place (label \'Q3(a-c)\') or separate questions')
            if not q.q and not (known and all(self.sources[p.source].kind == 'slides' for p in known)):
                out.append(f"{q.where}: q is missing: only a question asked on a slide (a source of kind 'slides') may leave it out")
            if q.topic not in self.topics:
                out.append(f'{q.where}: unknown topic {q.topic!r}; declare it with topic(...)')
            refs = [p.source for p in q.places] + ([q.answer.source] if q.answer else [])
            out += [f'{q.where}: unknown source {r!r}; declare it with source(...)' for r in refs if r not in self.sources]
            for p in q.places:
                n = pages.get(self.sources[p.source].file) if p.source in self.sources else None
                if n and p.page > n:
                    out.append(f'{q.where}: At({p.source!r}, {p.label!r}): page {p.page} is past the end of {self.sources[p.source].file} ({n} pages)')
            if q.answer and q.answer.source in self.sources:
                f = self.sources[q.answer.source].answers
                n = pages.get(f)
                late = [x for x in q.answer.pages if n and x > n]
                if late:
                    out.append(f'{q.where}: Key({q.answer.source!r}): page(s) {late} are past the end of its answer file {f} ({n} pages)')
            for p in q.places:
                k = (p.source, p.label)
                if k in seen:
                    out.append(f'{q.where}: {p.label} of {p.source!r} is already a place of the question at {seen[k]}: a question asked in several places is declared once, with all its places')
                seen[k] = q.where
        for page, (name, w) in self.looks.items():
            if name not in TEMPLATES:
                out.append(f'{w}: look({page}, {name!r}): no such template; register it first with register_template({name!r}, ...)')
        for a in self.notes:
            if a.look and a.look not in TEMPLATES:
                out.append(f'{a.where}: annotate(look={a.look!r}): no such template')
        ch = self.chapters_given
        if ch is not None:
            if not (isinstance(ch, (list, tuple)) and ch and all(isinstance(c, (list, tuple)) and len(c) == 2 and isinstance(c[1], int) for c in ch)):
                out.append('CHAPTERS must be [(title, first slide), ...]')
            elif len({c[1] for c in ch}) != len(ch):
                out.append('CHAPTERS: two chapters start on the same slide')
        return out

    def _check_names(self):
        """Short names: at most NAME_MAX characters, and no two sources alike (the file name alone cannot tell apart two sources
        that share a file)."""
        out, by_name = [], {}
        for s in self.sources.values():
            if len(s.name) > NAME_MAX:
                out.append(f'{s.where}: source {s.id!r}: the name {s.name!r} is longer than {NAME_MAX} characters: give name= a short one '
                           '(the file name when it is meaningful, else something like "Tutorial 3" or "Final 2024")')
            by_name.setdefault(s.name.casefold(), []).append(s)
        for same in by_name.values():
            if len(same) > 1:
                out.append(f'{same[1].where}: sources {", ".join(repr(s.id) for s in same)} would all show as {same[0].name!r}: '
                           'give each a short name= of its own')
        return out

    def _check_outputs(self):
        """OUTPUT_PDF and OUTPUT_INDEX are plain file names, valid on every system, with the right extension, and distinct."""
        out, name = [], os.path.basename(self.path)
        for setting, value, ext in (('OUTPUT_PDF', self.output_pdf, '.pdf'), ('OUTPUT_INDEX', self.output_index, '.xlsx')):
            if not isinstance(value, str) or not value.strip():
                out.append(f'{name}: {setting} must be a file name ending in {ext}')
            elif '/' in value or '\\' in value or value in ('.', '..'):
                out.append(f'{name}: {setting} = {value!r} must be a plain file name (no folder): the output folder is given to build.py')
            elif re.search(r'[<>:"|?*\x00-\x1f]', value) or value != value.strip() or value.endswith('.'):
                out.append(f'{name}: {setting} = {value!r} has characters that are not allowed in file names (< > : " | ? * or control characters, or leading or trailing spaces or dots)')
            elif not value.lower().endswith(ext):
                out.append(f'{name}: {setting} = {value!r} must end in {ext}')
        if isinstance(self.output_pdf, str) and isinstance(self.output_index, str) and self.output_pdf.lower() in (self.output_index.lower(), 'build.json'):
            out.append(f'{name}: OUTPUT_PDF and OUTPUT_INDEX must be different files, and neither may be build.json')
        return out

    # ---- derived values

    def _order(self):
        """Sources: exams first, then everything else; newest year first; undated last; ties in declaration order.
        Questions get ids Q001... in topic order, then by their first place in source order."""
        for rank, s in enumerate(sorted(self.sources.values(), key=lambda s: (s.kind != 'exam', -(s.year or 0), list(self.sources).index(s.id)))):
            s.rank = rank
        for q in self.questions:
            q.places.sort(key=lambda p: (self.sources[p.source].rank, natural(p.label)))
        order = list(self.topics)
        self.questions.sort(key=lambda q: (order.index(q.topic), self.sources[q.places[0].source].rank, natural(q.places[0].label)))
        for i, q in enumerate(self.questions, 1):
            q.id = f'Q{i:03d}'

    def _weights(self):
        years = sorted({s.year for s in self.sources.values() if s.for_course and s.year}, reverse=True)
        for s in self.sources.values():
            if s.weight is not None:
                s.basis = 'set in config.py'
            elif not s.for_course:
                s.weight, s.basis = 1, 'not made for this course (a book or another course)'
            elif s.year is None:
                s.weight, s.basis = 3, 'made for this course, undated: counted as recent'
            else:
                r = years.index(s.year)
                s.weight = max(1, 3 - r)
                s.basis = f'{s.year}: ' + ('the newest year' if r == 0 else 'the year before the newest' if r == 1 else 'an older year')

    def _marks(self):
        """Marks scale for places that state no marks: stated marks sorted into small / mid / big by tertiles; each size takes the
        median of its group; a size with no stated example borrows the nearest size's value; with no stated marks at all the default
        scale 2 / 5 / 10 is used. Returns [(size, marks, basis)]."""
        places = [(q, p) for q in self.questions for p in q.places]
        stated = sorted(p.marks for _, p in places if p.marks is not None)
        n = len(stated)
        lo, hi = (stated[(n - 1) // 3], stated[2 * (n - 1) // 3]) if n else (None, None)
        size_of = lambda m: 'small' if m <= lo else 'mid' if m <= hi else 'big'
        groups = {c: [m for m in stated if size_of(m) == c] for c in SIZES} if n else {c: [] for c in SIZES}
        values = [median(groups[c]) if groups[c] else None for c in SIZES]
        known = [i for i, v in enumerate(values) if v is not None]
        nearest = lambda i: min(known, key=lambda k: (abs(k - i), k))
        basis = []
        for i, c in enumerate(SIZES):
            g = groups[c]
            basis.append(f'median of {len(g)} stated-marks place(s) ({min(g):g}-{max(g):g} marks)' if g else
                         f'no stated place of this size; same as {SIZES[nearest(i)]}' if n else 'default scale: no source states any marks')
        values = [v if v is not None else values[nearest(i)] for i, v in enumerate(values)] if n else [DEFAULT_SCALE[c] for c in SIZES]
        for i in (1, 2):                                 # a bigger size never scores fewer marks
            values[i] = max(values[i], values[i - 1])
        table = dict(zip(SIZES, values))
        for q, p in places:
            if p.marks is not None:
                p.size, p.estimate, p.used = size_of(p.marks), None, p.marks
            else:
                p.size, p.estimate = q.size, table[q.size]
                p.used = p.estimate
        return list(zip(SIZES, values, basis))

    # ---- against the slides

    def resolve(self, smap):
        """Check every slide number against the deck and derive chapters, topic chapters and tags."""
        self.n, out = smap.n, []
        ok = lambda p: isinstance(p, int) and 1 <= p <= self.n
        for t in self.topics.values():
            if t.range and not (ok(t.range[0]) and ok(t.range[1])) or not ok(t.anchor):
                out.append(f'{t.where}: topic {t.key!r}: slides {t.range} / anchor {t.anchor} outside the deck (1-{self.n})')
        for q in self.questions:
            out += [f'{q.where}: taught slide {p} is outside the deck (1-{self.n})' for p in q.taught if not ok(p)]
        for a in self.notes:
            if not ok(a.page):
                out.append(f'{a.where}: annotate: slide {a.page} is outside the deck (1-{self.n})')
            elif isinstance(a.target, str):
                a.box = smap.find_text(a.page, a.target)
                if a.box is None:
                    out.append(f'{a.where}: annotate: {a.target!r} is not a positioned text line of slide {a.page}; give a box (x0, top, x1, bottom)')
            else:
                a.box = tuple(float(v) for v in a.target)
                pw, ph = smap.page(a.page)['w'], smap.page(a.page)['h']
                if a.box[0] < 0 or a.box[1] < 0 or a.box[2] > pw or a.box[3] > ph:
                    out.append(f'{a.where}: annotate: box {a.target} is not inside slide {a.page} (0, 0, {pw:g}, {ph:g} points from the top-left)')
        out += [f'{w}: look({p}, ...): slide {p} is outside the deck' for p, (_, w) in self.looks.items() if not ok(p)]
        out += [f'{w}: retag({a}, {b}, ...) is outside the deck (1-{self.n})' for a, b, _, w in self.retags if not ok(b)]
        chapters = self.chapters_given or smap.outline
        if not chapters:
            out.append('the deck has no bookmarks and config.py sets no CHAPTERS: run scan.py slides ... --chapters and set CHAPTERS = [(title, first slide), ...]')
        else:
            chapters = sorted(((str(t), int(p)) for t, p in chapters), key=lambda c: c[1])
            out += [f'CHAPTERS: {t!r} starts at slide {p}, outside the deck' for t, p in chapters if not ok(p)]
        titles = {t for t, _ in chapters or []}
        for t in self.topics.values():
            if t.chapter is not None and t.chapter not in titles:
                out.append(f'{t.where}: topic {t.key!r}: chapter {t.chapter!r} is not one of the chapters')
        if out:
            _fail('the plan does not fit the slides', out)
        self.chapters = chapters
        for t in self.topics.values():
            t.chapter = t.chapter or chapter_of(t.anchor, chapters) or chapters[0][0]
        self.tags = self._tags(smap)
        return self

    def _tags(self, smap):
        """KEY: a slide that a question worth more than SMALL_MARKS needs, or that carries a note.
        SKIM: a slide only small questions need; an unneeded content slide in a chapter that has questions.
        SKIP: admin, agenda and divider slides (a title and nothing to learn), and every slide of a chapter no question needs.
        retag() then corrects ranges."""
        need = {}
        for q in self.questions:
            t = self.topics[q.topic]
            r = t.range or (t.anchor, t.anchor)
            for p in set(range(r[0], r[1] + 1)) | set(q.taught):
                need.setdefault(p, []).append(q)
        noted = {a.page for a in self.notes}
        asked = {chapter_of(p, self.chapters) for p in set(need) | noted}
        tags = {}
        for p in range(1, self.n + 1):
            qs = need.get(p, [])
            kind = smap.page(p)['kind']
            if p not in noted and kind in ('admin', 'agenda', 'divider'):
                tags[p] = 'SKIP'
            elif p in noted or any(q.marks > SMALL_MARKS for q in qs):
                tags[p] = 'KEY'
            elif qs:
                tags[p] = 'SKIM'
            elif chapter_of(p, self.chapters) not in asked:
                tags[p] = 'SKIP'
            else:
                tags[p] = 'SKIM'
        for a, b, tag, _ in self.retags:
            for p in range(a, b + 1):
                tags[p] = tag
        return tags

    # ---- queries

    def source_of(self, place):
        return self.sources[place.source]

    def questions_of(self, topic_key):
        return [q for q in self.questions if q.topic == topic_key]

    def solve_set(self, topic_key):
        """The questions of a topic's solve set: a question asked only on slides is solved after its slide instead."""
        return [q for q in self.questions_of(topic_key) if self.on_slide(q) is None]

    def on_slide(self, q):
        """The slide after which a question asked only on slides is solved (its last place), or None."""
        if all(self.sources[p.source].kind == 'slides' for p in q.places):
            return max(p.page for p in q.places)
        return None

    def summary(self):
        """Printed by build.py --check."""
        lines = [f'{len(self.sources)} sources, {len(self.topics)} topics, {len(self.questions)} questions asked at {sum(len(q.places) for q in self.questions)} places']
        for s in sorted(self.sources.values(), key=lambda s: s.rank):
            n = sum(1 for q in self.questions for p in q.places if p.source == s.id)
            lines.append(f'  {s.id:20} {s.kind:10} weight {s.weight:g} ({s.basis}); {n} question(s)' + (f'; UNSURE: {s.unsure}' if s.unsure else ''))
        lines.append('marks scale: ' + ', '.join(f'{c} {v:g}' for c, v, _ in self.scale))
        if self.tags:
            lines.append('tags: ' + ', '.join(f'{list(self.tags.values()).count(t)} {t}' for t in SLIDE_TAGS))
        return '\n'.join(lines + [f'NOTE: {w}' for w in self.warnings])
