# -*- coding: utf-8 -*-
"""
make_anatomy_figures.py  --  用真实诊断结果出图

输入
  D:/rgbt_data/work/anatomy.json   由 anatomy.py 产出
  D:/rgbt_data/work/boxfeat.json   由 boxfeat.py 产出（可缺，缺则跳过 F3）

输出（文件名前缀 = 论文里的图号）
  <out>/F2_method_agreement.{png,pdf}
  <out>/F3_failure_structure.{png,pdf}
  <out>/F4_sequence_scatter.{png,pdf}
  <out>/F5_stratified.{png,pdf}
  <out>/F6_predictability.{png,pdf}
  <out>/F7_shape_auc.{png,pdf}

F1（诊断流程图）由 make_fig2_pipeline.py 出。

全部英文标签，避开中文字体缺失问题（投稿稿是英文）。
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                        # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

C_MAIN = "#2C6E9E"
C_ACC = "#C0392B"
C_ALT = "#E8A33D"
C_GREY = "#7F8C8D"
C_DARK = "#2B2B2B"
PALETTE = ["#2C6E9E", "#C0392B", "#E8A33D", "#5D8A66"]

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.linewidth": 0.8,
    "axes.edgecolor": "#333333",
    "axes.labelcolor": C_DARK,
    "xtick.color": C_DARK,
    "ytick.color": C_DARK,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "legend.frameon": False,
    "figure.dpi": 120,
})


def style(ax, ylab=None, xlab=None, title=None):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    if ylab:
        ax.set_ylabel(ylab, fontsize=8.5)
    if xlab:
        ax.set_xlabel(xlab, fontsize=8.5)
    if title:
        ax.set_title(title, fontsize=9.5, fontweight="bold", pad=6, loc="left")


def save(fig, out_dir, name):
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(out_dir, name + "." + ext), dpi=600,
                    bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ->", os.path.join(out_dir, name + ".png").replace("\\", "/"))


# ---------------------------------------------------------------------------
def fig1(an, out_dir):
    bins = an["bins"]
    methods = an["methods"]
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.0))

    # (a) 目标尺度
    ax = axes[0, 0]
    rows = bins["scale_log"]["rows"]
    labels = [r["bin"] for r in rows]
    vals = [(r["rate"] * 100 if r["rate"] is not None else 0) for r in rows]
    ns = [r["n"] for r in rows]
    x = np.arange(len(labels))
    MIN_N = 50          # 低于此值的箱样本不足，画成斜纹空心柱，避免被当成结论
    for i, (v, n) in enumerate(zip(vals, ns)):
        if n == 0:
            ax.text(i, 3, "no data", ha="center", va="bottom", fontsize=6.5,
                    color=C_GREY, rotation=90)
            continue
        if n < MIN_N:
            ax.bar(i, v, width=0.68, color="white", edgecolor=C_GREY,
                   hatch="///", linewidth=0.7, zorder=3)
            ax.text(i, v + 1.5, "n=%d" % n, ha="center", va="bottom",
                    fontsize=6.5, color=C_GREY)
        else:
            ax.bar(i, v, width=0.68, color=C_MAIN, zorder=3)
            ax.text(i, v + 1.5, "%.0f%%" % v, ha="center", va="bottom",
                    fontsize=7, color=C_DARK)
            ax.text(i, 3, "n=%d" % n, ha="center", va="bottom", fontsize=5.5,
                    color="white", rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_ylim(0, 100)
    style(ax, "Failure rate (%)", "Target size  sqrt(wh)  [px]", "(a) size")
    ax.text(0.02, 0.70, "hatched: n < %d (unreliable)" % MIN_N, transform=ax.transAxes,
            ha="left", va="top", fontsize=6, color=C_GREY)

    # (b) 归一化帧间位移
    ax = axes[0, 1]
    rows = bins["disp"]["rows"]
    labels = [r["bin"] for r in rows]
    vals = [(r["rate"] * 100 if r["rate"] is not None else 0) for r in rows]
    ns = [r["n"] for r in rows]
    x = np.arange(len(labels))
    for i, (v, n) in enumerate(zip(vals, ns)):
        if n == 0:
            continue
        ax.bar(i, v, width=0.68, color=C_ALT, zorder=3)
        ax.text(i, v + 1.5, "%.0f%%" % v, ha="center", va="bottom",
                fontsize=6.8, color=C_DARK)
        ax.text(i, 3, "n=%d" % n, ha="center", va="bottom", fontsize=5.5,
                color="white", rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.8, rotation=20)
    ax.set_ylim(0, 100)
    style(ax, "Failure rate (%)", "Normalised inter-frame displacement", "(b) motion")

    # (c) 序列内相对位置 —— 单调上升是累积漂移的直接证据
    ax = axes[1, 0]
    rows = bins["pos"]["rows"]
    labels = [r["bin"] for r in rows]
    vals = [(r["rate"] * 100 if r["rate"] is not None else 0) for r in rows]
    x = np.arange(len(labels))
    ax.plot(x, vals, "-o", color=C_ACC, lw=1.8, ms=5, zorder=3)
    for i, v in enumerate(vals):
        dx, ha, dy = (10, "left", 13) if i == 0 else (0, "center", 10)
        ax.annotate("%.1f%%" % v, (i, v), textcoords="offset points",
                    xytext=(dx, dy), ha=ha, fontsize=7, color=C_DARK)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7.5)
    ax.set_xlim(-0.45, len(labels) - 0.55)
    ax.set_ylim(0, 80)
    style(ax, "Failure rate (%)", "Relative position within sequence", "(c) temporal drift")

    # (d) 失效形态构成
    ax = axes[1, 1]
    keys = ["lost", "drift", "scale"]
    names = ["Lost (far / collapsed)", "Drift (offset)", "Scale mismatch"]
    x = np.arange(len(methods))
    bottom = np.zeros(len(methods))
    for k, nm, c in zip(keys, names, [C_MAIN, C_ALT, C_ACC]):
        v = np.array([(an["shape"][m][k + "_pct"] or 0) for m in methods])
        ax.bar(x, v, bottom=bottom, color=c, width=0.62, label=nm, zorder=3, edgecolor="white", linewidth=0.6)
        for i, (vv, bb) in enumerate(zip(v, bottom)):
            if vv > 8:
                ax.text(i, bb + vv / 2, "%.0f" % vv, ha="center", va="center",
                        fontsize=6.5, color="white")
        bottom += v
    ax.set_xticks(x)
    ax.set_xticklabels(methods, fontsize=8)
    ax.set_ylim(0, 100)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3, fontsize=6.5,
              handlelength=1.0, columnspacing=1.0, handletextpad=0.4)
    style(ax, "Share of failed frames (%)", None, "(d) failure shape")

    # 不画图内总标题：题注已有，期刊排版里重复标题算瑕疵
    fig.tight_layout()
    save(fig, out_dir, "F3_failure_structure")


# ---------------------------------------------------------------------------
def fig2(an, out_dir):
    methods = an["methods"]
    pairs = an["consistency"].get("pairs", [])
    n = len(methods)
    J = np.full((n, n), np.nan)
    for i in range(n):
        J[i, i] = 1.0
    for p in pairs:
        i, j = methods.index(p["a"]), methods.index(p["b"])
        J[i, j] = J[j, i] = p["jaccard"] if p["jaccard"] is not None else np.nan

    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.1),
                             gridspec_kw={"width_ratios": [1.0, 1.35]})

    # (a) Jaccard 矩阵
    ax = axes[0]
    im = ax.imshow(np.nan_to_num(J, nan=0.0), cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(n)); ax.set_yticks(range(n))
    ax.set_xticklabels(methods, fontsize=7.5, rotation=25, ha="right")
    ax.set_yticklabels(methods, fontsize=7.5)
    for i in range(n):
        for j in range(n):
            v = J[i, j]
            if np.isfinite(v):
                ax.text(j, i, "%.2f" % v, ha="center", va="center", fontsize=7.5,
                        color="white" if v > 0.6 else C_DARK)
    ax.set_title("(a) Failure-set overlap (Jaccard)", fontsize=9, fontweight="bold", loc="left", pad=6)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.ax.tick_params(labelsize=6.5)
    cb.outline.set_linewidth(0.5)

    # (b) 逐序列失效率：把四个方法的 min-max 画成一条带。
    #     带宽窄 = 方法之间对"这一序列难不难"判断一致；曲线整体抬升 = 序列难度本身差异巨大。
    #     原先画四条折线，234 个序列上四条线互相穿插，什么也看不出来。
    ax = axes[1]
    seqs = sorted(an["by_seq"].keys())
    mat = np.full((len(methods), len(seqs)), np.nan)
    for si, s in enumerate(seqs):
        for mi, m in enumerate(methods):
            if m in an["by_seq"][s]:
                mat[mi, si] = an["by_seq"][s][m]["fail_rate"] * 100
    med = np.nanmedian(mat, axis=0)
    order = np.argsort(med)
    mat = mat[:, order]
    xs = np.arange(1, len(seqs) + 1)
    lo = np.nanmin(mat, axis=0)
    hi = np.nanmax(mat, axis=0)
    mid = np.nanmedian(mat, axis=0)
    ax.fill_between(xs, lo, hi, color=C_MAIN, alpha=0.22, linewidth=0,
                    label="min-max over 4 trackers")
    ax.plot(xs, mid, color=C_MAIN, lw=1.1, label="median")
    ax.set_xlim(1, len(seqs))
    ax.set_ylim(0, 100)
    ax.legend(loc="upper left", fontsize=6.8, handlelength=1.4)
    # 带宽中位值写在角上，给个可引用的数字
    half = float(np.nanmedian((hi - lo) / 2.0))
    ax.text(0.97, 0.06, "median half-width %.1f pp" % half, transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.5, color=C_GREY)
    style(ax, "Per-sequence failure rate (%)", "Sequences ranked by difficulty (1-234)",
          "(b) difficulty is a sequence property, not a method property")

    fig.tight_layout()
    save(fig, out_dir, "F2_method_agreement")


# ---------------------------------------------------------------------------
def fig3(bf, out_dir):
    tgt = bf["targets"]["now"]
    tgt_n = bf["targets"].get("next")
    feats = bf["features"]
    uni = tgt["auc_single_feature"]

    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.2),
                             gridspec_kw={"width_ratios": [1.25, 1.0]})

    # (a) 单特征 AUC 横向条形 + 模型竖线
    # AUC<0.5 不代表"没用"，而是"关系反向"，取反即可用。直接画原值会让人误读成弱特征，
    # 所以柱高统一画成 max(auc,1-auc)（方向无关的判别力），原值写在柱右侧并标 inv。
    ax = axes[0]
    pairs = [(uni[f], f) for f in feats if uni.get(f) is not None]
    pairs.sort(key=lambda t: -max(t[0], 1 - t[0]))
    ys = np.arange(len(pairs))
    raw = [p[0] for p in pairs]
    vals = [max(v, 1.0 - v) for v in raw]
    names = [p[1] for p in pairs]
    colors = [C_MAIN if v >= 0.5 else C_ALT for v in raw]
    ax.barh(ys, vals, color=colors, height=0.66, zorder=3)
    for i, (v, r) in enumerate(zip(vals, raw)):
        lab = "%.3f" % r + (" (inv)" if r < 0.5 else "")
        ax.text(v + 0.006, i, lab, va="center", fontsize=6.5, color=C_DARK)
    ax.set_yticks(ys)
    ax.set_yticklabels(names, fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0.5, max(0.82, max(vals) + 0.09))
    mlp = tgt["auc_pooled"]
    if mlp:
        ax.axvline(mlp, color=C_ACC, lw=1.6, ls="--", zorder=4)
        ax.text(0.985, 0.03, "8-feature MLP: AUC = %.3f" % mlp, transform=ax.transAxes,
                color=C_ACC, fontsize=7.2, va="bottom", ha="right")
    ax.axvline(0.5, color=C_GREY, lw=0.9, ls=":", zorder=2)
    ax.grid(axis="x", color="#DDDDDD", linewidth=0.5)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlabel("AUC (detecting failure on the same frame)", fontsize=8.5)
    ax.set_title("(a) Which signal predicts failure", fontsize=9, fontweight="bold", loc="left", pad=6)

    # (b) 校准
    ax = axes[1]
    cal = tgt["calibration"]
    p = [c["pred"] for c in cal]
    a = [c["actual"] for c in cal]
    ax.plot([0, 1], [0, 1], ls="--", color=C_GREY, lw=0.9, label="ideal")
    ax.plot(p, a, "-o", color=C_MAIN, lw=1.8, ms=5, label="8-feature MLP", zorder=3)
    if tgt_n:
        c2 = tgt_n["calibration"]
        ax.plot([c["pred"] for c in c2], [c["actual"] for c in c2], "-s",
                color=C_ALT, lw=1.4, ms=4.5, label="next-frame warning", zorder=3)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(loc="upper left", fontsize=7)
    style(ax, "Observed failure rate", "Predicted failure probability",
          "(b) Calibration")

    fig.tight_layout()
    save(fig, out_dir, "F6_predictability")


# ---------------------------------------------------------------------------
def fig4(an, out_dir):
    """逐序列散点：把帧级的"小目标更难 / 动得快更难"抬到序列层面复核一遍。

    帧级分箱容易被长序列主导。若换成"一个序列一个点"结论仍成立，
    说明不是统计假象。先前这里画的是逐序列 SR 折线，与 F2(b) 重复且全是锯齿。
    """
    methods = an["methods"]
    sc, dp, fr = [], [], []
    for s, row in an["by_seq"].items():
        vals = [row[m]["fail_rate"] * 100 for m in methods if m in row]
        kin = row.get("_kin") or {}
        if not vals or kin.get("scale_med") is None or kin.get("disp_med") is None:
            continue
        sc.append(kin["scale_med"])
        dp.append(kin["disp_med"])
        fr.append(float(np.median(vals)))
    sc = np.array(sc); dp = np.array(dp); fr = np.array(fr)
    if len(fr) < 8:
        print("  [skip] 逐序列散点样本不足 (%d)" % len(fr))
        return

    rho1 = rho2 = p1 = p2 = float("nan")
    try:
        from scipy.stats import spearmanr
        a = spearmanr(sc, fr); b = spearmanr(dp, fr)
        rho1, p1 = float(a.correlation), float(a.pvalue)
        rho2, p2 = float(b.correlation), float(b.pvalue)
    except Exception as e:
        print("  [warn] scipy 不可用，跳过相关系数:", e)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.1))

    def panel(ax, xv, xlab, ttl, rho, pv, logx=False):
        sizes = 14 + 26 * (fr / max(fr.max(), 1.0))
        ax.scatter(xv, fr, s=sizes, c=fr, cmap="YlOrRd", vmin=0, vmax=100,
                   edgecolors=C_DARK, linewidths=0.4, alpha=0.85, zorder=3)
        if logx:
            ax.set_xscale("log")
        o = np.argsort(xv)
        qs = [q for q in np.array_split(o, 8) if len(q) > 2]
        if qs:
            cx = [float(np.median(xv[q])) for q in qs]
            cy = [float(np.median(fr[q])) for q in qs]
            ax.plot(cx, cy, "-", color=C_MAIN, lw=1.8, zorder=4, label="binned median")
        ax.set_ylim(-3, 103)
        ax.legend(loc="upper right" if rho < 0 else "lower right", fontsize=6.5,
                  handlelength=1.2)
        txt = "Spearman $\\rho$ = %.2f" % rho
        if np.isfinite(pv):
            txt += ("  (p < 0.001)" if pv < 0.001 else "  (p = %.3f)" % pv)
        ax.text(0.03, 0.96, txt, transform=ax.transAxes, fontsize=6.8,
                va="top", ha="left", color=C_DARK,
                bbox=dict(facecolor="white", alpha=0.88, edgecolor="none", pad=2.0))
        style(ax, "Per-sequence failure rate (%)", xlab, ttl)

    panel(axes[0], sc, "Median target size  sqrt(wh)  [px]",
          "(a) target size: weak sequence prior", rho1, p1, logx=True)
    panel(axes[1], dp, "Median normalised inter-frame displacement",
          "(b) target motion: weak sequence prior", rho2, p2)
    fig.tight_layout()
    save(fig, out_dir, "F4_sequence_scatter")


def fig5(an, out_dir):
    """分层复核：把时序漂移控制住之后，尺度与运动效应是否还在。

    时序漂移是最强效应（约 11% -> 58%），若不控它，
    任何与"序列越往后目标越小/动得越快"相关的量都会看起来显著。
    这里把每个序列切成前后两半，各层内部重新分箱：两条线都单调，结论才站得住。
    """
    bs = an.get("bins_stratified") or {}
    if "first_half" not in bs or "second_half" not in bs:
        print("  [skip] anatomy.json 里没有 bins_stratified，F5 未生成")
        return

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
    specs = [("scale_log", "Target size  sqrt(wh)  [px]", "(a) size effect survives"),
             ("disp", "Normalised inter-frame displacement", "(b) motion effect survives")]
    for ax, (key, xlab, ttl) in zip(axes, specs):
        for sname, lab, col, mk in (("first_half", "first half of sequence", C_MAIN, "o"),
                                    ("second_half", "second half of sequence", C_ACC, "s")):
            rows = bs[sname][key]["rows"]
            xs, ys = [], []
            for i, r in enumerate(rows):
                if r["n"] >= 50 and r["rate"] is not None:
                    xs.append(i)
                    ys.append(r["rate"] * 100)
            if xs:
                ax.plot(xs, ys, "-" + mk, color=col, lw=1.7, ms=4.5, label=lab, zorder=3)
        all_rows = bs["first_half"][key]["rows"]
        # 只保留两层里至少有一层样本足够的箱，空箱不占刻度
        valid = [i for i, r in enumerate(all_rows)
                 if (r["n"] >= 50 or bs["second_half"][key]["rows"][i]["n"] >= 50)
                 and r["rate"] is not None]
        ax.set_xticks(valid)
        ax.set_xticklabels([all_rows[i]["bin"] for i in valid], fontsize=6.8,
                           rotation=20 if key == "disp" else 0)
        ax.set_xlim(min(valid) - 0.4, max(valid) + 0.4)
        ax.set_ylim(0, 90)
        ax.legend(loc="upper left" if key == "disp" else "upper right", fontsize=6.5,
                  handlelength=1.4)
        style(ax, "Failure rate (%)", xlab, ttl)
    fig.tight_layout()
    save(fig, out_dir, "F5_stratified")


def fig6(st, out_dir):
    """同一批 out-of-fold 预测，按失效形态切开看判别力。

    结论（真实数据，与最初的预想相反）：
      完全跟丢 (lost) 反而最容易预测，因为它伴随剧烈位移；
      缓慢漂移 (drift) 与尺度失配 (scale) 才是纯几何信号的盲区，
      因为框的轨迹看起来依然平滑。这两类合计约占失效帧的四成。
    """
    by = st.get("by_shape") or {}
    if not by:
        print("  [skip] 没有 strat.json，F6 未生成")
        return
    keys = ["lost", "drift", "scale"]
    names = ["Lost\n(jump away)", "Drift\n(slow offset)", "Scale\n(size mismatch)"]
    vals, ns = [], []
    for k in keys:
        v = (by.get(k) or {}).get("auc")
        vals.append(v if v is not None else 0.0)
        ns.append((by.get(k) or {}).get("n_pos", 0))
    allauc = (by.get("all") or {}).get("auc")

    fig, ax = plt.subplots(figsize=(4.6, 3.1))
    x = np.arange(len(keys))
    cols = [C_MAIN if v >= (allauc or 0.66) else C_ALT for v in vals]
    ax.bar(x, vals, color=cols, width=0.58, zorder=3)
    for i, (v, n) in enumerate(zip(vals, ns)):
        ax.text(i, v + 0.008, "%.3f" % v, ha="center", va="bottom",
                fontsize=8, color=C_DARK)
        ax.text(i, 0.52, "n=%d" % n, ha="center", va="bottom", fontsize=6.2,
                color="white", rotation=90)
    if allauc:
        ax.axhline(allauc, color=C_GREY, ls="--", lw=1.1, zorder=4)
        ax.text(len(keys) - 0.45, allauc + 0.006, "all failures (%.3f)" % allauc,
                ha="right", va="bottom", fontsize=6.8, color=C_GREY)
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=7.6)
    ax.set_ylim(0.5, max(0.78, max(vals) + 0.05))
    # 图内不写标题：题注已经说明，期刊排版里重复标题算瑕疵
    style(ax, "AUC (vs. successful frames)", None, None)
    fig.tight_layout()
    save(fig, out_dir, "F7_shape_auc")


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anatomy", default=r"D:/rgbt_data/work/anatomy.json")
    ap.add_argument("--boxfeat", default=r"D:/rgbt_data/work/boxfeat.json")
    ap.add_argument("--strat", default=r"D:/rgbt_data/work/strat.json")
    ap.add_argument("--out", default=r"C:/Users/Administrator/Desktop/RGBT跟踪课题/figures_v2")
    a = ap.parse_args()

    an = json.load(io.open(a.anatomy, encoding="utf-8"))
    print("anatomy:", a.anatomy)
    fig1(an, a.out)
    fig2(an, a.out)
    fig4(an, a.out)
    fig5(an, a.out)

    if os.path.isfile(a.boxfeat):
        bf = json.load(io.open(a.boxfeat, encoding="utf-8"))
        print("boxfeat:", a.boxfeat)
        fig3(bf, a.out)
    else:
        print("[skip] 没有 %s，F3 未生成" % a.boxfeat)

    if os.path.isfile(a.strat):
        st = json.load(io.open(a.strat, encoding="utf-8"))
        print("strat:", a.strat)
        fig6(st, a.out)
    else:
        print("[skip] 没有 %s，F6 未生成" % a.strat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
