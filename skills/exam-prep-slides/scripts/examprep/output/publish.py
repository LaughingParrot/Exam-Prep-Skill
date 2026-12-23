"""PUBLISH: one whole build. draw, merge, verify, then move every product into the output folder together."""

import os
import shutil
import tempfile
import time

from pypdf import PdfReader

from examprep.core.errors import UserError
from examprep.core.files import Staging, file_hash, save_json, shown_path
from examprep.core.report import status
from examprep.output import index
from examprep.output.checks import verify
from examprep.output.kit import Drawing
from examprep.output.merge import merge


def _input_files(plan):
    """{role: path} of every file a build reads; a readings file that does not exist is listed too."""
    files = {'config': plan.path, 'slides': plan.slides}
    for s in plan.sources.values():
        files[f'source {s.id}'] = plan.file(s.file)
        if s.key:
            files[f'answers {s.id}'] = plan.file(s.key)
    typed = os.path.join(plan.work, 'typed')
    readings = [os.path.join(plan.work, 'slide_reads.json')]
    if os.path.isdir(typed):
        readings += [os.path.join(typed, f) for f in sorted(os.listdir(typed)) if f.endswith('_reads.json')]
    for path in readings:
        files[shown_path(path, plan.work)] = path
    return files


def _inputs(plan):
    """{role: dict(path, sha256_16)} of every file the build read: config.py, the slides, sources, answers and readings.
    Paths are relative to config.py's folder (a file elsewhere by its name only), so build.json says nothing about the
    computer it was made on."""
    files = _input_files(plan)
    return {k: dict(path=plan.shown(v), sha256_16=file_hash(v)) for k, v in files.items() if os.path.exists(v)}


def rehearse(plan, smap):
    """Draw every inserted page into a throwaway folder: what --check runs, so content that cannot be drawn (an equation
    outside the LaTeX subset, broken markup) is reported before a build."""
    with tempfile.TemporaryDirectory(prefix='exam-prep-check-') as tmp:
        Drawing(plan, smap, PdfReader(plan.slides), tmp).draw()


def _check_targets(plan, out_dir):
    """The products must not replace an input (OUT_DIR next to the inputs with an input's name)."""
    inputs = {
        os.path.normcase(os.path.abspath(path)): role
        for role, path in _input_files(plan).items()
        if os.path.exists(path)
    }
    for name in (plan.output_pdf, plan.output_index, 'build.json'):
        target = os.path.normcase(os.path.abspath(os.path.join(out_dir, name)))
        if target in inputs:
            raise UserError(
                f'{os.path.join(out_dir, name)} is an input ({inputs[target]}): publishing would overwrite it; choose '
                'another OUT_DIR or output name'
            )


def _layout(plan, drawn, out_page, solve_at, names):
    """Where everything is in the study copy, for the index workbook (index.IndexWorkbook explains the fields)."""
    return dict(
        question={
            qid: dict(
                first=solve_at[a] + 1,
                last=solve_at[b] + 1,
                label_first=names[solve_at[a]],
                label_last=names[solve_at[b]],
            )
            for qid, (a, b) in drawn.spans.items()
        },
        chapter_page={title: out_page[p] + 1 for title, p in plan.chapters},
        solve_set={
            g.topic: dict(label=names[solve_at[g.start]], page=solve_at[g.start] + 1)
            for inserts in drawn.groups.values()
            for g in inserts
            if g.topic
        },
    )


def _publish(plan, out_dir, pdf, layout, counts, rep):
    """Write the products into a staging folder and move them into out_dir together, build.json last. Returns the sheet
    names."""
    with Staging(out_dir, manifest='build.json') as st:
        shutil.copyfile(pdf, st.path(plan.output_pdf))
        sheets = index.write(plan, layout, st.path(plan.output_index))
        products = {n: file_hash(st.path(n)) for n in (plan.output_pdf, plan.output_index)}
        save_json(
            st.path('build.json'),
            dict(
                built=time.strftime('%Y-%m-%d %H:%M:%S'),
                inputs=_inputs(plan),
                products=products,
                counts=counts,
                report=rep.as_dict(),
            ),
        )
    return sheets


def build(plan, smap, out_dir):
    """Draw, merge, verify and publish the study kit of a resolved plan into out_dir (created if needed), and print the
    outcome. Raises a UserError, with out_dir unchanged, when a product would replace an input or the study copy fails
    verification."""
    _check_targets(plan, out_dir)
    with tempfile.TemporaryDirectory(prefix='exam-prep-') as tmp:
        d = Drawing(plan, smap, PdfReader(plan.slides), tmp)
        drawn = d.draw()
        w, out_page, solve_at, names = merge(plan, d, drawn)
        pdf = os.path.join(tmp, 'out.pdf')
        with open(pdf, 'wb') as fh:
            w.write(fh)
        n_solve = len(PdfReader(d.paths['solve']).pages) - 1  # the legend is not a solve page
        n_idea = sum(n for _, n in drawn.idea.values())
        rep = verify(plan, smap, d.src, pdf, out_page, smap.n + 1 + n_solve + n_idea, d.log)
        rep.show()
        if rep.of('error'):
            raise UserError(
                'the study copy failed verification (errors above); nothing was published and OUT_DIR is unchanged'
            )
        counts = dict(
            slides=smap.n,
            solve_pages=n_solve,
            idea_slides=n_idea,
            total_pages=len(w.pages),
            notes_placed=sum(1 for e in d.log if e[2] == 'note'),
            **plan.tag_counts(),
        )
        sheets = _publish(plan, out_dir, pdf, _layout(plan, drawn, out_page, solve_at, names), counts, rep)
    print(
        f"tags: {counts['KEY']} KEY, {counts['SKIM']} SKIM, {counts['SKIP']} SKIP | solve pages {n_solve} | idea "
        f"slides {n_idea} | {counts['total_pages']} pages"
    )
    print(
        f'published -> {os.path.join(out_dir, plan.output_pdf)}, {os.path.join(out_dir, plan.output_index)} {sheets}, '
        'build.json'
    )
    status([f'{f.code}: {f.message}' for f in rep.of('warn')], 'the study copy and the index are built and verified')
