---
name: exam-prep-slides
description: Turn a course's lecture slides plus any documents that hold questions (past exams, practice sheets, tutorial sheets, assignments, book pages) and their answers into an exam study kit - topic weightage, a question index workbook, and a copy of the slides with every question typed and solved after the slides that teach it, and KEY/SKIM/SKIP/SOLVE/IDEA tags. Works for any subject.
---

# Exam prep from slides and question sources

## What it makes
Use this skill when someone gives lecture slides (a PDF) and documents with questions, and wants to know what to study and to practise inside the slides. Any subject works.

1. **Study copy of the slides (PDF).** It has the following parts:
   - **Original slides.** Each is unchanged. Only a corner tag is added and, where a slide skips a step, a short note.
   - **Solve set.** After the slides that teach a topic, every question on that topic is typed with its solution.
   - **Exercise solutions.** A slide that sets an exercise is followed by its solution.
   - **IDEA slides.** One follows any slide whose missing step is too long for a note.
   - **Legend.** It comes after slide 1.
   - **Bookmarks.** Chapters are at the top level, and every original bookmark sits under its chapter.
2. **Question index (xlsx).** It has these sheets:
   - weightage per chapter and per topic;
   - one sheet per chapter, listing each question;
   - a ledger of every place a question was asked;
   - the sources;
   - the marks scale;
   - a slide guide.
3. **Final reply.** It gives the weightage, the topics to study first, and everything the person must check.

## Terms
| Term | Meaning |
|---|---|
| **slide** | A page of the lecture slides PDF. Its number is its page number. |
| **source** | A document that holds questions: a past exam, a practice sheet, a tutorial sheet, an assignment, book pages, or anything else. |
| **answer file** | The file that holds a source's answers. It is a separate key, or the source itself. |
| **place** | One occurrence of a question: a source, the question's label as printed (`Q3`, `4(b)`), its page and its marks. The parts of one question in one source are one place. |
| **question** | One task with its given data. A question asked in several places is **one** question with several places. |
| **topic** | A heading that groups questions. It has the slides that teach it and an **anchor** slide. Its solve set goes right after the anchor. |
| **chapter** | A top-level group of slides: an agreed top-level bookmark, or an entry of `CHAPTERS`. |
| **reading** | What the model writes down from a page that has no text layer. |
| **typed version** | The text of a source or answer file. `scan.py docs` writes it from the text layer and the readings. |

Scripts are in `scripts/`. The libraries are reportlab, pypdf, pdfplumber, openpyxl, Pillow and matplotlib. Nothing else is installed: no OCR program and no fonts. The model reads pages that are pictures.
- `references/config.md`: how to write config.py.
- `references/content.md`: how to write questions and answers for any subject (elements, equations, templates).
- `references/readings.md`: the formats of the readings files, and the verification codes.
- `references/architecture.md`: the scripts, for maintaining and extending the skill.

Three scripts are run: `scan.py`, `build.py` and `feedback.py`. config.py imports `plan`. The package `scripts/examprep/` holds the modules they use. Do not edit the scripts during a run. For the exact arguments of an element or a config function, read its docstring (`planning/config_api.py`, `drawing/elements.py`, `drawing/tables.py`, `drawing/diagram.py`).

When a library is missing, install it with `pip install -r requirements.txt` (a file beside this one), or say that the platform cannot run the skill.

## Rules
**Privacy**
- **R0. Nothing personal goes into a product.** Leave out student names, IDs, signatures and scores that stand on scanned papers. Send no file or text of the person's to any service, unless they ask for it.

**Originals**
- **R1. Never alter an original slide's content.** Nothing on it is removed, moved or rewritten.
  - The only things drawn on top are the corner tag and the notes of R10.
  - Every original bookmark still opens its slide.
  - `build.py` verifies this, and refuses to publish a copy that breaks it.
- **R2. Tags are fixed.** KEY, SKIM, SKIP, SOLVE and IDEA, with their colours and meanings, are defined once in `scripts/examprep/planning/records.py`. Never add, rename or recolour a tag. Change a slide's tag only with `retag()`, and only when the computed tag is wrong.

