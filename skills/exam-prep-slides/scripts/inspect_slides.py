"""Inventory a slide deck: bookmarks, per-page title, and the style of chosen pages.
usage: python3 inspect_slides.py SLIDES.pdf OUTDIR [--style 50,62,109] [--ocr-empty]
Writes OUTDIR/titles.txt (page: first two lines), OUTDIR/outline.json, prints styles."""
import sys, json, os, subprocess
import pypdf, pdfplumber
from collections import Counter

pdf, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
args = sys.argv[3:]
r = pypdf.PdfReader(pdf)
outline = []
def walk(o, d=0):
    for x in o:
        if isinstance(x, list): walk(x, d + 1)
        else: outline.append(dict(title=x.title, page=r.get_destination_page_number(x) + 1, depth=d))
walk(r.outline)
json.dump(outline, open(f'{out}/outline.json', 'w'), indent=1)
print('BOOKMARKS'); [print('  ' * b['depth'] + f"{b['title']}  p.{b['page']}") for b in outline]
ocr = '--ocr-empty' in args
with open(f'{out}/titles.txt', 'w') as fh:
    for i, p in enumerate(r.pages, 1):
        lines = [l.strip() for l in (p.extract_text() or '').split('\n') if l.strip()]
        t = ' / '.join(lines[:2])[:90]
        if ocr and len(t) < 25:   # image-only slide: OCR the title area
            png = f'{out}/_ocr_{i}'
            subprocess.run(['pdftoppm', '-f', str(i), '-l', str(i), '-r', '100', '-png', '-singlefile', pdf, png], check=True)
            t = '[OCR] ' + subprocess.run(['tesseract', png + '.png', '-'], capture_output=True, text=True).stdout.replace('\n', ' / ')[:90]
            os.remove(png + '.png')
        fh.write(f'{i}: {t}\n')
print(f'titles -> {out}/titles.txt ({len(r.pages)} pages, size {r.pages[0].mediabox.width}x{r.pages[0].mediabox.height})')
if '--style' in args:
    pages = [int(x) for x in args[args.index('--style') + 1].split(',')]
    doc = pdfplumber.open(pdf)
    for pn in pages:
        p = doc.pages[pn - 1]; ch = p.chars
        if not ch: print(pn, 'no text (image slide)'); continue
        top = min(ch, key=lambda c: c['top']); tl = [c for c in ch if abs(c['top'] - top['top']) < 4]
        body = Counter((c['fontname'].split('+')[-1], round(c['size']), str(c.get('non_stroking_color'))) for c in ch if c['top'] > top['top'] + 30)
        print(pn, 'TITLE', top['fontname'].split('+')[-1], round(top['size'], 1), top.get('non_stroking_color'), 'y', round(top['top']),
              'x', round(min(c['x0'] for c in tl)), round(max(c['x1'] for c in tl)), repr(''.join(c['text'] for c in tl)[:30]))
        print('    BODY', body.most_common(3))
        print('    IMAGES', [(round(i['x0']), round(i['top']), round(i['x1']), round(i['bottom'])) for i in p.images])
        print('    RECTS', [(round(q['x0']), round(q['top']), round(q['x1']), round(q['bottom']), q.get('non_stroking_color')) for q in p.rects][:8])
