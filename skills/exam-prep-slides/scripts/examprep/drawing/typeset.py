r"""Type for inserted slides: fonts with automatic fallback, and LaTeX equations. Nothing is installed or shipped with
the skill.

Fonts
  Text uses the PDF standard fonts that every PDF reader has built in: Sans = Helvetica, Serif = Times, Mono = Courier,
  each with the styles -B, -I and -BI. They cover Windows-1252 (Latin letters with accents, digits, punctuation, – — €
  ...). Any other character is drawn, run by run, with the first of: ZapfDingbats for ✓ ✔ ✗ ✘; STIX General (inside
  matplotlib: Greek, Cyrillic, maths, arrows); a font already installed on the machine that has it (₹, Chinese,
  Japanese, Korean, Indic and other scripts). Characters that no font has are collected in MISSING. Characters of
  scripts that need text shaping (Arabic, Hebrew, Indic, Thai ...) are drawn as separate letters, left to right (no
  shaping, no right-to-left order); they are collected in UNSHAPED. build.py reports both.
Equations
  Text between $...$ is LaTeX, typeset with matplotlib's mathtext (a LaTeX subset; no TeX install). \$ is a literal
  dollar sign. Each equation is drawn once as a transparent PNG in a content-addressed cache and reused. Canvas writes
  its LaTeX invisibly over the picture, so a reader can search, select and copy it.

Public: Canvas, styled, family_of, style_of, width, draw, markup, literal, rise, depth, MISSING, UNSHAPED.
"""

import functools
import hashlib
import importlib.util
import os
import re
import tempfile
from collections import Counter

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from examprep.core.errors import UserError
from examprep.core.images import save_image

STANDARD = {  # family -> (regular, bold, italic, bold italic)
    'Sans': ('Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique', 'Helvetica-BoldOblique'),
    'Serif': ('Times-Roman', 'Times-Bold', 'Times-Italic', 'Times-BoldItalic'),
    'Mono': ('Courier', 'Courier-Bold', 'Courier-Oblique', 'Courier-BoldOblique'),
}
STYLES = ('', '-B', '-I', '-BI')
SYMBOL, DINGBATS = 'Sym', 'ZapfDingbats'
DINGBAT_CHARS = set('✓✔✗✘')
REMAPPED = set(
    '•'
)  # ReportLab writes • as byte 127, which copy, search and text extraction read back as junk; STIX keeps it a real •
MISSING = set()
UNSHAPED = set()
SHAPED_SCRIPTS = re.compile(
    '[\u0590-\u08ff\u0900-\u0dff\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\ufb1d-\ufdff\ufe70-\ufeff]'
)


def _one_style(name):
    """Let Paragraph use this single-style font inside <b> and <i>."""
    for bold in (0, 1):
        for italic in (0, 1):
            addMapping(name, bold, italic, name)


def _to_unicode_cmap(fontname, subset):
    """ReportLab's ToUnicode map writes a code point above U+FFFF (emoji, musical and maths alphanumeric symbols) as 5
    hex digits, which is invalid: copy, search and text extraction then fail on the whole page. This writes it as the
    UTF-16 surrogate pair that PDF requires; everything else is as in ReportLab."""

    def utf16(v):
        if v <= 0xFFFF:
            return f'{v:04X}'
        v -= 0x10000
        return f'{0xD800 + (v >> 10):04X}{0xDC00 + (v & 0x3FF):04X}'

    return '\n'.join(
        [
            '/CIDInit /ProcSet findresource begin',
            '12 dict begin',
            'begincmap',
            '/CIDSystemInfo',
            f'<< /Registry ({fontname})',
            f'/Ordering ({fontname})',
            '/Supplement 0',
            '>> def',
            f'/CMapName /{fontname} def',
            '/CMapType 2 def',
            '1 begincodespacerange',
            f'<00> <{len(subset) - 1:02X}>',
            'endcodespacerange',
            f'{len(subset)} beginbfchar',
        ]
        + [f'<{i:02X}> <{utf16(v)}>' for i, v in enumerate(subset)]
        + ['endbfchar', 'endcmap', 'CMapName currentdict /CMap defineresource pop', 'end', 'end']
    )


