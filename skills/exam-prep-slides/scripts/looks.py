"""Templates: what an inserted slide looks like, measured from the deck or registered by hand.

A template is a dict describing a look. Positions are PDF points from the slide's top-left.
  page (w, h) | background '#RRGGBB' or None, background_image path or None
  rects [(x, top, w, h, '#RRGGBB')] bands | images [(png, x, top, w, h)] logos
  tfont tbold titalic tsize tcolor talign ttop tx    the title (ttop = top of its text, tx = its left edge)
  font size body                                     the body text
  bullet bcolor bullet2 b2color                      the bullets of levels 0 and 1
  content_top margin_l margin_r                      the content area
  accent                                             the colour of table and diagram titles
  table dict(font, size, color, header_fill, grid)   the table style
  title_right foot_top foot_zone                     limits set by the background (measured; not needed by hand)

  from_map()           measures the look of one slide from the slide map
  register_template()  adds one by hand
  sized()              fits one to a page size
  describe()           says what one looks like in words (scan.py slides --style)
"""
import functools
import os
from collections import Counter

from PIL import Image, ImageChops
from reportlab.lib.colors import Color, HexColor, black

import typeset as ts
from base import UserError, render_page
from reading import area


def col(c):
    """Colour from '#RRGGBB', a ReportLab colour, or None (black)."""
    if c is None:
        return black
    return c if isinstance(c, Color) else HexColor(c)


def hexstr(c):
    """'#RRGGBB' from a ReportLab colour or such a string; None is black."""
    if c is None:
        return '#000000'
    if isinstance(c, str):
        return c
    return '#%02X%02X%02X' % tuple(round(v * 255) for v in (c.red, c.green, c.blue))


def luminance(c):
    """Relative luminance of a colour, from 0 (black) to 1 (white), as WCAG defines it."""
    c = col(c)
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.red, c.green, c.blue)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def readable(ink, ground, ratio=3):
    """ink, or black or white if ink is hard to read on ground (contrast under ratio:1; small print needs 4.5)."""
    a, b = sorted((luminance(ink), luminance(ground)))
    if (b + 0.05) / (a + 0.05) >= ratio:
        return ink
    return '#000000' if luminance(ground) > 0.18 else '#FFFFFF'


# ---------------------------------------------------------------------------------------------------- templates

DEFAULT_TABLE = dict(font='Sans', size=None, color='#000000', header_fill='#E8EDF4', grid='#7F7F7F')
BASE = dict(
    page=(720, 540), background=None, background_image=None, rects=[], images=[],
    tfont='Sans', tbold=False, titalic=False, tsize=32, tcolor='#000000', talign='c', ttop=34, tx=None,
    font='Sans', size=18, body='#000000', bullet='•', bcolor='#000000', bullet2='–', b2color='#000000',
    content_top=95, margin_l=40, margin_r=40, accent='#1F3864', table=DEFAULT_TABLE, title_right=None, foot_top=None, foot_zone=None,
)
TEMPLATES = {}


def register_template(name, **look):
    """Add or replace a template by hand and return its name; give that name to look() in config.py to use it.
      name    any name; it must not start with 'auto:' (the measured looks)
      **look  the fields that differ from the neutral defaults (BASE, a 720 x 540 page); every field is listed at the top of this module
    Raises a UserError that lists the allowed fields when one is unknown."""
    unknown = set(look) - set(BASE)
    if unknown:
        raise UserError(f'template {name!r}: unknown fields {sorted(unknown)}; allowed: {sorted(BASE)}')
    t = dict(BASE, **look)
    t['table'] = dict(DEFAULT_TABLE, **(look.get('table') or {}))
    TEMPLATES[name] = t
    return name


register_template('plain')


