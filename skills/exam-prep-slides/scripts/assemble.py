"""Build the study copy: practice pages after each topic's anchor slide, corner tags on every original slide,
legend after slide 1, bookmarks kept on the original pages, page labels '<slide>-P<k>' for inserted pages.

usage: python3 assemble.py CONFIG_MODULE_PATH OUT_DIR
CONFIG module must define (see references/content_format.md):
  SLIDES        path of the original slide PDF
  PAPERS        {paper_id: dict(date='06-05-2026', qfile='25-26_S2_.pdf', kfile='25-26_S2_A.pdf' or None, weight=3)}
  ORDER         paper ids, newest first
  TOPICS        {key: dict(bm='<bookmark title>', name='Short name', slides='pp. 484-489', anchor=489)}
  TPL           {anchor_page: template name}   (templates from render.TEMPLATES / register_template)
  RANGES        [(from, to, 'K'|'S'|'X')] usefulness of every original slide
  U             list of question units built with content helpers (add())
"""
import sys, os, json, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from render import flow, Slide, Text, Note, Table, W, H
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white
from pypdf import PdfReader, PdfWriter, Transformation

cfg_path, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
spec = importlib.util.spec_from_file_location('cfg', cfg_path); cfg = importlib.util.module_from_spec(spec)
sys.path.insert(0, os.path.dirname(os.path.abspath(cfg_path))); spec.loader.exec_module(cfg)
U, TOPICS, PAPERS, ORDER = cfg.U, cfg.TOPICS, cfg.PAPERS, cfg.ORDER
TOT = sum(u['marks'] for u in U)
TAGCOL = {'K': ('#2E7D32', 'KEY'), 'S': ('#F2A900', 'SKIM'), 'X': ('#9E9E9E', 'SKIP')}

def pages(ps):
    if not ps: return ''
    return f'p.{min(ps)}–{max(ps)}' if len(ps) > 1 and max(ps) - min(ps) == len(ps) - 1 else 'p.' + ', '.join(map(str, ps))
def ai_only(u): return u['ai'] is True or not u['akp']
def footer(u):
    p = PAPERS[u['paper']]
    q = f"Q: {u['paper']} ({p['date']}), {u['q']} [{u['marks']:g} m] – {p['qfile']} p.{u['qp']}"
    a = 'Ans: solved by AI*' if ai_only(u) else f"Ans: {p['kfile']} {pages(u['akp'])}" + (' (+ AI-completed steps*)' if u['ai'] == 'part' else '')
    return q + '    |    ' + a
def fnote(u):
    if ai_only(u): return '* Solved by AI – not in the official answer key; method as taught in these slides.'
    if u['ai'] == 'part': return '* Lines marked * were completed by AI; everything else is the official answer key.'
    return None
def tag_of(p):
    for a, b, t in cfg.RANGES:
        if a <= p <= b: return t
    return 'S'

def build_practice(path):
    c = canvas.Canvas(path, pagesize=(W, H))
    s = Slide(c, 'arial', 'How to use this copy', 'Inserted page – original slides are unchanged; corner tags were added on top.'); s.frame()
    y = s.ytop - 10
    for t, txt in [('K', 'Exam topic – solved practice questions follow this group of slides.'), ('S', 'Little use – background, or only 1–2 mark theory in past papers.'),
                   ('X', 'No use for the exam – never asked, admin, or a repeat of an earlier section.')]:
        col, lab = TAGCOL[t]
        c.setFillColor(HexColor(col)); p = c.beginPath(); p.moveTo(60, y); p.lineTo(110, y); p.lineTo(110, y - 50); p.close(); c.drawPath(p, stroke=0, fill=1)
        c.setFillColor(white); c.setFont('Sans-B', 8); c.drawCentredString(100, y - 14, lab)
        Text(f'<b>{lab}</b> – {txt}', size=18).draw(s, 130, y - 6, 520); y -= 78
    Text('Practice slides copy the look of the slides around them. Each question is followed by its solution; the paper, page and answer-key page are in the small footer. Questions are ordered newest paper first. Answers marked * were solved by AI.', size=16).draw(s, 60, y, 600)
    c.showPage(); idx = 1
    groups = {}
    for t, tp in TOPICS.items():
        us = sorted([u for u in U if u['topic'] == t], key=lambda u: (ORDER.index(u['paper']), u['q']))
        if us: groups.setdefault(tp['anchor'], []).append((t, us))
    plan, recs = [], {}
    for anchor in sorted(groups):
        tpl = cfg.TPL[anchor]; start = idx; th = []
        for t, us in groups[anchor]:
            marks = sum(u['marks'] for u in us); papers = sorted({u['paper'] for u in us}, key=ORDER.index)
            els = [Text(f'Asked in <b>{len(papers)}/{len(ORDER)}</b> papers · <b>{marks:g}</b> marks ({100 * marks / TOT:.1f}% of all marks) · most recent: <b>{papers[0]}</b>', size=18),
                   Table([['Paper', 'Question', 'Marks', 'Answer']] + [[u['paper'], u['q'], f"{u['marks']:g}", 'AI*' if ai_only(u) else ('Key + AI*' if u['ai'] == 'part' else 'Key')] for u in us], size=13)]
            th.append((t, idx - start))
            idx += flow(c, tpl, f"Practice Set: {TOPICS[t]['name']}", f"Inserted practice set – newest paper first. Topic slides: {TOPICS[t]['slides']}.", els,
                        footnote='* AI = solved by AI (not in the official key).' if any(u['ai'] or not u['akp'] for u in us) else None)
            for u in us:
                first = idx; name = TOPICS[t]['name']
                qe = list(u['Q']) + ([Note('Hint: ' + u['hint'])] if u.get('hint') else [])
                idx += flow(c, tpl, f'Practice: {name}', footer(u), qe)
                star = '*' if ai_only(u) else ''
                idx += flow(c, tpl, f'Solution: {name}{star}', footer(u), u['A'], fnote(u))
                if u.get('A2'): idx += flow(c, tpl, f'Solution: {name}{star} (contd.)', footer(u), u['A2'], fnote(u))
                recs[f"{u['paper']}|{u['q']}"] = (anchor, first - start, idx - 1 - start)
        plan.append((anchor, start, idx - start, th))
    c.save(); return plan, recs

