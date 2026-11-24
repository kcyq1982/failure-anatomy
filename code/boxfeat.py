# -*- coding: utf-8 -*-
"""
boxfeat.py  --  失效可预测性：只用跟踪器自己的框序列预测"这一帧会不会失败"

为什么这样设计
--------------
原稿的可靠性门控吃的是 8 维**像素**统计量（亮度均值、暗通道、热红外梯度……），
需要原始图像。本轮拿不到 RGBT234 图像（HF 的 xet 后端在国内不通，7.67GB 也超出可用带宽），
但这不是死路：门控真正需要的是"能提前看出要失败"的**可观测信号**，
而跟踪器每帧输出的框本身就是一组信号——位移、尺度跳变、自重叠、方向翻转。
这些量与像素统计量在功能上同位（都是"当帧便宜可得、且与失效相关"），
换成它们不改变方法骨架，却让整条链变成纯 GT + 公开结果可验证。

特征（8 维，全部只用 <= t 时刻的预测框）
  disp1      归一化帧间位移  ||c_t - c_{t-1}|| / s_{t-1}
  disp2      归一化二步位移  ||c_t - c_{t-2}|| / s_{t-2}
  dscale     |log(s_t / s_{t-1})|           尺度变化率
  dar        |log(a_t) - log(a_{t-1})|      纵横比跳变
  selfov     1 - IoU(b_t, b_{t-1})          自身不连续度
  jit5       近 5 帧 disp1 的标准差          抖动
  flip       1 - cos(方向_t, 方向_{t-1})     方向翻转度
  relscale   s_t / median(s_{t-5..t-1})     相对近期尺度（>1 膨胀 / <1 收缩）

标签
  y_now   = IoU(pred_t, gt_t) < 0.5     同一帧的失效检测
  y_next  = IoU(pred_{t+1}, gt_{t+1}) < 0.5   用 t 的特征预警下一帧

评估
  按**序列**做 5 折分组划分。绝不按帧随机划分——同序列相邻帧高度相关，
  随机划分会把 AUC 抬到 0.99 那种不可信的水平。

用法
  python boxfeat.py --work D:/rgbt_data/work --out D:/rgbt_data/work/boxfeat.json
  python boxfeat.py --selftest
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anatomy import read_xywh, load_work, iou_xywh          # noqa: E402
from lamre_cpu import auc_score, fit_mlp, predict_mlp, calibration, standardize  # noqa: E402

FEATURES = ["disp1", "disp2", "dscale", "dar", "selfov", "jit5", "flip", "relscale"]
FAIL_IOU = 0.5


# ---------------------------------------------------------------------------
# 特征
# ---------------------------------------------------------------------------
def seq_features(pred, gt):
    """返回 (X[n,8], iou[n])。n = min(len(pred), len(gt))。"""
    n = min(len(pred), len(gt))
    if n < 3:
        return np.zeros((0, len(FEATURES))), np.zeros(0)
    p = np.asarray(pred[:n], dtype=np.float64)
    g = np.asarray(gt[:n], dtype=np.float64)

    w = np.clip(p[:, 2], 1e-6, None)
    h = np.clip(p[:, 3], 1e-6, None)
    s = np.sqrt(w * h)
    cx = p[:, 0] + p[:, 2] / 2.0
    cy = p[:, 1] + p[:, 3] / 2.0
    ar = np.log(h / w)

    X = np.zeros((n, len(FEATURES)), dtype=np.float64)

    # disp1 / direction
    d1 = np.zeros(n)
    ux = np.zeros(n)
    uy = np.zeros(n)
    if n > 1:
        dx = np.diff(cx)
        dy = np.diff(cy)
        dd = np.sqrt(dx * dx + dy * dy)
        d1[1:] = dd / np.maximum(s[:-1], 1e-6)
        nz = np.maximum(dd, 1e-6)
        ux[1:] = dx / nz
        uy[1:] = dy / nz
    X[:, 0] = d1

    # disp2
    d2 = np.zeros(n)
    if n > 2:
        d2[2:] = np.sqrt((cx[2:] - cx[:-2]) ** 2 + (cy[2:] - cy[:-2]) ** 2) / np.maximum(s[:-2], 1e-6)
    X[:, 1] = d2

    # dscale
    ds = np.zeros(n)
    ds[1:] = np.abs(np.log(np.maximum(s[1:], 1e-6) / np.maximum(s[:-1], 1e-6)))
    X[:, 2] = ds

    # dar
    da = np.zeros(n)
    da[1:] = np.abs(ar[1:] - ar[:-1])
    X[:, 3] = da

    # selfov
    so = np.zeros(n)
    if n > 1:
        ov = iou_xywh(p[1:], p[:-1])
        so[1:] = 1.0 - ov
    X[:, 4] = so

    # jit5
    jit = np.zeros(n)
    for t in range(2, n):
        lo = max(1, t - 4)
        jit[t] = float(np.std(d1[lo:t + 1]))
    X[:, 5] = jit

    # flip
    fl = np.zeros(n)
    if n > 2:
        dot = ux[1:] * ux[:-1] + uy[1:] * uy[:-1]
        fl[2:] = np.clip(1.0 - dot[1:], 0, 2)
    X[:, 6] = fl

    # relscale
    rs = np.ones(n)
    for t in range(2, n):
        lo = max(0, t - 5)
        med = float(np.median(s[lo:t]))
        if med > 1e-9:
            rs[t] = s[t] / med
    X[:, 7] = rs

    # 框含 NaN 时特征无意义，整行压 0 并留给下游由标签体现
    bad = ~np.isfinite(p).all(axis=1)
    X[bad] = 0.0

    iou = iou_xywh(p, g)
    return X, iou


def build_dataset(work, method_dir=None, stride=1):
    """汇总所有序列。返回 X, y_now, y_next, seq_id, iou。

    stride > 1 时在**序列内部**等间隔抽帧。两个作用：
      1. 相邻帧的特征几乎相同，全量训练等于把同一条样本重复几百遍，
         梯度被长序列主导；抽帧能让各序列权重更均衡。
      2. 明显降低时序自相关，AUC 不会被"记帧"抬高。
    特征仍然在全序列上算完再抽，窗口类特征（jit5 / relscale）不受影响。
    """
    gt, pred = load_work(work)
    methods = [method_dir] if method_dir else sorted(pred.keys())
    Xs, ynow, ynext, sids, ious, mnames = [], [], [], [], [], []
    for mi, m in enumerate(methods):
        if m not in pred:
            continue
        for si, s in enumerate(sorted(pred[m].keys())):
            if s not in gt:
                continue
            X, iou = seq_features(pred[m][s], gt[s])
            if len(iou) < 3:
                continue
            yn = (iou < FAIL_IOU).astype(np.float64)
            yx = np.concatenate([yn[1:], [np.nan]])
            keep = np.isfinite(yx)
            idx = np.where(keep)[0]
            if stride > 1:
                idx = idx[::stride]
            if len(idx) == 0:
                continue
            Xs.append(X[idx])
            ynow.append(yn[idx])
            ynext.append(yx[idx])
            # 序列 id 用 "方法#序列"：同一序列在不同方法下是不同样本轨迹
            sids.append(np.full(len(idx), si + mi * 100000, dtype=np.int64))
            ious.append(iou[idx])
            mnames.append(np.full(len(idx), mi, dtype=np.int64))
    if not Xs:
        return None
    return {
        "X": np.vstack(Xs),
        "y_now": np.concatenate(ynow),
        "y_next": np.concatenate(ynext),
        "seq": np.concatenate(sids),
        "iou": np.concatenate(ious),
        "method": np.concatenate(mnames),
        "methods": methods,
    }


# ---------------------------------------------------------------------------
# 分组交叉验证
# ---------------------------------------------------------------------------
def group_folds(groups, k=5, seed=0):
    """按组划分的折编号。同一组的所有样本必然落在同一折。"""
    uniq = np.unique(groups)
    rng = np.random.RandomState(seed)
    rng.shuffle(uniq)
    fold_of = dict((g, i % k) for i, g in enumerate(uniq))
    return np.array([fold_of[g] for g in groups], dtype=np.int64)


def cv_eval(X, y, groups, k=5, seed=0, hidden=32, epochs=2500, tag="", verbose=True):
    folds = group_folds(groups, k, seed)
    oof = np.full(len(y), np.nan)
    per_fold = []
    for f in range(k):
        te = folds == f
        tr = ~te
        if te.sum() == 0 or tr.sum() == 0:
            continue
        if len(np.unique(y[tr])) < 2:
            continue
        mu, sd = X[tr].mean(0), X[tr].std(0)
        sd = np.where(sd < 1e-9, 1.0, sd)
        Xtr = (X[tr] - mu) / sd
        Xte = (X[te] - mu) / sd
        import time as _t
        _t0 = _t.time()
        model = fit_mlp(Xtr, y[tr], hidden=hidden, epochs=epochs, seed=seed)
        pr = predict_mlp(model, Xte)
        oof[te] = pr
        if len(np.unique(y[te])) >= 2:
            a = float(auc_score(pr, y[te]))
            per_fold.append(a)
            if verbose:
                sys.stdout.write("      [%s] fold %d/%d  n_train=%d  AUC=%.4f  (%.0fs)\n"
                                 % (tag, f + 1, k, int(tr.sum()), a, _t.time() - _t0))
                sys.stdout.flush()
    ok = np.isfinite(oof)
    pooled = float(auc_score(oof[ok], y[ok])) if len(np.unique(y[ok])) >= 2 else None
    return oof, pooled, per_fold, folds


def single_feature_auc(X, y, names=FEATURES):
    out = {}
    for i, n in enumerate(names):
        v = X[:, i]
        if len(np.unique(y)) < 2:
            out[n] = None
            continue
        out[n] = float(auc_score(v, y))
    return out


def n_params(hidden=32, d=8):
    return d * hidden + hidden + hidden + 1


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def run(work, out_json=None, k=5, stride=3, epochs=1200, verbose=True):
    ds = build_dataset(work, stride=stride)
    if ds is None:
        print("[FAIL] 没有可用序列")
        return 1
    X, y_now, y_next = ds["X"], ds["y_now"], ds["y_next"]
    if verbose:
        print("样本 %d 帧 (stride=%d)  特征 %d 维  方法 %s"
              % (len(X), stride, X.shape[1], ds["methods"]))
        print("失效率(now)=%.2f%%  (next)=%.2f%%"
              % (100.0 * y_now.mean(), 100.0 * y_next.mean()))

    res = {"n_samples": int(len(X)), "stride": stride, "epochs": epochs,
           "features": FEATURES,
           "n_params": n_params(), "fail_rate_now": float(y_now.mean()),
           "fail_rate_next": float(y_next.mean()), "k_folds": k,
           "methods": ds["methods"], "targets": {}}

    for tname, y in (("now", y_now), ("next", y_next)):
        if verbose:
            print("   训练中（%s 目标）..." % tname)
            sys.stdout.flush()
        oof, pooled, per_fold, folds = cv_eval(X, y, ds["seq"], k=k,
                                               epochs=epochs, tag=tname)
        ok = np.isfinite(oof)
        cal = calibration(oof[ok], y[ok], bins=8)
        uni = single_feature_auc(X, y)
        # 随机基线
        rng = np.random.RandomState(0)
        rand_auc = float(auc_score(rng.rand(len(y)), y))
        res["targets"][tname] = {
            "auc_pooled": pooled,
            "auc_per_fold": per_fold,
            "auc_mean_fold": float(np.mean(per_fold)) if per_fold else None,
            "auc_std_fold": float(np.std(per_fold)) if per_fold else None,
            "auc_random": rand_auc,
            "auc_single_feature": uni,
            "calibration": cal,
            "n_eval": int(ok.sum()),
        }
        if verbose:
            print("\n-- 目标 %s --" % tname)
            print("   分组 5 折 AUC = %s (均值 %s ± %s)  随机基线 %.3f"
                  % ("%.4f" % pooled if pooled else "n/a",
                     "%.4f" % np.mean(per_fold) if per_fold else "n/a",
                     "%.4f" % np.std(per_fold) if per_fold else "n/a",
                     rand_auc))
            top = sorted(((v, kk) for kk, v in uni.items() if v is not None), reverse=True)
            print("   单特征 AUC 前三: " + ", ".join("%s=%.3f" % (kk, v) for v, kk in top[:3]))

    if out_json:
        d = os.path.dirname(out_json)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with io.open(out_json, "w", encoding="utf-8") as fp:
            json.dump(res, fp, indent=1, ensure_ascii=False)
        if verbose:
            print("\n写出 -> %s" % out_json.replace("\\", "/"))
    return 0


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------
def selftest():
    ok = True

    def chk(name, cond, extra=""):
        print("  [%s] %-48s %s" % ("OK" if cond else "XX", name, extra))
        return cond

    # 1 静止完美跟踪 -> 特征全 ~0，IoU 全 1
    g = np.tile(np.array([[10.0, 10.0, 20.0, 20.0]]), (6, 1))
    X, iou = seq_features(g, g)
    ok &= chk("完美跟踪 IoU 全 1", np.allclose(iou, 1.0))
    ok &= chk("完美跟踪 disp1 = 0", np.allclose(X[:, 0], 0.0))
    ok &= chk("完美跟踪 selfov = 0", np.allclose(X[:, 4], 0.0))
    ok &= chk("完美跟踪 relscale = 1", np.allclose(X[2:, 7], 1.0))

    # 2 每帧右移半个尺度 -> disp1 = 0.5
    p = np.array([[i * 10.0, 10.0, 20.0, 20.0] for i in range(6)])
    X2, _ = seq_features(p, p)
    ok &= chk("每帧移半尺度 disp1 = 0.5", abs(X2[1, 0] - 0.5) < 1e-9, "%.4f" % X2[1, 0])
    ok &= chk("二步位移 disp2 = 1.0", abs(X2[2, 1] - 1.0) < 1e-9, "%.4f" % X2[2, 1])

    # 3 尺度翻倍 -> dscale = log2
    p3 = np.array([[10, 10, 20, 20], [10, 10, 40, 40], [10, 10, 40, 40]], dtype=np.float64)
    X3, _ = seq_features(p3, p3)
    ok &= chk("尺度翻倍 dscale = ln2", abs(X3[1, 2] - np.log(2.0)) < 1e-9, "%.4f" % X3[1, 2])

    # 4 selfov：完全不重叠 -> 1
    p4 = np.array([[0, 0, 10, 10], [100, 100, 10, 10], [100, 100, 10, 10]], dtype=np.float64)
    X4, _ = seq_features(p4, p4)
    ok &= chk("不重叠 selfov = 1", abs(X4[1, 4] - 1.0) < 1e-9)

    # 5 方向翻转：先向右再向左 -> flip = 2
    p5 = np.array([[0, 0, 10, 10], [10, 0, 10, 10], [0, 0, 10, 10]], dtype=np.float64)
    X5, _ = seq_features(p5, p5)
    ok &= chk("方向 180 度翻转 flip = 2", abs(X5[2, 6] - 2.0) < 1e-6, "%.4f" % X5[2, 6])

    # 6 参数只从历史来：把 t 之后的帧改掉，t 时刻特征不变（防未来泄漏）
    p6 = np.array([[i * 5.0, 0, 10, 10] for i in range(8)])
    Xa, _ = seq_features(p6, p6)
    p6b = p6.copy()
    p6b[5:] = np.array([999.0, 999.0, 5.0, 5.0])
    Xb, _ = seq_features(p6b, p6b)
    ok &= chk("t 时刻特征不含未来信息", np.allclose(Xa[:5], Xb[:5]))

    # 7 分组折：同组不跨折
    groups = np.repeat(np.arange(20), 10)
    folds = group_folds(groups, k=5, seed=0)
    bad = 0
    for gval in np.unique(groups):
        if len(np.unique(folds[groups == gval])) != 1:
            bad += 1
    ok &= chk("同序列不跨折", bad == 0, "违例 %d 组" % bad)

    # 8 AUC 方向性
    sc = np.array([0.1, 0.2, 0.8, 0.9])
    lb = np.array([0, 0, 1, 1])
    ok &= chk("AUC 完全可分 = 1", abs(auc_score(sc, lb) - 1.0) < 1e-9)
    ok &= chk("AUC 反向 = 0", abs(auc_score(-sc, lb) - 0.0) < 1e-9)

    # 9 参数量
    ok &= chk("参数量 8->32->1 = 321", n_params() == 321, str(n_params()))

    print("\nselftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=r"D:/rgbt_data/work")
    ap.add_argument("--out", default=None)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--stride", type=int, default=6, help="序列内抽帧间隔，1=全量")
    ap.add_argument("--epochs", type=int, default=700)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    out = a.out or os.path.join(a.work, "boxfeat.json")
    return run(a.work, out, k=a.k, stride=a.stride, epochs=a.epochs)


if __name__ == "__main__":
    sys.exit(main())
