#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
lamre_cpu.py — 8 维像素统计量能否预测跟踪失败？（纯 numpy，CPU，几分钟）

    # 先跑 diagnose.py 产出样本
    python diagnose.py --gt /data/RGBT234 --pred /data/results/ViPT \
        --method ViPT --samples-out samples_ViPT.npz --out diag_ViPT.json

    # 再训预测器
    python lamre_cpu.py --samples samples_ViPT.npz --out lamre_ViPT.json

    # 验证训练循环与 AUC 计算（合成数据，不可发表）
    python lamre_cpu.py --selftest

为什么是「1 维失败概率」而不是原稿的「2 维 softmax 可靠度」：

原设计要输出 (r_rgb, r_ir) 两个模态各自的可靠度，那就必须知道每个模态**单独**跟踪
时的表现。公开结果只给融合后的框，没有单模态跟踪结果；若用「框内 vs 框外的对比度」
去造那个真值，等于用统计量造目标再用统计量预测目标 —— 循环论证，审稿人一问就穿。

所以这里把主张收窄到可证的那一半：
    8 个廉价统计量 → 该帧会不会失败（IoU < 0.5）
这一条能完全用公开数据验证，而且正是「按可靠度路由」的前提。
参数量 8×32+32+32+1 = 321，与原稿「0.35 K」同一量级，§3.6 那句「低于百分之一」仍成立。

报告四件事：
  1. 单变量 AUC —— 哪个统计量单独就有判别力（Fig.5a 的素材）
  2. 多变量 AUC —— 8 个合起来能到多少
  3. 分箱校准 —— 预测概率 vs 实际失败率（Fig.5b 的素材，必须单调）
  4. 留出集表现 —— 防止「在自己训练集上 AUC 0.95」这种自欺
