"""The slide map: one careful read of every slide, cached as JSON and reused by every other step.

For each slide it records
  - what it says: every text line (with position, font, size, colour), the title, running header and footer text,
    the visible slide number, the key terms, and a rough kind (content, divider, agenda, summary, admin);
  - how it looks: page size, title style, body style, bullet characters, images, filled shapes and tables.

Uses:  templates.py (inserted slides copy the look),  chapters.py (chapter audit),  tagging.py and suggest()
(linking questions to the slides that teach them),  annot.py (annotation targets and free space).
Coordinates are PDF points from the slide's TOP-LEFT (pdfplumber convention).
"""
import json
import math
import os
import re
import subprocess
from collections import Counter

import pdfplumber
from pypdf import PdfReader

from fonts import family_of

VERSION = 2
TITLE_ZONE = 0.33      # the title is looked for in the top third of the slide
EDGE_ZONE = 0.08       # running header / footer bands
BULLETS = '•●○◦▪■□►▸➢➤✓✔-–—*·'
STOP = set('''a an the and or of to in on for with by from at as is are was were be been being this that these those it its
which what when where who how why not no yes can will would should could may might must do does did has have had into
than then there their them they we you your our us he she his her i if else so such each any all both either neither
over under per via also more most less least only just very same other another between within without about above below
up down out one two three four five six seven eight nine ten first second third use used using given find show let
following example examples slide slides figure fig chapter module unit lecture part section page'''.split())
ADMIN = re.compile(r'^\s*(thank|questions?\b|q\s*&\s*a|any questions|references?|bibliography|acknowledg)', re.I)
AGENDA = re.compile(r'^\s*(agenda|outline|contents|table of contents|overview|plan of (the )?(talk|lecture))\b', re.I)
SUMMARY = re.compile(r'^\s*(summary|recap|review|conclusions?|key takeaways)\b', re.I)


# ---------------------------------------------------------------------------------------------------- reading

def _hex(color):
    """pdfplumber colour (gray, rgb or cmyk tuple) -> '#RRGGBB'; None if unknown."""
    if color is None:
        return None
    if isinstance(color, (int, float)):
        color = (color,)
    try:
        c = [float(v) for v in color]
    except (TypeError, ValueError):
        return None
    if len(c) == 1:
        rgb = (c[0],) * 3
    elif len(c) == 3:
        rgb = c
    elif len(c) == 4:
        k = c[3]
        rgb = tuple((1 - v) * (1 - k) for v in c[:3])
    else:
        return None
    return '#' + ''.join(f'{max(0, min(255, round(v * 255))):02X}' for v in rgb)


def _line_style(chars):
    """Most common font, size and colour of the visible characters of a line."""
    vis = [ch for ch in chars if ch['text'].strip()] or chars
    font = Counter(ch['fontname'] for ch in vis).most_common(1)[0][0]
    size = Counter(round(ch['size'], 1) for ch in vis).most_common(1)[0][0]
    color = Counter(_hex(ch.get('non_stroking_color')) for ch in vis).most_common(1)[0][0]
    fam, bold, italic = family_of(font)
    return dict(font=fam, pdf_font=font.split('+')[-1], bold=bold, italic=italic, size=size, color=color or '#000000')


def _bullet(line):
    """(bullet character, its colour) if the line starts with a bullet, else (None, None)."""
    chars = [ch for ch in line['chars'] if ch['text'].strip()]
    if not chars:
        return None, None
    first = chars[0]
    symbol_font = any(k in first['fontname'].lower() for k in ('wingding', 'symbol', 'webding'))
    if first['text'] in BULLETS or symbol_font:
        return ('•' if symbol_font else first['text']), _hex(first.get('non_stroking_color'))
    return None, None


def _terms(text):
    words = re.findall(r'[a-zA-Z][a-zA-Z\-]{2,}', text.lower())
    return Counter(w for w in words if w not in STOP)


def _ocr_title(pdf_path, page_no, tmp_dir):
    """OCR the slide when it has no text (image-only slide). Needs pdftoppm and tesseract; returns '' if missing."""
    png = os.path.join(tmp_dir, f'_ocr_{page_no}')
    try:
        subprocess.run(['pdftoppm', '-f', str(page_no), '-l', str(page_no), '-r', '100', '-png', '-singlefile',
                        pdf_path, png], check=True, capture_output=True)
        out = subprocess.run(['tesseract', png + '.png', '-'], capture_output=True, text=True).stdout
        os.remove(png + '.png')
        return ' / '.join(l.strip() for l in out.splitlines() if l.strip())[:120]
    except (OSError, subprocess.CalledProcessError):
        return ''


