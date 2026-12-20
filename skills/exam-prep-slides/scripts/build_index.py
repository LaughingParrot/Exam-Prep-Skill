"""Build the weightage + question index workbook (.xlsx) from the same CONFIG used by assemble.py.
usage: python3 build_index.py CONFIG_MODULE_PATH OUT_DIR      (run assemble.py first: needs OUT_DIR/records.json)
Optional in CONFIG: VIDEOS = {topic_key: youtube_search_url}, THIN = {topic keys the slides cover poorly}"""
import sys, os, json, importlib.util
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
cfg_path, OUT = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location('cfg', cfg_path); cfg = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(os.path.abspath(cfg_path))); spec.loader.exec_module(cfg)
from pypdf import PdfReader
U, TOPICS, PAPERS, ORDER = cfg.U, cfg.TOPICS, cfg.PAPERS, cfg.ORDER
import marks as _marks
MARK_TABLE, MARK_INFO = _marks.apply(U)
R = json.load(open(f'{OUT}/records.json')); BMP = json.load(open(f'{OUT}/bookmark_pages.json'))
VIDEOS, THIN = getattr(cfg, 'VIDEOS', {}), set(getattr(cfg, 'THIN', []))
W8 = {p: PAPERS[p].get('weight', 1) for p in ORDER}
TOT = sum(u['m'] for u in U); RTOT = sum(u['m'] * W8[u['paper']] for u in U)
r = PdfReader(cfg.SLIDES); bms = [(x.title, r.get_destination_page_number(x) + 1) for x in r.outline if not isinstance(x, list)]
npg = len(r.pages); ends = {t: (bms[i + 1][1] - 1 if i + 1 < len(bms) else npg) for i, (t, p) in enumerate(bms)}
def tag_of(p):
    for a, b, t in cfg.RANGES:
        if a <= p <= b: return t
    return 'S'
def prio(p): return '1 - Must do' if p >= 10 else '2 - High' if p >= 3 else '3 - Medium' if p >= 1 else '4 - Low' if p > 0 else '5 - Skip (never asked)'
def tprio(p): return '1 - Must do' if p >= 6 else '2 - High' if p >= 2 else '3 - Medium' if p >= 1 else '4 - Low'
def pg(ps): return '' if not ps else (f'p.{min(ps)}–{max(ps)}' if len(ps) > 1 else f'p.{ps[0]}')
wb = Workbook(); hf = PatternFill('solid', fgColor='F3F3F3')
def hdr(ws, cols):
    ws.append(cols)
    for c in ws[1]: c.fill = hf; c.font = Font(bold=True)
ws = wb.active; ws.title = 'Bookmark weightage'
hdr(ws, ['Bookmark', 'Original slides', f'Marks, combined ({len(ORDER)} sources)', 'Share of all marks', 'Recent-weighted share', f'Papers asked in (of {len(ORDER)})', 'Priority', 'Starts at PDF page', 'KEY / SKIM / SKIP slides'])
for i, (t, p) in enumerate(bms, 2):
    us = [u for u in U if TOPICS[u['topic']]['bm'] == t]; m = sum(u['m'] for u in us); rw = sum(u['m'] * W8[u['paper']] for u in us)
    tg = [tag_of(x) for x in range(p, ends[t] + 1)]
    ws.append([t, f'{p}-{ends[t]}', m, f'=C{i}/SUM($C$2:$C${len(bms) + 1})', rw / RTOT, len({u['paper'] for u in us}), prio(100 * rw / RTOT), BMP[t], f"{tg.count('K')} / {tg.count('S')} / {tg.count('X')}"])
n = len(bms) + 1; ws.append(['Total', None, f'=SUM(C2:C{n})', f'=SUM(D2:D{n})', f'=SUM(E2:E{n})'])
for col in 'DE':
    for c in ws[col][1:]: c.number_format = '0.0%'
