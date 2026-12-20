"""Slide renderer: draws solve and idea slides in the look of the surrounding slides."""
import math
from reportlab.pdfgen import canvas
from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT

W, H = 720, 540
import os as _os
_FONT_DIRS = [_os.environ.get('EXAM_PREP_FONT_DIR', ''), '/usr/share/fonts', '/usr/local/share/fonts', _os.path.expanduser('~/.fonts'),
              _os.path.expanduser('~/.local/share/fonts'), '/Library/Fonts', '/System/Library/Fonts', _os.path.expanduser('~/Library/Fonts'),
              _os.path.join(_os.environ.get('WINDIR', 'C:/Windows'), 'Fonts'), _os.path.join(_os.environ.get('LOCALAPPDATA', ''), 'Microsoft/Windows/Fonts')]
_FONT_INDEX = None
def _font(*names):
    """Path of the first of these font files found in the usual font folders (Linux, macOS, Windows) or
    EXAM_PREP_FONT_DIR. Each style lists the preferred font first, then metric-compatible system fonts."""
    global _FONT_INDEX
    if _FONT_INDEX is None:
        _FONT_INDEX = {}
        for d in filter(None, _FONT_DIRS):
            for root, _, files in _os.walk(d):
                for f in files: _FONT_INDEX.setdefault(f.lower(), _os.path.join(root, f))
    for nm in names:
        if nm.lower() in _FONT_INDEX: return _FONT_INDEX[nm.lower()]
    raise FileNotFoundError(f'None of the fonts {names} was found. Install Liberation, Carlito and DejaVu fonts '
                            '(Debian/Ubuntu: apt install fonts-liberation fonts-crosextra-carlito fonts-dejavu-core) '
                            'or set EXAM_PREP_FONT_DIR to a folder that holds them.')
# preferred (Linux / claude.ai) -> Windows -> macOS. Arial/Times New Roman share Liberation's metrics, Calibri Carlito's.
_FONTS = [('Sans', 'LiberationSans-Regular.ttf', 'arial.ttf', 'Arial.ttf'),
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
          ('DV', 'DejaVuSans.ttf', 'seguisym.ttf', 'Arial Unicode.ttf'),           # symbols: ⊕ ⇒ ∴ ⌈ ⌉ ▸ ✗
          ('DV-B', 'DejaVuSans-Bold.ttf', 'seguisym.ttf', 'Arial Unicode.ttf')]
for n, *files in _FONTS:
    pdfmetrics.registerFont(TTFont(n, _font(*files)))
for fam in ['Sans', 'Serif', 'Cal']:
    addMapping(fam, 0, 0, fam); addMapping(fam, 1, 0, fam + '-B'); addMapping(fam, 0, 1, fam + '-I'); addMapping(fam, 1, 1, fam + '-BI')
addMapping('Mono', 0, 0, 'Mono'); addMapping('Mono', 1, 0, 'Mono-B'); addMapping('Mono', 0, 1, 'Mono'); addMapping('Mono', 1, 1, 'Mono-B')

def rgb(t): return Color(*t)
BROWN = rgb((0.6, 0.2, 0.0)); GREEN = rgb((0.0, 0.4, 0.0)); BLUE = rgb((0.0, 0.4, 0.6))
MAGENTA = rgb((0.4, 0.0, 0.4)); PURPLE = rgb((0.44, 0.19, 0.63)); NOTE = HexColor('#B45F06')

# Template = look of the slides around the insertion point (measured from the PDF).
TEMPLATES = {
 'arial':  dict(font='Sans', tfont='Sans', tsize=36, tcolor=black, talign='c', ty=50, bullet='•', bcolor=black, body=black, accent=HexColor('#1F3864')),
 'bits':   dict(font='Serif', tfont='Serif-B', tsize=32, tcolor=black, talign='l', ty=48, bullet='•', bcolor=black, body=black, accent=HexColor('#24405F'), bits=True),
 'brown':  dict(font='Sans', tfont='Sans-B', tsize=30, tcolor=BROWN, talign='c', ty=46, bullet='●', bcolor=BROWN, body=black, accent=BROWN),
 'calibri':dict(font='Cal', tfont='Cal', tsize=40, tcolor=black, talign='c', ty=58, bullet='•', bcolor=black, body=black, accent=PURPLE),
 'green':  dict(font='Sans', tfont='Sans-B', tsize=30, tcolor=GREEN, talign='c', ty=40, bullet='●', bcolor=GREEN, body=black, accent=MAGENTA),
 'blue':   dict(font='Sans', tfont='Sans-B', tsize=30, tcolor=BLUE, talign='c', ty=52, bullet='●', bcolor=BROWN, body=black, accent=BLUE),
}
TOP = {'arial': 95, 'bits': 120, 'brown': 88, 'calibri': 98, 'green': 82, 'blue': 92}

