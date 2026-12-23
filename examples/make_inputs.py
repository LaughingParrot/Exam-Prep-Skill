"""Make the input PDFs of every example: the lecture slides and the question documents.

    python examples/make_inputs.py

All content is original and written for these examples. Decks use the PDF standard fonts; the Chinese example needs a
CJK font installed on the machine (Microsoft YaHei, SimHei or Noto Sans CJK), and the scanned pages are drawn with
Pillow. The outputs are then made by build_all.py.
"""

import io
import os
import sys

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HERE = os.path.dirname(os.path.abspath(__file__))
CJK_CANDIDATES = [
    'C:/Windows/Fonts/msyh.ttc',
    'C:/Windows/Fonts/simhei.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
    '/System/Library/Fonts/PingFang.ttc',
]
SCAN_FONT_CANDIDATES = [
    'C:/Windows/Fonts/segoepr.ttf',
    'C:/Windows/Fonts/arial.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
]


def _first(paths):
    """The first of these paths that exists, or None."""
    return next((p for p in paths if os.path.exists(p)), None)


def _stix():
    """Register matplotlib's STIX font, which has the maths symbols the PDF fonts lack, and return its name."""
    if 'STIX' not in pdfmetrics.getRegisteredFontNames():
        import matplotlib

        pdfmetrics.registerFont(
            TTFont(
                'STIX',
                os.path.join(os.path.dirname(matplotlib.__file__), 'mpl-data', 'fonts', 'ttf', 'STIXGeneral.ttf'),
            )
        )
    return 'STIX'


def _runs(text, font):
    """Cut text into runs: what the font can draw, and the rest in STIX (a standard font draws only Windows-1252)."""
    if font not in pdfmetrics.standardFonts:
        return [(font, text)]
    out = []
    for ch in text:
        try:
            ch.encode('cp1252')
            f = font
        except UnicodeEncodeError:
            f = _stix()
        if out and out[-1][0] == f:
            out[-1][1] += ch
        else:
            out.append([f, ch])
    return out


def say(c, x, y, text, font, size, align='l'):
    """Draw one line at baseline y, each character in a font that has it; align l or c (centred on x)."""
    runs = _runs(text, font)
    w = sum(pdfmetrics.stringWidth(t, f, size) for f, t in runs)
    x -= w / 2 if align == 'c' else 0
    for f, t in runs:
        c.setFont(f, size)
        c.drawString(x, y, t)
        x += pdfmetrics.stringWidth(t, f, size)


def cjk_font():
    """Register a Chinese font of this machine and return its name; stop with a message when there is none."""
    if 'CJK' not in pdfmetrics.getRegisteredFontNames():
        path = _first(CJK_CANDIDATES)
        if not path:
            sys.exit('the Chinese example needs a CJK font: install Noto Sans CJK, or skip that example')
        pdfmetrics.registerFont(TTFont('CJK', path, subfontIndex=0))
    return 'CJK'


# ---------------------------------------------------------------------------------------------------- slides


def deck(path, slides, style, bookmarks=None):
    """slides: dicts with
      cover=title, sub=subtitle              a title slide
      t=title, b=[bullet | ('2', sub-bullet)], eq=[formula lines], table=[[cells]], boxes=[(label, x, y)], arrows=[(i,
      j)], text=[plain lines], pic=True (drawn as a picture: no text layer)
    style: size, bg, band (colour, height), tfont, tsize, tcolor, title_on_band, font, size_body, body, bullet, bcolor,
           footer, accent"""
    W, H = style['size']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = canvas.Canvas(path, pagesize=(W, H))
    c.setTitle(os.path.basename(path))
    for n, s in enumerate(slides, 1):
        if s.get('pic'):
            c.drawImage(ImageReader(_picture_slide(s, style)), 0, 0, W, H)
        else:
            _slide(c, s, style, n)
        c.showPage()
    c.save()
    if bookmarks:
        w = PdfWriter()
        w.append(PdfReader(path))
        parents = {}
        for title, page, level in bookmarks:
            parents[level] = w.add_outline_item(
                title=title, page_number=page - 1, parent=parents.get(level - 1) if level else None
            )
        with open(path, 'wb') as f:
            w.write(f)


