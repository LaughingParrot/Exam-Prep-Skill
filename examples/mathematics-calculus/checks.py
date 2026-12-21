"""Recompute every computed answer of this example (SKILL.md R12). Run: python checks.py
config.py imports the tables from here, so what the slides show is what was checked."""
import math


def derivative(f, x, h=1e-6):
    return (f(x + h) - f(x - h)) / (2 * h)


def same(a, b, tol=1e-4):
    return abs(a - b) <= tol * max(1, abs(b))


def integral(f, a, b, n=1000):                       # Simpson's rule
    h = (b - a) / n
    return h / 3 * (f(a) + f(b) + sum((4 if i % 2 else 2) * f(a + i * h) for i in range(1, n)))


POINTS = [0.3, 0.7, 1.2, 2.5]

# x^3 - 3x: stationary points where 3x^2 - 3 = 0, classified by y'' = 6x
STATIONARY = [(x, x ** 3 - 3 * x, 6 * x, 'maximum' if 6 * x < 0 else 'minimum') for x in (-1, 1)]

CHECKS = {
    'final Q1: lim (1 - cos x)/x^2 = 1/2': same((1 - math.cos(1e-3)) / 1e-6, 0.5),
    'mid-term 3: lim sin(3x)/x = 3': same(math.sin(3e-6) / 1e-6, 3),
    'sin(x^2) -> 2x cos(x^2)': all(same(derivative(lambda t: math.sin(t * t), x), 2 * x * math.cos(x * x)) for x in POINTS),
    'x^2 ln x -> 2x ln x + x': all(same(derivative(lambda t: t * t * math.log(t), x), 2 * x * math.log(x) + x) for x in POINTS),
    'mid-term 4: the key 5(3x+1)^4 is a slip': not same(derivative(lambda t: (3 * t + 1) ** 5, 1), 5 * 4 ** 4),
    'mid-term 4: the right answer is 15(3x+1)^4': all(same(derivative(lambda t: (3 * t + 1) ** 5, x), 15 * (3 * x + 1) ** 4) for x in POINTS),
    'e^(3x) cos x -> e^(3x)(3 cos x - sin x)': all(same(derivative(lambda t: math.exp(3 * t) * math.cos(t), x), math.exp(3 * x) * (3 * math.cos(x) - math.sin(x))) for x in POINTS),
    'stationary points of x^3 - 3x': all(same(3 * x * x - 3, 0) for x, *_ in STATIONARY) and [r[1] for r in STATIONARY] == [2, -2],
    'x e^x dx = (x - 1) e^x': all(same(derivative(lambda t: (t - 1) * math.exp(t), x), x * math.exp(x)) for x in POINTS),
    'ln x dx = x ln x - x': all(same(derivative(lambda t: t * math.log(t) - t, x), math.log(x)) for x in POINTS),
    'integral of 2x from 0 to 3 = 9': same(integral(lambda t: 2 * t, 0, 3), 9),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
