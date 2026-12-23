"""feedback.py: turn what a person said about a finished kit into a GitHub issue they can post.

usage:  python3 feedback.py bug|improvement --title TEXT --what TEXT [--expected TEXT] [--steps TEXT] [--where TEXT]
                            [--private WORD ...] [--build OUT/build.json]

It prints the report as text and a link that opens the repository's issue form with the report filled in. It sends
nothing: the person opens the link, reads the report and presses the button, or leaves it.
Personal data is masked first (examprep/core/privacy.py). --private names words only the person knows to be private:
their name, their course, their institute. From build.json only counts and warning codes are taken, never a file name or
a message.
"""

import argparse
import platform
from urllib.parse import urlencode

from examprep.core.errors import cli
from examprep.core.files import load_json
from examprep.core.privacy import mask

NEW_ISSUE = 'https://github.com/LaughingParrot/Exam-Prep-Skill/issues/new'
FORMS = {'bug': 'bug.yml', 'improvement': 'improvement.yml'}
FIELDS = {  # field id in the issue forms (.github/ISSUE_TEMPLATE) -> its heading in the text
    'what': 'What happened, or what could be better',
    'expected': 'What would have been right',
    'steps': 'How to see it',
    'where': 'Where the skill ran',
    'diagnostics': 'Diagnostics',
}
FIELD_MAX = 1200  # characters of one field in the link: browsers and GitHub refuse very long addresses


def diagnostics(build_json):
    """What a maintainer needs to know about the run, as text without names: the system, the counts of the build and how
    often each finding occurred."""
    lines = [f'Python {platform.python_version()} on {platform.system()}']
    if build_json:
        record = load_json(build_json, 'build record')
        counts = record.get('counts', {})
        lines.append('counts: ' + ', '.join(f'{name} {n}' for name, n in counts.items() if isinstance(n, int)))
        codes = [f'{f["level"]} {f["code"]}' for f in record.get('report', {}).get('findings', [])]
        lines.append('findings: ' + (', '.join(f'{c} x{codes.count(c)}' for c in sorted(set(codes))) or 'none'))
    return '\n'.join(lines)


def report(a):
    """The masked report: (title, {field id: text}), leaving out fields that were not given."""
    given = dict(what=a.what, expected=a.expected, steps=a.steps, where=a.where)
    fields = {name: mask(text, a.private) for name, text in given.items() if text}
    return mask(a.title, a.private), dict(fields, diagnostics=diagnostics(a.build))


def link(kind, title, fields):
    """The address of the issue form with the report filled in."""
    short = {k: v if len(v) <= FIELD_MAX else v[:FIELD_MAX] + ' [...]' for k, v in fields.items()}
    return f'{NEW_ISSUE}?{urlencode(dict(template=FORMS[kind], title=title[:120], **short))}'


def main():
    """Parse the command line and print the report and its link."""
    ap = argparse.ArgumentParser(
        description='Prepare a masked GitHub issue from feedback (see the top of feedback.py).'
    )
    ap.add_argument('kind', choices=sorted(FORMS))
    ap.add_argument('--title', required=True, help='one line, without names')
    ap.add_argument('--what', required=True, help='what went wrong or could be better')
    ap.add_argument('--expected', help='what would have been right')
    ap.add_argument('--steps', help='how to see it: the kind of slide or question, a small invented example')
    ap.add_argument('--where', help='Claude, Claude Code, ChatGPT, Gemini ...')
    ap.add_argument('--private', nargs='*', default=[], help='words to mask: names, the course, the institute')
    ap.add_argument('--build', help='the build.json of the kit, for counts and warning codes')
    a = ap.parse_args()
    title, fields = report(a)
    print(f'TITLE: {title}\n')
    for name, text in fields.items():
        print(f'### {FIELDS[name]}\n{text}\n')
    print(
        f'LINK (opens a filled-in form; nothing is sent until the person submits it):\n{link(a.kind, title, fields)}\n'
    )
    print('Read the report before posting it: masking cannot recognise every name.')


if __name__ == '__main__':
    cli(main)
