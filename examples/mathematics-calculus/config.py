import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from plan import *
from checks import STATIONARY

SLIDES = 'slides.pdf'
OUTPUT_PDF = 'Calculus I study slides.pdf'
OUTPUT_INDEX = 'Calculus I question index.xlsx'
# The top-level bookmarks are the chapters: Introduction, Limits, Derivatives (with "Chain rule" under it), Integrals, Wrap-up.

# ---- sources: identified from their content (scan_0042.pdf says nothing in its name)
source('final24', 'final_2024.pdf', 'exam', title='MATH 101 Calculus I - Final Examination', date='May 2024', key='final_2024_solutions.pdf', total=40)
source('mid23', 'midterm_2023.pdf', 'exam', title='MATH 101 Mid-Term Test', date='October 2023', key='midterm_2023_key.pdf', total=20)   # key: a handwritten scan, typed
source('tut3', 'tutorial_sheet_3.pdf', 'tutorial', title='Tutorial Sheet 3: Derivatives')          # solutions on the same page; undated
source('ex56', 'scan_0042.pdf', 'book', title='Exercises 5.6',
       unsure='file name says nothing; identified from its heading as a textbook excerpt (problems 12-13, answers below them)')

# ---- topics
topic('limits', 'Limits', slides=(3, 4))
topic('rules', 'Rules of differentiation', slides=(5, 7))
topic('stationary', 'Stationary points', anchor=7)                 # asked, but not taught in these slides
topic('parts', 'Integration by parts', slides=(8, 8))
topic('definite', 'Definite integrals', slides=(9, 9))

# ---- questions
question('limits', [At('final24', 'Q1', 1, marks=6)],
    q=[T(r'Evaluate $\lim_{x \to 0} \frac{1 - \cos x}{x^{2}}$.')],
    a=[T(r'$1 - \cos x = 2\sin^{2}(x/2)$, so the limit is $2 \cdot \frac{1}{4} = \frac{1}{2}$.'),
       AI(r'Since $\frac{2\sin^{2}(x/2)}{x^{2}} = \frac{1}{2}\left(\frac{\sin(x/2)}{x/2}\right)^{2}$ and $\frac{\sin u}{u} \to 1$, the limit is $\frac{1}{2}$.')],
    answer=Key('final24', 1), by='key+ai', hint='Turn 1 - cos x into a sine, then use the famous limit.')

question('limits', [At('mid23', '3', 1, marks=5)],
    q=[T(r'Evaluate $\lim_{x \to 0} \frac{\sin 3x}{x}$.')],
    a=[T('3'), AI(r'Put $u = 3x$: $\frac{\sin 3x}{x} = 3 \cdot \frac{\sin u}{u} \to 3 \cdot 1 = 3$.')],
    answer=Key('mid23', 1), by='key+ai')

question('rules', [At('final24', 'Q2', 1, marks=4), At('mid23', '1', 1, marks=4), At('tut3', '1', 1)],     # one task, asked three times
    q=[T(r'Differentiate $y = \sin(x^{2})$.')],
    a=[T(r'$\frac{dy}{dx} = \cos(x^{2}) \cdot 2x = 2x\cos(x^{2})$.')],
    answer=Key('final24', 1), size='small')

question('rules', [At('mid23', '2', 1, marks=6)],
    q=[T(r'State and use the product rule to differentiate $x^{2} \ln x$.')],
    a=[T(r'$2x \ln x + x$'),
       AI(r"Product rule: $(uv)' = u'v + uv'$. With $u = x^{2}$, $v = \ln x$: $2x \ln x + x^{2} \cdot \frac{1}{x} = 2x \ln x + x$.")],
    answer=Key('mid23', 1), by='key+ai')

question('rules', [At('mid23', '4', 1, marks=5)],
    q=[T(r'Find $\frac{dy}{dx}$ if $y = (3x + 1)^{5}$.')],
    a=[T(r'$5(3x + 1)^{4}$'),
       N(r'The key leaves out the inner derivative 3: by the chain rule $\frac{dy}{dx} = 5(3x+1)^{4} \cdot 3 = 15(3x+1)^{4}$.')],
    answer=Key('mid23', 1))

question('rules', [At('tut3', '2', 1)], size='mid',
    q=[T(r'Differentiate $y = e^{3x} \cos x$.')],
    a=[T(r'$e^{3x}(3\cos x - \sin x)$')],
    answer=Key('tut3', 1))

question('stationary', [At('final24', 'Q4', 1, marks=10)],
    q=[T(r'A curve is $y = x^{3} - 3x$. Find its stationary points and classify them.')],
    a=[T(r"$y' = 3x^{2} - 3 = 0$ at $x = 1, -1$. $y'' = 6x$:"),
       Table([['$x$', '$y$', "$y''$", 'Nature']] + [[f'${x}$', f'${y}$', f'${d2}$', kind] for x, y, d2, kind in STATIONARY], colw=[70, 70, 70, 120]),
       T(r'$x = 1$ minimum ($y = -2$), $x = -1$ maximum ($y = 2$).')],
    answer=Key('final24', 1), taught=[5])

question('parts', [At('final24', 'Q3', 1, marks=10), At('ex56', '12', 1)],    # the same integral, in the exam and in the book
    q=[T(r'Find $\int x e^{x}\,dx$.')],
    a=[T(r'$u = x$, $dv = e^{x}\,dx$: $x e^{x} - e^{x} + C$.')],
    answer=Key('final24', 1), size='mid')

question('parts', [At('ex56', '13', 1)], size='small',
    q=[T(r'Find $\int \ln x\,dx$.')],
    a=[T(r'$x \ln x - x + C$')],
    answer=Key('ex56', 1))

question('definite', [At('final24', 'Q5', 1, marks=10)],
    q=[T(r'Evaluate $\int_{0}^{3} 2x\,dx$.')],
    a=[T(r'$\left[x^{2}\right]_{0}^{3} = 9$.')],
    answer=Key('final24', 1))

# ---- notes on original slides (gap test, SKILL.md R10)
annotate(7, 'Multiply by the derivative of the inner one', r'e.g. $(3x+1)^{5} \rightarrow 5(3x+1)^{4} \cdot 3$')
annotate(4, 'Proved with the squeeze theorem', 'Half-angle identity', idea_only=True, title='from 1 − cos x to a sine',
         idea=[T(r'$1 - \cos x = 2\sin^{2}\frac{x}{2}$'),
               T(r'so $\frac{1 - \cos x}{x^{2}} = \frac{1}{2}\left(\frac{\sin(x/2)}{x/2}\right)^{2} \rightarrow \frac{1}{2}$'),
               B(r'Scaled form of the famous limit: $\lim_{x \to 0} \frac{\sin kx}{x} = k$')])

retag(2, 2, 'SKIP')          # the course outline is administration
