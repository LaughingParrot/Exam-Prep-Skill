<div align="center">

# Exam Prep Slides: a Claude skill

**Lecture slides + documents with questions + their answers → an exam study kit.**

Topic weightage, a question index workbook, and a copy of your slides with every question typed and solved right after the slides that teach it. Any subject.

[![Claude Skill](https://img.shields.io/badge/Claude-Skill-D97757?logo=anthropic&logoColor=white)](https://support.claude.com/en/articles/12512180-using-skills-in-claude) [![Works with Claude Code](https://img.shields.io/badge/Claude%20Code-compatible-black)](https://docs.claude.com/en/docs/claude-code/overview) [![License: CC BY 4.0](https://img.shields.io/badge/License-CC_BY_4.0-lightgrey.svg)](LICENSE) [![GitHub stars](https://img.shields.io/github/stars/LaughingParrot/Exam-Prep-Skill?style=social)](https://github.com/LaughingParrot/Exam-Prep-Skill/stargazers)

[**Download exam-prep-slides.zip**](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip) · [What you get](#what-you-get) · [Examples](examples) · [Install](#install) · [Usage](#usage) · [Best results](#best-results) · [How it works](#how-it-works) · [Rules](#the-rules-it-follows)

</div>

---

## What you give it

| Input | Examples |
|---|---|
| **Lecture slides** | One PDF: a PowerPoint export, a scanned handout, any page size or theme |
| **Sources:** any documents that hold questions | Past exams and quizzes, practice sheets, tutorial sheets, assignments, pages of a textbook |
| **Answer files**, where they exist | A separate answer key, or answers inside the source itself (worked examples, a sheet with solutions) |

File names don't matter. A file called `scan_0042.pdf` is identified from what it says: its heading, course code, date, question numbering and printed marks. Scans, photos and handwriting are read by Claude directly, without OCR.

## What you get

### 1. A study copy of the slides (PDF)
- **Your original slides, unchanged.** Each gets a corner tag and nothing else, except a short note on the rare slide that skips a step.
- **Solve sets.** After the slides that teach a topic come:
  - a head: in how many exam papers and other sources the topic was asked, its marks and their share, the latest source, and a table of its questions (where each was asked, how many times, marks, official or AI answer);
  - every question on that topic, typed out with its diagrams and tables, labelled as printed ("Tutorial 1, Q1(a–d)");
  - each question's solution, in the form the official keys use: a state diagram where the key draws one.
- **Exercise solutions.** A slide that sets an exercise ("Practice problems") is followed by its solution.
- **IDEA slides.** One follows a slide whose missing step is too long for a note.
- **A legend** after slide 1 that explains the tags.
- **Bookmarks:**
  - chapters at the top level;
  - every original bookmark under its chapter;
  - a red **Solve: \<topic\>** entry for each solve set.
- **Page labels:**
  - original slides keep their numbers;
  - inserted pages are numbered after the slide they follow: `12-S1`, `12-S2` for solve pages after slide 12, and `12-I1` for an idea slide.

**Tags**

| Tag | On | Meaning |
|---|---|---|
| 🟩 **KEY** | original slides | An exam topic: solved questions follow this group of slides. |
| 🟨 **SKIM** | original slides | Little use: background, or needed only by small (1–2 mark) questions. |
| ⬜ **SKIP** | original slides | No use for the exam: never asked, admin, a title-only slide, or a repeat of an earlier section. |
| 🟦 **SOLVE** | inserted pages | An inserted question or solution page. |
| 🟪 **IDEA** | inserted pages | An inserted idea slide that explains a step the slide before it leaves out. |

**Every question carries a footer** with:
- every place it was asked, newest source first: the source's short name, label, marks, and the file and page when the name is not the file's;
- where its official answer is, or that AI solved it.

```
Asked in: endsem23, Q2 [6 m] p.1 · endsem22, Q4 [6 m] p.1 · Chapter 4 Exercises, Q4.7 – book.pdf p.1
Answer: book p.2
```

### 2. A question index (Excel)

| Sheet | Contents |
|---|---|
| **Chapters** | For each chapter: places asked, marks, share of all marks, recent-weighted share, priority (*1 – Must do* to *4 – Low*), first PDF page, and its KEY / SKIM / SKIP counts |
| **Topics** | The same for each topic, highest recent-weighted share first, with where its solve set starts |
| **One sheet per chapter** | One row per question: topic, slides to read, every place it was asked, marks, answer source, and solve pages |
| **Places** | The ledger: one row per place a question was asked, with its stated, estimated and used marks and its source's weight |
| **Sources** | Each document: what it is, its weight and why, its answer file, the marks found against the total it states, and any doubt about it |
| **Marks scale** | The marks a small, mid or big question stands for when a source states none |
| **Slide guide** | Runs of KEY / SKIM / SKIP slides |

### 3. A final reply
- the chapter weightage table and the topics to study first;
- **every doubt:**
  - identifications and answer-key pairings it was unsure of;
  - assumed dates or weights;
  - answers that look wrong;
  - marks it could not read;
  - any warning that remains.

## Examples

[`examples/`](examples) has eight complete runs on well-known topics: calculus, Newton's laws, supply and demand, photosynthesis, the First World War, sorting algorithms, the French Revolution (in French) and the Pythagorean theorem (in Chinese). Each has its inputs, the model's `config.py` and checks, and the finished study PDF and index. Its README has a feature-by-feature table and a preview of every page.

![A question asked in three places, written once](examples/previews/mathematics-calculus-p16.png)

## Install

### Claude (claude.ai, desktop and mobile apps)
1. Download **[exam-prep-slides.zip](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip)**.
2. Turn on **Code execution and file creation** in Settings → Capabilities.
3. Upload the zip in **Customize → Skills** and switch it on ([Anthropic's guide](https://support.claude.com/en/articles/12512180-using-skills-in-claude)).

### Claude Code
```bash
git clone https://github.com/LaughingParrot/Exam-Prep-Skill.git
mkdir -p ~/.claude/skills
cp -r Exam-Prep-Skill/skills/exam-prep-slides ~/.claude/skills/
pip install -r Exam-Prep-Skill/requirements.txt
```

**Requirements:**
- Python 3.11 or later;
- reportlab, pypdf, pdfplumber, openpyxl, Pillow and matplotlib. The claude.ai sandbox already has them.

**Nothing else is installed:** no OCR program and no fonts.
- Text uses the fonts built into every PDF reader.
- Symbols and equations use the fonts inside matplotlib.
- Other scripts use a font already on the machine.

## Usage

Attach the files and ask:

> Here are my lecture slides, the last four years of exam papers with their answer keys, two tutorial sheets and the chapter 7 exercises from the textbook. Use the exam-prep skill: tell me what to study and put the practice questions into the slides.

Claude will ask you one thing: **whether the top-level bookmarks are the chapters.**
- If they aren't, give it the chapter list from a handout or course plan.
- If there's no handout, it proposes chapters from the slides for you to approve.

Include every recent source you have: recency decides the weights.

## Best results

### Prepare your files
- **Send PDFs.** Export PowerPoint, Word and image files to PDF first. Password-locked or damaged PDFs are refused with a message saying why.
- **Put the whole course in one slide PDF,** in teaching order. Every slide number, topic range and page label refers to that one file.
- **Export the slides from the original file** rather than scanning printouts. Slides with a text layer are read exactly. Picture-only slides have to be read by Claude, and are then checked against review sheets.
- **Keep the deck's bookmarks, with one top-level bookmark per chapter or unit.**
  - Claude shows you the top-level bookmarks and asks whether they are the chapters. If they mark exactly your chapters or units, you just confirm and the build starts from them.
  - Bookmarks that are missing, or that mark single slides or sub-topics, mean the chapters have to be worked out first. Claude proposes them from the slide titles, or takes them from a handout, and asks you to approve them.
- **Name your files clearly,** for example `2023_endsem.pdf`, `2023_endsem_key.pdf`, `tutorial_4.pdf` or `textbook_ch7_exercises.pdf`.
  - Claude still identifies every document from its content (heading, date, course code, numbering). A clear name is a second signal that agrees with the content.
  - That makes identification and answer-key pairing quick and certain, with fewer doubts to report.
  - Names like `scan_0042.pdf` work too, but each document takes more checking, and any doubt is listed for you to confirm.
- **Scan pages upright and readable.** For handwriting, a clear, well-lit scan at normal size is enough. Claude reads it at a higher resolution when needed.

### Choose your sources
- **Give every recent paper you have.** The newest year counts ×3, the year before it ×2, and anything older ×1. Missing recent papers skew the weightage most.
- **Include the answer keys.** A question with an official answer is transcribed. One without is solved by Claude, marked with \*.
- **Make the date findable.** A document's own printed date decides its weight. If a paper shows no date, say which year it is from. Otherwise it counts only ×1 and comes after the dated ones, and Claude asks about it.
- **Say what isn't from this course.** Books and other courses' material count ×1. If a sheet comes from a different course or instructor, say so.
- **Send whole documents, not single pages,** where possible. Question numbering that starts at Q7, or marks that don't reach the stated total, are flagged as a possibly missing page.

### Tell Claude what it can't see
- **Exam scope:** chapters or topics that are not examinable this term. Their slides can be tagged SKIP.
- **Papers that offer a choice** ("answer any four"). Their marks add up to more than the stated total, which is expected.
- **The official chapter list,** if your course has a handout or plan that differs from the bookmarks.
- **Answer keys you already know are wrong.** The key's text is kept as written, and Claude adds a ▸ note with the correction.

### Review what you get
- **Read the doubts list in the final reply first.** It names every unsure identification, answer-key pairing, assumed date or weight, suspicious answer and unreadable mark.
- **Spot-check a few solve sets** against the original papers, especially answers marked \* (solved by AI).
- **Ask for corrections and rebuild.** You can change a topic, a question's slides, a tag or a wrong answer. The plan is a single `config.py`, and the readings are cached, so a rebuild does not re-read your files. A failed rebuild never damages the previous output.

## How it works

```
 SLIDES.pdf ──► scan.py slides ──► slide map (text, titles, boxes, fonts, colours, tables)
                                   + slide readings for picture-only slides ──────────────┐
 sources, keys ──► scan.py docs ──► typed versions + readings for scanned pages ─────────┤
                                                                                        ▼
                    Claude: identify documents · merge repeats · map topics · solve · recompute
                                                                                        │
                                                                                   config.py
                                                                                        ▼
               build.py --check ──► build.py OUT: draw → merge → verify → publish
                                                           │
                                OUT/Study slides.pdf · OUT/Question index.xlsx · OUT/build.json
```

Every step ends in `STATUS: CLEAN` or in a list of what is left, and Claude repeats a step until it is clean.

1. **Read the slides.** `scan.py slides`:
   - reads slides that have a text layer exactly from the PDF;
   - lists slides that are only pictures, which Claude reads from contact sheets;
   - verifies every reading against review sheets.
2. **Agree the chapters** with you.
3. **Read every source and answer file.** `scan.py docs` writes a typed version of each one. Claude types the scanned pages, and each document gets an identification profile: its heading, years, dates, course codes, question count and stated total.
4. **Identify the documents** from their content: kind, title, date, whether it was made for this course, and its answer file.
5. **List the questions.** Every question is listed once, repeats are merged, and each is given a topic. `--suggest` shortlists the slides that teach it.
6. **Solve.**
   - Official answers are transcribed.
   - Unanswered questions are solved with the slides' method.
   - Every computed value is checked in `checks.py`.
   - Notes are added only where a step is missing.
7. **Check the looks.** `--style` prints the look each inserted slide will copy.
8. **Write `config.py`** and run `build.py --check`. It validates the whole plan, reports every problem with its config line, and rehearses the drawing of every inserted page.
9. **Build.** `build.py` verifies, then publishes:
   - **Errors:** page count, every original slide's text and label, and every bookmark. Any error stops the build.
   - **Warnings:** missing glyphs, text shaping, stated totals, and typed versions that are out of date.
   - It publishes only when there are no errors.
10. **Look at the result.** Claude renders the inserted pages and the annotated slides, and checks them by eye.
11. **Deliver** the PDF and the index, and give the [final reply](#3-a-final-reply).

## The rules it follows

These come from [`SKILL.md`](skills/exam-prep-slides/SKILL.md).

**Your slides**
- **Originals are never altered.** Nothing is removed, moved or rewritten. Only the corner tag and the occasional note are drawn on top. `build.py` refuses to publish a copy that breaks this.
- **Tags are fixed:** KEY, SKIM, SKIP, SOLVE and IDEA, with their colours and meanings.

**Sources**
- **A document is identified from its content; the file name is only a hint.** An answer key is paired with its paper only when at least two independent signals agree. Every doubt is reported.
- **Each question is written once, with every place it was asked.**
  - The slides show the wording of the newest place.
  - Every place counts toward the weightage.
  - A changed number or condition makes it a different question.
- **Recent material counts more:**

  | Source | Weight |
  |---|---|
  | Made for this course, newest year | ×3 |
  | Made for this course, the year before | ×2 |
  | Made for this course, older | ×1 |
  | Undated, or an exercise on the slides | ×1 |
  | Not made for this course (a book, another course) | ×1 |

  Within one year, the month and day decide which source is newer.

- **Missing marks are never invented.** A question with no stated marks is judged *small*, *mid* or *big*. Its marks then come from the marks the other sources state.

**Content**
- **Everything is retyped and redrawn, never pasted as a scan.** Tables, diagrams, timelines and step-by-step working are redrawn in the deck's style.
- **Each question keeps its source's structure:** the same wording, labels, sub-parts, options, data, table layout and diagram.
- **Every formula is LaTeX** (`$...$`), typeset without a TeX install. In the PDF you can search for and copy its LaTeX.
- **Official answers are never changed.** A slip in the key gets a small ▸ note beside it. Lines Claude adds and questions Claude solves are marked with a small **\*** and a footnote.
- **A note goes on a slide only when it fails the gap test:** a student reading that slide alone could not follow a step that a question needs. Free space is never a reason. A note that doesn't fit becomes an IDEA slide.
- **Inserted slides look like their neighbours:** background, bands, logos, title, body, bullets and table style.
- **Every computed answer is recomputed in Python**, from the question's own data.

## Works for any subject

The scripts contain no subject knowledge. Inserted slides are built from these elements:
- paragraphs and bullets;
- sub-headings and ▸ notes;
- tables, with merged, blank and shaded cells;
- diagrams (boxes and arrows);
- code;
- two columns;
- LaTeX equations.

| Kind of question | How it is shown |
|---|---|
| Numerical (maths, physics, finance, statistics) | One line per step in LaTeX, tables of working, the result last |
| Long answer and essay (history, law, literature) | A sub-heading for each part of the argument, a bullet for each point, a marking scheme as a table |
| Multiple choice | The stem, and one bullet per option as printed |
| Processes, cycles, structures, timelines | A diagram with the source's boxes, labels and arrows |
| Code, algorithms, accounts | Monospaced listings, traces, and journal or ledger lines |

It was tested on decks in maths, physics, chemistry, biology, economics, accounting, law, literature, languages, music, statistics and computing:
- 4:3, 16:9 and portrait pages;
- light and dark themes;
- serif and sans-serif decks;
- decks with nested bookmarks and with none;
- slides that are only pictures;
- a deck of 330 slides.

## Safety and auditability

- **All or nothing.** The outputs are written to a staging folder and moved into place together, and only after verification passes. A failed run leaves the previous outputs exactly as they were. A file open in a viewer stops the build before anything changes.
- **Inputs are never overwritten.** An output name or folder that would replace an input is refused.
- **Clear errors.** Missing, empty, password-locked, damaged or non-PDF files are named as such. So are page numbers past the end of a file, unsafe output names, LaTeX outside the supported subset, broken markup, bad table or diagram arguments and malformed readings, mostly with their config.py line. None of them ends in a traceback.
- **A record of every build.** `build.json` holds the hash of every input and output, the page counts and the verification report, with paths relative to your `config.py`, so sharing it does not reveal your folders. Identical inputs produce byte-identical outputs.

## Limits

- **Arabic, Hebrew, Indic and Thai text** on inserted slides is drawn as separate letters, left to right. The build warns `shaping`, and transliteration avoids it. Original slides are unaffected.
- **A character that no font on the machine has** shows as an empty box. The build warns `glyphs` and names the character.
- **The equation renderer** is matplotlib's LaTeX subset. It has no `align` or other environments, and no `\boxed`, `\cancel` or `\underbrace`. Write one equation per line instead.
- **A table with many long cells** is set a little smaller, then its long cells wrap; a very wide table can still end up in small print.
- **The inserted pages' own labels** ("Solve Set", "Solution", the legend, the footers) are in English. Questions and answers keep the language of their sources.

## Repository layout

```
skills/exam-prep-slides/          the skill: this folder is what gets zipped and installed
├── SKILL.md                      what it makes, terms, rules R1–R13, the 12-step workflow, pitfalls
├── references/
│   ├── config.md                 how to write config.py: sources, topics, questions, notes, looks
│   ├── content.md                elements, LaTeX, looks, and writing questions for any subject
│   ├── readings.md               reading formats for picture pages, and every verification code
│   └── architecture.md           modules, data flow, safety guarantees, how to extend
└── scripts/
    ├── base.py                   errors, reports, atomic writes, staging, hashing, PDF checks
    ├── reading.py                words of any script, word gaps, figures, blank pages
    ├── typeset.py                fonts with fallback, LaTeX equations
    ├── looks.py                  slide looks, measured from the deck or registered by hand
    ├── elements.py               text, notes, tables, code, columns
    ├── diagram.py                boxes and arrows, laid out by themselves or by hand
    ├── dates.py                  dates as documents print them
    ├── pages.py                  rotated, cropped and offset pages; the text of every page
    ├── slide.py                  one inserted slide, and the flow of elements over slides
    ├── notes.py                  places a note without covering anything
    ├── slidemap.py               the slide map: one careful read of every slide
    ├── chapters.py               checks the bookmarks, proposes chapters
    ├── typeddoc.py               typed versions of question and answer documents
    ├── verify.py                 the checks of every reading, contact and review sheets
    ├── scan.py                   CLI: reads and verifies slides and documents
    ├── plan.py                   the config API, validation, weights, marks, chapters, tags
    ├── index.py                  the question index workbook
    └── build.py                  CLI: draw, merge, verify, publish
tests/                            the test suite; it makes its own small course
package.sh                        builds dist/exam-prep-slides.zip
examples/                         eight complete runs: inputs, config.py, checks.py, readings, outputs, previews
├── make_inputs.py                generates the example slides and question documents
└── build_all.py                  rebuilds every example and its previews; stops at the first step that is not clean
.github/workflows/release.yml     attaches the zip to every release
```

## FAQ

**Does it change my slides?**
No. `build.py` checks that every original slide keeps its text, its page label and its bookmark, and refuses to publish otherwise.

**What if the same question is in three papers?**
It is written once. Its footer lists all three places, newest first, and all three count toward the weightage.

**What if a paper says "answer any four"?**
Its marks then add up to more than its stated total. The build warns about it, and the final reply explains why.

**What if the answer key is wrong?**
The key's answer is kept as written, with a ▸ note pointing out the slip. Claude's recomputation in `checks.py` is what finds it.

**Is this an official Anthropic project?**
No, it is a community skill.

## Contributing

Issues and pull requests are welcome, especially new elements and bug reports with a sample deck that isn't copyrighted. Read [`references/architecture.md`](skills/exam-prep-slides/references/architecture.md) first: it covers the module boundaries, the safety guarantees, and how to add an element, a check, a source kind or an index sheet.

Before sending a change to the scripts:
1. Run `python -m unittest discover tests` (about a minute). It covers bad inputs, several languages, documentation and privacy.
2. Run `python examples/build_all.py`. Every example must still end `STATUS: CLEAN`; then look at the changed previews.

To make the zip yourself, run `./package.sh`; it writes `dist/exam-prep-slides.zip`. Publishing a release attaches it automatically.

## License

Copyright (c) 2026 Rushil Dharwal. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([full text](LICENSE)). Use, change and build on it, with attribution. Your slides and papers stay yours: nothing is uploaded anywhere except to Claude.

<sub>Keywords: Claude skill, Claude Agent Skills, Claude Code skill, exam preparation, previous year questions, PYQ, past papers, answer key, lecture slides, study guide, topic weightage, practice questions, tutorial sheets, textbook exercises, university exams.</sub>