def _register():
    """Register the PDF standard fonts under the family names Sans, Serif and Mono, once per process."""
    if 'Sans' in pdfmetrics.getRegisteredFontNames():
        return
    from reportlab.pdfbase import ttfonts

    if hasattr(ttfonts, 'makeToUnicodeCMap'):
        ttfonts.makeToUnicodeCMap = _to_unicode_cmap
    for fam, faces in STANDARD.items():
        for suffix, face in zip(STYLES, faces):
            pdfmetrics.registerFont(pdfmetrics.Font(fam + suffix, face, 'WinAnsiEncoding'))
        for (bold, italic), suffix in zip(((0, 0), (1, 0), (0, 1), (1, 1)), STYLES):
            addMapping(fam, bold, italic, fam + suffix)
    _one_style(DINGBATS)


@functools.cache
def _symbols():
    """Code points of the symbol font (registered on first use)."""
    spec = importlib.util.find_spec('matplotlib')
    if not spec or not spec.origin:
        raise UserError(
            'characters outside the standard PDF fonts (Greek letters, arrows, maths symbols) are drawn with the STIX '
            'font that ships with matplotlib: run  pip install matplotlib'
        )
    font = TTFont(SYMBOL, os.path.join(os.path.dirname(spec.origin), 'mpl-data', 'fonts', 'ttf', 'STIXGeneral.ttf'))
    pdfmetrics.registerFont(font)
    _one_style(SYMBOL)
    return font.face.charToGlyph


def _font_for(ch, font):
    """The font that draws ch when the text font is `font`."""
    if ch not in REMAPPED:
        try:
            ch.encode('cp1252')
            return font
        except UnicodeEncodeError:
            pass
    if ch in DINGBAT_CHARS:
        return DINGBATS
    if ch in REMAPPED and importlib.util.find_spec('matplotlib') is None:
        return font
    if SHAPED_SCRIPTS.match(ch):
        UNSHAPED.add(ch)
    if ord(ch) in _symbols():
        return SYMBOL
    installed = _installed_font(ch)
    if installed:
        return installed
    MISSING.add(ch)
    return SYMBOL


@functools.cache
def _installed_fonts():
    """[[path, set of code points, registered name or None]] of the TrueType fonts on this machine, in a fixed order
    (regular faces first, the broadest first, then by file name), so a build draws a character with the same font every
    time."""
    from matplotlib import font_manager
    from matplotlib.ft2font import FT2Font

    found = []
    for path in font_manager.findSystemFonts():
        if not path.lower().endswith(('.ttf', '.ttc')):
            continue
        try:
            face = FT2Font(path)
        except Exception:  # unreadable font file
            continue
        regular = face.style_name.lower() in ('regular', 'normal', 'book', 'roman')
        cmap = set(face.get_charmap())
        found.append((not regular, -len(cmap), os.path.basename(path).lower(), path, cmap))
    return [[path, cmap, None] for *_, path, cmap in sorted(found)]


def _installed_font(ch):
    """Name of the first installed font (_installed_fonts) that has ch, registered on first use; None if there is
    none."""
    for i, entry in enumerate(_installed_fonts()):
        path, cmap, name = entry
        if ord(ch) not in cmap:
            continue
        if name is None:
            name = f'Installed{i}'
            try:
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
            except Exception:  # PostScript outlines or embedding not allowed: skip this font
                entry[1] = set()
                continue
            _one_style(name)
            entry[2] = name
        return name
    return None


def _runs(text, font):
    """[(font, text)]: the line cut into runs, each in a font that can draw it."""
    out = []
    for ch in text:
        f = _font_for(ch, font)
        if out and out[-1][0] == f:
            out[-1][1] += ch
        else:
            out.append([f, ch])
    return [(f, t) for f, t in out]


def _plain_width(text, font, size):
    """Width of a text without markup or equations, in points, each character in the font that can draw it (_runs)."""
    return sum(pdfmetrics.stringWidth(t, f, size) for f, t in _runs(text, font))


def _plain_draw(c, x, y, text, font, size):
    """Draw a text without markup or equations at baseline y, each character in the font that can draw it (_runs)."""
    for f, t in _runs(text, font):
        c.setFont(f, size)
        c.drawString(x, y, t)
        x += pdfmetrics.stringWidth(t, f, size)


