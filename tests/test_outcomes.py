"""Every way a run can go wrong, end to end: each case breaks one thing in a copy of the course, runs the scripts, and
checks the outcome (fixture.Result). No case may end in a traceback. The cases run in parallel."""

import os
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from pypdf import PdfReader

from fixture import CONFIG, document, make_course, put, rewrite_deck, run

BUILD, CHECK = ('build.py', 'config.py', 'out'), ('build.py', 'config.py', '--check')
SLIDES, DOCS = ('scan.py', 'slides', 'deck.pdf', 'work'), ('scan.py', 'docs', 'work', 'quiz.pdf', 'quiz_key.pdf')
CASES = []


def case(name, expected, *steps, add='', swap=None, files=None, change=None, scanned=True):
    """Declare a case.
    steps    the commands to run; the last one's outcome counts (default: build)
    add      lines added to config.py           swap     (old, new) text in config.py
    files    {name: content} to write           change   function(folder) for anything else
    scanned  start from a folder in which both scans are done already"""
    CASES.append((name, expected, steps or (BUILD,), add, swap, files or {}, change, scanned))


def asked(answer, question="[T('x')]", place="At('q23', 'Q8', 1, marks=1)", more="by='ai'"):
    """A question(...) line on topic kin with these parts."""
    return f"question('kin', [{place}], {question}, {answer}, {more})"


RATE = "[T('Give the rate law of"

# ---- config.py: references, numbers, names
case('page past the end of a source', 'error', swap=("At('q23', 'Q2', 1", "At('q23', 'Q2', 9"))
case('answer page past the end', 'error', swap=("k[A]$')], answer=Key('q23', [1])", "k[A]$')], answer=Key('q23', [7])"))
case('unknown topic', 'error', add="question('nope', [At('q23', 'Q9', 1, marks=1)], [T('x')], [T('y')], by='ai')")
case('unknown source', 'error', add=asked("[T('y')]", place="At('zz', 'Q9', 1, marks=1)"))
case('reversed slide range', 'error', add="topic('bad', 'Bad', slides=(8, 5))")
case('anchor outside the deck', 'error', add="topic('bad', 'Bad', anchor=99)")
case('note on slide 0', 'error', add="annotate(0, (10, 10, 100, 40), 'x')")
case('note box outside the slide', 'error', add="annotate(2, (5000, 10, 6000, 40), 'x')")
case('topic declared twice', 'error', add="topic('eq', 'Again', slides=(1, 2))")
case('place declared twice', 'error', add=asked("[T('y')]", place="At('q23', 'Q2', 1, marks=4)"))
case('official answer without its place', 'error', add=asked("[T('y')]", more="by='key'"))
case('unknown size', 'error', add=asked("[T('y')]", place="At('q23', 'Q9', 1)", more="by='ai', size='huge'"))
case('negative marks', 'error', add=asked("[T('y')]", place="At('q23', 'Q9', 1, marks=-3)"))
case('marks as text', 'error', add=asked("[T('y')]", place="At('q23', 'Q9', 1, marks='five')"))
case('place page as text', 'error', add=asked("[T('y')]", place="At('q23', 'Q9', '3', marks=1)"))
case('answer page as text', 'error', add=asked("[T('y')]", more="answer=Key('q23', '3')"))
case('source name with markup characters', 'clean', swap=("'exam', title", r"'exam', name='R&D <b> $\\frac$', title"))
case('chapter title with a control character', 'clean', add=r"CHAPTERS = [('Equi\x0blibrium', 1), ('Kinetics', 5)]")
case('empty question', 'error', add=asked("[T('y')]", question='[]'))
case('text instead of an element', 'error', add=asked("[T('y')]", question="['plain']"))
case('no places', 'error', add="question('kin', [], [T('x')], [T('y')], by='ai', size='small')")
case('undefined name', 'error', add="question('kin', undefined_name)")
case('SLIDES not set', 'error', swap=("SLIDES = 'deck.pdf'", ''))
case('missing source file', 'error', add="source('gone', 'gone.pdf', 'exam')")
case('unknown kind', 'error', add="source('x2', 'quiz.pdf', 'midterm')")
case('setting of the old format', 'error', add='PAPERS = []')
case('misspelled setting', 'error', add="OUTPUT_PFD = 'x.pdf'")
case('output in another folder', 'error', add="OUTPUT_PDF = '../escape.pdf'")
case('output name with bad characters', 'error', add="OUTPUT_PDF = 'a:b?.pdf'")
case('output name without extension', 'error', add="OUTPUT_PDF = 'study'")
case('two outputs with one name', 'error', add="OUTPUT_PDF = 'x.pdf'\nOUTPUT_INDEX = 'x.pdf'")

