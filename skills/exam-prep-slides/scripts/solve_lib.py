def replace(refs, n, alg):
    fr = []; ins = {}; last = {}; hist = []; faults = 0
    for t, p in enumerate(refs):
        hit = p in fr
        if not hit:
            faults += 1
            if len(fr) < n: fr.append(p)
            else:
                if alg == 'FIFO': v = min(fr, key=lambda q: ins[q])
                elif alg == 'LRU': v = min(fr, key=lambda q: last[q])
                elif alg == 'MRU': v = max(fr, key=lambda q: last[q])
                else:
                    def nxt(q):
                        for k in range(t + 1, len(refs)):
                            if refs[k] == q: return k
                        return 10 ** 9
                    v = max(fr, key=lambda q: (nxt(q), -ins[q]))
                fr[fr.index(v)] = p
            ins[p] = t
        last[p] = t
        hist.append((p, list(fr), not hit))
    return faults, hist

def moves(start, seq):
    s = [start] + list(seq); return [(a, b, abs(a - b)) for a, b in zip(s, s[1:])]

def buddy(total, ops):
    """ops: list of ('req',name,size) / ('rel',name). Returns list of (label, blocks)."""
    blocks = [[0, total, None]]  # start,size,owner
    out = []
    def need(x):
        p = 1
        while p < x: p *= 2
        return p
    for op in ops:
        if op[0] == 'req':
            _, name, size = op; want = need(size)
            cand = sorted([b for b in blocks if b[2] is None and b[1] >= want], key=lambda b: (b[1], b[0]))
            b = cand[0]
            while b[1] > want:
                half = b[1] // 2; i = blocks.index(b)
                b1 = [b[0], half, None]; b2 = [b[0] + half, half, None]
                blocks[i:i + 1] = [b1, b2]; b = b1
            b[2] = name; out.append((f'Req {name} ({size}K)', [(x[1], x[2] or '', x[2] is not None) for x in blocks]))
        else:
            _, name = op
            for b in blocks:
                if b[2] == name: b[2] = None
            merged = True
            while merged:
                merged = False
                for i in range(len(blocks) - 1):
                    a, b = blocks[i], blocks[i + 1]
                    if a[2] is None and b[2] is None and a[1] == b[1] and a[0] % (2 * a[1]) == 0:
                        blocks[i:i + 2] = [[a[0], a[1] * 2, None]]; merged = True; break
            out.append((f'Rel {name}', [(x[1], x[2] or '', x[2] is not None) for x in blocks]))
    return out

def raid_dp_peel(eqs, unknown):
    """eqs: dict name -> list of strips (XOR = 0 including parity strip). Returns ordered steps."""
    known = set(); steps = []; unk = set(unknown)
    while unk:
        prog = False
        for nm, strips in eqs.items():
            u = [s for s in strips if s in unk]
            if len(u) == 1:
                x = u[0]; others = [s for s in strips if s != x]
                steps.append((nm, x, others)); unk.discard(x); prog = True; break
        if not prog: break
    return steps, unk