def styled(family, bold=False, italic=False):
    """Font name for a family and style: styled('Serif', bold=True) -> 'Serif-B'. An unknown family is drawn as Sans."""
    family = family if family in STANDARD else 'Sans'
    return family + ('-BI' if bold and italic else '-B' if bold else '-I' if italic else '')


def family_of(pdf_font_name):
    """(family, bold, italic) for a font name found in a PDF, e.g. 'ABCDEF+TimesNewRoman-Bold' -> ('Serif', True,
    False)."""
    n = pdf_font_name.split('+')[-1].lower()
    if any(k in n for k in ('mono', 'courier', 'consola', 'code')):
        fam = 'Mono'
    elif (
        any(k in n for k in ('times', 'serif', 'cambria', 'georgia', 'garamond', 'book', 'palatino', 'minion'))
        and 'sans' not in n
    ):
        fam = 'Serif'
    else:
        fam = 'Sans'
    return fam, ('bold' in n or 'black' in n or 'heavy' in n), ('italic' in n or 'oblique' in n)


def style_of(lines):
    """(font, size, colour) of most of the text in lines (dicts with font, size, color and text, as in the slide map):
    counted by characters, so short lines (bullets, labels) do not outvote it. None when there are no lines."""
    count = Counter()
    for ln in lines:
        count[(ln['font'], ln['size'], ln['color'])] += len(ln['text'])
    return count.most_common(1)[0][0] if count else None


DPI = 400
CACHE_DIR = os.path.join(tempfile.gettempdir(), 'exam_prep_math')
MATH = re.compile(r'(?<!\\)\$(.+?)(?<!\\)\$', re.S)  # $...$ but not \$
RENDERER = 2  # part of every cached equation's key: raise it whenever a change alters how equations look
REWRITES = [  # LaTeX that mathtext lacks -> what it has (in this order)
    ('°', r'^{\\circ}'),
    ('±', r'\\pm '),
    ('×', r'\\times '),
    ('÷', r'\\div '),
    ('·', r'\\cdot '),
    ('µ', r'\\mu '),
    ('¬', r'\\neg '),
    ('¹', '^{1}'),
    ('²', '^{2}'),
    ('³', '^{3}'),
    ('¼', r'\\frac{1}{4}'),
    ('½', r'\\frac{1}{2}'),
    ('¾', r'\\frac{3}{4}'),
    (r'\\&', '&'),
    (r'\\?#', r'\\# '),
    (r'(?<!\\)%', r'\\%'),
    (r'\\bmod\b', r'\\ \\mathrm{mod}\\ '),
    (r'\\pmod\{([^{}]*)\}', r'\\ (\\mathrm{mod}\\ \1)'),
    (r'\\(?:text|textrm|textit|operatorname|mbox)\{', r'\\mathrm{'),
    (r'\\[dt]frac\b', r'\\frac'),
    (r'\\(?:implies|Longrightarrow)\b', r'\\Rightarrow'),
    (r'\\iff\b', r'\\Leftrightarrow'),
    (r'\\land\b', r'\\wedge'),
    (r'\\lor\b', r'\\vee'),
    (r'\\le\b', r'\\leq'),
    (r'\\ge\b', r'\\geq'),
    (r'\\ne\b', r'\\neq'),
    (r'\\to\b', r'\\rightarrow'),
    (
        r'\\xrightarrow\{((?:[^{}]|\{[^{}]*\})*)\}',
        r'\\overset{\1}{\\longrightarrow}',
    ),  # labelled arrows (automata, reactions)
    (r'\\xleftarrow\{((?:[^{}]|\{[^{}]*\})*)\}', r'\\overset{\1}{\\longleftarrow}'),
]
_equations = {}
_latex = {}  # png path of an equation -> its LaTeX


@functools.cache
def _engine():
    """matplotlib is imported only when an equation is drawn."""
    try:
        import matplotlib

        matplotlib.use('Agg')
        from matplotlib.font_manager import FontProperties
        from matplotlib.mathtext import MathTextParser
    except ImportError:
        raise UserError('equations ($...$) need matplotlib: run  pip install matplotlib') from None
    return MathTextParser('agg'), FontProperties