def tag_pdf(path):
    c = canvas.Canvas(path, pagesize=(W, H))
    for t in 'KSX':
        col, lab = TAGCOL[t]
        c.setFillColor(HexColor(col)); p = c.beginPath(); p.moveTo(W - 46, H); p.lineTo(W, H); p.lineTo(W, H - 46); p.close(); c.drawPath(p, stroke=0, fill=1)
        c.saveState(); c.translate(W - 15, H - 15); c.rotate(-45); c.setFillColor(white); c.setFont('Sans-B', 7.5); c.drawCentredString(0, 2, lab); c.restoreState(); c.showPage()
    c.save()

plan, recs = build_practice(f'{OUT}/_practice.pdf'); tag_pdf(f'{OUT}/_tags.pdf')
tags = PdfReader(f'{OUT}/_tags.pdf'); tp = {'K': tags.pages[0], 'S': tags.pages[1], 'X': tags.pages[2]}
src = PdfReader(cfg.SLIDES); prac = PdfReader(f'{OUT}/_practice.pdf'); w = PdfWriter()
newidx, final_anchor = {}, {}; groups = {a: (s, n, th) for a, s, n, th in plan}
for i, page in enumerate(src.pages, 1):
    pg = w.add_page(page)
    pg.merge_transformed_page(tp[tag_of(i)], Transformation().translate(float(pg.mediabox.width) - W, float(pg.mediabox.height) - H))
    newidx[i] = len(w.pages) - 1
    if i == 1: w.add_page(prac.pages[0])
    if i in groups:
        s, n, _ = groups[i]; final_anchor[i] = len(w.pages)
        for k in range(s, s + n): w.add_page(prac.pages[k])
N = len(w.pages); lab = [None] * N
for o, ix in newidx.items(): lab[ix] = ('o', o)
prev = k = 0
for i in range(N):
    if lab[i] is None: k += 1; lab[i] = ('p', prev, k)
    else: prev = lab[i][1]; k = 0
i = 0
while i < N:
    j = i
    if lab[i][0] == 'o':
        while j + 1 < N and lab[j + 1][0] == 'o' and lab[j + 1][1] == lab[j][1] + 1: j += 1
        w.set_page_label(i, j, style='/D', start=lab[i][1])
    else:
        while j + 1 < N and lab[j + 1][0] == 'p' and lab[j + 1][1] == lab[i][1]: j += 1
        w.set_page_label(i, j, style='/D', prefix=f'{lab[i][1]}-P', start=1)
    i = j + 1
# bookmarks: same titles/pages as the original top level, practice sets as red children
r = PdfReader(cfg.SLIDES); tops = {}
bms = [(x.title, r.get_destination_page_number(x) + 1) for x in r.outline if not isinstance(x, list)]
for title, p in bms: tops[title] = w.add_outline_item(title, newidx[p])
w.add_outline_item('How to use this copy (legend)', newidx[1] + 1, parent=tops[bms[0][0]], color=(0.1, 0.4, 0.1))
for a, s, n, th in plan:
    for t, rel in th: w.add_outline_item(f"Practice: {TOPICS[t]['name']}", final_anchor[a] + rel, parent=tops[TOPICS[t]['bm']], color=(0.7, 0, 0))
w.page_mode = '/UseOutlines'
out_pdf = os.path.join(OUT, getattr(cfg, 'OUT_NAME', 'Slides with practice.pdf'))
with open(out_pdf, 'wb') as fh: w.write(fh)
json.dump({k: dict(abs_from=final_anchor[a] + f + 1, abs_to=final_anchor[a] + l + 1, label_from=f'{a}-P{f + 1}', label_to=f'{a}-P{l + 1}') for k, (a, f, l) in recs.items()},
          open(f'{OUT}/records.json', 'w'), indent=1)
json.dump({t: newidx[p] + 1 for t, p in bms}, open(f'{OUT}/bookmark_pages.json', 'w'))
print('practice pages', len(prac.pages), '| total', N, '->', out_pdf)
