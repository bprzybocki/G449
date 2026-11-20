#!/usr/bin/env python3
"""Generate the end-to-end LSR proof that base.cnf (the 4-coloring formula of G449) is
unsatisfiable, and write it to stdout.  Nothing large is stored: every piece is streamed.

  stitch.py WORK CADICAL DSR_TRIM [SOLVER_OPTS...]

The proof consists of
  1. the symmetry-breaking proof sb.dsr, converted to LSR by dsr-trim; it derives F';
  2. for each case N = 1..6, CaDiCaL's LRAT refutation of caseN.cnf (a subset of F' plus the
     unit clauses of cube N), with every lemma L weakened to L | ~cube_N.  Its final empty clause
     becomes the clause ~cube_N.  Clause IDs are renumbered; hints to clauses of F' are mapped to
     their IDs in the proof, and hints to the cube's unit clauses are dropped (their literals are
     already true when the weakened lemma is checked);
  3. CaDiCaL's LRAT refutation of coverage.cnf (F' plus the six clauses ~cube_N), which ends with
     the empty clause.

This script is not trusted: the result is checked against base.cnf by lsr-check.
Per-formula solver statistics are appended to WORK/results.tsv; progress goes to stderr."""
import os, subprocess, sys, time

work, cadical, dsr_trim = sys.argv[1:4]
opts = sys.argv[4:]
out = sys.stdout
write = out.write

def cnf_clauses(path):
    with open(path) as f:
        return [list(map(int, l.split()[:-1])) for l in f if l.strip() and l[0] not in "cp"]

def log(msg):
    print(msg, file=sys.stderr, flush=True)

key_to_id = {}                 # sorted clause -> ID, for every live clause of F' (and ~cube_N)
id_to_key = {}

base = cnf_clauses(os.path.join(work, "base.cnf"))
for i, C in enumerate(base, 1):
    k = tuple(sorted(C)); key_to_id.setdefault(k, i); id_to_key[i] = k
next_id = len(base) + 1

def fifo(name):
    p = os.path.join(work, name)
    if os.path.exists(p): os.remove(p)
    os.mkfifo(p)
    return p

# ------------------------------------------------------------------ 1. symmetry breaking
log("   [1/3] symmetry-breaking proof (dsr-trim, DSR -> LSR)")
pipe = fifo("sb.lsr.fifo")
dsr_log = open(os.path.join(work, "dsr-trim.log"), "w")
proc = subprocess.Popen([dsr_trim, "-f", "-A", os.path.join(work, "base.cnf"),
                         os.path.join(work, "sb.dsr"), pipe], stdout=dsr_log, stderr=subprocess.STDOUT)
with open(pipe) as f:
    for line in f:
        t = line.split()
        if not t: continue
        cid = int(t[0])
        if t[1] == "d":
            for x in t[2:-1]:
                k = id_to_key.pop(int(x))
                if key_to_id.get(k) == int(x): del key_to_id[k]
        else:
            lits = []
            for x in t[1:]:
                x = int(x)
                if x == 0 or (lits and x == lits[0]): break   # end of clause / start of witness
                lits.append(x)
            k = tuple(sorted(lits)); key_to_id.setdefault(k, cid); id_to_key[cid] = k
        next_id = max(next_id, cid + 1)
        write(line)
os.remove(pipe)
if proc.wait() != 0: sys.exit("dsr-trim failed")
dsr_log.close()
if "s VALID" not in open(os.path.join(work, "dsr-trim.log")).read(): sys.exit("dsr-trim: proof not VALID")

# ------------------------------------------------------------------ 2./3. refutations
results = open(os.path.join(work, "results.tsv"), "a")

def refute(name, extra_lits):
    """Stream CaDiCaL's LRAT refutation of NAME.cnf, weakening each lemma by EXTRA_LITS.
    Returns the ID of the final (weakened) clause."""
    global next_id
    cnf = os.path.join(work, name + ".cnf")
    cls = cnf_clauses(cnf)
    extra = sorted(set(extra_lits)); extra_set = set(extra); neg_extra = {-l for l in extra}
    local = {}                                   # case-local ID -> proof ID (None = dropped hint)
    for i, C in enumerate(cls, 1):
        k = tuple(sorted(C))
        if len(C) == 1 and C[0] in neg_extra: local[i] = None         # unit clause of the cube
        elif k in key_to_id: local[i] = key_to_id[k]
        else: sys.exit(f"{name}.cnf: clause {C} is neither in the proof's formula nor a cube unit")
    n_orig = len(cls)
    pipe = fifo(name + ".lrat.fifo")
    slog = open(os.path.join(work, name + ".solver.log"), "w")
    t0 = time.time()
    proc = subprocess.Popen([cadical, *opts, "--lrat", "--binary=false", cnf, pipe],
                            stdout=slog, stderr=subprocess.STDOUT)
    final = None
    with open(pipe) as f:
        for line in f:
            t = line.split()
            if not t: continue
            if t[1] == "d":
                ids = []
                for x in t[2:-1]:
                    x = int(x)
                    if x > n_orig:
                        g = local.pop(x, None)
                        if g is not None: ids.append(g)
                if ids: write(f"{next_id - 1} d {' '.join(map(str, ids))} 0\n")
                continue
            z = t.index("0", 1)
            lits = [int(x) for x in t[1:z]]
            if any(l in extra_set for l in lits):
                sys.exit(f"{name}: lemma contains a negated cube literal (tautology after weakening)")
            hints = []
            for x in t[z + 1:-1]:
                x = int(x)
                if x < 0: sys.exit(f"{name}: RAT hint in LRAT proof (unsupported)")
                g = local[x]
                if g is not None: hints.append(g)
            seen = set(lits)
            lits += [l for l in extra if l not in seen]
            local[int(t[0])] = next_id
            write(f"{next_id} {' '.join(map(str, lits))} 0 {' '.join(map(str, hints))} 0\n")
            if len(seen) == 0: final = (next_id, tuple(sorted(lits)))
            next_id += 1
            if final: break
    proc.wait(); slog.close(); os.remove(pipe)
    wall = time.time() - t0
    s = open(os.path.join(work, name + ".solver.log")).read()
    status = next((l[2:] for l in s.splitlines() if l.startswith("s ")), "?")
    confl = next((l.split()[2] for l in s.splitlines() if l.startswith("c conflicts:")), "?")
    cpu = next((l.split()[-2] for l in s.splitlines() if "total process time since initialization" in l), "?")
    results.write(f"{name}\t{status}\t{confl}\t{cpu}\t{wall:.1f}\n"); results.flush()
    log(f"   {name}: {status}, {confl} conflicts, {cpu} s solver time, {wall:.1f} s wall")
    if status != "UNSATISFIABLE" or final is None: sys.exit(f"{name}: no refutation")
    # drop the case's remaining lemmas; keep only the final clause
    rest = [g for x, g in local.items() if x > n_orig and g is not None and g != final[0]]
    rest = sorted(set(rest))
    if rest: write(f"{next_id - 1} d {' '.join(map(str, rest))} 0\n")
    return final

cubes = {}
for l in open(os.path.join(work, "cubes.txt")):
    n, *lits = l.split(); cubes[n] = [int(x) for x in lits]
log("   [2/3] the six cases (CaDiCaL LRAT, weakened by the negated cube)")
for n in sorted(cubes):
    fid, fkey = refute(n, [-l for l in cubes[n]])
    key_to_id[fkey] = fid; id_to_key[fid] = fkey
log("   [3/3] coverage: the six cubes cover every coloring that survives symmetry breaking")
fid, fkey = refute("coverage", [])
assert fkey == ()
out.flush()