def _pieces(text):
    """[(is_math, text)]; \\$ in plain pieces becomes $."""
    out, pos = [], 0
    for m in MATH.finditer(text):
        if m.start() > pos:
            out.append((False, text[pos : m.start()].replace('\\$', '$')))
        out.append((True, m.group(1)))
        pos = m.end()
    if pos < len(text):
        out.append((False, text[pos:].replace('\\$', '$')))
    return out


def _equation(expr, size, color='#000000'):
    """(png path, width, height, depth) of one equation in points; depth is how far it hangs below the baseline."""
    expr = expr.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').strip()
    key = (expr, round(size, 2), color, RENDERER)
    if key not in _equations:
        tex = expr
        for pattern, new in REWRITES:
            tex = re.sub(pattern, new, tex)
        parser, font_properties = _engine()
        # Computer Modern maps letters, Greek and maths symbols right but draws other characters (£ ß é, currency) as
        # wrong glyphs:
        # an equation that holds one is typeset in STIX instead, which has them
        others = [
            ch
            for ch in tex
            if ord(ch) > 127
            and not ('\u0370' <= ch <= '\u03ff' or '\u2190' <= ch <= '\u22ff' or '\u27c0' <= ch <= '\u2aff')
        ]
        import matplotlib

        matplotlib.rcParams['mathtext.fontset'] = 'stix' if others else 'cm'
        MISSING.update(ch for ch in others if ord(ch) not in _symbols())
        try:
            parsed = parser.parse(f'${tex}$', DPI, font_properties(size=size))
        except ValueError as e:
            raise UserError(
                f'cannot typeset the equation ${expr}$: {str(e).strip().splitlines()[-1]}. The renderer supports a '
                'LaTeX subset '
                '(no \\begin{align}, \\boxed, \\cancel, \\underbrace): rewrite it with \\frac, \\sqrt, _ and ^, '
                '\\mathrm{...} and symbols such as \\leq.'
            ) from None
        from PIL import Image

        alpha = Image.fromarray(parsed.image)
        img = Image.new('RGBA', alpha.size, color)
        img.putalpha(alpha)
        path = os.path.join(CACHE_DIR, hashlib.md5(repr(key).encode()).hexdigest() + '.png').replace('\\', '/')
        if not os.path.exists(path):
            save_image(img, path)
        k = 72 / DPI
        _latex[path] = expr
        _equations[key] = (path, alpha.size[0] * k, alpha.size[1] * k, parsed.depth * k)
    return _equations[key]


class Canvas(canvas.Canvas):
    """The ReportLab canvas of every page the skill draws. An equation is a picture; its LaTeX is written over it as
    invisible text (as over a scan), so that searching, selecting and copying work."""

    INVISIBLE = 3  # PDF text rendering mode: neither filled nor stroked

    def drawImage(self, image, x, y, width=None, height=None, *args, **kwargs):
        """Draw a picture as ReportLab does; over an equation, also its LaTeX."""
        drawn = super().drawImage(image, x, y, width, height, *args, **kwargs)
        latex = _latex.get(getattr(image, 'fileName', image))
        if latex and width and height:
            size = height * 0.7
            natural = _plain_width(latex, 'Sans', size)
            self.saveState()
            text = self.beginText(x, y + height * 0.2)
            text.setTextRenderMode(self.INVISIBLE)
            text.setHorizScale(100 * width / natural)
            for font, run in _runs(latex, 'Sans'):
                text.setFont(font, size)
                text.textOut(run)
            self.drawText(text)
            self.restoreState()
        return drawn


LINE_TAG = re.compile(r'<(/?)(b|i|sub|sup|super)>|&(lt|gt|amp);')
ENTITY = {'lt': '<', 'gt': '>', 'amp': '&'}
SHIFT = {'sub': (0.7, -0.2), 'sup': (0.7, 0.38), 'super': (0.7, 0.38)}  # size factor, baseline shift (x size)


