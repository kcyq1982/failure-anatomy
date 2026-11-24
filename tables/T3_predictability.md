# Table 3. Predicting failure from box dynamics alone

Inputs: 8 features computed only from the tracker's own output boxes up to frame $t$. No image content is used. Labels: IoU with ground truth below 0.5. Evaluation: 5-fold **grouped by sequence** (a sequence never appears in both train and test). Model: 8-32-1 MLP, 321 parameters, trained on CPU.


## Single-feature AUC

| Feature | AUC |
|---|---:|
| jit5 | 0.6481 |
| disp1 | 0.6134 |
| selfov | 0.6032 |
| disp2 | 0.5817 |
| flip | 0.5648 |
| relscale | 0.4964 |
| dscale | 0.4925 |
| dar | 0.4202 |

## Full model

| Model | Pooled AUC | Mean fold AUC | Std |
|---|---:|---:|---:|
| 8-feature MLP (detect @ $t$) | 0.6695 | 0.6698 | 0.0139 |
| 8-feature MLP (warn @ $t{+}1$) | 0.6688 | 0.6692 | 0.0135 |
| Random | 0.4994 | - | - |

Samples: 78004 frames (every 6-th frame within each sequence to reduce temporal autocorrelation).

## Same predictions, split by failure shape

Positive frames are restricted to one failure shape; negatives are always the successful frames.

| Failure shape | AUC | Positives | Negatives |
|---|---:|---:|---:|
| Lost (jumped away) | 0.6924 | 14501 | 52194 |
| Drift (slow offset) | 0.6253 | 5364 | 52194 |
| Scale mismatch | 0.6309 | 5157 | 52194 |
| All failures | 0.6653 | 25022 | 52194 |

Abrupt failures (lost) are the *most* detectable, the opposite of what one might assume: the box jumps, and a jump is visible in the box trajectory itself. Gradual failures (drift, scale) are 0.067 AUC below that, because a slowly sliding box looks exactly like a well-behaved one.

Per-tracker AUC:

| Tracker | AUC |
|---|---:|
| APFNet | 0.6894 |
| DMCNet | 0.6849 |
| MANet | 0.6074 |
| MANet++ | 0.6719 |