def register_template(name, top=95, **kw):
    """Add/override a template measured from the course slides (see SKILL.md step 2)."""
    base = dict(TEMPLATES['arial']); base.update(kw); TEMPLATES[name] = base; TOP[name] = top

class Slide:
    def __init__(self, c, tpl, title, footer, footnote=None):
        self.c, self.t, self.tpl = c, TEMPLATES[tpl], tpl
        self.title, self.footer, self.footnote = title, footer, footnote
        self.x0, self.x1 = 40, 680
        self.ytop = H - TOP[tpl]
        self.ybot = 46 if footnote else 34
        if self.t.get('bits'): self.ybot = max(self.ybot, 52)
        self.y = self.ytop

    def frame(self):
        c, t = self.c, self.t
        c.setFillColor(white); c.rect(0, 0, W, H, stroke=0, fill=1)
        for (path, x, y, w, h) in t.get('images', []):      # decoration copied from a real slide
            c.drawImage(path, x, y, w, h, mask='auto')
        for (x, y, w, h, col) in t.get('rects', []):          # coloured bars/lines of the template
            c.setFillColor(HexColor(col)); c.rect(x, y, w, h, stroke=0, fill=1)
        # title
        size = t['tsize']; font = t['tfont']; maxw = (470 if t.get('bits') else 640)
        while pdfmetrics.stringWidth(self.title, font, size) > maxw and size > 18: size -= 1
        c.setFillColor(t['tcolor']); c.setFont(font, size)
        if t['talign'] == 'c': c.drawCentredString(W / 2, H - t['ty'] - size * 0.35, self.title)
        else: c.drawString(43, H - t['ty'] - size * 0.35, self.title)
        # small footer (source info) and footnote
        fy = 36 if t.get('bits') else 8
        c.setFont('Sans', 7.5); c.setFillColor(HexColor('#6B6B6B'))
        fw = 600 if not t.get('bits') else 330
        txt = self.footer
        while pdfmetrics.stringWidth(txt, 'Sans', 7.5) > (W - 60) and len(txt) > 10: txt = txt[:-2]
        c.drawString(30, fy, txt)
        if self.footnote:
            c.setStrokeColor(HexColor('#9A9A9A')); c.setLineWidth(0.4); c.line(30, fy + 21, 140, fy + 21)
            c.setFont('Sans-I', 7.5); c.drawString(30, fy + 12, self.footnote)

    def room(self): return self.y - self.ybot

import re as _re
SPECIAL = '⇒∴⊕⌈⌉▸✗′'
def fix(text): return _re.sub('([' + SPECIAL + '])', r'<font name="DV">\1</font>', text)
def P(text, font, size, color, lead=None, align=TA_LEFT, indent=0, first=0):
    text = fix(text)
    st = ParagraphStyle('x', fontName=font, fontSize=size, leading=lead or size * 1.22, textColor=color,
                        alignment=align, leftIndent=indent, firstLineIndent=first)
    return Paragraph(text, st)

# ---------------------------------------------------------------- elements
class El:
    def height(self, s, w): raise NotImplementedError
    def draw(self, s, x, y, w): raise NotImplementedError
    def split(self, s, w, avail): return None  # -> (first, rest) or None

class Text(El):
    def __init__(self, text, size=18, bold=False, color=None, italic=False, indent=0, bullet=None, lvl=0, after=4, align='l'):
        self.text, self.size, self.bold, self.color, self.italic = text, size, bold, color, italic
        self.indent, self.bullet, self.lvl, self.after, self.align = indent, bullet, lvl, after, align
    def para(self, s, w):
        f = s.t['font']
        f = f + ('-B' if self.bold and not self.italic else '-I' if self.italic and not self.bold else '-BI' if self.bold else '')
        ind = self.indent + self.lvl * 24 + (20 if self.bullet else 0)
        return P(self.text, f, self.size, self.color or s.t['body'], indent=ind, align=TA_CENTER if self.align == 'c' else TA_LEFT)
    def height(self, s, w):
        p = self.para(s, w); _, h = p.wrap(w, 1000); return h + self.after
    def draw(self, s, x, y, w):
        p = self.para(s, w); _, h = p.wrap(w, 1000); p.drawOn(s.c, x, y - h)
        if self.bullet:
            ch = s.t['bullet'] if self.lvl == 0 else '–'
            s.c.setFillColor(s.t['bcolor'] if self.lvl == 0 else black)
            fs = self.size * (0.8 if ch == '●' else 1)
            s.c.setFont('Sans', fs); s.c.drawString(x + self.indent + self.lvl * 24 + 2, y - self.size * 0.95, ch)
        return h + self.after

