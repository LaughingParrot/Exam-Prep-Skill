"""scan.py: read every document once, verify the reading, and keep the result for the other steps.

    python3 scan.py slides SLIDES.pdf WORK [--sheets PAGES] [--style PAGES] [--check | --chapters] [--suggest TEXT]
    python3 scan.py docs   WORK FILE.pdf [FILE.pdf ...]

One pipeline for both commands; run the command again after every change until it prints STATUS: CLEAN.
  1. READ     text layers are read exactly from the PDF (positions, fonts and colours for slides; layout text for
              documents)
  2. MODEL    pages without text are rendered into contact sheets (WORK/sheets/*_read_*.png); the model views them and
              writes its reading into WORK/slide_reads.json or WORK/typed/<id>_reads.json (formats:
              references/readings.md)
  3. MERGE    the readings are merged, so later steps treat them like text read from the PDF
  4. VERIFY   automatic checks (verify.py); pages with a doubt get review sheets (WORK/sheets/*_review_*.png), and the
              model fixes the reading or accepts the page with "checked": true
Products in WORK: _slide_map.json (cache, keyed by the PDF's content hash), titles.txt, slides_verification.json,
chapters.json, typed/<id>.json and .txt (typed version, with an identification profile), typed/<id>_verification.json,
sheets/.

This file is only the command line. The work is done in examprep/reading: slidemap.py (slides), typeddoc.py (documents),
verify.py (checks), sheets.py (contact and review sheets) and chapters.py (chapter proposals).
"""

import argparse
import os
import tempfile

from examprep.core.errors import UserError, cli
from examprep.core.files import atomic_write, save_json
from examprep.core.images import PageImages
from examprep.core.report import status
from examprep.reading.chapters import audit, check_bookmarks
from examprep.reading.sheets import LAYOUT, captioned, write_sheets
from examprep.reading.slidemap import SlideMap
from examprep.reading.typeddoc import TypedDoc, doc_id
from examprep.reading.verify import DocVerifier, SlideVerifier


def _sheets(pdf, to_read, caption, verifier, folder, prefix, what, a, review_per_sheet):
    """Contact sheets of the pages to read (<prefix>_read_*.png) and review sheets (<prefix>_review_*.png), each listed
    as it is written. Returns the read sheets."""
    with PageImages(pdf) as images:
        made_read = write_sheets(
            [(n, captioned(images.render(n, a.dpi), f'{caption}p.{n}')) for n in to_read],
            folder,
            f'{prefix}_read',
            a.per_sheet,
        )
        made_review = verifier.sheets(images, folder, prefix, a.dpi, review_per_sheet)
    for made, label in ((made_read, what), (made_review, f'review of {what}')):
        for path, group in made:
            print(f"  {path}: {label} {', '.join(map(str, group))}")
    return made_read


def _pages(spec, n, what):
    """The slide numbers of an option such as '3,7,9'. what = the option's name, n = the number of slides; anything else
    is a UserError."""
    try:
        pages = [int(x) for x in spec.split(',')]
    except ValueError:
        raise UserError(f'{what}: give slide numbers like 3,7,9') from None
    bad = [p for p in pages if not 1 <= p <= n]
    if bad:
        raise UserError(f'{what}: {bad} are not slides of this deck (1-{n})')
    return pages


def _title_line(smap, p):
    """One slide's line in titles.txt: number, kind, where its text comes from, and its title or first lines."""
    mark = '[MODEL] ' if p['source'] == 'model' else '' if p['lines'] else '[BLANK] ' if p['blank'] else '[NO TEXT] '
    shown = smap.title(p['page']) or ' / '.join(ln['text'] for ln in p['lines'][:2])
    return f"{p['page']}: {p['kind']:8} | {mark}{shown[:100]}\n"


def _show_deck(smap, work):
    """Write WORK/titles.txt and print the bookmarks, the deck's size and the notes on its readings."""
    titles = os.path.join(work, 'titles.txt')
    atomic_write(titles, ''.join(_title_line(smap, p) for p in smap.pages))
    print('BOOKMARKS (top level)')
    for title, p in smap.outline:
        print(f'  {title}  p.{p}')
    print(f"titles -> {titles} ({smap.n} slides, {smap.pages[0]['w']:g} x {smap.pages[0]['h']:g} pt)")
    for note in smap.notes:
        print('NOTE:', note)