case('date that can be read two ways', 'error', add="source('w', 'quiz.pdf', 'exam', name='W', date='6/10/2023')")
case(
    'date that the other dates explain',
    'clean',
    add=(
        "source('w', 'quiz.pdf', 'exam', name='W', date='6/10/2023')\nsource('v', 'quiz.pdf', 'exam', name='V', "
        "date='18/02/2023')"
    ),
)

# ---- config.py: content
case('unclosed markup', 'error', swap=(RATE, "[T('<b>Give the rate law of"))
case('unclosed markup, found by --check', 'error', CHECK, swap=(RATE, "[T('<b>Give the rate law of"))
case('LaTeX outside the subset', 'error', swap=(RATE, r"[T(r'$\begin{align} x \end{align}$ Give the rate law of"))
case(
    'LaTeX outside the subset, found by --check', 'error', CHECK, swap=(RATE, r"[T(r'$\boxed{x}$ Give the rate law of")
)
case('literal < > &', 'clean', swap=(RATE, "[T('If a < b and c > d & e, give the rate law of"))
case('single dollar sign', 'clean', swap=(RATE, "[T('It costs $5. Give the rate law of"))
case('emoji', 'clean or warn:glyphs', swap=(RATE, "[T('\U0001f9ea Give the rate law of"))
case(
    'very long title',
    'clean',
    add=(
        "topic('lt', 'A ' + 'very ' * 60 + 'long name', slides=(3, 3))\nquestion('lt', [At('q23', 'Q7', 1, marks=2)], "
        "[T('x')], [T('y')], by='ai')"
    ),
)
case('element taller than a slide', 'clean', add=asked("[Columns([T('word ' * 900)], [T('y')])]"))
case('table: short and long rows', 'clean', add=asked("[Table([['a', 'b', 'c'], ['1'], ['1', '2', '3', '4']])]"))
case(
    'table: long cells', 'clean', add=asked("[Table([['a', 'b'], ['long words here ' * 12, 'and more of them ' * 9]])]")
)
case('table row taller than a slide', 'clean', add=asked("[Table([['a', 'b'], ['cell ' * 900, 'z'], ['end', 'y']])]"))
case(
    'diagram taller than a slide',
    'warn:shrunk',
    add=asked("[Diagram({'a': dict(at=(0.5, 0.1)), 'b': dict(at=(0.5, 0.9))}, h=1500)]"),
)
case('table: empty', 'error', add=asked('[Table([])]'))
case('table: widths as ratios', 'error', add=asked("[Table([['a', 'b'], ['1', '2']], colw=[1, 3])]"))
case('table: span outside', 'error', add=asked("[Table([['a', 'b'], ['1', '2']], spans={(1, 1): (3, 3)})]"))
case('table: fill outside', 'error', add=asked("[Table([['a', 'b']], fills={(5, 0): '#FF0000'})]"))
case(
    'diagram: laid out by itself',
    'clean',
    add=asked(
        "[Diagram({'p': dict(start='left'), 'q': {}, 'r': dict(double=True)}, [('p', 'q', '0'), ('q', 'p', '1'), "
        "('q', 'q', '0'), ('q', 'r', '1')])]"
    ),
)
case('diagram: edge to nowhere', 'error', add=asked("[Diagram({'a': dict(at=(0.2, 0.5))}, [('a', 'zz')])]"))
case('diagram: node outside', 'error', add=asked("[Diagram({'a': dict(at=(1.7, 0.5))}, [])]"))
case('diagram: unknown shape', 'error', add=asked("[Diagram({'a': dict(at=(0.5, 0.5), shape='star')})]"))
case(
    'diagram: overlapping nodes, found by --check',
    'error',
    CHECK,
    add=asked("[Diagram({'a': dict(at=(0.5, 0.5), text='A'), 'b': dict(at=(0.5, 0.5), text='B')})]"),
)

