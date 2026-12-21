"""Check what can be computed (SKILL.md R12): the overall equation of photosynthesis is balanced, atom for atom.
Run: python checks.py"""
import re
from collections import Counter


def atoms(side):
    """Atoms on one side of a reaction written as '6 CO2 + 6 H2O'."""
    total = Counter()
    for term in side.split('+'):
        k, formula = re.fullmatch(r'\s*(\d*)\s*(\S+)\s*', term).groups()
        for el, n in re.findall(r'([A-Z][a-z]?)(\d*)', formula):
            total[el] += int(k or 1) * int(n or 1)
    return total


LEFT, RIGHT = '6 CO2 + 6 H2O', 'C6H12O6 + 6 O2'

CHECKS = {
    'photosynthesis equation is balanced': atoms(LEFT) == atoms(RIGHT) == Counter(C=6, H=12, O=18),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
