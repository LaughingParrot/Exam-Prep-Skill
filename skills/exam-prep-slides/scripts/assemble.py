"""Build the study copy of the slides.

usage: python3 assemble.py CONFIG.py OUT_DIR

What it makes (OUT_DIR):
  <OUT_NAME>            the original slides, unchanged underneath, with
                          - a KEY / SKIM / SKIP corner tag on every original slide (tagging.py)
                          - a legend page after slide 1
                          - notes drawn on thin slides, or IDEA slides after them (annotate() in config.py)
                          - the solve set of each topic after its anchor slide: summary, then question / solution pages
                          - page labels: original slides keep their number; inserted pages are <slide>-S<k> (legend and
                            solve pages) or <slide>-I<k> (idea slides)
                          - bookmarks: the chapters (CHAPTERS or the top-level bookmarks), other original bookmarks
                            under their chapter, and a red "Solve: <topic>" entry for each solve set
  records.json          where each question's pages ended up (build_index.py)
  bookmark_pages.json   chapter title -> page in the output
  _build.json           chapters, tags and topic chapters used, for build_index.py
  _slide_map.json       the cached slide map (slide_map.py)

The config is described in references/content_format.md. Inserted slides copy the look of the slide they follow:
TPL = {page: template name} picks a template by hand; any other page gets one built from the slide map.
"""
import json
import os
import sys

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

import marks
import slide_map
import templates
from chapters import chapter_list
from common import chapter_of, load_config, pages_text, range_text, slide_map_path
from render import Note, Slide, Table, Text, flow
from tagging import slide_tags
from tags import ORDER as TAG_ORDER, TAGS

TAG_SIZE = 46            # corner triangle side, points


# ---------------------------------------------------------------------------------------------------- texts

def ai_only(u):
    return u['ai'] is True or not u['akp']


def footer(cfg, u):
    """Question: source title/date/marks only if stated, question number, file and page. Answer: file and pages."""
    p = cfg.PAPERS[u['paper']]
    stem = os.path.splitext(p['qfile'])[0]
    head = '' if u['paper'] in (p['qfile'], stem) else u['paper'] + (f" ({p['date']})" if p.get('date') else '') + ', '
    marks_txt = f" [{u['marks']:g} m]" if u['marks'] is not None else ''
    q = f"Q: {head}{u['q']}{marks_txt} – {p['qfile']} p.{u['qp']}"
    if ai_only(u):
        a = 'Ans: solved by AI*'
    else:
        a = f"Ans: {p.get('kfile') or p['qfile']} {pages_text(u['akp'])}" + \
            (' (+ AI-completed steps*)' if u['ai'] == 'part' else '')
    return f'{q}    |    {a}'


def footnote(u):
    if ai_only(u):
        return '* Solved by AI – not in the official answer key; method as taught in these slides.'
    if u['ai'] == 'part':
        return '* Lines marked * were completed by AI; everything else is the official answer key.'
    return None


# ---------------------------------------------------------------------------------------------------- the build

