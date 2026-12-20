"""Small solvers used to check and draw operating-systems answers (elements_os.py, helpers.py)."""

FAR = 10 ** 9


def replace(refs, n, alg):
    """Page replacement with n frames; alg is 'FIFO', 'LRU', 'MRU' or 'OPT'.
    Returns (fault count, [(page, frames after it, fault?)] per reference)."""
    frames, loaded, used, hist, faults = [], {}, {}, [], 0
    for t, p in enumerate(refs):
        hit = p in frames
        if not hit:
            faults += 1
            if len(frames) < n:
                frames.append(p)
            else:
                if alg == 'FIFO':
                    victim = min(frames, key=lambda q: loaded[q])
                elif alg == 'LRU':
                    victim = min(frames, key=lambda q: used[q])
                elif alg == 'MRU':
                    victim = max(frames, key=lambda q: used[q])
                else:                                       # OPT: used furthest in the future (ties: oldest)
                    def next_use(q):
                        return next((k for k in range(t + 1, len(refs)) if refs[k] == q), FAR)
                    victim = max(frames, key=lambda q: (next_use(q), -loaded[q]))
                frames[frames.index(victim)] = p
            loaded[p] = t
        used[p] = t
        hist.append((p, list(frames), not hit))
    return faults, hist


def moves(start, seq):
    """Disk head movements [(from, to, distance)] visiting seq in order."""
    stops = [start] + list(seq)
    return [(a, b, abs(a - b)) for a, b in zip(stops, stops[1:])]


def buddy(total, ops):
    """Buddy system. ops: ('req', name, size) or ('rel', name), sizes in K.
    Returns [(label, [(block size, owner or '', used?)])] after each operation."""
    blocks = [[0, total, None]]                             # [start, size, owner]

    def power_of_two(x):
        p = 1
        while p < x:
            p *= 2
        return p

    def state():
        return [(b[1], b[2] or '', b[2] is not None) for b in blocks]

    out = []
    for op in ops:
        if op[0] == 'req':
            _, name, size = op
            want = power_of_two(size)
            b = min((b for b in blocks if b[2] is None and b[1] >= want), key=lambda b: (b[1], b[0]))
            while b[1] > want:                              # split until the block fits
                half, i = b[1] // 2, blocks.index(b)
                first, second = [b[0], half, None], [b[0] + half, half, None]
                blocks[i:i + 1] = [first, second]
                b = first
            b[2] = name
            out.append((f'Req {name} ({size}K)', state()))
        else:
            _, name = op
            for b in blocks:
                if b[2] == name:
                    b[2] = None
            merged = True
            while merged:                                   # merge free buddies
                merged = False
                for i in range(len(blocks) - 1):
                    a, b = blocks[i], blocks[i + 1]
                    if a[2] is None and b[2] is None and a[1] == b[1] and a[0] % (2 * a[1]) == 0:
                        blocks[i:i + 2] = [[a[0], a[1] * 2, None]]
                        merged = True
                        break
            out.append((f'Rel {name}', state()))
    return out


def raid_dp_peel(eqs, unknown):
    """Recover lost strips one at a time. eqs: {name: strips whose XOR is 0 (parity strip included)}.
    Returns ([(equation, recovered strip, the other strips)], strips still unknown)."""
    unknown, steps = set(unknown), []
    while unknown:
        for name, strips in eqs.items():
            missing = [s for s in strips if s in unknown]
            if len(missing) == 1:
                x = missing[0]
                steps.append((name, x, [s for s in strips if s != x]))
                unknown.discard(x)
                break
        else:
            break
    return steps, unknown
