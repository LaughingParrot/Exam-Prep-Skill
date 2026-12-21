import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import START, PASSES, CODE, QUICK_IN, QUICK_LOG, QUICK_OUT

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Sorting study slides.pdf'
OUTPUT_INDEX = 'Sorting question index.xlsx'

# ---- sources
source('mid24', 'cs_midsem_2024.pdf', 'exam', title='CS 102 Mid-Semester Examination', date='September 2024', key='cs_midsem_2024_solutions.pdf', total=20)

# ---- topics
topic('insertion', 'Insertion sort', slides=(3, 3))
topic('merge', 'Merge sort', slides=(4, 4))
topic('quick', 'Quicksort', slides=(5, 6))

# ---- the insertion-sort trace, from checks.py: the sorted prefix is shaded
TRACE = [['Pass'] + [f'a[{i}]' for i in range(len(START))], ['start'] + [str(v) for v in START]]
TRACE += [[str(p)] + [str(v) for v in row] for p, row in enumerate(PASSES, 1)]
SHADE = {(r, c): '#E0F2F1' for r in range(2, len(TRACE)) for c in range(1, r + 1)}

# ---- questions
question('insertion', [At('mid24', 'Q1', 1, marks=6)],
    q=[T('Show each pass of insertion sort on the array [5, 2, 4, 6, 1, 3].')],
    a=[Code('[2,5,4,6,1,3] [2,4,5,6,1,3] [2,4,5,6,1,3] [1,2,4,5,6,3] [1,2,3,4,5,6]'),
       AI('The same passes as a table; the shaded cells are the sorted prefix after each pass:'),
       Table(TRACE, fills=SHADE, firstcol_bold=True)],
    answer=Key('mid24', 1), by='key+ai')

question('insertion', [At('mid24', 'Q2', 1, marks=4)],
    q=[T('Write insertion sort in Python.')],
    a=[Code('def insertion_sort(a): for i in range(1, len(a)): key = a[i]; j = i - 1;\n'
            '    while j >= 0 and a[j] > key: a[j+1] = a[j]; j -= 1;  a[j+1] = key', size=12),
       N('Written on two lines the code is not valid Python (a loop cannot follow def on one line). Laid out, it runs:'),
       Code(CODE),
       AI('Layout by AI; checks.py runs this code on six arrays and it sorts them all.')],
    answer=Key('mid24', 1), by='key+ai')

question('merge', [At('mid24', 'Q3', 1, marks=5)],
    q=[T(r'Solve the recurrence $T(n) = 2T(n/2) + n$ and name an algorithm with it.')],
    a=[T(r'$O(n \log n)$ by the master theorem (case 2). Merge sort.'),
       AI(r'$a = 2$, $b = 2$, $f(n) = n = \Theta(n^{\log_2 2})$, so $T(n) = \Theta(n \log n)$.')],
    answer=Key('mid24', 1), by='key+ai')

question('quick', [At('mid24', 'Q4', 1, marks=5)], by='ai',
    q=[T('Is quicksort stable? Justify with an example.')],
    a=[T('<b>No.</b> Partitioning swaps elements that are far apart, so equal keys can change order.'),
       Columns([Code('\n'.join(['**Lomuto partition, pivot = last',
                                 'input   ' + ' '.join(f'{k}{t}' for k, t in QUICK_IN)]
                                + [f'pivot {p}: ' + ' '.join(row) for p, row in QUICK_LOG]
                                + ['output  ' + ' '.join(QUICK_OUT)]))],
               [T('Two records share the key 3: <b>3a</b> comes before <b>3b</b> in the input.'),
                T('After sorting, <b>3b</b> comes before <b>3a</b>: their order was not kept.')], split=0.5)])