class Build:
    def __init__(self, cfg, out):
        self.cfg, self.out = cfg, out
        self.src = PdfReader(cfg.SLIDES)
        self.map = slide_map.load_or_build(cfg.SLIDES, slide_map_path(cfg, out))
        self.mark_table, _ = marks.apply(cfg.U)
        self.total = sum(u['m'] for u in cfg.U) or 1
        self.chapters = chapter_list(cfg)
        for tp in cfg.TOPICS.values():
            tp.setdefault('bm', chapter_of(tp['anchor'], self.chapters))
        self.tags = slide_tags(cfg, self.map, self.chapters)

    # ---- templates

    def size_of(self, page):
        box = self.src.pages[page - 1].mediabox
        return float(box.width), float(box.height)

    def template(self, page, name=None):
        """Template for slides inserted after `page`: the given name, TPL[page], or one built from the map."""
        name = name or self.cfg.TPL.get(page)
        if name:
            return templates.sized(name, self.size_of(page))
        return templates.from_map(self.map, page, self.cfg.SLIDES, self.out)

    # ---- inserted pages

    def legend(self, c):
        s = Slide(c, self.template(1), 'How to use this copy',
                  'Inserted page – original slides are unchanged; corner tags were added on top.')
        s.frame()
        y, x = s.y - 6, s.x0 + 20
        for t in TAG_ORDER:
            colour, label, meaning, size = TAGS[t]
            c.setFillColor(HexColor(colour))
            p = c.beginPath()
            p.moveTo(x, y)
            p.lineTo(x + 50, y)
            p.lineTo(x + 50, y - 50)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
            c.saveState()
            c.translate(x + 35, y - 15)
            c.rotate(-45)
            c.setFillColor(white)
            c.setFont('Sans-B', size)
            c.drawCentredString(0, 2, label)
            c.restoreState()
            Text(f'<b>{label}</b> – {meaning}', size=15).draw(s, x + 70, y - 6, s.x1 - x - 70)
            y -= 56
        w = s.x1 - x
        para = Text('Inserted slides copy the look of the slides around them. Each question is followed by its '
                    'solution; the source file, question number, page and answer page are in the small footer. '
                    'Questions are ordered newest source first. Answers marked * were solved by AI.', size=16)
        para.draw(s, x, y - 6, w)
        if self.cfg.ANNOTS:
            Text('Orange ▸ notes with an arrow, drawn on a slide, explain a step the slide leaves out. An IDEA slide '
                 '(purple corner tag) follows when a longer explanation is needed.', size=14
                 ).draw(s, x, y - 14 - para.height(s, w), w)
        c.showPage()

    def solve_sets(self, c):
        """Draw every solve set. Returns {anchor: [(topic, first page, count)]} and {unit key: (anchor, first, last)}
        with page numbers counted inside this canvas (page 0 is the legend)."""
        cfg, idx = self.cfg, 1
        groups, records = {}, {}
        for key, tp in cfg.TOPICS.items():
            us = sorted([u for u in cfg.U if u['topic'] == key],
                        key=lambda u: (cfg.ORDER.index(u['paper']), str(u['q'])))
            if not us:
                continue
            tpl = self.template(tp['anchor'])
            start, name = idx, tp['name']
            total = sum(u['m'] for u in us)
            papers = sorted({u['paper'] for u in us}, key=cfg.ORDER.index)
            est = any(u['est'] is not None for u in us)
            mk = ('≈' if est else '') + f'{total:g}'
            summary = [
                Text(f'Asked in <b>{len(papers)}/{len(cfg.ORDER)}</b> sources · <b>{mk}</b> marks '
                     f'({100 * total / self.total:.1f}% of all marks)'
                     + (' · ≈ = estimated from question size' if est else '')
                     + f' · newest: <b>{papers[0]}</b>', size=18),
                Table([['Source', 'Question', 'Marks', 'Answer']] +
                      [[u['paper'], u['q'], f"{u['marks']:g}" if u['marks'] is not None else f"≈{u['est']:g}",
                        'AI*' if ai_only(u) else ('Key + AI*' if u['ai'] == 'part' else 'Key')] for u in us], size=13)]
            idx += flow(c, tpl, f'Solve Set: {name}',
                        f"Inserted solve set – newest source first. Topic slides: {range_text(tp['range']) or tp['anchor']}.",
                        summary, footnote='* AI = solved by AI (not in the official key).'
                        if any(u['ai'] or not u['akp'] for u in us) else None)
            for u in us:
                first = idx
                q = list(u['Q']) + ([Note('Hint: ' + u['hint'])] if u.get('hint') else [])
                star = '*' if ai_only(u) else ''
                idx += flow(c, tpl, f'Solve: {name}', footer(cfg, u), q)
                idx += flow(c, tpl, f'Solution: {name}{star}', footer(cfg, u), u['A'], footnote(u))
                if u.get('A2'):
                    idx += flow(c, tpl, f'Solution: {name}{star} (contd.)', footer(cfg, u), u['A2'], footnote(u))
                records[f"{u['paper']}|{u['q']}"] = (tp['anchor'], first, idx - 1)
            groups.setdefault(tp['anchor'], []).append((key, start, idx - start))
        return groups, records

    def annotations(self, ov, ideas):
        """Notes on original slides (canvas `ov`, one page per annotated slide) and idea slides (canvas `ideas`).
        Returns {slide: overlay page}, {slide: (first idea page, count)}."""
        if not self.cfg.ANNOTS:
            return {}, {}
        import pdfplumber
        from annot import draw_overlay, place
        by_page = {}
        for a in self.cfg.ANNOTS:
            by_page.setdefault(a['page'], []).append(a)
        overlay, idea, n_ov, n_idea = {}, {}, 0, 0
        with pdfplumber.open(self.cfg.SLIDES) as doc:
            for page in sorted(by_page):
                ov.setPageSize(self.size_of(page))
                extra, drew, start = [], False, n_idea
                for a in by_page[page]:
                    if a['idea_only']:
                        pl, why = None, 'idea slide requested'
                    else:
                        pl, why = place(doc, page, a['target'], a['text'], extra)
                    if pl:
                        draw_overlay(ov, pl)
                        extra += pl['obstacles']
                        drew = True
                        print(f'slide {page}: note placed')
                        continue
                    print(f'slide {page}: note not placed ({why}) -> IDEA slide')
                    title = a['title'] or ' '.join(a['text'].split()[:6])
                    n_idea += flow(ideas, self.template(page, a['tpl']), f'Idea: {title}',
                                   f'Inserted idea slide – explains slide {page}',
                                   a['idea'] or [Text(a['text'], size=18)])
                if drew:
                    ov.showPage()
                    overlay[page] = n_ov
                    n_ov += 1
                if n_idea > start:
                    idea[page] = (start, n_idea - start)
        return overlay, idea

    # ---- corner tags

    def tag_overlay(self, path):
        """One overlay page per (tag, page size) of the deck. Returns {(tag, w, h): page index}."""
        sizes = sorted({tuple(round(v, 1) for v in self.size_of(p)) for p in range(1, len(self.src.pages) + 1)})
        c = canvas.Canvas(path)
        index = {}
        for w, h in sizes:
            for t in TAG_ORDER:
                colour, label, _, size = TAGS[t]
                c.setPageSize((w, h))
                c.setFillColor(HexColor(colour))
                p = c.beginPath()
                p.moveTo(w - TAG_SIZE, h)
                p.lineTo(w, h)
                p.lineTo(w, h - TAG_SIZE)
                p.close()
                c.drawPath(p, stroke=0, fill=1)
                c.saveState()
                c.translate(w - 15, h - 15)
                c.rotate(-45)
                c.setFillColor(white)
                c.setFont('Sans-B', size)
                c.drawCentredString(0, 2, label)
                c.restoreState()
                c.showPage()
                index[(t, w, h)] = len(index)
        c.save()
        return index

    # ---- put it together

    def run(self):
        cfg, out = self.cfg, self.out
        solve_path, ov_path, idea_path, tag_path = (os.path.join(out, f) for f in
                                                    ('_solve.pdf', '_annot.pdf', '_idea.pdf', '_tags.pdf'))
        c = canvas.Canvas(solve_path)
        self.legend(c)
        groups, records = self.solve_sets(c)
        c.save()
        ov, ideas = canvas.Canvas(ov_path), canvas.Canvas(idea_path)
        overlay, idea = self.annotations(ov, ideas)
        if overlay:
            ov.save()
        if idea:
            ideas.save()
        tag_index = self.tag_overlay(tag_path)

        solve = PdfReader(solve_path)
        ov_pages = PdfReader(ov_path).pages if overlay else []
        idea_pages = PdfReader(idea_path).pages if idea else []
        tag_pages = PdfReader(tag_path).pages
        w = PdfWriter()
        labels = []                                      # per output page: (kind 'o'|'S'|'I', slide)
        out_page = {}                                    # original slide -> output page index
        solve_at = {}                                    # solve canvas page -> output page index

        def tag(page, t):
            box = page.mediabox
            pw, ph = round(float(box.width), 1), round(float(box.height), 1)
            key = (t, pw, ph)
            if key not in tag_index:                      # a page of another size: use the nearest, moved to its corner
                key = min((k for k in tag_index if k[0] == t), key=lambda k: abs(k[1] - pw) + abs(k[2] - ph))
            page.merge_transformed_page(tag_pages[tag_index[key]], Transformation().translate(pw - key[1], ph - key[2]))

        def insert(src_page, kind, slide, t=None):
            pg = w.add_page(src_page)
            if t:
                tag(pg, t)
            labels.append((kind, slide))
            return len(w.pages) - 1

        for i, page in enumerate(self.src.pages, 1):
            out_page[i] = insert(page, 'o', i, self.tags[i])
            if i in overlay:
                w.pages[out_page[i]].merge_page(ov_pages[overlay[i]])
            if i == 1:
                solve_at[0] = insert(solve.pages[0], 'S', 1)
            if i in idea:
                first, count = idea[i]
                for k in range(first, first + count):
                    insert(idea_pages[k], 'I', i, 'I')
            for _, start, count in groups.get(i, []):
                for k in range(start, start + count):
                    solve_at[k] = insert(solve.pages[k], 'S', i, 'V')

        names = page_labels(w, labels)
        self.bookmarks(w, out_page, groups, solve_at)
        w.page_mode = '/UseOutlines'
        out_pdf = os.path.join(out, cfg.OUT_NAME)
        with open(out_pdf, 'wb') as fh:
            w.write(fh)

        self.save_json('records.json', {
            k: dict(abs_from=solve_at[f] + 1, abs_to=solve_at[l] + 1, label_from=names[solve_at[f]],
                    label_to=names[solve_at[l]]) for k, (_, f, l) in records.items()})
        self.save_json('bookmark_pages.json', {t: out_page[p] + 1 for t, p in self.chapters})
        self.save_json('_build.json', dict(
            chapters=self.chapters, n=len(self.src.pages), tags={str(p): t for p, t in self.tags.items()},
            topic_chapter={k: tp['bm'] for k, tp in cfg.TOPICS.items()},
            solve_sets={key: dict(label=names[solve_at[start]], page=solve_at[start] + 1)
                        for sets in groups.values() for key, start, _ in sets}))
        counts = {t: list(self.tags.values()).count(t) for t in 'KSX'}
        print(f"tags: {counts['K']} KEY, {counts['S']} SKIM, {counts['X']} SKIP | solve pages {len(solve.pages) - 1}"
              f" | idea slides {len(idea_pages)} | total {len(w.pages)} -> {out_pdf}")

    def bookmarks(self, w, out_page, groups, solve_at):
        """Chapters at the top level; the deck's other bookmarks, the legend and the solve sets under their chapter."""
        top = {title: w.add_outline_item(title=title, page_number=out_page[p]) for title, p in self.chapters}
        parent = lambda p: top.get(chapter_of(p, self.chapters))
        chapter_set = set(self.chapters)
        for title, p in all_bookmarks(self.src):
            if (title, p) not in chapter_set and p in out_page:
                w.add_outline_item(title=title, page_number=out_page[p], parent=parent(p))
        w.add_outline_item(title='How to use this copy (legend)', page_number=out_page[1] + 1, parent=parent(1), color=(0.1, 0.4, 0.1))
        for anchor, sets in sorted(groups.items()):
            for key, start, _ in sets:
                tp = self.cfg.TOPICS[key]
                w.add_outline_item(title=f"Solve: {tp['name']}", page_number=solve_at[start], parent=top.get(tp['bm']) or parent(anchor),
                                   color=(0.7, 0, 0))

    def save_json(self, name, data):
        with open(os.path.join(self.out, name), 'w', encoding='utf-8') as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)


