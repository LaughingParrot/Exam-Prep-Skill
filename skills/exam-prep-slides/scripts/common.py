"""Shared helpers for the build scripts: loading the config, reading the deck, parsing page ranges."""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def load_config(path):
    """Import config.py (see references/content_format.md) and fill defaults for optional settings."""
    path = os.path.abspath(path)
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location('cfg', path)
    cfg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cfg)
    defaults = dict(TPL={}, RANGES=None, CHAPTERS=None, ANNOTS=[], U=[], TOPICS={}, PAPERS={}, ORDER=[],
                    OUT_NAME='Slides with solve pages.pdf', INDEX_NAME='Question index.xlsx', SLIDE_MAP=None)
    for k, v in defaults.items():
        if not hasattr(cfg, k):
            setattr(cfg, k, v)
    if not cfg.ORDER:
        cfg.ORDER = list(cfg.PAPERS)
    for key, tp in cfg.TOPICS.items():
        tp['range'] = page_range(tp.get('slides'))
        tp.setdefault('anchor', tp['range'][1] if tp['range'] else None)
        if tp['anchor'] is None:
            raise ValueError(f"topic {key!r}: give slides=(first, last) or anchor=<page>")
    return cfg


def page_range(spec):
    """(first, last) from (a, b), 'pp. 484-489', 'p.12' or None."""
    if spec is None:
        return None
    if isinstance(spec, (tuple, list)):
        return int(spec[0]), int(spec[-1])
    nums = [int(n) for n in re.findall(r'\d+', str(spec))]
    return (nums[0], nums[-1]) if nums else None


def range_text(r):
    """'pp. a-b' or 'p. a' for display."""
    if not r:
        return ''
    return f'p. {r[0]}' if r[0] == r[1] else f'pp. {r[0]}-{r[1]}'


def pages_text(ps):
    """Compact page list for footers: 'p.3', 'p.3–5' or 'p.3, 7'."""
    if not ps:
        return ''
    ps = sorted(ps)
    if len(ps) > 1 and ps[-1] - ps[0] == len(ps) - 1:
        return f'p.{ps[0]}–{ps[-1]}'
    return 'p.' + ', '.join(map(str, ps))


def slide_map_path(cfg, out_dir):
    return cfg.SLIDE_MAP or os.path.join(out_dir, '_slide_map.json')


def chapter_of(page, chapters):
    """Title of the chapter (from [(title, start)]) that holds this page, or None before the first chapter."""
    found = None
    for title, start in chapters:
        if start <= page:
            found = title
    return found
