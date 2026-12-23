"""Build the study kit from config.py: the study copy of the slides (PDF) and the question index (xlsx).

usage:  python3 build.py CONFIG.py --check      validate config.py against the slides, draw every inserted page in a
        throwaway folder,
                                          and print the plan; nothing is written
        python3 build.py CONFIG.py OUT_DIR      build, verify and publish

Pipeline. Each stage reads only what the stages before it produced; OUT_DIR changes only if every stage succeeds.
  1. PLAN     plan.load + resolve: config.py checked as a whole against the slide map of `scan.py slides`
  2. DRAW     in a private temporary folder: legend, solve sets, idea slides, notes on original slides, corner tags
  3. MERGE    original slides + overlays + inserted pages; page labels; bookmarks
  4. VERIFY   the merged PDF: page count; every original slide in place with its text and label; every bookmark on its
              slide; glyphs and shaping; stated totals; typed versions of the sources up to date. An error stops the
              build here.
  5. PUBLISH  the PDF, the index workbook (output/index.py) and build.json (hashes of every input and product, the
              plan's counts and the verification report), moved into OUT_DIR together (core.files.Staging), build.json
              last.
The study copy: every original slide unchanged underneath, with a KEY / SKIM / SKIP corner tag and any notes; a legend
after slide 1; after each topic's anchor slide its solve set (summary, then each question and its solution, SOLVE tag);
IDEA slides after slides whose note did not fit. Page labels: original slides keep their number; inserted pages are
<slide>-S<k> (legend, solve pages) and <slide>-I<k> (idea slides). Bookmarks: the chapters at the top level, every
original bookmark under its chapter, a red "Solve: <topic>" entry for each solve set.
"""

import argparse

from examprep.core.errors import cli
from examprep.core.report import status
from examprep.output.checks import shrunk_content, undrawn_figures
from examprep.output.publish import build, rehearse
from examprep.planning.plan import load
from examprep.reading.slidemap import SlideMap


def main():
    """Parse the command line; validate and rehearse (--check), or build."""
    ap = argparse.ArgumentParser(description='Build the study kit from config.py (see the top of build.py).')
    ap.add_argument('config')
    ap.add_argument('out', nargs='?', help='output folder')
    ap.add_argument(
        '--check',
        action='store_true',
        help='validate config.py against the slides, rehearse the drawing, print the plan; write nothing',
    )
    a = ap.parse_args()
    if not a.check and not a.out:
        ap.error('give OUT_DIR, or --check')
    plan = load(a.config)
    smap = SlideMap.open(plan.slides, plan.work)
    plan.resolve(smap)
    if a.check:
        rehearse(plan, smap)
        print(plan.summary())
        todo = (
            [f'{len(smap.unread())} slides are not read yet: run scan.py slides until CLEAN'] if smap.unread() else []
        )
        todo += undrawn_figures(plan) + shrunk_content()
        status(todo, 'config.py is valid and fits the slides')
        return
    build(plan, smap, a.out)


if __name__ == '__main__':
    cli(main)
