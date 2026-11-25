#!/usr/bin/env bash
# Full pipeline. Expects data/RGBT234_ALL.pkl and data/results/<tracker>/ in place.
set -euo pipefail

WORK=${WORK:-work}
OUT=${OUT:-out}

python prepare_real_data.py --pkl data/RGBT234_ALL.pkl --res data/results --out "$WORK"
python anatomy.py      --work "$WORK"
python boxfeat.py      --work "$WORK" --stride 6 --epochs 700
python strat_eval.py   --work "$WORK"
python loto_eval.py    --work "$WORK"            # optional: leave-one-tracker-out, Table 3c
python make_anatomy_figures.py --anatomy "$WORK/anatomy.json" --boxfeat "$WORK/boxfeat.json" \
                               --strat "$WORK/strat.json" --out "$OUT/figures"
python make_fig2_pipeline.py   --work "$WORK" --out "$OUT/figures"
python make_tables.py          --anatomy "$WORK/anatomy.json" --boxfeat "$WORK/boxfeat.json" \
                               --strat "$WORK/strat.json" --out "$OUT/tables"
python build_manuscript.py     --work "$WORK" --fig "$OUT/figures" --out "$OUT/paper.docx"
echo "done -> $OUT"
