---
name: exam-prep-slides
description: Turn lecture slides + past exam papers and answer keys into a study kit: topic weightage, a question index sheet, and slides with practice Qs and KEY/SKIM/SKIP tags.
---

# Exam prep from slides + past papers

Use when the person gives lecture slides (PDF with bookmarks) and past question papers with answer keys and wants
to know what to study, in what order, and wants practice inside the slides. The output has three parts:
1. **Weightage**: by bookmark and by topic heading, as plain shares and as recency-weighted shares.
2. **Index sheet**: one tab per bookmark, a row per question with its paper/page, its answer-key page, the answer
   type, the practice pages in the new PDF, and whether a video is needed.
3. **Study copy of the slides**: original pages unchanged except a small corner tag, typed practice slides after each
   topic, a legend after slide 1, the original bookmarks on the same slides, and red child bookmarks per practice set.

Scripts are in `scripts/` (Python: reportlab, pypdf, pdfplumber, openpyxl, Pillow; tesseract for image-only slides).
The content format is in `references/content_format.md`; read it before writing the config.

## Rules the person set (keep them)
- **Never alter an original slide.** The only overlay is the corner tag. Every original bookmark must still open
  its original slide. Inserted pages keep the slide size; their page labels are `<slide>-P<k>`.
- **Practice slides look like their neighbours.** Use the title font, size, colour, alignment and bullet style of
  the anchor slide, plus its logo or footer bands if it has them. Body text uses the same font family.
- **Type everything.** Never paste scans. Redraw tables, diagrams and frame traces with the element classes.
- **Do not change official answers.** Transcribe them as written, even when they have small slips. Add a concise ▸ side
  note (`N(...)`) for a missing step or a slip. A note must never replace or rewrite the key's answer.
- **Mark AI work with a small * and a footnote, not in large text.** A question the key does not answer is solved by
  AI with the method the slides teach (`ai=True`). Lines added to a partial key use `AI()` / `<super>*</super>` (`ai='part'`).
- **Put sources only in the small footer:** paper id and date, question number, marks, question-paper page, answer-key page.
- **Order newest paper first** inside each topic, and weight newer papers more in the priority ranking
  (e.g. last year ×3, the year before ×2, older ×1).
- **Match each paper to its key by file name**, not by the paper's own heading, which can be wrong.

## Workflow (use a task list; this is long work)
1. **Inventory the slides.** Run `python3 scripts/inspect_slides.py SLIDES.pdf work --ocr-empty`. Read `work/titles.txt`
   fully and the bookmark list. Image-only slides get OCR'd titles; view contact sheets of them if titles are unclear.
2. **Measure the templates.** Run `inspect_slides.py SLIDES.pdf work --style <candidate anchor pages>` and view thumbnails
   of those pages. Map each anchor to a built-in template, or call `register_template` (see the reference), cropping
   logos or footer bands from a 300-dpi render.
3. **Read every paper and every key completely.**
   - Typed PDFs: `pdftotext -layout`.
   - Scanned or handwritten keys: render at about 75–130 dpi and view each page. Rotate pages that are sideways.
   - OCR (tesseract) helps on typed scans.
   - Note page boundaries: which question is on which page of the paper, and which key page answers it.
4. **Recompute every numerical before trusting it.** Use `scripts/solve_lib.py` for page replacement, disk seek order and
   distances, the buddy system and the RAID-DP recovery chain. Hand-check Banker, paging, Hamming and IOPS questions
   in Python. A disagreement with the key becomes a side note; the key's text stays.
5. **Define topics.** Each topic has a heading name, its bookmark, the slide range that teaches it and an anchor page
   (the last slide of that range; practice pages go right after it). Topics not in the slides anchor at the end of
   their closest bookmark and get a video link.
6. **Tag every original slide** in `RANGES`:
   - **K (KEY):** taught topic that past papers ask.
   - **S (SKIM):** background, or 1–2 mark theory.
   - **X (SKIP):** never asked, admin, title or recap slides, and repeated sections.
   Cover every page.
7. **Write `config.py`** with PAPERS, ORDER, TOPICS, TPL, RANGES, VIDEOS (YouTube *search* URLs; do not invent video
   IDs; channels like Gate Smashers or Neso Academy are fine as search words), THIN, and one `add(...)` per question
   or sub-question group. Group 1-mark items of the same topic and paper together. Use tables and diagrams wherever
   the key used them.
8. **Build:** run `python3 scripts/assemble.py config.py OUT` then `python3 scripts/build_index.py config.py OUT`.
9. **Check by looking.**
   - Render the practice pages at about 45 dpi into contact sheets and view all of them. Look for overlaps,
     clipped text, missing glyphs (□) and wrong templates.
   - Render a few tagged originals.
   - Verify with pypdf that every original page's text is unchanged and every top-level bookmark lands on its
     original page (compare page labels).
   - Check that the marks per paper add up to each paper's total.
10. **Deliver.**
    - Send the PDF with SendUserFile.
    - Put the index into a **Sheets** artifact when that type is listed: create it from the type, upload the .xlsx as
      an asset, then `importFile` it (follow the type's guide). Otherwise send the .xlsx.
    - When updating a Sheet you made earlier, add a temporary sheet, delete the old tabs, import, then delete the
      temporary sheet.
11. **Final reply.** Give the weightage table by bookmark, the top topics, and anything the person must check (keys that
    look wrong, unreadable marks). Skip the process recap.

## Pitfalls seen before
- Liberation fonts lack ⊕ ⇒ ∴; `render.fix()` swaps them to DejaVu automatically. Add any new symbol to `SPECIAL`.
- A diagram's declared height must contain everything it draws, or the next element overlaps it.
- Keys often count only the faults after the frames fill, and some label sub-parts wrongly. Say so in a note.
- If the RAID-DP equations in a key cannot recover both failed disks, complete the recovery with the standard diagonal
  pattern (diagonal k starts at column k of row 1 and moves one column right per row) and mark it *.
- Keep the footer to one short line. It is cut to fit the width.