class Note(El):
    """Concise side instruction for a step of the official answer."""
    def __init__(self, text, size=12.5): self.text, self.size = text, size
    def para(self, s, w): return P('▸ ' + self.text, 'Sans-I', self.size, NOTE, indent=0)
    def height(self, s, w): p = self.para(s, w - 16); _, h = p.wrap(w - 16, 1000); return h + 8
    def draw(self, s, x, y, w):
        p = self.para(s, w - 16); _, h = p.wrap(w - 16, 1000)
        s.c.setFillColor(HexColor('#FFF6EA')); s.c.setStrokeColor(HexColor('#F0C28A')); s.c.setLineWidth(0.6)
        s.c.roundRect(x + 4, y - h - 4, w - 8, h + 4, 3, stroke=1, fill=1)
        p.drawOn(s.c, x + 10, y - h - 2); return h + 8

class Gap(El):
    def __init__(self, h=6): self.h = h
    def height(self, s, w): return self.h
    def draw(self, s, x, y, w): return self.h

class Code(El):
    def __init__(self, text, size=13, cols=1, box=True):
        self.lines = text.strip('\n').split('\n'); self.size, self.cols, self.box = size, cols, box
    def lead(self): return self.size * 1.25
    def height(self, s, w): return math.ceil(len(self.lines) / self.cols) * self.lead() + 10
    def split(self, s, w, avail):
        n = int((avail - 10) / self.lead()) * self.cols
        if n < 3 * self.cols: return None
        a = Code('\n'.join(self.lines[:n]), self.size, self.cols, self.box); b = Code('\n'.join(self.lines[n:]), self.size, self.cols, self.box)
        return a, b
    def draw(self, s, x, y, w):
        h = self.height(s, w)
        if self.box:
            s.c.setFillColor(HexColor('#F7F7F7')); s.c.setStrokeColor(HexColor('#D0D0D0')); s.c.setLineWidth(0.5)
            s.c.rect(x, y - h + 2, w, h - 2, stroke=1, fill=1)
        s.c.setFillColor(black); per = math.ceil(len(self.lines) / self.cols)
        for i, ln in enumerate(self.lines):
            col, row = divmod(i, per)
            bold = ln.startswith('**')
            if bold: ln = ln[2:]
            s.c.setFont('Mono-B' if bold else 'Mono', self.size)
            s.c.drawString(x + 8 + col * w / self.cols, y - 6 - (row + 1) * self.lead() + self.size * 0.25, ln)
        return h