def _slide(c, s, st, n):
    """Draw slide n from its description s (see deck) in the style st."""
    W, H = st['size']
    if s.get('photo'):  # a full-bleed photograph behind white text, as section slides often are
        c.drawImage(ImageReader(_photo(W, H)), 0, 0, W, H)
        st = dict(st, bg=None, band=None, tcolor='#FFFFFF', body='#FFFFFF', bcolor='#FFFFFF', footer_ink='#E0E0E0')
    if st.get('bg'):
        c.setFillColor(HexColor(st['bg']))
        c.rect(0, 0, W, H, stroke=0, fill=1)
    band, bh = st.get('band') or (None, 0)
    if s.get('cover'):
        c.setFillColor(HexColor(band or st['tcolor']))
        c.rect(0, H * 0.38, W, H * 0.26, stroke=0, fill=1)
        c.setFillColor(HexColor('#FFFFFF'))
        say(c, W / 2, H * 0.52, s['cover'], st['tfont'], st['tsize'] * 1.25, 'c')
        c.setFillColor(HexColor(st['body']))
        say(c, W / 2, H * 0.28, s.get('sub', ''), st['font'], st['size_body'], 'c')
        return
    if band:
        c.setFillColor(HexColor(band))
        c.rect(0, H - bh, W, bh, stroke=0, fill=1)
    c.setFillColor(HexColor('#FFFFFF' if st.get('title_on_band') else st['tcolor']))
    say(
        c,
        st.get('margin', 40),
        H - (bh * 0.62 if st.get('title_on_band') else bh + st['tsize'] + 18),
        s['t'],
        st['tfont'],
        st['tsize'],
    )
    x, y = st.get('margin', 40) + 6, H - bh - st['tsize'] - 70
    fs = st['size_body']
    for b in s.get('b', []):
        lvl, text = (1, b[1]) if isinstance(b, tuple) else (0, b)
        bx = x + 26 * lvl
        c.setFillColor(HexColor(st['bcolor']))
        c.setFont(st.get('bullet_font', st['font']), fs * (0.8 if lvl else 1))
        c.drawString(bx, y, st['bullet'][lvl])
        c.setFillColor(HexColor(st['body']))
        say(c, bx + fs * 1.1, y, text, st['font'], fs * (0.9 if lvl else 1))
        y -= fs * 1.75
    for line in s.get('text', []):
        c.setFillColor(HexColor(st['body']))
        say(c, x, y, line, st['font'], fs)
        y -= fs * 1.6
    for line in s.get('eq', []):
        c.setFillColor(HexColor(st['body']))
        say(c, W / 2, y - 4, line, st.get('eqfont', 'Times-Italic'), fs + 2, 'c')
        y -= fs * 2
    if s.get('table'):
        y = _table(c, s['table'], x, y - 6, W - 2 * x, st)
    if s.get('boxes'):
        pts = []
        for label, bxf, byf in s['boxes']:
            bx, by = x + bxf * (W - 2 * x), y - byf * (y - 60)
            c.setFillColor(HexColor(st.get('box_fill', '#FFFFFF')))
            c.setStrokeColor(HexColor(st['bcolor']))
            c.setLineWidth(1.4)
            c.roundRect(bx - 70, by - 18, 140, 36, 8, stroke=1, fill=1)
            c.setFillColor(HexColor(st.get('box_ink', st['body'])))
            say(c, bx, by - 5, label, st['font'], fs * 0.8, 'c')
            pts.append((bx, by))
        c.setStrokeColor(HexColor(st['bcolor']))
        for i, j in s.get('arrows', []):
            (x1, y1), (x2, y2) = pts[i], pts[j]
            c.line(
                x1 + (70 if x2 > x1 + 70 else -70 if x2 < x1 - 70 else 0),
                y1 - (18 if y2 < y1 - 18 else -18 if y2 > y1 + 18 else 0),
                x2 - (70 if x2 > x1 + 70 else -70 if x2 < x1 - 70 else 0),
                y2 + (18 if y2 < y1 - 18 else -18 if y2 > y1 + 18 else 0),
            )
    if st.get('footer'):
        c.setFillColor(HexColor(st.get('footer_ink', '#7F7F7F')))
        c.setFont(st['font'], 9)
        c.drawString(st.get('margin', 40), 16, st['footer'])
        c.drawRightString(W - st.get('margin', 40), 16, str(n))


def _table(c, rows, x, y, w, st):
    """Draw a table centred in width w with its top at y: the first row is the header, in the style's accent colour."""
    fs, rh = st['size_body'] * 0.8, st['size_body'] * 1.6
    ws = [
        max(sum(pdfmetrics.stringWidth(t, f, fs) for f, t in _runs(str(r[i]), st['font'])) for r in rows) + 24
        for i in range(len(rows[0]))
    ]
    x0 = x + (w - sum(ws)) / 2
    for r, row in enumerate(rows):
        if r == 0:
            c.setFillColor(HexColor(st.get('accent', st['bcolor'])))
            c.rect(x0, y - rh, sum(ws), rh, stroke=0, fill=1)
        for i, v in enumerate(row):
            cx = x0 + sum(ws[:i])
            c.setStrokeColor(HexColor('#808080'))
            c.setLineWidth(0.6)
            c.rect(cx, y - rh, ws[i], rh, stroke=1, fill=0)
            c.setFillColor(HexColor('#FFFFFF' if r == 0 else st['body']))
            say(c, cx + ws[i] / 2, y - rh + rh * 0.32, str(v), st['font'], fs, 'c')
        y -= rh
    return y - 12


def _photo(W, H):
    """A stand-in for a sepia photograph: a dark vignette over grain."""
    w, h = int(W), int(H)
    grain = Image.effect_noise((w, h), 40).convert('L')
    shade = Image.radial_gradient('L').resize((w, h))
    img = Image.merge(
        'RGB', [Image.blend(grain, shade, 0.6).point(lambda v, k=k: int(v * k)) for k in (0.55, 0.42, 0.30)]
    )
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=80)
    buf.seek(0)
    return buf


def _pil_font(size, path=None):
    """A Pillow font at this size: the given file, else a common one, else the built-in one."""
    p = path or _first(['C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'])
    return ImageFont.truetype(p, size) if p else ImageFont.load_default()