def sized(name, page_size):
    """Name of the template `name` fitted to page_size (registered on first use)."""
    if name not in TEMPLATES:
        known = ', '.join(sorted(k for k in TEMPLATES if '@' not in k and not k.startswith('auto:')))
        raise UserError(f'unknown template {name!r}; known: {known}. Register it with register_template(...), or drop look() to copy the deck.')
    t = TEMPLATES[name]
    if tuple(round(v) for v in page_size) == tuple(round(v) for v in t['page']):
        return name
    key = f'{name}@{round(page_size[0])}x{round(page_size[1])}'
    if key not in TEMPLATES:
        sx, sy = page_size[0] / t['page'][0], page_size[1] / t['page'][1]
        k = min(sx, sy)
        TEMPLATES[key] = dict(t, page=tuple(page_size), tsize=t['tsize'] * k, ttop=t['ttop'] * sy, content_top=t['content_top'] * sy,
                              margin_l=t['margin_l'] * sx, margin_r=t['margin_r'] * sx, size=t['size'] * k, tx=t['tx'] * sx if t['tx'] else None,
                              title_right=t['title_right'] * sx if t['title_right'] else None,
                              foot_top=t['foot_top'] * sy if t['foot_top'] else None,
                              foot_zone=(t['foot_zone'][0] * sy, t['foot_zone'][1] * sy, t['foot_zone'][2] * sx) if t['foot_zone'] else None,
                              rects=[(x * sx, y * sy, w * sx, h * sy, c) for x, y, w, h, c in t['rects']],
                              images=[(p, x * sx, y * sy, w * sx, h * sy) for p, x, y, w, h in t['images']])
    return key


def _nearest_slide(smap, n, test, reach=40):
    """The record of the slide closest to n (n itself first) for which test(record) is true, or None."""
    for d in range(reach + 1):
        for k in (n - d, n + d) if d else (n,):
            if 1 <= k <= smap.n and test(smap.page(k)):
                return smap.page(k)
    return None


def _background(pdf_path, p, tmp):
    """(solid colour or None, background picture path or None) of a slide."""
    img = render_page(pdf_path, p['page'], 36)
    w, h = img.size
    border = [img.getpixel((x, y)) for x in range(0, w, 3) for y in (int(h * 0.5), h - 2)] + [img.getpixel((x, y)) for y in range(0, h, 3) for x in (1, w - 2)]
    common, count = max(((c, border.count(c)) for c in set(border)), key=lambda x: x[1])
    if count / len(border) > 0.6:
        hexc = '#%02X%02X%02X' % common
        return (None if hexc in ('#FFFFFF', '#FEFEFE') else hexc), None
    if any(area(i) > 0.6 * p['w'] * p['h'] for i in p['images']):
        path = _slide_picture(pdf_path, p['page'], tmp)     # a full-slide picture: take the embedded image itself
        if path:
            return None, path
    return '#%02X%02X%02X' % common, None


@functools.cache
def _slide_picture(pdf_path, page_no, tmp):
    """The background of a slide whose background is a picture, as a PNG in folder tmp; None if it has no such picture.
    With pdfium (which pdfplumber already uses), the slide is drawn without its text and without every object smaller than a quarter of the
    slide (and every picture smaller than 60% of it), at any depth: what is left is the picture together with anything laid over it
    (a faded white wash, a tint), as the slide shows it.
    Without pdfium, the largest embedded picture is taken as it is stored."""
    try:
        return _picture_by_pdfium(pdf_path, page_no, os.path.join(tmp, f'bg_{page_no}.png'))
    except (ImportError, AttributeError):
        return _picture_embedded(pdf_path, page_no, tmp)


