"""Recompute every computed answer of this example (SKILL.md R12). Run: python checks.py
config.py draws the insertion-sort trace, the code and the quicksort run from here, so the slides show what was run."""
import math

# ---- Q1: each pass of insertion sort on [5, 2, 4, 6, 1, 3]
START = [5, 2, 4, 6, 1, 3]


def insertion_passes(a):
    a, passes = list(a), []
    for i in range(1, len(a)):
        key, j = a[i], i - 1
        while j >= 0 and a[j] > key:
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = key
        passes.append(list(a))
    return passes


PASSES = insertion_passes(START)
KEY_PASSES = [[2, 5, 4, 6, 1, 3], [2, 4, 5, 6, 1, 3], [2, 4, 5, 6, 1, 3], [1, 2, 4, 5, 6, 3], [1, 2, 3, 4, 5, 6]]

# ---- Q2: the key's code, laid out as Python, run on test arrays
CODE = '''def insertion_sort(a):
    for i in range(1, len(a)):
        key = a[i]
        j = i - 1
        while j >= 0 and a[j] > key:
            a[j+1] = a[j]
            j -= 1
        a[j+1] = key'''


def run_code(a):
    space = {}
    exec(CODE, space)
    a = list(a)
    space['insertion_sort'](a)
    return a


# ---- Q3: T(n) = 2T(n/2) + n with T(1) = 0 is n log2 n for n a power of 2
def T(n):
    return 0 if n == 1 else 2 * T(n // 2) + n


# ---- Q4: Lomuto quicksort on records with equal keys: 3a and 3b swap places
def quicksort(a, lo=0, hi=None, log=None):
    hi = len(a) - 1 if hi is None else hi
    if lo < hi:
        pivot, i = a[hi][0], lo - 1
        for j in range(lo, hi):
            if a[j][0] <= pivot:
                i += 1
                a[i], a[j] = a[j], a[i]
        a[i + 1], a[hi] = a[hi], a[i + 1]
        if log is not None:
            log.append((pivot, [f'{k}{t}' for k, t in a]))
        quicksort(a, lo, i, log)
        quicksort(a, i + 2, hi, log)
    return a


QUICK_IN = [(3, 'a'), (3, 'b'), (1, '')]
QUICK_LOG = []
QUICK_OUT = [f'{k}{t}' for k, t in quicksort(list(QUICK_IN), log=QUICK_LOG)]

CHECKS = {
    'Q1: the key lists the five passes exactly': PASSES == KEY_PASSES,
    "Q2: the key's code sorts": all(run_code(a) == sorted(a) for a in ([5, 2, 4, 6, 1, 3], [], [1], [3, 3, 1], list(range(9, 0, -1)))),
    'Q3: T(n) = n log2 n': all(T(2 ** k) == 2 ** k * k for k in range(1, 12)),
    'Q4: quicksort puts 3b before 3a: not stable': QUICK_OUT == ['1', '3b', '3a'],
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
