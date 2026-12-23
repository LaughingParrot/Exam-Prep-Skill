"""Masking of personal data in text that somebody may publish, such as a feedback report.

mask() is careful in one direction: it would rather hide a harmless number than show a personal one. It cannot know a
name or a course title, so its caller passes those as private words, and the person reads the result before posting it.
"""

import getpass
import re

_FOLDER = r'[^\\/\n"\'<>|*?:]'
_DOCUMENT = r'\.(?:pdf|pptx?|docx?|xlsx?|png|jpe?g|heic|txt|csv|zip)\b'
# (what is hidden, pattern, replacement), applied in this order
PATTERNS = [
    ('key', re.compile(r'\b(?:sk|pk|rk|gh[a-z]|github_pat|xox[a-z]|AKIA)[-_]?[A-Za-z0-9_-]{16,}'), '[key]'),
    ('e-mail', re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'), '[e-mail]'),
    ('link', re.compile(r'\b(?:https?|file)://[^\s<>()"\']+'), '[link]'),
    # a folder's name may hold spaces; the last part of a path ends at a space, unless a file extension follows
    (
        'path',
        re.compile(
            rf'(?:\b[A-Za-z]:|\\\\[\w.-]+)[\\/](?:{_FOLDER}+[\\/])*(?:{_FOLDER}*?{_DOCUMENT}|[^\s\\/"\'<>|]*)', re.I
        ),
        '[path]',
    ),
    (
        'path',
        re.compile(rf'(?<![\w.:/])(?:~|\.\.?)?/(?:[\w.+@-]+/)+(?:[\w .+@-]*?{_DOCUMENT}|[\w.+@-]*)', re.I),
        '[path]',
    ),
    ('file', re.compile(rf'(?<![\w/])[\w()+-]+{_DOCUMENT}', re.I), '[file]'),
    ('phone', re.compile(r'(?<![\w.])\+?\d[\d ()-]{8,}\d(?!\w)'), '[number]'),
    ('ID', re.compile(r'\b(?=\w*[A-Za-z])(?=(?:\w*\d){5})\w{7,}\b'), '[id]'),
    ('ID', re.compile(r'(?<![\w.])\d{6,}(?![\w.])'), '[number]'),
]
COMMON_ACCOUNTS = {'root', 'user', 'admin', 'runner', 'sandbox', 'ubuntu', 'claude', 'home', 'student', 'guest'}


def _account():
    """The name of this computer's account, or '' when it says nothing about a person."""
    try:
        name = getpass.getuser()
    except (KeyError, OSError, ImportError):
        return ''
    return name if len(name) > 2 and name.casefold() not in COMMON_ACCOUNTS else ''


def mask(text, private=()):
    """The text with keys, addresses, links, folders, document names, phone numbers and ID-like numbers replaced by
    placeholders, and with every private word (a name, a course, an institute) and the account name replaced too."""
    for _, pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    for word in sorted(filter(None, [*map(str.strip, private), _account()]), key=len, reverse=True):
        text = re.sub(rf'(?<!\w){re.escape(word)}(?!\w)', '[private]', text, flags=re.I)
    return text
