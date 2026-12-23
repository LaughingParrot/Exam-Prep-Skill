# Third-party notices

Nothing from another project is copied into this repository or into `exam-prep-slides.zip`: no library, no font, no program. The skill imports the libraries below when they are installed. Each stays under its own licence, which its package contains in full.

| Library | Used for | Licence |
|---|---|---|
| [reportlab](https://www.reportlab.com/) | drawing the inserted slides | BSD |
| [pypdf](https://github.com/py-pdf/pypdf) | merging pages, bookmarks and page labels | BSD-3-Clause |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | reading text, positions, fonts and tables | MIT |
| [pdfminer.six](https://github.com/pdfminer/pdfminer.six) (through pdfplumber) | the PDF parser under pdfplumber | MIT |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (through pdfplumber) | rendering pages, reading their text quickly | Apache-2.0 or BSD-3-Clause; it contains [PDFium](https://pdfium.googlesource.com/pdfium/) and its dependencies under their own licences |
| [openpyxl](https://openpyxl.readthedocs.io/) | the question index workbook | MIT |
| [Pillow](https://python-pillow.org/) | pictures and contact sheets | MIT-CMU |
| [matplotlib](https://matplotlib.org/) | typesetting LaTeX equations | matplotlib licence (based on the PSF licence) |

Development only: [ruff](https://github.com/astral-sh/ruff) (MIT) and [actionlint](https://github.com/rhysd/actionlint) (MIT).

## Fonts inside the PDFs the skill makes

- Text in the standard PDF fonts (Helvetica, Times, Courier, ZapfDingbats) is not embedded: every PDF reader has them.
- Symbols and equations use the **STIX** fonts that come with matplotlib. Text in them embeds the characters used, which the fonts' licence allows (its text is `LICENSE_STIX` in matplotlib's font folder); equations are placed as pictures.
- A character none of these have, such as a Chinese one, is drawn with a font installed on the computer that runs the skill, and the characters used are embedded. That font's own licence applies. The Chinese example in `examples/` was made this way.

## Names

Claude is a trademark of Anthropic, ChatGPT and Codex of OpenAI, Gemini of Google. They are named only to say where the skill can be installed. This is a community project; none of these companies made or endorses it.
