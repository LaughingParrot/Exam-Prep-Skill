import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import SCHEME_Q1, JULY_CRISIS

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'First World War study slides.pdf'
OUTPUT_INDEX = 'First World War question index.xlsx'

# ---- sources
# "Answer TWO questions. Total: 50 marks" with three 25-mark questions: total= is left out (a choice paper; see the final reply).
source('exam22', 'hist_exam_2022.pdf', 'exam', title='HIST 210 Examination', date='June 2022', key='hist_exam_2022_scheme.pdf')

# ---- topics (the chapters are the top-level bookmarks; "Long-term causes" holds Militarism, Alliances, Imperialism and nationalism)
topic('causes', 'Long-term causes', slides=(3, 5))
topic('july', 'The July Crisis', slides=(6, 6))
topic('historiography', 'Historiography', slides=(7, 7))

# ---- questions
question('causes', [At('exam22', '1', 1, marks=25)],
    q=[T('"The alliance system made a general war inevitable." Discuss.')],
    a=[H('Marking scheme'),
       Table([['Point', 'Marks']] + [[p, str(m)] for p, m in SCHEME_Q1] + [['Total', str(sum(m for _, m in SCHEME_Q1))]],
             colw=[430, 70], boldrows=(len(SCHEME_Q1) + 1,), fills={(len(SCHEME_Q1) + 1, -1): '#EFE6D8'}),
       Break(),
       H('A model judgement'),
       AI('Alliances explain why a Balkan war became a European one, not why war came at all.'),
       AI('The July decisions in Vienna, Berlin and St Petersburg were choices: the system made war likely, not inevitable.')],
    answer=Key('exam22', 1), by='key+ai')

question('july', [At('exam22', '2', 1, marks=25)],
    q=[T('Explain the sequence of events of the July Crisis of 1914.')],
    a=[Diagram({f'e{i}': dict(at=(0.12 + 0.253 * i, 0.2) if i < 4 else (0.86 - 0.36 * (i - 4), 0.8), text=f'<b>{day}</b>\n{what}', shape='round')
                for i, (day, what, _) in enumerate(JULY_CRISIS)},
               [(f'e{i}', f'e{i + 1}') for i in range(len(JULY_CRISIS) - 1)], h=190, size=11),
       T('28 June assassination; 5-6 July "blank cheque"; 23 July ultimatum; 28 July war on Serbia; 30 July Russian mobilisation; '
         '1-4 August German declarations and Belgium; Britain enters.', size=14)],
    answer=Key('exam22', 1))

question('historiography', [At('exam22', '3', 1, marks=25)], by='ai',
    q=[T('Assess the Fischer thesis on German responsibility for the war.')],
    a=[H('The thesis'),
       B('Fischer (1961): Germany sought a European war in 1914 to win hegemony; its war aims show continuity with pre-war policy.'),
       H('The criticism'),
       B('Clark (2012): responsibility was shared; every great power took risks in July 1914.'),
       B('Fischer read later war aims back into the decisions of July.'),
       H('Assessment'),
       B('Fischer showed that Berlin accepted the risk of a general war; most historians now place him within a wider, shared account.')])

# ---- notes on original slides (gap test): Q2 needs two steps the slide leaves out
annotate(6, '23 July: Austrian ultimatum to Serbia', '5-6 July: German "blank cheque" to Austria. 30 July: Russia mobilises.')

# ---- looks: slide 7 is a photograph with white text; solve pages after it would copy the photograph,
# so they take the deck's ordinary look, as measured on slide 6 (scan.py ... --style 6).
register_template('hist_plain', page=(720, 540), background='#FBF7EE', rects=[(0, 0, 720, 4, '#5B3A29')],
                  tfont='Serif', tbold=True, tsize=30, tcolor='#5B3A29', talign='l', ttop=28.5, tx=40,
                  font='Serif', size=20, body='#2A2118', bullet='•', bcolor='#5B3A29', content_top=95, margin_l=42, margin_r=42,
                  accent='#5B3A29', table=dict(font='Serif', header_fill='#5B3A29', grid='#808080', color='#2A2118'))
look(7, 'hist_plain')
