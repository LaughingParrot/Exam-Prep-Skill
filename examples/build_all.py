"""Build every example from its inputs, as the skill's workflow would, and render the previews.

    python examples/make_inputs.py      # once: the slides and question documents (already committed)
    python examples/build_all.py [example ...]

For each example folder it runs, in order, stopping at the first step that is not clean:
    scan.py slides   scan.py docs   checks.py   build.py --check   build.py out
then renders previews/<example>.png (every page of the study PDF) and previews/<example>-<page>.png (chosen pages at
full size). The model's readings (work/slide_reads.json, work/typed/*_reads.json) are committed; everything else in
work/ is a cache.
"""

import glob
import os
import subprocess
import sys

import pypdfium2
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, '..', 'skills', 'exam-prep-slides', 'scripts')
PREVIEWS = os.path.join(HERE, 'previews')
# Pages of each study PDF worth seeing at full size in the README (page numbers of the built PDF).
HIGHLIGHTS = {
    'mathematics-calculus': [6, 14, 16, 21],  # IDEA slide, note on a slide, a question asked 3 times, a slip in the key
    'physics-newtons-laws': [16, 19],  # free-body Diagram, a hint
    'economics-supply-and-demand': [9, 16],  # merged cells, a filled-in table
    'biology-photosynthesis': [14, 17],  # note on a dark slide, a cycle Diagram
    'history-first-world-war': [11, 14, 16],  # note, timeline Diagram, look() after a photo slide
    'computer-science-sorting': [7, 9, 18],  # trace Table, Code with a note, Columns
    'francais-revolution-francaise': [11, 13],  # French table, note
    'zhongwen-pythagorean-theorem': [11, 15],  # Chinese with LaTeX, Diagram
}
# The picture at the top of the README: one example, and the pages that show the idea in four steps.
TOUR = (
    'mathematics-calculus',
    [
        (14, '1. Your slide, tagged KEY, with a note on a skipped step'),
        (15, '2. What was asked about it: where, how often, for how many marks'),
        (20, '3. Each question, typed'),
        (21, '4. Its solution: the official key, with its slip pointed out'),
    ],
)


def run(folder, *args):
    """Run a command in the example's folder; return its output, or stop when it does not end clean."""
    p = subprocess.run(
        [sys.executable, *args],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding='utf-8',
        env=dict(os.environ, PYTHONIOENCODING='utf-8'),
    )
    out = p.stdout + p.stderr
    if p.returncode or ('STATUS:' in out and 'STATUS: CLEAN' not in out):
        sys.exit(f'{os.path.basename(folder)}: {" ".join(os.path.basename(a) for a in args)} is not clean:\n{out}')
    return out


def contact_sheet(pdf, path, cols=6, width=260):
    """Save every page of a PDF as thumbnails, cols to a row, each width pixels wide, in one picture."""
    doc = pypdfium2.PdfDocument(pdf)
    thumbs = []
    for i in range(len(doc)):
        page = doc[i]
        img = page.render(scale=width / page.get_width()).to_pil().convert('RGB')
        thumbs.append(img)
    h = max(t.height for t in thumbs)
    sheet = Image.new('RGB', (cols * (width + 12) + 12, -(-len(thumbs) // cols) * (h + 34) + 12), '#FFFFFF')
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for i, t in enumerate(thumbs):
        x, y = 12 + (i % cols) * (width + 12), 12 + (i // cols) * (h + 34)
        sheet.paste(t, (x, y))
        d.rectangle([x - 1, y - 1, x + t.width, y + t.height], outline='#BBBBBB')
        d.text((x, y + t.height + 5), f'p.{i + 1}', fill='#444444', font=font)
    sheet.save(path, optimize=True)


def page_png(pdf, page, path, width=960):
    """Save one page of a PDF as a picture, width pixels wide."""
    doc = pypdfium2.PdfDocument(pdf)
    p = doc[page - 1]
    p.render(scale=width / p.get_width()).to_pil().convert('RGB').save(path, optimize=True)


def tour(pdf, path, pages, width=620, shown=0.52):
    """Save the upper part (a share `shown`) of some pages of a PDF, two to a row, each under its caption."""
    doc, tiles = pypdfium2.PdfDocument(pdf), []
    for number, caption in pages:
        page = doc[number - 1]
        img = page.render(scale=width / page.get_width()).to_pil().convert('RGB')
        tiles.append((img.crop((0, 0, width, round(img.height * shown))), caption))
    gap, head = 20, 34
    step_x, step_y = width + gap, tiles[0][0].height + head + gap
    sheet = Image.new('RGB', (2 * step_x + gap, (len(tiles) + 1) // 2 * step_y + gap), '#FFFFFF')
    d, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=18)
    for i, (img, caption) in enumerate(tiles):
        x, y = gap + i % 2 * step_x, gap + i // 2 * step_y
        d.text((x, y), caption, fill='#222222', font=font)
        sheet.paste(img, (x, y + head))
        d.rectangle([x - 1, y + head - 1, x + width, y + head + img.height], outline='#BBBBBB')
    sheet.save(path, optimize=True)


def build(name):
    """Scan, check, build and render one example. Stops the program at the first step that is not clean."""
    folder = os.path.join(HERE, name)
    docs = sorted(
        os.path.basename(f) for f in glob.glob(os.path.join(folder, '*.pdf')) if os.path.basename(f) != 'slides.pdf'
    )
    run(folder, os.path.join(SCRIPTS, 'scan.py'), 'slides', 'slides.pdf', 'work')
    run(folder, os.path.join(SCRIPTS, 'scan.py'), 'docs', 'work', *docs)
    run(folder, 'checks.py')
    run(folder, os.path.join(SCRIPTS, 'build.py'), 'config.py', '--check')
    out = run(folder, os.path.join(SCRIPTS, 'build.py'), 'config.py', 'out')
    pdf = next(f for f in glob.glob(os.path.join(folder, 'out', '*.pdf')))
    os.makedirs(PREVIEWS, exist_ok=True)
    contact_sheet(pdf, os.path.join(PREVIEWS, f'{name}.png'))
    for page in HIGHLIGHTS.get(name, []):
        page_png(pdf, page, os.path.join(PREVIEWS, f'{name}-p{page}.png'))
    if name == TOUR[0]:
        tour(pdf, os.path.join(PREVIEWS, 'tour.png'), TOUR[1])
    print(f'{name}: ' + next(line for line in out.splitlines() if line.startswith('tags:')))


if __name__ == '__main__':
    names = sys.argv[1:] or sorted(d for d in os.listdir(HERE) if os.path.isfile(os.path.join(HERE, d, 'config.py')))
    for n in names:
        build(n.strip('/\\'))
    print('STATUS: CLEAN - built', len(names), 'example(s)')
