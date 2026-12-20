"""Templates: the look an inserted slide copies from the original slide it follows (its anchor).

A template is a plain dict. All positions are PDF points from the slide's TOP-LEFT.
  page          (width, height) of the slide
  background    '#RRGGBB' fill, or None for white;  background_image  path of a full-slide picture, or None
  rects         [(x0, top, w, h, '#RRGGBB')]  coloured bands and bars copied from the anchor
  images        [(png_path, x0, top, w, h)]   logos and footer art cropped from the anchor
  tfont tbold titalic tsize tcolor talign ttop tx   title style; ttop = top of the title text, tx = its left edge
  font size body    body family, default body size, body colour
  bullet bcolor bullet2 b2color                   first- and second-level bullet characters and colours
  content_top margin_l margin_r                   content area
  accent        colour used for element titles (tables, diagrams)
  table         dict(font, size, color, header_fill, grid)  style of tables on the nearest slide that has one

from_map() builds one from the slide map automatically; register_template() adds or overrides one by hand;
sized() fits a template to the deck's page size.
Built-in presets (PRESETS) are kept for decks the map cannot read (e.g. image-only slides).
"""
import os

from slide_map import page as map_page

DEFAULT_TABLE = dict(font='Sans', size=None, color='#000000', header_fill='#E8EDF4', grid='#7F7F7F')

BASE = dict(page=(720, 540), background=None, background_image=None, rects=[], images=[],
            tfont='Sans', tbold=False, titalic=False, tsize=32, tcolor='#000000', talign='c', ttop=34, tx=None,
            font='Sans', size=18, body='#000000', bullet='•', bcolor='#000000', bullet2='–', b2color='#000000',
            content_top=95, margin_l=40, margin_r=40, accent='#1F3864', table=DEFAULT_TABLE)

PRESETS = {
    'arial': dict(tsize=36),
    'calibri': dict(tfont='Cal', font='Cal', tsize=40, content_top=98, accent='#70309F'),
    'brown': dict(tbold=True, tsize=30, tcolor='#993300', bullet='●', bcolor='#993300', accent='#993300', content_top=88),
    'green': dict(tbold=True, tsize=30, tcolor='#006600', bullet='●', bcolor='#006600', accent='#660066', content_top=82),
    'blue': dict(tbold=True, tsize=30, tcolor='#006699', bullet='●', bcolor='#993300', accent='#006699', content_top=92),
}
TEMPLATES = {}          # name -> template dict (presets, registered and map-built ones)


def _hexstr(c):
    """'#RRGGBB' from a hex string or a ReportLab colour."""
    if c is None or isinstance(c, str):
        return c
    return '#%02X%02X%02X' % tuple(round(v * 255) for v in (c.red, c.green, c.blue))


def make(**kw):
    """A full template: defaults overridden by kw. Also accepts the older names top= (content top), ty= (title
    centre from the top) and tfont='Sans-B' style names, and ReportLab colours."""
    if 'top' in kw:
        kw['content_top'] = kw.pop('top')
    if 'ty' in kw:
        kw['ttop'] = kw.pop('ty') - kw.get('tsize', BASE['tsize']) * 0.5
    if '-' in kw.get('tfont', ''):
        fam, style = kw['tfont'].split('-', 1)
        kw.update(tfont=fam, tbold='B' in style, titalic='I' in style)
    t = dict(BASE)
    t.update({k: _hexstr(v) if k in ('tcolor', 'body', 'bcolor', 'b2color', 'accent', 'background') else v
              for k, v in kw.items()})
    t['table'] = dict(DEFAULT_TABLE, **(kw.get('table') or {}))
    return t


def register_template(name, **kw):
    """Add or override a template by hand, starting from the defaults (see the field list above)."""
    TEMPLATES[name] = make(**kw)
    return name


for _n, _kw in PRESETS.items():
    register_template(_n, **_kw)