def _picture_slide(s, st):
    """A slide exported as a picture: title, bullets and a drawing, with no text layer."""
    W, H = st['size']
    k = 2
    im = Image.new('RGB', (int(W * k), int(H * k)), st.get('bg') or '#FFFFFF')
    d = ImageDraw.Draw(im)
    band, bh = st.get('band') or (None, 0)
    if band:
        d.rectangle([0, 0, W * k, bh * k], fill=band)
    d.text((40 * k, (bh + 22) * k), s['t'], fill=st['tcolor'], font=_pil_font(int(st['tsize'] * k)))
    y = (bh + 90) * k
    for b in s.get('b', []):
        d.text((50 * k, y), '•  ' + b, fill=st['body'], font=_pil_font(int(st['size_body'] * k)))
        y += st['size_body'] * 1.8 * k
    if s.get('drawing') == 'chloroplast':
        cx, cy = W * 0.62 * k, H * 0.66 * k
        d.ellipse([cx - 190 * k, cy - 95 * k, cx + 190 * k, cy + 95 * k], outline='#7CC576', width=5 * k)
        for i in range(5):
            gx = cx - 140 * k + i * 65 * k
            for j in range(4):
                d.rounded_rectangle(
                    [gx, cy - 40 * k + j * 18 * k, gx + 45 * k, cy - 28 * k + j * 18 * k], radius=5 * k, fill='#3E8E41'
                )
        f = _pil_font(int(12 * k))
        d.text((cx - 60 * k, cy + 100 * k), 'thylakoid stacks (grana)', fill=st['body'], font=f)
        d.text((cx + 130 * k, cy - 120 * k), 'stroma', fill=st['body'], font=f)
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------------------------------- question
# documents


