# Contributing

Thanks for helping students study smarter!

## Good first contributions
- **Templates**: a new `register_template(...)` preset for a common slide style.
- **Diagram elements** for other subjects: add a class to `skills/exam-prep-slides/scripts/render.py`
  (subclass `El`, implement `height()` and `draw()`), export it from `helpers.py`, and document it in
  `references/content_format.md`.
- **Solvers**: deterministic checkers in `solve_lib.py` so numerical answers are recomputed, not trusted.
- **Docs and examples**: a new folder under `examples/` with a synthetic deck and `config.py`.

## Rules the skill must keep
- Original slides are never altered except for the corner tag; every bookmark must still open its original page.
- Official answers are transcribed as written; corrections go in `N(...)` side notes.
- AI-written answers are always marked with `*`.

## Before opening a PR
```bash
cd examples/stats-demo
python3 make_demo_slides.py demo_slides.pdf
python3 ../../skills/exam-prep-slides/scripts/assemble.py config.py out
python3 ../../skills/exam-prep-slides/scripts/build_index.py config.py out
```
Look at the pages you changed, and keep `SKILL.md`'s description under 200 characters (claude.ai's limit).

Never commit copyrighted lecture slides or exam papers; use synthetic examples.