class Table(El):
    """rows: list of lists of str. opts: size, header rows, colw, fills {(r,c):hex}, bold rows, align."""
    def __init__(self, rows, size=14, header=1, colw=None, fills=None, boldrows=(), align='c', title=None, maxw=None, firstcol_bold=False, rowh=None):
        self.rows = [[('' if v is None else str(v)) for v in r] for r in rows]
        self.size, self.header, self.colw, self.fills = size, header, colw, fills or {}
        self.boldrows, self.align, self.title, self.maxw, self.fcb, self.rowh = set(boldrows), align, title, maxw, firstcol_bold, rowh
    def widths(self, w):
        n = max(len(r) for r in self.rows)
        if self.colw: return list(self.colw)
        ws = [0] * n
        for r in self.rows:
            for i, v in enumerate(r):
                ws[i] = max(ws[i], pdfmetrics.stringWidth(v, 'Sans-B', self.size) + 12)
        tot = sum(ws); lim = self.maxw or w
        if tot > lim:
            k = lim / tot; ws = [x * k for x in ws]
        return ws
    def eff_size(self, w):
        n = max(len(r) for r in self.rows); ws = [0] * n
        for r in self.rows:
            for i, v in enumerate(r): ws[i] = max(ws[i], pdfmetrics.stringWidth(v, 'Sans-B', self.size) + 12)
        lim = self.maxw or w
        return self.size if sum(ws) <= lim or self.colw else max(8, self.size * lim / sum(ws))
    def rh(self, w): return self.rowh or self.eff_size(w) * 1.55
    def height(self, s, w): return len(self.rows) * self.rh(w) + 8 + (18 if self.title else 0)
    def split(self, s, w, avail):
        n = int((avail - 8 - (18 if self.title else 0)) / self.rh(w))
        if n <= self.header + 1 or n >= len(self.rows): return None
        a = Table(self.rows[:n], self.size, self.header, self.colw, {k: v for k, v in self.fills.items() if k[0] < n}, [r for r in self.boldrows if r < n], self.align, self.title, self.maxw, self.fcb, self.rowh)
        hdr = self.rows[:self.header]
        rest = hdr + self.rows[n:]
        fills = {(k[0] - n + self.header, k[1]): v for k, v in self.fills.items() if k[0] >= n}
        fills.update({k: v for k, v in self.fills.items() if k[0] < self.header})
        b = Table(rest, self.size, self.header, self.colw, fills, [r - n + self.header for r in self.boldrows if r >= n] + [r for r in self.boldrows if r < self.header], self.align, None, self.maxw, self.fcb, self.rowh)
        return a, b
    def draw(self, s, x, y, w):
        c = s.c; fs = self.eff_size(w); ws = self.widths(w); rh = self.rh(w)
        if not self.colw and sum(ws) > (self.maxw or w):
            k = (self.maxw or w) / sum(ws); ws = [q * k for q in ws]
        tw = sum(ws); x0 = x + (w - tw) / 2 if self.align == 'c' else x
        yy = y
        if self.title:
            c.setFont(s.t['font'] + '-B' if s.t['font'] != 'Mono' else 'Mono-B', fs + 1); c.setFillColor(s.t['accent'])
            c.drawString(x0, yy - fs - 2, self.title); yy -= 18
        for r, row in enumerate(self.rows):
            cx = x0
            for i, v in enumerate(row):
                cw = ws[i] if i < len(ws) else 30
                fill = self.fills.get((r, i)) or self.fills.get((r, -1))
                if r < self.header and not fill: fill = '#E8EDF4'
                if fill:
                    c.setFillColor(HexColor(fill)); c.rect(cx, yy - rh, cw, rh, stroke=0, fill=1)
                c.setStrokeColor(HexColor('#7F7F7F')); c.setLineWidth(0.5); c.rect(cx, yy - rh, cw, rh, stroke=1, fill=0)
                bold = r < self.header or r in self.boldrows or (self.fcb and i == 0)
                font = 'Sans-B' if bold else 'Sans'
                if any(ch in SPECIAL for ch in v): font = 'DV-B' if bold else 'DV'
                c.setFillColor(HexColor('#C00000') if v.startswith('!') else black)
                vv = v[1:] if v.startswith('!') else v
                f2 = fs
                while pdfmetrics.stringWidth(vv, font, f2) > cw - 4 and f2 > 6: f2 -= 0.5
                c.setFont(font, f2); c.drawCentredString(cx + cw / 2, yy - rh / 2 - f2 * 0.35, vv)
                cx += cw
            yy -= rh
        return self.height(s, w)

class Frames(El):
    """Page-replacement trace computed from the reference string (the method of slides 558-562)."""
    def __init__(self, refs, n, alg, size=11, title=None, locks=None):
        self.refs, self.n, self.alg, self.size, self.title = refs, n, alg, size, title
        from solve_lib import replace
        self.faults, self.hist = replace(refs, n, alg)
    def height(self, s, w): return (self.n + 2) * self.size * 1.7 + 10 + (18 if self.title else 0)
    def draw(self, s, x, y, w):
        rows = [[str(r) for r in self.refs]]
        for k in range(self.n): rows.append([str(fr[k]) if k < len(fr) else '' for _, fr, _ in self.hist])
        rows.append(['F' if f else '' for _, _, f in self.hist])
        cw = min(30, (w - 60) / len(self.refs))
        t = Table([[ 'Ref'] + rows[0]] + [['F%d' % (k + 1)] + rows[k + 1] for k in range(self.n)] + [['Fault'] + rows[-1]],
                  size=self.size, header=1, colw=[52] + [cw] * len(self.refs), title=self.title, rowh=self.size * 1.7)
        for j, (_, _, f) in enumerate(self.hist):
            if f: t.fills[(self.n + 1, j + 1)] = '#F9D5D3'
        t.fills.update({(self.n + 1, 0): '#F2F2F2'})
        return t.draw(s, x, y, w)

