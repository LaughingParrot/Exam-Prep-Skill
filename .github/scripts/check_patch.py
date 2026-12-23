"""The guard of the automatic fixes: what a proposal made from a stranger's issue may contain (feedback-fix.yml).

usage:  python3 check_patch.py apply CHANGE.patch    apply the patch to the index and the files, or refuse it as a whole
        python3 check_patch.py text  SUMMARY.md      print the summary so that it is safe to post in a comment

It imports nothing from the repository on purpose: it runs in a job that may write to the repository, and the patch can
change every module outside .github/.
"""

import pathlib
import re
import subprocess
import sys

FOLDERS = ('skills/exam-prep-slides/', 'tests/')
FILES = ('README.md', 'CHANGELOG.md')
ENDINGS = ('.py', '.md')
MAX_LINES = 1500  # added and removed lines: more cannot be reviewed with care
SECRET = re.compile(
    r'\b(?:sk-ant-|gh[a-z]_|github_pat_|xox[a-z]-|AKIA)[A-Za-z0-9_-]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY'
    r'|(?<![A-Za-z0-9+/=_-])(?=[A-Za-z0-9+/_-]*\d)(?=[A-Za-z0-9+/_-]*[a-z])(?=[A-Za-z0-9+/_-]*[A-Z])[A-Za-z0-9+/_-]{60,}'
)


def git(*args):
    """The output of a git command."""
    return subprocess.run(['git', *args], check=True, capture_output=True, encoding='utf-8').stdout


def problems(raw, diff):
    """Why a change is refused, as a list; empty when it is allowed.
    raw   `git diff --cached --raw -z --no-renames`: the mode, status and path of every changed file
    diff  `git diff --cached --no-renames`: the change itself"""
    out, fields = [], raw.split('\0')
    for meta, path in zip(fields[::2], fields[1::2], strict=False):
        _, new_mode, _, _, status = meta.split(' ')
        if not (path.startswith(FOLDERS) or path in FILES) or '..' in path.split('/'):
            out.append(f'{path}: outside the files a proposal may change')
        elif not path.endswith(ENDINGS):
            out.append(f'{path}: only {" and ".join(ENDINGS)} files may change')
        elif status != 'D' and new_mode != '100644':
            out.append(f'{path}: not a plain file (mode {new_mode})')
        elif status == 'D' and path.startswith('tests/'):
            out.append(f'{path}: a proposal may not delete tests')
    changed = [line for line in diff.splitlines() if line[:1] in '+-' and line[:3] not in ('+++', '---')]
    if len(changed) > MAX_LINES:
        out.append(f'{len(changed)} changed lines, at most {MAX_LINES} are accepted')
    if any(SECRET.search(line) for line in changed if line.startswith('+')):
        out.append('an added line looks like a key or a token')
    return out


def apply(path):
    """Apply a patch to the index and the working tree; undo it and stop when it holds something that is not allowed."""
    git('apply', '--index', '--', path)
    found = problems(git('diff', '--cached', '--raw', '-z', '--no-renames'), git('diff', '--cached', '--no-renames'))
    if found:
        git('reset', '--hard', '-q')
        sys.exit('The proposal is refused:\n' + '\n'.join(f'  {p}' for p in found))


def quoted(text):
    """A text by the AI as a Markdown quote that can notify nobody, close no issue, and hold no HTML, picture or key."""
    if SECRET.search(text):
        return '> (The summary is withheld: it holds something that looks like a key.)'
    text = text.replace('<', '&lt;').replace('![', '[').replace('@', '(at)')
    text = re.sub(r'#(?=\d)', 'no. ', text)
    text = re.sub(r'https?://\S+', '(link removed)', text)
    return '\n'.join(f'> {line}'.rstrip() for line in text.strip().splitlines()) or '> (No summary was written.)'


def main():
    """Run the command given on the command line."""
    command, path = sys.argv[1:]
    if command == 'apply':
        apply(path)
    elif command == 'text':
        print(quoted(pathlib.Path(path).read_text(encoding='utf-8', errors='replace')))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
