"""Set Cover Blitz: exact minimum cover size for a batch of instances.

The named mechanism is beam-then-prove.  A greedy dive alone usually
lands one or two sets above the optimum, and a branch-and-bound proof
run from that loose upper bound explores far more nodes than the same
proof run from the optimum itself, because every pruning rule below is
parameterised by the remaining budget.  So the solver first spends a
bounded beam search (width 32, states scored by uncovered count with a
penalty for still-uncovered hard elements) to pull the upper bound down
to, or near, the optimum, and only then proves optimality.

Elements are renumbered by increasing weighted degree (the sum of the
sizes of the sets containing the element), so the lowest set bit of an
uncovered mask is always a hard element to branch on, and a greedy
packing bound is a short loop over lowest bits.  The proof is a
depth-first branch and bound on that element with three prunes: a
prefix-sum bound from the largest set sizes, the packing bound, and a
minimum-gain filter (a branch set must cover enough new elements that
the remaining budget could still finish the job).  A memo table records
the shallowest depth at which each uncovered mask was reached.
"""
import os
from bisect import bisect_left
from itertools import accumulate

BEAM_W = 32


def solve_case(U, sets):
    """Minimum cover size for one instance, or -1 if uncoverable.

    sets is a list of element lists.  Returns an int.
    """
    wdeg = [0] * U
    for elems in sets:
        k = len(elems)
        for e in elems:
            wdeg[e] += k
    if 0 in wdeg:
        return -1
    order = sorted(range(U), key=wdeg.__getitem__)
    bitpos = [0] * U
    for idx, e in enumerate(order):
        bitpos[e] = 1 << idx
    masks = [sum(map(bitpos.__getitem__, elems)) for elems in sets]
    masks = list(set(masks))
    if 0 in masks:
        masks.remove(0)
    masks.sort(key=int.bit_count, reverse=True)
    # Keep only maximal sets: a set contained in another is never needed.
    kept = []
    for m in masks:
        for other in kept:
            if m & ~other == 0:
                break
        else:
            kept.append(m)
    masks = kept
    elem = [[] for _ in range(U)]
    neigh = [0] * U
    for m in masks:
        mm = m
        while mm:
            b = mm & -mm
            e = b.bit_length() - 1
            mm ^= b
            elem[e].append(m)
            neigh[e] |= m
    pref = list(accumulate([m.bit_count() for m in masks]))
    lb_table = [0] * (U + 1)
    for pc in range(1, U + 1):
        lb_table[pc] = bisect_left(pref, pc) + 1
    full = (1 << U) - 1

    # Greedy dive: always cover the hardest uncovered element with the
    # set that gains the most.
    unc = full
    ub = 0
    while unc:
        be = (unc & -unc).bit_length() - 1
        bestm = 0
        bestg = -1
        for m in elem[be]:
            g = (m & unc).bit_count()
            if g > bestg:
                bestg = g
                bestm = m
        unc &= ~bestm
        ub += 1

    # Root lower bound: largest-set prefix sums and a greedy packing of
    # pairwise incompatible elements.
    rem = full
    pack = 0
    while rem:
        e = (rem & -rem).bit_length() - 1
        pack += 1
        rem &= ~neigh[e]
    lb0 = lb_table[U]
    if pack > lb0:
        lb0 = pack
    if lb0 >= ub:
        return ub

    # Beam search for a better cover than the dive found.  States are
    # uncovered masks; the score penalises leaving hard (low-numbered)
    # elements uncovered.
    lowmask = (1 << (U // 2)) - 1
    states = [full]
    for d in range(1, ub):
        children = []
        seen = set()
        remaining = ub - 1 - d
        found = False
        for unc in states:
            be = (unc & -unc).bit_length() - 1
            for m in elem[be]:
                child = unc & ~m
                if not child:
                    ub = d
                    found = True
                    break
                if child in seen:
                    continue
                seen.add(child)
                pc = child.bit_count()
                if lb_table[pc] > remaining:
                    continue
                children.append((pc * 4 + (child & lowmask).bit_count(), child))
            if found:
                break
        if found or not children:
            break
        children.sort()
        states = [c for _, c in children[:BEAM_W]]
    if lb0 >= ub:
        return ub

    # Branch-and-bound proof that no cover smaller than ub exists (and
    # a search for one if the beam bound was not optimal).
    best = ub
    memo = {}
    # pref_need[need] is the most elements need-1 further sets could
    # cover, so a branch set must gain more than pc - pref_need[need].
    pref_need = [0, 0, 0] + pref

    def search(unc, depth, pc, elem=elem, neigh=neigh,
               lb_table=lb_table, pref_need=pref_need, memo=memo):
        nonlocal best
        if not unc:
            if depth < best:
                best = depth
            return
        lb = lb_table[pc]
        if depth + lb >= best:
            return
        need = best - depth
        rem = unc
        cnt = 0
        while rem:
            e = (rem & -rem).bit_length() - 1
            cnt += 1
            if cnt >= need:
                return
            rem &= ~neigh[e]
        prev = memo.get(unc)
        if prev is not None and prev <= depth:
            return
        memo[unc] = depth
        be = (unc & -unc).bit_length() - 1
        min_gain = pc - pref_need[need]
        if min_gain < 1:
            min_gain = 1
        for m in elem[be]:
            gain = m & unc
            g = gain.bit_count()
            if g >= min_gain:
                search(unc ^ gain, depth + 1, pc - g)
                if depth + lb >= best:
                    return

    search(full, 0, U)
    return best


def solve(data):
    """data: list of ints.  Returns list of answers."""
    i = 1
    out = []
    for _ in range(data[0]):
        U = data[i]
        M = data[i + 1]
        i += 2
        sets = []
        for _ in range(M):
            k = data[i]
            i += 1
            sets.append(data[i:i + k])
            i += k
        out.append(solve_case(U, sets))
    return out


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        name = [f for f in os.listdir(in_dir) if f.endswith(".in")][0]
    except (OSError, IndexError):
        import sys
        data = list(map(int, sys.stdin.buffer.read().split()))
        if data:
            sys.stdout.write("\n".join(map(str, solve(data))) + "\n")
        return
    with open(os.path.join(in_dir, name), "rb") as fh:
        data = list(map(int, fh.read().split()))
    answers = solve(data)
    with open(os.path.join(out_dir, name[:-2] + "out"), "w") as fh:
        fh.write("\n".join(map(str, answers)) + "\n")


if __name__ == "__main__":
    main()
