"""Recompute every computed answer of this example (SKILL.md R12). Run: python checks.py
config.py takes the working table of the elasticity question from here."""


def same(a, b, tol=0.005):
    return abs(a - b) <= tol * max(1, abs(b))


# Q1 and book 4.3: Qd = 100 - 2P, Qs = 20 + 2P
P_EQ = (100 - 20) / (2 + 2)
Q_EQ = 100 - 2 * P_EQ

# Q2: tea from Rs 40 to Rs 50, sales from 1000 to 900 cups, midpoint method
P0, P1, Q0, Q1 = 40, 50, 1000, 900
PCT_Q = (Q1 - Q0) / ((Q0 + Q1) / 2) * 100
PCT_P = (P1 - P0) / ((P0 + P1) / 2) * 100
E = PCT_Q / PCT_P
ELASTICITY_TABLE = [['', 'Change', 'Midpoint', '% change'],
                    ['Quantity (cups)', f'{Q1 - Q0:+d}', f'{(Q0 + Q1) / 2:g}', f'{PCT_Q:.2f}%'],
                    ['Price (Rs)', f'{P1 - P0:+d}', f'{(P0 + P1) / 2:g}', f'{PCT_P:.2f}%']]

# Q4: consumer surplus at the equilibrium; the choke price is where Qd = 0
CHOKE = 100 / 2
CS = 0.5 * Q_EQ * (CHOKE - P_EQ)

CHECKS = {
    'equilibrium P = 20, Q = 60': (P_EQ, Q_EQ) == (20, 60) and Q_EQ == 20 + 2 * P_EQ,
    'midpoint %dQ = -10.53%': same(PCT_Q, -10.53),
    'midpoint %dP = 22.22%': same(PCT_P, 22.22),
    'e = -0.47: inelastic': same(round(E, 2), -0.47) and abs(E) < 1,
    'consumer surplus = 900': same(CS, 900),
}

if __name__ == '__main__':
    for name, ok in CHECKS.items():
        print('ok  ' if ok else 'FAIL', name)
    raise SystemExit(0 if all(CHECKS.values()) else 1)
