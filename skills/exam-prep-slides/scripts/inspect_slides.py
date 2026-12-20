"""Read a slide deck once (the slide map) and report what the other steps need.

usage: python3 inspect_slides.py SLIDES.pdf OUT_DIR [options]
  (no option)        build or reuse OUT_DIR/_slide_map.json; write OUT_DIR/titles.txt (page: kind | title) and
                     OUT_DIR/outline.json (all bookmarks with depth); print the bookmarks and the page size
  --ocr-empty        OCR slides with no text (needs pdftoppm + tesseract)
  --style 50,62      print the measured look of these slides (title, body, bullets, background, tables)
  --check            the user says the bookmarks are right: only check they point at existing pages, in order
  --chapters         audit the top-level bookmarks against the slides (chapters.py) -> OUT_DIR/chapters.json
  --suggest "text"   slides most likely to teach this question (shortlist for add(..., taught=[...]))
"""
import json
import os
import sys

from pypdf import PdfReader

import chapters
import slide_map
import templates


def outline_with_depth(reader):
    out = []

    def walk(items, depth):
        for b in items:
            if isinstance(b, list):
                walk(b, depth + 1)
            else:
                try:
                    out.append(dict(title=b.title, page=reader.get_destination_page_number(b) + 1, depth=depth))
                except Exception:
                    out.append(dict(title=b.title, page=None, depth=depth))
    walk(reader.outline, 0)
    return out


def option(args, name):
    return args[args.index(name) + 1] if name in args else None


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    pdf, out, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    m = slide_map.load_or_build(pdf, os.path.join(out, '_slide_map.json'), ocr='--ocr-empty' in args)

    outline = outline_with_depth(PdfReader(pdf))
    with open(os.path.join(out, 'outline.json'), 'w', encoding='utf-8') as fh:
        json.dump(outline, fh, indent=1, ensure_ascii=False)
    with open(os.path.join(out, 'titles.txt'), 'w', encoding='utf-8') as fh:
        for p in m['pages']:
            title = slide_map.title_text(m, p['page']) or ' / '.join(l['text'] for l in p['lines'][:2])
            fh.write(f"{p['page']}: {p['kind']:8} | {'[OCR] ' if p['ocr'] else ''}{title[:100]}\n")
    print('BOOKMARKS')
    for b in outline:
        print('  ' * b['depth'] + f"{b['title']}  p.{b['page']}")
    first = m['pages'][0]
    print(f"titles -> {os.path.join(out, 'titles.txt')} ({m['n']} slides, {first['w']:g} x {first['h']:g} pt)")

    if '--style' in args:
        for n in (int(x) for x in option(args, '--style').split(',')):
            name = templates.from_map(m, n, pdf, out)
            t = templates.TEMPLATES[name]
            print(f'{n}: title {t["tfont"]} {t["tsize"]:g}pt {t["tcolor"]} bold={t["tbold"]} align={t["talign"]} '
                  f'top={t["ttop"]:g} | body {t["font"]} {t["size"]:g}pt {t["body"]} | bullets {t["bullet"]} '
                  f'{t["bcolor"]} / {t["bullet2"]} {t["b2color"]} | background {t["background_image"] or t["background"]}'
                  f' | {len(t["rects"])} bands, {len(t["images"])} logos | table {t["table"]}')

    if '--check' in args:
        problems = chapters.check_pages(m)
        print('BOOKMARK CHECK:', 'all bookmarks point at existing pages, in order' if not problems else '')
        for p in problems:
            print('  ' + p)

    if '--chapters' in args:
        res = chapters.audit(m)
        with open(os.path.join(out, 'chapters.json'), 'w', encoding='utf-8') as fh:
            json.dump(res, fh, indent=1, ensure_ascii=False)
        print(f"CHAPTERS (unit: {res['unit'] or 'none found'}) - rows other than keep need the user's OK")
        for r in res['rows']:
            print(f"  {r['status']:6} p.{r['page'] if r['page'] else '-':<5} {r['title'][:50]:50}  {r['reason']}")
        print('CHAPTERS =', res['chapters'])

    if '--suggest' in args:
        for page, score, title in slide_map.suggest(m, option(args, '--suggest'), k=8):
            print(f'  p.{page:<5} {score:6.2f}  {title[:80]}')


if __name__ == '__main__':
    main()
