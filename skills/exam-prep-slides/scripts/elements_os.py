"""Operating-systems diagrams for solve pages. Import them through helpers (from helpers import *).

  Frames     page-replacement trace          DiskChart  disk-scheduling head movement
  Raid       RAID strip grid                 Addr       multilevel paging translation
  SegDiag    segmentation translation        Buddy      buddy-system memory bars
  Graph      resource-allocation graph

They draw in the logical points of render.Slide (height 540) like every other element.
"""
import math

from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfbase import pdfmetrics

from render import El, Table
from solve_lib import replace


class Frames(El):
    """Page-replacement trace (FIFO, LRU, MRU, OPT) computed from the reference string; faults shaded."""
    def __init__(self, refs, n, alg, size=11, title=None, locks=None):
        self.refs, self.n, self.alg, self.size, self.title = refs, n, alg, size, title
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
    """Disk-scheduling head-movement chart: cylinder axis on top, one step down per request."""
    def __init__(self, start, seq, lo, hi, title=None, h=150):
        self.start, self.seq, self.lo, self.hi, self.title, self.h = start, seq, lo, hi, title, h
    def height(self, s, w): return self.h + (18 if self.title else 0) + 8
    def draw(self, s, x, y, w):
        c = s.c; yy = y
        if self.title:
            c.setFont('Sans-B', 13); c.setFillColor(HexColor(s.t['accent'])); c.drawString(x, yy - 13, self.title); yy -= 18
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
    """RAID disk/strip grid. grid[r][c] = strip label; failed = failed column indexes; diag[r][c] = diagonal group
    used to colour each strip (None = no colour)."""
    PAL = ['#A6A6A6', '#2F6FED', '#FFC000', '#E03C31', '#70AD47', '#9E5FC9', '#ED7D31', '#4BB4C4']
    def __init__(self, heads, grid, failed=(), diag=None, cell=26, title=None):
        self.heads, self.grid, self.failed, self.diag, self.cell, self.title = heads, grid, set(failed), diag, cell, title
    def height(self, s, w): return (len(self.grid) + 1) * self.cell + 10 + (18 if self.title else 0)
    def draw(self, s, x, y, w):
        c = s.c; cw = min(64, w / len(self.heads)); x0 = x + (w - cw * len(self.heads)) / 2; yy = y
        if self.title:
            c.setFont('Sans-B', 13); c.setFillColor(HexColor(s.t['accent'])); c.drawString(x0, yy - 13, self.title); yy -= 18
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
    """Multilevel paging address translation.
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
    """Segmentation: selector -> descriptor table -> base + offset -> linear address."""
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
