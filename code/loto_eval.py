# -*- coding: utf-8 -*-
"""
loto_eval.py  --  留一跟踪器交叉验证（leave-one-tracker-out）

为什么必须做这个
----------------
已经有的 by_method 是「同一批 out-of-fold 预测按方法切分」：训练集里仍然含有
该方法的其它序列。审稿人一眼能看出这不叫跨方法泛化，会问：
  "The predictor is trained and tested on the same four trackers."

这里做的是严格的版本：训练时把某个方法的**所有**帧全部拿掉，只在另外三个方法的帧上
拟合，再在该方法上测 AUC。这个数字才是"没见过的方法上还能不能用"。

输出
  D:/rgbt_data/work/loto.json
  {"by_method": {...}, "mean": ..., "std": ..., "min": ..., "max": ...,
   "n_train_mean": ..., "n_test_mean": ...}
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import numpy as np

import boxfeat as B
import lamre_cpu as L

WORK = r"D:/rgbt_data/work"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=WORK)
    ap.add_argument("--out", default=None)
    ap.add_argument("--stride", type=int, default=6)
    ap.add_argument("--epochs", type=int, default=700)
    a = ap.parse_args()

    out = a.out or os.path.join(a.work, "loto.json")

    d = B.build_dataset(a.work, stride=a.stride)
    if d is None:
        print("[fail] build_dataset 返回空，检查 work 目录")
        return 1
    X, y, mid, methods = d["X"], d["y_now"], d["method"], d["methods"]
    print("样本 %d，特征 %d，方法 %d：%s" % (X.shape[0], X.shape[1], len(methods), methods))

    res = {"stride": a.stride, "epochs": a.epochs, "n_samples": int(X.shape[0]),
           "by_method": {}, "n_train": {}, "n_test": {}}

    for mi, m in enumerate(methods):
        te = (mid == mi)
        tr = ~te
        if te.sum() < 500 or tr.sum() < 5000:
            print("  [skip] %s 样本不足（train %d / test %d）" % (m, tr.sum(), te.sum()))
            continue
        # 标准化参数只能来自训练集，否则测试集的信息会漏进去
        Str, mu, sd = L.standardize(X[tr])
        Ste = (X[te] - mu) / sd
        model = L.fit_mlp(Str, y[tr], epochs=a.epochs, seed=0)
        p = L.predict_mlp(model, Ste)
        auc = L.auc_score(p, y[te])
        res["by_method"][m] = float(auc)
        res["n_train"][m] = int(tr.sum())
        res["n_test"][m] = int(te.sum())
        print("  held out %-8s  train %6d  test %5d  AUC %.4f" %
              (m, tr.sum(), te.sum(), auc))

    if not res["by_method"]:
        print("[fail] 没有一个方法跑成功")
        return 1

    v = list(res["by_method"].values())
    res["mean"] = float(np.mean(v))
    res["std"] = float(np.std(v))
    res["min"] = float(np.min(v))
    res["max"] = float(np.max(v))
    res["n_train_mean"] = int(np.mean(list(res["n_train"].values())))
    res["n_test_mean"] = int(np.mean(list(res["n_test"].values())))

    print("\n留一跟踪器 AUC：均值 %.4f  标准差 %.4f  区间 %.4f - %.4f"
          % (res["mean"], res["std"], res["min"], res["max"]))
    print("对照：同批 out-of-fold 按方法切分（by_method，训练含该方法）= 见 strat.json")

    io.open(out, "w", encoding="utf-8").write(
        json.dumps(res, indent=1, ensure_ascii=False))
    print("written:", out.replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
