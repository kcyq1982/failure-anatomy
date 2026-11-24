# -*- coding: utf-8 -*-
"""
strat_eval.py  --  失效形态分层可预测性

要回答的问题
------------
boxfeat.py 用 8 维框动态特征做同帧失效检测，AUC 约 0.67——中等，不算强。
为什么？一个合理的假设是：失效有三种形态，而它们对"框动态"的可见性完全不同。

  lost  框整体跑飞（中心偏 > 半个目标尺度）：位移、尺度都可能依然平滑，
        因为它自信地跟着错误目标走。框动态看不出异常。
  drift 中心大致还对，只是重叠不足：表现为持续的轻微错位，框动态有迹可循。
  scale 中心很准但尺度严重不符：尺度的逐帧跳变直接反映在 dscale / relscale 上。

若该假设成立，则 AUC(lost) 应显著低于 AUC(drift) 与 AUC(scale)。
这条结论决定论文走向：它说明"零成本信号不够用，必须引入模态证据"，
而不是"我们的轻量模块性能一般"。

做法
----
训练与分组不变（同 boxfeat：按序列 5 折、stride 抽帧），
只用同一批 out-of-fold 预测，分别在三种子集上算 AUC：

  lost  vs ok   正样本 = lost 帧，    负样本 = 成功帧
  drift vs ok   正样本 = drift 帧，   负样本 = 成功帧
  scale vs ok   正样本 = scale 帧，   负样本 = 成功帧

用法
  python strat_eval.py --work D:/rgbt_data/work --out D:/rgbt_data/work/strat.json
  python strat_eval.py --selftest
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anatomy import read_xywh, iou_xywh, fail_shape, FAIL_IOU      # noqa: E402
from lamre_cpu import auc_score, fit_mlp, predict_mlp, calibration  # noqa: E402
from boxfeat import FEATURES, seq_features, group_folds            # noqa: E402

SHAPE_NAMES = ["lost", "drift", "scale"]


def collect(work, stride=6):
    """逐序列算特征、IoU、失效形态，返回扁平数组。"""
    gt_dir = os.path.join(work, "gt")
    pred_root = os.path.join(work, "pred")
    seqs = sorted(x[:-4] for x in os.listdir(gt_dir) if x.endswith(".txt"))
    methods = sorted(d for d in os.listdir(pred_root)
                     if os.path.isdir(os.path.join(pred_root, d)))
    Xs, ys, sids, shs, ios, ms = [], [], [], [], [], []
    for mi, m in enumerate(methods):
        for si, s in enumerate(seqs):
            pg = os.path.join(pred_root, m, s + ".txt")
            gg = os.path.join(gt_dir, s + ".txt")
            if not (os.path.isfile(pg) and os.path.isfile(gg)):
                continue
            p, g = read_xywh(pg), read_xywh(gg)
            n = min(len(p), len(g))
            if n < 3:
                continue
            X, iou = seq_features(p[:n], g[:n])
            shape, _, _ = fail_shape(p[:n], g[:n], iou)
            y = (iou < FAIL_IOU).astype(np.float64)
            idx = np.arange(n)[::stride]
            # 前两帧特征无历史，剔除
            idx = idx[idx >= 2]
            if len(idx) == 0:
                continue
            Xs.append(X[idx]); ys.append(y[idx]); shs.append(shape[idx])
            sids.append(np.full(len(idx), si + mi * 100000, dtype=np.int64))
            ios.append(iou[idx]); ms.append(np.full(len(idx), mi, dtype=np.int64))
    if not Xs:
        return None
    return dict(X=np.vstack(Xs), y=np.concatenate(ys), seq=np.concatenate(sids),
                shape=np.concatenate(shs), iou=np.concatenate(ios),
                method=np.concatenate(ms), methods=methods)


def strat_auc(oof, y, shape, k=5, seed=0, epochs=700, hidden=32, verbose=True):
    """用同一批 oof 预测，按失效形态子集分别算 AUC。"""
    ok = y < 0.5          # 成功帧
    out = {}
    for sid, name in enumerate(SHAPE_NAMES):
        pos = shape == sid
        sel = pos | ok
        yy = y[sel]
        pp = oof[sel]
        if len(np.unique(yy)) < 2 or pos.sum() < 30:
            out[name] = {"auc": None, "n_pos": int(pos.sum()), "n_neg": int(ok.sum())}
            continue
        out[name] = {
            "auc": float(auc_score(pp, yy)),
            "n_pos": int(pos.sum()),
            "n_neg": int(ok.sum()),
        }
        if verbose:
            print("  %-6s vs ok : AUC=%.4f   pos=%d  neg=%d"
                  % (name, out[name]["auc"], out[name]["n_pos"], out[name]["n_neg"]))
    # 参考：全体合并（就是 boxfeat 的口径）
    out["all"] = {"auc": float(auc_score(oof, y)) if len(np.unique(y)) > 1 else None,
                  "n_pos": int((y >= 0.5).sum()), "n_neg": int(ok.sum())}
    if verbose:
        print("  all    vs ok : AUC=%.4f" % out["all"]["auc"])
    return out


def run(work, out_json=None, stride=6, epochs=700, k=5, verbose=True):
    d = collect(work, stride=stride)
    if d is None:
        print("[FAIL] 没有可用序列")
        return 1
    X, y = d["X"], d["y"]
    if verbose:
        print("样本 %d 帧 (stride=%d)，方法 %s" % (len(y), stride, d["methods"]))
        for sid, nm in enumerate(SHAPE_NAMES):
            print("  形态 %-6s %6d 帧 (%.1f%%)" % (nm, int((d["shape"] == sid).sum()),
                                                 100.0 * (d["shape"] == sid).mean()))
        print("  成功帧        %6d 帧 (%.1f%%)" % (int((y < 0.5).sum()),
                                                  100.0 * (y < 0.5).mean()))

    folds = group_folds(d["seq"], k, 0)
    oof = np.full(len(y), np.nan)
    per_fold = []
    for f in range(k):
        te = folds == f
        tr = ~te
        if te.sum() == 0 or len(np.unique(y[tr])) < 2:
            continue
        mu, sd = X[tr].mean(0), X[tr].std(0)
        sd = np.where(sd < 1e-9, 1.0, sd)
        model = fit_mlp((X[tr] - mu) / sd, y[tr], hidden=32, epochs=epochs, seed=0)
        pr = predict_mlp(model, (X[te] - mu) / sd)
        oof[te] = pr
        if len(np.unique(y[te])) >= 2:
            per_fold.append(float(auc_score(pr, y[te])))
            if verbose:
                sys.stdout.write("    fold %d/%d  AUC=%.4f\n" % (f + 1, k, per_fold[-1]))
                sys.stdout.flush()

    ok = np.isfinite(oof)
    res = {"n_samples": int(len(y)), "stride": stride, "k_folds": k,
           "methods": d["methods"], "features": FEATURES,
           "auc_all_cv": float(auc_score(oof[ok], y[ok])),
           "auc_fold_mean": float(np.mean(per_fold)) if per_fold else None,
           "auc_fold_std": float(np.std(per_fold)) if per_fold else None,
           "by_shape": {}, "notes": []}

    if verbose:
        print("\n按失效形态分组（同一批 out-of-fold 预测）:")
    res["by_shape"] = strat_auc(oof[ok], y[ok], d["shape"][ok], verbose=verbose)

    # 逐方法
    res["by_method"] = {}
    for mi, m in enumerate(d["methods"]):
        sel = ok & (d["method"] == mi)
        if sel.sum() < 100 or len(np.unique(y[sel])) < 2:
            continue
        res["by_method"][m] = float(auc_score(oof[sel], y[sel]))
    if verbose:
        print("\n逐方法 AUC:")
        for m, v in res["by_method"].items():
            print("  %-8s %.4f" % (m, v))

    # 关键对照：若 lost 的 AUC 明显低于 drift/scale，假设成立
    bl = res["by_shape"]
    a_l = (bl.get("lost") or {}).get("auc")
    a_d = (bl.get("drift") or {}).get("auc")
    a_s = (bl.get("scale") or {}).get("auc")
    if a_l is not None and a_d is not None and a_s is not None:
        gap = min(a_d, a_s) - a_l
        res["lost_gap"] = float(gap)
        res["hypothesis_supported"] = bool(gap > 0.05)
        if verbose:
            print("\n假设检验: drift/scale 较 lost 高 %.4f -> %s"
                  % (gap, "成立" if gap > 0.05 else "不成立"))

    if out_json:
        dd = os.path.dirname(out_json)
        if dd and not os.path.isdir(dd):
            os.makedirs(dd)
        with io.open(out_json, "w", encoding="utf-8") as fp:
            json.dump(res, fp, indent=1, ensure_ascii=False)
        if verbose:
            print("\n写出 ->", out_json.replace("\\", "/"))
    return 0


def selftest():
    ok = True

    def chk(name, cond, extra=""):
        print("  [%s] %-46s %s" % ("OK" if cond else "XX", name, extra))
        return cond

    # 造数据：ok / drift 可分，lost 不可分 —— 假设应成立
    rng = np.random.RandomState(0)
    n = 6000
    y = np.zeros(n)
    shape = np.full(n, -1)
    score = rng.randn(n)
    # 1000 lost：与分数无关
    y[:1000] = 1.0
    shape[:1000] = 0
    # 1000 drift：分数高
    y[1000:2000] = 1.0
    shape[1000:2000] = 1
    score[1000:2000] += 3.0
    # 1000 scale：分数更高
    y[2000:3000] = 1.0
    shape[2000:3000] = 2
    score[2000:3000] += 4.0

    out = strat_auc(score, y, shape, verbose=False)
    chk("lost AUC 接近 0.5", abs(out["lost"]["auc"] - 0.5) < 0.06, "%.3f" % out["lost"]["auc"])
    chk("drift AUC 明显高", out["drift"]["auc"] > 0.85, "%.3f" % out["drift"]["auc"])
    chk("scale AUC 明显高", out["scale"]["auc"] > 0.9, "%.3f" % out["scale"]["auc"])
    chk("子集只含 pos 与 ok", out["lost"]["n_pos"] + out["lost"]["n_neg"] == 1000 + 3000,
        "%d" % (out["lost"]["n_pos"] + out["lost"]["n_neg"]))

    print("\nselftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=r"D:/rgbt_data/work")
    ap.add_argument("--out", default=None)
    ap.add_argument("--stride", type=int, default=6)
    ap.add_argument("--epochs", type=int, default=700)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    out = a.out or os.path.join(a.work, "strat.json")
    return run(a.work, out, stride=a.stride, epochs=a.epochs, k=a.k)


if __name__ == "__main__":
    sys.exit(main())
