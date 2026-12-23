"""The records config.py declares, the fixed vocabularies they use, and the settings of a config.

Each record is a dataclass. Fields marked "derived" are filled in by planning.plan.Plan.
"""

import os
from dataclasses import dataclass

KINDS = ('exam', 'practice', 'tutorial', 'assignment', 'book', 'slides', 'other')
BY = ('key', 'key+ai', 'ai')
SIZES = ('small', 'mid', 'big')
DEFAULT_SCALE = {'small': 2, 'mid': 5, 'big': 10}
SMALL_MARKS = 2  # questions worth this many marks or fewer make a slide SKIM, not KEY
NAME_MAX = 32  # characters of a source's short name
SETTINGS = {
    'SLIDES': None,
    'WORK': 'work',
    'OUTPUT_PDF': 'Study slides.pdf',
    'OUTPUT_INDEX': 'Question index.xlsx',
    'CHAPTERS': None,
}
OLD_SETTINGS = {'PAPERS', 'ORDER', 'TOPICS', 'TPL', 'RANGES', 'OUT_NAME', 'INDEX_NAME', 'U', 'ANNOTS'}
TAGS = {  # tag -> (colour, meaning). Fixed: never restyled or extended in a config.
    'KEY': ('#2E7D32', 'Exam topic – solved questions follow this group of slides.'),
    'SKIM': ('#F2A900', 'Little use – background, or needed only by small (1–2 mark) questions.'),
    'SKIP': (
        '#9E9E9E',
        'No use for the exam – never asked, admin, a title-only slide, or a repeat of an earlier section.',
    ),
    'SOLVE': ('#1565C0', 'Inserted question or solution page.'),
    'IDEA': ('#9575CD', 'Inserted idea slide – a step the slide before it leaves out.'),
}
UNDATED = 'made for this course, undated: its age is not known'
SLIDE_TAGS = ('KEY', 'SKIM', 'SKIP')


@dataclass
class Source:
    """A document that holds questions: a past exam, practice or tutorial sheet, assignment, book pages, anything
    else."""

    id: str
    file: str
    kind: str
    short: str | None
    title: str | None
    date: str | None
    key: str | None
    for_course: bool
    weight: float | None
    total: float | None
    unsure: str | None
    where: str
    basis: str = ''  # derived: why the weight is what it is
    rank: int = 0  # derived: position in the source order
    when: tuple = (0, 0, 0)  # derived: (year, month, day), 0 for a part that is not known

    @property
    def year(self):
        """The year of the date, or None when undated."""
        return self.when[0] or None

    @property
    def answers(self):
        """The file that holds this source's answers."""
        return self.key or self.file

    @property
    def stem(self):
        """The file name without its extension."""
        return os.path.splitext(os.path.basename(self.file))[0]

    @property
    def name(self):
        """The short name the study copy shows: name= as given in config.py, else the file name without its
        extension."""
        return self.short or self.stem


@dataclass
class Place:
    """One place a question was asked: source id, question label as printed, page in the source file, marks as
    printed."""

    source: str
    label: str
    page: int
    marks: float | None = None
    size: str = ''  # derived: small / mid / big
    estimate: float | None = None  # derived: marks from the size, when none are stated
    used: float = 0  # derived: the marks used in every share and ranking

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
    """A heading that groups questions.
    range   (first, last) slides that teach it, or None    anchor  the slide its solve set follows
    chapter its chapter's title (Plan.resolve fills it in when config.py gives none)    where  its config.py line"""

    key: str
    name: str
    range: tuple | None
    anchor: int | None
    chapter: str | None
    where: str


@dataclass(eq=False)
class Question:
    """One task with its data, and every place it was asked. q and a are lists of elements; answer, by, size, hint and
    taught are as in question(); where is its config.py line; id ('Q001', ...) is set in topic order."""

    topic: str
    places: list
    q: list
    a: list
    answer: Answer | None
    by: str
    size: str | None
    hint: str | None
    taught: list
    where: str
    id: str = ''

    @property
    def marks(self):
        """The largest marks it carries at any place (decides whether its slides are KEY)."""
        return max(p.used for p in self.places)

    @property
    def total(self):
        """The marks of all its places together (its share of the weightage)."""
        return sum(p.used for p in self.places)


@dataclass
class Annotation:
    """A note on an original slide, or the IDEA slide that replaces it; the fields are the arguments of annotate()."""

    page: int
    target: object
    text: str
    idea: list | None
    title: str | None
    look: str | None
    idea_only: bool
    where: str
    box: tuple | None = None  # derived: the target as a box


def stated(places):
    """The marks the places state, added up (a place that states none adds nothing)."""
    return sum(p.marks for p in places if p.marks is not None)