# ---- the deck
case('deck damaged', 'error', SLIDES, files={'deck.pdf': b'%PDF-1.4 garbage garbage'})
case('deck empty', 'error', SLIDES, files={'deck.pdf': b''})
case('deck is a picture file', 'error', SLIDES, files={'deck.pdf': b'\x89PNG\r\n\x1a\n' + b'0' * 100})
case('deck missing', 'error', SLIDES, change=lambda d: os.remove(os.path.join(d, 'deck.pdf')))
case('deck locked', 'error', SLIDES, change=lambda d: rewrite_deck(d, lambda w: w.encrypt('secret')))
case(
    'deck with an owner password only',
    'clean',
    SLIDES,
    BUILD,
    change=lambda d: rewrite_deck(d, lambda w: w.encrypt('', 'owner')),
)
case('blank slide', 'clean', change=lambda d: rewrite_deck(d, lambda w: w.add_blank_page(720, 540)))


def add_picture_slide(folder):
    """Add a slide with ink and no text to the deck."""
    put(folder, 'picture.pdf', document([], scan=True))
    rewrite_deck(folder, lambda w: w.append(PdfReader(os.path.join(folder, 'picture.pdf'))))


case('slide without text', 'warn:unread-slides', change=add_picture_slide)

# ---- the readings files
case('slide readings: not JSON', 'error', SLIDES, files={'work/slide_reads.json': '{"3": {"title": "x",}'})
case('slide readings: not an object', 'error', SLIDES, files={'work/slide_reads.json': '[1, 2]'})
case('slide readings: lines not a list', 'error', SLIDES, files={'work/slide_reads.json': '{"3": {"lines": "text"}}'})
case(
    'slide readings: a line that is text',
    'error',
    SLIDES,
    files={'work/slide_reads.json': '{"3": {"title": "x", "lines": ["text"]}}'},
)
case(
    'slide readings: slide number as superscript',
    'error',
    SLIDES,
    files={'work/slide_reads.json': '{"\u00b2": {"title": "x"}}'},
)
case('slide readings: no such slide', 'error', SLIDES, files={'work/slide_reads.json': '{"99": {"title": "x"}}'})
case(
    'slide readings: slide not a number', 'error', SLIDES, files={'work/slide_reads.json': '{"three": {"title": "x"}}'}
)
case(
    'slide readings: checked not true or false',
    'error',
    SLIDES,
    files={'work/slide_reads.json': '{"3": {"checked": "yes"}}'},
)
case(
    'slide readings: box outside',
    'error',
    SLIDES,
    files={'work/slide_reads.json': '{"3": {"lines": [{"text": "T", "role": "title", "box": [0.1, 0.1, 3, 0.2]}]}}'},
)
case(
    'slide readings: unknown role',
    'error',
    SLIDES,
    files={'work/slide_reads.json': '{"3": {"lines": [{"text": "T", "role": "banner", "box": [0.1, 0.1, 0.3, 0.2]}]}}'},
)
case('page readings: not an object', 'error', DOCS, files={'work/typed/quiz_reads.json': '[1, 2]'})
case('page readings: entry not an object', 'error', DOCS, files={'work/typed/quiz_reads.json': '{"1": "text"}'})

# ---- question documents
PROSE = [
    'Q1. Explain in your own words how the position of an equilibrium depends on the temperature of the mixture',
    'Q2. Describe an experiment that measures the rate of a reaction and say which quantities are recorded',
    'Q3. Compare the half life of a first order reaction with that of a second order reaction in a table',
    'Q4. State the assumptions behind the collision model and give one observation that supports each of them',
]
CHINESE = [
    '第一题：请说明温度变化怎样影响化学平衡的位置并举出一个工业生产中的例子',
    '第二题：请设计一个测量反应速率的实验并写出需要记录的所有物理量和它们的单位',
    '第三题：比较一级反应和二级反应的半衰期并说明它们与初始浓度之间的关系',
]