def read_page(page, page_no):
    """Everything the map records about one slide (without the deck-wide fields, see build())."""
    pw, ph = float(page.width), float(page.height)
    lines = []
    for ln in page.extract_text_lines(return_chars=True):
        if not ln['text'].strip():
            continue
        bullet, bcolor = _bullet(ln)
        lines.append(dict(text=ln['text'].strip(), x0=round(ln['x0'], 1), top=round(ln['top'], 1),
                          x1=round(ln['x1'], 1), bottom=round(ln['bottom'], 1), bullet=bullet, bullet_color=bcolor,
                          **_line_style(ln['chars'])))

    # title: the largest text in the top third (several lines if a title wraps)
    zone = [l for l in lines if l['top'] < ph * TITLE_ZONE and l['top'] > ph * 0.01]
    title = None
    if zone:
        size = max(l['size'] for l in zone)
        tl = sorted([l for l in zone if l['size'] >= size - 0.5], key=lambda l: l['top'])
        group = [tl[0]]
        for l in tl[1:]:
            if l['top'] - group[-1]['bottom'] < size * 0.8:
                group.append(l)
        mid = (min(l['x0'] for l in group) + max(l['x1'] for l in group)) / 2
        title = dict(text=' '.join(l['text'] for l in group), size=size, font=group[0]['font'],
                     pdf_font=group[0]['pdf_font'], bold=group[0]['bold'], italic=group[0]['italic'],
                     color=group[0]['color'], top=group[0]['top'], bottom=group[-1]['bottom'],
                     x0=min(l['x0'] for l in group), x1=max(l['x1'] for l in group),
                     align='c' if abs(mid - pw / 2) < pw * 0.06 else ('r' if mid > pw * 0.6 else 'l'))
        title_ids = {id(l) for l in group}
    else:
        title_ids = set()

    header = [l for l in lines if l['bottom'] < ph * EDGE_ZONE and id(l) not in title_ids]
    footer = [l for l in lines if l['top'] > ph * (1 - EDGE_ZONE)]
    body = [l for l in lines if id(l) not in title_ids and l not in header and l not in footer]
    slide_no = None
    for l in header + footer:
        if re.fullmatch(r'\d{1,4}', l['text']):
            slide_no = int(l['text'])

    body_style = None
    if body:
        key = Counter((l['font'], l['size'], l['color']) for l in body).most_common(1)[0][0]
        body_style = dict(font=key[0], size=key[1], color=key[2])
    bullets = []
    for l in body:
        if l['bullet']:
            level = 0 if not bullets else (1 if l['x0'] > bullets[0]['x0'] + 8 else 0)
            bullets.append(dict(char=l['bullet'], color=l['bullet_color'], x0=l['x0'], level=level, size=l['size']))

    images = [dict(x0=round(i['x0'], 1), top=round(i['top'], 1), x1=round(i['x1'], 1), bottom=round(i['bottom'], 1))
              for i in page.images]
    rects = []
    for r in page.rects:
        fill = _hex(r.get('non_stroking_color')) if r.get('fill') else None
        if fill or r.get('stroke'):
            rects.append(dict(x0=round(r['x0'], 1), top=round(r['top'], 1), x1=round(r['x1'], 1),
                              bottom=round(r['bottom'], 1), fill=fill,
                              stroke=_hex(r.get('stroking_color')) if r.get('stroke') else None))
    tables = []
    if len(page.rects) + len(page.lines) >= 6:
        for t in page.find_tables():
            x0, top, x1, bottom = t.bbox
            if (x1 - x0) * (bottom - top) > 0.7 * pw * ph or len(t.rows) < 2:
                continue                       # the slide background or a band, not a table
            tables.append(dict(x0=round(x0, 1), top=round(top, 1), x1=round(x1, 1), bottom=round(bottom, 1),
                               rows=len(t.rows)))

    text_all = ' '.join(l['text'] for l in lines)
    ttext = title['text'] if title else ''
    kind = 'content'
    if ADMIN.search(ttext):
        kind = 'admin'
    elif AGENDA.search(ttext):
        kind = 'agenda'
    elif SUMMARY.search(ttext):
        kind = 'summary'
    return dict(page=page_no, w=round(pw, 1), h=round(ph, 1), title=title, lines=lines,
                header=' | '.join(l['text'] for l in header), footer=' | '.join(l['text'] for l in footer
                                                                               if not re.fullmatch(r'\d{1,4}', l['text'])),
                slide_no=slide_no, body=body_style, bullets=bullets, n_body=len(body), images=images, rects=rects,
                tables=tables, kind=kind, terms=dict(_terms(text_all).most_common(40)), ocr=False)


