"""What reading a slide and reading a document share: text-layer characters, word gaps, words of any script, figures, blank
pages, and the file in which the model writes down what it read from a picture.

Everything here works on one page or one text and keeps no state. slidemap.py and typeddoc.py build on it.

Languages: words() and normal() handle every script. Scripts written without spaces (Chinese, Japanese, Thai ...) are compared
by pairs of neighbouring characters, because their word borders are not marked.
"""
import re
import statistics
import unicodedata

from base import UserError, ink_mask, ink_share, page_image

EDGE_ZONE = 0.08                        # running headers and footers stand in the outer 8 % of a page
FIGURE_SHARE, FIGURE_SHAPES = 0.02, 6   # pictures covering 2 % of a slide or a page, or 6 drawn shapes, between its edges, are a figure
BLANK = 0.0005                          # a page with less ink (share of pixels) is blank. Kept low: a short handwritten key (six lines is
                                        # about 0.35 %) must never pass as blank, while reading a blank page costs only one look

# ---------------------------------------------------------------------------------------------------- characters

UNREADABLE = r'\(cid:\d+\)|[\ufffd\ue000-\uf8ff\U000f0000-\U0010fffd]'   # glyphs with no text: (cid:n), replacement and private-use characters
LEAD_UNREADABLE = re.compile(r'^\s*(?:' + UNREADABLE + r')\s*', re.M)           # one at the start of a line is a bullet drawn with a symbol font
# The Symbol font (Windows "Symbol", "SymbolMT") places its glyphs at U+F020-U+F0FF: Greek, maths and arrows. Decoded with the
# Adobe Symbol encoding, a slide's Σ, δ, ∈, ⊆, → read as themselves instead of as unreadable private-use characters.
_GREEK = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz',
                      'ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖαβχδεφγηιϕκλμνοπθρστυϖωξψζ'))
_OTHER = {0x22: '∀', 0x24: '∃', 0x27: '∋', 0x2A: '∗', 0x2D: '−', 0x40: '≅', 0x5C: '∴', 0x5E: '⊥', 0x7E: '∼',
              0xA1: 'ϒ', 0xA2: '′', 0xA3: '≤', 0xA4: '⁄', 0xA5: '∞', 0xA6: 'ƒ', 0xA7: '♣', 0xA8: '♦', 0xA9: '♥', 0xAA: '♠',
              0xAB: '↔', 0xAC: '←', 0xAD: '↑', 0xAE: '→', 0xAF: '↓', 0xB0: '°', 0xB1: '±', 0xB2: '″', 0xB3: '≥', 0xB4: '×',
              0xB5: '∝', 0xB6: '∂', 0xB7: '•', 0xB8: '÷', 0xB9: '≠', 0xBA: '≡', 0xBB: '≈', 0xBC: '…', 0xC0: 'ℵ', 0xC1: 'ℑ',
              0xC2: 'ℜ', 0xC3: '℘', 0xC4: '⊗', 0xC5: '⊕', 0xC6: '∅', 0xC7: '∩', 0xC8: '∪', 0xC9: '⊃', 0xCA: '⊇', 0xCB: '⊄',
              0xCC: '⊂', 0xCD: '⊆', 0xCE: '∈', 0xCF: '∉', 0xD0: '∠', 0xD1: '∇', 0xD2: '®', 0xD3: '©', 0xD4: '™', 0xD5: '∏',
              0xD6: '√', 0xD7: '⋅', 0xD8: '¬', 0xD9: '∧', 0xDA: '∨', 0xDB: '⇔', 0xDC: '⇐', 0xDD: '⇑', 0xDE: '⇒', 0xDF: '⇓',
              0xE0: '◊', 0xE1: '〈', 0xE5: '∑', 0xF1: '〉', 0xF2: '∫'}
SYMBOL_FONT = {0xF000 + ord(k): v for k, v in _GREEK.items()}
SYMBOL_FONT.update({0xF000 + k: v for k, v in _OTHER.items()})
SYMBOL_FONT.update({0xF000 + k: chr(k) for k in b'!#%&()+,./0123456789:;<=>?[]_{|}'})


def symbol_decoded(text, chars):
    """text with the private-use codes of the Symbol font turned into the characters they show.
    chars: the pdfplumber characters text was read from; when none of them uses that font, text is returned unchanged."""
    if any('symbol' in ch['fontname'].lower() for ch in chars):
        return text.translate(SYMBOL_FONT)
    return text


def garbled(text):
    """Number of unreadable characters (UNREADABLE) in text. One that starts a line is a bullet and does not count."""
    return len(re.findall(UNREADABLE, LEAD_UNREADABLE.sub('', text)))


# ---------------------------------------------------------------------------------------------------- words

# Thai, Lao, Tibetan, Myanmar, Khmer, Japanese kana and Han are written without spaces between words
_NO_SPACES = '[\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]'
NO_SPACE_SCRIPT = re.compile(_NO_SPACES)
_NO_SPACE_RUN = re.compile(_NO_SPACES + '+')
_WORD = re.compile('[^\\W\\d_](?:[^\\W\\d_]|[\u0300-\u036f\u0900-\u0dff-]){2,}')    # 3 or more letters; the ranges are accents and Indic vowel signs
LONG_RUN = 25           # this many letters in a row is not a word of a language written with spaces: the words ran together


def words(text):
    """The words of a text in any script, lower case, in reading order and with repeats: every word of 3 or more letters, and
    every pair of neighbouring characters where the script marks no word borders ('光合作用' -> '光合', '合作', '作用')."""
    text = unicodedata.normalize('NFKC', text).casefold()
    pairs = [run[i:i + 2] for run in _NO_SPACE_RUN.findall(text) for i in range(len(run) - 1)]
    return _WORD.findall(NO_SPACE_SCRIPT.sub(' ', text)) + pairs


