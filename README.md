# Failure Anatomy of Visible–Thermal Tracking

Code and results for the paper *Failure Anatomy of Visible–Thermal Tracking: Temporal Drift Dominates and Box-Based Reliability Signals Have Intrinsic Limits*.

The paper does not propose a tracker. It dissects RGBT234 frame by frame using the official
annotations plus the per-frame outputs that four published trackers have released
(APFNet, DMCNet, MANet, MANet++), and asks where the residual failure actually lives.

Every number, table and figure in the paper is produced by the scripts in `code/` from public
data only. Nothing is hand-typed: `build_manuscript.py` reads `results/*.json` and writes the
manuscript, so the text cannot drift away from the measurement.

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

The last row is the boundary the paper is about: a predictor built only from the tracker's own
boxes sees failures that announce themselves in the trajectory, and is blind by construction to
the ones that do not.

## Two journal versions from one text

`--style sivp` gives A4, single column, 10.5 pt, single spacing and Springer-style
references. `--style jei` gives US Letter, single column, 10 pt, double spacing, page numbers
in the footer, SPIE-style references (`refs_spie.py`) and figure/table captions with a period
after the number. Neither is double-column: SPIE typesets the printed version itself, and the
submission copy is single-column by design. Only the layout layer differs, so the two files
cannot drift apart in content.

## Data you have to fetch yourself

Two things are not redistributed here, both public:

1. **Ground truth** - RGBT234 annotations, in the `RGBT234_ALL.pkl` form used by the
   benchmark code: <https://github.com/mmic-lcl/Datasets-and-benchmark-code>
2. **Per-frame tracker outputs** - the archives released by the four authors:
   - APFNet <https://github.com/yangmengmeng1997/APFNet>
   - DMCNet <https://github.com/Alexadlu/DMCNet>
   - MANet <https://github.com/Alexadlu/MANet>
   - MANet++ <https://github.com/Alexadlu/MANet_pp>

Put the pkl at `data/RGBT234_ALL.pkl` and the four result archives under `data/results/`.
The image sequences are **not** needed: every feature in this paper is computed from boxes.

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

`verify_manuscript.py` re-checks the generated manuscript against the JSON results: 37 headline
values must appear verbatim, every number in the abstract must appear in the body, no hedging
words that overclaim, seven figures and five tables, figure numbers strictly increasing, and no
figure wider than the text block. Exit code 0 means the text has not drifted from the data.

`prepare_real_data.py`, `anatomy.py`, `boxfeat.py` and `strat_eval.py` each carry a
`--selftest` switch that checks the pieces that are easy to get wrong (score conventions,
feature leakage across the fold boundary, integer overflow in the rank-based AUC). Run them
before trusting an edit:

```
python anatomy.py   --selftest
python boxfeat.py   --selftest
python strat_eval.py --selftest
```

Runtime: the whole pipeline is minutes on a laptop CPU. The 321-parameter model is trained by
full-batch gradient descent in NumPy; the bottleneck is BLAS, not the data.

## Two conventions that move the numbers

Anyone comparing against these numbers should know them, because they are worth one to three
points and are stated in Sect. 3.2 of the paper:

- Success rate is the trapezoidal integral of the 21-point success curve, so a sequence on which
  the tracker never produces a meaningful box still scores **2.5**, not 0, and a sequence tracked
  correctly on 40% of its frames scores **41.5**, not 40.0.
- A tracker that stops emitting output is scored as IoU 0 on those frames, not excused from the
  denominator. Silence is a failure.

## Licence

MIT for the code. The figures and tables are released under CC BY 4.0.
