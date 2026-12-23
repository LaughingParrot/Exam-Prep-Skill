# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

## 1.1.0 - 2026-12-23
### Added
- A feedback step: the skill asks once what could be better, masks personal data and prepares a GitHub issue that you can post (`scripts/feedback.py`). It sends nothing itself.
- Feedback issues can be turned into tested pull requests automatically, for a maintainer to review and merge.
- Installation guides for ChatGPT, Gemini, Codex and Gemini CLI.
- Continuous integration on Linux, Windows and macOS with Python 3.11 to 3.14, which also rebuilds every example.
- Third-party notices, contributing guide, security and privacy page, code of conduct, issue forms.

### Changed
- The scripts are a package of small modules in layers (`scripts/examprep/`: core, reading, drawing, planning, output). The commands and `from plan import *` are the same, and the example kits are byte-identical to those of 1.0.1.

## 1.0.1 - 2026-12-22
### Fixed
- Sources of one year are ordered by month and day, and weights follow the gap in years, not the rank.
- Pages stored rotated, cropped or offset get their tag and notes in the right place.
- A slide that only carries a topic the slides do not teach is no longer KEY; slides before the first chapter are counted.
- Content taller than a slide is cut, not shrunk until it cannot be read.
- Formulas can be searched and copied as LaTeX.
- The check of the original text takes seconds on decks of several hundred slides.

## 1.0.0 - 2026-12-22
- First release: study copy of the slides, question index, KEY / SKIM / SKIP tags, solve sets, notes and IDEA slides, for any subject.
