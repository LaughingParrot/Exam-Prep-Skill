"""One slide, read from its text layer: lines with their styles, title, bullets, tables, figures (read_slide)."""

import re
from collections import Counter

from examprep.drawing.typeset import family_of, style_of
from examprep.reading.slide_kinds import kind_of, terms
from examprep.reading.text import (
    EDGE_ZONE,
    LEAD_UNREADABLE,
    UNREADABLE,
    area,
    has_figure,
    is_blank,
    symbol_decoded,
    word_gap,
)

TITLE_ZONE = 0.33  # the title is looked for in the top third
BULLETS = '•●○◦▪■□►▸➢➤✓✔-–—*·'
PAGE_NO = re.compile(r'\d{1,4}')  # a line that is only this is a printed slide number


def _hex(color):
    """pdfplumber colour (grey, RGB or CMYK) -> '#RRGGBB', or None."""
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
        rgb = tuple((1 - v) * (1 - c[3]) for v in c[:3])
    else:
        return None
    return '#' + ''.join(f'{max(0, min(255, round(v * 255))):02X}' for v in rgb)


def _line_style(chars):
    """Most common font, size and colour of a line's visible characters."""
    vis = [ch for ch in chars if ch['text'].strip()] or chars
    font = Counter(ch['fontname'] for ch in vis).most_common(1)[0][0]
    fam, bold, italic = family_of(font)
    return dict(
        font=fam,
        pdf_font=font.split('+')[-1],
        bold=bold,
        italic=italic,
        size=Counter(round(ch['size'], 1) for ch in vis).most_common(1)[0][0],
        color=Counter(_hex(ch.get('non_stroking_color')) for ch in vis).most_common(1)[0][0] or '#000000',
    )


def _bullet(line):
    """(bullet character, its colour) if the line starts with a bullet, else (None, None)."""
    chars = [ch for ch in line['chars'] if ch['text'].strip()]
    if not chars:
        return None, None
    first = chars[0]
    symbol_font = any(
        k in first['fontname'].lower() for k in ('wingding', 'symbol', 'webding', 'dingbat')
    ) or re.fullmatch(UNREADABLE, first['text'])
    if 'symbol' in first['fontname'].lower() and not re.fullmatch(UNREADABLE, first['text']):
        symbol_font = False  # a decoded Symbol character (∈, Σ) is text; its bullet decodes to •
    if first['text'] in BULLETS or symbol_font:
        return ('•' if symbol_font else first['text']), _hex(first.get('non_stroking_color'))
    return None, None


def _join_bullets(lines):
    """A bullet drawn apart from its text (in its own font, often a dingbat) is extracted as a line of its own: join it
    to the text that starts just right of it on the same row, so the line keeps its bullet and the bullet's colour does
    not count as text."""
    lone = [ln for ln in lines if ln['bullet'] and len(re.sub(r'\s', '', ln['text'])) <= 2]
    for b in lone:
        mid = (b['top'] + b['bottom']) / 2
        right = [
            ln
            for ln in lines
            if ln not in lone
            and abs((ln['top'] + ln['bottom']) / 2 - mid) < b['size'] * 0.5
            and 0 <= ln['x0'] - b['x1'] < b['size'] * 3
        ]
        if right:
            t = min(right, key=lambda ln: ln['x0'])
            t.update(text=f"{b['bullet']} {t['text']}", x0=b['x0'], bullet=b['bullet'], bullet_color=b['bullet_color'])
            lines.remove(b)
        else:
            b['text'] = b['bullet']
    return lines


def printed_number(lines):
    """The printed slide number: the first of the lines that is only a number, or None."""
    return next((int(ln['text']) for ln in lines if PAGE_NO.fullmatch(ln['text'])), None)


def running_lines(lines):
    """Running header or footer lines as one text, without a printed slide number."""
    return ' | '.join(ln['text'] for ln in lines if not PAGE_NO.fullmatch(ln['text']))


def bullet_levels(body, plain=False):
    """The bullets of a slide's body lines: level 1 when indented past the first bullet, else 0. plain=True records the
    model's reading, which knows no bullet characters or colours."""
    bullets = []
    for ln in body:
        if ln['bullet']:
            level = 0 if not bullets else (1 if ln['x0'] > bullets[0]['x0'] + 8 else 0)
            bullets.append(
                dict(
                    char='•' if plain else ln['bullet'],
                    color=None if plain else ln['bullet_color'],
                    x0=ln['x0'],
                    level=level,
                    size=ln['size'],
                )
            )
    return bullets


def line_align(x0, x1, w):
    """Alignment of a line from x0 to x1 on a page of width w: 'l', 'c' or 'r'."""
    mid = (x0 + x1) / 2
    return 'c' if abs(mid - w / 2) < w * 0.06 else ('r' if mid > w * 0.6 else 'l')


