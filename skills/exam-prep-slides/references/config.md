# Writing config.py

`config.py` is one Python file that declares the whole study plan. Both `build.py config.py --check` and `build.py config.py OUT` read it.
- **Paths are relative to config.py's folder.**
- **Every declaration is checked before anything is drawn.** All problems are reported together, each with its config.py line. Page numbers are checked against the length of each file.
- **`--check` also draws every inserted page in a throwaway folder,** so an equation or markup that cannot be drawn is reported before the build.

```python
import sys; sys.path.insert(0, '<skill>/scripts')
from plan import *

# ---- settings
SLIDES = 'slides.pdf'                          # required: the lecture slides
WORK = 'work'                                  # the folder scan.py wrote (default 'work')
OUTPUT_PDF = '<Course> study slides.pdf'       # default 'Study slides.pdf'; a plain file name ending in .pdf
OUTPUT_INDEX = '<Course> question index.xlsx'  # default 'Question index.xlsx'; a plain file name ending in .xlsx
CHAPTERS = [('<chapter title>', 1), ('<chapter title>', 23)]   # only when the agreed chapters differ from the top-level bookmarks; a repeated title gets its slide number: 'Summary (slide 23)'

# ---- sources, topics, questions, notes (in this order)
source(...)
topic(...)
question(...)
annotate(...)
```

## Sources
```python
source(id, file, kind, *, name=None, title=None, date=None, key=None, for_course=None, weight=None, total=None, unsure=None)
```
| Argument | Meaning |
|---|---|
| `id` | A short handle used only inside config.py (`'final23'`, `'tut4'`). It never appears in the output. |
| `file` | The document that holds the questions. |
| `kind` | `'exam'` (past exam, quiz, test), `'practice'` (practice or sample questions from the instructor), `'tutorial'` (tutorial or problem sheet), `'assignment'`, `'book'` (pages of a textbook), `'slides'` (the deck itself, for the exercises it sets: `file` is SLIDES), or `'other'`. |
| `name` | What the slides show for the source: in labels, footers and the solve-set table. It defaults to the file name without its extension. Give a short name (at most 32 characters, unique) when the file name is meaningless or shared, such as several tutorials in one PDF (`'Tutorial 3'`). |
| `title`, `date` | Exactly as the document prints them, or omitted. The footer shows only what is given here. A date must contain its 4-digit year. The whole date decides the order, the year the weight. Exception: when day and month cannot be told apart (`6/10/2026`) and no other date of the course shows which comes first, the check asks for the month as a word (`6 Oct 2026`). |
| `key` | The answer file when it is separate. Omit it when the answers are in `file` itself, as in a book's worked examples or a sheet with solutions. |
| `for_course` | Whether the document was made for this course. Default: `False` for `'book'`, `True` otherwise. Set it to `False` for another course's material. |
| `weight` | Overrides the recency weight (SKILL.md R5). Give the reason in the final reply. |
| `total` | The total marks the document states. The build warns when the places' stated marks add up to something else. |
| `unsure` | A sentence on any doubt about what the document is or which answer file is its own. It is shown in the index and must be listed in the final reply. |

Identify a document from its content, not its file name (SKILL.md R3):
```python
source('final23', 'papers/2023_final.pdf', 'exam', title='Final Examination', date='May 2023', key='papers/2023_final_sol.pdf', total=100)
source('ps4', 'scan_0042.pdf', 'tutorial', title='Problem Set 4', unsure='file name says nothing; identified from its heading; undated')
source('text_ch7', 'textbook_ch7.pdf', 'book', title='Chapter 7 Exercises')       # answers on its own later pages
for n, page in [(1, 1), (2, 3), (3, 6)]:                                           # one PDF, several sheets
    source(f'tut{n}', 'tutorials.pdf', 'tutorial', name=f'Tutorial {n}', title=f'Tutorial {n}')
source('deck', SLIDES, 'slides', name='Slides')                                    # exercises set on the slides
```

## Topics
```python
topic(key, name, *, slides=None, anchor=None, chapter=None)
```
- `slides=(first, last)`: the original slides that teach the topic.
- `anchor`: the slide the solve set follows. It defaults to `last`. A topic the slides do not teach gives only `anchor=`, normally the last slide of its closest chapter.
- `chapter`: overrides the chapter. It defaults to the chapter that holds the anchor.
- Solve sets appear in the order the topics are declared.
```python
topic('npv', 'Net present value', slides=(40, 46))
topic('causes_ww1', 'Causes of the First World War', slides=(12, 19))
topic('sn2', 'SN2 reactions', slides=(88, 95))
```