def page_labels(w, labels):
    """Set the page labels from [(kind, slide)] and return each output page's label text."""
    names, count = [], {}
    for kind, slide in labels:
        if kind == 'o':
            count = {'S': 0, 'I': 0}
            names.append(str(slide))
        else:
            count[kind] += 1
            names.append(f'{slide}-{kind}{count[kind]}')
    i = 0
    while i < len(labels):
        j = i
        kind, slide = labels[i]
        if kind == 'o':
            while j + 1 < len(labels) and labels[j + 1][0] == 'o' and labels[j + 1][1] == labels[j][1] + 1:
                j += 1
            w.set_page_label(i, j, style='/D', start=slide)
        else:
            while j + 1 < len(labels) and labels[j + 1] == labels[i]:
                j += 1
            w.set_page_label(i, j, style='/D', prefix=f'{slide}-{kind}', start=int(names[i].rsplit(kind, 1)[1]))
        i = j + 1
    return names


def all_bookmarks(reader):
    """[(title, page)] of every bookmark at any depth, in order (broken destinations left out)."""
    out = []

    def walk(items):
        for b in items:
            if isinstance(b, list):
                walk(b)
                continue
            try:
                out.append((b.title, reader.get_destination_page_number(b) + 1))
            except Exception:
                pass
    walk(reader.outline)
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    os.makedirs(sys.argv[2], exist_ok=True)
    Build(load_config(sys.argv[1]), sys.argv[2]).run()


if __name__ == '__main__':
    main()