class DiskChart(El):
    """Head-movement chart in the style of slides 607-615."""
    def __init__(self, start, seq, lo, hi, title=None, h=150):
        self.start, self.seq, self.lo, self.hi, self.title, self.h = start, seq, lo, hi, title, h
    def height(self, s, w): return self.h + (18 if self.title else 0) + 8
    def draw(self, s, x, y, w):
        c = s.c; yy = y
        if self.title:
            c.setFont('Sans-B', 13); c.setFillColor(s.t['accent']); c.drawString(x, yy - 13, self.title); yy -= 18
        pts = [self.start] + list(self.seq)
        X = lambda v: x + 20 + (v - self.lo) / (self.hi - self.lo) * (w - 40)
        top = yy - 22; step = (self.h - 32) / max(1, len(pts) - 1)
        c.setStrokeColor(black); c.setLineWidth(0.8); c.line(X(self.lo), top, X(self.hi), top)
        c.setFont('Sans', 7.5); c.setFillColor(black)
        marks = sorted(set(pts + [self.lo, self.hi])); lastx = -99
        for v in marks:
            xv = X(v); c.line(xv, top, xv, top + 3)
            if xv - lastx >= 13: c.drawCentredString(xv, top + 5, str(v)); lastx = xv
        c.setStrokeColor(HexColor('#C00000')); c.setLineWidth(1.2)
        for i in range(len(pts) - 1):
            c.line(X(pts[i]), top - i * step, X(pts[i + 1]), top - (i + 1) * step)
        c.setFillColor(HexColor('#1F3864'))
        for i, v in enumerate(pts): c.circle(X(v), top - i * step, 2, stroke=0, fill=1)
        return self.height(s, w)

class Raid(El):
    """Disk/strip grid like slide 642. grid[r][c] label; failed column indexes; colour each strip by its diagonal."""
    PAL = ['#A6A6A6', '#2F6FED', '#FFC000', '#E03C31', '#70AD47', '#9E5FC9', '#ED7D31', '#4BB4C4']
    def __init__(self, heads, grid, failed=(), diag=None, cell=26, title=None):
        self.heads, self.grid, self.failed, self.diag, self.cell, self.title = heads, grid, set(failed), diag, cell, title
    def height(self, s, w): return (len(self.grid) + 1) * self.cell + 10 + (18 if self.title else 0)
    def draw(self, s, x, y, w):
        c = s.c; cw = min(64, w / len(self.heads)); x0 = x + (w - cw * len(self.heads)) / 2; yy = y
        if self.title:
            c.setFont('Sans-B', 13); c.setFillColor(s.t['accent']); c.drawString(x0, yy - 13, self.title); yy -= 18
        c.setFont('Sans-B', 12)
        for j, hd in enumerate(self.heads):
            c.setFillColor(HexColor('#C00000') if j in self.failed else black); c.setFont('DV-B' if j in self.failed else 'Sans-B', 12)
            c.drawCentredString(x0 + j * cw + cw / 2, yy - self.cell + 8, hd + (' ✗' if j in self.failed else ''))
        for i, row in enumerate(self.grid):
            for j, v in enumerate(row):
                cx, cy = x0 + j * cw + 4, yy - (i + 2) * self.cell
                fill = '#FFFFFF'
                if self.diag is not None and self.diag[i][j] is not None:
                    fill = self.PAL[self.diag[i][j] % len(self.PAL)]
                c.setFillColor(HexColor(fill)); c.setStrokeColor(HexColor('#404040')); c.setLineWidth(0.6)
                c.rect(cx, cy, cw - 8, self.cell - 2, stroke=1, fill=1)
                dark = fill in ('#2F6FED', '#E03C31', '#9E5FC9', '#A6A6A6')
                c.setFillColor(white if dark else black); c.setFont('Sans-B', 11)
                c.drawCentredString(cx + (cw - 8) / 2, cy + 8, v)
                if j in self.failed:
                    c.setStrokeColor(HexColor('#C00000')); c.setLineWidth(1)
                    c.line(cx + 3, cy + 3, cx + cw - 11, cy + self.cell - 5)
        return self.height(s, w)