def document(path, pages, font='Helvetica', size=11):
    """pages: lists of lines; a line starting with '# ' is a bold heading. ('SCAN', lines) draws the page as a
    handwritten scan."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = canvas.Canvas(path, pagesize=(595, 842))
    bold = {'Helvetica': 'Helvetica-Bold', 'Times-Roman': 'Times-Bold'}.get(font, font)
    for page in pages:
        if isinstance(page, tuple) and page[0] == 'SCAN':
            c.drawImage(ImageReader(_scan(page[1])), 0, 0, 595, 842)
        else:
            y = 790
            for line in page:
                head = line.startswith('# ')
                say(
                    c,
                    297 if head else 56,
                    y,
                    line[2:] if head else line,
                    bold if head else font,
                    size + (3 if head else 0),
                    'c' if head else 'l',
                )
                y -= (size + 9) if head else (size + 7)
        c.showPage()
    c.save()


def _scan(lines):
    """A page of handwriting on lined paper, as a phone scan would look."""
    k = 2
    im = Image.new('RGB', (595 * k, 842 * k), '#F4F1E8')
    d = ImageDraw.Draw(im)
    for yy in range(120 * k, 820 * k, 28 * k):
        d.line([40 * k, yy, 560 * k, yy], fill='#C9D6E8', width=k)
    f = _pil_font(15 * k, _first(SCAN_FONT_CANDIDATES))
    y = 96 * k
    for line in lines:
        d.text((58 * k, y), line, fill='#1E2A5A', font=f)
        y += 28 * k
    buf = io.BytesIO()
    im.convert('L').save(buf, 'PNG')
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------------------------------- the examples


def mathematics():
    """Calculus: a deck with nested bookmarks, two exams, a tutorial, a handwritten key and a book scan."""
    d = os.path.join(HERE, 'mathematics-calculus')
    st = dict(
        size=(720, 540),
        band=('#1F3864', 60),
        title_on_band=True,
        tfont='Helvetica-Bold',
        tsize=26,
        tcolor='#1F3864',
        font='Helvetica',
        size_body=19,
        body='#222222',
        bullet=('•', '–'),
        bcolor='#1F3864',
        footer='MATH 101 · Calculus I',
        accent='#1F3864',
    )
    slides = [
        dict(cover='Calculus I', sub='Limits · Derivatives · Integrals'),
        dict(
            t='Course outline',
            b=[
                'Limits and continuity',
                'Derivatives and their rules',
                'Integration techniques',
                'Grading: 2 quizzes, mid-term, final',
            ],
        ),
        dict(
            t='What is a limit?',
            b=[
                'f(x) approaches L as x approaches a',
                ('2', 'written lim f(x) = L as x -> a'),
                'The value at a itself does not matter',
            ],
        ),
        dict(
            t='A famous limit',
            eq=['lim (sin x) / x = 1  as  x -> 0'],
            b=['Proved with the squeeze theorem', 'Used for the derivative of sin x'],
        ),
        dict(
            t='The derivative',
            eq=["f'(x) = lim [f(x+h) - f(x)] / h  as  h -> 0"],
            b=['Slope of the tangent line', 'Instantaneous rate of change'],
        ),
        dict(
            t='Rules of differentiation',
            table=[
                ['Rule', 'Function', 'Derivative'],
                ['Power', 'x^n', 'n x^(n-1)'],
                ['Product', 'u v', "u'v + u v'"],
                ['Chain', 'f(g(x))', "f'(g(x)) g'(x)"],
            ],
        ),
        dict(
            t='Chain rule in practice',
            b=[
                'Differentiate the outer function',
                'Keep the inner function unchanged',
                'Multiply by the derivative of the inner one',
            ],
        ),
        dict(
            t='Integration by parts',
            eq=['∫ u dv = u v − ∫ v du'],
            b=['Choose u to simplify when differentiated', 'LIATE: Log, Inverse trig, Algebraic, Trig, Exp'],
        ),
        dict(t='Definite integrals', b=['Area under a curve between a and b', 'Fundamental theorem: F(b) − F(a)']),
        dict(
            t='Summary',
            b=['Limits define derivatives', 'Chain rule for compositions', 'Parts for products of functions'],
        ),
        dict(t='Questions?', b=['Office hours: Tuesday 3-5 pm']),
    ]
    bm = [
        ('Introduction', 1, 0),
        ('Limits', 3, 0),
        ('Derivatives', 5, 0),
        ('Chain rule', 7, 1),
        ('Integrals', 8, 0),
        ('Wrap-up', 10, 0),
    ]
    deck(os.path.join(d, 'slides.pdf'), slides, st, bm)
    document(
        os.path.join(d, 'final_2024.pdf'),
        [
            [
                '# MATH 101 Calculus I - Final Examination',
                '# May 2024',
                'Time: 3 hours            Maximum marks: 40',
                '',
                'Q1. Evaluate lim (1 - cos x) / x^2 as x -> 0.                               [6 marks]',
                'Q2. Differentiate y = sin(x^2).                                             [4 marks]',
                'Q3. Find the integral of x e^x dx.                                          [10 marks]',
                'Q4. A curve is y = x^3 - 3x. Find its stationary points and classify them.  [10 marks]',
                'Q5. Evaluate the definite integral of 2x from 0 to 3.                       [10 marks]',
            ]
        ],
    )
    document(
        os.path.join(d, 'final_2024_solutions.pdf'),
        [
            [
                '# Final Examination May 2024 - Solutions',
                '',
                '1. 1 - cos x = 2 sin^2(x/2), so the limit is 2 (1/4) = 1/2.',
                '2. dy/dx = cos(x^2) . 2x = 2x cos(x^2).',
                '3. u = x, dv = e^x dx: x e^x - e^x + C.',
                "4. y' = 3x^2 - 3 = 0 at x = 1, -1. y'' = 6x: x = 1 minimum (y = -2), x = -1 maximum (y = 2).",
                '5. [x^2] from 0 to 3 = 9.',
            ]
        ],
    )
    document(
        os.path.join(d, 'midterm_2023.pdf'),
        [
            [
                '# MATH 101 Mid-Term Test',
                '# October 2023',
                'Answer all questions.            Total: 20 marks',
                '',
                '1. Differentiate y = sin(x^2).                       (4)',
                '2. State and use the product rule to differentiate x^2 ln x.   (6)',
                '3. Evaluate lim sin(3x)/x as x -> 0.                (5)',
                '4. Find dy/dx if y = (3x + 1)^5.                    (5)',
            ]
        ],
    )
    document(
        os.path.join(d, 'midterm_2023_key.pdf'),
        [
            (
                'SCAN',
                ['Mid-Term Oct 2023 - answer key', '', '1)  2x cos(x^2)', '2)  2x ln x + x', '3)  3', '4)  5(3x+1)^4'],
            ),
        ],
    )
    document(
        os.path.join(d, 'tutorial_sheet_3.pdf'),
        [
            [
                '# Tutorial Sheet 3: Derivatives',
                '',
                '1. Differentiate y = sin(x^2).',
                '2. Differentiate y = e^(3x) cos x.',
                '',
                'Solutions',
                '1. 2x cos(x^2)',
                '2. e^(3x)(3 cos x - sin x)',
            ]
        ],
    )
    document(
        os.path.join(d, 'scan_0042.pdf'),
        [
            [
                '# Exercises 5.6',
                '',
                '12. Use integration by parts to find the integral of x e^x dx.',
                '13. Find the integral of ln x dx.',
                '',
                'Answers',
                '12. (x - 1) e^x + C',
                '13. x ln x - x + C',
            ]
        ],
        font='Times-Roman',
    )


def physics():
    """Mechanics: a 16:9 deck without bookmarks, a test and a phone photo of a problem sheet."""
    d = os.path.join(HERE, 'physics-newtons-laws')
    st = dict(
        size=(960, 540),
        band=('#0B6E4F', 8),
        tfont='Helvetica-Bold',
        tsize=32,
        tcolor='#0B6E4F',
        font='Helvetica',
        size_body=20,
        body='#1A1A1A',
        bullet=('▪', '◦'),
        bullet_font='Helvetica',
        bcolor='#0B6E4F',
        footer='PHY 110 Mechanics',
        accent='#0B6E4F',
        margin=50,
    )
    st['bullet'] = ('-', '·')
    slides = [
        dict(cover="Newton's Laws of Motion", sub='PHY 110 Mechanics · Week 4'),
        dict(
            t='First law: inertia',
            b=[
                'A body stays at rest or in uniform motion',
                'unless a net external force acts on it',
                'Inertial frames of reference',
            ],
        ),
        dict(
            t='Second law',
            eq=['F = m a'],
            b=['Net force equals mass times acceleration', 'Unit of force: newton (1 N = 1 kg m/s²)'],
        ),
        dict(t='Third law', b=['Forces come in equal and opposite pairs', 'The pair acts on different bodies']),
        dict(
            t='Free-body diagrams',
            boxes=[
                ('weight mg', 0.5, 0.95),
                ('block', 0.5, 0.45),
                ('normal N', 0.5, 0.0),
                ('friction f', 0.12, 0.45),
                ('applied F', 0.88, 0.45),
            ],
            arrows=[(1, 0), (1, 2), (1, 3), (1, 4)],
        ),
        dict(
            t='Inclined planes',
            b=['Resolve weight: mg sin θ along, mg cos θ normal', 'Friction f = μ N opposes motion'],
            eq=['a = g (sin θ − μ cos θ)'],
        ),
        dict(
            t='Connected bodies',
            b=['Atwood machine: two masses over a pulley', 'Same tension along a light string'],
            eq=['a = (m1 − m2) g / (m1 + m2)'],
        ),
        dict(t='Lab safety and submission rules', b=['Lab coats are required', 'Reports due one week after the lab']),
    ]
    deck(os.path.join(d, 'slides.pdf'), slides, st)  # exported without bookmarks: chapters come from CHAPTERS
    document(
        os.path.join(d, 'quiz_2025.pdf'),
        [
            [
                '# PHY 110 Quiz 2',
                '# 12 February 2025',
                'Total 15 marks',
                '',
                'Q1 A 2 kg block is pushed by 10 N on a frictionless floor. Find its acceleration. [3]',
                'Q2 A 5 kg block slides down a 30° incline with μ = 0.2. Find its acceleration (g = 9.8). [6]',
                'Q3 Masses of 3 kg and 1 kg hang over a light pulley. Find the acceleration and the tension. [6]',
            ]
        ],
    )
    document(
        os.path.join(d, 'quiz_2025_answers.pdf'),
        [
            [
                '# Quiz 2 answers',
                'Q1 a = F/m = 5 m/s^2',
                'Q2 a = 9.8 (0.5 - 0.2 x 0.866) = 3.2 m/s^2',
                'Q3 a = 2g/4 = 4.9 m/s^2; T = 14.7 N',
            ]
        ],
    )
    document(
        os.path.join(d, 'IMG_2211.pdf'),
        [
            (
                'SCAN',
                [
                    'Problem sheet 4 (Newton\'s laws)',
                    '',
                    '1. Why do you lurch forward when a bus brakes?',
                    '   Name the law.',
                    '2. A 2 kg block is pushed by 10 N on a frictionless',
                    '   floor. Find its acceleration.',
                    '',
                    'Answers',
                    '1. Inertia - first law.',
                    '2. 5 m/s^2',
                ],
            )
        ],
    )


def economics():
    """Economics: a deck with symbol-font bullets, a choice paper and a book excerpt."""
    d = os.path.join(HERE, 'economics-supply-and-demand')
    st = dict(
        size=(720, 540),
        band=('#8C1C13', 70),
        title_on_band=True,
        tfont='Helvetica-Bold',
        tsize=28,
        tcolor='#8C1C13',
        font='Helvetica',
        size_body=18,
        body='#2B2B2B',
        bullet=('■', '□'),
        bullet_font='ZapfDingbats',
        bcolor='#8C1C13',
        footer='ECON 100 Principles of Economics',
        accent='#8C1C13',
    )
    st['bullet'] = ('n', 'o')
    slides = [
        dict(cover='Supply and Demand', sub='ECON 100 · Lecture 3'),
        dict(t='Outline', b=['Demand and supply curves', 'Market equilibrium', 'Elasticity', 'Consumer surplus']),
        dict(t='The law of demand', b=['Quantity demanded falls as price rises', 'Demand curve slopes downward']),
        dict(t='The law of supply', b=['Quantity supplied rises as price rises', 'Supply curve slopes upward']),
        dict(
            t='Market equilibrium',
            b=['Demand equals supply', 'Solve Qd = Qs for the price'],
            eq=['Qd = a − bP,   Qs = c + dP'],
        ),
        dict(
            t='Price elasticity of demand',
            eq=['e = (% change in Q) / (% change in P)'],
            b=['|e| > 1 elastic, |e| < 1 inelastic', 'Midpoint method avoids base bias'],
        ),
        dict(
            t='Elasticity and revenue',
            table=[
                ['Demand', 'Price up', 'Revenue'],
                ['Elastic', 'Q falls a lot', 'Falls'],
                ['Inelastic', 'Q falls a little', 'Rises'],
                ['Unit elastic', 'Q falls equally', 'Unchanged'],
            ],
        ),
        dict(t='Consumer surplus', b=['Willingness to pay minus price paid', 'Area under demand, above the price']),
        dict(t='Recap', b=['Equilibrium where curves cross', 'Elasticity drives revenue changes']),
    ]
    bm = [('Demand and supply', 1, 0), ('Equilibrium', 5, 0), ('Elasticity', 6, 0), ('Welfare', 8, 0)]
    deck(os.path.join(d, 'slides.pdf'), slides, st, bm)
    document(
        os.path.join(d, 'econ_final_2023.pdf'),
        [
            [
                '# ECON 100 Final Examination',
                '# December 2023',
                'Answer ANY THREE questions. Each question carries 10 marks. Total: 30',
                '',
                'Q1. Demand is Qd = 100 - 2P and supply is Qs = 20 + 2P. Find the equilibrium price and quantity. (10)',
                'Q2. The price of tea rises from Rs 40 to Rs 50 and sales fall from 1000 to 900 cups.',
                (
                    '    Find the price elasticity of demand by the midpoint method and say whether demand is elastic. '
                    '(10)'
                ),
                'Q3. Complete the table showing how revenue changes when price rises, for each type of demand. (10)',
                'Q4. With the demand in Q1, find the consumer surplus at the equilibrium. (10)',
            ]
        ],
    )
    document(
        os.path.join(d, 'econ_final_2023_key.pdf'),
        [
            [
                '# Final Examination December 2023 - Marking key',
                'Q1. 100 - 2P = 20 + 2P gives P = 20, Q = 60.  [4 for setting up, 6 for solving]',
                'Q2. %dQ = -100/950 = -10.53%; %dP = 10/45 = 22.22%; e = -0.47. Inelastic.',
                'Q3. Elastic: revenue falls. Inelastic: revenue rises. Unit elastic: unchanged.',
                'Q4. Choke price 50. CS = 1/2 x 60 x (50 - 20) = 900.',
            ]
        ],
    )
    document(
        os.path.join(d, 'textbook_ch4.pdf'),
        [
            [
                '# Chapter 4 Problems',
                '',
                '4.3 Demand is Qd = 100 - 2P and supply is Qs = 20 + 2P. Find the equilibrium.',
                '4.8 Explain why a fall in the price of an inelastic good lowers revenue.',
                '',
                '# Answers to selected problems',
                '4.3 P = 20, Q = 60',
            ]
        ],
    )


def biology():
    """Biology: a dark deck with a slide that is only a picture, and a quiz with multiple choice."""
    d = os.path.join(HERE, 'biology-photosynthesis')
    st = dict(
        size=(960, 540),
        bg='#0F1A14',
        band=('#2E7D32', 6),
        tfont='Helvetica-Bold',
        tsize=34,
        tcolor='#A5D6A7',
        font='Helvetica',
        size_body=21,
        body='#F1F1F1',
        bullet=('•', '–'),
        bcolor='#A5D6A7',
        footer='BIO 120 Plant Biology',
        footer_ink='#9E9E9E',
        accent='#2E7D32',
        box_fill='#1E3326',
        box_ink='#F1F1F1',
        margin=56,
    )
    slides = [
        dict(cover='Photosynthesis', sub='BIO 120 · How plants capture light'),
        dict(
            t='The overall equation',
            eq=['6 CO2 + 6 H2O  →  C6H12O6 + 6 O2'],
            b=['Light energy becomes chemical energy', 'Takes place in chloroplasts'],
        ),
        dict(
            t='Inside a chloroplast',
            b=['Thylakoids hold chlorophyll', 'Stroma is where the Calvin cycle runs'],
            pic=True,
            drawing='chloroplast',
        ),
        dict(
            t='Light-dependent reactions',
            b=['Water is split: oxygen is released', 'ATP and NADPH are made', 'Happen in the thylakoid membrane'],
        ),
        dict(
            t='The Calvin cycle',
            boxes=[('CO2 fixation', 0.5, 0.0), ('Reduction', 0.85, 0.55), ('Regeneration', 0.15, 0.55)],
            arrows=[(0, 1), (1, 2), (2, 0)],
            b=[],
        ),
        dict(t='Limiting factors', b=['Light intensity', 'CO₂ concentration', 'Temperature']),
        dict(t='Further reading', b=['Campbell Biology, chapter 10']),
    ]
    st_pic = dict(st)
    deck(os.path.join(d, 'slides.pdf'), slides, st_pic, [('Overview', 1, 0), ('Reactions', 4, 0), ('Factors', 6, 0)])
    document(
        os.path.join(d, 'bio_quiz_2024.pdf'),
        [
            [
                '# BIO 120 Quiz 1',
                '# March 2024',
                'Total: 12 marks',
                '',
                '1. Write the balanced overall equation of photosynthesis.                      [2]',
                '2. Where in the chloroplast do the light-dependent reactions take place?',
                '   (a) stroma   (b) thylakoid membrane   (c) cytoplasm   (d) nucleus             [1]',
                '3. Draw and label the three stages of the Calvin cycle.                        [5]',
                '4. Name two products of the light-dependent reactions used in the Calvin cycle. [2]',
                '5. State two factors that limit the rate of photosynthesis.                    [2]',
            ]
        ],
    )
    document(
        os.path.join(d, 'bio_quiz_2024_answers.pdf'),
        [
            [
                '# Quiz 1 answers',
                '1. 6CO2 + 6H2O -> C6H12O6 + 6O2',
                '2. (b) thylakoid membrane',
                '3. Fixation -> reduction -> regeneration of RuBP',
                '4. ATP and NADPH',
                '5. Light intensity, CO2 concentration (or temperature)',
            ]
        ],
    )


def history():
    """History: a serif deck with a photo slide, an essay paper and a marking scheme."""
    d = os.path.join(HERE, 'history-first-world-war')
    st = dict(
        size=(720, 540),
        bg='#FBF7EE',
        band=('#5B3A29', 4),
        tfont='Times-Bold',
        tsize=30,
        tcolor='#5B3A29',
        font='Times-Roman',
        size_body=20,
        body='#2A2118',
        bullet=('•', '–'),
        bcolor='#5B3A29',
        footer='HIST 210 Europe 1870-1919',
        accent='#5B3A29',
    )
    slides = [
        dict(cover='The Origins of the First World War', sub='HIST 210 · Lecture 7'),
        dict(t='Contents', b=['Long-term causes (MAIN)', 'The July Crisis, 1914', 'Historiography']),
        dict(
            t='Militarism',
            b=[
                'Arms race on land and at sea',
                'Anglo-German naval rivalry after 1898',
                'War plans: the Schlieffen Plan',
            ],
        ),
        dict(
            t='Alliances',
            table=[
                ['Bloc', 'Members', 'Formed'],
                ['Triple Alliance', 'Germany, Austria-Hungary, Italy', '1882'],
                ['Triple Entente', 'France, Russia, Britain', '1907'],
            ],
        ),
        dict(
            t='Imperialism and nationalism',
            b=[
                'Rivalry over colonies: Morocco crises 1905, 1911',
                'Pan-Slavism and Serbian nationalism in the Balkans',
            ],
        ),
        dict(
            t='The July Crisis',
            b=[
                '28 June: assassination of Franz Ferdinand',
                '23 July: Austrian ultimatum to Serbia',
                '28 July: Austria declares war',
                '4 August: Britain enters',
            ],
        ),
        dict(
            t='Historiography',
            b=['Fischer (1961): German war aims', 'Clark (2012): The Sleepwalkers, shared responsibility'],
            photo=True,
        ),
        dict(t='References', b=['Joll, The Origins of the First World War', 'Clark, The Sleepwalkers']),
    ]
    bm = [
        ('Introduction', 1, 0),
        ('Long-term causes', 3, 0),
        ('Militarism', 3, 1),
        ('Alliances', 4, 1),
        ('Imperialism and nationalism', 5, 1),
        ('The July Crisis', 6, 0),
        ('Historiography', 7, 0),
    ]
    deck(os.path.join(d, 'slides.pdf'), slides, st, bm)
    document(
        os.path.join(d, 'hist_exam_2022.pdf'),
        [
            [
                '# HIST 210 Examination',
                '# June 2022',
                'Answer TWO questions. Total: 50 marks',
                '',
                '1. "The alliance system made a general war inevitable." Discuss.          (25 marks)',
                '2. Explain the sequence of events of the July Crisis of 1914.             (25 marks)',
                '3. Assess the Fischer thesis on German responsibility for the war.      (25 marks)',
            ]
        ],
        font='Times-Roman',
    )
    document(
        os.path.join(d, 'hist_exam_2022_scheme.pdf'),
        [
            [
                '# Marking scheme June 2022',
                '',
                'Q1. Agree: alliances turned a Balkan crisis into a continental war (5).',
                '    Disagree: alliances were defensive; Italy stayed out in 1914 (5).',
                '    Other causes: militarism, imperial rivalry, nationalism (5). Judgement (10).',
                'Q2. 28 June assassination; 5-6 July "blank cheque"; 23 July ultimatum; 28 July war on Serbia;',
                '    30 July Russian mobilisation; 1-4 August German declarations and Belgium; Britain enters.',
            ]
        ],
        font='Times-Roman',
    )


def computing():
    """Algorithms: a 16:9 deck, an exam, and a key whose code does not run as written."""
    d = os.path.join(HERE, 'computer-science-sorting')
    st = dict(
        size=(960, 540),
        band=('#263238', 64),
        title_on_band=True,
        tfont='Helvetica-Bold',
        tsize=28,
        tcolor='#263238',
        font='Helvetica',
        size_body=19,
        body='#212121',
        bullet=('>', '-'),
        bcolor='#00897B',
        footer='CS 102 Data Structures and Algorithms',
        accent='#00897B',
        margin=48,
        eqfont='Courier',
    )
    slides = [
        dict(cover='Sorting Algorithms', sub='CS 102 · Week 6'),
        dict(t='Why sorting matters', b=['Binary search needs sorted data', 'Many algorithms sort first']),
        dict(
            t='Insertion sort',
            b=['Grow a sorted prefix one element at a time', 'Shift larger elements right'],
            eq=['for i in 1..n-1: insert a[i] into a[0..i-1]'],
        ),
        dict(
            t='Merge sort',
            b=['Divide the array in halves', 'Sort each half recursively', 'Merge the two sorted halves'],
            eq=['T(n) = 2T(n/2) + n  =>  O(n log n)'],
        ),
        dict(t='Quicksort', b=['Choose a pivot, partition around it', 'Average O(n log n), worst O(n²)']),
        dict(
            t='Comparison',
            table=[
                ['Algorithm', 'Best', 'Average', 'Worst', 'Stable'],
                ['Insertion', 'n', 'n²', 'n²', 'yes'],
                ['Merge', 'n log n', 'n log n', 'n log n', 'yes'],
                ['Quick', 'n log n', 'n log n', 'n²', 'no'],
            ],
        ),
        dict(
            t='Summary',
            b=['Insertion sort for small or nearly sorted data', 'Merge sort when stability and a guarantee matter'],
        ),
    ]
    deck(
        os.path.join(d, 'slides.pdf'),
        slides,
        st,
        [('Introduction', 1, 0), ('Simple sorts', 3, 0), ('Divide and conquer', 4, 0), ('Comparison', 6, 0)],
    )
    document(
        os.path.join(d, 'cs_midsem_2024.pdf'),
        [
            [
                '# CS 102 Mid-Semester Examination',
                '# September 2024',
                'Total: 20 marks',
                '',
                'Q1. Show each pass of insertion sort on the array [5, 2, 4, 6, 1, 3].        [6]',
                'Q2. Write insertion sort in Python.                                         [4]',
                'Q3. Solve the recurrence T(n) = 2T(n/2) + n and name an algorithm with it.  [5]',
                'Q4. Is quicksort stable? Justify with an example.                           [5]',
            ]
        ],
    )
    document(
        os.path.join(d, 'cs_midsem_2024_solutions.pdf'),
        [
            [
                '# Mid-Semester September 2024 - Solutions',
                'Q1. [2,5,4,6,1,3] [2,4,5,6,1,3] [2,4,5,6,1,3] [1,2,4,5,6,3] [1,2,3,4,5,6]',
                'Q2. def insertion_sort(a): for i in range(1, len(a)): key = a[i]; j = i - 1;',
                '    while j >= 0 and a[j] > key: a[j+1] = a[j]; j -= 1;  a[j+1] = key',
                'Q3. O(n log n) by the master theorem (case 2). Merge sort.',
            ]
        ],
        font='Courier',
        size=10,
    )


def french():
    """History in French: a deck, a paper and its corrigé."""
    d = os.path.join(HERE, 'francais-revolution-francaise')
    st = dict(
        size=(720, 540),
        band=('#002395', 10),
        tfont='Times-Bold',
        tsize=30,
        tcolor='#002395',
        font='Times-Roman',
        size_body=20,
        body='#1B1B1B',
        bullet=('•', '–'),
        bcolor='#ED2939',
        footer='HIS 105 · Histoire moderne',
        accent='#002395',
    )
    slides = [
        dict(cover='La Révolution française', sub='HIS 105 · Cours 4'),
        dict(
            t='Les causes de la Révolution',
            b=[
                'Crise financière de la monarchie',
                'Inégalités entre les trois ordres',
                'Diffusion des idées des Lumières',
            ],
        ),
        dict(
            t='1789 : l\'année décisive',
            b=[
                '5 mai : ouverture des États généraux',
                '20 juin : serment du Jeu de paume',
                '14 juillet : prise de la Bastille',
                '26 août : Déclaration des droits',
            ],
        ),
        dict(
            t='La Déclaration des droits',
            b=[
                '« Les hommes naissent et demeurent libres et égaux »',
                'Souveraineté de la nation',
                'Séparation des pouvoirs',
            ],
        ),
        dict(
            t='De la monarchie à la République',
            table=[
                ['Date', 'Événement'],
                ['1791', 'Monarchie constitutionnelle'],
                ['1792', 'Proclamation de la République'],
                ['1793', 'Exécution de Louis XVI'],
            ],
        ),
        dict(
            t='La Terreur (1793-1794)',
            b=['Comité de salut public', 'Robespierre et la loi des suspects', 'Fin : 9 thermidor an II'],
        ),
        dict(t='Bibliographie', b=['Soboul, La Révolution française']),
    ]
    deck(os.path.join(d, 'slides.pdf'), slides, st, [('Les causes', 2, 0), ('1789', 3, 0), ('La République', 5, 0)])
    document(
        os.path.join(d, 'examen_2023.pdf'),
        [
            [
                '# HIS 105 - Examen final',
                '# Juin 2023',
                'Durée : 2 heures. Barème : 20 points',
                '',
                '1. Citez trois causes de la Révolution française. (6 points)',
                '2. Classez dans l\'ordre chronologique : prise de la Bastille, serment du Jeu de paume,',
                '   ouverture des États généraux, Déclaration des droits. (6 points)',
                '3. Expliquez ce qu\'était la Terreur et pourquoi elle a pris fin. (8 points)',
            ]
        ],
        font='Times-Roman',
    )
    document(
        os.path.join(d, 'examen_2023_corrige.pdf'),
        [
            [
                '# Corrigé - Juin 2023',
                '1. Crise financière ; inégalités entre les ordres ; idées des Lumières.',
                '2. États généraux (5 mai) ; Jeu de paume (20 juin) ; Bastille (14 juillet) ; Déclaration (26 août).',
                '3. Gouvernement d\'exception (1793-1794) contre les ennemis intérieurs et extérieurs ;',
                '   fin avec la chute de Robespierre le 9 thermidor an II (27 juillet 1794).',
            ]
        ],
        font='Times-Roman',
    )


def chinese():
    """Geometry in Chinese: a deck and a paper with its answers inside."""
    d = os.path.join(HERE, 'zhongwen-pythagorean-theorem')
    f = cjk_font()
    st = dict(
        size=(960, 540),
        band=('#B71C1C', 60),
        title_on_band=True,
        tfont=f,
        tsize=30,
        tcolor='#B71C1C',
        font=f,
        size_body=22,
        body='#212121',
        bullet=('●', '○'),
        bcolor='#B71C1C',
        footer='初中数学 · 几何',
        accent='#B71C1C',
        margin=50,
        eqfont='Times-Italic',
    )
    slides = [
        dict(cover='勾股定理', sub='初中数学 · 第十七章'),
        dict(t='定理内容', b=['直角三角形两条直角边的平方和等于斜边的平方'], eq=['a² + b² = c²']),
        dict(t='常见勾股数', table=[['a', 'b', 'c'], ['3', '4', '5'], ['5', '12', '13'], ['8', '15', '17']]),
        dict(t='逆定理', b=['如果三角形三边满足 a² + b² = c²', '那么这个三角形是直角三角形']),
        dict(t='实际应用', b=['求梯子的长度', '求两点之间的距离']),
    ]
    deck(os.path.join(d, 'slides.pdf'), slides, st, [('勾股定理', 1, 0), ('逆定理与应用', 4, 0)])
    document(
        os.path.join(d, 'shiti_2024.pdf'),
        [
            [
                '# 期中考试  数学',
                '# 2024年11月',
                '满分 20 分',
                '',
                '1. 直角三角形的两条直角边分别为 6 和 8，求斜边的长。（5分）',
                '2. 三角形三边长为 9、12、15，判断它是不是直角三角形，并说明理由。（5分）',
                '3. 一架 5 米长的梯子靠在墙上，梯子底端离墙 3 米，梯子顶端离地面多高？（10分）',
                '',
                '# 参考答案',
                '1. 10',
                '2. 是，因为 81 + 144 = 225',
                '3. 4 米',
            ]
        ],
        font=f,
    )


EXAMPLES = dict(
    mathematics=mathematics,
    physics=physics,
    economics=economics,
    biology=biology,
    history=history,
    computing=computing,
    french=french,
    chinese=chinese,
)

if __name__ == '__main__':
    for name in sys.argv[1:] or EXAMPLES:
        EXAMPLES[name]()
        print('made', name)