**Sources**
- **R3. Identify every document from its content. The file name is only a hint.** File names are often right, but they can be meaningless (`scan_0042.pdf`) or wrong. Decide what each document is from its heading, course code, date, numbering and printed marks. `scan.py docs` prints these as IDENTIFY hints.
  - **Kind:** exam, practice, tutorial, assignment, book or other.
  - **Title and date:** only as printed. Never invent a missing title or date.
  - **Name:** what the slides show for it. It is the file name when that is meaningful (`2024 Final Part A`); give a short `name=` (at most 32 characters, unique) when the file name is meaningless or shared by several sources (`Tutorial 3`, `2024 Final`).
  - **Made for this course or not:** a book or another course's material is not.
  - **Answer file:** which file holds its answers.
  - Accept a pairing of a source with an answer file only when at least two independent signals agree, for example the title, the date, the question numbers and marks, or an answer that quotes its question. Record every doubt in `unsure=`; the final reply lists them.
- **R4. Write each question once, with every place it was asked.**
  - Two places are the same question when they set the same task on the same data. A changed number, item or condition makes a different question, which goes on the same topic.
  - Places are different sources. The sub-parts of one question in one source are one place with one label (`Q3(a–c)`, `1(e–h)`), or separate questions when they set separate tasks. A sub-part asked alone keeps its label (`Q2(b)`, `4(ii)`).
  - Exercises the slides set ("Practice problems", "Try this", "Prove that …") are questions too. Their source is the deck itself (kind `'slides'`), and each is solved right after its slide.
  - The question slides show the wording of the newest place. The small footer lists every place, newest source first, and where the answer is.
  - Every place counts toward the weightage.
- **R5. Weight and order by recency.**
  - Order: exams first, then everything else; within each group, newest date first (year, month, day). In one year, a source without a month comes after the others.
  - Weights, by default:
    - Material made for this course: ×3 for its newest year, ×2 for one year before that, ×1 for anything older. The gap in years counts, not the rank: a 2017 paper beside 2026 papers is ×1.
    - Undated material: ×1. `build.py --check` names it: ask the person when it is from.
    - Exercises set on the slides: ×1.
    - Material not made for this course (a book, another course): ×1.
  - Set `weight=` only for a reason the dates do not show, and say why in the final reply.

**Content**
- **R6. Type and redraw everything; never paste a scan.** Retype text, including handwriting. Redraw tables, diagrams, timelines, trees and step-by-step working with the elements, in the style of the same kind of element on nearby slides.
  - A figure is part of the question or answer: a question that shows a graph, circuit or automaton shows it redrawn. `scan.py docs` warns `figure` on a page with a picture that its typed text does not describe, and `build.py` warns `figure` when no question on a page with a `[FIGURE: …]` draws anything.
- **R7. Keep each question's structure exactly as in its source.** That means the same wording, labels, sub-part order, options, given data and numbers. Tables keep the same rows, columns, headers, merged cells and blank cells; the solution shows the same table filled in. Diagrams keep the same boxes, labels and arrows.
- **R8. Write every formula in LaTeX between `$...$`.** This covers questions, answers, notes, table cells, diagram labels, idea slides and annotations.
  - No plain-text stand-ins (`x^2`, `a/b`, `sqrt`, `>=`).
  - Money is `\$`.
  - Words and quantities with units stay plain text (`4 kg`, `Rs 500`).
  - The supported subset is in `references/content.md`.
- **R9. Never change an official answer.** Transcribe it as written, slips included. A missing step or a slip gets a short ▸ note (`N(...)`) next to it; the note never rewrites the answer.
  - A question that no answer file answers is solved by AI with the method the slides teach (`by='ai'`).
  - Lines added to an incomplete answer are written with `AI(...)` (`by='key+ai'`).
  - AI work is marked with a small * and a footnote, never in large text.
  - An AI answer takes the form and depth of the course's own keys. Answer in the form the question asks for: a state diagram for "give a DFA" or "draw", a table only where the keys use one, a proof for "prove". Explain the one idea a student would miss, and say nothing a key would not: no restating the question, no summaries.
- **R10. Annotate a slide only when a step that an asked question needs is missing (the gap test).** Annotate only if a student who reads this slide alone could not follow a step, reason or result that a question depends on. Free space is never a reason.
  - A note fills that one gap in one to three lines. It does not repeat the slide.
  - Write it with `annotate(...)`; `build.py` places it without covering anything.
  - If no spot fits, an IDEA slide with `idea=[...]` follows the slide instead.
  - A slide gets at most one or two notes, and a deck only a handful.
  - A procedure that several questions share but the slides spread over many slides or never state passes the gap test too: explain it on an IDEA slide after the slide where it is needed. A summary of what the slides already say never does.
