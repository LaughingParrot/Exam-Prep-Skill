"""Build the study copy: solve pages after each topic's anchor slide, corner tags on every original slide,
legend after slide 1, bookmarks kept on the original pages, page labels '<slide>-S<k>' / '<slide>-I<k>' for inserted pages.

usage: python3 assemble.py CONFIG_MODULE_PATH OUT_DIR
CONFIG module may also define ANNOTS (see annotate() in helpers.py): clarifying notes drawn on thin original slides,
  or an IDEA slide inserted after the slide when the note would not fit without covering something.
CONFIG module must define (see references/content_format.md):
  SLIDES        path of the original slide PDF
  PAPERS        {paper_id: dict(qfile='25-26_S2_.pdf', kfile='25-26_S2_A.pdf' (optional), date='06-05-2026' (optional), weight=3 (optional))}
                paper_id doubles as the title; date, kfile and weight are given only if the source has them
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
import marks as _marks
MARK_TABLE, MARK_INFO = _marks.apply(U)
TOT = sum(u['m'] for u in U)
from tags import TAGS, ORDER as TAGORDER
TAGCOL = {k: (v[0], v[1]) for k, v in TAGS.items()}
ANNOTS = getattr(cfg, 'ANNOTS', [])

def pages(ps):
    if not ps: return ''
    return f'p.{min(ps)}–{max(ps)}' if len(ps) > 1 and max(ps) - min(ps) == len(ps) - 1 else 'p.' + ', '.join(map(str, ps))
def ai_only(u): return u['ai'] is True or not u['akp']
def footer(u):
    """File name, question number and pages; title (paper id), date and marks only when the source has them."""
    p = PAPERS[u['paper']]; stem = os.path.splitext(p['qfile'])[0]
    head = '' if u['paper'] in (p['qfile'], stem) else u['paper'] + (f" ({p['date']})" if p.get('date') else '') + ', '
    q = f"Q: {head}{u['q']}" + (f" [{u['marks']:g} m]" if u['marks'] is not None else '') + f" – {p['qfile']} p.{u['qp']}"
    a = 'Ans: solved by AI*' if ai_only(u) else f"Ans: {p.get('kfile') or p['qfile']} {pages(u['akp'])}" + (' (+ AI-completed steps*)' if u['ai'] == 'part' else '')
    return q + '    |    ' + a
def fnote(u):
    if ai_only(u): return '* Solved by AI – not in the official answer key; method as taught in these slides.'
    if u['ai'] == 'part': return '* Lines marked * were completed by AI; everything else is the official answer key.'
    return None
def tag_of(p):
    for a, b, t in cfg.RANGES:
        if a <= p <= b: return t
    return 'S'

def build_solve(path):
    c = canvas.Canvas(path, pagesize=(W, H))
    s = Slide(c, 'arial', 'How to use this copy', 'Inserted page – original slides are unchanged; corner tags were added on top.'); s.frame()
    y = s.ytop - 10
    for t in TAGORDER:
        col, lab = TAGCOL[t]; txt = TAGS[t][2]
        c.setFillColor(HexColor(col)); p = c.beginPath(); p.moveTo(60, y); p.lineTo(110, y); p.lineTo(110, y - 50); p.close(); c.drawPath(p, stroke=0, fill=1)
        c.saveState(); c.translate(95, y - 15); c.rotate(-45); c.setFillColor(white); c.setFont('Sans-B', TAGS[t][3]); c.drawCentredString(0, 2, lab); c.restoreState()
        Text(f'<b>{lab}</b> – {txt}', size=15).draw(s, 130, y - 6, 540); y -= 56
    y -= 6
    para = Text('Solve slides copy the look of the slides around them. Each question is followed by its solution; the paper, page and answer-key page are in the small footer. Questions are ordered newest paper first. Answers marked * were solved by AI.', size=16); para.draw(s, 60, y, 600)
    if ANNOTS:
        t = Text('Orange ▸ notes with an arrow, drawn on a slide, explain a step the slide leaves out. An IDEA slide (purple corner tag) follows when a longer explanation is needed.', size=14)
        t.draw(s, 60, y - para.height(s, 600) - 8, 600)
    c.showPage(); idx = 1
    groups = {}
    for t, tp in TOPICS.items():
        us = sorted([u for u in U if u['topic'] == t], key=lambda u: (ORDER.index(u['paper']), u['q']))
        if us: groups.setdefault(tp['anchor'], []).append((t, us))
    plan, recs = [], {}
    for anchor in sorted(groups):
        tpl = cfg.TPL[anchor]; start = idx; th = []
        for t, us in groups[anchor]:
            marks = sum(u['m'] for u in us); papers = sorted({u['paper'] for u in us}, key=ORDER.index)
            est = any(u['est'] is not None for u in us); mk = ('≈' if est else '') + f'{marks:g}'
            els = [Text(f'Asked in <b>{len(papers)}/{len(ORDER)}</b> sources · <b>{mk}</b> marks ({100 * marks / TOT:.1f}% of all marks)' + (' · ≈ = estimated from question size' if est else '') + f' · first listed: <b>{papers[0]}</b>', size=18),
                   Table([['Paper', 'Question', 'Marks', 'Answer']] + [[u['paper'], u['q'], f"{u['marks']:g}" if u['marks'] is not None else f"≈{u['est']:g}", 'AI*' if ai_only(u) else ('Key + AI*' if u['ai'] == 'part' else 'Key')] for u in us], size=13)]
            th.append((t, idx - start))
            idx += flow(c, tpl, f"Solve Set: {TOPICS[t]['name']}", f"Inserted solve set – newest paper first. Topic slides: {TOPICS[t]['slides']}.", els,
                        footnote='* AI = solved by AI (not in the official key).' if any(u['ai'] or not u['akp'] for u in us) else None)
            for u in us:
                first = idx; name = TOPICS[t]['name']
                qe = list(u['Q']) + ([Note('Hint: ' + u['hint'])] if u.get('hint') else [])
                idx += flow(c, tpl, f'Solve: {name}', footer(u), qe)
                star = '*' if ai_only(u) else ''
                idx += flow(c, tpl, f'Solution: {name}{star}', footer(u), u['A'], fnote(u))
                if u.get('A2'): idx += flow(c, tpl, f'Solution: {name}{star} (contd.)', footer(u), u['A2'], fnote(u))
                recs[f"{u['paper']}|{u['q']}"] = (anchor, first - start, idx - 1 - start)
        plan.append((anchor, start, idx - start, th))
    c.save(); return plan, recs

def tag_pdf(path):
    c = canvas.Canvas(path, pagesize=(W, H))
    for t in TAGORDER:
        col, lab = TAGCOL[t]
        c.setFillColor(HexColor(col)); p = c.beginPath(); p.moveTo(W - 46, H); p.lineTo(W, H); p.lineTo(W, H - 46); p.close(); c.drawPath(p, stroke=0, fill=1)
        c.saveState(); c.translate(W - 15, H - 15); c.rotate(-45); c.setFillColor(white); c.setFont('Sans-B', TAGS[t][3]); c.drawCentredString(0, 2, lab); c.restoreState(); c.showPage()
    c.save()

def tpl_for(page):
    if not cfg.TPL: return 'arial'
    return cfg.TPL[min(cfg.TPL, key=lambda a: abs(a - page))]

def build_annotations(ov_path, cc_path):
    """Overlay page per annotated original slide (notes that fit) and idea slides (notes that do not).
    Returns ({slide: overlay page index}, {slide: (first page, count)} in the idea pdf)."""
    if not ANNOTS: return {}, {}
    import pdfplumber
    from annot import place, draw_overlay
    by_page = {}
    for a in ANNOTS: by_page.setdefault(a['page'], []).append(a)
    sizes = PdfReader(cfg.SLIDES).pages
    ov = canvas.Canvas(ov_path); cc = canvas.Canvas(cc_path, pagesize=(W, H)); ov_idx, cc_idx = {}, {}; nov = ncc = 0
    with pdfplumber.open(cfg.SLIDES) as doc:
        for page in sorted(by_page):
            m = sizes[page - 1].mediabox; ov.setPageSize((float(m.width), float(m.height)))
            extra, drew, start = [], False, ncc
            for a in by_page[page]:
                pl, why = (None, 'idea slide requested') if a['idea_only'] else place(doc, page, a['target'], a['text'], extra)
                if pl:
                    draw_overlay(ov, pl); extra += pl['obstacles']; drew = True; print(f'slide {page}: note placed')
                    continue
                print(f'slide {page}: note not placed ({why}) -> IDEA slide')
                title = a['title'] or ' '.join(a['text'].split()[:6])
                ncc += flow(cc, a['tpl'] or tpl_for(page), f'Idea: {title}', f'Inserted idea slide – explains slide {page}', a['idea'] or [Text(a['text'], size=18)])
            if drew: ov.showPage(); ov_idx[page] = nov; nov += 1
            if ncc > start: cc_idx[page] = (start, ncc - start)
    if nov: ov.save()
    if ncc: cc.save()
    return ov_idx, cc_idx

plan, recs = build_solve(f'{OUT}/_solve.pdf'); tag_pdf(f'{OUT}/_tags.pdf')
ov_idx, cc_idx = build_annotations(f'{OUT}/_annot.pdf', f'{OUT}/_idea.pdf')
ovr = PdfReader(f'{OUT}/_annot.pdf') if ov_idx else None; cpr = PdfReader(f'{OUT}/_idea.pdf') if cc_idx else None
tags = PdfReader(f'{OUT}/_tags.pdf'); tp = {t: tags.pages[n] for n, t in enumerate(TAGORDER)}
src = PdfReader(cfg.SLIDES); solv = PdfReader(f'{OUT}/_solve.pdf'); w = PdfWriter()
newidx, final_anchor = {}, {}; groups = {a: (s, n, th) for a, s, n, th in plan}
for i, page in enumerate(src.pages, 1):
    pg = w.add_page(page)
    pg.merge_transformed_page(tp[tag_of(i)], Transformation().translate(float(pg.mediabox.width) - W, float(pg.mediabox.height) - H))
    if i in ov_idx: pg.merge_page(ovr.pages[ov_idx[i]])
    newidx[i] = len(w.pages) - 1
    if i == 1: w.add_page(solv.pages[0])
    if i in cc_idx:
        s0, n0 = cc_idx[i]
        for k in range(s0, s0 + n0): w.add_page(cpr.pages[k]).merge_page(tp['I'])
    if i in groups:
        s, n, _ = groups[i]; final_anchor[i] = len(w.pages)
        for k in range(s, s + n): w.add_page(solv.pages[k]).merge_page(tp['V'])
N = len(w.pages); lab = [None] * N
for o, ix in newidx.items(): lab[ix] = ('o', o, 0)
# kind of every inserted page: I = idea slide, S = legend / solve page (they count separately: <slide>-I<k>, <slide>-S<k>)
for i in range(N):
    if lab[i] is None: lab[i] = ('?', 0, 0)
for o, ix in newidx.items():
    j = ix + 1
    if o == 1: lab[j] = ('S', o, 0); j += 1                                   # legend
    for _ in range(cc_idx.get(o, (0, 0))[1]): lab[j] = ('I', o, 0); j += 1
    while j < N and lab[j][0] == '?': lab[j] = ('S', o, 0); j += 1
cnt = {}
for i in range(N):
    if lab[i][0] == 'o': cnt = {'S': 0, 'I': 0}
    else: cnt[lab[i][0]] += 1; lab[i] = (lab[i][0], lab[i][1], cnt[lab[i][0]])
i = 0
while i < N:
    j = i
    if lab[i][0] == 'o':
        while j + 1 < N and lab[j + 1][0] == 'o' and lab[j + 1][1] == lab[j][1] + 1: j += 1
        w.set_page_label(i, j, style='/D', start=lab[i][1])
    else:
        while j + 1 < N and lab[j + 1][0] == lab[i][0] and lab[j + 1][1] == lab[i][1]: j += 1
        w.set_page_label(i, j, style='/D', prefix=f'{lab[i][1]}-{lab[i][0]}', start=lab[i][2])
    i = j + 1
# bookmarks: same titles/pages as the original top level, solve sets as red children
r = PdfReader(cfg.SLIDES); tops = {}
bms = [(x.title, r.get_destination_page_number(x) + 1) for x in r.outline if not isinstance(x, list)]
for title, p in bms: tops[title] = w.add_outline_item(title, newidx[p])
w.add_outline_item('How to use this copy (legend)', newidx[1] + 1, parent=tops[bms[0][0]], color=(0.1, 0.4, 0.1))
for a, s, n, th in plan:
    for t, rel in th: w.add_outline_item(f"Solve: {TOPICS[t]['name']}", final_anchor[a] + rel, parent=tops[TOPICS[t]['bm']], color=(0.7, 0, 0))
w.page_mode = '/UseOutlines'
out_pdf = os.path.join(OUT, getattr(cfg, 'OUT_NAME', 'Slides with solve pages.pdf'))
with open(out_pdf, 'wb') as fh: w.write(fh)
pre = lambda a: 1 if a == 1 else 0        # S-labelled pages before the solve pages (the legend); idea slides have their own -I labels
json.dump({k: dict(abs_from=final_anchor[a] + f + 1, abs_to=final_anchor[a] + l + 1, label_from=f'{a}-S{pre(a) + f + 1}', label_to=f'{a}-S{pre(a) + l + 1}') for k, (a, f, l) in recs.items()},
          open(f'{OUT}/records.json', 'w'), indent=1)
json.dump({t: newidx[p] + 1 for t, p in bms}, open(f'{OUT}/bookmark_pages.json', 'w'))
print('solve pages', len(solv.pages), '| total', N, '->', out_pdf)
