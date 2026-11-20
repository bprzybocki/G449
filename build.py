#!/usr/bin/env python3
"""Build every file needed to certify that G449 is not 4-colorable.

Input:  G449.k21   (exact coordinates; see README.md for the format)
Output (in the directory given as the only argument, default ./work):
  base.cnf          F0: the plain 4-coloring formula of G449 (vertex and edge clauses)
  sb.dsr            DSR proof deriving the symmetry-breaking formula F' from F0
  coverage.cnf      F' plus the negations of the six case cubes (F' = F0 + the clauses sb.dsr adds)
  case1..6.cnf      a subset of F' plus the unit clauses of one case cube
  cubes.txt         the six case cubes
None of these except base.cnf needs to be trusted: the final proof is checked against base.cnf.
Only the Python standard library is used. Everything is exact integer arithmetic.
"""
import itertools, os, sys

# ---------------------------------------------------------------- exact arithmetic
# A point is (1/49) * sum_j c_j xi^j, xi = exp(i pi/21), reduced modulo Phi_42.
PHI = [1, 1, 0, -1, -1, 0, 1, 0, -1, -1, 0, 1, 1]       # Phi_42, low to high degree
N = 12
def reduce(p):
    p = list(p) + [0] * max(0, N - len(p))
    for k in range(len(p) - 1, N - 1, -1):
        c = p[k]
        if c:
            for j in range(N + 1): p[k - N + j] -= c * PHI[j]
    return p[:N]
def mul(a, b):
    r = [0] * (2 * N - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b): r[i + j] += x * y
    return reduce(r)
def conj(a):                                               # xi^j -> xi^(42-j)
    r = [0] * 42
    for j, c in enumerate(a): r[(-j) % 42] += c
    return reduce(r)

def load(path):
    rows = [l.split() for l in open(path) if l.strip()]
    tag, _, deg, den, n = rows[0]
    assert tag == "K21" and int(deg) == 12 and int(n) == len(rows) - 1
    return int(den), [list(map(int, r[:12])) for r in rows[1:]], [int(r[12]) for r in rows[1:]]

# ---------------------------------------------------------------- the six cases
# Neighbors n_0..n_6 of the center, in rotation order; the center has color 1.
# Symbols: digit = fixed color, '-' = not color 2, '.' = free.
PATTERNS = {1: "2222222", 2: "2223...", 3: "2232..-", 4: "223-2--", 5: "223--2-", 6: "232-2--"}
PERMS = [dict(zip((2, 3, 4), s)) for s in itertools.permutations((2, 3, 4))]
def matches(p, pat):
    return all(s == '.' or (s == '-' and x != 2) or (s not in '.-' and x == int(s)) for x, s in zip(p, pat))
def canon(p):
    return min(tuple(h[p[(i + r) % 7]] for i in range(7)) for r in range(7) for h in PERMS)
