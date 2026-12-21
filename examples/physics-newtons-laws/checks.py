"""Recompute every computed answer of this example (SKILL.md R12). Run: python checks.py"""
import math

G = 9.8


def same(a, b, tol=0.005):
    return abs(a - b) <= tol * max(1, abs(b))


# Quiz 2 Q1 and problem sheet 4 Q2: 10 N on 2 kg
A_PUSH = 10 / 2
# Quiz 2 Q2: 5 kg on a 30 degree incline, mu = 0.2 (the mass cancels)
A_INCLINE = G * (math.sin(math.radians(30)) - 0.2 * math.cos(math.radians(30)))
# Quiz 2 Q3: Atwood machine, 3 kg and 1 kg
M1, M2 = 3, 1
A_ATWOOD = (M1 - M2) * G / (M1 + M2)
T_ATWOOD = M2 * (G + A_ATWOOD)

CHECKS = {
    'a = F/m = 5 m/s^2': same(A_PUSH, 5),
    'incline: a = 3.2 m/s^2 as the key rounds it': same(round(A_INCLINE, 1), 3.2),
    'Atwood: a = 4.9 m/s^2': same(A_ATWOOD, 4.9),
    'Atwood: T = 14.7 N, the same from either mass': same(T_ATWOOD, 14.7) and same(M1 * (G - A_ATWOOD), T_ATWOOD),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
