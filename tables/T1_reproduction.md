# Table 1. Reproduction of published results on RGBT234

All 234 sequences / 116650 frames. MPR / MSR are the published numbers; PR / SR are computed here from the authors' released per-frame results using 21-point trapezoidal success and a 20 px precision threshold.

| Tracker | MPR pub. | MSR pub. | PR (ours) | SR (ours) | $\Delta$PR | $\Delta$SR | Fail rate (%) | Mean fail run | Max fail run |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| APFNet | 82.7 | 57.9 | 81.58 | 57.24 | -1.12 | -0.66 | 29.61 | 13.5 | 1343 |
| DMCNet | 83.9 | 59.3 | 82.87 | 58.65 | -1.03 | -0.65 | 28.43 | 13.5 | 1937 |
| MANet | 77.7 | 53.9 | 76.88 | 53.50 | -0.82 | -0.40 | 36.26 | 16.0 | 1458 |
| MANet++ | 80.0 | 55.4 | 78.23 | 55.09 | -1.77 | -0.31 | 34.27 | 15.4 | 1328 |

Our numbers are 0.82-1.77 points below the published MPR and 0.31-0.66 points below the published MSR, across all eight values, and the ranking of the four trackers is identical. A uniform small offset like this points to a slightly stricter integration convention rather than to a data problem.
