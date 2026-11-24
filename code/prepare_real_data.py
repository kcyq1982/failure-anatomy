# -*- coding: utf-8 -*-
"""
prepare_real_data.py  --  把下载来的 RGBT234 GT 与四个方法的公开结果整理成统一格式

输入（全部为本机真实下载文件，非模拟）
  D:/rgbt_data/RGBT234_ALL.pkl    CAT(TIP2022) 仓库公开的 RGBT234 缓存，含 234 序列的 GT
  D:/rgbt_data/raw/results/*      APFNet / DMCNet / MANet / MANet++ 官方逐帧结果

输出
  D:/rgbt_data/work/gt/<seq>.txt               每行 x y w h
  D:/rgbt_data/work/pred/<method>/<seq>.txt    每行 x y w h，帧数与 GT 对齐
  D:/rgbt_data/work/index.json                 清单 + 一致性报告

四个方法的结果格式并不统一：
  APFNet / MANet / MANet++ : 8 个数一行 = 四角点 x1 y1 x2 y2 x3 y3 x4 y4
  DMCNet                    : 4 个数一行 = 左上角 + 宽高 x y w h
这里统一成 x y w h。四角点用外接矩形还原，不用均值——旋转框取均值会缩水。

用法:
  python prepare_real_data.py                # 默认路径
  python prepare_real_data.py --pkl X --res Y --out Z
  python prepare_real_data.py --selftest     # 只跑自检，不碰磁盘
"""

from __future__ import print_function

import argparse
import io
import json
import os
import pickle
import sys

import numpy as np

DEFAULT_PKL = r"D:/rgbt_data/RGBT234_ALL.pkl"
DEFAULT_RES = r"D:/rgbt_data/raw/results"
DEFAULT_OUT = r"D:/rgbt_data/work"

# 方法名 -> (结果根目录, 文件名模板, 格式)
# 格式写 "auto"：列数 >= 8 按四角点，4 列则用首帧与 GT 首帧比对判定 xywh / xyxy。
# 早期这张表把 MANet++ 硬写成 8pt，实际那批文件是 4 列 xywh，直接抛错。
METHODS = [
    ("APFNet",  "APFNet_RGBT234",                                    "{seq}.txt",          "auto"),
    ("MANet",   "MANet_res/MANet _paper_result/MANet_RGBT234",        "MANet_{seq}.txt",    "auto"),
    ("MANet++", "MANetPP_res/MANet++_res/RGBT234",                    "manet++_{seq}.txt",  "auto"),
    ("DMCNet",  "DMCNet_res/DMCNet_result/DMCNet_234/234_txt",        "DMCNet_{seq}.txt",   "auto"),
]


# ----------------------------------------------------------------------------
# 几何
# ----------------------------------------------------------------------------
def corners_to_xywh(a):
    """(N,8) 四角点 -> (N,4) 外接矩形 x y w h。"""
    a = np.asarray(a, dtype=np.float64)
    xs = a[:, [0, 2, 4, 6]]
    ys = a[:, [1, 3, 5, 7]]
    x1, y1 = xs.min(axis=1), ys.min(axis=1)
    x2, y2 = xs.max(axis=1), ys.max(axis=1)
    return np.stack([x1, y1, x2 - x1, y2 - y1], axis=1)


def to_xywh(a, fmt):
    """任意格式 -> (N,4) x y w h。非法行（全 0 / NaN）保持不变，交给下游当缺帧处理。

    fmt="auto" 时按列数分流：>=8 列当四角点，4 列当 xywh（需配合 guess4 先判定）。
    """
    a = np.asarray(a, dtype=np.float64)
    if a.ndim == 1:
        a = a.reshape(1, -1)
    if fmt == "auto":
        fmt = "8pt" if a.shape[1] >= 8 else "xywh"
    if fmt == "8pt":
        if a.shape[1] < 8:
            raise ValueError("8pt 格式需要 8 列，实际 %d 列" % a.shape[1])
        out = corners_to_xywh(a[:, :8])
    elif fmt == "xyxy":
        if a.shape[1] < 4:
            raise ValueError("xyxy 格式需要 4 列，实际 %d 列" % a.shape[1])
        out = a[:, :4].copy()
        out[:, 2] = out[:, 2] - out[:, 0]
        out[:, 3] = out[:, 3] - out[:, 1]
    elif fmt == "xywh":
        if a.shape[1] < 4:
            raise ValueError("xywh 格式需要 4 列，实际 %d 列" % a.shape[1])
        out = a[:, :4].copy()
    else:
        raise ValueError("未知格式 " + str(fmt))
    return out


