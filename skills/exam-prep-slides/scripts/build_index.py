"""Build the weightage and question index workbook from the same config as assemble.py.

usage: python3 build_index.py CONFIG.py OUT_DIR        (run assemble.py first: reads records.json and _build.json)

Sheets
  Chapter weightage   marks per chapter, share, recent-weighted share, priority, KEY/SKIM/SKIP slide counts
  Topic weightage     the same per topic, with where its solve set starts
  one per chapter     every question: slides to read, source, marks (stated / estimated from size / combined),
                      question and answer pages, the solve pages' labels and PDF pages
  Marks scale         the marks each size stands for and how they were found (marks.py)
  Slide guide         runs of KEY / SKIM / SKIP slides
"""
import json
import os
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

import marks
from common import load_config, pages_text, range_text
from tagging import as_ranges
from tags import TAGS

HEAD_FILL = PatternFill('solid', fgColor='F3F3F3')
TAG_WORD = {k: TAGS[k][1] for k in 'KSX'}


def chapter_priority(share):
    return ('1 - Must do' if share >= 10 else '2 - High' if share >= 3 else '3 - Medium' if share >= 1
            else '4 - Low' if share > 0 else '5 - Skip (never asked)')


def topic_priority(share):
    return '1 - Must do' if share >= 6 else '2 - High' if share >= 2 else '3 - Medium' if share >= 1 else '4 - Low'


def sheet_name(title, wb):
    """Excel-safe, unique sheet name (no : \\ / ? * [ ], at most 31 characters)."""
    name = re.sub(r'[:\\/?*\[\]]', '-', title)[:31].strip() or 'Chapter'
    k = 2
    while name in wb.sheetnames:
        name = f'{name[:27]} ({k})'
        k += 1
    return name


def header(ws, cols):
    ws.append(cols)
    for cell in ws[ws.max_row]:
        cell.fill = HEAD_FILL
        cell.font = Font(bold=True)


def percent(ws, cols):
    for col in cols:
        for cell in ws[col][1:]:
            cell.number_format = '0.0%'