"""
import argparse
import json
import sys

import numpy as np

NAMES = ["mu_l", "sd_l", "dcp", "ge_rgb", "contrast", "ge_ir", "snr", "hot"]


# ---------------------------------------------------------------- 工具
def auc_score(score, label):
    """ROC-AUC（Mann-Whitney U，处理并列用平均秩）

    注意：n1/n0 必须转 float。在 Windows 上 label.sum() 返回 int32，
    十几万样本时 n1*n0 约 4.6e9 会溢出成负数，AUC 算出 5.69 这种荒谬值。
    小样本自检永远测不出来，只有真数据才暴露。
    """
    score = np.asarray(score, float)
    label = np.asarray(label, bool)
    n1 = float(label.sum())
    n0 = float((~label).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score), float)
    ranks[order] = np.arange(1, len(score) + 1)
    # 并列取平均秩
    s_sorted = score[order]
    i = 0
    while i < len(s_sorted):
        j = i
        while j + 1 < len(s_sorted) and s_sorted[j + 1] == s_sorted[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    return float((ranks[label].sum() - n1 * (n1 + 1.0) / 2.0) / (n1 * n0))


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def standardize(S, mu=None, sd=None):
    if mu is None:
        mu, sd = S.mean(0), S.std(0) + 1e-8
    return (S - mu) / sd, mu, sd


# ---------------------------------------------------------------- 模型
def fit_logreg(S, y, lr=0.5, epochs=3000, l2=1e-3):
    """带 L2 的逻辑回归，全批量梯度下降。返回 (w, b)。"""
    n, d = S.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(epochs):
        p = sigmoid(S @ w + b)
        g = p - y
        w -= lr * (S.T @ g / n + l2 * w)
        b -= lr * g.mean()
    return w, b


def fit_mlp(S, y, hidden=32, epochs=4000, lr=0.15, l2=1e-4, seed=0, dtype=np.float32):
    """8→hidden→1，ReLU + sigmoid，手写反向传播。返回权重字典。

    dtype 默认 float32：这批数据 n 十几万，float64 下内存带宽是主要瓶颈，
    换 float32 实测约 1.6 倍加速，对最终 AUC 的影响在小数点后第四位。
    """
    rng = np.random.default_rng(seed)
    S = np.asarray(S, dtype=dtype)
    y = np.asarray(y, dtype=dtype)
    n, d = S.shape
    W1 = rng.normal(0, np.sqrt(2.0 / d), (d, hidden)).astype(dtype)
    b1 = np.zeros(hidden, dtype=dtype)
    W2 = rng.normal(0, np.sqrt(2.0 / hidden), (hidden, 1)).astype(dtype)
    b2 = np.zeros(1, dtype=dtype)

    for ep in range(epochs):
        z1 = S @ W1 + b1
        h = np.maximum(z1, 0)
        p = sigmoid((h @ W2 + b2).ravel())
        g = (p - y).reshape(-1, 1) / dtype(n)   # dL/dz2

        gW2 = h.T @ g + l2 * W2
        gb2 = g.sum(0)
        gh = g @ W2.T
        gz1 = gh * (z1 > 0)
        gW1 = S.T @ gz1 + l2 * W1
        gb1 = gz1.sum(0)

        W2 -= lr * gW2
        b2 -= lr * gb2
        W1 -= lr * gW1
        b1 -= lr * gb1
    return dict(W1=W1, b1=b1, W2=W2, b2=b2)


def predict_mlp(model, S):
    S = np.asarray(S, dtype=model["W1"].dtype)
    h = np.maximum(S @ model["W1"] + model["b1"], 0)
    return sigmoid((h @ model["W2"] + model["b2"]).ravel())


# ---------------------------------------------------------------- 校准
def calibration(p, y, bins=5):
    """按预测概率分位分箱，返回每箱的（平均预测, 实际失败率, 样本数）。"""
    order = np.argsort(p)
    p, y = p[order], y[order]
    out = []
    for idx in np.array_split(np.arange(len(p)), bins):
        if len(idx) == 0:
            continue
        out.append(dict(n=int(len(idx)),
                        pred=float(p[idx].mean()),
                        actual=float(y[idx].mean())))
    return out


# ---------------------------------------------------------------- 主流程
def run(S, y, seed=0, verbose=True):
    S = np.asarray(S, float)
    y = np.asarray(y, float)
    fail = (y < 0.5).astype(float)          # 失败标签

    if fail.mean() in (0.0, 1.0):
        raise SystemExit("样本里全成功或全失败，无法训练。检查预测结果是否正常。")

    # 固定随机划分：80% 训练 / 20% 留出
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(S))
    cut = int(len(S) * 0.8)
    tr, te = idx[:cut], idx[cut:]

    Str, mu, sd = standardize(S[tr])
    Ste, _, _ = standardize(S[te], mu, sd)

    # 1) 单变量 AUC（方向取绝对值最大那一侧）
    uni = {}
    for j, nm in enumerate(NAMES):
        a = auc_score(S[te, j], fail[te])
        uni[nm] = dict(auc=round(a, 4), auc_flipped=round(1 - a, 4))

    # 2) 逻辑回归
    w, b = fit_logreg(Str, fail[tr])
    p_lr = sigmoid(Ste @ w + b)
    auc_lr = auc_score(p_lr, fail[te])

    # 3) MLP
    model = fit_mlp(Str, fail[tr], seed=seed)
    p_mlp = predict_mlp(model, Ste)
    auc_mlp = auc_score(p_mlp, fail[te])

    # 4) 校准（用留出集）
    cal = calibration(p_mlp, fail[te], bins=5)

    res = dict(
        n_total=int(len(S)), n_train=int(len(tr)), n_test=int(len(te)),
        fail_rate=float(fail.mean()),
        univariate_auc=uni,
        logreg=dict(auc=round(float(auc_lr), 4),
                    weights={n: round(float(v), 4) for n, v in zip(NAMES, w)},
                    bias=round(float(b), 4)),
        mlp=dict(auc=round(float(auc_mlp), 4), hidden=32,
                 params=int(S.shape[1] * 32 + 32 + 32 + 1)),
        calibration=cal,
    )

    if verbose:
        print(f"样本 {len(S)}  （训练 {len(tr)} / 留出 {len(te)}），失败率 {fail.mean()*100:.1f}%")
        print("\n单变量 AUC（留出集）：")
        for nm, v in sorted(uni.items(), key=lambda kv: -max(kv[1]["auc"],
                                                            kv[1]["auc_flipped"])):
            best = max(v["auc"], v["auc_flipped"])
            d = "+" if v["auc"] >= 0.5 else "−"
            print(f"  {nm:10s} {best:.3f}  {d}")
        print(f"\n逻辑回归 AUC : {auc_lr:.4f}")
        print(f"MLP(8→32→1)  : {auc_mlp:.4f}  参数 {res['mlp']['params']}")
        print("\n校准（预测失败概率 vs 实际失败率）：")
        for c in cal:
            print(f"  n={c['n']:5d}  预测 {c['pred']*100:5.1f}%  "
                  f"实际 {c['actual']*100:5.1f}%")
        mono = all(cal[i]["actual"] <= cal[i + 1]["actual"] + 0.05
                   for i in range(len(cal) - 1))
        print(f"\n校准单调性：{'通过（低风险箱确实更少失败）' if mono else '未通过'}")
        if not mono:
            print("  → 若未通过，Fig.5b 不能画成「预测越可靠失败越少」，要么换分箱，要么改正文。")
    return res, p_mlp, fail[te]


# ---------------------------------------------------------------- 自检
def selftest():
    """合成数据：已知 mu_l 越低失败越多，验证训练与 AUC 能把这个关系找回来。"""
    rng = np.random.default_rng(0)
    n = 4000
    mu_l = rng.uniform(0, 1, n)
    noise = rng.normal(0, 0.35, n)
    logit = -3.0 + 4.0 * mu_l + noise
    y = (logit > 0).astype(float)
    S = np.clip(rng.normal(0.5, 0.2, (n, 8)), 0, 1)
    S[:, 0] = mu_l                                  # 第 0 维（mu_l）是真信号
    iou = np.clip(y * 0.6 + rng.normal(0, 0.2, n) + 0.2, 0, 1)

    res, p, f = run(S, iou, seed=0, verbose=True)
    ok = True
    ok &= res["mlp"]["auc"] > 0.75
    ok &= res["univariate_auc"]["mu_l"]["auc_flipped"] > 0.7
    ok &= abs(res["mlp"]["params"] - 321) < 1
    print(f"\n[检查] MLP AUC {res['mlp']['auc']:.3f} > 0.75：{res['mlp']['auc'] > 0.75}")
    print(f"[检查] mu_l 反向 AUC {res['univariate_auc']['mu_l']['auc_flipped']:.3f} > 0.7："
          f"{res['univariate_auc']['mu_l']['auc_flipped'] > 0.7}")
    print(f"[检查] 参数量 {res['mlp']['params']}（应 321）：{abs(res['mlp']['params']-321) < 1}")
    print("\n" + ("训练循环与 AUC 计算正确。合成数据仅供自检，不可发表。"
                  if ok else "有失败项"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", help="diagnose.py --samples-out 产出的 npz")
    ap.add_argument("--out", default="lamre_result.json")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not a.samples:
        ap.error("需要 --samples，或用 --selftest")

    z = np.load(a.samples)
    S, y = z["S"], z["y"]
    print(f"读入 {a.samples}：S{S.shape}  y{y.shape}")
    res, _, _ = run(S, y, a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(f"\n写入 {a.out}")


if __name__ == "__main__":
    main()
