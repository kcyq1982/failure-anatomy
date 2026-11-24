# -*- coding: utf-8 -*-
"""
make_fig2_pipeline.py  --  Fig. 1：诊断流程与失效预测器的位置

与原稿的 Fig. 2（一个跑不出结果的网络结构图）不同，这里画的是**实际执行过的流程**：
从官方标注与四个跟踪器的原始输出出发，经逐帧 IoU、三路分解，汇到 321 参数的预测器。
每个节点都对应仓库里一个脚本，审稿人可以逐节点复核。

编号约定：文件名前缀 = 论文里的图号。本图是 Fig. 1。

输出
  <out>/F1_pipeline.{png,pdf}
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                        # noqa: E402
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch  # noqa: E402

WORK = r"D:/rgbt_data/work"

C_IN = "#E8F0F6"
C_PROC = "#2C6E9E"
C_OUT = "#F6EBDC"
C_ACC = "#C0392B"
C_ALT = "#E8A33D"
C_GREY = "#5A5A5A"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def box(ax, x, y, w, h, text, fc="white", ec=C_PROC, fs=7.4, bold=False, tc="#1A1A1A"):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.018",
                       linewidth=1.0, edgecolor=ec, facecolor=fc, zorder=2)
    ax.add_patch(p)
    ax.text(x + w / 2.0, y + h / 2.0, text, ha="center", va="center",
            fontsize=fs, color=tc, zorder=3,
            fontweight="bold" if bold else "normal", linespacing=1.45)
    return p


def arrow(ax, x1, y1, x2, y2, color=C_GREY, style="-|>", ls="-", lw=0.9):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style,
                                 mutation_scale=9, linewidth=lw, color=color,
                                 linestyle=ls, shrinkA=0, shrinkB=0, zorder=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"C:/Users/Administrator/Desktop/RGBT跟踪课题/figures_v2")
    ap.add_argument("--work", default=WORK)
    a = ap.parse_args()

    # 图内数字从 JSON 读，不手抄 —— 图与表与正文必须同源
    bf = json.load(io.open(os.path.join(a.work, "boxfeat.json"), encoding="utf-8"))
    an = json.load(io.open(os.path.join(a.work, "anatomy.json"), encoding="utf-8"))
    auc_now = bf["targets"]["now"]["auc_pooled"]
    auc_nxt = bf["targets"]["next"]["auc_pooled"]
    n_par = bf["n_params"]
    n_seq = an["overall"][an["methods"][0]]["n_seq"]
    n_frm = an["overall"][an["methods"][0]]["n_frames"]
    n_m = len(an["methods"])

    fig, ax = plt.subplots(figsize=(7.4, 4.9))
    ax.set_xlim(0, 1)
    ax.set_ylim(0.055, 0.912)   # 去掉图内标题后收紧上下留白
    ax.axis("off")

    # ---- 输入层 ----
    box(ax, 0.030, 0.800, 0.430, 0.098,
        "RGBT234 official annotations\n%d sequences / %s frames"
        % (n_seq, format(n_frm, ",")), fc=C_IN, fs=8.3)
    box(ax, 0.540, 0.800, 0.430, 0.098,
        "Per-frame outputs of %d published trackers\n%s"
        % (n_m, "  \u00b7  ".join(an["methods"])),
        fc=C_IN, fs=8.3)
    arrow(ax, 0.245, 0.800, 0.245, 0.752)
    arrow(ax, 0.755, 0.800, 0.755, 0.752)

    # ---- 对齐 ----
    box(ax, 0.160, 0.655, 0.680, 0.097,
        "Alignment and per-frame IoU\n%d x %d trajectories: zero missing, zero length mismatch"
        % (n_seq, n_m), fs=8.3)

    # ---- 三路分解 ----
    y3, h3 = 0.430, 0.170
    box(ax, 0.020, y3, 0.290, h3,
        "4-D decomposition\n\nsize  \u00b7  motion\nscale change  \u00b7  time", fs=8.0)
    box(ax, 0.355, y3, 0.290, h3,
        "Failure shape\n\nlost  \u00b7  drift\nscale mismatch", fs=8.0)
    box(ax, 0.690, y3, 0.290, h3,
        "Box-dynamics features\n\n8 stats from the\npredicted boxes only\n(no image at all)",
        fc="white", ec=C_ACC, fs=7.7)

    arrow(ax, 0.330, 0.655, 0.165, 0.602)
    arrow(ax, 0.500, 0.655, 0.500, 0.602)
    arrow(ax, 0.670, 0.655, 0.835, 0.602)

    # ---- 预测器 ----
    box(ax, 0.600, 0.255, 0.380, 0.100,
        "8-32-1 MLP  \u00b7  %d parameters\ngrouped 5-fold by sequence" % n_par,
        fc="#FBEAE8", ec=C_ACC, fs=8.3, bold=True)
    arrow(ax, 0.835, 0.430, 0.790, 0.357, color=C_ACC)
    arrow(ax, 0.560, 0.430, 0.660, 0.357, color=C_ALT, ls="--")
    ax.text(0.478, 0.372, "split by shape", fontsize=7.0, color=C_ALT,
            ha="left", va="bottom")

    # ---- 产出 ----
    box(ax, 0.600, 0.090, 0.380, 0.098,
        "p(fail) at t  and  at t+1\nAUC %.4f / %.4f   (Fig. 6)" % (auc_now, auc_nxt),
        fc=C_OUT, ec=C_ALT, fs=8.3)
    arrow(ax, 0.790, 0.255, 0.790, 0.190, color=C_ACC)

    box(ax, 0.020, 0.090, 0.290, 0.098,
        "Tables 1-2\nFigures 3, 4, 5", fc=C_OUT, ec=C_ALT, fs=8.3)
    box(ax, 0.355, 0.090, 0.220, 0.098,
        "Figure 7\ndetectability by shape", fc=C_OUT, ec=C_ALT, fs=8.0)
    arrow(ax, 0.165, 0.430, 0.165, 0.190, color=C_ALT)
    arrow(ax, 0.465, 0.430, 0.465, 0.190, color=C_ALT)

    # 失效标签供给预测器
    arrow(ax, 0.310, 0.305, 0.598, 0.305, color=C_GREY, ls=":")
    ax.text(0.300, 0.298, "failure\nlabels\n(IoU < 0.5)", fontsize=7.0,
            color=C_GREY, ha="left", va="top", linespacing=1.3)

    if not os.path.isdir(a.out):
        os.makedirs(a.out)
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(a.out, "F1_pipeline." + ext), dpi=600,
                    bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ->", os.path.join(a.out, "F1_pipeline.png").replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
