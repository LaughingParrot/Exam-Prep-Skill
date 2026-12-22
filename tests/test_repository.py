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

from fixture import ROOT, SCRIPTS, SKILL, make_course, put, run

MODULES = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(SCRIPTS, '*.py'))}
TEXT = ('.py', '.md', '.txt', '.json', '.yml', '.sh', '')


def read(path):
    """The text of a file."""
    with open(path, encoding='utf-8') as f:
        return f.read()


def tracked():
    """Every file of the repository, as git sees it; every file of the skill when there is no git."""
    try:
        out = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8')
        files = [os.path.join(ROOT, f) for f in out.split('\0') if f]
    except (OSError, subprocess.CalledProcessError):
        files = glob.glob(os.path.join(SKILL, '**', '*'), recursive=True)
    return [f for f in files if os.path.isfile(f)]


class Code(unittest.TestCase):
    """The scripts."""

    def test_everything_has_a_docstring(self):
        missing = []
        for path in list(MODULES.values()) + glob.glob(os.path.join(ROOT, 'examples', '*.py')):
            tree = ast.parse(read(path))
            nodes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            for owner in nodes:
                functions = [n for n in owner.body if isinstance(n, ast.FunctionDef)]
                missing += [f'{os.path.basename(path)}: {getattr(n, "name", "module")}' for n in [owner] + functions if not ast.get_docstring(n)]
        self.assertEqual(missing, [])

    def test_imports_have_no_cycles(self):
        uses = {}
        for name, path in MODULES.items():
            tree = ast.parse(read(path))
            found = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            uses[name] = found & set(MODULES)
        while uses:
            ready = [m for m, needs in uses.items() if not needs & set(uses)]
            self.assertTrue(ready, f'import cycle among {sorted(uses)}')
            for m in ready:
                del uses[m]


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
        for page in (os.path.join(ROOT, 'README.md'), os.path.join(SKILL, 'references', 'architecture.md')):
            text = read(page)
            for name in MODULES:
                with self.subTest(f'{name}.py in {os.path.basename(page)}'):
                    self.assertIn(f'{name}.py', text)

    def test_module_table_is_in_import_order(self):
        """In architecture.md every module stands below the ones it imports."""
        table = read(os.path.join(SKILL, 'references', 'architecture.md')).split('## Data flow')[0]
        order = re.findall(r'(?m)^\| `(\w+)\.py`', table)
        self.assertEqual(sorted(order), sorted(MODULES))
        for name in order:
            for used in re.findall(r'(?m)^(?:from|import) (\w+)', read(MODULES[name])):
                if used in MODULES:
                    with self.subTest(f'{name} uses {used}'):
                        self.assertLess(order.index(used), order.index(name))

    def test_no_module_that_is_gone(self):
        known = set(MODULES) | {'config', 'checks', 'build_all', 'make_inputs', 'test_outcomes', 'test_units', 'test_repository', 'fixture'}
        for page in self.PAGES:
            for name in re.findall(r'\b([a-z_]+)\.py\b', read(page)):
                with self.subTest(f'{name}.py in {os.path.relpath(page, ROOT)}'):
                    self.assertIn(name, known)

    def test_code_names_exist(self):
        """`module.name` in architecture.md names something the module defines."""
        text = read(os.path.join(SKILL, 'references', 'architecture.md'))
        for module, name in set(re.findall(r'`([a-z]+)\.(\w+)', text)):
            if module in MODULES and name not in ('py', 'json'):
                with self.subTest(f'{module}.{name}'):
                    self.assertRegex(read(MODULES[module]), rf'(?m)^(?:def|class) {name}\b|^{name}\b.*=')

    def test_every_finding_code_is_listed(self):
        text = read(os.path.join(SKILL, 'references', 'readings.md'))
        for name in ('verify', 'build'):
            for code in set(re.findall(r"""\(?'(?:error|warn)', [^,]+, '([a-z-]+)'""", read(MODULES[name]))):
                with self.subTest(code):
                    self.assertIn(f'`{code}`', text)


class Privacy(unittest.TestCase):
    """No file names a person's computer, account or address."""

    PERSONAL = {'a folder of somebody\'s computer': r'(?i)\b[a-z]:[\\/]+(?:users|code|documents|home)\b|/home/\w+|/Users/\w+',
                'an e-mail address': r'[\w.+-]+@(?!users\.noreply\.github\.com)[\w-]+\.[a-z]{2,}(?:\.[a-z]{2,})*'}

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
                self.assertNotIn(os.path.basename(tmp), text, 'build.json must not say where the files are on this computer')
                records.append(json.loads(text))
            self.assertEqual(records[0]['products'], records[1]['products'])
            self.assertEqual(records[0]['inputs'], records[1]['inputs'])


if __name__ == '__main__':
    unittest.main()
