"""MERGE: the original slides, their overlays and the inserted pages as one PDF, with page labels and bookmarks."""

from pypdf import PdfReader, PdfWriter, Transformation

from examprep.core.labels import chapter_of, one_line
from examprep.reading import pages


def merge(plan, d, drawn):
    """The study copy as a PdfWriter, from the original slides (d.src) and what d drew. Returns (writer, {slide: output
    index}, {solve page: output index}, [label of each output page])."""
    overlay, idea, tags_at, groups = drawn.overlay, drawn.idea, drawn.tags_at, drawn.groups
    solve = PdfReader(d.paths['solve'])
    ov_pages = PdfReader(d.paths['notes']).pages if overlay else []
    idea_pages = PdfReader(d.paths['ideas']).pages if idea else []
    tag_pages = PdfReader(d.paths['tags']).pages
    w, kinds, out_page, solve_at = PdfWriter(), [], {}, {}

    def add(page, kind, slide, tag):
        pg = w.add_page(page)
        pw, ph = (round(v, 1) for v in pages.size(pg))
        key = (
            (tag, pw, ph)
            if (tag, pw, ph) in tags_at
            else min((k for k in tags_at if k[0] == tag), key=lambda k: abs(k[1] - pw) + abs(k[2] - ph))
        )
        pg.merge_transformed_page(
            tag_pages[tags_at[key]], Transformation().translate(pw - key[1], ph - key[2]).transform(pages.onto(pg))
        )
        kinds.append((kind, slide))
        return len(w.pages) - 1

    for i, page in enumerate(d.src.pages, 1):
        out_page[i] = add(page, 'o', i, plan.tags[i])
        if i in overlay:
            w.pages[out_page[i]].merge_transformed_page(ov_pages[overlay[i]], pages.onto(page))
        if i == 1:
            solve_at[0] = len(w.pages)
            w.add_page(solve.pages[0])  # the legend: no corner tag
            kinds.append(('S', 1))
        if i in idea:
            first, count = idea[i]
            for k in range(first, first + count):
                add(idea_pages[k], 'I', i, 'IDEA')
        for g in groups.get(i, []):
            for k in range(g.start, g.start + g.count):
                solve_at[k] = add(solve.pages[k], 'S', i, 'SOLVE')
    names = _labels(w, kinds)
    _bookmarks(plan, d.src, w, out_page, groups, solve_at)
    w.page_mode = '/UseOutlines'
    return w, out_page, solve_at, names


def _labels(w, kinds):
    """Set the page labels from [(kind 'o' | 'S' | 'I', slide)] and return each page's label."""
    names, count = [], {}
    for kind, slide in kinds:
        if kind == 'o':
            count = {'S': 0, 'I': 0}
            names.append(str(slide))
        else:
            count[kind] += 1
            names.append(f'{slide}-{kind}{count[kind]}')
    i = 0
    while i < len(kinds):
        j, (kind, slide) = i, kinds[i]
        if kind == 'o':
            while j + 1 < len(kinds) and kinds[j + 1][0] == 'o' and kinds[j + 1][1] == kinds[j][1] + 1:
                j += 1
            w.set_page_label(i, j, style='/D', start=slide)
        else:
            while j + 1 < len(kinds) and kinds[j + 1] == kinds[i]:
                j += 1
            w.set_page_label(i, j, style='/D', prefix=f'{slide}-{kind}', start=int(names[i].rsplit(kind, 1)[1]))
        i = j + 1
    return names


def all_bookmarks(reader):
    """[(title, page)] of every bookmark at any depth, in order; broken destinations are left out."""
    out = []

    def walk(items):
        for b in items:
            if isinstance(b, list):
                walk(b)
            else:
                try:
                    out.append((one_line(b.title), reader.get_destination_page_number(b) + 1))
                except Exception:
                    pass

    walk(reader.outline)
    return out


def _bookmarks(plan, src, w, out_page, groups, solve_at):
    """Write the bookmarks: chapters, every original bookmark under its chapter, the legend, and one red entry per solve
    set."""
    top = {title: w.add_outline_item(title=title, page_number=out_page[p]) for title, p in plan.chapters}

    def parent(p):
        return top.get(chapter_of(p, plan.chapters))

    chapters = set(plan.chapters)
    for title, p in all_bookmarks(src):
        if (title, p) not in chapters and p in out_page:
            w.add_outline_item(title=title, page_number=out_page[p], parent=parent(p))
    w.add_outline_item(
        title='How to use this copy (legend)', page_number=out_page[1] + 1, parent=parent(1), color=(0.1, 0.4, 0.1)
    )
    for slide, inserts in sorted(groups.items()):
        for g in inserts:
            if g.bookmark:
                w.add_outline_item(
                    title=g.bookmark,
                    page_number=solve_at[g.start],
                    parent=top.get(g.chapter) or parent(slide),
                    color=(0.7, 0, 0),
                )
