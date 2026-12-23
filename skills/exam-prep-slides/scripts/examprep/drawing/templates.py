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

from examprep.core.errors import UserError

DEFAULT_TABLE = dict(font='Sans', size=None, color='#000000', header_fill='#E8EDF4', grid='#7F7F7F')
BASE = dict(
    page=(720, 540),
    background=None,
    background_image=None,
    rects=[],
    images=[],
    tfont='Sans',
    tbold=False,
    titalic=False,
    tsize=32,
    tcolor='#000000',
    talign='c',
    ttop=34,
    tx=None,
    font='Sans',
    size=18,
    body='#000000',
    bullet='•',
    bcolor='#000000',
    bullet2='–',
    b2color='#000000',
    content_top=95,
    margin_l=40,
    margin_r=40,
    accent='#1F3864',
    table=DEFAULT_TABLE,
    title_right=None,
    foot_top=None,
    foot_zone=None,
)
TEMPLATES = {}


def register_template(name, **look):
    """Add or replace a template by hand and return its name; give that name to look() in config.py to use it.
      name    any name; it must not start with 'auto:' (the measured looks)
      **look  the fields that differ from the neutral defaults (BASE, a 720 x 540 page); every field is listed at the
              top of this module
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
        raise UserError(
            f'unknown template {name!r}; known: {known}. Register it with register_template(...), or drop look() to '
            'copy the deck.'
        )
    t = TEMPLATES[name]
    if tuple(round(v) for v in page_size) == tuple(round(v) for v in t['page']):
        return name
    key = f'{name}@{round(page_size[0])}x{round(page_size[1])}'
    if key not in TEMPLATES:
        sx, sy = page_size[0] / t['page'][0], page_size[1] / t['page'][1]
        k = min(sx, sy)
        TEMPLATES[key] = dict(
            t,
            page=tuple(page_size),
            tsize=t['tsize'] * k,
            ttop=t['ttop'] * sy,
            content_top=t['content_top'] * sy,
            margin_l=t['margin_l'] * sx,
            margin_r=t['margin_r'] * sx,
            size=t['size'] * k,
            tx=t['tx'] * sx if t['tx'] else None,
            title_right=t['title_right'] * sx if t['title_right'] else None,
            foot_top=t['foot_top'] * sy if t['foot_top'] else None,
            foot_zone=(t['foot_zone'][0] * sy, t['foot_zone'][1] * sy, t['foot_zone'][2] * sx)
            if t['foot_zone']
            else None,
            rects=[(x * sx, y * sy, w * sx, h * sy, c) for x, y, w, h, c in t['rects']],
            images=[(p, x * sx, y * sy, w * sx, h * sy) for p, x, y, w, h in t['images']],
        )
    return key


def describe(name):
    """One line describing a template, for scan.py --style."""
    t = TEMPLATES[name]
    return (
        f'title {t["tfont"]} {t["tsize"]:g}pt {t["tcolor"]} bold={t["tbold"]} align={t["talign"]} top={t["ttop"]:g} | '
        f'body {t["font"]} {t["size"]:g}pt {t["body"]} | '
        f'bullets {t["bullet"]} {t["bcolor"]} / {t["bullet2"]} {t["b2color"]} | background '
        f'{t["background_image"] or t["background"]} | '
        f'{len(t["rects"])} bands, {len(t["images"])} logos | table {t["table"]}'
    )
