"""What must stay true of the repository itself: documented, layered, general, private, reproducible."""

import ast
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

import pdfplumber
from openpyxl import load_workbook
from PIL import ImageChops
from pypdf import Transformation
from pypdf.generic import RectangleObject

from fixture import CONFIG, ROOT, SCRIPTS, SKILL, make_course, put, rewrite_deck, run

PACKAGE = os.path.join(SCRIPTS, 'examprep')
# 'core/files' -> its path; the command lines and the facade stand beside the package: 'scan', 'plan' ...
MODULES = {
    os.path.relpath(p, PACKAGE if p.startswith(PACKAGE) else SCRIPTS).replace(os.sep, '/')[:-3]: p
    for p in glob.glob(os.path.join(SCRIPTS, '**', '*.py'), recursive=True)
    if os.path.basename(p) != '__init__.py'
}
TEXT = ('.py', '.md', '.txt', '.json', '.yml', '.sh', '')


def read(path):
    """The text of a file."""
    with open(path, encoding='utf-8') as f:
        return f.read()


def tracked():
    """Every file of the repository, as git sees it; every file of the skill when there is no git."""
    try:
        out = subprocess.run(
            ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode('utf-8')
        files = [os.path.join(ROOT, f) for f in out.split('\0') if f]
    except (OSError, subprocess.CalledProcessError):
        files = glob.glob(os.path.join(SKILL, '**', '*'), recursive=True)
    return [f for f in files if os.path.isfile(f)]


def imported(path):
    """The modules of the skill that a script imports, as names in MODULES."""
    found = set()
    for node in ast.walk(ast.parse(read(path))):
        if isinstance(node, ast.ImportFrom) and (node.module or '').startswith('examprep'):
            module = '/'.join(node.module.split('.')[1:])
            found |= {module} | {f'{module}/{a.name}' for a in node.names}
    return found & set(MODULES)


class Code(unittest.TestCase):
    """The scripts."""

    def test_everything_has_a_docstring(self):
        missing = []
        for path in list(MODULES.values()) + glob.glob(os.path.join(ROOT, 'examples', '*.py')):
            tree = ast.parse(read(path))
            nodes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            for owner in nodes:
                functions = [n for n in owner.body if isinstance(n, ast.FunctionDef)]
                missing += [
                    f'{os.path.basename(path)}: {getattr(n, "name", "module")}'
                    for n in [owner] + functions
                    if not ast.get_docstring(n)
                ]
        self.assertEqual(missing, [])

    def test_imports_have_no_cycles(self):
        uses = {name: imported(path) for name, path in MODULES.items()}
        while uses:
            ready = [m for m, needs in uses.items() if not needs & set(uses)]
            self.assertTrue(ready, f'import cycle among {sorted(uses)}')
            for m in ready:
                del uses[m]

    def test_core_stands_alone(self):
        """The foundations use nothing of the packages built on them, and only output/ knows the whole pipeline."""
        for name, path in MODULES.items():
            used = {m.split('/')[0] for m in imported(path)}
            with self.subTest(name):
                if name.startswith('core/'):
                    self.assertLessEqual(used, {'core'})
                elif not name.startswith('output/') and name != 'build':
                    self.assertNotIn('output', used)


class Documents(unittest.TestCase):
    """The instructions and READMEs."""

    PAGES = [p for p in tracked() if p.endswith('.md')]

    def test_links_open(self):
        for page in self.PAGES:
            for target in re.findall(r'\]\((?!https?:|#|<)([^)#\s]+)', read(page)):
                with self.subTest(f'{os.path.relpath(page, ROOT)} -> {target}'):
                    from urllib.parse import unquote

                    self.assertTrue(os.path.exists(os.path.join(os.path.dirname(page), unquote(target))))

    def test_every_module_is_described(self):
        text = read(os.path.join(SKILL, 'references', 'architecture.md'))
        for name in MODULES:
            with self.subTest(name):
                self.assertIn(f'{name}.py', text)

    def test_module_table_is_in_import_order(self):
        """In architecture.md every module stands below the ones it imports."""
        table = read(os.path.join(SKILL, 'references', 'architecture.md')).split('## Data flow')[0]
        order = re.findall(r'(?m)^\| `([\w/]+)\.py`', table)
        self.assertEqual(sorted(order), sorted(MODULES))
        for name in order:
            for used in imported(MODULES[name]):
                with self.subTest(f'{name} uses {used}'):
                    self.assertLess(order.index(used), order.index(name))

    def test_no_module_that_is_gone(self):
        known = {os.path.basename(m) for m in MODULES} | {
            'config',
            'checks',
            'build_all',
            'make_inputs',
            'test_outcomes',
            'test_units',
            'test_repository',
            'test_automation',
            'check_patch',
            'fixture',
        }
        for page in self.PAGES:
            for name in re.findall(r'\b([a-z_]+)\.py\b', read(page)):
                with self.subTest(f'{name}.py in {os.path.relpath(page, ROOT)}'):
                    self.assertIn(name, known)

    def test_code_names_exist(self):
        """`module.name` in architecture.md names something the module defines."""
        text = read(os.path.join(SKILL, 'references', 'architecture.md'))
        in_package = {os.path.basename(m): path for m, path in MODULES.items() if '/' in m}
        for module, name in set(re.findall(r'`([a-z_]+)\.(\w+)', text)):
            if module in in_package and name not in ('py', 'json'):
                with self.subTest(f'{module}.{name}'):
                    self.assertRegex(read(in_package[module]), rf'(?m)^(?:def|class) {name}\b|^{name}\b.*=')

    def test_every_finding_code_is_listed(self):
        text = read(os.path.join(SKILL, 'references', 'readings.md'))
        for name in ('reading/verify', 'output/checks'):
            codes = set(re.findall(r"""'(?:error|warn)',\s+[^,]+,\s+'([a-z-]+)'""", read(MODULES[name])))
            self.assertTrue(codes, name)
            for code in codes:
                with self.subTest(code):
                    self.assertIn(f'`{code}`', text)


class Privacy(unittest.TestCase):
    """No file names a person's computer, account or address."""

    PERSONAL = {
        'a folder of somebody\'s computer': r'(?i)\b[a-z]:[\\/]+(?:users|code|documents|home)\b|/home/\w+|/Users/\w+',
        'an e-mail address': r'[\w.+-]+@(?!users\.noreply\.github\.com|[\w.]*example\.)[\w-]+(?:\.[a-z]{2,})+',
    }

    def test_text_files(self):
        for path in tracked():
            if os.path.splitext(path)[1] in TEXT and os.path.abspath(path) != os.path.abspath(__file__):
                text = read(path)
                for what, pattern in self.PERSONAL.items():
                    with self.subTest(f'{what} in {os.path.relpath(path, ROOT)}'):
                        self.assertEqual([m.group() for m in re.finditer(pattern, text)], [])


class Products(unittest.TestCase):
    """What a build leaves behind."""

    def test_same_inputs_same_bytes_in_any_folder(self):
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            first, second = os.path.join(tmp, 'one'), os.path.join(tmp, 'other place')
            make_course(first)
            shutil.copytree(first, second)
            records = []
            for folder in (first, second):
                run(folder, 'scan.py', 'slides', 'deck.pdf', 'work')
                run(folder, 'scan.py', 'docs', 'work', 'quiz.pdf', 'quiz_key.pdf')
                put(folder, 'work/typed/quiz_reads.json', '{"1": {"checked": true}}')
                self.assertEqual(run(folder, 'build.py', 'config.py', 'out').outcome, 'clean')
                text = read(os.path.join(folder, 'out', 'build.json'))
                self.assertNotIn('\\', text, 'paths are written the same way on every system')
                self.assertNotIn(
                    os.path.basename(tmp), text, 'build.json must not say where the files are on this computer'
                )
                records.append(json.loads(text))
            self.assertEqual(records[0]['products'], records[1]['products'])
            self.assertEqual(records[0]['inputs'], records[1]['inputs'])

    def build(self, folder, change):
        """Build the course in folder with change(CONFIG) as its config.py. Returns (build.json as text, the
        workbook)."""
        make_course(folder)
        put(folder, 'config.py', change(CONFIG))
        run(folder, 'scan.py', 'slides', 'deck.pdf', 'work')
        result = run(folder, 'build.py', 'config.py', 'out')
        self.assertIn(result.outcome, ('clean', 'warn:not-typed'), result.output)
        return read(os.path.join(folder, 'out', 'build.json')), load_workbook(
            os.path.join(folder, 'out', 'Question index.xlsx')
        )

    def test_products_do_not_say_where_the_files_are(self):
        """Not even when config.py names a source by its full path and a warning is about the work folder."""
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            quiz = os.path.join(tmp, 'quiz.pdf').replace(os.sep, '/')
            record, book = self.build(tmp, lambda c: c.replace("'quiz.pdf'", repr(quiz)))
            self.assertIn('not-typed', record)
            cells = [str(cell.value) for sheet in book for row in sheet.iter_rows() for cell in row]
            for text in [record] + cells:
                self.assertNotIn(os.path.basename(tmp), text)

    def test_index_with_awkward_chapter_titles(self):
        """Two chapters with one title are counted apart; a title is text, not a formula, and gives a sheet name Excel
        accepts."""
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            twice, odd = os.path.join(tmp, 'twice'), os.path.join(tmp, 'odd')
            _, book = self.build(twice, lambda c: c + "CHAPTERS = [('Summary', 1), ('Summary', 5)]\n")
            rows = list(book['Chapters'].iter_rows(min_row=2, max_row=3, values_only=True))
            self.assertEqual([r[0] for r in rows], ['Summary', 'Summary (slide 5)'])
            self.assertEqual(sum(r[4] for r in rows), 1)
            _, book = self.build(odd, lambda c: c + "CHAPTERS = [('=1+1', 1), ('History', 5)]\n")
            self.assertEqual(book['Chapters']['A2'].data_type, 's')
            self.assertNotIn('history', [name.casefold() for name in book.sheetnames])

    def test_order_weights_tags_and_chapters(self):
        """The month decides between two papers of a year, the gap in years decides the weight, a slide that only
        carries an untaught topic is not KEY, and slides before the first chapter are counted."""
        more = """
source('may', 'quiz.pdf', 'exam', name='May', date='May 2023')
source('old', 'quiz.pdf', 'exam', name='Old', date='2014')
source('sheet', 'quiz.pdf', 'tutorial', name='Sheet')
source('deck', 'deck.pdf', 'slides', name='Deck')
topic('extra', 'Untaught', anchor=8)
question('extra', [At('q23', 'Q5', 1, marks=9), At('may', 'Q5', 1, marks=9)], [T('x')], [T('y')], by='ai')
CHAPTERS = [('Late', 3), ('Kinetics', 5)]
"""
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            _, book = self.build(
                tmp,
                lambda c: (
                    c.replace("date='2023'", "date='March 2023'").replace('slides=(5, 8)', 'slides=(5, 6)') + more
                ),
            )
            weight = {r[0]: r[7] for r in book['Sources'].iter_rows(values_only=True)}
            self.assertEqual([weight[s] for s in ('may', 'q23', 'old', 'sheet', 'deck')], [3, 3, 1, 1, 1])
            self.assertEqual(
                [r[0] for r in book['Sources'].iter_rows(min_row=2, max_row=3, values_only=True)], ['may', 'q23']
            )
            chapters = [(r[0], r[1], r[9]) for r in book['Chapters'].iter_rows(min_row=2, max_row=4, values_only=True)]
            self.assertEqual(
                chapters,
                [('Slides 1-2', '1-2', '2 / 0 / 0'), ('Late', '3-4', '2 / 0 / 0'), ('Kinetics', '5-8', '2 / 2 / 0')],
            )

    def test_turned_and_offset_pages(self):
        """A slide stored turned or offset gets its tag in the corner a reader sees and its note beside its target, as
        any other."""

        def store_otherwise(w):
            for i, (angle, matrix) in enumerate(
                (
                    (90, (0, 1, -1, 0, 540, 0)),
                    (180, (-1, 0, 0, -1, 720, 540)),
                    (270, (0, -1, 1, 0, 0, 720)),
                    (0, (1, 0, 0, 1, 90, -40)),
                ),
                1,
            ):
                page = w.pages[i]
                page.add_transformation(Transformation(matrix))
                page.mediabox = RectangleObject(
                    (0, 0, 540, 720) if angle % 180 else (90, -40, 810, 500) if not angle else (0, 0, 720, 540)
                )
                page.cropbox = page.mediabox
                page.rotate(angle)

        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            looks = []
            for name, change in (('plain', None), ('stored', store_otherwise)):
                folder = os.path.join(tmp, name)
                make_course(folder)
                if change:
                    rewrite_deck(folder, change)
                notes = ''.join(f"\nannotate({n}, 'Worked example', 'a note')" for n in range(2, 6))
                put(folder, 'config.py', CONFIG + notes)
                run(folder, 'scan.py', 'slides', 'deck.pdf', 'work')
                run(folder, 'build.py', 'config.py', 'out')
                with pdfplumber.open(os.path.join(folder, 'out', 'Study slides.pdf')) as doc:
                    looks.append([page.to_image(resolution=36).original.convert('L') for page in doc.pages])
            self.assertEqual(len(looks[0]), len(looks[1]))
            for number, (plain, stored) in enumerate(zip(*looks), 1):
                with self.subTest(f'page {number}'):
                    self.assertEqual(plain.size, stored.size)
                    different = sum(ImageChops.difference(plain, stored).histogram()[90:])
                    self.assertLess(different, 0.004 * plain.width * plain.height)

    def test_formulas_can_be_searched(self):
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            self.build(tmp, str)
            with pdfplumber.open(os.path.join(tmp, 'out', 'Study slides.pdf')) as doc:
                self.assertIn(
                    'frac{d[A]}{dt}', ''.join((page.extract_text() or '') for page in doc.pages).replace(' ', '')
                )


if __name__ == '__main__':
    unittest.main()