def _line_runs(text, font, size, literal):
    """[(text, font, size, rise)] of one line. Unless literal, the line's mini-markup is applied: <b> <i> <sub>
    <sup>/<super> and &lt; &gt; &amp;. Any other < or & is an ordinary character."""
    if literal:
        return [(text, font, size, 0.0)]
    family, _, style = font.partition('-')
    open_tags, out, pos = [], [], 0

    def emit(t):
        if t:
            bold, italic = 'B' in style or 'b' in open_tags, 'I' in style or 'i' in open_tags
            shift = next((SHIFT[t_] for t_ in reversed(open_tags) if t_ in SHIFT), (1.0, 0.0))
            f = styled(family, bold, italic) if family in STANDARD else font
            out.append((t, f, size * shift[0], size * shift[1]))

    for m in LINE_TAG.finditer(text):
        emit(text[pos : m.start()])
        pos = m.end()
        if m.group(3):
            emit(ENTITY[m.group(3)])
        elif m.group(1):
            if m.group(2) in open_tags:
                del open_tags[len(open_tags) - 1 - open_tags[::-1].index(m.group(2))]  # the last one opened
        else:
            open_tags.append(m.group(2))
    emit(text[pos:])
    merged = []
    for run in out:
        if merged and merged[-1][1:] == run[1:]:
            merged[-1] = (merged[-1][0] + run[0],) + run[1:]
        else:
            merged.append(run)
    return merged


def width(text, font, size, literal=False):
    """Width of one line that may hold mini-markup and $...$ equations."""
    return sum(
        _equation(p, sz)[1] if m else _plain_width(p, f, sz)
        for t, f, sz, _ in _line_runs(text, font, size, literal)
        for m, p in _pieces(t)
    )


def longest_word(text, font, size):
    """Width of the widest part of a text that no line break can divide: a word or an equation."""
    parts = [
        p for m, piece in _pieces(re.sub(r'</?[a-z][^>]*>', '', text)) for p in ([f'${piece}$'] if m else piece.split())
    ]
    return max((width(p, font, size) for p in parts), default=0)


def draw(c, x, y, text, font, size, color='#000000', align='l', literal=False):
    """Draw one line with its baseline at y. align: 'l' (x = left end), 'c' (x = centre) or 'r' (x = right end).
    The caller sets the fill colour for text; equations are drawn in `color`. literal=True draws < and & tags as typed
    (code)."""
    if align != 'l':
        x -= width(text, font, size, literal) / (2 if align == 'c' else 1)
    for t, f, sz, up in _line_runs(text, font, size, literal):
        for is_math, piece in _pieces(t):
            if is_math:
                path, w, h, depth = _equation(piece, sz, color)
                c.drawImage(path, x, y + up - depth, w, h, mask='auto')
                x += w
            else:
                _plain_draw(c, x, y + up, piece, f, sz)
                x += _plain_width(piece, f, sz)


def _fitted(expr, size, color='#000000', max_width=None):
    """_equation, scaled down to max_width if it is wider."""
    path, w, h, depth = _equation(expr, size, color)
    k = min(1.0, max_width / w) if max_width and w > 0 else 1.0
    return path, w * k, h * k, depth * k


def markup(text, size, color='#000000', max_width=None):
    """ReportLab Paragraph markup: each $...$ becomes an inline image (scaled down to max_width if wider) and each run
    the text font lacks gets a <font> tag."""
    out = []
    for is_math, piece in _pieces(text):
        if is_math:
            path, w, h, depth = _fitted(piece, size, color, max_width)
            out.append(f'<img src="{path}" width="{w:.2f}" height="{h:.2f}" valign="{-depth:.2f}"/>')
        else:
            parts = re.split(r'(<[^>]*>)', piece)
            for i in range(0, len(parts), 2):
                if not parts[i].isascii():
                    parts[i] = ''.join(t if f == '' else f'<font name="{f}">{t}</font>' for f, t in _runs(parts[i], ''))
            out.append(''.join(parts))
    return ''.join(out)


def literal(text):
    """Text to be shown exactly as typed where mini-markup and equations are read: its &, < and $ are escaped."""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('$', '\\$')


def depth(text, size, max_width=None):
    """How far the deepest equation in text hangs below the baseline (0 if none)."""
    return max((_fitted(p, size, max_width=max_width)[3] for m, p in _pieces(text) if m), default=0)


def rise(text, size, max_width=None):
    """How far the highest equation in text reaches above the baseline (0 if none)."""
    return max(
        (h - d for m, p in _pieces(text) if m for _, _, h, d in [_fitted(p, size, max_width=max_width)]), default=0
    )


_register()
