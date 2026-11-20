# G449 is a 5-chromatic unit-distance graph

This folder contains a script to verify that the unit-distance graph G449 (449 vertices,
2198 edges) has no proper 4-coloring. `G449.k21` also contains a proper 5-coloring, so its
chromatic number is 5.

```
./verify.sh
```

The only requirements are a C and a C++ compiler, `make`, and `python3`. `verify.sh`
builds CaDiCaL, `dsr-trim` and `lsr-check` from the sources in `tools/`, generates a
single LSR proof that the 4-coloring formula of G449 is unsatisfiable, and checks it with
`lsr-check`. The script stops with an error if any step fails and ends by printing the
solver statistics (also written to `work/results.tsv`).

## Files

| File | Content |
|---|---|
| `G449.k21` | the graph: exact coordinates and a proper 5-coloring |
| `G449.s6` | the abstract graph in sparse6 format (not used by the verification); vertex `i` is the `i`th coordinate row of `G449.k21`, counted from 0 |
| `build.py` | builds the formulas and the symmetry-breaking proof from `G449.k21` |
| `stitch.py` | runs the solvers and stitches their proofs into one LSR proof, written to stdout |
| `verify.sh` | builds the tools, runs `build.py`, pipes `stitch.py` into `lsr-check` |
| `tools/` | unmodified sources of CaDiCaL 3.0.1 and dsr-trim |

### Coordinate format

The first line of `G449.k21` is `K21 42 12 49 449`. Each further line has twelve integers
`c0 … c11` and a color in `0 … 4`, and represents the complex point
`z = (c0 + c1 ξ + … + c11 ξ^11) / 49` with `ξ = exp(iπ/21)`, i.e. the point `(Re z, Im z)`
of the plane. Arithmetic is done exactly in `Z[ξ]`, reduced modulo
`Φ42(X) = X^12 + X^11 − X^9 − X^8 + X^6 − X^4 − X^3 + X + 1`; complex conjugation sends
`ξ` to `ξ^41`. Two points are adjacent exactly when their difference `d` satisfies
`d · conj(d) = 1`.

## What is checked

Variable `4v + c` (vertex `v` in file order, counted from 0; color `c` ∈ {1, 2, 3, 4})
means "vertex `v` has color `c`". `build.py` computes the edges with exact arithmetic,
checks the 5-coloring in `G449.k21`, and writes `base.cnf`: one clause per vertex (it gets
some color) and four per edge (its ends do not share a color). Every proper 4-coloring of
G449 would yield a satisfying assignment to `base.cnf`.

`lsr-check` verifies an LSR proof that derives the empty clause from `base.cnf`, which
certifies that G449 is not 4-colorable.
