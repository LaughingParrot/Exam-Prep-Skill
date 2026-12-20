---
name: exam-prep-slides
description: Turn a course's lecture slides plus past question papers and answer keys into an exam study kit - topic weightage, a per-chapter question index sheet, and a copy of the slides with typed questions and solutions inserted after each topic and KEY/SKIM/SKIP/SOLVE/IDEA tags on every slide.
---

# Exam prep from slides + question papers

Use when the person gives lecture slides (a PDF, ideally with chapter bookmarks) and past practice papers, question papers with answer keys (as much as available, might not be complete) and wants:
   - to know what to study, in what order
   - wants solved questions inside the slides.
The output has three parts:
1. **Weightage**: by chapter and by topic heading, as plain shares and as recency-weighted shares.
2. **Index sheet**: one tab per chapter, a row per question with its paper/page, its answer-key page, the answer type, the solve pages in the new PDF.
3. **Study copy of the slides**: the original pages keep their content, with a small corner tag and, only where a slide is too thin to follow, short annotations (arrows or callouts). The copy adds:
   - an idea slide after any slide whose missing logic is too big for an annotation or has no free space;
   - a solution page right after any slide that poses a question the slides do not answer;
   - typed solve slides after each relevant topic;
   - a legend after slide 1.
   The chapters are the top-level bookmarks; every original bookmark still opens the same slide, and each solve set gets a red child bookmark. Question and solution pages are tagged SOLVE, and idea slides IDEA.

Scripts are in `scripts/` (Python: reportlab, pypdf, pdfplumber, openpyxl, Pillow; tesseract for image-only slides).
The content format is in `references/content_format.md`; read it before writing the config.

## Rules to abide (keep them)
- **Never alter an original slide's own content.** Nothing is removed, moved or rewritten. The only things drawn on top are the corner tag and, where a slide needs them, the clarifying annotations below. Every original bookmark must still open its original slide. Inserted pages keep the slide size; their page labels are `<slide>-S<k>` (legend, question and solution pages) and `<slide>-I<k>` (idea slides), each counted separately.
- **Tags are fixed.** Use only the five tags in `scripts/tags.py`, with these colours, everywhere (corner triangles, legend, docs): KEY green `#2E7D32`, SKIM amber `#F2A900`, SKIP grey `#9E9E9E` (original slides), SOLVE blue `#1565C0` (question and solution pages), IDEA purple `#9575CD` (idea slides). Never invent, rename or recolour a tag in a config.
- **Clarify thin slides with annotations, only where needed.** When a slide's content is not enough to understand what is happening (a missing step, unstated logic, an unexplained jump in a diagram or trace):
  - **Gap test first.** Annotate only if a student who reads this slide alone could not follow a step, a reason or a result that an exam question depends on. Free space is never a reason to annotate. If a slide is clear, or the gap does not affect any asked question, add nothing.
  - Each note must fill that one gap: say what is missing (the step, the why, or what the marked part means). Do not repeat, summarise or rephrase what the slide already says, and do not add trivia or definitions the slide already gives.
  - Write each one with `annotate(page, target, text, idea=[...])` in `config.py`. It draws a concise ▸ note in the `N(...)` look, with an outline round `target` and an arrow to it. `target` is a box `(x0, top, x1, bottom)` in points from the slide's top-left, or a string to find on the slide. `text` is one to three short lines.
  - `scripts/annot.py` places the note, so do not position it by hand. It renders the slide, finds free space and picks the roomiest spot near the target with a clear straight arrow. Candidates are a side area or a band above or below, sized to the text.
  - If a placement would cover anything (slide text, a figure, the corner tag, an earlier note), `annot.py` first retries: it moves the note to another free position and reshapes it, from a wide short box down to a narrow tall one, and re-routes the arrow. It accepts the first combination that covers nothing.
  - Only if every position and shape fails, or the text runs past four lines, does `assemble.py` print "note not placed" and insert an idea slide right after that slide instead (label `<slide>-I<k>`, purple IDEA corner tag). Its content is `idea=[...]`: explain step by step, with a small worked example or diagram. Pass `idea_only=True` to skip the note.
  - Use few annotations. A slide gets at most one or two, and a typical deck only a handful.
  - Style notes like `Note` (pale orange box, ▸ marker, italic text) with an orange outline and arrow, and list this in the legend.
- **Inserted slides look like their neighbours.** Solve and idea slides copy the whole style of the anchor slide (the original slide they follow), not only its title:
  - **Every element type the anchor has** (title, headings, subheadings, body text, lists, bullets, tables, captions, footers): match the font family, size, weight, colour, alignment and spacing.
  - **The page itself:** match the background (colour, gradient or image) and any logo or footer bands.
  - **An element the anchor lacks:** if the inserted slide needs an element type the anchor does not have (for example a table), copy its style from the nearest slide that does.
  - `assemble.py` builds this template from the slide map for every anchor (`scripts/templates.py`). Check it with `inspect_slides.py --style` and the rendered pages; use `TPL` / `register_template` only where the automatic look is wrong.
