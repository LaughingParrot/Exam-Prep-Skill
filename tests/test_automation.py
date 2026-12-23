"""The road from feedback to a pull request: the guard of the automatic fixes, the issue forms, and the feedback
link."""

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from fixture import ROOT, SCRIPTS, put, run

GITHUB = os.path.join(ROOT, '.github')
GUARD = os.path.join(GITHUB, 'scripts', 'check_patch.py')
spec = importlib.util.spec_from_file_location('check_patch', GUARD)
check_patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_patch)
SCRIPT = 'skills/exam-prep-slides/scripts/scan.py'


def read(*parts):
    """The text of a file under .github."""
    with open(os.path.join(GITHUB, *parts), encoding='utf-8') as f:
        return f.read()


class Guard(unittest.TestCase):
    """check_patch.py: what a proposal may change."""

    def refused(self, path, mode='100644', status='M', line='+x = 1'):
        """The problems of a change of one file."""
        return check_patch.problems(f':100644 {mode} 0000000 0000000 {status}\0{path}\0', line)

    def test_allowed(self):
        for path in (SCRIPT, 'tests/test_units.py', 'README.md', 'CHANGELOG.md'):
            with self.subTest(path):
                self.assertEqual(self.refused(path), [])

    def test_refused(self):
        for name, change in {
            'a workflow': dict(path='.github/workflows/ci.yml'),
            'the packaging script': dict(path='package.sh'),
            'a file beside the folder': dict(path='skills/exam-prep-slides-2/x.py'),
            'a way out of the folder': dict(path='tests/../package.sh'),
            'a file that is neither code nor text': dict(path='tests/data.bin'),
            'a link': dict(path=SCRIPT, mode='120000'),
            'an executable': dict(path=SCRIPT, mode='100755'),
            'a deleted test': dict(path='tests/test_units.py', mode='000000', status='D'),
            'a key': dict(path=SCRIPT, line='+k = "sk-' + 'ant-api03-abcdefgh"'),
            'a very large change': dict(path=SCRIPT, line='\n'.join(['+x'] * (check_patch.MAX_LINES + 1))),
        }.items():
            with self.subTest(name):
                self.assertEqual(len(self.refused(**change)), 1)

    def test_a_refused_patch_leaves_nothing(self):
        """End to end in a repository of its own: a good patch is applied, a bad one is undone."""
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as repo:

            def git(*args):
                identity = ('-c', 'user.name=test', '-c', 'user.email=test@example.org')
                return subprocess.run(['git', *identity, *args], cwd=repo, check=True, capture_output=True).stdout

            git('init', '-q')
            git('config', 'core.autocrlf', 'false')
            put(repo, SCRIPT, 'a = 1\n')
            put(repo, 'package.sh', 'a\n')
            git('add', '-A')
            git('commit', '-qm', 'start')
            for path, code in ((SCRIPT, 0), ('package.sh', 1)):
                put(repo, path, 'b = 2\n')
                put(repo, '.git/change.patch', git('diff'))
                git('checkout', '-q', '--', '.')
                p = subprocess.run([sys.executable, GUARD, 'apply', '.git/change.patch'], cwd=repo, capture_output=True)
                self.assertEqual(p.returncode, code, p.stderr)
                self.assertEqual(bool(git('status', '--porcelain')), code == 0)
                git('reset', '-q', '--hard')

    def test_summary_is_harmless(self):
        text = check_patch.quoted('Fixes #12, thanks @someone ![x](https://example.org/a.png) <img src=x>')
        for bad in ('#12', '@', '![', 'http', '<'):
            self.assertNotIn(bad, text)
        self.assertNotIn('ghp_', check_patch.quoted('token ghp_' + 'a1B2' * 9))


class Feedback(unittest.TestCase):
    """feedback.py, the issue forms and the workflow name the same things."""

    def test_the_link_fills_the_form(self):
        with tempfile.TemporaryDirectory(prefix='exam-prep-tests-') as tmp:
            record = '{"counts": {"slides": 8}, "report": {"findings": [{"level": "warn", "code": "glyphs"}]}}'
            put(tmp, 'build.json', record)
            for kind in ('bug', 'improvement'):
                texts = {'--title': 'Table of Jane Doe', '--what': 'see exam.pdf', '--expected': 'e', '--steps': 's'}
                args = [x for pair in texts.items() for x in pair]
                options = ['--where', 'Claude', '--private', 'Jane Doe', '--build', 'build.json']
                result = run(tmp, 'feedback.py', kind, *args, *options)
                self.assertEqual(result.code, 0, result.output)
                query = parse_qs(urlsplit(re.search(r'https://github\S+', result.output)[0]).query)
                self.assertEqual(query['title'], ['Table of [private]'])
                self.assertEqual(query['what'], ['see [file]'])
                self.assertIn('warn glyphs x1', query['diagnostics'][0])
                form = read('ISSUE_TEMPLATE', query['template'][0])
                ids = set(re.findall(r'(?m)^    id: (\w+)', form))
                self.assertLessEqual(set(query) - {'template', 'title'}, ids)

    def test_the_forms_start_the_workflow(self):
        workflow = read('workflows', 'feedback-fix.yml')
        for form in ('bug.yml', 'improvement.yml'):
            label = re.search(r'(?m)^labels: \[(\w+)\]', read('ISSUE_TEMPLATE', form))[1]
            self.assertIn(f"'{label}'", workflow)

    def test_feedback_sends_nothing(self):
        with open(os.path.join(SCRIPTS, 'feedback.py'), encoding='utf-8') as f:
            self.assertNotRegex(f.read(), r'urlopen|requests|http\.client|socket|webbrowser|subprocess')


class Workflows(unittest.TestCase):
    """Rules every workflow keeps."""

    def test_actions_are_pinned(self):
        folder = os.path.join(GITHUB, 'workflows')
        for name in os.listdir(folder):
            for action in re.findall(r'uses: (\S+)', read('workflows', name)):
                with self.subTest(f'{name}: {action}'):
                    self.assertRegex(action, r'@[0-9a-f]{40}$|^docker://\S+:[\d.]+$')

    def test_the_key_and_the_strangers_code_are_apart(self):
        """Only the job without a shell has the AI key, and only jobs that never run the change can write."""
        jobs = dict(
            re.findall(
                (
                    r'(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|'
                    r'\Z)'
                ),
                read('workflows', 'feedback-fix.yml').split('\njobs:\n')[1],
            )
        )
        self.assertEqual(set(jobs), {'gate', 'propose', 'verify', 'publish', 'report'})
        for name, job in jobs.items():
            with self.subTest(name):
                self.assertEqual('anthropic_api_key:' in job, name == 'propose')
                self.assertEqual('unittest' in job, name == 'verify')
                self.assertEqual('contents: write' in job, name == 'publish')
        self.assertNotIn('secrets.', jobs['verify'] + jobs['publish'] + jobs['report'])
        self.assertRegex(jobs['propose'], r'--disallowedTools "Bash,WebFetch,WebSearch')


if __name__ == '__main__':
    unittest.main()