def sized(name, page_size):
    """Name of a template like `name` but fitted to page_size (registered on first use); presets are 720x540."""
    t = TEMPLATES[name]
    if not page_size or tuple(round(v) for v in page_size) == tuple(round(v) for v in t['page']):
        return name
    key = f'{name}@{round(page_size[0])}x{round(page_size[1])}'
    if key not in TEMPLATES:
        sx, sy = page_size[0] / t['page'][0], page_size[1] / t['page'][1]
        k = min(sx, sy)
        u = dict(t)
        u.update(page=tuple(page_size), tsize=t['tsize'] * k, ttop=t['ttop'] * sy, content_top=t['content_top'] * sy,
                 margin_l=t['margin_l'] * sx, margin_r=t['margin_r'] * sx, size=t['size'] * k,
                 tx=t['tx'] * sx if t['tx'] else None,
                 rects=[(x * sx, y * sy, w * sx, h * sy, c) for x, y, w, h, c in t['rects']],
                 images=[(p, x * sx, y * sy, w * sx, h * sy) for p, x, y, w, h in t['images']])
        TEMPLATES[key] = u
    return key


# ---------------------------------------------------------------------------------------------------- from the map

def _nearest(m, n, test, reach=40):
    """The slide closest to n (n itself first) for which test(page_record) is true, or None."""
    for d in range(reach + 1):
        for k in (n - d, n + d) if d else (n,):
            if 1 <= k <= m['n'] and test(map_page(m, k)):
                return map_page(m, k)
    return None


def _render(pdf_path, page_no, dpi):
    import pdfplumber
    with pdfplumber.open(pdf_path) as doc:
        return doc.pages[page_no - 1].to_image(resolution=dpi).original.convert('RGB')


def _background(pdf_path, p, out_dir):
    """(solid colour or None, background picture path or None) of a slide."""
    img = _render(pdf_path, p['page'], 36)
    w, h = img.size
    border = [img.getpixel((x, y)) for x in range(0, w, 3) for y in (int(h * 0.5), h - 2)] + \
             [img.getpixel((x, y)) for y in range(0, h, 3) for x in (1, w - 2)]
    common, count = max(((c, border.count(c)) for c in set(border)), key=lambda x: x[1])
    if count / len(border) > 0.6:
        hexc = '#%02X%02X%02X' % common
        return (None if hexc in ('#FFFFFF', '#FEFEFE') else hexc), None
    big = [i for i in p['images'] if (i['x1'] - i['x0']) * (i['bottom'] - i['top']) > 0.6 * p['w'] * p['h']]
    if big:                                         # a full-slide picture: crop it without the text is not possible,
        from pypdf import PdfReader                 # so take the embedded image itself
        imgs = PdfReader(pdf_path).pages[p['page'] - 1].images
        if imgs:
            best = max(imgs, key=lambda i: len(i.data))
            path = os.path.join(out_dir, f'_bg_{p["page"]}{os.path.splitext(best.name)[1] or ".png"}')
            with open(path, 'wb') as fh:
                fh.write(best.data)
            return None, path
    return '#%02X%02X%02X' % common, None


def _decor(pdf_path, p, out_dir, background):
    """Bands, bars and logos near the top and bottom edges that every slide of this look repeats."""
    rects, images = [], []
    top_band, bottom_band = p['h'] * 0.25, p['h'] * 0.85
    for r in p['rects']:
        w, h = r['x1'] - r['x0'], r['bottom'] - r['top']
        if not r['fill'] or r['fill'] == background or w * h > 0.5 * p['w'] * p['h']:
            continue
        if r['bottom'] <= top_band or r['top'] >= bottom_band:
            rects.append((r['x0'], r['top'], w, h, r['fill']))
    small = [i for i in p['images'] if (i['x1'] - i['x0']) * (i['bottom'] - i['top']) < 0.25 * p['w'] * p['h']
             and (i['bottom'] <= top_band or i['top'] >= bottom_band)]
    if small:
        dpi = 200
        img = _render(pdf_path, p['page'], dpi)
        k = dpi / 72
        for j, i in enumerate(small):
            path = os.path.join(out_dir, f'_logo_{p["page"]}_{j}.png')
            img.crop((int(i['x0'] * k), int(i['top'] * k), int(i['x1'] * k), int(i['bottom'] * k))).save(path)
            images.append((path, i['x0'], i['top'], i['x1'] - i['x0'], i['bottom'] - i['top']))
    return rects, images