- **Type and redraw everything; never paste scans.** Work from the question paper and answer key, but rebuild their content on the slide:
  - **Text** is typed. Retype handwritten or scanned text as typed characters. Never paste handwriting or an image of text.
  - **Tables, diagrams, flowcharts and frame traces** are redrawn with the element classes, in the same style as the same kind of element on the nearest slides (line weight, colours, fonts, shapes).
- **Keep each question's structure exactly as in its source.** Only the look changes (typed and redrawn); the content and layout do not:
  - the same wording, sub-part labels and order, numbering, options and given data;
  - tables with the same rows, columns, headers and merged cells, and blank cells left blank on the question slide (the solution slide shows the same table filled in);
  - diagrams and flowcharts with the same boxes, labels, arrows and arrangement.
- **Do not change official answers.** Transcribe them as written, even when they have small slips. Add a concise ▸ side note (`N(...)`) for a missing step or a slip. A note must never replace or rewrite the key's answer.
- **Mark AI work with a small * and a footnote, not in large text.** A question the key does not answer is solved by
  AI with the method the slides teach (`ai=True`). Lines added to a partial key use `AI()` / `<super>*</super>` (`ai='part'`).
- **Put sources only in the small footer:** the question's file name, question number and page, and the answer's file name and page. The answer can be in a different file (a separate key, a solutions booklet) and on a different page, so always name both. Add the title, date or marks only if the file states them. Take them from the file name or the file's own heading, whichever is meaningful, and never guess a missing part. This holds for any source: past papers, practice papers, tutorial sheets or loose practice questions.
- **Questions with no stated marks get a size, not a made-up mark.** Set `size='small'|'mid'|'big'` from the size and depth of the solution, judged against the marked questions in the other sources (if none state marks, use your own judgement). `scripts/marks.py` turns each size into marks from the stated marks (small about 2-3, mid about 5, big about 10-15 in a typical paper), and the index sheet shows stated, estimated and combined marks side by side. Never overwrite stated marks.
- **Order and weight by recency.** Inside each topic, list past exam papers first, newest first, and weight newer ones more in the priority ranking (e.g. last year ×3, the year before ×2, older ×1). Then list the other material (practice sheets, tutorial sheets, loose questions) the same way, newest first, with the same kind of weights.
  - A practice sheet made specially for this course (not copied from a book) counts as recent, so give it the weight of the newest paper.
  - Material from a book or another course counts as old: give it the lowest weight (×1).
  - If a sheet has no date, judge from its content and file name whether it is custom-made, and say what you assumed in the final reply.
- **Match each paper to its key by file name when the names clearly pair up.** If the names do not say, check the paper's own heading, then other evidence (course code, date, part or section, question numbers and marks, the key's first page quoting the question). A heading can be wrong, so accept a match only when at least two things agree, and say in the final reply which matches you were unsure of.