class Addr(El):
    """Multilevel paging translation diagram (style of the paging slides 484-489).
    fields: [(label, bits)] outermost..offset ; mult: list of multipliers for each table index (e.g. 'x8');
    base: multiplier applied to base addresses (e.g. 'x2^13'); names: table names."""
    def __init__(self, fields, mults, base, names=None, frame_label='Frame', h=190, reg='PDBR'):
        self.fields, self.mults, self.base, self.names, self.fl, self.h, self.reg = fields, mults, base, names, frame_label, h, reg
    def height(self, s, w): return self.h + 6
    def draw(self, s, x, y, w):
        c = s.c; tot = sum(b for _, b in self.fields)
        bx0, bx1 = x + 70, x + w - 30; by = y - 26
        c.setLineWidth(1); c.setStrokeColor(black)
        cx = bx0; centers = []
        for lab, b in self.fields:
            fw = max(52, (bx1 - bx0) * b / tot); centers.append((cx, cx + fw)); cx += fw
        k = (bx1 - bx0) / (cx - bx0); cx = bx0; centers = []
        for lab, b in self.fields:
            fw = max(52, (bx1 - bx0) * b / tot) * k
            c.setFillColor(HexColor('#EAF1FB')); c.rect(cx, by, fw, 22, stroke=1, fill=1)
            c.setFillColor(black); c.setFont('Sans-B', 11); c.drawCentredString(cx + fw / 2, by + 7, f'{lab}  {b} bits' if lab else f'{b} bits')
            centers.append(cx + fw / 2); cx += fw
        c.setFont('Sans', 9); c.drawString(bx0 - 64, by + 7, 'Logical addr')
        n = len(self.fields) - 1
        ly = y - self.h + 62          # level of adders / tables
        tbw, tbh = 46, 70
        # PDBR
        px = x + 4; c.setFillColor(HexColor('#FFF2CC')); c.rect(px, ly - 52, 58, 20, stroke=1, fill=1)
        c.setFillColor(black); c.setFont('Sans-B', 10); c.drawCentredString(px + 29, ly - 45, self.reg)
        prev = (px + 29, ly - 32)
        c.setFont('Sans', 9.5)
        for i in range(n + 1):
            ax = centers[i]
            # adder
            c.setStrokeColor(black); c.setFillColor(white); c.circle(ax, ly, 7, stroke=1, fill=1)
            c.setFillColor(black); c.setFont('Sans-B', 10); c.drawCentredString(ax, ly - 3.5, '+')
            # from field down
            c.setFont('Sans', 9.5)
            c.line(ax, by, ax, ly + 7); c.drawString(ax + 3, (by + ly) / 2, self.mults[i] if i < len(self.mults) else '')
            # base into adder
            if i == 0:
                c.line(prev[0], prev[1], prev[0], ly); c.line(prev[0], ly, ax - 7, ly)
                c.drawString(prev[0] + 3, ly - 22, self.base)
            else:
                c.line(prev[0], ly, ax - 7, ly)
                if i < n + 1: c.drawString(prev[0] + 2, ly + 4, self.base if i < n else self.base)
            # table after adder
            if i < n:
                tx = ax + 14
                c.setFillColor(white); c.rect(tx, ly - tbh / 2, tbw, tbh, stroke=1, fill=1)
                c.setFillColor(HexColor('#DDEBF7')); c.rect(tx, ly - 6, tbw, 12, stroke=1, fill=1)
                c.setFillColor(black); c.setFont('Sans-B', 8.5); c.drawCentredString(tx + tbw / 2, ly - 3, 'BA' if i < n - 1 else 'Frame#')
                c.setFont('Sans', 9)
                if self.names: c.drawCentredString(tx + tbw / 2, ly - tbh / 2 - 11, self.names[i])
                c.line(ax + 7, ly, tx, ly)
                prev = (tx + tbw, ly)
            else:
                fx = ax + 18; c.line(ax + 7, ly, fx, ly)
                c.setFillColor(HexColor('#E2F0D9')); c.rect(fx, ly - 30, 40, 60, stroke=1, fill=1)
                c.setFillColor(black); c.setFont('Sans', 9); c.drawCentredString(fx + 20, ly - 42, self.fl)
                c.drawCentredString(fx + 20, ly + 34, 'Physical')
        return self.height(s, w)

