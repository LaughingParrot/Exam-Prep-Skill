"""Register the fonts every inserted slide uses.

Font families (ReportLab names):
  Sans  Arial metrics (Liberation Sans)      Serif  Times metrics (Liberation Serif)
  Cal   Calibri metrics (Carlito)            Mono   DejaVu Sans Mono
  DV    DejaVu Sans, used for symbols the other fonts lack (see SPECIAL)

Each style lists the preferred file first, then metric-compatible system fonts, so the same code runs on Linux,
Windows and macOS. Set EXAM_PREP_FONT_DIR to add a folder to search.
"""
import os
import re
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping

FONT_DIRS = [
    os.environ.get('EXAM_PREP_FONT_DIR', ''),
    '/usr/share/fonts', '/usr/local/share/fonts', os.path.expanduser('~/.fonts'), os.path.expanduser('~/.local/share/fonts'),
    '/Library/Fonts', '/System/Library/Fonts', os.path.expanduser('~/Library/Fonts'),
    os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts'),
    os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft/Windows/Fonts'),
]

FONTS = [  # (ReportLab name, candidate files in order of preference)
    ('Sans', 'LiberationSans-Regular.ttf', 'arial.ttf', 'Arial.ttf'),
    ('Sans-B', 'LiberationSans-Bold.ttf', 'arialbd.ttf', 'Arial Bold.ttf'),
    ('Sans-I', 'LiberationSans-Italic.ttf', 'ariali.ttf', 'Arial Italic.ttf'),
    ('Sans-BI', 'LiberationSans-BoldItalic.ttf', 'arialbi.ttf', 'Arial Bold Italic.ttf'),
    ('Serif', 'LiberationSerif-Regular.ttf', 'times.ttf', 'Times New Roman.ttf'),
    ('Serif-B', 'LiberationSerif-Bold.ttf', 'timesbd.ttf', 'Times New Roman Bold.ttf'),
    ('Serif-I', 'LiberationSerif-Italic.ttf', 'timesi.ttf', 'Times New Roman Italic.ttf'),
    ('Serif-BI', 'LiberationSerif-BoldItalic.ttf', 'timesbi.ttf', 'Times New Roman Bold Italic.ttf'),
    ('Cal', 'Carlito-Regular.ttf', 'calibri.ttf', 'Calibri.ttf', 'LiberationSans-Regular.ttf', 'Arial.ttf'),
    ('Cal-B', 'Carlito-Bold.ttf', 'calibrib.ttf', 'Calibri Bold.ttf', 'LiberationSans-Bold.ttf', 'Arial Bold.ttf'),
    ('Cal-I', 'Carlito-Italic.ttf', 'calibrii.ttf', 'Calibri Italic.ttf', 'LiberationSans-Italic.ttf', 'Arial Italic.ttf'),
    ('Cal-BI', 'Carlito-BoldItalic.ttf', 'calibriz.ttf', 'Calibri Bold Italic.ttf', 'LiberationSans-BoldItalic.ttf', 'Arial Bold Italic.ttf'),
    ('Mono', 'DejaVuSansMono.ttf', 'consola.ttf', 'Courier New.ttf', 'cour.ttf'),
    ('Mono-B', 'DejaVuSansMono-Bold.ttf', 'consolab.ttf', 'Courier New Bold.ttf', 'courbd.ttf'),
    ('DV', 'DejaVuSans.ttf', 'seguisym.ttf', 'Arial Unicode.ttf'),
    ('DV-B', 'DejaVuSans-Bold.ttf', 'seguisym.ttf', 'Arial Unicode.ttf'),
]
FAMILIES = ('Sans', 'Serif', 'Cal', 'Mono')

# Characters drawn with DejaVu because the text fonts lack them.
SPECIAL = '⇒∴⊕⌈⌉▸✗′→←↔≤≥≠∈∪∩√∑'

_index = None


def _find(*names):
    """Path of the first of these font files found in FONT_DIRS."""
    global _index
    if _index is None:
        _index = {}
        for d in filter(None, FONT_DIRS):
            for root, _, files in os.walk(d):
                for f in files:
                    _index.setdefault(f.lower(), os.path.join(root, f))
    for name in names:
        if name.lower() in _index:
            return _index[name.lower()]
    raise FileNotFoundError(f'None of the fonts {names} was found. Install Liberation, Carlito and DejaVu fonts '
                            '(Debian/Ubuntu: apt install fonts-liberation fonts-crosextra-carlito fonts-dejavu-core) '
                            'or set EXAM_PREP_FONT_DIR to a folder that holds them.')


def register():
    """Register all fonts once (safe to call repeatedly)."""
    if 'Sans' in pdfmetrics.getRegisteredFontNames():
        return
    for name, *files in FONTS:
        pdfmetrics.registerFont(TTFont(name, _find(*files)))
    for fam in FAMILIES:
        bold, italic = (fam + '-B', fam) if fam == 'Mono' else (fam + '-B', fam + '-I')
        addMapping(fam, 0, 0, fam)
        addMapping(fam, 1, 0, bold)
        addMapping(fam, 0, 1, italic)
        addMapping(fam, 1, 1, bold if fam == 'Mono' else fam + '-BI')


def styled(family, bold=False, italic=False):
    """Font name for a family and style, e.g. styled('Cal', bold=True) -> 'Cal-B'."""
    if family == 'Mono':
        return 'Mono-B' if bold else 'Mono'
    return family + ('-BI' if bold and italic else '-B' if bold else '-I' if italic else '')


def family_of(pdf_font_name):
    """Map a font name found in a PDF (e.g. 'ABCDEF+Calibri-Bold') to one of our families and its style."""
    n = pdf_font_name.split('+')[-1].lower()
    if any(k in n for k in ('calibri', 'carlito', 'segoe', 'candara', 'corbel')):
        fam = 'Cal'
    elif any(k in n for k in ('times', 'serif', 'cambria', 'georgia', 'garamond', 'book')) and 'sans' not in n:
        fam = 'Serif'
    elif any(k in n for k in ('mono', 'courier', 'consola')):
        fam = 'Mono'
    else:
        fam = 'Sans'
    return fam, ('bold' in n or 'black' in n or 'heavy' in n), ('italic' in n or 'oblique' in n)


def fix(text):
    """Wrap characters our text fonts lack in a DejaVu <font> tag (for ReportLab paragraphs)."""
    return re.sub('([' + SPECIAL + '])', r'<font name="DV">\1</font>', text)


register()