def _picture_by_pdfium(pdf_path, page_no, path):
    """_slide_picture drawn by pdfium into path."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    doc = pdfium.PdfDocument(pdf_path)
    try:
        page = doc[page_no - 1]
        whole = page.get_width() * page.get_height()

        def share(o):
            """Share of the slide an object covers."""
            x0, y0, x1, y1 = o.get_bounds() if hasattr(o, 'get_bounds') else o.get_pos()        # pypdfium2 5 / 4
            return (x1 - x0) * (y1 - y0) / whole

        def content(o):
            """Text, everything small, and a picture smaller than a background (a pasted diagram)."""
            return o.type == raw.FPDF_PAGEOBJ_TEXT or share(o) < (0.6 if o.type == raw.FPDF_PAGEOBJ_IMAGE else 0.25)

        objects = [o for o in page.get_objects(max_depth=8) if o.type != raw.FPDF_PAGEOBJ_FORM]
        if not any(o.type == raw.FPDF_PAGEOBJ_IMAGE and share(o) >= 0.6 for o in objects):
            return None
        for o in reversed([o for o in objects if content(o)]):
            if o.level == 0:
                page.remove_obj(o)
            else:
                raw.FPDFFormObj_RemoveObject(o.container.raw, o.raw)
        page.render(scale=2).to_pil().convert('RGB').save(path)
        return path
    finally:
        doc.close()


def _picture_embedded(pdf_path, page_no, tmp):
    """_slide_picture without pdfium: the largest picture embedded in the page, saved in folder tmp."""
    from pypdf import PdfReader
    pictures = PdfReader(pdf_path).pages[page_no - 1].images
    if not pictures:
        return None
    largest = max(pictures, key=lambda i: len(i.data))
    path = os.path.join(tmp, f'bg_{page_no}{os.path.splitext(largest.name)[1] or ".png"}')
    with open(path, 'wb') as fh:
        fh.write(largest.data)
    return path


def _near(smap, p, reach=4):
    """The slides around slide p, without it."""
    return [smap.page(k) for k in range(p['page'] - reach, p['page'] + reach + 1) if 1 <= k <= smap.n and k != p['page']]


def _thumbnail(path):
    """A small grey copy of a picture file, enough to tell whether two backgrounds are the same."""
    return Image.open(path).convert('L').resize((64, 48))


def _repeats(smap, p, picture, tmp):
    """True if a nearby slide has the same background picture. A full-slide picture found on one slide only is that slide's content
    (an infographic, a photo, a scan), and text over it could not be read."""
    mine, near = _thumbnail(picture), _near(smap, p)
    for q in near:
        other = _slide_picture(smap.pdf, q['page'], tmp) if q['images'] else None
        if other and sum(ImageChops.difference(mine, _thumbnail(other)).histogram()[32:]) < 0.05 * 64 * 48:
            return True
    return not near


def _ground_slide(smap, n, tmp):
    """The slide whose background slide n's look takes: n, or the nearest content slide if n is covered by a picture of its own."""
    def usable(q):
        picture = _background(smap.pdf, q, tmp)[1]
        return not picture or _repeats(smap, q, picture, tmp)
    p = smap.page(n)
    return p if usable(p) else _nearest_slide(smap, n, lambda q: q['kind'] == 'content' and usable(q))


def _decor(pdf_path, p, tmp, background, near=()):
    """Bands and logos near the top and bottom edges, which slides of one look repeat. A band or small image counts only when a
    nearby slide (near) has one in the same place: a diagram drawn from small pieces can reach the edge bands too."""
    rects, images = [], []
    top_band, bottom_band = p['h'] * 0.25, p['h'] * 0.85

    def at_edge(o):
        return o['bottom'] <= top_band or o['top'] >= bottom_band

    def repeated(o, kind):
        return not near or any(all(abs(o[k] - other[k]) < 3 for k in ('x0', 'top', 'x1', 'bottom')) for q in near for other in q[kind])

    for r in p['rects']:
        if r['fill'] and r['fill'] != background and area(r) <= 0.5 * p['w'] * p['h'] and at_edge(r) and repeated(r, 'rects'):
            rects.append((r['x0'], r['top'], r['x1'] - r['x0'], r['bottom'] - r['top'], r['fill']))
    small = [i for i in p['images'] if area(i) < 0.25 * p['w'] * p['h'] and at_edge(i) and repeated(i, 'images')]
    if small:
        dpi = 200
        img, k = render_page(pdf_path, p['page'], dpi), dpi / 72
        for j, i in enumerate(small):
            path = os.path.join(tmp, f'logo_{p["page"]}_{j}.png')
            img.crop((int(i['x0'] * k), int(i['top'] * k), int(i['x1'] * k), int(i['bottom'] * k))).save(path)
            images.append((path, i['x0'], i['top'], i['x1'] - i['x0'], i['bottom'] - i['top']))
    return rects, images


