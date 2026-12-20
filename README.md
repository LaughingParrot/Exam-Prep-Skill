<div align="center">

# 📚 Exam Prep Skill for Claude: turn slides + past papers + practice questions into a study kit

**Turn lecture slides + any documents with questions (past papers, practice and tutorial sheets, book exercises) + their answers into a study kit with Claude:**
<br>topic weightage, a question index spreadsheet, and practice questions with solutions inserted **inside your own slides**.

[![Claude Skill](https://img.shields.io/badge/Claude-Skill-D97757?logo=anthropic&logoColor=white)](https://support.claude.com/en/articles/12512180-using-skills-in-claude) [![Works with Claude Code](https://img.shields.io/badge/Claude%20Code-compatible-black)](https://docs.claude.com/en/docs/claude-code/overview) [![License: CC BY 4.0](https://img.shields.io/badge/License-CC_BY_4.0-lightgrey.svg)](LICENSE) [![GitHub stars](https://img.shields.io/github/stars/LaughingParrot/Exam-Prep-Skill?style=social)](https://github.com/LaughingParrot/Exam-Prep-Skill/stargazers)

[**Download the skill**](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip) · [How it works](#how-it-works) · [Install](#install)

</div>

---

## Why?

Before an exam you usually have **500+ lecture slides** and a pile of **question sources** (previous year papers, practice sheets, tutorial sheets, book exercises), often with meaningless file names, and no idea which slides actually matter. This skill makes Claude do the boring part:

- 📊 **Which topics carry the marks?** Weightage per chapter and per topic, with recent sources counted more and repeated questions counted every time they were asked.
- 🏷️ **Which slides can I skip?** Every slide gets a corner tag: **KEY**, **SKIM** or **SKIP**.
- ✍️ **Where do I practise?** Each question is typed once, with its solution, onto new slides right after the slides that teach it, in the same look as your deck. A question asked in several places lists all of them in its footer.
- 🗂️ **Where was that question from?** An index spreadsheet lists every question with every place it was asked, its answer page and its practice pages.

Your original slides are never changed (only the small corner tag is added) and all your bookmarks still work.

## What you get

| Output | What's inside |
|---|---|
| **Study copy of the slides** (PDF) | Original slides + KEY/SKIM/SKIP tags, a legend after slide 1, solve sets after each topic (newest source first), solutions copied from the official answers, short notes or idea slides where a slide skips a step, red bookmarks for every solve set |
| **Question index** (.xlsx) | Chapter and topic weightage with priority, one sheet per chapter with every question, a ledger of every place each question was asked, the sources with their weights, the marks scale and a slide guide |
| **Chat summary** | The weightage table, the top topics to study, and anything you should double-check (documents it was unsure about, answers that look wrong, unreadable marks) |

### Honest about AI answers
- Official answers are **transcribed as written**, never "fixed". A slip in the key gets a small ▸ side note instead.
- A question no answer file answers is solved by Claude using the method taught in your slides, and marked with a small **\*** and a footnote.
- Every computed answer (numbers, step tables, traces) is **recomputed in Python** from the question's own data before it is trusted.

## Install

### Claude (claude.ai, desktop and mobile apps)
1. Download **[exam-prep-slides.zip](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip)** (or zip the [`skills/exam-prep-slides`](skills/exam-prep-slides) folder yourself, keeping the folder as the top level of the zip).
2. Make sure **Code execution and file creation** is on in Settings → Capabilities.
3. Upload the zip in **Customize → Skills** and switch it on. ([Anthropic's guide](https://support.claude.com/en/articles/12512180-using-skills-in-claude))

### Claude Code
```bash
git clone https://github.com/LaughingParrot/Exam-Prep-Skill.git
mkdir -p ~/.claude/skills
cp -r Exam-Prep-Skill/skills/exam-prep-slides ~/.claude/skills/
pip install -r Exam-Prep-Skill/requirements.txt
```
Nothing else has to be installed: no OCR program and no fonts. Pages are read and rendered by the Python libraries, text uses the PDF standard fonts that every PDF reader has, and symbols and equations use the fonts that ship with matplotlib.
The claude.ai sandbox already has all of this.

## Usage

Attach your files and ask, for example:

> Here are my lecture slides, the last 4 years of exam papers with answer keys, two tutorial sheets and the exercises from chapter 7 of the textbook. Use the exam-prep skill: tell me what to study and put the practice questions into the slides.

Best results when:
- the slide PDF has **bookmarks** (chapters),
- you include as many recent sources as you have, with their answers where they exist.

File names don't need to be tidy: Claude identifies each document from its content (heading, date, course code, numbering) and tells you which identifications it was unsure about.

## How it works

```
slides.pdf ───┐  scan.py: read once,          Claude: identify sources,         build.py: validate → draw →
sources/*.pdf ├─► verify, typed versions ───► merge repeats, solve, ───────► merge → verify → publish ─┬─► Study slides.pdf
answers/*.pdf ┘  (Claude reads the scans)     recompute → config.py                                    └─► Question index.xlsx
```

1. `scan.py` reads every slide once into a cached slide map (text, titles, positions, fonts, colours, tables) and every source and answer file into a typed version. Pages that are only pictures are read by Claude from contact sheets, and every reading is verified by automatic checks plus review sheets before anything uses it.
2. Claude identifies each document from its content, writes every question once with all the places it was asked, maps it to a topic and the slides that teach it, transcribes or solves its answer, recomputes every computed result in Python, and writes a `config.py`.
3. `build.py` validates the whole config (every problem reported at once, with its line), draws the solve slides in your deck's style, tags every slide, merges everything, verifies that every original slide and bookmark is untouched, and only then publishes the PDF, the index workbook and a `build.json` with the hash of every input and output.
4. Claude checks the result by looking at the rendered pages.

Inserted slides are built from general elements: text, bullets, side notes, tables (with merged and blank cells), flowcharts and boxes-and-arrows diagrams, code, two columns and LaTeX equations. Nothing in them is tied to one subject.

## Repository layout

```
skills/exam-prep-slides/        ← the skill (this folder is what you install)
├── SKILL.md                    ← instructions Claude follows
├── references/                 ← config.md, content.md, readings.md, architecture.md
└── scripts/                    ← base, typeset, render, notes, scan, plan, index, build
```

## FAQ

**Which subjects does it work for?** Any course with slides and questions: sciences, engineering, finance, law, humanities. The workflow (weightage, tags, practice slides, index) and the slide elements are subject-agnostic.

**Does it change my slides?** No. Original pages keep their text and bookmarks; the only overlays are a small corner tag and, on a few thin slides, a short note with an arrow. Inserted pages get labels like `5-S1` (solve page 1 after slide 5) or `5-I1` (idea slide 1 after slide 5).

**Can it handle scanned or handwritten answer keys?** Yes. Claude views the pages directly; no OCR program is used. The same goes for slides that are only pictures: Claude reads them from contact sheets and writes down their title, text, diagrams and layout for the scripts to use.

**Is this an official Anthropic project?** No, it is a community skill.

## Contributing

Issues and pull requests are welcome, especially new slide elements, and bug reports with a (non-copyrighted) sample deck. `skills/exam-prep-slides/references/architecture.md` explains the code.

If this skill saved you time before an exam, please **⭐ star the repo**. It helps other students find it.

## License

Copyright (c) 2026 Rushil Dharwal. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([full text](LICENSE)) — feel free to use, modify, and build upon it with attribution. Your slides and papers stay yours; nothing is uploaded anywhere except to Claude.

<sub>Keywords: Claude skill, Claude Agent Skills, Claude Code skill, exam preparation, AI study tool, previous year questions, PYQ, past papers, answer key, lecture slides, study guide, revision, topic weightage, practice questions, university exams, college exams, GATE, semester exams, tutorial sheets, textbook exercises.</sub>
