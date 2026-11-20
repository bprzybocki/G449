#!/usr/bin/env bash
# Certify that G449 is not 4-colorable.  See README.md.
#   Requires: a C and C++ compiler, make, python3.  All other tools are built from tools/.
#   WORK : working directory (default ./work).  The proof is streamed and never stored.
set -euo pipefail
cd "$(dirname "$0")"
# keep macOS from sleeping during the run (sleep pauses the solver)
if command -v caffeinate >/dev/null && [ -z "${CAFFEINATED:-}" ]; then
  CAFFEINATED=1 exec caffeinate -i "$(pwd)/$(basename "$0")" "$@"
fi
WORK=${WORK:-work}
SOLVER_OPTS="--forcephase --scorefactor=950 --sat"
mkdir -p "$WORK"
BIN="$(cd "$WORK" && pwd)/bin"

echo "== 1. build the tools from tools/"
if [ ! -x "$BIN/cadical" ] || [ ! -x "$BIN/dsr-trim" ] || [ ! -x "$BIN/lsr-check" ]; then
  rm -rf "$WORK/src"; mkdir -p "$WORK/src" "$BIN"
  tar xzf tools/cadical-rel-3.0.1.tar.gz -C "$WORK/src"
  tar xzf tools/dsr-trim-7aaed39.tar.gz -C "$WORK/src"
  ( cd "$WORK/src/cadical-rel-3.0.1" && ./configure > ../cadical-build.log 2>&1 && make -j4 >> ../cadical-build.log 2>&1 ) \
    || { echo "building CaDiCaL failed; see $WORK/src/cadical-build.log"; exit 1; }
  ( cd "$WORK/src/dsr-trim-7aaed39" && make > ../dsr-trim-build.log 2>&1 ) \
    || { echo "building dsr-trim failed; see $WORK/src/dsr-trim-build.log"; exit 1; }
  cp "$WORK/src/cadical-rel-3.0.1/build/cadical" "$WORK/src/dsr-trim-7aaed39/bin/dsr-trim" \
     "$WORK/src/dsr-trim-7aaed39/bin/lsr-check" "$BIN/"
fi
echo "   CaDiCaL $("$BIN/cadical" --version), dsr-trim and lsr-check built in $WORK/bin"

echo "== 2. build the formulas and the symmetry-breaking proof"
python3 build.py "$WORK"

echo "== 3. generate the end-to-end LSR proof and check it with lsr-check (streamed, not stored)"
printf "formula\tsolver\tconflicts\tsolver_time_s\twall_s\n" > "$WORK/results.tsv"
t0=$(date +%s)
set +e
python3 stitch.py "$WORK" "$BIN/cadical" "$BIN/dsr-trim" $SOLVER_OPTS \
  | "$BIN/lsr-check" -s "$WORK/base.cnf" > "$WORK/lsr-check.log" 2>&1
codes=("${PIPESTATUS[@]}")
set -e
t1=$(date +%s)
grep -E '^(s |c Proof checking)' "$WORK/lsr-check.log" | sed 's/^/   lsr-check: /'
[ "${codes[0]}" -eq 0 ] || { echo "proof generation failed"; exit 1; }
grep -q '^s VERIFIED UNSAT' "$WORK/lsr-check.log" || { echo "lsr-check did not verify the proof"; exit 1; }

echo "== summary"
column -t -s $'\t' "$WORK/results.tsv"
awk -F'\t' 'NR>1 && $1 ~ /^case/ {c+=$3; t+=$4} END {printf "cases: %d conflicts, %.1f s solver time in total\n", c, t}' "$WORK/results.tsv"
echo "total wall-clock time of step 3: $((t1 - t0)) s"
echo "G449 is not 4-colorable: lsr-check verified a single LSR proof that $WORK/base.cnf is unsatisfiable."
