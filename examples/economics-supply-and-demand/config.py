import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import ELASTICITY_TABLE

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Supply and demand study slides.pdf'
OUTPUT_INDEX = 'Supply and demand question index.xlsx'

# ---- sources
# The final says "Answer ANY THREE questions ... Total: 30" and offers four 10-mark questions (40 marks).
# total= is left out so the build does not warn; the choice is reported in the final reply (SKILL.md, Pitfalls).
source('final23', 'econ_final_2023.pdf', 'exam', title='ECON 100 Final Examination', date='December 2023', key='econ_final_2023_key.pdf')
source('ch4', 'textbook_ch4.pdf', 'book', title='Chapter 4 Problems')                       # answers to selected problems below them

# ---- topics
topic('equilibrium', 'Market equilibrium', slides=(5, 5))
topic('elasticity', 'Elasticity and revenue', slides=(6, 7))
topic('surplus', 'Consumer surplus', slides=(8, 8))

# ---- questions
question('equilibrium', [At('final23', 'Q1', 1, marks=10), At('ch4', '4.3', 1)],          # the same curves in the exam and in the book
    q=[T(r'Demand is $Q_d = 100 - 2P$ and supply is $Q_s = 20 + 2P$. Find the equilibrium price and quantity.')],
    a=[T(r'$100 - 2P = 20 + 2P$ gives $P = 20$, $Q = 60$.'),
       Table([['Marking', ''], [r'Setting up $Q_d = Q_s$', '4'], ['Solving', '6'], ['Total', '10']],
             spans={(0, 0): (1, 2)}, boldrows=(3,), fills={(3, -1): '#F3E3E1'}, colw=[220, 60])],
    answer=Key('final23', 1), size='mid', taught=[3, 4])

question('elasticity', [At('final23', 'Q2', 1, marks=10)],
    q=[T('The price of tea rises from Rs 40 to Rs 50 and sales fall from 1000 to 900 cups.'),
       T('Find the price elasticity of demand by the midpoint method and say whether demand is elastic.')],
    a=[Table(ELASTICITY_TABLE, firstcol_bold=True),
       T(r'$\%\Delta Q = -100/950 = -10.53\%$; $\%\Delta P = 10/45 = 22.22\%$; $e = -0.47$. Inelastic.')],
    answer=Key('final23', 1))

question('elasticity', [At('final23', 'Q3', 1, marks=10)],
    q=[T('Complete the table showing how revenue changes when price rises, for each type of demand.'),
       Table([['Demand', 'Revenue when price rises'], ['Elastic', ''], ['Inelastic', ''], ['Unit elastic', '']], colw=[150, 220])],
    a=[Table([['Demand', 'Revenue when price rises'], ['Elastic', '!Falls'], ['Inelastic', 'Rises'], ['Unit elastic', 'Unchanged']],
             colw=[150, 220], fills={(2, 1): '#E8F5E9'})],
    answer=Key('final23', 1))

question('elasticity', [At('ch4', '4.8', 1)], size='small', by='ai',
    q=[T('Explain why a fall in the price of an inelastic good lowers revenue.')],
    a=[T(r'Inelastic means $|e| < 1$: quantity rises by a smaller percentage than the price falls.'),
       T(r'Revenue $= P \times Q$, so the fall in $P$ outweighs the rise in $Q$ and revenue falls.')])

question('surplus', [At('final23', 'Q4', 1, marks=10)],
    q=[T('With the demand in Q1, find the consumer surplus at the equilibrium.')],
    a=[T(r'Choke price 50. $CS = \frac{1}{2} \times 60 \times (50 - 20) = 900$.'),
       N(r'The choke price is where $Q_d = 0$: $100 - 2P = 0$, so $P = 50$.')],
    answer=Key('final23', 1), taught=[5])