- **R11. Inserted slides look like their neighbours.** Every inserted slide copies the look of its anchor slide: background, bands, logos, title, body, bullets and table style. Anything the anchor lacks is copied from the nearest slide that has it. This is automatic. Override it with `look()` only when the measured look is wrong.
- **R12. Recompute every computed answer.** For each number, table of steps or derived value, write a Python check in `checks.py` beside config.py, computed from the question's own data, and compare it with the answer. Build the tables on the slides from the same code, so what is shown is what was checked. A disagreement with the key becomes a note; the key's text stays (R9).
- **R13. Questions without stated marks get a size, never invented marks.**
  - Judge `size='small'|'mid'|'big'` from the size and depth of the solution, against the marked questions of the other sources.
  - The plan turns each size into marks from the stated marks.
  - Stated marks are never changed.

## Workflow
Keep a task list; this is long work. Every command ends with `STATUS: CLEAN` or with a list of what is left; repeat the step until it is clean. Paths in commands are examples.

1. **Read the slides.** Run `python3 scripts/scan.py slides SLIDES.pdf work`.
   - Slides with a text layer are read exactly from the PDF.
   - Slides that are pictures appear as `[NO TEXT]` in `work/titles.txt`. View their contact sheets `work/sheets/slides_read_*.png` and write `work/slide_reads.json` (`references/readings.md`).
   - View every review sheet `work/sheets/slides_review_*.png`. Fix each warning, or accept it with `"checked": true`.
   - Read `work/titles.txt` fully.
   - *Done when:* CLEAN.
2. **Agree the chapters.** Show the person the top-level bookmarks and ask whether they are the chapters.
   - **Yes:** run `... --check`.
   - **No, and a handout or course plan lists the chapters:** take them from it.
   - **No handout:** run `... --chapters` and show only the rows that are not `keep`, once, with their reasons.
   - Save the agreed list as `CHAPTERS` if it differs from the bookmarks. There is no hierarchy.
   - *Done when:* the person agreed.
3. **Read every source and answer file.** Run `python3 scripts/scan.py docs work FILE.pdf ...` with all of them in one run.
   - Type pages without a text layer into `work/typed/<id>_reads.json`. Use `--dpi 100` to `130` for handwriting, and rotate sideways pages first.
   - View the review sheets. Fix each warning, or accept it: `"checked": true` for a page, or `"accept": {"code": "reason"}` for a whole-document finding such as an excerpt that starts at question 7.
   - *Done when:* CLEAN.
4. **Identify the documents (R3).** Read each typed version `work/typed/<id>.txt`. Decide its kind, title, date, whether it was made for the course, its answer file and any doubt. Then write the `source(...)` lines.
5. **List the questions.**
   - Go through every source and list every question.
   - Merge repeats (R4).
   - Give each question a topic. A topic needs a name, the slides that teach it (`slides=(first, last)`) and an anchor. A topic the slides do not teach gets `anchor=` = the last slide of its closest chapter.
   - For each question, run `scan.py slides SLIDES.pdf work --suggest "<question text>"`, check the shortlist, and pass the slides outside the topic's range that the question really needs as `taught=[...]`.
   - List the exercises the slides set: search `work/titles.txt` and the slide text for "exercise", "practice", "try", "homework", "prove that", "show that", "construct", "convert" and the like, and read the hits. Each one the slides do not solve on a later slide becomes a question on a `'slides'` source: `At('deck', 'slide 32', 32)` with `q=None` (the slide itself is the question).
   - *Done when:* every question of every source, and every unsolved slide exercise, has its `question(...)`.
6. **Solve.**
   - Transcribe each official answer (R9).
   - Solve the unanswered questions with the slides' method.
   - Run `checks.py` (R12).
   - Apply the gap test (R10) to every slide that a question needs.
