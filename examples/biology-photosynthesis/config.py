import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Photosynthesis study slides.pdf'
OUTPUT_INDEX = 'Photosynthesis question index.xlsx'
# Slide 3 is a picture with no text layer: the model read it into work/slide_reads.json.

# ---- sources
source('quiz24', 'bio_quiz_2024.pdf', 'exam', title='BIO 120 Quiz 1', date='March 2024', key='bio_quiz_2024_answers.pdf', total=12)

# ---- topics
topic('overview', 'Photosynthesis overall', slides=(2, 3))
topic('light', 'Light-dependent reactions', slides=(4, 4))
topic('calvin', 'The Calvin cycle', slides=(5, 5))
topic('factors', 'Limiting factors', slides=(6, 6))

# ---- questions
question('overview', [At('quiz24', '1', 1, marks=2)],
    q=[T('Write the balanced overall equation of photosynthesis.')],
    a=[T(r'$6\mathrm{CO_2} + 6\mathrm{H_2O} \rightarrow \mathrm{C_6H_{12}O_6} + 6\mathrm{O_2}$')],
    answer=Key('quiz24', 1))

question('light', [At('quiz24', '2', 1, marks=1)],
    q=[T('Where in the chloroplast do the light-dependent reactions take place?'),
       B('(a) stroma'), B('(b) thylakoid membrane'), B('(c) cytoplasm'), B('(d) nucleus')],
    a=[T('(b) thylakoid membrane'),
       AI('The thylakoid membranes hold the chlorophyll that absorbs the light (slide 3); the stroma runs the Calvin cycle.')],
    answer=Key('quiz24', 1), by='key+ai', taught=[3])

question('calvin', [At('quiz24', '3', 1, marks=5)],
    q=[T('Draw and label the three stages of the Calvin cycle.')],
    a=[T(r'Fixation $\rightarrow$ reduction $\rightarrow$ regeneration of RuBP'),
       Diagram({'fix': dict(at=(0.5, 0.12), text='<b>1. Fixation</b>\nCO<sub>2</sub> + RuBP (RuBisCO)', shape='round'),
                'red': dict(at=(0.82, 0.82), text='<b>2. Reduction</b>\nuses ATP and NADPH', shape='round'),
                'reg': dict(at=(0.18, 0.82), text='<b>3. Regeneration</b>\nof RuBP', shape='round')},
               [('fix', 'red', '3-PGA'), ('red', 'reg', 'G3P (some leaves as sugar)'), ('reg', 'fix', 'RuBP')], h=180),
       AI('Labels added from slide 5 and the standard cycle: the key names only the three stages.')],
    answer=Key('quiz24', 1), by='key+ai', taught=[4])

question('light', [At('quiz24', '4', 1, marks=2)],
    q=[T('Name two products of the light-dependent reactions used in the Calvin cycle.')],
    a=[T('ATP and NADPH')],
    answer=Key('quiz24', 1), taught=[5])

question('factors', [At('quiz24', '5', 1, marks=2)],
    q=[T('State two factors that limit the rate of photosynthesis.')],
    a=[T(r'Light intensity, $\mathrm{CO_2}$ concentration (or temperature)')],
    answer=Key('quiz24', 1))

retag(7, 7, 'SKIP')          # "Further reading": a reading list, not exam content

# ---- notes on original slides (gap test): Q4 needs the link between the two stages, which slide 5 does not show
annotate(5, (702, 295, 843, 332), 'uses the ATP and NADPH made in the light-dependent reactions')   # the Reduction box: its label shares a text line with Regeneration