def _show_looks(smap, pages):
    """--style: the look measured from each of these slides."""
    from examprep.drawing.measure import from_map
    from examprep.drawing.templates import describe

    with tempfile.TemporaryDirectory() as tmp:
        for n in pages:
            print(f'{n}: {describe(from_map(smap, n, tmp))}')


def _show_check(smap):
    """--check: are the bookmarks usable as chapters?"""
    problems = check_bookmarks(smap)
    print(
        'BOOKMARK CHECK:',
        'every bookmark points at an existing slide, in order' if not problems else f'{len(problems)} problem(s)',
    )
    for p in problems:
        print('  ' + p)


def _show_chapters(smap, work):
    """--chapters: propose chapters, print them and keep them in WORK/chapters.json."""
    res = audit(smap)
    save_json(os.path.join(work, 'chapters.json'), res)
    print(f"CHAPTERS (unit: {res['unit'] or 'none found'}): rows other than keep need the user's OK")
    for r in res['rows']:
        print(f"  {r['status']:6} p.{r['page'] if r['page'] else '-':<5} {r['title'][:50]:50}  {r['reason']}")
    print('CHAPTERS =', res['chapters'])


def _show_suggestions(smap, text):
    """--suggest: the slides most likely to teach a question."""
    for page, score, title in smap.suggest(text):
        print(f'  p.{page:<5} {score:6.2f}  {title[:80]}')


def cmd_slides(a):
    """The slides command: read and verify the deck, answer the options given, and say what is left to do."""
    smap = SlideMap.open(a.pdf, a.work)
    _show_deck(smap, a.work)
    if a.style:
        _show_looks(smap, _pages(a.style, smap.n, '--style'))
    if a.check:
        _show_check(smap)
    if a.chapters:
        _show_chapters(smap, a.work)
    if a.suggest:
        _show_suggestions(smap, a.suggest)

    verifier = SlideVerifier(smap)
    report = verifier.run()
    save_json(os.path.join(a.work, 'slides_verification.json'), report.as_dict())
    report.show()
    unread = smap.unread()
    wanted = sorted(set(unread) | set(_pages(a.sheets, smap.n, '--sheets') if a.sheets else []))
    _sheets(smap.pdf, wanted, '', verifier, os.path.join(a.work, 'sheets'), 'slides', 'slides', a, a.per_sheet)
    todo = []
    if unread:
        todo.append(
            f"{len(unread)} slide(s) to read: view the slides_read sheets, write "
            f"{os.path.join(a.work, 'slide_reads.json')}, run again"
        )
    left = report.open_pages(skip=('unread',))
    if left or any(f.level in ('error', 'warn') and not f.page for f in report.findings):
        todo.append(
            "slide(s) with errors or warnings "
            f"(p.{', '.join(map(str, left[:15]))}{', ...' if len(left) > 15 else ''}): "
            'look at the slides_review sheets, fix the reading or add "checked": true, run again'
        )
    status(
        todo,
        (
            f'{smap.n} slides: {_count(smap.pages, "text")} from the PDF text, {_count(smap.pages, "model")} read by '
            'the model'
        ),
        a.strict,
    )


def _count(pages, source):
    """How many pages were read from this source ('text', 'model', 'blank')."""
    return sum(p['source'] == source for p in pages)