def normal(text):
    """Letters and digits only, lower case, in any script: the form in which two readings of one text are compared."""
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', text).casefold())


def run_together(text):
    """(letter runs of LONG_RUN or more, number of words) in the parts of the text written with spaces."""
    spaced = NO_SPACE_SCRIPT.sub(' ', text)
    return re.findall(r'[^\W\d_]{%d,}' % LONG_RUN, spaced), len(spaced.split())


def word_gap(chars):
    """The gap (points) below which two characters of a line belong to one word, for a page whose text layer has no spaces.
    pdfplumber's default (3 pt) merges the words of tightly set text (LaTeX at 10 pt sets words about 0.25 em apart). The gaps
    between neighbouring characters, in em, form two groups, letters (about 0) and words; Otsu's threshold splits them. None
    keeps the default: the page has space characters, is written without spaces (NO_SPACE_SCRIPT), or shows no word gaps."""
    letters = [c for c in chars if c['text'].strip()]
    spaces = len(chars) - len(letters)
    if not letters or spaces * 12 >= len(chars) or sum(bool(NO_SPACE_SCRIPT.match(c['text'])) for c in letters) * 3 > len(letters):
        return None
    gaps = sorted((b['x0'] - a['x1']) / a['size'] for a, b in zip(chars, chars[1:])
                  if a['size'] > 0 and abs(a['top'] - b['top']) < 0.3 * a['size'] and -0.05 * a['size'] <= b['x0'] - a['x1'] <= 0.8 * a['size'])
    n, total, run, best = len(gaps), sum(gaps), 0.0, None
    for i in range(1, n):                               # Otsu: the split with the largest variance between the two groups
        run += gaps[i - 1]
        if gaps[i] > gaps[i - 1]:
            m0, m1 = run / i, (total - run) / (n - i)
            score = i * (n - i) * (m1 - m0) ** 2
            if best is None or score > best[0]:
                best = (score, (gaps[i - 1] + gaps[i]) / 2, m0, m1, n - i)
    if best is None or best[2] > 0.06 or best[3] < 0.15 or best[4] < max(5, 0.05 * n):
        return None
    tolerance = min(max(best[1], 0.08), 0.22) * statistics.median(c['size'] for c in letters)
    return tolerance if tolerance < 3 else None


# ---------------------------------------------------------------------------------------------------- figures and blank pages

def area(box):
    """Area of a pdfplumber object or a stored box (a dict with x0, top, x1, bottom)."""
    return (box['x1'] - box['x0']) * (box['bottom'] - box['top'])


def has_figure(page, tables=()):
    """True if a pdfplumber page holds a figure between its edges: pictures covering FIGURE_SHARE of it (a background picture does
    not count), or FIGURE_SHAPES drawn shapes outside the boxes `tables` (whose ruling is a table, read as text)."""
    pw, ph = float(page.width), float(page.height)

    def in_table(o):
        return any(t[0] - 2 <= o['x0'] and o['x1'] <= t[2] + 2 and t[1] - 2 <= o['top'] and o['bottom'] <= t[3] + 2 for t in tables)

    def inside(o):
        return ph * EDGE_ZONE < o['top'] and o['bottom'] < ph * (1 - EDGE_ZONE) and area(o) < 0.6 * pw * ph and not in_table(o)

    pictured = sum(area(i) for i in page.images if inside(i)) / (pw * ph)
    drawn = sum(1 for o in list(page.rects) + list(page.lines) + list(page.curves) if inside(o))
    return pictured >= FIGURE_SHARE or drawn >= FIGURE_SHAPES


def is_blank(page):
    """True if a pdfplumber page has practically no ink (BLANK). Rendered at 24 dpi, which is enough to see ink."""
    return ink_share(ink_mask(page_image(page, 24))) < BLANK


# ---------------------------------------------------------------------------------------------------- the model's readings

def check_readings(reads, where, unit, count, allowed):
    """A readings file (slide_reads.json, <id>_reads.json; format: references/readings.md) checked for what all of them share.
    Returns (accepted, entries): accepted = the "accept" field, {finding code: reason} for findings about the whole document;
    entries = [(number, reading, bad)] with bad(message) -> a UserError that names the file and the entry."""
    if not isinstance(reads, dict):
        raise UserError(f'{where} must be an object: {{"<{unit} number>": {{reading}}, "accept": {{"code": "reason it is fine"}}}}')
    accepted = reads.get('accept') or {}
    if not isinstance(accepted, dict) or not all(isinstance(v, str) and v.strip() for v in accepted.values()):
        raise UserError(f'{where}: "accept" must be {{"code": "reason it is fine"}}')
    entries = []
    for key, r in reads.items():
        if key == 'accept':
            continue
        if not key.isdecimal() or not 1 <= int(key) <= count:
            raise UserError(f'{where}: {key!r} is not a {unit} number of this file (1-{count})')

        def bad(msg, key=key):
            return UserError(f'{where}, {unit} {key}: {msg}')

        if not isinstance(r, dict):
            raise bad(f'a reading is an object with the fields {sorted(allowed)}; got {r!r}')
        if set(r) - allowed:
            raise bad(f'unknown fields {sorted(set(r) - allowed)}; allowed: {sorted(allowed)}')
        for f in ('force', 'checked'):
            if f in r and not isinstance(r[f], bool):
                raise bad(f'"{f}" must be true or false, got {r[f]!r}')
        entries.append((int(key), r, bad))
    return accepted, entries
