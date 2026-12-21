"""Vérifier ce qui peut l'être (SKILL.md R12) : la chronologie de la question 2 est dans l'ordre des dates. Run: python checks.py"""
from datetime import date, timedelta

CHRONOLOGIE = [('5 mai 1789', 'Ouverture des États généraux', date(1789, 5, 5)),
               ('20 juin 1789', 'Serment du Jeu de paume', date(1789, 6, 20)),
               ('14 juillet 1789', 'Prise de la Bastille', date(1789, 7, 14)),
               ('26 août 1789', 'Déclaration des droits', date(1789, 8, 26))]

CHECKS = {
    'Q2 : les événements sont dans l\'ordre chronologique': [d for *_, d in CHRONOLOGIE] == sorted(d for *_, d in CHRONOLOGIE),
    # the year II began on 22 September 1793; thermidor is its 11th month of 30 days
    '9 thermidor an II = 27 juillet 1794': date(1793, 9, 22) + timedelta(days=10 * 30 + 9 - 1) == date(1794, 7, 27),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
