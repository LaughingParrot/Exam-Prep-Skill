import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import CHRONOLOGIE

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Révolution française - diapositives de révision.pdf'
OUTPUT_INDEX = 'Révolution française - index des questions.xlsx'

# ---- sources (the paper and its corrigé are in French; the study copy keeps their language)
source('examen23', 'examen_2023.pdf', 'exam', title='HIS 105 - Examen final', date='Juin 2023', key='examen_2023_corrige.pdf', total=20)

# ---- topics
topic('causes', 'Les causes de la Révolution', slides=(2, 2))
topic('1789', "1789 : l'année décisive", slides=(3, 4))
topic('terreur', 'La Terreur', slides=(6, 6))

# ---- questions
question('causes', [At('examen23', '1', 1, marks=6)],
    q=[T('Citez trois causes de la Révolution française.')],
    a=[T('Crise financière ; inégalités entre les ordres ; idées des Lumières.')],
    answer=Key('examen23', 1))

question('1789', [At('examen23', '2', 1, marks=6)],
    q=[T("Classez dans l'ordre chronologique : prise de la Bastille, serment du Jeu de paume, "
         'ouverture des États généraux, Déclaration des droits.')],
    a=[T('États généraux (5 mai) ; Jeu de paume (20 juin) ; Bastille (14 juillet) ; Déclaration (26 août).'),
       Table([['Date', 'Événement']] + [[d, e] for d, e, _ in CHRONOLOGIE], colw=[150, 300], title='La même réponse, en tableau')],
    answer=Key('examen23', 1))

question('terreur', [At('examen23', '3', 1, marks=8)],
    q=[T("Expliquez ce qu'était la Terreur et pourquoi elle a pris fin.")],
    a=[T("Gouvernement d'exception (1793-1794) contre les ennemis intérieurs et extérieurs ;"),
       T('fin avec la chute de Robespierre le 9 thermidor an II (27 juillet 1794).'),
       AI('Pourquoi : les victoires militaires de 1794 rendent la Terreur moins nécessaire, et les députés menacés '
          'par la loi des suspects se retournent contre Robespierre.')],
    answer=Key('examen23', 1), by='key+ai')

# ---- notes on original slides (gap test): Q3 asks why the Terror ended; slide 6 gives only the date
annotate(6, 'Fin : 9 thermidor an II', '= 27 juillet 1794 : chute et exécution de Robespierre')

retag(7, 7, 'SKIP')          # « Bibliographie » : a reading list