7. **Check the looks.** Run `scan.py slides SLIDES.pdf work --style <anchor slides>` and compare the result with the slides themselves. For a slide the model read, the font is a guess and the title size is an estimate. Override only what is wrong, with `look()` (`references/content.md`).
8. **Write config.py** (`references/config.md`), then run `python3 scripts/build.py config.py --check`. It validates everything at once, rehearses the drawing of every inserted page, and cites config.py lines. *Done when:* CLEAN.
9. **Build.** Run `python3 scripts/build.py config.py OUT`.
   - It draws, merges and verifies: page count, original text, labels, bookmarks, glyphs and shaping, stated totals, and whether typed versions are current.
   - It publishes the PDF, the index and `build.json` only when nothing failed.
   - *Done when:* CLEAN. A remaining warning is either fixed or reported in the final reply.
10. **Look at the result.**
    - Render the inserted pages at about 45 dpi into contact sheets and view all of them. Look for overlaps, clipped text, empty boxes (□), wrong looks, and equations that are cut off or left as plain text.
    - Render every annotated slide, and check that no note covers content and that each arrow points at the right spot.
11. **Deliver.**
    - Send the PDF the way this platform hands over files (SendUserFile in Claude).
    - Put the index into a **Sheets** artifact when that type is listed: create it from the type, upload the .xlsx as an asset, then `importFile` it, following the type's guide.
    - Otherwise send the .xlsx.
    - When updating a Sheet you made earlier: add a temporary sheet, delete the old tabs, import, then delete the temporary sheet.
12. **Final reply.** Do not recap the process. Give:
    - the chapter weightage table and the top topics;
    - every doubt: unsure identifications and pairings, assumed dates or weights, answers that look wrong, unreadable marks, and remaining warnings.
13. **Ask for feedback, once.** End the final reply with one short question: what fell short or could be better in the kit, and whether to prepare a GitHub issue from it. Do not ask again, and do not hold back the kit for it.
    - When the person names something, first offer to fix it in this kit.
    - Then, if they want an issue, run `python3 scripts/feedback.py bug|improvement --title ... --what ... --expected ... --steps ... --where ... --private ... --build OUT/build.json`. Describe the general problem, not the course: no names, no text of their papers, an invented example instead. Give `--private` every name, course title and institute you know from this work.
    - Show them the whole report and its link. The person opens the link, reads the form and submits it. Never submit it yourself, and never put their files in it.

## Pitfalls
- Leave out `at=` in a `Diagram` of an automaton or graph: it is laid out by itself. With `at=` on every node, the nodes must lie inside the area and clear of one another; `--check` names the node that overlaps or sticks out: move it, put its text on two lines with `\n`, or raise `h`.
- An answer key can count from a different starting point than the question asks, or mislabel sub-parts. Keep the key's text, and say so in a note.
- An answer whose working stops early: complete it with `AI(...)` lines (`by='key+ai'`).
- A paper that offers a choice ("answer any four") states a total smaller than the sum of its marks. Then `total=` and the marks-total warning disagree: give the reason in the final reply.
- If the build warns `glyphs` (no font on the machine can draw a character), write the character in LaTeX or use another one.
- If the build warns `shrunk`, something is taller than a slide and cannot be cut (a big diagram, a row of merged cells): divide it into smaller elements.
- If the build warns `shaping`, Arabic, Hebrew, Indic or Thai text is drawn as separate letters, left to right. Write those words in transliteration, or tell the person which slides show them.
- A deck whose bullets are drawn with a symbol font (Wingdings, Symbol, ZapfDingbats) extracts each bullet as an unreadable character, often as a line of its own. Unreadable characters at the start of a line count as bullets, not as garbled text, and a lone bullet is joined to the text beside it.
- Greek letters and math signs typed in the Symbol font are decoded to Unicode. Wingdings arrows (such as `◊` for ⇒) are not: read such a line in the slide image before you quote it.
- A `$` in question or answer text starts math. Write `\$` for the character, also inside `Code` lines (for example a PDA's bottom-of-stack marker).
- The docs scan counts `Q` plus a number at the start of a line as a question number only with a capital Q, so a state name such as `q0` is not one. A state written `Q0` still is: drop such entries when you write config.py.
- Labels that sit side by side on one row (diagram boxes, table-like layouts) are extracted as one text line. To point a note at one of them, give `annotate` a box `(x0, top, x1, bottom)`, not a text.
- A section slide with a photograph behind its text passes the photograph on to the solve pages that follow it. Register the deck's ordinary look and assign it with `look()` (`references/content.md`).