def _table_style(smap, n):
    """Style of the table on the nearest slide that has one (the defaults if the deck has none)."""
    p = _nearest_slide(smap, n, lambda q: q['tables'])
    style = dict(DEFAULT_TABLE)
    if not p:
        return style
    t = p['tables'][0]
    inside = [ln for ln in p['lines'] if ln['top'] >= t['top'] - 1 and ln['bottom'] <= t['bottom'] + 1]
    if inside:
        font = inside[0]['font']            # a table in a code face is program output: ours then take the body font
        style.update(font=None if font.startswith('Mono') else font, size=inside[0]['size'], color=inside[-1]['color'])
    row_h = (t['bottom'] - t['top']) / max(1, t['rows'])
    for r in p['rects']:
        if r['fill'] and r['top'] >= t['top'] - 1 and r['bottom'] <= t['top'] + row_h + 1 and r['x1'] - r['x0'] > 10:
            style['header_fill'] = r['fill']
        if r['stroke'] and t['top'] - 1 <= r['top'] <= t['bottom']:
            style['grid'] = r['stroke']
    return style


def _prose(q):
    """A slide's running text: below its title, above its footer, outside its tables (a centred table would make a narrow column)."""
    def in_table(ln):
        return any(t['x0'] - 2 <= ln['x0'] and ln['x1'] <= t['x1'] + 2 and t['top'] - 2 <= ln['top'] and ln['bottom'] <= t['bottom'] + 2 for t in q['tables'])
    return [ln for ln in q['lines'] if ln.get('role', 'body') not in ('title', 'header', 'footer') and (not q['title'] or ln['top'] > q['title']['bottom'])
            and ln['top'] < q['h'] * 0.92 and not in_table(ln)]


def _measured(smap, n, test):
    """The nearest slide passing test whose style was measured from its text layer; a slide the model read has no measured fonts or
    colours, so it is used only when no slide has a text layer."""
    return _nearest_slide(smap, n, lambda q: q['source'] == 'text' and test(q)) or _nearest_slide(smap, n, test)


def _ink_right(png, w, h, top, size):
    """Where a logo baked into a background picture starts, level with the title: the leftmost run of inked columns in the right half
    of the title band (None if there is none)."""
    im = Image.open(png).convert('L')
    kx, ky = im.width / w, im.height / h
    band = im.crop((int(w * 0.5 * kx), int(max(0, top - size * 0.2) * ky), im.width, int(min(h, top + size * 1.2) * ky)))
    px, bw, bh = band.load(), band.width, band.height
    inked = [sum(px[x, y] < 160 for y in range(bh)) > 0.08 * bh for x in range(bw)]
    run = max(2, int(4 * kx))
    for x in range(bw - run):
        if all(inked[x:x + run]):
            return w * 0.5 + x / kx
    return None


RULE = 0.02          # a bottom band at most this share of the page high is a rule: the deck's footer sits in the strip below it
FOOT_ZONE = 12       # points: the least height of that strip


def _foot_zone(top, bottom, right, w):
    """(top, bottom, right) of the strip under a bottom rule where footer lines go, or None when it is too low, or a logo or
    other content starts in its left 40%."""
    return (top, bottom, right) if bottom - top >= FOOT_ZONE and right >= 0.4 * w else None


