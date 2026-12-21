"""The question index workbook, written from the resolved plan and from where build.py put each solve page.

Sheets
  Chapters     per chapter: places asked, marks, share, recent-weighted share, priority, first PDF page, KEY / SKIM / SKIP slide counts
  Topics       per topic, highest recent-weighted share first: the same, plus where its solve set starts
  <chapter>    one row per question: topic, slides to read, every place it was asked, marks, answer source, solve pages
  Places       the ledger: one row per place a question was asked (source, label, page, marks stated / size / estimated / used, weight)
  Sources      one row per source: what it is, its weight and why, its answer file, marks found against the total it states, doubts
  Marks scale  the marks each size stands for, and why
  Slide guide  runs of KEY / SKIM / SKIP slides
Marks are the marks used (stated, else estimated from the size). Recent-weighted shares multiply each place's marks by its source's weight.
"""
import datetime
import io
import re
import zipfile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from base import pages_text, range_text
from plan import SLIDE_TAGS, TAGS

HEAD_FILL = PatternFill('solid', fgColor='F3F3F3')


def _priority(share, chapter):
    """Priority from the recent-weighted share in percent."""
    if share <= 0:
        return '5 - Skip (never asked)'
    steps = (10, 3, 1) if chapter else (6, 2, 1)
    return '1 - Must do' if share >= steps[0] else '2 - High' if share >= steps[1] else '3 - Medium' if share >= steps[2] else '4 - Low'


def _sheet(wb, title, cols, widths=None):
    name = re.sub(r'[:\\/?*\[\]]', '-', title)[:31].strip() or 'Sheet'
    k = 2
    while name in wb.sheetnames:
        name = f'{name[:27]} ({k})'
        k += 1
    ws = wb.create_sheet(name)
    ws.append(cols)
    for cell in ws[1]:
        cell.fill, cell.font = HEAD_FILL, Font(bold=True)
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    ws.freeze_panes = 'A2'
    return ws


def _percent(ws, cols):
    for c in cols:
        for cell in ws[c][1:]:
            cell.number_format = '0.0%'