def admitted_patterns():
    """Patterns admitted by the cases after removing 'forbidden fillings': process the cases in the
    order c1, c2, c3, c5, c4, c6 and drop every pattern equivalent to one admitted earlier.
    Exactly one pattern per equivalence class (53 in total) is admitted."""
    seen, adm, forb = set(), {}, {}
    for c in (1, 2, 3, 5, 4, 6):
        adm[c], forb[c] = [], []
        for p in itertools.product((2, 3, 4), repeat=7):
            if not matches(p, PATTERNS[c]): continue
            if canon(p) in seen: forb[c].append(p); continue
            seen.add(canon(p)); adm[c].append(p)
    return adm, forb

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "work"
    os.makedirs(out, exist_ok=True)
    den, P, colors = load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "G449.k21"))
    n = len(P); one = [den * den] + [0] * 11

    # exact unit-distance graph
    adj = [set() for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = [x - y for x, y in zip(P[i], P[j])]
            if mul(d, conj(d)) == one: adj[i].add(j); adj[j].add(i)
    E = [(i, j) for i in range(n) for j in sorted(adj[i]) if j > i]
    tri = [(a, b, c) for a, b in E for c in sorted(adj[a] & adj[b]) if c > b]
    assert all(colors[i] != colors[j] for i, j in E) and set(colors) <= set(range(5))  # proper 5-coloring

    # rotation by 2 pi/7 = multiplication by xi^6
    q = [0] * 12; q[6] = 1
    index = {tuple(p): i for i, p in enumerate(P)}
    rho = [index[tuple(mul(p, q))] for p in P]
    assert all({rho[j] for j in adj[i]} == adj[rho[i]] for i in range(n)), "rotation is not an automorphism"
    o = next(i for i, p in enumerate(P) if not any(p))
    order = [min(adj[o])]
    for _ in range(6): order.append(rho[order[-1]])
    assert sorted(order) == sorted(adj[o]) and len(order) == 7
    assert not any(adj[u] & adj[o] for u in adj[o]), "center neighbors must be pairwise non-adjacent"
    print(f"G449: {n} vertices, {len(E)} edges, {len(tri)} triangles; proper 5-coloring checked; "
          f"center has 7 pairwise non-adjacent neighbors forming one rotation orbit")

    V = lambda v, c: 4 * v + c              # variable: vertex v (0-based, file order) has color c in 1..4
    def write_cnf(name, cls):
        with open(os.path.join(out, name), "w") as f:
            f.write(f"p cnf {4 * n} {len(cls)}\n")
            for C in cls: f.write(" ".join(map(str, C)) + " 0\n")

    F0 = [[V(v, c) for c in range(1, 5)] for v in range(n)] + \
         [[-V(i, c), -V(j, c)] for i, j in E for c in range(1, 5)]
    write_cnf("base.cnf", F0)

    dsr, Fp = [], []
    def add(clause, tops=None, pairs=()):
        s = " ".join(map(str, clause))
        if tops is not None:                # witness: pivot, literals set true, pivot, (var lit) pairs
            p = clause[0]
            s += " " + " ".join(map(str, [p] + [l for l in tops if l != p] + [p] + [x for vl in pairs for x in vl]))
        dsr.append(s + " 0"); Fp.append(clause)

    # (a) at most one color per vertex: RAT on the first literal
    for v in range(n):
        for c, d in itertools.combinations(range(1, 5), 2): add([-V(v, c), -V(v, d)])
    # (b) clique hints: in every triangle, every pair of colors occurs; two RUP steps each
    for t in tri:
        for x, y in itertools.combinations(range(1, 5), 2):
            w = [c for c in range(1, 5) if c not in (x, y)][1]
            hint = [V(u, c) for u in t for c in (x, y)]
            lemma = hint + [V(t[0], w)]
            dsr.append(" ".join(map(str, lemma)) + " 0")
            add(hint)
            dsr.append("d " + " ".join(map(str, lemma)) + " 0")
    # (c) the center has color 1: three SR steps whose witnesses swap two colors on all other vertices
    center1 = [V(o, 1), -V(o, 2), -V(o, 3), -V(o, 4)]
    def swap(a, b):
        return [(V(v, c), V(v, {a: b, b: a}[c])) for v in range(n) if v != o for c in (a, b)]
    add([V(o, 1), V(o, 3), V(o, 4)], center1, swap(1, 2))
    add([V(o, 1), V(o, 4)], center1, swap(1, 3))
    add([V(o, 1)], center1, swap(1, 4))
    # (d) block every neighbor pattern that the cases do not admit; witness = rotation x color permutation
    adm, forb = admitted_patterns()
    admitted = {p for c in adm for p in adm[c]}
    assert len(admitted) == 53 and {canon(p) for p in admitted} == {canon(p) for p in itertools.product((2, 3, 4), repeat=7)}
    rep = {}
    for p in sorted(admitted): rep.setdefault(canon(p), p)
    pos = {v: i for i, v in enumerate(order)}
    powers = [list(range(n))]
    for _ in range(6): powers.append([rho[x] for x in powers[-1]])
    nblock = 0
    for p in itertools.product((2, 3, 4), repeat=7):
        if p in admitted: continue
        R = rep[canon(p)]                                    # the admitted pattern p is repaired to
        r, h = next((r, h) for r in range(7) for h in PERMS if all(h[R[i]] == p[(i + r) % 7] for i in range(7)))
        hh, g = {1: 1, **h}, powers[r]
        clause = [-V(order[i], p[i]) for i in range(7)]
        k = next(i for i in range(7) if R[i] != p[i])
        clause = [clause[k]] + clause[:k] + clause[k + 1:]  # pivot must be satisfied by the witness
        tops, pairs = list(center1), []
        for v in range(n):
            if v == o: continue
            for c in range(1, 5):
                if v in pos: tops.append(V(v, c) if R[pos[v]] == c else -V(v, c))
                elif V(g[v], hh[c]) != V(v, c): pairs.append((V(v, c), V(g[v], hh[c])))
        add(clause, tops, pairs); nblock += 1
    with open(os.path.join(out, "sb.dsr"), "w") as f: f.write("\n".join(dsr) + "\n")

    # case cubes and formulas
    cubes = {}
    for c, pat in PATTERNS.items():
        cubes[c] = [V(o, 1)] + [(-V(v, 2) if s == '-' else V(v, int(s))) for v, s in zip(order, pat) if s != '.']
    hints = [C for C in Fp if len(C) == 6]
    for c in PATTERNS:
        blocks = [[-V(order[i], p[i]) for i in range(7)] for p in forb[c]]   # blocking clauses of F'
        write_cnf(f"case{c}.cnf", F0 + hints + blocks + [[l] for l in cubes[c]])
    with open(os.path.join(out, "cubes.txt"), "w") as f:
        for c in PATTERNS: f.write(f"case{c} " + " ".join(map(str, cubes[c])) + "\n")
    write_cnf("coverage.cnf", F0 + Fp + [[-l for l in cubes[c]] for c in PATTERNS])
    print(f"DSR proof: {len(dsr)} lines ({len(Fp)} clauses kept, {nblock} blocked patterns); "
          f"admitted patterns {len(admitted)}; forbidden fillings c2-c6: {[len(forb[c]) for c in (2, 3, 4, 5, 6)]}")

if __name__ == "__main__":
    main()