def _read_document(pdf, a):
    """Read, identify and verify one document, and write its contact and review sheets. Returns (TypedDoc, [what is left
    to do])."""
    doc, todo = TypedDoc.open(pdf, a.work), []
    for note in doc.notes:
        print('NOTE:', note)
    prof = doc.profile()
    print(
        f"IDENTIFY {doc.id} ({len(doc.pages)} pages; hints only, confirm by reading): heading {prof['heading'][:2]}, "
        f"years {prof['years']}, dates {prof['dates']}, "
        f"course codes {prof['course_codes']}, answer words {prof['answer_words']}, {prof['questions']} numbered "
        f"questions, stated total {prof['stated_total']}"
    )
    verifier = DocVerifier(doc)
    report = verifier.run()
    save_json(os.path.join(doc.folder, f'{doc.id}_verification.json'), report.as_dict())
    report.show()
    if _sheets(
        doc.pdf, doc.pending(), f'{doc.id} ', verifier, os.path.join(a.work, 'sheets'), doc.id, f'{doc.id} pages', a, 1
    ):
        todo.append(
            f'{doc.id}: {len(doc.pending())} page(s) to type: view the {doc.id}_read sheets, write {doc.reads_path}, '
            'run again'
        )
    left = [f for f in report.findings if f.level in ('error', 'warn') and f.code != 'unread']
    if left:
        todo.append(
            f'{doc.id}: {len(left)} error(s)/warning(s): look at the {doc.id}_review sheets; fix the reads file, add '
            '"checked": true to a page, '
            'or "accept": {"code": "reason"} for a finding about the whole document; run again'
        )
    return doc, todo


def cmd_docs(a):
    """The docs command: a typed, verified version of every document given."""
    todo, summary, seen = [], [], {}
    for pdf in a.pdfs:
        name = doc_id(pdf)
        if name in seen:
            raise UserError(f'{pdf} and {seen[name]} have the same id {name!r}: rename one of them')
        seen[name] = pdf
    for pdf in a.pdfs:
        doc, left = _read_document(pdf, a)
        todo += left
        summary.append(f"{doc.id} {' / '.join(f'{_count(doc.pages, s)} {s}' for s in ('text', 'model', 'blank'))}")
    status(
        todo,
        f"{len(a.pdfs)} document(s): {'; '.join(summary)}; typed versions in {os.path.join(a.work, 'typed')}",
        a.strict,
    )


def main():
    """Parse the command line and run the slides or the docs command."""
    parser = argparse.ArgumentParser(
        description='Read documents once, verify the reading, keep typed versions (see the top of scan.py).'
    )
    subcommands = parser.add_subparsers(dest='cmd', required=True)
    # Shared options inherited by both subcommands.
    shared_parser = argparse.ArgumentParser(add_help=False)
    shared_parser.add_argument(
        '--per-sheet',
        type=int,
        choices=sorted(LAYOUT),
        default=2,
        help='pages per contact sheet (4 is enough for titles, 1 for small print)',
    )
    shared_parser.add_argument('--dpi', type=int, default=72, help='resolution of the sheets (100-130 for handwriting)')
    shared_parser.add_argument('--strict', action='store_true', help='exit with status 1 unless everything is clean')
    # Define the available subcommands.
    # slides: a lecture PDF, a work folder, and slide-specific options.
    slides_parser = subcommands.add_parser('slides', parents=[shared_parser], help='the slide map of a lecture deck')
    slides_parser.add_argument('pdf')
    slides_parser.add_argument('work')
    slides_parser.add_argument(
        '--sheets',
        help='also contact sheets of these slides (3,7,9), e.g. slides with text whose pictures you want to describe',
    )
    slides_parser.add_argument('--style', help='print the look measured from these slides (50,62)')
    group = slides_parser.add_mutually_exclusive_group()
    group.add_argument(
        '--check',
        action='store_true',
        help='the user says the bookmarks are the chapters: check they point at existing slides, in order',
    )
    group.add_argument(
        '--chapters',
        action='store_true',
        help='the user says the bookmarks are wrong: propose chapters -> WORK/chapters.json',
    )
    slides_parser.add_argument('--suggest', help='slides most likely to teach this question text')
    slides_parser.set_defaults(run=cmd_slides)
    docs_parser = subcommands.add_parser(
        'docs', parents=[shared_parser], help='typed versions of the documents that hold questions or answers'
    )
    docs_parser.add_argument('work')
    docs_parser.add_argument('pdfs', nargs='+')
    docs_parser.set_defaults(run=cmd_docs)
    # Parse the command line: select slides or docs, or report an error.
    args = parser.parse_args()
    os.makedirs(args.work, exist_ok=True)
    args.run(args)


if __name__ == '__main__':
    cli(main)
