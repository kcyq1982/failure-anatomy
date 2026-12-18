#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
fan_temporal.py -- Failure Anticipation Network (FAN): 时序失效预测器

做了什么：
  原论文的 boxfeat.py 把每一帧当成独立样本，用 8 个统计量 + 321 参数 MLP
  预测 IoU<0.5。本模块把同一个序列的连续 T 帧作为一个窗口喂给时序模型，
  输出三件事：
    1) 当前帧是否失效（对照原 MLP 的 now 任务）
    2) 下一帧是否失效（对照原 MLP 的 next 任务）
    3) 失效形状三分类 lost / drift / scale（原 anatomy.fail_shape 的标签）

为什么这是新方法（而不是换个网络）：
  - 失效是累积过程。jit5 只看过去 5 帧的抖动，relscale 只看一个比值；
    时序模型能直接看到"尺度连续 12 帧单向漂移"这种单帧特征看不到的模式。
  - 多任务：形状标签来自 GT，不是从预测框自造的，避开循环论证。
  - 数据完全复用现有 work/ 目录，不需要新标注、不需要图像、不需要 GPU。

模型：
  LayerNorm -> Conv1d(8->32,k=3,causal) -> GELU -> Conv1d(32->32,k=3,dilation=2)
  -> GELU -> 取最后一步 -> 三个 Linear head
  参数量约 8*32+32*32*2 + 32*3 + ... ~ 3.5K，仍属轻量。

评估：
  按序列分组 5 折（与原 boxfeat.py 一致，防止同一序列跨折泄漏），
  报告 now/next 的 AUC、三分类 macro-F1、以及按形状拆分的 AUC。

用法：
  python fan_temporal.py --selftest
  python fan_temporal.py --work work --out results/fan.json --epochs 60
