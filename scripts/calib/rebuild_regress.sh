#!/bin/bash
# Rebuild Mach-V (build-calib) after a model change, then run the regression.
# Usage: rebuild_regress.sh <result-name> [extra calib_* targets]
# Writes results/<result-name> and prints it next to the previous result
# (or results/etiss_regress_U.txt when there is none).
set -e
D=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$D/../.." && pwd)
mkdir -p "$D/results"
PREV=$(ls -t "$D"/results/regress_*.txt 2>/dev/null | head -1)
PREV=${PREV:-$D/results/etiss_regress_U.txt}
"$ROOT/scripts/setup/build_machv.sh" > "$D/results/rebuild_last.log" 2>&1 \
  || { grep -m5 -iE 'error|FAILED' "$D/results/rebuild_last.log"; exit 1; }
python3 "$D/regress.py" "${@:2}" > "$D/results/$1"
echo "previous: $(basename "$PREV")"
paste <(cut -c1-60 "$PREV") <(cut -c27-60 "$D/results/$1")