def _ink_bottom(png, w, h):
    """(top, zone) of a band baked into the bottom of a background picture. top: the topmost row in the lowest 15% of the page
    that is coloured or dark across more than 40% of its width (None if there is none). zone: when that band is a rule (at most
    RULE of the page high), the free strip under it, down to the next such row or the page's edge and right as far as the first
    ink (a logo): (top, bottom, right) in points, or None."""
    im = Image.open(png).convert('RGB')
    kx, ky = im.width / w, im.height / h
    px = im.load()
    step = max(1, im.width // 400)
    cols = range(0, im.width, step)

    def inked(x, y):
        return min(px[x, y]) < 180 or max(px[x, y]) - min(px[x, y]) > 80

    def wide(y):
        return sum(1 for x in cols if inked(x, y)) > 0.4 * len(cols)

    top = next((y for y in range(int(im.height * 0.85), im.height) if wide(y)), None)
    if top is None:
        return None, None
    end = next((y for y in range(top, im.height) if not wide(y)), im.height)
    if (end - top) / ky > RULE * h:
        return top / ky, None
    stop = next((y for y in range(end, im.height) if wide(y)), im.height)
    rows = range(end + 1, stop - 1)
    right = next((x for x in cols if any(inked(x, y) for y in rows)), im.width)
    return top / ky, _foot_zone((end + 1) / ky, (stop - 1) / ky, right / kx, w)


def _rule_zone(rects, images, w, h):
    """The free strip under the lowest rule among the bands copied from the deck (as _ink_bottom's zone), or None."""
    rules = [(top, top + rh) for x, top, rw, rh, _ in rects if top > h * 0.85 and rh <= RULE * h and rw > 0.4 * w]
    if not rules:
        return None
    _, below = max(rules)
    boxes = [(x, top, bw, bh) for x, top, bw, bh, _ in rects] + [(x, top, bw, bh) for _, x, top, bw, bh in images]
    stop = min([top for x, top, bw, bh in boxes if top >= below and bw > 0.4 * w] + [h])
    right = min([x for x, top, bw, bh in boxes if top < stop and top + bh > below and bw <= 0.4 * w] + [w])
    return _foot_zone(below, stop, right, w)


@functools.cache
def _usual_title(smap):
    """A test for a title in the deck's most common title style (font, size and height on the page); every title passes when
    the deck has no measured titles."""
    votes = Counter((q['title']['font'], q['title']['italic'], q['title']['bold'], round(q['title']['size']), round(q['title']['top'] / 10))
                    for q in smap.pages if q['source'] == 'text' and q['kind'] == 'content' and q['title'] and q['title']['size'])
    if not votes:
        return lambda t: True
    font, italic, bold, size, top = votes.most_common(1)[0][0]
    return lambda t: (t['font'] == font and t['italic'] == italic and t['bold'] == bold and abs(t['size'] - size) <= 0.1 * size
                      and abs(t['top'] - top * 10) <= 20)


@functools.cache
def _usual_body(smap):
    """The deck's most common body text style (font, size, colour) over its measured content slides, or None."""
    return ts.style_of([ln for q in smap.pages if q['source'] == 'text' and q['kind'] == 'content' for ln in _prose(q)])


def from_map(smap, n, tmp):
    """Name of the template that copies the look of slide n, measured on first use.
      smap  the deck's slidemap.SlideMap      n  slide number      tmp  folder for cropped logos and backgrounds; it must outlive the build
    Anything slide n lacks (a title, bullets, a table) comes from the nearest slide that has it."""
    name = f'auto:{n}'
    if name in TEMPLATES:
        return name
    p = smap.page(n)
    look = dict(page=(p['w'], p['h']))
    titled = _title_slide(smap, n)
    if titled:
        t = titled['title']
        look.update(tfont=t['font'], tbold=t['bold'], titalic=t['italic'], tsize=t['size'], tcolor=t['color'], talign=t['align'], ttop=t['top'], tx=t['x0'])
    look.update(_body_look(smap, n, titled))
    look.update(_bullet_look(smap, n, look.get('body', '#000000')))
    look.update(_ground_look(smap, n, tmp, look), table=_table_style(smap, n))
    return register_template(name, **look)


def _title_slide(smap, n):
    """The slide whose title gives slide n's title style, or None. A slide without a real title may have a formula or a caption
    taken as one, so a title in the deck's usual style is preferred."""
    def titled(q):
        return q['title'] and q['title']['size'] and (q['page'] == n or q['kind'] == 'content')
    usual = _usual_title(smap)
    return _measured(smap, n, lambda q: titled(q) and usual(q['title'])) or _measured(smap, n, titled)


def _body_look(smap, n, titled):
    """The template fields of the body text: font, size, colour, top and margins. titled = the slide the title came from, or None."""
    p = smap.page(n)
    source = _measured(smap, n, lambda q: _prose(q) and q['bullets']) or _measured(smap, n, _prose)     # bulleted text, not diagram labels
    under_title = titled['title']['bottom'] + p['h'] * 0.06 if titled else None
    if not source:
        return dict(content_top=under_title) if titled else {}
    prose = _prose(source)
    font, size, colour = ts.style_of(prose)
    usual = _usual_body(smap)
    if usual and (font != usual[0] or abs(size - usual[1]) > 0.15 * usual[1]):
        font, size, colour = usual              # a slide set mostly in a code face or small print does not set the body text
    left, top = min(ln['x0'] for ln in prose), min(ln['top'] for ln in prose)
    if titled:                                  # the measured slide may start its text low (under a picture): start just below the title
        top = min(top, under_title)
        if titled['title']['align'] == 'l':
            left = min(left, titled['title']['x0'])   # body text starts under the title, not at an indented block of the measured slide
    return dict(font=font, size=size, body=colour, content_top=top, margin_l=max(14, left - 4), margin_r=max(14, left - 4))


def _bullet_look(smap, n, body):
    """The template fields of the bullets of levels 0 and 1, each from the nearest slide that has such a bullet. body = the
    colour of a bullet that states none."""
    look = {}
    for level, char, colour in ((0, 'bullet', 'bcolor'), (1, 'bullet2', 'b2color')):
        source = _measured(smap, n, lambda q, level=level: any(b['level'] == level for b in q['bullets']))
        if source:
            b = next(b for b in source['bullets'] if b['level'] == level)
            look.update({char: b['char'], colour: b['color'] or body})
    return look


def _ground_look(smap, n, tmp, look):
    """The template fields of everything behind the text: background, bands, logos, the accent colour, and the limits they set for
    the title and the footer. look = the fields measured so far."""
    p, ground = smap.page(n), _ground_slide(smap, n, tmp)
    colour, picture = _background(smap.pdf, ground, tmp) if ground else (None, None)
    decor = ground if ground and ground['source'] == 'text' else _measured(smap, n, lambda q: True)          # a picture slide has no drawn bands
    rects, images = _decor(smap.pdf, decor, tmp, colour, _near(smap, decor))
    accent = look.get('tcolor', '#1F3864')
    if accent in ('#000000', '#FFFFFF') and rects:
        accent = rects[0][4]
    found = dict(background=colour, background_image=picture, rects=rects, images=images, accent=accent)
    if not picture:
        return dict(found, foot_zone=_rule_zone(rects, images, p['w'], p['h']))
    if 'ttop' in look:
        found['title_right'] = _ink_right(picture, p['w'], p['h'], look['ttop'], look['tsize'])
    found['foot_top'], found['foot_zone'] = _ink_bottom(picture, p['w'], p['h'])
    return found


def describe(name):
    """One line describing a template, for scan.py --style."""
    t = TEMPLATES[name]
    return (f'title {t["tfont"]} {t["tsize"]:g}pt {t["tcolor"]} bold={t["tbold"]} align={t["talign"]} top={t["ttop"]:g} | body {t["font"]} {t["size"]:g}pt {t["body"]} | '
            f'bullets {t["bullet"]} {t["bcolor"]} / {t["bullet2"]} {t["b2color"]} | background {t["background_image"] or t["background"]} | '
            f'{len(t["rects"])} bands, {len(t["images"])} logos | table {t["table"]}')
