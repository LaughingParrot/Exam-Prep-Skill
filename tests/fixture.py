"""A small course, generated on the fly, and the helpers the tests run it with. Nothing here needs a font, a file or a
network.

make_course(folder)  writes deck.pdf (8 slides, 2 chapters), quiz.pdf, quiz_key.pdf and config.py
document(lines)      the bytes of a one-page PDF, with the oddities real documents have (no space characters, an OCR
                     layer)
run(folder, script)  runs build.py or scan.py in a folder, as the skill does, and returns a Result
"""

import io
import os
import re
import subprocess
import sys

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'skills', 'exam-prep-slides')
SCRIPTS = os.path.join(SKILL, 'scripts')
PAGE = (720, 540)

CONFIG = r'''
import os, sys
sys.path.insert(0, os.environ['SKILL_SCRIPTS'])
from plan import *

SLIDES = 'deck.pdf'
source('q23', 'quiz.pdf', 'exam', title='Quiz 1', date='2023', key='quiz_key.pdf')
topic('eq', 'Equilibrium constant', slides=(1, 4))
topic('kin', 'First-order kinetics', slides=(5, 8))
question('eq', [At('q23', 'Q1', 1, marks=4)],
         [T('Write K<sub>c</sub> for N<sub>2</sub> + 3H<sub>2</sub> ⇌ 2NH<sub>3</sub>.')],
         [T(r'$K_c = \frac{[\mathrm{NH_3}]^{2}}{[\mathrm{N_2}][\mathrm{H_2}]^{3}}$')], answer=Key('q23', [1]))
question('kin', [At('q23', 'Q2', 1, marks=4)], [T('Give the rate law of a first-order reaction.')],
         [T(r'$-\frac{d[A]}{dt} = k[A]$')], answer=Key('q23', [1]))
'''


def make_deck(path):
    """Eight slides with a title and three bullets each; bookmarks at slides 1 and 5."""
    c = canvas.Canvas(path, pagesize=PAGE)
    for n in range(1, 9):
        chapter = 'Equilibrium' if n < 5 else 'Kinetics'
        if n in (1, 5):
            c.bookmarkPage(chapter)
            c.addOutlineEntry(chapter, chapter)
        c.setFont('Helvetica-Bold', 30)
        c.drawString(50, 470, f'{chapter} part {(n - 1) % 4 + 1}')
        c.setFont('Helvetica', 18)
        for i, line in enumerate(('Definition', 'Worked example', 'Common mistake')):
            c.drawString(60, 390 - 40 * i, f'• {line} {n} in {chapter}')
        c.showPage()
    c.save()


def document(lines, gap=None, font='Helvetica', scan=False):
    """The bytes of a one-page PDF. gap=None writes each line as one string; a number (in em) draws it glyph by glyph
    with that gap between words and no space characters, as LaTeX output often is. scan=True puts a full-page picture
    under the text, as a scan with an OCR layer has."""
    if font != 'Helvetica' and font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(font))
    buf, size = io.BytesIO(), 10
    c = canvas.Canvas(buf)
    if scan:
        c.drawImage(ImageReader(Image.effect_noise((300, 420), 30).convert('RGB')), 0, 0, *c._pagesize)
    c.setFont(font, size)
    for i, line in enumerate(lines):
        x, y = 50, 790 - 16 * i
        if gap is None:
            c.drawString(x, y, line)
            continue
        for word in line.split(' '):
            for ch in word:
                c.drawString(x, y, ch)
                x += pdfmetrics.stringWidth(ch, font, size)
            x += gap * size
    c.save()
    return buf.getvalue()


def make_course(folder):
    """Write the course into folder (created if needed)."""
    os.makedirs(folder, exist_ok=True)
    make_deck(os.path.join(folder, 'deck.pdf'))
    put(
        folder,
        'quiz.pdf',
        document(
            [
                'Quiz 1 (2023)',
                'Q1 Write Kc for N2 + 3H2 = 2NH3. (4 marks)',
                'Q2 Give the rate law of a first-order reaction. (4 marks)',
            ]
        ),
    )
    put(folder, 'quiz_key.pdf', document(['Quiz 1 key', '1. Kc = [NH3]^2 / ([N2][H2]^3)', '2. -d[A]/dt = k[A]']))
    put(folder, 'config.py', CONFIG)


def put(folder, name, content):
    """Write a text or binary file into folder, making its subfolders."""
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(content if isinstance(content, bytes) else content.encode('utf-8'))


def rewrite_deck(folder, change):
    """Pass deck.pdf through change(writer), for example to add a page or a password."""
    path = os.path.join(folder, 'deck.pdf')
    w = PdfWriter()
    w.append(PdfReader(path))
    change(w)
    w.write(path)


class Result:
    """What a script did: its exit code, its output, and the outcome in one word.
    'clean'            STATUS: CLEAN                'error'      a UserError
    'warn:<codes>'     NOT FINISHED, with these codes            'traceback'  a bug"""

    def __init__(self, code, output):
        self.code, self.output = code, output

    @property
    def outcome(self):
        if 'Traceback' in self.output:
            return 'traceback'
        if self.code == 2:
            return 'error'
        if 'STATUS: NOT FINISHED' in self.output:
            return 'warn:' + ','.join(sorted(set(re.findall(r'^\s+(?:warn|error)\s+\S+\s+(\S+)', self.output, re.M))))
        return 'clean' if 'STATUS: CLEAN' in self.output else 'other'

    def matches(self, expected):
        """True if this is the expected outcome; 'warn:a' also matches when there are other warnings beside a.
        'x or y' is for what depends on the machine, such as its fonts."""
        if ' or ' in expected:
            return any(self.matches(one) for one in expected.split(' or '))
        if expected.startswith('warn:'):
            return self.outcome.startswith('warn:') and set(expected[5:].split(',')) <= set(self.outcome[5:].split(','))
        return self.outcome == expected


def run(folder, script, *args, **environment):
    """Run a script of the skill in folder; extra keyword arguments are environment variables."""
    env = dict(os.environ, SKILL_SCRIPTS=SCRIPTS, PYTHONDONTWRITEBYTECODE='1', **environment)
    p = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args], cwd=folder, capture_output=True, env=env, timeout=300
    )
    return Result(p.returncode, (p.stdout + p.stderr).decode('utf-8', 'replace'))