def quiz(name, expected, lines, reads=None, **how):
    """A case in which quiz.pdf has these lines and only the document scan runs."""
    files = {'quiz.pdf': document(lines, **how)}
    if reads:
        files['work/typed/quiz_reads.json'] = reads
    case(name, expected, DOCS, files=files, scanned=False)


case('document damaged', 'error', DOCS, files={'quiz.pdf': b'not a pdf'})
quiz('OCR layer', 'warn:ocr', PROSE, scan=True)
quiz('OCR layer, accepted', 'clean', PROSE, scan=True, reads='{"1": {"checked": true}}')
quiz('no space characters, clear gaps', 'clean', PROSE, gap=0.25)
quiz('no gaps between words', 'warn:spacing', PROSE, gap=0.0)
quiz('Chinese has no gaps', 'clean', CHINESE, gap=0.0, font='STSong-Light')
quiz(
    'marks reach the total',
    'clean',
    [
        'Mid-term test        MM: 8',
        'Q1 [4] Define the rate of a reaction and give its unit.',
        'Q2 [4] Define the order of a reaction and give an example.',
    ],
)
quiz(
    'marks miss the total',
    'warn:marks-total',
    [
        'Mid-term test        M.M. 10',
        'Q1 [4] Define the rate of a reaction and give its unit.',
        'Q2 [4] Define the order of a reaction and give an example.',
    ],
)
quiz(
    'question number missing',
    'warn:q-gap',
    ['Q1. Define the rate of a reaction and give its unit.', 'Q3. Define the order of a reaction and give an example.'],
)
quiz(
    'a name such as q0 is not a question',
    'clean',
    [
        'Q1. Define the charges q1 and q2 in the figure of the lecture.',
        'q0 is the charge at the origin and q2 the one on the right.',
        'Q2. Find the force between them.',
    ],
)

# ---- building
case('nothing scanned yet', 'warn:not-typed', scanned=False)
case(
    'source changed after its scan',
    'warn:typed-stale',
    files={'quiz.pdf': document(['Quiz 1 (2023) CHANGED', 'Q1 changed', 'Q2 changed'])},
)
case('output folder is the work folder', 'clean', ('build.py', 'config.py', 'work'))
case('output folder is the course folder', 'clean', ('build.py', 'config.py', '.'))
case('build twice', 'clean', BUILD, BUILD)
case('output would replace an input', 'error', ('build.py', 'config.py', '.'), add="OUTPUT_PDF = 'deck.pdf'")


class Outcomes(unittest.TestCase):
    """Runs every declared case, each in its own copy of the course."""

    def test_every_case(self):
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            plain, scanned = os.path.join(tmp, 'plain'), os.path.join(tmp, 'scanned')
            make_course(plain)
            shutil.copytree(plain, scanned)
            for step in (SLIDES, DOCS):
                self.assertEqual(run(scanned, *step).outcome, 'clean')

            def result(i):
                _, _, steps, add, swap, files, change, ready = CASES[i]
                folder = shutil.copytree(scanned if ready else plain, os.path.join(tmp, str(i)))
                config = CONFIG
                if swap:
                    assert swap[0] in config, swap[0]
                    config = config.replace(*swap)
                put(folder, 'config.py', config + '\n' + add + '\n')
                for name, content in files.items():
                    put(folder, name, content)
                if change:
                    change(folder)
                return [run(folder, *step) for step in steps][-1]

            with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
                results = list(pool.map(result, range(len(CASES))))
        for (name, expected, *_), got in zip(CASES, results):
            with self.subTest(name):
                self.assertTrue(
                    got.matches(expected), f'{name}: expected {expected}, got {got.outcome}\n{got.output[-1500:]}'
                )


if __name__ == '__main__':
    unittest.main()