def _table_style(m, n):
    """Style of the table on the nearest slide that has one (DEFAULT_TABLE if the deck has none)."""
    p = _nearest(m, n, lambda q: q['tables'])
    if not p:
        return dict(DEFAULT_TABLE)
    t = p['tables'][0]
    inside = [l for l in p['lines'] if l['top'] >= t['top'] - 1 and l['bottom'] <= t['bottom'] + 1]
    style = dict(DEFAULT_TABLE)
    if inside:
        style.update(font=inside[0]['font'], size=inside[0]['size'], color=inside[-1]['color'])
    row_h = (t['bottom'] - t['top']) / max(1, t['rows'])
    for r in p['rects']:
        if r['fill'] and r['top'] >= t['top'] - 1 and r['bottom'] <= t['top'] + row_h + 1 and r['x1'] - r['x0'] > 10:
            style['header_fill'] = r['fill']
        if r['stroke'] and t['top'] - 1 <= r['top'] <= t['bottom']:
            style['grid'] = r['stroke']
    return style


def from_map(m, n, pdf_path, out_dir):
    """Template copying slide n's look (borrowing from the nearest slide for anything slide n lacks). Cached by name."""
    name = f'auto:{n}'
    if name in TEMPLATES:
        return name
    p = map_page(m, n)
    tsrc = p if p['title'] and p['title']['size'] else _nearest(m, n, lambda q: q['title'] and q['title']['size'] and q['kind'] == 'content')
    bsrc = p if p['body'] else _nearest(m, n, lambda q: q['body'])
    kw = dict(page=(p['w'], p['h']))
    if tsrc:
        t = tsrc['title']
        kw.update(tfont=t['font'], tbold=t['bold'], titalic=t['italic'], tsize=t['size'], tcolor=t['color'],
                  talign=t['align'], ttop=t['top'], tx=t['x0'])
    if bsrc:
        b = bsrc['body']
        kw.update(font=b['font'], size=b['size'], body=b['color'])
        body_lines = [l for l in bsrc['lines'] if (not bsrc['title'] or l['top'] > bsrc['title']['bottom'])
                      and l['top'] < bsrc['h'] * 0.92]
        if body_lines:
            kw['content_top'] = min(l['top'] for l in body_lines)
            left = min(l['x0'] for l in body_lines)
            kw.update(margin_l=max(14, left - 4), margin_r=max(14, left - 4))
    elif tsrc:
        kw['content_top'] = tsrc['title']['bottom'] + p['h'] * 0.06
    for level, char, colour in ((0, 'bullet', 'bcolor'), (1, 'bullet2', 'b2color')):
        src = _nearest(m, n, lambda q: any(b['level'] == level for b in q['bullets']))
        if src:
            b = next(b for b in src['bullets'] if b['level'] == level)
            kw.update({char: b['char'], colour: b['color'] or kw.get('body', '#000000')})
    bg, bg_img = _background(pdf_path, p, out_dir)
    rects, images = _decor(pdf_path, p, out_dir, bg)
    accent = kw.get('tcolor', '#1F3864')
    if accent in ('#000000', '#FFFFFF') and rects:
        accent = rects[0][4]
    kw.update(background=bg, background_image=bg_img, rects=rects, images=images, accent=accent,
              table=_table_style(m, n))
    register_template(name, **kw)
    return name