class SegDiag(El):
    """Selector -> descriptor table -> base + offset (style of slide 513)."""
    def __init__(self, h=150, reg='GDTR / LDTR', sel='Selector: Index | TI | RPL', out='Linear address'):
        self.h, self.reg, self.sel, self.out = h, reg, sel, out
    def height(self, s, w): return self.h + 6
    def draw(self, s, x, y, w):
        c = s.c; c.setLineWidth(1); c.setStrokeColor(black)
        c.setFillColor(HexColor('#EAF1FB')); c.rect(x + 60, y - 28, 220, 22, stroke=1, fill=1); c.rect(x + 340, y - 28, 220, 22, stroke=1, fill=1)
        c.setFillColor(black); c.setFont('Sans-B', 10.5); c.drawCentredString(x + 170, y - 21, self.sel); c.drawCentredString(x + 450, y - 21, 'Offset (32 bits)')
        ly = y - self.h + 60
        c.circle(x + 120, ly, 7); c.drawCentredString(x + 120, ly - 3.5, '+')
        c.line(x + 120, y - 28, x + 120, ly + 7); c.setFont('Sans', 9.5); c.drawString(x + 124, y - 50, 'Index × 8')
        c.setFillColor(HexColor('#FFF2CC')); c.rect(x, ly - 50, 76, 20, stroke=1, fill=1); c.setFillColor(black); c.setFont('Sans-B', 9.5); c.drawCentredString(x + 38, ly - 43, self.reg)
        c.line(x + 38, ly - 30, x + 38, ly); c.line(x + 38, ly, x + 113, ly)
        c.rect(x + 170, ly - 40, 70, 80); c.setFillColor(HexColor('#DDEBF7')); c.rect(x + 170, ly - 6, 70, 12, stroke=1, fill=1)
        c.setFillColor(black); c.setFont('Sans-B', 8.5); c.drawCentredString(x + 205, ly - 3, 'Base | Limit'); c.setFont('Sans', 9); c.drawCentredString(x + 205, ly - 52, 'GDT / LDT')
        c.line(x + 127, ly, x + 170, ly); c.line(x + 240, ly, x + 443, ly)
        c.circle(x + 450, ly, 7); c.drawCentredString(x + 450, ly - 3.5, '+'); c.line(x + 450, y - 28, x + 450, ly + 7)
        c.line(x + 457, ly, x + 540, ly); c.drawString(x + 545, ly - 3, self.out)
        c.drawString(x + 250, ly + 4, 'Base address'); c.drawString(x + 248, y - 44, 'TI selects GDT(0) / LDT(1)')
        return self.height(s, w)

class Buddy(El):
    """Rows of memory bars: states = [(label, [(sizeKB, name, used)])], total in KB."""
    def __init__(self, total, states, rowh=24, size=9):
        self.total, self.states, self.rowh, self.size = total, states, rowh, size
    def height(self, s, w): return len(self.states) * (self.rowh + 8) + 6
    def split(self, s, w, avail):
        n = int((avail - 6) / (self.rowh + 8))
        if n < 2 or n >= len(self.states): return None
        return Buddy(self.total, self.states[:n], self.rowh, self.size), Buddy(self.total, self.states[n:], self.rowh, self.size)
    def draw(self, s, x, y, w):
        c = s.c; bx = x + 92; bw = w - 96; yy = y
        for lab, blocks in self.states:
            c.setFont('Sans-B', 10); c.setFillColor(black); c.drawString(x, yy - self.rowh + 8, lab)
            cx = bx
            for size, name, used in blocks:
                ww = bw * size / self.total
                c.setFillColor(HexColor('#F4B183') if used else white); c.setStrokeColor(black); c.setLineWidth(0.6)
                c.rect(cx, yy - self.rowh, ww, self.rowh - 2, stroke=1, fill=1)
                c.setFillColor(black); sz = self.size
                txt = (name + ' ' if name else '') + (f'{size // 1024} MB' if size >= 1024 else f'{size} K')
                while pdfmetrics.stringWidth(txt, 'Sans', sz) > ww - 2 and sz > 5: sz -= 0.5
                if pdfmetrics.stringWidth(txt, 'Sans', sz) > ww - 2: txt = name or ''
                c.setFont('Sans-B' if used else 'Sans', sz); c.drawCentredString(cx + ww / 2, yy - self.rowh / 2 - 3, txt)
                cx += ww
            yy -= self.rowh + 8
        return self.height(s, w)