"""

from __future__ import print_function

import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import torch
    import torch.nn as nn
    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False

from anatomy import read_xywh, load_work, fail_shape, FAIL_IOU   # noqa: E402
from boxfeat import seq_features, FEATURES                        # noqa: E402
from lamre_cpu import auc_score, standardize                      # noqa: E402

T_DEFAULT = 16
HIDDEN = 32


# ---------------------------------------------------------------------------
# 数据：把逐帧特征切成时序窗口
# ---------------------------------------------------------------------------
def build_windows(work, method_dir=None, T=T_DEFAULT, stride=1):
    """返回 dict: X (N,T,8), y_now, y_next, y_shape, seq, method, methods

    窗口 X[i] = 第 t-T+1 .. t 帧的 8 维特征，标签取第 t 帧。
    序列左侧不足 T 帧的位置用第一个特征补齐。
    y_shape: -1 表示未失效；0=lost, 1=drift, 2=scale。
    """
    gt, pred = load_work(work)
    methods = [method_dir] if method_dir else sorted(pred.keys())
    Xs, yn, yx, ys, sids, mids = [], [], [], [], [], []
    for mi, m in enumerate(methods):
        if m not in pred:
            continue
        for si, s in enumerate(sorted(pred[m].keys())):
            if s not in gt:
                continue
            p, g = pred[m][s], gt[s]
            F, iou = seq_features(p, g)
            if len(iou) < T + 2:
                continue
            shape, _, _ = fail_shape(p, g, iou)
            ynow = (iou < FAIL_IOU).astype(np.float64)
            ynext = np.concatenate([ynow[1:], [np.nan]])
            keep = np.where(np.isfinite(ynext))[0]
            if stride > 1:
                keep = keep[::stride]
            for t in keep:
                t = int(t)
                lo = max(0, t - T + 1)
                win = F[lo:t + 1]
                if len(win) < T:
                    win = np.vstack([np.repeat(win[:1], T - len(win), axis=0), win])
                Xs.append(win)
                yn.append(ynow[t])
                yx.append(ynext[t])
                ys.append(shape[t])
                sids.append(si + mi * 100000)
                mids.append(mi)
    if not Xs:
        return None
    return {
        "X": np.asarray(Xs, dtype=np.float64),
        "y_now": np.asarray(yn, dtype=np.float64),
        "y_next": np.asarray(yx, dtype=np.float64),
        "y_shape": np.asarray(ys, dtype=np.int64),
        "seq": np.asarray(sids, dtype=np.int64),
        "method": np.asarray(mids, dtype=np.int64),
        "methods": methods,
        "features": FEATURES,
        "T": T,
    }


def group_folds(groups, k=5, seed=0):
    uniq = np.unique(groups)
    rng = np.random.RandomState(seed)
    rng.shuffle(uniq)
    fold_of = {g: i % k for i, g in enumerate(uniq)}
    return np.asarray([fold_of[g] for g in groups], dtype=np.int64)


# ---------------------------------------------------------------------------
# 模型
# ---------------------------------------------------------------------------
if HAS_TORCH:
    class FAN(nn.Module):
        def __init__(self, d_in=8, hidden=HIDDEN, drop=0.1):
            super(FAN, self).__init__()
            self.norm = nn.LayerNorm(d_in)
            self.c1 = nn.Conv1d(d_in, hidden, kernel_size=3, padding=1)
            self.c2 = nn.Conv1d(hidden, hidden, kernel_size=3, padding=2, dilation=2)
            self.gelu = nn.GELU()
            self.drop = nn.Dropout(drop)
            self.h_now = nn.Linear(hidden, 1)
            self.h_next = nn.Linear(hidden, 1)
            self.h_shape = nn.Linear(hidden, 3)

        def forward(self, x):
            # x: (B,T,D) -> (B,D,T)
            z = self.norm(x).transpose(1, 2)
            z = self.drop(self.gelu(self.c1(z)))
            z = self.drop(self.gelu(self.c2(z)))
            z = z[:, :, -1]                      # 因果：只看当前及之前
            return self.h_now(z).squeeze(-1), self.h_next(z).squeeze(-1), self.h_shape(z)

        def n_params(self):
            return sum(p.numel() for p in self.parameters())


def fit_fan(Xtr, yntr, yxtr, ystr, Xva, ynva, epochs=60, lr=1e-3, seed=0, verbose=True):
    torch.manual_seed(seed)
    model = FAN(d_in=Xtr.shape[-1])
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    bce = nn.BCEWithLogitsLoss()
    ce = nn.CrossEntropyLoss()

    Xt = torch.tensor(Xtr, dtype=torch.float32)
    ynt = torch.tensor(yntr, dtype=torch.float32)
    yxt = torch.tensor(yxtr, dtype=torch.float32)
    mask = torch.tensor(ystr >= 0, dtype=torch.bool)
    yst = torch.tensor(np.maximum(ystr, 0), dtype=torch.long)
    Xv = torch.tensor(Xva, dtype=torch.float32)

    best_auc, best_state, bad = -1.0, None, 0
    n = len(Xt)
    rng = np.random.RandomState(seed)
    for ep in range(epochs):
        model.train()
        idx = rng.permutation(n)
        total = 0.0
        for i in range(0, n, 256):
            b = idx[i:i + 256]
            pn, px, ps = model(Xt[b])
            loss = bce(pn, ynt[b]) + bce(px, yxt[b])
            if mask[b].any():
                loss = loss + 0.5 * ce(ps[mask[b]], yst[b][mask[b]])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(b)
        model.eval()
        with torch.no_grad():
            pv, _, _ = model(Xv)
            auc = auc_score(pv.numpy(), ynva)
        if auc > best_auc + 1e-4:
            best_auc = auc
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            bad = 0
        else:
            bad += 1
        if verbose and (ep + 1) % 20 == 0:
            print("    ep %3d loss %.4f  val_auc %.4f" % (ep + 1, total / n, auc))
        if bad >= 15:
            break
    model.load_state_dict(best_state)
    return model


def predict_fan(model, X, batch=2048):
    model.eval()
    outs = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            x = torch.tensor(X[i:i + batch], dtype=torch.float32)
            pn, px, ps = model(x)
            outs.append((pn.numpy(), px.numpy(), ps.numpy()))
    return (np.concatenate([o[0] for o in outs]),
            np.concatenate([o[1] for o in outs]),
            np.concatenate([o[2] for o in outs]))


# ---------------------------------------------------------------------------
# 5 折分组 CV
# ---------------------------------------------------------------------------
def cv_eval(d, epochs=60, seed=0, verbose=True):
    X, yn, yx, ys, grp = d["X"], d["y_now"], d["y_next"], d["y_shape"], d["seq"]
    # 标准化在折外做（只用训练折统计），避免泄漏
    folds = group_folds(grp, k=5, seed=seed)
    oof_now = np.full(len(yn), np.nan)
    oof_next = np.full(len(yx), np.nan)
    oof_shape = np.full((len(ys), 3), np.nan)

    for f in range(5):
        tr, va = np.where(folds != f)[0], np.where(folds == f)[0]
        mu, sd = X[tr].mean(axis=(0, 1)), X[tr].std(axis=(0, 1)) + 1e-8
        Xt = (X[tr] - mu) / sd
        Xv = (X[va] - mu) / sd
        model = fit_fan(Xt, yn[tr], yx[tr], ys[tr], Xv, yn[va],
                        epochs=epochs, seed=seed + f, verbose=verbose and f == 0)
        pn, px, ps = predict_fan(model, Xv)
        oof_now[va] = pn
        oof_next[va] = px
        oof_shape[va] = ps
        if verbose:
            print("  fold %d  AUC(now)=%.4f" % (f, auc_score(pn, yn[va])))

    ok = np.isfinite(oof_now)
    res = {
        "n_samples": int(len(yn)), "T": d["T"], "n_params": FAN(d_in=X.shape[-1]).n_params(),
        "k_folds": 5, "epochs": epochs,
        "auc_now": float(auc_score(oof_now[ok], yn[ok])),
        "auc_next": float(auc_score(oof_next[ok], yx[ok])),
    }
    # 形状：只在失效帧上评估；macro-F1
    fail = ys >= 0
    pred_cls = np.argmax(oof_shape[fail], axis=1)
    true_cls = ys[fail]
    f1s = []
    for c in range(3):
        tp = int(((pred_cls == c) & (true_cls == c)).sum())
        fp = int(((pred_cls == c) & (true_cls != c)).sum())
        fn = int(((pred_cls != c) & (true_cls == c)).sum())
        f1s.append(2.0 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0)
    res["shape_macro_f1"] = float(np.mean(f1s))
    res["shape_f1"] = {"lost": f1s[0], "drift": f1s[1], "scale": f1s[2]}
    res["shape_counts"] = {k: int((ys == i).sum()) for i, k in enumerate(["lost", "drift", "scale"])}
    # 按形状拆 AUC：把该形状的失效帧当正例，其它失效帧当负例
    per_shape = {}
    for c, name in enumerate(["lost", "drift", "scale"]):
        m = fail & (ys == c)
        neg = fail & (ys != c)
        idx = m | neg
        if m.sum() and neg.sum():
            per_shape[name] = float(auc_score(oof_now[idx], (ys[idx] == c).astype(float)))
    res["auc_now_per_shape"] = per_shape
    return res


# ---------------------------------------------------------------------------
# 自检：合成数据，不冒充真实结果
# ---------------------------------------------------------------------------
def selftest():
    print("FAN selftest (synthetic, NOT publishable)")
    torch.manual_seed(0)
    rng = np.random.RandomState(0)
    nseq, nfr = 12, 120
    Xs, yn, yx, ys, sg = [], [], [], [], []
    for s in range(nseq):
        # 平滑随机游走 + 周期性失效注入
        base = np.cumsum(rng.randn(nfr, 8) * 0.05, axis=0)
        # 标签由特征驱动：周期性漂移强度 -> 失效，模型才学得到东西
        drive = np.sin(np.arange(nfr) / 9.0 + s)
        signal = drive[:, None] * np.array([1, .5, .3, 0, 0, 1, .4, .2])[None, :]
        F = base + signal
        fail = drive > 0.45
        shape = np.full(nfr, -1, dtype=np.int64)
        idx = np.where(fail)[0]
        shape[idx] = rng.randint(0, 3, size=len(idx))
        ynow = fail.astype(float)
        ynext = np.concatenate([ynow[1:], [np.nan]])
        for t in range(T_DEFAULT - 1, nfr - 1):
            lo = t - T_DEFAULT + 1
            Xs.append(F[lo:t + 1])
            yn.append(ynow[t])
            yx.append(ynext[t])
            ys.append(shape[t])
            sg.append(s)
    d = {
        "X": np.asarray(Xs), "y_now": np.asarray(yn), "y_next": np.asarray(yx),
        "y_shape": np.asarray(ys, dtype=np.int64), "seq": np.asarray(sg),
        "T": T_DEFAULT,
    }
    r = cv_eval(d, epochs=12, verbose=False)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    assert r["auc_now"] > 0.5, "AUC 未高于随机，训练可能有问题"
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", help="work/ 目录（含 gt/ 与 pred/）")
    ap.add_argument("--out", default="results/fan.json")
    ap.add_argument("--method", default=None)
    ap.add_argument("--T", type=int, default=T_DEFAULT)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return
    if not HAS_TORCH:
        raise SystemExit("需要 torch：pip install torch")
    if not a.work:
        raise SystemExit("需要 --work 指向含 gt/ 与 pred/ 的目录")
    d = build_windows(a.work, a.method, T=a.T, stride=a.stride)
    if d is None:
        raise SystemExit("没有构造出任何窗口，检查 work/ 目录")
    print("样本 %d  T=%d" % (len(d["y_now"]), d["T"]))
    r = cv_eval(d, epochs=a.epochs)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fp:
        json.dump(r, fp, ensure_ascii=False, indent=1)
    print("写出", a.out)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