def write(plan, layout, path):
    """layout: question={id: dict(first, last, label_first, label_last)}, chapter_page={title: PDF page}, solve_set={topic: dict(label, page)}."""
    srcs, qs = plan.sources, plan.questions
    places = [(q, p) for q in qs for p in q.places]
    total = sum(p.used for _, p in places) or 1
    weighted = sum(p.used * srcs[p.source].weight for _, p in places) or 1
    chapter_of_q = lambda q: plan.topics[q.topic].chapter
    n_src = len(srcs)

    def stats(subset):
        ps = [(q, p) for q, p in places if q in subset]
        m = sum(p.used for _, p in ps)
        return len(ps), m, m / total, sum(p.used * srcs[p.source].weight for _, p in ps) / weighted, {p.source for _, p in ps}

    def slides_to_read(q):
        t = plan.topics[q.topic]
        extra = [x for x in q.taught if not t.range or not t.range[0] <= x <= t.range[1]]
        return ', '.join(filter(None, [range_text(t.range) or f'p. {t.anchor}', pages_text(extra)]))

    def answer(q):
        if q.by == 'ai':
            return 'Not answered in any source', 'Solved by AI*'
        s = srcs[q.answer.source]
        return f'{s.answers} {pages_text(q.answer.pages)}', 'Key + AI-completed steps*' if q.by == 'key+ai' else 'Official answer'

    wb = Workbook()
    wb.remove(wb.active)

    ws = _sheet(wb, 'Chapters', ['Chapter', 'Original slides', 'Places asked', 'Marks', 'Share of all marks', 'Recent-weighted share', f'Sources asked in (of {n_src})',
                                 'Priority', 'Starts at PDF page', 'KEY / SKIM / SKIP slides'], [40, 14, 12, 10, 14, 18, 18, 22, 14, 20])
    for i, (title, first) in enumerate(plan.chapters):
        last = plan.chapters[i + 1][1] - 1 if i + 1 < len(plan.chapters) else plan.n
        n, m, share, recent, used = stats([q for q in qs if chapter_of_q(q) == title])
        tags = [plan.tags[p] for p in range(first, last + 1)]
        ws.append([title, f'{first}-{last}', n, m, share, recent, len(used), _priority(100 * recent, True), layout['chapter_page'][title], ' / '.join(str(tags.count(t)) for t in SLIDE_TAGS)])
    end = ws.max_row
    ws.append(['Total', None, f'=SUM(C2:C{end})', f'=SUM(D2:D{end})', f'=SUM(E2:E{end})', f'=SUM(F2:F{end})'])
    _percent(ws, 'EF')

    wt = _sheet(wb, 'Topics', ['Topic', 'Chapter', 'Slides to read', 'Questions', 'Places asked', 'Marks', 'Share of all marks', 'Recent-weighted share', 'Sources',
                               'Newest source', 'Priority', 'Solve set label', 'Solve set PDF page'], [36, 30, 16, 10, 12, 10, 14, 18, 10, 26, 16, 14, 14])
    rows = []
    for key, t in plan.topics.items():
        tq = plan.questions_of(key)
        if not tq:
            continue
        n, m, share, recent, used = stats(tq)
        newest = min((srcs[s] for s in used), key=lambda s: s.rank)
        rows.append([t.name, t.chapter, range_text(t.range) or f'p. {t.anchor}', len(tq), n, m, share, recent, len(used), newest.name, _priority(100 * recent, False),
                     layout['solve_set'].get(key, {}).get('label', 'after its slides'), layout['solve_set'].get(key, {}).get('page', '')])
    for row in sorted(rows, key=lambda r: -r[7]):
        wt.append(row)
    _percent(wt, 'GH')

    for title, _ in plan.chapters:
        cq = [q for q in qs if chapter_of_q(q) == title]
        if not cq:
            continue
        s = _sheet(wb, title, ['Question', 'Topic', 'Slides to read', 'Times asked', 'Asked in', 'Marks', 'Answer source', 'Answer type', 'Solve pages (labels)', 'PDF pages'],
                   [10, 30, 16, 11, 60, 8, 28, 22, 20, 10])
        for q in cq:
            src, kind = answer(q)
            at = layout['question'][q.id]
            s.append([q.id, plan.topics[q.topic].name, slides_to_read(q), len(q.places),
                      '\n'.join(f'{srcs[p.source].name} {p.shown} ({srcs[p.source].file} p.{p.page})' for p in q.places), q.total, src, kind,
                      f"{at['label_first']} to {at['label_last']}", f"{at['first']}-{at['last']}"])
            s.cell(s.max_row, 5).alignment = Alignment(wrap_text=True, vertical='top')
        s.append([None, None, None, None, 'Total', f'=SUM(F2:F{s.max_row})'])

    wp = _sheet(wb, 'Places', ['Question', 'Chapter', 'Topic', 'Source', 'File', 'Label', 'Page', 'Marks stated', 'Size', 'Marks estimated', 'Marks used', 'Source weight', 'Solve pages'],
                [10, 30, 30, 26, 26, 8, 6, 12, 8, 14, 11, 12, 18])
    for q, p in sorted(places, key=lambda qp: (srcs[qp[1].source].rank, qp[1].page, qp[0].id)):
        at = layout['question'][q.id]
        wp.append([q.id, chapter_of_q(q), plan.topics[q.topic].name, srcs[p.source].name, srcs[p.source].file, p.shown, p.page, p.marks, p.size, p.estimate, p.used,
                   srcs[p.source].weight, f"{at['label_first']} to {at['label_last']}"])

    wsrc = _sheet(wb, 'Sources', ['Id', 'Name', 'Title', 'File', 'Kind', 'Date', 'Made for this course', 'Weight', 'Why this weight', 'Answer file', 'Places', 'Marks stated',
                                  'Total the document states', 'Check', 'Doubts'], [16, 24, 40, 26, 10, 12, 12, 8, 40, 26, 8, 12, 14, 24, 40])
    for src in sorted(srcs.values(), key=lambda s: s.rank):
        mine = [p for _, p in places if p.source == src.id]
        stated = sum(p.marks for p in mine if p.marks is not None)
        check = '' if src.total is None else ('adds up' if abs(stated - src.total) < 0.01 else f'differs by {stated - src.total:+g}')
        wsrc.append([src.id, src.name, src.title, src.file, src.kind, src.date, 'yes' if src.for_course else 'no', src.weight, src.basis, src.answers if src.key else '(same file)',
                     len(mine), stated, src.total, check, src.unsure])

    ms = _sheet(wb, 'Marks scale', ['Size', 'Marks used', 'Based on'], [10, 12, 60])
    for size, value, basis in plan.scale:
        ms.append([size, value, basis])
    ms.append([])
    ms.append(['A place that states no marks takes the marks of its question\'s size (small / mid / big, judged from the size and depth of the solution). Stated marks are never changed.'])

    g = _sheet(wb, 'Slide guide', ['Original slides', 'Tag', 'Meaning'], [16, 8, 80])
    runs = []
    for p in sorted(plan.tags):
        if runs and runs[-1][2] == plan.tags[p] and runs[-1][1] == p - 1:
            runs[-1][1] = p
        else:
            runs.append([p, p, plan.tags[p]])
    for a, b, t in runs:
        g.append([f'{a}-{b}' if a != b else str(a), t, TAGS[t][1]])
    _save_reproducibly(wb, path)
    return wb.sheetnames


def _save_reproducibly(wb, path):
    """Save so that the same plan gives a byte-identical file (build.json's hashes then mean something): the workbook's
    created / modified times and every zip entry's time are fixed."""
    fixed = datetime.datetime(2000, 1, 1)
    wb.properties.created = wb.properties.modified = fixed
    buf = io.BytesIO()
    wb.save(buf)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as src, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == 'docProps/core.xml':
                data = re.sub(rb'(<dcterms:(?:created|modified)[^>]*>)[^<]*', rb'\g<1>2000-01-01T00:00:00Z', data)
            dst.writestr(zipfile.ZipInfo(info.filename, date_time=fixed.timetuple()[:6]), data, zipfile.ZIP_DEFLATED)
    with open(path, 'wb') as f:
        f.write(out.getvalue())