## Questions
```python
question(topic, asked, q, a, *, answer=None, by='key', size=None, hint=None, taught=())
```
| Argument | Meaning |
|---|---|
| `asked` | Every place the question was asked: `[At(source, label, page, marks), ...]`, one per source. `label` is the question's label as printed (`'Q3'`, `'4(b)'`, `'Exercise 7.12'`; a bare number shows as `Q<n>`); parts of one question asked together are one label (`'Q3(a–c)'`). `page` is its page in the source file. `marks` is the marks printed there, or `None`. The build orders places newest source first. |
| `q` | The question slide(s): elements (`references/content.md`), using the wording of the newest place. `None` only for an exercise asked on the slides alone: the slide itself is the question, and the solution follows it. |
| `a` | The solution slide(s): elements. |
| `answer` | `Key(source, pages)`: the pages of the official answer, in that source's answer file. It can come from any of the places' sources. |
| `by` | `'key'`: the answer is transcribed. `'key+ai'`: the answer is transcribed and completed with `AI(...)` lines. `'ai'`: no answer file answers it, there is no `answer=`, and it is solved with the slides' method. |
| `size` | `'small'`, `'mid'` or `'big'`, judged from the size and depth of the solution. It is required when any place states no marks, and is used only for those places. |
| `hint` | Optional: a one-line intuition shown on the question slide. |
| `taught` | Slides outside the topic's range that this question needs. Find them with `scan.py slides ... --suggest "<question text>"`, and keep only the ones that really teach it. Together with the topic's slides, they decide the KEY / SKIM / SKIP tags. |

```python
question('npv', [At('final23', 'Q2(a)', 1, marks=8), At('ps4', '3', 1)],
    q=[T(r'A project costs \$10,000 today and returns \$4,000 at the end of each of the next 3 years. At $r = 8\%$, find its NPV.')],
    a=[T(r'$\mathrm{NPV} = -10000 + \sum_{t=1}^{3} \frac{4000}{1.08^{t}} = 308.39$'), T(r'Accept the project: $\mathrm{NPV} > 0$.')],
    answer=Key('final23', [3]), size='mid')

question('causes_ww1', [At('final23', 'Q5', 2, marks=15)],
    q=[T('"The alliance system made war inevitable." Discuss.')],
    a=[H('Argument for'), B('Alliances turned a local crisis into a continental war (July 1914).'),
       H('Argument against'), B('Militarism, imperial rivalry and nationalism were independent causes.'),
       AI('Conclusion: a necessary but not sufficient cause.')],
    answer=Key('final23', [6]), by='key+ai')

question('sn2', [At('text_ch7', 'Exercise 7.12', 3)], size='small',
    q=[T('Predict the product of bromoethane with NaOH.')], a=[T('Ethanol, by SN2 substitution.')], by='ai')
```
**Write a repeated question once.** Two places with the same task and the same data form one `question` with two `At`s (SKILL.md R4). Declaring the same `(source, label)` twice is an error, and so is one source twice in one question.

**Slide exercises.** A question whose every place is on a `'slides'` source is not part of a solve set: its solution is inserted right after the slide, tagged SOLVE.
```python
question('nfa', [At('deck', 'slide 32', 32)], q=None, size='mid', by='ai',
    a=[H('(a) ...'), Diagram({...}, [...])])
```

## Notes on original slides
```python
annotate(page, target, text, *, idea=None, title=None, look=None, idea_only=False)
```
- `target`: a box `(x0, top, x1, bottom)` in points from the slide's top-left, or a text that occurs in one positioned line of the slide. The slide map's `lines` hold every line's box.
- `text`: one to three short lines that fill the gap (SKILL.md R10).
- When the note cannot be placed without covering something, an IDEA slide follows the slide instead. Its content is `idea=[...]`, by default the note's text; its title is "Idea: " and `title`, by default the slide's own title ("Idea: slide N" when it has none); its look is `look`. Give `title` whenever you give `idea`, so the slide says what it explains. `idea_only=True` skips the note and inserts the IDEA slide directly.
- An annotated slide is always tagged KEY.

## Looks and tags
```python
register_template('plain_wide', tsize=30, tcolor='#1F3864')   # a look by hand (fields: references/content.md)
look(46, 'plain_wide')        # slides inserted after slide 46 use it instead of the measured look
retag(90, 98, 'SKIP')         # correct computed tags: 'KEY', 'SKIM' or 'SKIP'
```

## What build.py derives (and shows in the index)
- **Question labels:** the newest place, its marks, then the other places: "2024 Final, Q3 [6 marks] (also Tutorial 2, Q1)".
- **Footers:** "Question:" (or "Asked in:" for several places) with each place's name, label, marks, file and page; then "Answer:" with the answer file and pages, "+ AI-completed steps*", or "solved by AI*".
- **Solve-set head:** in how many exam papers and other sources the topic was asked, the marks the sources state and their share of all stated marks, and the latest source; then a table with one row per question (Asked in | Times | Marks | Answer), where Times counts the sources that asked it.
- **Order:** sources (exams first, newest first), places within each question, and question ids `Q001`, `Q002`, … in topic order.
- **Weights,** with the reason for each.
- **Chapters:** when the first one starts after slide 1, the slides before it are listed as a chapter of their own (`Slides 1-3`), so every slide is counted.
- **Marks scale:** each size takes the median of a tertile of the stated marks; with no stated marks at all, the defaults 2 / 5 / 10.
- **Tags:**
  - **KEY:** a slide that a question worth more than 2 marks needs, or that carries a note. The anchor of a topic the slides do not teach is not one of them: its solve set only follows it.
  - **SKIM:** a slide only small questions need; an unneeded content or summary slide in a chapter that has questions.
  - **SKIP:** an admin, agenda or divider slide (a lecture cover, a section title), or any slide of a chapter that no question needs.
