"""Generate a small synthetic 'Probability & Statistics' lecture deck with bookmarks, used by the demo.
Everything in it is made up for this example.
usage: python3 make_demo_slides.py OUT.pdf"""
import os, sys
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from pypdf import PdfReader, PdfWriter

W, H = 720, 540
TEAL, INK, SUN = HexColor('#0F766E'), HexColor('#1F2937'), HexColor('#F59E0B')
SLIDES = [  # (title, bullets, bookmark or None)
    ('Probability & Statistics', ['Demo lecture deck', 'Made up for the Exam Prep Skill demo'], 'Introduction'),
    ('Course Plan', ['Weekly quizzes', 'Midsem and endsem', 'Office hours on request'], None),
    ('Sample Spaces and Events', ['Outcomes, events, axioms', 'Addition rule'], 'Probability_Basics'),
    ('Conditional Probability', ['P(A | B) = P(A and B) / P(B)', 'Multiplication rule', 'Independence'], None),
    ("Bayes' Theorem", ['Total probability', 'Posterior = likelihood x prior / evidence', 'Base-rate fallacy'], None),
    ('Random Variables', ['Discrete vs continuous', 'PMF, PDF, CDF'], 'Random_Variables'),
    ('Expectation and Variance', ['E[X] = sum of x p(x)', 'Var(X) = E[X^2] - E[X]^2'], None),
    ('Binomial Distribution', ['n independent trials, success prob. p', 'P(X = k) = C(n,k) p^k (1-p)^(n-k)'], None),
    ('Poisson Distribution', ['Counts in a fixed interval', 'P(X = k) = e^(-lambda) lambda^k / k!'], None),
    ('Hypothesis Testing', ['Null and alternative', 'Type I and Type II errors'], 'Hypothesis_Testing'),
    ('The z-test', ['Known sigma, large n', 'z = (x-bar - mu0) / (sigma / sqrt n)'], None),
    ('p-values', ['Probability of data this extreme under H0', 'Reject H0 when p < alpha'], None),
    ('Summary', ['Recap of the lecture'], None),
]
c = canvas.Canvas('_tmp.pdf', pagesize=(W, H))
for t, bullets, _ in SLIDES:
    c.setFillColor(TEAL); c.rect(0, H - 92, 12, 92, stroke=0, fill=1)
    c.setFillColor(SUN); c.rect(40, H - 98, 80, 4, stroke=0, fill=1)
    c.setFillColor(TEAL); c.setFont('Helvetica-Bold', 32); c.drawString(40, H - 70, t)
    c.setFillColor(INK); c.setFont('Helvetica', 22); y = H - 160
    for b in bullets:
        c.setFillColor(TEAL); c.circle(52, y + 7, 4, stroke=0, fill=1)
        c.setFillColor(INK); c.drawString(68, y, b); y -= 46
    c.setFillColor(HexColor('#6B7280')); c.setFont('Helvetica', 10); c.drawString(40, 20, 'STAT 101 - demo deck')
    c.showPage()
c.save()
r = PdfReader('_tmp.pdf'); w = PdfWriter()
for p in r.pages: w.add_page(p)
for i, (_, _, bm) in enumerate(SLIDES):
    if bm: w.add_outline_item(bm, i)
with open(sys.argv[1], 'wb') as fh: w.write(fh)
os.remove('_tmp.pdf')
