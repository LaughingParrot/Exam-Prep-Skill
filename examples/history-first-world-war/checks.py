"""Check what can be checked in an essay paper (SKILL.md R12): the marking table adds up to the question's marks, and the timeline
drawn for the July Crisis is in date order. config.py draws both from here. Run: python checks.py"""
from datetime import date

SCHEME_Q1 = [('Agree: alliances turned a Balkan crisis into a continental war', 5),
             ('Disagree: alliances were defensive; Italy stayed out in 1914', 5),
             ('Other causes: militarism, imperial rivalry, nationalism', 5),
             ('Judgement', 10)]

# The marking scheme's events for Q2, in its order, with the first day of each (1914)
JULY_CRISIS = [('28 June', 'assassination', date(1914, 6, 28)),
               ('5-6 July', '"blank cheque"', date(1914, 7, 5)),
               ('23 July', 'ultimatum', date(1914, 7, 23)),
               ('28 July', 'war on Serbia', date(1914, 7, 28)),
               ('30 July', 'Russian mobilisation', date(1914, 7, 30)),
               ('1-4 August', 'German declarations and Belgium', date(1914, 8, 1)),
               ('4 August', 'Britain enters', date(1914, 8, 4))]

CHECKS = {
    'Q1 marking scheme adds up to 25': sum(m for _, m in SCHEME_Q1) == 25,
    'Q2 events are in date order': [d for *_, d in JULY_CRISIS] == sorted(d for *_, d in JULY_CRISIS),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
