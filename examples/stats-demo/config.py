"""Demo CONFIG for the Exam Prep Skill.

Everything here is synthetic: a 13-slide 'Probability & Statistics' deck (make_demo_slides.py) and two made-up
past papers. Normally Claude writes this file for you after reading your slides, papers and answer keys.
Every number on the solution slides is computed below, not typed in.

Build:
    python3 make_demo_slides.py demo_slides.pdf
    python3 ../../skills/exam-prep-slides/scripts/assemble.py config.py out
    python3 ../../skills/exam-prep-slides/scripts/build_index.py config.py out
"""
import os, sys
from math import comb, exp, factorial, sqrt, erf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'skills', 'exam-prep-slides', 'scripts'))
from helpers import *  # noqa: F401,F403  T Q B Hd N AI add U + element classes
from render import register_template, HexColor

SLIDES = os.path.join(HERE, 'demo_slides.pdf')
OUT_NAME = 'Stats slides with practice (demo).pdf'
INDEX_NAME = 'Stats question index (demo).xlsx'

# The deck's look, measured with inspect_slides.py --style: left-aligned bold teal title, amber underline, teal side bar.
register_template('teal', top=125, font='Sans', tfont='Sans-B', tsize=32, tcolor=HexColor('#0F766E'), talign='l', ty=59,
                  bullet='●', bcolor=HexColor('#0F766E'), accent=HexColor('#0F766E'),
                  rects=[(0, 448, 12, 92, '#0F766E'), (40, 442, 80, 4, '#F59E0B')])

ORDER = ['2025 Endsem', '2024 Midsem']                       # newest first
PAPERS = {
    '2025 Endsem': dict(date='02-12-2025', qfile='2025_endsem.pdf', kfile='2025_endsem_key.pdf', weight=3),
    '2024 Midsem': dict(date='08-03-2024', qfile='2024_midsem.pdf', kfile='2024_midsem_key.pdf', weight=1),
}
TOPICS = {
    'bayes':  dict(bm='Probability_Basics', name="Bayes' Theorem", slides='pp. 4-5', anchor=5),
    'dists':  dict(bm='Random_Variables', name='Discrete Distributions', slides='pp. 7-9', anchor=9),
    'ztest':  dict(bm='Hypothesis_Testing', name='z-test', slides='pp. 11-12', anchor=12),
}
TPL = {5: 'teal', 9: 'teal', 12: 'teal'}
RANGES = [(1, 2, 'X'), (3, 3, 'S'), (4, 5, 'K'), (6, 6, 'S'), (7, 9, 'K'), (10, 10, 'S'), (11, 12, 'K'), (13, 13, 'X')]
VIDEOS = {'ztest': 'https://www.youtube.com/results?search_query=one+sample+z+test+explained'}
THIN = {'ztest'}

def f4(x): return f'{x:.4f}'

# --- 2025 Endsem ---------------------------------------------------------------------------------------------
P = '2025 Endsem'
prev, sens, fpr = 0.01, 0.99, 0.05
tp, fp = prev * sens, (1 - prev) * fpr
add(P, 'Q2', 6, 'bayes', 1, [2],
    [Q(f'A disease affects {prev:.0%} of people. A test detects it {sens:.0%} of the time and gives a false positive '
       f'{fpr:.0%} of the time. A random person tests positive. What is the probability they have the disease?')],
    [Table([['', 'Test +', 'Test −', 'Total'],
            ['Disease', f4(tp), f4(prev - tp), f4(prev)],
            ['No disease', f4(fp), f4(1 - prev - fp), f4(1 - prev)],
            ['Total', f4(tp + fp), f4(1 - tp - fp), '1']], size=14, title='Joint probabilities', fills={(1, 1): '#CCFBF1'}),
     T(f'P(D | +) = P(D and +) / P(+) = {f4(tp)} / {f4(tp + fp)} = <b>{tp / (tp + fp):.3f}</b>'),
     N('Base-rate fallacy: most positives come from the large healthy group.')],
    hint='Build the 2×2 table of joint probabilities first.')
n, p = 5, 0.3
pmf = [comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(n + 1)]
add(P, 'Q4(a)', 4, 'dists', 2, [3],
    [Q(f'X ~ Binomial(n = {n}, p = {p}). Find P(X = 2) and P(X ≥ 1).')],
    [Table([['k'] + [str(k) for k in range(n + 1)], ['P(X = k)'] + [f4(v) for v in pmf]], size=13,
           fills={(1, 3): '#CCFBF1'}, title='Probability mass function'),
     T(f'P(X = 2) = C(5,2)(0.3)²(0.7)³ = <b>{f4(pmf[2])}</b>'),
     T(f'P(X ≥ 1) = 1 − (0.7)⁵ = <b>{f4(1 - pmf[0])}</b>')])
xbar, mu0, sigma, m = 52.0, 50.0, 6.0, 36
z = (xbar - mu0) / (sigma / sqrt(m)); pval = 2 * (1 - 0.5 * (1 + erf(z / sqrt(2))))
add(P, 'Q6', 8, 'ztest', 3, [],
    [Q(f'A sample of n = {m} has mean {xbar:g}. The population SD is σ = {sigma:g}. '
       f'Test H₀: μ = {mu0:g} against H₁: μ ≠ {mu0:g} at α = 0.05.')],
    [Code(f'z = (mean − μ₀) / (σ / √n)\n  = ({xbar:g} − {mu0:g}) / ({sigma:g} / √{m})\n  = {z:.2f}', size=14),
     T(f'|z| = {z:.2f} > 1.96, two-sided p-value = {pval:.4f} < 0.05.'),
     T('<b>Reject H₀</b>: the mean differs from 50 at the 5% level.')],
    ai=True)

# --- 2024 Midsem ---------------------------------------------------------------------------------------------
P = '2024 Midsem'
ev = sum(range(1, 7)) / 6; var = sum(k * k for k in range(1, 7)) / 6 - ev ** 2
add(P, 'Q1', 3, 'dists', 1, [1],
    [Q('A fair six-sided die is rolled once. Find E[X] and Var(X).')],
    [T(f'E[X] = (1 + 2 + … + 6) / 6 = <b>{ev:g}</b>'),
     T(f'E[X²] = (1 + 4 + … + 36) / 6 = {sum(k * k for k in range(1, 7)) / 6:.4f}'),
     AI(f'Var(X) = E[X²] − E[X]² = <b>{var:.4f}</b> (= 35/12)')], ai='part')
lam = 3
pois = [exp(-lam) * lam ** k / factorial(k) for k in range(2)]
add(P, 'Q3', 5, 'dists', 2, [2],
    [Q(f'Calls arrive at a help desk at an average of {lam} per minute (Poisson). Find the probability of at most one call in a minute.')],
    [T(f'P(X ≤ 1) = e^(−3)(1 + 3) = 4e^(−3) = <b>{f4(sum(pois))}</b>'),
     N('The key writes 0.199; that is the same value rounded to 3 places.')])
add(P, 'Q5', 4, 'bayes', 3, [3],
    [Q('Two fair coins are tossed. Given that at least one is heads, find the probability that both are heads.')],
    [T('Sample space given the condition: {HH, HT, TH}.'), T('P(both H | at least one H) = (1/4) / (3/4) = <b>1/3</b>')])
