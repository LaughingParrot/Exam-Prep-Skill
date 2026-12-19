<div align="center">

# 📚 Exam Prep Skill for Claude: turn slides + past papers into a study kit

**Turn lecture slides + past exam papers (PYQs) + answer keys into a study kit with Claude:**
<br>topic weightage, a question index spreadsheet, and practice questions with solutions inserted **inside your own slides**.

[![Claude Skill](https://img.shields.io/badge/Claude-Skill-D97757?logo=anthropic&logoColor=white)](https://support.claude.com/en/articles/12512180-using-skills-in-claude)
[![Works with Claude Code](https://img.shields.io/badge/Claude%20Code-compatible-black)](https://docs.claude.com/en/docs/claude-code/overview)
[![Demo build](https://github.com/LaughingParrot/Exam-Prep-Skill/actions/workflows/demo.yml/badge.svg)](https://github.com/LaughingParrot/Exam-Prep-Skill/actions/workflows/demo.yml)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC_BY_4.0-lightgrey.svg)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/LaughingParrot/Exam-Prep-Skill?style=social)](https://github.com/LaughingParrot/Exam-Prep-Skill/stargazers)

[**Download the skill**](https://github.com/LaughingParrot/Exam-Prep-Skill/releases/latest/download/exam-prep-slides.zip) ·
[See a sample output (PDF)](examples/stats-demo/out/Stats%20slides%20with%20practice%20(demo).pdf) ·
[How it works](#how-it-works) ·
[Install](#install)

<img src="docs/images/hero.png" alt="Exam prep skill: original lecture slide tagged KEY, inserted practice set with topic weightage, past-paper question with hint, and typed solution" width="900">

</div>

---

## Why?

Before an exam you usually have **500+ lecture slides** and a folder of **previous year question papers**, and no idea which slides actually matter. This skill makes Claude do the boring part:

- 📊 **Which topics carry the marks?** Weightage per chapter and per topic, with recent papers counted more.
- 🏷️ **Which slides can I skip?** Every slide gets a corner tag: **KEY**, **SKIM** or **SKIP**.
- ✍️ **Where do I practise?** Each past-paper question and its solution is typed onto new slides, right after the slides that teach it, in the same look as your deck.
- 🗂️ **Where was that question from?** An index spreadsheet lists every question with its paper, page, answer-key page and practice page.

Your original slides are never changed (only the small corner tag is added) and all your bookmarks still work.

## What you get

| Output | What's inside |
|---|---|
| **Study copy of the slides** (PDF) | Original slides + KEY/SKIM/SKIP tags, a legend after slide 1, practice sets after each topic (newest paper first), solutions copied from the official key, red bookmarks for every practice set |
| **Question index** (.xlsx) | Bookmark weightage, topic weightage with priority, one sheet per chapter with every question, its source pages and practice pages, and video links for topics the slides explain poorly |
| **Chat summary** | The weightage table, the top topics to study, and anything you should double-check (answer keys that look wrong, unreadable marks) |

<p align="center"><img src="docs/images/weightage.png" alt="Topic weightage table from the generated exam question index spreadsheet" width="760"></p>

<p align="center"><img src="docs/images/legend-and-ai.png" alt="Legend page and an AI-solved answer marked with an asterisk" width="760"></p>

### Honest about AI answers
- Official answers are **transcribed as written**, never "fixed". A slip in the key gets a small ▸ side note instead.
- A question the key doesn't answer is solved by Claude using the method taught in your slides, and marked with a small **\*** and a footnote.
- Numerical answers (page replacement, disk scheduling, buddy system, RAID-DP, Banker's algorithm, paging …) are **recomputed in Python** before they are trusted.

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
The scripts also need `pdftoppm`/`pdftotext` (poppler), `tesseract` for image-only slides, and the Liberation, Carlito and DejaVu fonts:
```bash
# Debian / Ubuntu
sudo apt install poppler-utils tesseract-ocr fonts-liberation fonts-crosextra-carlito fonts-dejavu-core
# macOS
brew install poppler tesseract && brew install --cask font-liberation font-carlito font-dejavu
```
The claude.ai sandbox already has all of this.

## Usage

Attach your files and ask, for example:

> Here are my lecture slides for this course and the last 4 years of midsem and endsem papers with answer keys. Use the exam-prep skill: tell me what to study and put the practice questions into the slides.

Best results when:
- the slide PDF has **bookmarks** (chapters),
- each paper and its key have **matching file names** (`2025_S1.pdf` / `2025_S1_A.pdf`),
- you include as many recent papers as you have.

## How it works

```
slides.pdf ─┐                                  ┌─► Slides with practice.pdf  (tags + practice sets + bookmarks)
papers/*.pdf ├─► Claude reads everything ─► config.py ─► assemble.py ─┤
keys/*.pdf  ─┘   (OCR for scans, recompute       (topics, tags,      └─► build_index.py ─► question index.xlsx
                  every numerical answer)        questions, answers)
```

1. `inspect_slides.py` lists the bookmarks and slide titles and measures the slide template (fonts, colours, logos).
2. Claude reads every paper and answer key, maps each question to a topic, and writes a `config.py`.
3. `assemble.py` draws the practice slides in your deck's style (ReportLab) and merges them in (pypdf).
4. `build_index.py` writes the weightage and question index workbook (openpyxl).
5. Claude checks the result by rendering the pages and verifying that every original page and bookmark is untouched.

Built-in diagram helpers cover common Operating Systems questions: page-replacement traces (FIFO, LRU, Optimal, MRU), disk-scheduling charts, multilevel paging, segmentation, buddy system, RAID-DP recovery, resource-allocation graphs and Banker's algorithm tables. Any other subject works with the text, table, code and two-column elements.

## Try the demo without Claude

```bash
cd examples/stats-demo
python3 make_demo_slides.py demo_slides.pdf
python3 ../../skills/exam-prep-slides/scripts/assemble.py config.py out
python3 ../../skills/exam-prep-slides/scripts/build_index.py config.py out
```
This builds the [sample PDF](examples/stats-demo/out/Stats%20slides%20with%20practice%20(demo).pdf) and [index workbook](examples/stats-demo/out/Stats%20question%20index%20(demo).xlsx) from a made-up 13-slide Probability & Statistics deck and two made-up papers. The practice slides pick up the deck's teal title, side bar and underline through one `register_template(...)` call in [`config.py`](examples/stats-demo/config.py).

## Repository layout

```
skills/exam-prep-slides/        ← the skill (this folder is what you install)
├── SKILL.md                    ← instructions Claude follows
├── references/content_format.md
└── scripts/                    ← inspect_slides, assemble, build_index, render, helpers, solve_lib
examples/stats-demo/            ← runnable demo config + sample output
docs/images/                    ← screenshots
```

## FAQ

**Which subjects does it work for?** Any course with slides and past papers. The workflow (weightage, tags, practice slides, index) is subject-agnostic, and the demo is a statistics course. A set of extra diagram helpers covers Operating Systems questions; pull requests with helpers for other subjects (DBMS, Computer Networks, Data Structures, Economics …) are welcome.

**Does it change my slides?** No. Original pages keep their text and bookmarks; the only overlay is a small corner tag. Inserted pages get labels like `5-P1` (practice page 1 after slide 5).

**Can it handle scanned or handwritten answer keys?** Yes. Claude views the pages directly and uses OCR for typed scans.

**Is this an official Anthropic project?** No, it is a community skill.

## Contributing

Issues and pull requests are welcome, especially new slide templates, diagram elements for other subjects, and bug reports with a (non-copyrighted) sample deck. See [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saved you time before an exam, please **⭐ star the repo**. It helps other students find it.

## License

Copyright (c) 2026 Rushil Dharwal. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([full text](LICENSE)) — feel free to use, modify, and build upon it with attribution. Your slides and papers stay yours; nothing is uploaded anywhere except to Claude.

<sub>Keywords: Claude skill, Claude Agent Skills, Claude Code skill, exam preparation, AI study tool, previous year questions, PYQ, past papers, answer key, lecture slides, study guide, revision, topic weightage, practice questions, university exams, college exams, GATE, semester exams, probability and statistics, operating systems.</sub>
