# Table 2. Failure structure on RGBT234

## By target size sqrt(wh)

| Size [px] | Frames | Failure rate (%) |
|---|---:|---:|
| 10-16 | 3411 | 50.9 |
| 16-40 | 52625 | 40.2 |
| 40-100 | 53857 | 33.3 |
| 100-250 | 6578 | 22.8 |
| 250-630 $^\dagger$ | 27 | 100.0 |

## By normalised inter-frame displacement

| Displacement | Frames | Failure rate (%) |
|---|---:|---:|
| <0.02 | 66693 | 34.6 |
| 0.02-0.05 | 11975 | 30.2 |
| 0.05-0.10 | 18308 | 35.2 |
| 0.10-0.20 | 13023 | 42.4 |
| 0.20-0.40 | 5074 | 52.3 |
| >0.40 | 1577 | 70.1 |

## By normalised scale change

| Scale change | Frames | Failure rate (%) |
|---|---:|---:|
| <0.01 | 105253 | 36.4 |
| 0.01-0.03 | 3952 | 31.1 |
| 0.03-0.06 | 4117 | 33.9 |
| 0.06-0.12 | 2637 | 41.1 |
| 0.12-0.25 | 632 | 55.7 |
| >0.25 | 59 | 88.1 |

## By relative position in sequence

| Position | Frames | Failure rate (%) |
|---|---:|---:|
| 0-20% | 23386 | 11.3 |
| 20-40% | 23284 | 27.2 |
| 40-60% | 23275 | 35.2 |
| 60-80% | 23288 | 49.5 |
| 80-100% | 23417 | 58.5 |

$^\dagger$ fewer than 50 frames - not interpreted.

## Failure shape (share of failed frames)

| Tracker | Lost (%) | Drift (%) | Scale mismatch (%) | Failed frames |
|---|---:|---:|---:|---:|
| APFNet | 56.5 | 19.9 | 23.6 | 34539 |
| DMCNet | 62.0 | 21.2 | 16.9 | 33164 |
| MANet | 59.7 | 23.1 | 17.2 | 42300 |
| MANet++ | 54.4 | 20.6 | 25.0 | 39974 |

## Pairwise agreement of failure sets

| A | B | Jaccard | Cohen $\kappa$ | A fail (%) | B fail (%) |
|---|---|---:|---:|---:|---:|
| APFNet | DMCNet | 0.618 | 0.667 | 29.61 | 28.43 |
| APFNet | MANet | 0.575 | 0.599 | 29.61 | 36.26 |
| APFNet | MANet++ | 0.525 | 0.543 | 29.61 | 34.27 |
| DMCNet | MANet | 0.522 | 0.539 | 28.43 | 36.26 |
| DMCNet | MANet++ | 0.523 | 0.545 | 28.43 | 34.27 |
| MANet | MANet++ | 0.576 | 0.585 | 36.26 | 34.27 |
