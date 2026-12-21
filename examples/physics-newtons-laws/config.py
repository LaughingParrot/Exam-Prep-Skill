import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import A_INCLINE, A_ATWOOD, T_ATWOOD

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Newtons laws study slides.pdf'
OUTPUT_INDEX = 'Newtons laws question index.xlsx'
# The deck was exported without bookmarks: these chapters were agreed with the student.
CHAPTERS = [("Newton's three laws", 1), ('Applying the laws', 5), ('Lab rules', 8)]

# ---- sources
source('quiz25', 'quiz_2025.pdf', 'exam', title='PHY 110 Quiz 2', date='12 February 2025', key='quiz_2025_answers.pdf', total=15)
source('ps4', 'IMG_2211.pdf', 'tutorial', title="Problem sheet 4 (Newton's laws)",
       unsure='a phone photo of a handwritten sheet (IMG_2211); identified from its heading; undated; answers on the same page')

# ---- topics
topic('first', 'First law', slides=(2, 2))
topic('second', 'Second law', slides=(3, 3))
topic('incline', 'Inclined planes', slides=(5, 6))
topic('atwood', 'Connected bodies', slides=(7, 7))

# ---- questions
question('first', [At('ps4', '1', 1)], size='small',
    q=[T('Why do you lurch forward when a bus brakes? Name the law.')],
    a=[T('Inertia - first law.'),
       AI('Your body keeps moving forward at the bus\'s old speed while the bus slows: no net force has acted on you yet.')],
    answer=Key('ps4', 1), by='key+ai')

question('second', [At('quiz25', 'Q1', 1, marks=3), At('ps4', '2', 1)],          # the same block, asked in the quiz and on the sheet
    q=[T('A 2 kg block is pushed by 10 N on a frictionless floor. Find its acceleration.')],
    a=[T(r'$a = F/m = 5\ \mathrm{m/s^{2}}$')],
    answer=Key('quiz25', 1), size='small')

question('incline', [At('quiz25', 'Q2', 1, marks=6)],
    q=[T(r'A 5 kg block slides down a 30° incline with $\mu = 0.2$. Find its acceleration ($g = 9.8$).')],
    a=[T(r'$a = 9.8\,(0.5 - 0.2 \times 0.866) = 3.2\ \mathrm{m/s^{2}}$'),
       AI('The forces on the block, along and across the slope:'),
       Diagram({'block': dict(at=(0.5, 0.45), text='block, 5 kg', shape='round'),
                'down': dict(at=(0.12, 0.8), text=r'$mg \sin\theta$ (down the slope)', shape='none'),
                'normal': dict(at=(0.28, 0.05), text=r'$N = mg \cos\theta$', shape='none'),
                'friction': dict(at=(0.86, 0.12), text=r'$f = \mu N$ (up the slope)', shape='none'),
                'weight': dict(at=(0.5, 0.95), text=r'$mg$', shape='none')},
               [('block', 'down'), ('block', 'normal'), ('block', 'friction'), ('block', 'weight', '')], h=190),
       AI(rf'$ma = mg\sin\theta - \mu mg\cos\theta \Rightarrow a = g(\sin\theta - \mu\cos\theta) = {A_INCLINE:.2f}\ \mathrm{{m/s^{{2}}}}$: the mass cancels.')],
    answer=Key('quiz25', 1), by='key+ai', taught=[3])

question('atwood', [At('quiz25', 'Q3', 1, marks=6)],
    q=[T('Masses of 3 kg and 1 kg hang over a light pulley. Find the acceleration and the tension.')],
    a=[T(rf'$a = 2g/4 = {A_ATWOOD:.1f}\ \mathrm{{m/s^{{2}}}}$; $T = {T_ATWOOD:.1f}$ N')],
    answer=Key('quiz25', 1), taught=[3],
    hint=r'Treat both masses as one system: the net force $(m_1 - m_2)g$ moves the total mass $m_1 + m_2$.')

# ---- notes on original slides (gap test)
annotate(7, 'Same tension along a light string', r'Then $T = m_2(g + a)$ for the lighter mass')