class Graph(El):
    """Resource-allocation graph: nodes {name:(x,y,kind,inst)}, edges [(a,b)] (R->P assignment, P->R request)."""
    def __init__(self, nodes, edges, h=200):
        self.nodes, self.edges, self.h = nodes, edges, h
    def height(self, s, w): return self.h + 6
    def draw(self, s, x, y, w):
        c = s.c
        def pos(n): nx, ny, _, _ = self.nodes[n]; return x + nx * w, y - ny * self.h
        def arrow(x1, y1, x2, y2, col):
            c.setStrokeColor(col); c.setFillColor(col); c.setLineWidth(1)
            ang = math.atan2(y2 - y1, x2 - x1); r1, r2 = 16, 16
            sx, sy = x1 + r1 * math.cos(ang), y1 + r1 * math.sin(ang); ex, ey = x2 - r2 * math.cos(ang), y2 - r2 * math.sin(ang)
            c.line(sx, sy, ex, ey)
            p = c.beginPath(); p.moveTo(ex, ey)
            p.lineTo(ex - 8 * math.cos(ang - 0.35), ey - 8 * math.sin(ang - 0.35)); p.lineTo(ex - 8 * math.cos(ang + 0.35), ey - 8 * math.sin(ang + 0.35)); p.close()
            c.drawPath(p, stroke=0, fill=1)
        for a, b in self.edges:
            (x1, y1), (x2, y2) = pos(a), pos(b)
            arrow(x1, y1, x2, y2, HexColor('#1F3864') if self.nodes[a][2] == 'R' else HexColor('#C00000'))
        for n, (nx, ny, kind, inst) in self.nodes.items():
            px, py = pos(n); c.setStrokeColor(black); c.setFillColor(white); c.setLineWidth(1)
            if kind == 'P':
                c.circle(px, py, 15, stroke=1, fill=1); c.setFillColor(black); c.setFont('Sans-B', 11); c.drawCentredString(px, py - 4, n)
            else:
                c.rect(px - 18, py - 15, 36, 30, stroke=1, fill=1); c.setFillColor(black); c.setFont('Sans-B', 10); c.drawCentredString(px, py + 4, n)
                for k in range(inst): c.circle(px - (inst - 1) * 4 + k * 8, py - 7, 2, stroke=0, fill=1)
        c.setFont('Sans', 9); c.setFillColor(HexColor('#1F3864')); c.drawString(x, y - self.h + 4, 'R → P : assignment edge')
        c.setFillColor(HexColor('#C00000')); c.drawString(x + 150, y - self.h + 4, 'P → R : request edge')
        return self.height(s, w)

class Row(El):
    """Two elements side by side."""
    def __init__(self, left, right, split=0.5, gap=14): self.l, self.r, self.sp, self.g = left, right, split, gap
    def ws(self, w): return w * self.sp - self.g / 2, w * (1 - self.sp) - self.g / 2
    def height(self, s, w):
        a, b = self.ws(w); return max(sum(e.height(s, a) for e in self.l), sum(e.height(s, b) for e in self.r))
    def draw(self, s, x, y, w):
        a, b = self.ws(w); yy = y
        for e in self.l: yy -= e.draw(s, x, yy, a)
        yy = y
        for e in self.r: yy -= e.draw(s, x + a + self.g, yy, b)
        return self.height(s, w)

# ---------------------------------------------------------------- page flow
def flow(c, tpl, title, footer, elements, footnote=None):
    """Lay elements on as many slides as needed. Returns number of slides."""
    pages = 0; queue = list(elements); first = True
    while queue:
        s = Slide(c, tpl, title + ('' if first else ' (contd.)'), footer, footnote); s.frame()
        w = s.x1 - s.x0; placed = 0
        while queue:
            e = queue[0]; h = e.height(s, w)
            if h <= s.room() + 0.5:
                s.y -= e.draw(s, s.x0, s.y, w); queue.pop(0); placed += 1
            else:
                sp = e.split(s, w, s.room())
                if sp:
                    a, b = sp; s.y -= a.draw(s, s.x0, s.y, w); queue[0] = b; placed += 1
                    break
                if placed == 0:
                    # too tall even alone: scale down
                    sc = s.room() / h
                    c.saveState(); c.translate(s.x0, s.y); c.scale(sc, sc); e.draw(s, 0, 0, w / sc); c.restoreState()
                    queue.pop(0)
                break
        c.showPage(); pages += 1; first = False
    return pages
