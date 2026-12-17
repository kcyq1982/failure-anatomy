# Failure Anatomy of Visible–Thermal Tracking

Code and results for the paper *Failure Anatomy of Visible–Thermal Tracking: Temporal Drift Dominates and Box-Based Reliability Signals Have Intrinsic Limits*.

This is not a tracker paper. It goes through RGBT234 frame by frame, using the official annotations together with the per-frame outputs that four published trackers have released (APFNet, DMCNet, MANet, MANet++), and looks at where the remaining failures sit.

All numbers, tables and figures in the paper come from the scripts in `code/`, computed from public data. The manuscript is generated rather than typed: `build_manuscript.py` reads `results/*.json` and writes the .docx, so the text tracks the measurement.

## What is here

```
code/
  prepare_real_data.py     annotation export + format normalisation -> per-frame IoU
  anatomy.py               failure rate along size / motion / time, failure shapes
  boxfeat.py               8 box-dynamics features, grouped 5-fold CV, AUC
  strat_eval.py            AUC split by failure shape and by tracker
  loto_eval.py             leave-one-tracker-out CV (Table 3c)
  lamre_cpu.py             tiny NumPy MLP (no deep-learning framework needed)
  make_anatomy_figures.py  Fig. 2 - Fig. 7
  make_fig2_pipeline.py    Fig. 1
  make_tables.py           Tables 1-3 as markdown + csv
  build_manuscript.py      assembles the .docx from results/*.json (--style sivp | jei)
  refs_spie.py             the reference list in SPIE style, same entries, same order
results/
  anatomy.json             per-bin failure rates, shape composition, method agreement
  boxfeat.json             single-feature AUC, cross-validated AUC, calibration
  strat.json               AUC by failure shape, AUC by tracker
  loto.json                leave-one-tracker-out AUC, per held-out tracker
figures/                   Fig. 1 - Fig. 7, 600 dpi PNG + vector PDF
tables/                    Table 1 - 3, markdown + csv
```

## Headline numbers

| Quantity | Value |
|---|---|
| Reproduction error vs published MPR/MSR | 0.31 to 1.77 points, ranking unchanged |
| Failure rate, first fifth of a sequence | 11.3% |
| Failure rate, last fifth | 58.5% (x5.2) |
| Failure on targets below 16 px | 50.9% (vs 22.8% at 100-250 px) |
| Failure on the fastest displacement bin | 70.1% |
| Sequence-level prior (Spearman rho) | -0.13 size, 0.14 motion |
| 8-feature MLP, AUC at t | 0.669 (fold 0.670 +- 0.014) |
| AUC at t+1 | 0.669 |
| AUC on abrupt loss / drift / scale mismatch | 0.692 / 0.625 / 0.631 |
| AUC with a whole tracker held out of training | 0.661 (0.591 - 0.694), -0.009 |

The last row is what the paper is about. With only the tracker's own boxes as input, a predictor picks up the failures that announce themselves in the trajectory and misses the ones that do not. The limit is structural.

## Two journal versions from one text

`--style sivp` gives A4, single column, 10.5 pt, single spacing and Springer-style references. `--style jei` gives US Letter, single column, 10 pt, double spacing, page numbers in the footer, SPIE-style references (`refs_spie.py`) and figure/table captions with a period after the number. Neither is double-column: SPIE handles typesetting for the printed version, and the submission copy is single column on purpose. The two styles read the same text; only the layout differs.

## Data you have to fetch yourself

Two inputs are not included here; both are public:

1. **Ground truth** - RGBT234 annotations, in the `RGBT234_ALL.pkl` form used by the benchmark code: <https://github.com/mmic-lcl/Datasets-and-benchmark-code>
2. **Per-frame tracker outputs** - the archives released by the four authors:
   - APFNet <https://github.com/yangmengmeng1997/APFNet>
   - DMCNet <https://github.com/Alexadlu/DMCNet>
   - MANet <https://github.com/Alexadlu/MANet>
   - MANet++ <https://github.com/Alexadlu/MANet_pp>

Put the pkl at `data/RGBT234_ALL.pkl` and the four result archives under `data/results/`. You do not need the image sequences. Every feature here is computed from boxes.

## Run

```
python prepare_real_data.py --pkl data/RGBT234_ALL.pkl --res data/results --out work
python anatomy.py  --work work
python boxfeat.py  --work work --stride 6 --epochs 700
python strat_eval.py --work work
python loto_eval.py  --work work            # optional; build_manuscript.py degrades gracefully
python make_anatomy_figures.py --anatomy work/anatomy.json --boxfeat work/boxfeat.json \
                               --strat work/strat.json --out figures
python make_fig2_pipeline.py   --work work --out figures
python make_tables.py          --anatomy work/anatomy.json --boxfeat work/boxfeat.json \
                               --strat work/strat.json --out tables
python build_manuscript.py     --work work --fig figures --out paper.docx            # A4, Springer
python build_manuscript.py     --work work --fig figures --style jei --out paper_jei.docx
python verify_manuscript.py    --docx paper.docx --work work   # 交稿前体检，见下
```

`verify_manuscript.py` checks the generated manuscript against the JSON results: 37 headline values have to appear verbatim, every number in the abstract has to appear in the body, no overclaiming hedge words, seven figures and five tables, figure numbers strictly increasing, and no figure wider than the text block. Exit code 0 means the manuscript still matches the data files.

`prepare_real_data.py`, `anatomy.py`, `boxfeat.py` and `strat_eval.py` each carry a `--selftest` switch covering the parts that are easy to get wrong: score conventions, feature leakage across the fold boundary, integer overflow in the rank-based AUC. Run them after an edit:

```
python anatomy.py   --selftest
python boxfeat.py   --selftest
python strat_eval.py --selftest
```

The whole pipeline takes minutes on a laptop CPU. The model has 321 parameters and trains by full-batch gradient descent in NumPy; BLAS sets the runtime.

## Two conventions that move the numbers

Anyone reproducing these values should know both conventions. Together they are worth one to three points, and both are described in Sect. 3.2 of the paper:

- Success rate is the trapezoidal integral of the 21-point success curve, so a sequence where the tracker never returns a meaningful box still scores **2.5**, not 0, and a sequence tracked correctly on 40% of its frames scores **41.5**, not 40.0.
- A tracker that stops emitting output is scored IoU 0 on those frames; they stay in the denominator.

## Licence

MIT for the code. The figures and tables are released under CC BY 4.0.