## Workflow (use a task list; this is long work)
1. **Read every slide once: the slide map.** Run `python3 scripts/inspect_slides.py SLIDES.pdf work --ocr-empty`.
   It writes `work/_slide_map.json` (each slide's text lines with positions, title, kind, style, tables, key terms;
   cached, and reused by every later step) and `work/titles.txt` (page: kind | title). Read `titles.txt` fully and the
   bookmark list; view contact sheets of slides whose titles are unclear. Use this one reading for all of:
   - matching inserted slides to their neighbours (templates, step 3);
   - understanding how the slides teach each method, so each solution follows the same steps, terms and notation;
   - the chapter check (step 2);
   - choosing annotation targets (the map holds each line's box) and where solve sets go (steps 5 and 6);
   - linking every question to the slides that teach it, which decides the KEY / SKIM / SKIP tags (step 6).
2. **Chapters (top-level bookmarks only, no hierarchy).** Show the person the top-level bookmarks and ask whether they
   are the right chapters.
   - **Yes:** run `inspect_slides.py SLIDES.pdf work --check`; it only confirms each bookmark opens an existing page,
     in order. Fix just what it reports.
   - **No:** ask whether a handout or course plan lists the chapters. If one is given, take the chapter titles and first
     slides from it.
   - **No handout:** run `inspect_slides.py SLIDES.pdf work --chapters`. It keeps the existing bookmarks unless the
     slides clearly disagree, moves a bookmark only to a nearby slide that carries its title and starts a chapter,
     adds chapters only at strong signals (a "Module / Chapter / Unit n" title, a divider slide, a running header that
     changes), and keeps bookmarks finer than chapters as sub-bookmarks. Show the person only the rows that are not
     `keep`, once, with their reasons.
   Save the agreed list in `config.py` as `CHAPTERS = [(title, first_page), ...]` whenever it differs from the
   top-level bookmarks. The original bookmarks stay in the output, under their chapter.
3. **Check the templates.** Inserted slides copy their anchor slide automatically. Run
   `inspect_slides.py SLIDES.pdf work --style <anchor pages>` and compare with thumbnails of those slides (title font,
   size, colour, bullets, background, bands and logos, table style). Override only what is wrong, with `TPL` /
   `register_template` (see the reference).
4. **Read every paper and every key completely.**
   - Typed PDFs: `pdftotext -layout`.
   - Scanned or handwritten keys: render at about 75–130 dpi and view each page. Rotate pages that are sideways.
   - OCR (tesseract) helps on typed scans.
   - Note page boundaries: which question is on which page of the paper, and which key page answers it.
5. **Recompute every numerical before trusting it.** Use `scripts/solve_lib.py` for page replacement, disk seek order and
   distances, the buddy system and the RAID-DP recovery chain. Hand-check Banker, paging, Hamming and IOPS questions
   in Python. A disagreement with the key becomes a side note; the key's text stays.
6. **Topics, links and tags.**
   - Each topic has a heading name, the slide range that teaches it (`slides=(first, last)`) and an anchor page (by
     default the last slide of that range; solve pages go right after it). Topics not in the slides anchor at the end
     of their closest chapter. The chapter comes from the anchor.
   - For each question, run `inspect_slides.py SLIDES.pdf work --suggest "<question text>"` for a shortlist of slides
     that teach it, check them, and pass the ones it really needs as `taught=[...]` (pages outside the topic's range).
   - Tags are then set automatically (`scripts/tagging.py`): KEY where a question worth more than 2 marks, or an
     annotation, needs the slide; SKIM for slides only small questions need, untaught content in an asked chapter,
     dividers and summaries; SKIP for admin and agenda slides and chapters no question touches. Use `RANGES` only to
     correct a tag (for example a repeated section the map cannot see).
   - Apply the gap test to each slide a question depends on: flag it only if a missing step or reason would stop a
     student answering that question. Most slides get nothing. For each flagged slide, decide: annotation (free space,
     short fix) or idea slide (no space, or a longer explanation).
7. **Write `config.py`** with PAPERS, ORDER, TOPICS, CHAPTERS (if changed), TPL (only overrides), and one `add(...)`
   per question or sub-question group. Group 1-mark items of the same topic and paper together. Use tables and
   diagrams wherever the question or key used them. Add the `annotate(...)` calls flagged in step 6.
8. **Build:** run `python3 scripts/assemble.py config.py OUT` then `python3 scripts/build_index.py config.py OUT`.
   `assemble.py` prints how many slides got each tag; read the `Slide guide` sheet to check them.
9. **Check by looking.**
   - Render the solve pages at about 45 dpi into contact sheets and view all of them. Look for overlaps,
     clipped text, missing glyphs (□) and wrong templates.
   - Render every annotated original and check that no note covers slide content and each arrow points at the right spot.
   - Verify with pypdf that every original page's text is unchanged (annotation text aside) and every bookmark lands on
     its original page (compare page labels).
   - Check that the marks per paper add up to each paper's total.
10. **Deliver.**
    - Send the PDF with SendUserFile.
    - Put the index into a **Sheets** artifact when that type is listed: create it from the type, upload the .xlsx as
      an asset, then `importFile` it (follow the type's guide). Otherwise send the .xlsx.
    - When updating a Sheet you made earlier, add a temporary sheet, delete the old tabs, import, then delete the
      temporary sheet.
11. **Final reply.** Give the weightage table by chapter, the top topics, and anything the person must check (keys that
    look wrong, unreadable marks, unsure paper-key matches, assumed dates). Skip the process recap.

## Pitfalls seen before
- Liberation fonts lack ⊕ ⇒ ∴; `fonts.fix()` swaps them to DejaVu automatically. Add any new symbol to `SPECIAL` in `scripts/fonts.py`.
- A diagram's declared height must contain everything it draws, or the next element overlaps it.
- Keys often count only the faults after the frames fill, and some label sub-parts wrongly. Say so in a note.
- If the RAID-DP equations in a key cannot recover both failed disks, complete the recovery with the standard diagonal
  pattern (diagonal k starts at column k of row 1 and moves one column right per row) and mark it *.
- Keep the footer to one short line. It is cut to fit the width.