def guess4(first_pred, first_gt):
    """判定 4 列结果的含义：xywh 还是 xyxy。

    依据是一条恒等式——跟踪器第 1 帧输出必然等于给定的初始框。
    用 L1 距离比较两种解释，谁近取谁。比"看宽高是否合理"之类的启发式可靠得多。
    """
    p = np.asarray(first_pred, dtype=np.float64)[:4]
    g = np.asarray(first_gt, dtype=np.float64)[:4]
    if not np.isfinite(p).all():
        return "xywh"
    g_xyxy = np.array([g[0], g[1], g[0] + g[2], g[1] + g[3]], dtype=np.float64)
    d_wh = float(np.abs(p - g).sum())
    d_xyxy = float(np.abs(p - g_xyxy).sum())
    return "xywh" if d_wh <= d_xyxy else "xyxy"


def sanitize(b):
    """把明显无效的框标成 NaN 行：非有限值、宽或高 <= 0。"""
    b = np.array(b, dtype=np.float64, copy=True)
    bad = ~np.isfinite(b).all(axis=1)
    wh = b[:, 2:4]
    bad |= (wh[:, 0] <= 0) | (wh[:, 1] <= 0)
    b[bad] = np.nan
    return b


# ----------------------------------------------------------------------------
# IO
# ----------------------------------------------------------------------------
def read_numeric(path):
    """读纯数字文本，容忍逗号分隔 / 分号 / 制表符 / 空行。返回 2 维数组。"""
    rows = []
    with io.open(path, "r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            line = line.strip().replace(",", " ").replace(";", " ").replace("\t", " ")
            if not line:
                continue
            parts = [p for p in line.split(" ") if p]
            try:
                rows.append([float(p) for p in parts])
            except ValueError:
                continue
    if not rows:
        return np.zeros((0, 1))
    ncol = max(len(r) for r in rows)
    arr = np.full((len(rows), ncol), np.nan)
    for i, r in enumerate(rows):
        arr[i, :len(r)] = r
    return arr


def write_xywh(path, b):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, "w", encoding="utf-8") as fp:
        for row in b:
            fp.write(" ".join("%.4f" % v for v in row) + "\n")


# ----------------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------------
def load_gt(pkl_path):
    with open(pkl_path, "rb") as fp:
        db = pickle.load(fp, encoding="latin1")
    seqs = {}
    for name, info in db.items():
        g = np.asarray(info["gt"], dtype=np.float64)
        if g.ndim == 1:
            g = g.reshape(1, -1)
        # prepro_rgbt_data.py 在导出时已把 8 列转成 4 列 xywh；
        # 但若遇到原始 8 列，这里兜一次底。
        if g.shape[1] >= 8:
            g = corners_to_xywh(g[:, :8])
        else:
            g = g[:, :4]
        seqs[name] = sanitize(g)
    return seqs


def collect_preds(res_root, seq_names):
    """返回 {method: {seq: (N,4) xywh}}，并记录缺失与帧数不符。"""
    out = {}
    report = {}
    for mname, sub, tmpl, fmt in METHODS:
        root = os.path.join(res_root, sub)
        got, missing, mismatch = {}, [], []
        fmt_seen = {}
        for s in seq_names:
            p = os.path.join(root, tmpl.format(seq=s))
            if not os.path.isfile(p):
                missing.append(s)
                continue
            arr = read_numeric(p)
            if arr.size == 0:
                missing.append(s)
                continue
            eff = fmt
            if fmt == "auto":
                if arr.shape[1] >= 8:
                    eff = "8pt"
                else:
                    eff = guess4(arr[0], seq_names[s][0])
            fmt_seen[eff] = fmt_seen.get(eff, 0) + 1
            b = sanitize(to_xywh(arr, eff))
            got[s] = b
            if b.shape[0] != len(seq_names[s]):
                mismatch.append((s, b.shape[0], len(seq_names[s])))
        out[mname] = got
        report[mname] = {
            "root": root,
            "found": len(got),
            "formats": fmt_seen,
            "missing": missing,
            "frame_mismatch": mismatch[:20],
            "frame_mismatch_total": len(mismatch),
        }
    return out, report


def align(pred, gt):
    """把预测裁/补到 GT 长度。跟踪器少输出的帧补 NaN——这些是失败帧，不是跳过的帧。"""
    n = len(gt)
    if pred.shape[0] == n:
        return pred
    if pred.shape[0] > n:
        return pred[:n]
    pad = np.full((n - pred.shape[0], 4), np.nan)
    return np.vstack([pred, pad])