def build(cfg, out):
    with open(os.path.join(out, 'records.json'), encoding='utf-8') as fh:
        records = json.load(fh)
    with open(os.path.join(out, 'bookmark_pages.json'), encoding='utf-8') as fh:
        chapter_page = json.load(fh)
    with open(os.path.join(out, '_build.json'), encoding='utf-8') as fh:
        built = json.load(fh)
    _, mark_info = marks.apply(cfg.U)
    U, TOPICS, PAPERS, ORDER = cfg.U, cfg.TOPICS, cfg.PAPERS, cfg.ORDER
    chapters = [tuple(c) for c in built['chapters']]
    chapter_of_topic = built['topic_chapter']
    tags = {int(p): t for p, t in built['tags'].items()}
    weight = {p: PAPERS[p].get('weight', 1) for p in ORDER}
    total = sum(u['m'] for u in U) or 1
    recent_total = sum(u['m'] * weight[u['paper']] for u in U) or 1
    ends = {t: (chapters[i + 1][1] - 1 if i + 1 < len(chapters) else built['n']) for i, (t, _) in enumerate(chapters)}
    in_chapter = lambda t: [u for u in U if chapter_of_topic[u['topic']] == t]

    wb = Workbook()
    ws = wb.active
    ws.title = 'Chapter weightage'
    header(ws, ['Chapter', 'Original slides', f'Marks, combined ({len(ORDER)} sources)', 'Share of all marks',
                'Recent-weighted share', f'Sources asked in (of {len(ORDER)})', 'Priority', 'Starts at PDF page',
                'KEY / SKIM / SKIP slides'])
    for row, (t, p) in enumerate(chapters, 2):
        us = in_chapter(t)
        m = sum(u['m'] for u in us)
        recent = sum(u['m'] * weight[u['paper']] for u in us) / recent_total
        tg = [tags[x] for x in range(p, ends[t] + 1)]
        ws.append([t, f'{p}-{ends[t]}', m, f'=C{row}/SUM($C$2:$C${len(chapters) + 1})', recent,
                   len({u['paper'] for u in us}), chapter_priority(100 * recent), chapter_page[t],
                   f"{tg.count('K')} / {tg.count('S')} / {tg.count('X')}"])
    n = len(chapters) + 1
    ws.append(['Total', None, f'=SUM(C2:C{n})', f'=SUM(D2:D{n})', f'=SUM(E2:E{n})'])
    percent(ws, 'DE')
    ws.append([])
    ws.append(["Recent-weighted share uses each source's weight (newer sources count more). Priority uses it."])

    wt = wb.create_sheet('Topic weightage')
    header(wt, ['Topic', 'Chapter', 'Slides to read', 'Marks (combined)', 'Share of all marks', 'Recent-weighted share',
                'Sources', 'Most recent source', 'Priority', 'Solve set label', 'Solve set PDF page'])
    rows = []
    for key, tp in TOPICS.items():
        us = [u for u in U if u['topic'] == key]
        if not us:
            continue
        m = sum(u['m'] for u in us)
        recent = sum(u['m'] * weight[u['paper']] for u in us) / recent_total
        first = built['solve_sets'][key]
        rows.append([tp['name'], chapter_of_topic[key], range_text(tp['range']), m, m / total, recent,
                     len({u['paper'] for u in us}), sorted({u['paper'] for u in us}, key=ORDER.index)[0],
                     topic_priority(100 * recent), first['label'], first['page']])
    for row in sorted(rows, key=lambda r: -r[5]):
        wt.append(row)
    percent(wt, 'EF')

    order = list(TOPICS)
    for t, _ in chapters:
        us = sorted(in_chapter(t), key=lambda u: (TOPICS[u['topic']]['anchor'], order.index(u['topic']),
                                                   ORDER.index(u['paper']), str(u['q'])))
        if not us:
            continue
        s = wb.create_sheet(sheet_name(t, wb))
        header(s, ['Heading', 'Slides to read', 'Source', 'Date', 'Q no.', 'Marks (stated)', 'Size',
                   'Marks (estimated from size)', 'Marks (combined)', 'Question file & page', 'Answer source',
                   'Answer type', 'Solve pages (label)', 'PDF pages'])
        for u in us:
            rec, p = records[f"{u['paper']}|{u['q']}"], PAPERS[u['paper']]
            if u['ai'] is True or not u['akp']:
                src, kind = 'Not in answer key', 'Solved by AI*'
            else:
                src = f"{p.get('kfile') or p['qfile']} {pages_text(u['akp'])}"
                kind = 'Key + AI steps*' if u['ai'] == 'part' else 'Official key'
            tp = TOPICS[u['topic']]
            slides = ', '.join(filter(None, [range_text(tp['range']), pages_text(
                [x for x in u.get('taught', []) if not tp['range'] or not tp['range'][0] <= x <= tp['range'][1]])]))
            row = s.max_row + 1
            s.append([tp['name'], slides or str(tp['anchor']), u['paper'], p.get('date', ''), u['q'],
                      u['marks'] if u['marks'] is not None else '', u['size'].title(),
                      u['est'] if u['est'] is not None else '', f'=IF(F{row}<>"",F{row},H{row})',
                      f"{p['qfile']} p.{u['qp']}", src, kind, f"{rec['label_from']} to {rec['label_to']}",
                      f"{rec['abs_from']}-{rec['abs_to']}"])
        last = s.max_row
        s.append([None, None, None, None, 'Total', f'=SUM(F2:F{last})', None, f'=SUM(H2:H{last})', f'=SUM(I2:I{last})'])
        s.freeze_panes = 'B2'

    ms = wb.create_sheet('Marks scale')
    header(ms, ['Size', 'Marks used', 'Based on'])
    for size, value, basis in mark_info:
        ms.append([size.title(), value, basis])
    ms.append([])
    ms.append(['Questions with no stated marks are sized by the AI (small / mid / big) from the size and depth of '
               'their solution; the size then takes the marks above. Stated marks are never changed.'])

    g = wb.create_sheet('Slide guide')
    header(g, ['Original slides', 'Tag', 'Meaning'])
    for a, b, t in as_ranges(tags):
        g.append([f'{a}-{b}' if a != b else str(a), TAG_WORD[t], TAGS[t][2]])

    path = os.path.join(out, cfg.INDEX_NAME)
    wb.save(path)
    print('index ->', path, wb.sheetnames)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build(load_config(sys.argv[1]), sys.argv[2])


if __name__ == '__main__':
    main()