def _box(o):
    """x0, top, x1 and bottom of a pdfplumber object, rounded for the cache."""
    return {k: round(o[k], 1) for k in ('x0', 'top', 'x1', 'bottom')}


def _read_lines(page):
    """The text lines of a pdfplumber page: text, box, bullet and its colour, font, size and colour. Symbol-font
    characters are decoded, the page's own word gap is used when its text has no spaces, and a bullet drawn apart is
    joined to its text."""
    tolerance, lines = word_gap(page.chars), []
    for raw in page.extract_text_lines(return_chars=True, **({'x_tolerance': tolerance} if tolerance else {})):
        raw['text'] = symbol_decoded(raw['text'], raw['chars'])
        for ch in raw['chars']:
            ch['text'] = symbol_decoded(ch['text'], [ch])
        if raw['text'].strip():
            bullet, colour = _bullet(raw)
            text = LEAD_UNREADABLE.sub('• ' if bullet else '', raw['text'].strip(), count=1)
            lines.append(dict(text=text, **_box(raw), bullet=bullet, bullet_color=colour, **_line_style(raw['chars'])))
    return _join_bullets(lines)


def _title_lines(lines, ph):
    """The lines of the slide's title: the largest text in the top third, several lines if it wraps; [] if there is
    none."""
    zone = [ln for ln in lines if ph * 0.01 < ln['top'] < ph * TITLE_ZONE]
    if not zone:
        return []
    size = max(ln['size'] for ln in zone)
    largest = sorted((ln for ln in zone if ln['size'] >= size - 0.5), key=lambda ln: ln['top'])
    group = largest[:1]
    for ln in largest[1:]:
        if ln['top'] - group[-1]['bottom'] < size * 0.8:
            group.append(ln)
    return group


def _title_record(group, pw):
    """The title as the map stores it, from its lines: joined text, the first line's style, the box and the
    alignment."""
    if not group:
        return None
    first, x0, x1 = group[0], min(ln['x0'] for ln in group), max(ln['x1'] for ln in group)
    return dict(
        text=' '.join(ln['text'] for ln in group),
        size=max(ln['size'] for ln in group),
        **{k: first[k] for k in ('font', 'pdf_font', 'bold', 'italic', 'color')},
        top=min(ln['top'] for ln in group),
        bottom=max(ln['bottom'] for ln in group),
        x0=x0,
        x1=x1,
        align=line_align(x0, x1, pw),
    )


def _read_tables(page):
    """The boxes and row counts of the ruled tables on a page; the slide's background or a band is not a table."""
    if len(page.rects) + len(page.lines) < 6:
        return []
    found = []
    for t in page.find_tables():
        box = dict(zip(('x0', 'top', 'x1', 'bottom'), t.bbox))
        if area(box) <= 0.7 * float(page.width) * float(page.height) and len(t.rows) >= 2:
            found.append(dict(_box(box), rows=len(t.rows)))
    return found


def read_slide(page, page_no):
    """The record of one slide, read from its text layer and drawn objects (a pdfplumber page). Its fields are what
    SlideMap.pages holds: page, w, h, blank, title, lines, header, footer, slide_no, body (the dominant text style),
    bullets, n_body (number of body lines), images, rects, tables, figure, kind, terms, source ('text') and read (None:
    no reading merged yet)."""
    pw, ph = float(page.width), float(page.height)
    lines = _read_lines(page)
    heading = _title_lines(lines, ph)
    title, in_title = _title_record(heading, pw), {id(ln) for ln in heading}
    header = [ln for ln in lines if ln['bottom'] < ph * EDGE_ZONE and id(ln) not in in_title]
    footer = [ln for ln in lines if ln['top'] > ph * (1 - EDGE_ZONE)]
    edges = {id(ln) for ln in header + footer}
    body = [ln for ln in lines if id(ln) not in in_title | edges]
    style = style_of(body)
    rects = [
        dict(
            _box(r),
            fill=_hex(r.get('non_stroking_color')) if r.get('fill') else None,
            stroke=_hex(r.get('stroking_color')) if r.get('stroke') else None,
        )
        for r in page.rects
        if r.get('fill') or r.get('stroke')
    ]
    blank = not lines and is_blank(page)
    return dict(
        page=page_no,
        w=round(pw, 1),
        h=round(ph, 1),
        blank=blank,
        title=title,
        lines=lines,
        header=' | '.join(ln['text'] for ln in header),
        footer=running_lines(footer),
        slide_no=printed_number(reversed(header + footer)),
        body=dict(zip(('font', 'size', 'color'), style)) if style else None,
        bullets=bullet_levels(body),
        n_body=len(body),
        images=[_box(i) for i in page.images],
        rects=rects,
        tables=_read_tables(page),
        figure=has_figure(page),
        kind='admin' if blank else kind_of(title['text'] if title else ''),
        terms=dict(terms(' '.join(ln['text'] for ln in lines)).most_common(40)),
        source='text',
        read=None,
    )
