"""Recompute every computed answer of this example (SKILL.md R12). Run: python checks.py"""
import math

HYP = math.hypot(6, 8)                       # 第1题
RIGHT = 9 ** 2 + 12 ** 2 == 15 ** 2          # 第2题
LADDER = math.sqrt(5 ** 2 - 3 ** 2)          # 第3题

CHECKS = {
    'Q1: hypotenuse of 6 and 8 is 10': HYP == 10,
    'Q2: 9, 12, 15 is a right triangle (81 + 144 = 225)': RIGHT and 9 ** 2 == 81 and 12 ** 2 == 144,
    'Q3: the top of the ladder is 4 m up': LADDER == 4,
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