def build(pdf_path, ocr=False, tmp_dir='.'):
    """Read the whole deck. ocr=True OCRs image-only slides (needs pdftoppm + tesseract)."""
    reader = PdfReader(pdf_path)
    outline = [(b.title, reader.get_destination_page_number(b) + 1) for b in reader.outline if not isinstance(b, list)]
    pages = []
    with pdfplumber.open(pdf_path) as doc:
        for i, page in enumerate(doc.pages, 1):
            rec = read_page(page, i)
            if ocr and not rec['lines']:
                text = _ocr_title(pdf_path, i, tmp_dir)
                if text:
                    rec['title'] = dict(text=text, size=0, font='Sans', bold=False, italic=False, color='#000000',
                                        top=0, bottom=0, x0=0, x1=0, align='c', pdf_font='')
                    rec['terms'] = dict(_terms(text).most_common(40))
                    rec['ocr'] = True
            pages.append(rec)
    sizes = sorted(p['title']['size'] for p in pages if p['title'] and p['title']['size'])
    median_title = sizes[len(sizes) // 2] if sizes else 0
    for p in pages:                        # a divider is a slide with a big title and almost nothing else
        big = p['title'] and p['title']['size'] >= median_title * 1.1
        if p['kind'] == 'content' and p['title'] and p['n_body'] <= 2 and (big or p['n_body'] == 0):
            p['kind'] = 'divider'
    return dict(version=VERSION, source=os.path.abspath(pdf_path), mtime=os.path.getmtime(pdf_path),
                n=len(pages), outline=outline, median_title_size=median_title, pages=pages)


def load_or_build(pdf_path, cache_path, ocr=False):
    """The cached map if it is current for this PDF, else build and save it."""
    if os.path.exists(cache_path):
        with open(cache_path, encoding='utf-8') as fh:
            m = json.load(fh)
        if m.get('version') == VERSION and m.get('source') == os.path.abspath(pdf_path) \
                and abs(m.get('mtime', 0) - os.path.getmtime(pdf_path)) < 1:
            return m
    m = build(pdf_path, ocr=ocr, tmp_dir=os.path.dirname(os.path.abspath(cache_path)))
    os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as fh:
        json.dump(m, fh, ensure_ascii=False, indent=0)
    return m


# ---------------------------------------------------------------------------------------------------- queries

def page(m, n):
    return m['pages'][n - 1]


def title_text(m, n):
    p = page(m, n)
    return p['title']['text'] if p['title'] else ''


def suggest(m, text, k=5, pages=None):
    """Slides most likely to teach the topic of `text` (a question), best first: [(page, score, title)].
    Scores shared key terms, weighting rare terms higher. Claude reviews the result; it is a shortlist, not an answer."""
    q = _terms(text)
    if not q:
        return []
    df = Counter()
    for p in m['pages']:
        df.update(set(p['terms']))
    n = m['n']
    out = []
    for p in m['pages']:
        if pages and p['page'] not in pages:
            continue
        if p['kind'] in ('admin', 'agenda'):
            continue
        s = sum(math.log(1 + n / (1 + df[t])) * min(q[t], 3) for t in q if t in p['terms'])
        title = (p['title'] or {}).get('text', '')
        s += 0.5 * sum(1 for t in q if t in title.lower())
        if s > 0:
            out.append((p['page'], round(s, 2), title))
    return sorted(out, key=lambda x: -x[1])[:k]


def find_text(m, n, text):
    """Bounding box (x0, top, x1, bottom) of the first line(s) on slide n containing `text` (case-insensitive)."""
    t = text.lower()
    for l in page(m, n)['lines']:
        if t in l['text'].lower():
            return (l['x0'], l['top'], l['x1'], l['bottom'])
    return None