def run(pkl_path, res_root, out_root, verbose=True):
    if not os.path.isfile(pkl_path):
        print("[FAIL] 找不到 GT 文件: %s" % pkl_path)
        return 1
    gt = load_gt(pkl_path)
    if verbose:
        print("GT: %d 个序列, %d 帧" % (len(gt), sum(len(v) for v in gt.values())))

    preds, report = collect_preds(res_root, gt)
    for m, r in report.items():
        print("  %-8s 命中 %3d/234  格式 %s  缺 %2d  帧数不符 %2d"
              % (m, r["found"], r["formats"], len(r["missing"]), r["frame_mismatch_total"]))
        if r["frame_mismatch"]:
            for s, a, b in r["frame_mismatch"][:5]:
                print("             ! %-20s pred=%d gt=%d" % (s, a, b))

    gt_dir = os.path.join(out_root, "gt")
    pred_dir = os.path.join(out_root, "pred")
    for s, g in gt.items():
        write_xywh(os.path.join(gt_dir, s + ".txt"), g)
    for m, d in preds.items():
        for s, p in d.items():
            write_xywh(os.path.join(pred_dir, m, s + ".txt"), align(p, gt[s]))

    # 相交序列：四个方法都有、且帧数与 GT 一致，才算可做方法间对比
    common = None
    for m, d in preds.items():
        keep = set(s for s, p in d.items() if len(p) == len(gt[s]))
        common = keep if common is None else (common & keep)
    common = sorted(common or [])

    index = {
        "source": "RGBT234 real annotations + public tracking results",
        "pkl": pkl_path.replace("\\", "/"),
        "results_root": res_root.replace("\\", "/"),
        "n_seq": len(gt),
        "n_frames": int(sum(len(v) for v in gt.values())),
        "methods": [m for m, _, _, _ in METHODS],
        "common_sequences": common,
        "n_common": len(common),
        "report": report,
        "sequences": {s: int(len(g)) for s, g in sorted(gt.items())},
    }
    if not os.path.isdir(out_root):
        os.makedirs(out_root)
    with io.open(os.path.join(out_root, "index.json"), "w", encoding="utf-8") as fp:
        json.dump(index, fp, indent=1, ensure_ascii=False)

    print("公共序列(四方法齐全且帧数对齐): %d" % len(common))
    print("输出 ->", out_root.replace("\\", "/"))
    return 0


# ----------------------------------------------------------------------------
# 自检
# ----------------------------------------------------------------------------
def selftest():
    ok = True

    def chk(name, cond, extra=""):
        print("  [%s] %-46s %s" % ("OK" if cond else "XX", name, extra))
        return cond

    # 1 四角点 -> xywh
    q = np.array([[10, 20, 60, 20, 60, 70, 10, 70]], dtype=np.float64)
    r = corners_to_xywh(q)[0]
    ok &= chk("四角点转 xywh", np.allclose(r, [10, 20, 50, 50]), str(r))

    # 2 旋转框取外接矩形而非角点均值
    q2 = np.array([[0, 0, 100, 100]], dtype=np.float64).reshape(1, -1)
    q2 = np.array([[10, 30, 30, 10, 50, 30, 30, 50]], dtype=np.float64)  # 菱形
    r2 = corners_to_xywh(q2)[0]
    ok &= chk("菱形取外接矩形", np.allclose(r2, [10, 10, 40, 40]), str(r2))

    # 3 xywh 直通
    a = np.array([[1, 2, 3, 4, 5, 6]], dtype=np.float64)
    ok &= chk("xywh 直通", np.allclose(to_xywh(a, "xywh")[0], [1, 2, 3, 4]))

    # 4 非法框被标 NaN
    b = sanitize(np.array([[0, 0, 0, 0], [1, 1, 5, 5], [np.nan, 1, 2, 3]], dtype=np.float64))
    ok &= chk("零面积/NaN 框 -> NaN", np.isnan(b[0]).all() and not np.isnan(b[1]).any() and np.isnan(b[2]).all())

    # 5 对齐补 NaN 而不是丢帧
    gt = np.zeros((5, 4))
    pr = np.ones((3, 4))
    al = align(pr, gt)
    ok &= chk("预测不足补 NaN 保持帧数", al.shape == (5, 4) and np.isnan(al[3:]).all(), str(al.shape))

    # 6 多余帧被裁掉
    al2 = align(np.ones((7, 4)), gt)
    ok &= chk("预测多出被裁", al2.shape == (5, 4))

    # 7 read_numeric 容忍逗号与空行
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t.txt")
    with io.open(tmp, "w", encoding="utf-8") as fp:
        fp.write("1,2,3,4\n\n5 6 7 8\n")
    arr = read_numeric(tmp)
    os.remove(tmp)
    ok &= chk("read_numeric 兼容逗号/空行", arr.shape == (2, 4) and arr[1, 3] == 8, str(arr.shape))

    print("\nselftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkl", default=DEFAULT_PKL)
    ap.add_argument("--res", default=DEFAULT_RES)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    return run(a.pkl, a.res, a.out)


if __name__ == "__main__":
    sys.exit(main())
