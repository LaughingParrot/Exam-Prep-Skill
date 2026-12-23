<div align="center">

# Exam Prep Slides

**An AI skill that turns lecture slides, past papers and answer keys into one exam study kit.**

[![CI](https://github.com/LaughingParrot/Exam-Prep-Skill/actions/workflows/ci.yml/badge.svg)](https://github.com/LaughingParrot/Exam-Prep-Skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LaughingParrot/Exam-Prep-Skill)](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](#requirements)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-D97757)](skills/exam-prep-slides/SKILL.md)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC_BY_4.0-lightgrey.svg)](LICENSE)

[**Download the skill (zip)**](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip) · [Examples](examples) · [Install](#install) · [Use](#use) · [How it works](#how-it-works) · [Limits](#limits) · [Contribute](CONTRIBUTING.md)

![A tagged slide, the summary of what was asked, a typed question and its solution](examples/previews/tour.png)

</div>

## The problem

The material for an exam is scattered. The slides teach, but don't say what gets asked. The past papers show what gets asked, but not where it is taught. The answers are in a third pile, often scanned or handwritten. Before any studying starts, somebody has to work out which topics matter, find the slides for each question, notice that three papers ask the same thing, and check the keys.

This skill does that work and puts the result where you study: **in the slides.** Every question from every paper is typed and solved right after the slides that teach it, every slide says whether the exam needs it, and a workbook shows how many marks each chapter and topic has carried.

## What it does well

- **It counts instead of guessing.** Weights come from a ledger of every place a question was asked, with its marks and date. You can check each number in the workbook.
- **It never touches your slides.** Each original page is compared with its copy before anything is published. If text, a label or a bookmark is missing, nothing is published.
- **It is honest about answers.** Official answers stay as written, slips included, with a note beside them. What the AI solved is marked \*. Computed answers are recomputed in Python.
- **It reads what is really there.** Typed PDFs are read exactly; the AI reads scans, photos and handwriting itself, and automatic checks look for what it missed.
- **It works for any subject and most languages.** No script knows a subject. The [examples](examples) cover seven subjects in English, French and Chinese.
- **It tells you what it doubts:** unsure dates, pairings, unreadable marks and suspicious answers are listed at the end.

Where it falls short is in [Limits](#limits).

## See it

| | |
|---|---|
| ![A note on an original slide](examples/previews/mathematics-calculus-p14.png) **A note on a slide that skips a step** the exam needs. It covers nothing. | ![A slip in the key](examples/previews/mathematics-calculus-p21.png) **A slip in the official key:** kept as written, with a note that corrects it. |
| ![Calvin cycle](examples/previews/biology-photosynthesis-p17.png) **Diagrams are redrawn,** in the colours of the deck. | ![Insertion sort trace](examples/previews/computer-science-sorting-p7.png) **Traces and tables** are computed by code, then shown. |
| ![Free-body diagram](examples/previews/physics-newtons-laws-p16.png) **Numerical answers,** one step to a line. | ![Chinese solution](examples/previews/zhongwen-pythagorean-theorem-p15.png) **Other scripts,** mixed with LaTeX. |

<details>
<summary>A whole study copy at a glance (calculus, 38 pages from 11 slides)</summary>

![Every page of the calculus study copy](examples/previews/mathematics-calculus.png)

</details>

[`examples/`](examples) holds eight complete runs with their inputs, configs and results.

## Install

The skill is a folder with a [`SKILL.md`](skills/exam-prep-slides/SKILL.md), the open [Agent Skills](https://agentskills.io) format that several assistants read. It needs an assistant that can **run Python on your files**.

| Assistant | How | State |
|---|---|---|
| **Claude** (web, desktop, mobile) | 1. Settings → Capabilities: turn on *Code execution and file creation*. 2. *Customize → Skills*: upload the [zip](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip) and switch it on. [Guide](https://support.claude.com/en/articles/12512180-using-skills-in-claude) | Made for it |
| **Claude Code** | The commands below | Made for it, tested |
| **ChatGPT** (Business, Enterprise, Healthcare, Edu) | *Plugins → Plugin Directory → Skills → Add → Upload from your computer*: the zip. The workspace must allow uploads. [Guide](https://help.openai.com/en/articles/20001066) | Same format; not tested by us |
| **Codex** | Copy the folder to `~/.agents/skills/`. [Guide](https://developers.openai.com/codex/skills) | Same format; not tested by us |
| **Gemini** (web app) | Unzip, then *Customize → Skills → Create → Upload* and select the folder. [Guide](https://support.google.com/gemini/answer/17094296) | Same format; not tested by us |
| **Gemini CLI** | `gemini skills install https://github.com/LaughingParrot/Exam-Prep-Skill.git --path skills/exam-prep-slides`. [Guide](https://geminicli.com/docs/cli/skills/) | Same format; not tested by us |
| **An assistant without skills** | Attach the unzipped folder's files and say "Follow SKILL.md". It still has to run Python. | Last resort |

Menus and plans change; the linked guides are the authority. If you try one that is not tested, [tell us how it went](https://github.com/LaughingParrot/Exam-Prep-Skill/issues/new/choose).

**Claude Code, or any agent that reads a skills folder**

```bash
git clone https://github.com/LaughingParrot/Exam-Prep-Skill.git
mkdir -p ~/.claude/skills                       # Codex: ~/.agents/skills
cp -r Exam-Prep-Skill/skills/exam-prep-slides ~/.claude/skills/
pip install -r Exam-Prep-Skill/skills/exam-prep-slides/requirements.txt
```

### Requirements

Python 3.11 or later with [reportlab, pypdf, pdfplumber, openpyxl, Pillow and matplotlib](skills/exam-prep-slides/requirements.txt). Claude's sandbox already has them. No OCR program, no TeX and no fonts are installed.

## Use

Attach the files and ask:

> Here are my lecture slides, the last four years of exam papers with their answer keys, two tutorial sheets and the chapter 7 exercises from the textbook. Use the exam-prep skill: tell me what to study and put the practice questions into the slides.

| Give it | Examples |
|---|---|
| **Lecture slides** | One PDF: a PowerPoint export, a scanned handout, any page size or theme |
| **Sources:** any documents that hold questions | Past exams and quizzes, practice and tutorial sheets, assignments, pages of a textbook |
| **Answer files,** where they exist | A separate key, or answers inside the source itself |

It asks you one thing: **whether the top-level bookmarks are the chapters.** If not, give it the chapter list, or let it propose one. Large courses take a while: the AI reads every page.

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

The *Topics* sheet of the calculus example, shortened:

| Topic | Slides to read | Places asked | Marks | Share of all marks | Recent-weighted share | Solve set |
|---|---|:-:|:-:|:-:|:-:|---|
| Rules of differentiation | pp. 5-7 | 6 | 29.5 | 36% | 29% | 7-S1, PDF p. 15 |
| Integration by parts | p. 8 | 3 | 20.5 | 25% | 22% | 8-S1, PDF p. 28 |
| Stationary points | p. 7 | 1 | 10 | 12% | 17% | 7-S10, PDF p. 24 |

### 3. A final reply
- the chapter weightage table and the topics to study first;
- **every doubt:**
  - identifications and answer-key pairings it was unsure of;
  - assumed dates or weights;
  - answers that look wrong;
  - marks it could not read;
  - any warning that remains.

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

## Built with

| Part | Technology |
|---|---|
| Judgement: identifying, merging, solving, reading handwriting | The AI model, guided by [`SKILL.md`](skills/exam-prep-slides/SKILL.md) |
| Reading PDFs | pdfplumber (pdfminer.six), pypdfium2 (PDFium) |
| Drawing slides and equations | reportlab, matplotlib's mathtext, Pillow |
| Merging, bookmarks, page labels | pypdf |
| Workbook | openpyxl |
| Quality | unittest, ruff, actionlint, GitHub Actions |

Licences are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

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

### Tell it what it can't see
- **Exam scope:** chapters or topics that are not examinable this term. Their slides can be tagged SKIP.
- **Papers that offer a choice** ("answer any four"). Their marks add up to more than the stated total, which is expected.
- **The official chapter list,** if your course has a handout or plan that differs from the bookmarks.
- **Answer keys you already know are wrong.** The key's text is kept as written, and Claude adds a ▸ note with the correction.

### Review what you get
- **Read the doubts list in the final reply first.** It names every unsure identification, answer-key pairing, assumed date or weight, suspicious answer and unreadable mark.
- **Spot-check a few solve sets** against the original papers, especially answers marked \* (solved by AI).
- **Ask for corrections and rebuild.** You can change a topic, a question's slides, a tag or a wrong answer. The plan is a single `config.py`, and the readings are cached, so a rebuild does not re-read your files. A failed rebuild never damages the previous output.

## Limits

- **It is as good as the model that runs it.** Reading handwriting, mapping questions to slides and solving are the AI's work. The checks catch missing pages, wrong numbers and drawing faults, not every wrong thought. Spot-check answers marked \*.
- **Past papers don't predict the next one.** The shares say what was asked, not what will be asked.
- **It takes time and usage.** A whole course with many scanned papers is long work for an assistant, and may meet a plan's limits.
- **One slide deck as PDF.** Several decks have to be joined first; PowerPoint files have to be exported.
- **Arabic, Hebrew, Indic and Thai text** on inserted slides is drawn as separate letters, left to right. The build warns `shaping`, and transliteration avoids it. Original slides are unaffected.
- **A character that no font on the machine has** shows as an empty box. The build warns `glyphs` and names the character.
- **The equation renderer** is matplotlib's LaTeX subset. It has no `align` or other environments, and no `\boxed`, `\cancel` or `\underbrace`. Write one equation per line instead.
- **A table with many long cells** is set a little smaller, then its long cells wrap; a very wide table can still end up in small print.
- **The inserted pages' own labels** ("Solve Set", "Solution", the legend, the footers) are in English. Questions and answers keep the language of their sources.

## Safety and traceability

- **All or nothing.** The outputs are written to a staging folder and moved into place together, and only after verification passes. A failed run leaves the previous outputs exactly as they were. A file open in a viewer stops the build before anything changes.
- **Inputs are never overwritten.** An output name or folder that would replace an input is refused.
- **Clear errors.** Missing, empty, password-locked, damaged or non-PDF files are named as such. So are page numbers past the end of a file, unsafe output names, LaTeX outside the supported subset, broken markup, bad table or diagram arguments and malformed readings, mostly with their config.py line. None of them ends in a traceback.
- **A record of every build.** `build.json` holds the hash of every input and output, the page counts and the verification report, with paths relative to your `config.py`, so sharing it does not reveal your folders. Identical inputs produce byte-identical outputs.

## Repository layout

```
skills/exam-prep-slides/       the skill: this folder is what gets installed
├── SKILL.md                   the instructions: terms, rules R0–R13, the 13-step workflow, pitfalls
├── references/                config.py, content, readings, architecture
├── requirements.txt           the libraries
└── scripts/
    ├── scan.py                command: read and verify slides and documents
    ├── build.py               command: check the plan, or build the kit
    ├── feedback.py            command: prepare a masked GitHub issue
    ├── plan.py                what a config.py imports
    └── examprep/              the library, in layers
        ├── core/              errors, files, pictures, reports, labels, dates, masking
        ├── reading/           slides, documents, and the checks of what was read
        ├── drawing/           type, looks, elements, diagrams, page flow, notes
        ├── planning/          records, config API, the checked plan
        └── output/            draw, merge, verify, publish, the index
examples/                      eight complete runs, with their inputs, results and previews
tests/                         unit, end-to-end, repository and automation tests
.github/                       issue forms, CI, release, automatic fixes
```

[`architecture.md`](skills/exam-prep-slides/references/architecture.md) describes every module.

## Tests

`python -m unittest discover tests` takes about a minute and needs no network. It covers:

- about ninety ways a run can go wrong, end to end; none may end in a traceback;
- the rules for every language: titles, words, dates, list markers;
- rotated and offset pages, awkward chapter titles, byte-identical rebuilds;
- the repository: documentation, layers, links, and that no file holds personal data;
- the guard of the automatic fixes.

[CI](.github/workflows/ci.yml) runs it on Linux, Windows and macOS and rebuilds all examples.

## Feedback that becomes fixes

1. At the end of a kit, the skill asks once what could be better.
2. If you want, it writes a report, masks personal data, and gives you a link to a filled-in GitHub issue. **You** read it and submit it; the skill sends nothing.
3. On GitHub, Claude proposes a fix with a test. If lint and all tests pass, a pull request is opened and the maintainer is mentioned.
4. A person reviews it and merges it. Nothing is merged automatically.

Step 3 runs only when the owner has [set it up](CONTRIBUTING.md#automatic-fixes).

## Privacy

The scripts make no network request. Your files are read only by the assistant you give them to, under its terms. Kits keep file names but no folders, and student names and IDs on scans are left out. Details: [SECURITY.md](SECURITY.md).

## FAQ

**Does it change my slides?**
No. `build.py` checks that every original slide keeps its text, its page label and its bookmark, and refuses to publish otherwise.

**What if the same question is in three papers?**
It is written once. Its footer lists all three places, newest first, and all three count toward the weightage.

**What if a paper says "answer any four"?**
Its marks then add up to more than its stated total. The build warns about it, and the final reply explains why.

**What if the answer key is wrong?**
The key's answer is kept as written, with a ▸ note pointing out the slip. Claude's recomputation in `checks.py` is what finds it.

**Is this an official product of Anthropic, OpenAI or Google?**
No, it is a community project.

## Contributing

Everybody can open an issue or a pull request: see [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md) and the [changelog](CHANGELOG.md).

## License

Copyright (c) 2026 LaughingParrot. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([full text](LICENSE)): use, change and share it, also commercially, with attribution. Your slides, papers and study kits stay yours.