ws.append([]); ws.append(['Recent-weighted share uses each paper\'s weight (newer papers count more). Priority uses it.'])
wt = wb.create_sheet('Topic weightage')
hdr(wt, ['Topic', 'Bookmark', 'Slides to read', 'Marks (combined)', 'Share of all marks', 'Recent-weighted share', 'Papers', 'Most recent paper', 'Priority', 'Solve set label', 'Solve set PDF page'])
rows = []
for k, tp in TOPICS.items():
    us = [u for u in U if u['topic'] == k]
    if not us: continue
    m = sum(u['m'] for u in us); rw = sum(u['m'] * W8[u['paper']] for u in us)
    f = min((R[f"{u['paper']}|{u['q']}"] for u in us), key=lambda x: x['abs_from'])
    rows.append([tp['name'], tp['bm'], tp['slides'], m, m / TOT, rw / RTOT, len({u['paper'] for u in us}), sorted({u['paper'] for u in us}, key=ORDER.index)[0],
                 tprio(100 * rw / RTOT), f"{tp['anchor']}-S{int(f['label_from'].split('-S')[1]) - 1}", f['abs_from'] - 1])
for row in sorted(rows, key=lambda x: -x[5]): wt.append(row)
for col in 'EF':
    for c in wt[col][1:]: c.number_format = '0.0%'
order = list(TOPICS)
for t, p in bms:
    us = [u for u in U if TOPICS[u['topic']]['bm'] == t]
    if not us: continue
    us.sort(key=lambda u: (TOPICS[u['topic']]['anchor'], order.index(u['topic']), ORDER.index(u['paper']), u['q']))
    s = wb.create_sheet(t[:31])
    hdr(s, ['Heading', 'Slides to read', 'Paper', 'Date', 'Q no.', 'Marks (stated)', 'Size', 'Marks (estimated from size)', 'Marks (combined)', 'Question file & page', 'Answer source', 'Answer type', 'Solve pages (label)', 'PDF pages', 'Need video?', 'Video'])
    for u in us:
        rec = R[f"{u['paper']}|{u['q']}"]; P = PAPERS[u['paper']]
        if u['ai'] is True or not u['akp']: src, typ = 'Not in answer key', 'Solved by AI*'
        else: src = f"{P.get('kfile') or P['qfile']} {pg(u['akp'])}"; typ = 'Key + AI steps*' if u['ai'] == 'part' else 'Official key'
        row = s.max_row + 1
        s.append([TOPICS[u['topic']]['name'], TOPICS[u['topic']]['slides'], u['paper'], P.get('date', ''), u['q'], u['marks'] if u['marks'] is not None else '', u['size'].title(),
                  u['est'] if u['est'] is not None else '', f'=IF(F{row}<>"",F{row},H{row})', f"{P['qfile']} p.{u['qp']}", src, typ,
                  f"{rec['label_from']} to {rec['label_to']}", f"{rec['abs_from']}-{rec['abs_to']}", 'Yes - slides thin' if u['topic'] in THIN else 'Optional', None])
        if u['topic'] in VIDEOS:
            c = s.cell(row=s.max_row, column=16, value='YouTube search'); c.hyperlink = VIDEOS[u['topic']]; c.font = Font(color='0563C1', underline='single')
    m = s.max_row; s.append([None, None, None, None, 'Total', f'=SUM(F2:F{m})', None, f'=SUM(H2:H{m})', f'=SUM(I2:I{m})'])
    s.freeze_panes = 'B2'
ms = wb.create_sheet('Marks scale'); hdr(ms, ['Size', 'Marks used', 'Based on'])
for c, m_, b_ in MARK_INFO: ms.append([c.title(), m_, b_])
ms.append([]); ms.append(['Questions with no stated marks are sized by the AI (small / mid / big) from the size and depth of their solution; the size then takes the marks above. Stated marks are never changed.'])
g = wb.create_sheet('Slide guide'); hdr(g, ['Original slides', 'Tag', 'Meaning'])
mean = {'K': 'KEY - exam topic, solve pages follow', 'S': 'SKIM - little use', 'X': 'SKIP - no use'}
for a, b, t in cfg.RANGES: g.append([f'{a}-{b}' if a != b else str(a), {'K': 'KEY', 'S': 'SKIM', 'X': 'SKIP'}[t], mean[t]])
name = getattr(cfg, 'INDEX_NAME', 'Question index.xlsx'); wb.save(os.path.join(OUT, name)); print('index ->', os.path.join(OUT, name), wb.sheetnames)
