# -*- coding: utf-8 -*-
"""
anatomy.py  --  RGBT234 跟踪失效解剖

输入全部是真实数据：
  work/gt/<seq>.txt             RGBT234 官方标注（经 CAT 仓库公开缓存导出）
  work/pred/<method>/<seq>.txt  四篇论文官方发布的逐帧结果

零 GPU、零训练、零图像。只做测量与分解。

产出（JSON）
  overall     每方法 SR / PR / 失效率 / 连续失效长度
  by_seq      逐序列明细
  bins        按目标面积、运动速度、尺度变化、时序位置分箱的失效率
  consistency 方法间失效帧集合的一致性（Jaccard / Cohen kappa）
  shape       失效形态分类占比（完全丢失 / 漂移 / 尺度异常）

用法
  python anatomy.py --work D:/rgbt_data/work --out D:/rgbt_data/work/anatomy.json
  python anatomy.py --selftest
"""

from __future__ import print_function

import argparse
import io
import json
import os
import sys

import numpy as np

SUCCESS_THRESH = np.arange(0.0, 1.01, 0.05)   # 21 点，OTB / RGBT234 标准口径
PR_THRESH = 20.0                              # 中心误差像素阈值
FAIL_IOU = 0.5                                # IoU 低于此值视为该帧失效

_trapz = getattr(np, "trapezoid", None) or getattr(np, "trapz")


# ---------------------------------------------------------------------------
# 几何
# ---------------------------------------------------------------------------
def xywh_to_corners_tlbr(b):
    b = np.asarray(b, dtype=np.float64)
    return np.stack([b[..., 0], b[..., 1], b[..., 0] + b[..., 2], b[..., 1] + b[..., 3]], axis=-1)


def iou_xywh(a, b):
    """逐行 IoU。任一框含 NaN 或面积为 0 -> 0.0（跟踪器停输出 = 失败帧）。"""
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    ax1, ay1 = a[:, 0], a[:, 1]
    ax2, ay2 = a[:, 0] + a[:, 2], a[:, 1] + a[:, 3]
    bx1, by1 = b[:, 0], b[:, 1]
    bx2, by2 = b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]
    iw = np.clip(np.minimum(ax2, bx2) - np.maximum(ax1, bx1), 0, None)
    ih = np.clip(np.minimum(ay2, by2) - np.maximum(ay1, by1), 0, None)
    inter = iw * ih
    aa = np.clip(a[:, 2], 0, None) * np.clip(a[:, 3], 0, None)
    ab = np.clip(b[:, 2], 0, None) * np.clip(b[:, 3], 0, None)
    union = aa + ab - inter
    out = np.where(union > 0, inter / np.maximum(union, 1e-12), 0.0)
    bad = ~np.isfinite(out)
    out[bad] = 0.0
    return out


def center_err(a, b):
    """中心点欧氏距离（像素）。NaN 框 -> +inf。"""
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    dx = (a[:, 0] + a[:, 2] / 2.0) - (b[:, 0] + b[:, 2] / 2.0)
    dy = (a[:, 1] + a[:, 3] / 2.0) - (b[:, 1] + b[:, 3] / 2.0)
    d = np.sqrt(dx * dx + dy * dy)
    d[~np.isfinite(d)] = np.inf
    return d


# ---------------------------------------------------------------------------
# 指标
# ---------------------------------------------------------------------------
def success_curve(iou, thresh=SUCCESS_THRESH):
    """每个阈值上的成功率。返回与 thresh 等长的数组。"""
    iou = np.asarray(iou, dtype=np.float64)
    n = max(len(iou), 1)
    return np.array([float((iou >= t).sum()) / n for t in thresh])


def sr_from_iou(iou, thresh=SUCCESS_THRESH):
    """成功率 = 曲线在 [0,1] 上的梯形积分 ×100。

    注意口径：21 点 trapz 下，一帧都不跟踪也拿不到 0；
    t=0 端点被抬高，全失败序列会得约 1.5 而不是 0。跟公开值对比时
    1-2 点的差异很可能只是积分方式不同，不是方法差异。
    """
    sc = success_curve(iou, thresh)
    return float(_trapz(sc, thresh) * 100.0)


def pr_from_err(err, thresh=PR_THRESH):
    err = np.asarray(err, dtype=np.float64)
    if len(err) == 0:
        return 0.0
    return float((err <= thresh).sum()) / len(err) * 100.0


# ---------------------------------------------------------------------------
# 读 / 算
# ---------------------------------------------------------------------------
def read_xywh(path):
    rows = []
    with io.open(path, "r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            line = line.strip()
            if not line:
                continue
            p = line.replace(",", " ").split()
            try:
                rows.append([float(x) for x in p[:4]])
            except ValueError:
                rows.append([np.nan] * 4)
    if not rows:
        return np.zeros((0, 4))
    return np.asarray(rows, dtype=np.float64)


def load_work(work):
    gt_dir = os.path.join(work, "gt")
    pred_root = os.path.join(work, "pred")
    if not os.path.isdir(gt_dir):
        raise RuntimeError("找不到 %s" % gt_dir)
    seqs = sorted(x[:-4] for x in os.listdir(gt_dir) if x.endswith(".txt"))
    gt = dict((s, read_xywh(os.path.join(gt_dir, s + ".txt"))) for s in seqs)
    methods = sorted(d for d in os.listdir(pred_root)
                     if os.path.isdir(os.path.join(pred_root, d)))
    pred = {}
    for m in methods:
        d = {}
        for s in seqs:
            p = os.path.join(pred_root, m, s + ".txt")
            if os.path.isfile(p):
                d[s] = read_xywh(p)
        pred[m] = d
    return gt, pred


# ---------------------------------------------------------------------------
# 失效结构分解
# ---------------------------------------------------------------------------
def seq_kinematics(gt_xywh):
    """从 GT 序列算目标自身的运动学量，用于给每个失效帧归因。"""
    b = np.asarray(gt_xywh, dtype=np.float64)
    n = len(b)
    w = np.clip(b[:, 2], 1e-6, None)
    h = np.clip(b[:, 3], 1e-6, None)
    scale = np.sqrt(w * h)
    cx = b[:, 0] + b[:, 2] / 2.0
    cy = b[:, 1] + b[:, 3] / 2.0
    d = np.zeros(n)
    if n > 1:
        dx = np.diff(cx)
        dy = np.diff(cy)
        d[1:] = np.sqrt(dx * dx + dy * dy) / np.maximum(scale[:-1], 1e-6)
    ds = np.zeros(n)
    if n > 1:
        ds[1:] = np.abs(np.diff(scale)) / np.maximum(scale[:-1], 1e-6)
    pos = np.linspace(0.0, 1.0, n) if n > 1 else np.zeros(n)
    return {
        "scale": scale,
        "disp": d,          # 归一化帧间位移（目标运动速度）
        "dscale": ds,       # 归一化尺度变化率
        "pos": pos,         # 序列内相对位置
        "valid": np.isfinite(b).all(axis=1),
    }


def binned_rate(values, fails, edges, labels):
    """按 values 分箱统计失效率。返回 [{bin, n, fail, rate}]。"""
    values = np.asarray(values, dtype=np.float64)
    fails = np.asarray(fails, dtype=np.float64)
    out = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        m = (values >= lo) & (values < hi) if i < len(edges) - 2 else (values >= lo) & (values <= hi)
        m &= np.isfinite(values)
        n = int(m.sum())
        f = float(fails[m].sum()) if n else 0.0
        out.append({"bin": labels[i], "n": n, "fail": f,
                    "rate": (f / n) if n else None})
    return out


def fail_shape(pred_b, gt_b, iou):
    """把失效帧分成三种形态。

    lost  : 中心离得很远或框面积塌成 0 —— 跟丢，框跑掉了
    drift : 中心还大致对，但重叠不足 —— 慢漂移
    scale : 中心对得很准但尺度差太多 —— 尺度失效（RGBT 里很典型：热红外交叉后尺度跳）
    """
    pc = np.stack([pred_b[:, 0] + pred_b[:, 2] / 2.0, pred_b[:, 1] + pred_b[:, 3] / 2.0], 1)
    gc = np.stack([gt_b[:, 0] + gt_b[:, 2] / 2.0, gt_b[:, 1] + gt_b[:, 3] / 2.0], 1)
    dist = np.sqrt(((pc - gc) ** 2).sum(1))
    gs = np.sqrt(np.clip(gt_b[:, 2], 1e-6, None) * np.clip(gt_b[:, 3], 1e-6, None))
    ps = np.sqrt(np.clip(pred_b[:, 2], 0, None) * np.clip(pred_b[:, 3], 0, None))
    rel_d = dist / np.maximum(gs, 1e-6)
    rel_s = np.abs(np.log(np.maximum(ps, 1e-6) / np.maximum(gs, 1e-6)))
    fail = iou < FAIL_IOU
    shape = np.full(len(iou), -1, dtype=np.int32)   # -1 = 未失效
    shape[fail & (rel_d > 0.5)] = 0                 # lost
    shape[fail & (rel_d <= 0.5) & (rel_s <= 0.35)] = 1   # drift
    shape[fail & (rel_d <= 0.5) & (rel_s > 0.35)] = 2    # scale
    return shape, rel_d, rel_s


def runs(mask):
    """连续 True 的长度列表。"""
    out = []
    c = 0
    for v in mask:
        if v:
            c += 1
        elif c:
            out.append(c)
            c = 0
    if c:
        out.append(c)
    return out


def cohen_kappa(a, b):
    a = np.asarray(a).astype(bool)
    b = np.asarray(b).astype(bool)
    n = len(a)
    if n == 0:
        return 0.0
    po = float((a == b).sum()) / n
    pa1 = float(a.sum()) / n
    pb1 = float(b.sum()) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    if abs(1.0 - pe) < 1e-12:
        return 0.0
    return (po - pe) / (1.0 - pe)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def analyse(work, out_json=None, verbose=True):
    gt, pred = load_work(work)
    methods = [m for m in pred if pred[m]]
    if not methods:
        print("[FAIL] pred 目录下没有方法")
        return 1

    result = {"work": work.replace("\\", "/"), "methods": methods,
              "fail_iou": FAIL_IOU, "pr_thresh": PR_THRESH,
              "n_seq": len(gt), "overall": {}, "by_seq": {},
              "bins": {}, "consistency": {}, "shape": {}, "notes": []}

    # 每个方法 × 序列的逐帧 IoU
    per = {}
    for m in methods:
        per[m] = {}
        for s, g in gt.items():
            if s not in pred[m]:
                continue
            p = pred[m][s]
            n = min(len(p), len(g))
            if n == 0:
                continue
            per[m][s] = (p[:n], g[:n], iou_xywh(p[:n], g[:n]))

    # ---- overall ----
    for m in methods:
        srs, prs, fails, seqs_used, frames = [], [], [], 0, 0
        lost_frames = 0
        run_len = []
        for s, (p, g, ov) in per[m].items():
            srs.append(sr_from_iou(ov))
            prs.append(pr_from_err(center_err(p, g)))
            f = ov < FAIL_IOU
            fails.append(f)
            seqs_used += 1
            frames += len(ov)
            lost_frames += int((~np.isfinite(p).all(axis=1)).sum())
            run_len.extend(runs(f))
        allf = np.concatenate(fails) if fails else np.zeros(0, bool)
        result["overall"][m] = {
            "n_seq": seqs_used,
            "n_frames": frames,
            "SR": float(np.mean(srs)) if srs else None,
            "PR": float(np.mean(prs)) if prs else None,
            "fail_rate": float(allf.mean()) if len(allf) else None,
            "no_output_rate": (float(lost_frames) / frames) if frames else None,
            "mean_fail_run": float(np.mean(run_len)) if run_len else 0.0,
            "max_fail_run": int(np.max(run_len)) if run_len else 0,
            "n_fail_runs": len(run_len),
        }

    if verbose:
        print("\n== 复现指标（21 点 trapz SR / 20px PR）==")
        print("  %-8s %6s %6s %8s %8s %8s" % ("method", "SR", "PR", "fail%", "noOut%", "maxRun"))
        for m in methods:
            o = result["overall"][m]
            print("  %-8s %6.2f %6.2f %8.2f %8.2f %8d"
                  % (m, o["SR"], o["PR"], o["fail_rate"] * 100,
                     (o["no_output_rate"] or 0) * 100, o["max_fail_run"]))

    # ---- by_seq ----
    common = None
    for m in methods:
        ks = set(per[m])
        common = ks if common is None else (common & ks)
    common = sorted(common or [])
    for s in gt:
        row = {}
        for m in methods:
            if s in per[m]:
                p, g, ov = per[m][s]
                row[m] = {"SR": sr_from_iou(ov), "PR": pr_from_err(center_err(p, g)),
                          "fail_rate": float((ov < FAIL_IOU).mean()), "n": int(len(ov))}
        # 序列级的运动学摘要，供序列间散点用（尺度依赖 / 运动依赖是否在序列层面也成立）
        kin = seq_kinematics(gt[s])
        v = kin["valid"]
        row["_kin"] = {
            "scale_med": float(np.median(kin["scale"][v])) if v.any() else None,
            "disp_med": float(np.median(kin["disp"][v])) if v.any() else None,
            "dscale_med": float(np.median(kin["dscale"][v])) if v.any() else None,
            "n_frames": int(len(gt[s])),
        }
        result["by_seq"][s] = row

    # ---- bins：以失效帧在"三方法中至少两个失效"为口径，避免单方法抖动 ----
    use = [m for m in methods if len(per[m]) >= len(common)] if common else methods
    use = use or methods
    bin_src = {}
    for s in common:
        g = gt[s]
        kin = seq_kinematics(g)
        votes = np.zeros(len(g))
        cnt = np.zeros(len(g))
        for m in use:
            if s not in per[m]:
                continue
            p, gg, ov = per[m][s]
            n = min(len(ov), len(g))
            votes[:n] += (ov[:n] < FAIL_IOU).astype(np.float64)
            cnt[:n] += 1
        with np.errstate(invalid="ignore", divide="ignore"):
            rate = np.where(cnt > 0, votes / np.maximum(cnt, 1), np.nan)
        hard = (rate >= 0.5).astype(np.float64)
        ok = np.isfinite(rate) & kin["valid"]
        bin_src[s] = dict(kin=kin, hard=hard, ok=ok, rate=rate)

    specs = [
        # edges 一律写"真实单位"的像素边界，scale_log 这一行在下面转 log10。
        # 先前这里误填了 log10 后的值（1.0/1.2/...），又在本函数里再 log 一次，
        # 结果是 10^0 ~ 10^0.5 的空箱，一行都统计不到。
        ("scale_log", "log10", np.log10(np.maximum(np.concatenate(
            [bin_src[s]["kin"]["scale"] for s in common]), 1e-6)),
         np.array([10.0, 16.0, 40.0, 100.0, 250.0, 630.0, 1600.0]),
         ["10-16", "16-40", "40-100", "100-250", "250-630", ">630"]),
        ("disp", "linear", np.concatenate([bin_src[s]["kin"]["disp"] for s in common]),
         np.array([0.0, 0.02, 0.05, 0.10, 0.20, 0.40, 1e9]),
         ["<0.02", "0.02-0.05", "0.05-0.10", "0.10-0.20", "0.20-0.40", ">0.40"]),
        ("dscale", "linear", np.concatenate([bin_src[s]["kin"]["dscale"] for s in common]),
         np.array([0.0, 0.01, 0.03, 0.06, 0.12, 0.25, 1e9]),
         ["<0.01", "0.01-0.03", "0.03-0.06", "0.06-0.12", "0.12-0.25", ">0.25"]),
        ("pos", "linear", np.concatenate([bin_src[s]["kin"]["pos"] for s in common]),
         np.array([0.0, 0.2, 0.4, 0.6, 0.8, 1.0]),
         ["0-20%", "20-40%", "40-60%", "60-80%", "80-100%"]),
    ]
    hard_all = np.concatenate([bin_src[s]["hard"] for s in common])
    ok_all = np.concatenate([bin_src[s]["ok"] for s in common])
    pos_all = np.concatenate([bin_src[s]["kin"]["pos"] for s in common])

    def binned(vals, mask, name, edges, labels):
        e = np.log10(edges) if name == "scale_log" else edges
        return binned_rate(vals[mask], hard_all[mask], e, labels)

    for name, kind, vals, edges, labels in specs:
        result["bins"][name] = {"edges": [float(x) for x in edges], "labels": labels,
                                "rows": binned(vals, ok_all, name, edges, labels),
                                "kind": kind}

    # 分层复核：时序漂移是最强效应（11%->58%），若不控制它，
    # 尺度/运动看起来"有效"可能只是因为在长序列里恰好与时间同向。
    # 因而把帧按序列前/后半段切开，各层内部再分一次箱。
    result["bins_stratified"] = {}
    strata = [("first_half", pos_all < 0.5), ("second_half", pos_all >= 0.5)]
    for sname, smask in strata:
        block = {}
        for name, kind, vals, edges, labels in specs:
            if name == "pos":
                continue
            m = ok_all & smask
            block[name] = {"rows": binned(vals, m, name, edges, labels),
                           "n_total": int(m.sum())}
        result["bins_stratified"][sname] = block

    if verbose:
        print("\n== 失效率按目标尺度分箱（多方法投票 >= 50%）==")
        for r in result["bins"]["scale_log"]["rows"]:
            if r["n"]:
                print("  %-10s n=%-7d rate=%.1f%%" % (r["bin"], r["n"], r["rate"] * 100))
        print("\n== 失效率按归一化帧间位移分箱 ==")
        for r in result["bins"]["disp"]["rows"]:
            if r["n"]:
                print("  %-10s n=%-7d rate=%.1f%%" % (r["bin"], r["n"], r["rate"] * 100))

    # ---- consistency ----
    if len(common) >= 2 and len(methods) >= 2:
        pairs = []
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                a, b = methods[i], methods[j]
                if a not in per or b not in per:
                    continue
                fa, fb = [], []
                for s in common:
                    if s in per[a] and s in per[b]:
                        n = min(len(per[a][s][2]), len(per[b][s][2]))
                        fa.append(per[a][s][2][:n] < FAIL_IOU)
                        fb.append(per[b][s][2][:n] < FAIL_IOU)
                if not fa:
                    continue
                fa = np.concatenate(fa)
                fb = np.concatenate(fb)
                inter = float((fa & fb).sum())
                union = float((fa | fb).sum())
                pairs.append({
                    "a": a, "b": b,
                    "jaccard": (inter / union) if union else None,
                    "kappa": cohen_kappa(fa, fb),
                    "fail_a": float(fa.mean()), "fail_b": float(fb.mean()),
                })
        result["consistency"]["pairs"] = pairs
        if verbose:
            print("\n== 方法间失效一致性 ==")
            for p in pairs:
                print("  %-8s vs %-8s  Jaccard=%s  kappa=%s"
                      % (p["a"], p["b"],
                         "%.3f" % p["jaccard"] if p["jaccard"] is not None else "n/a",
                         "%.3f" % p["kappa"]))

    # ---- shape ----
    for m in methods:
        sh = np.zeros(3, dtype=np.int64)
        rel_d_all, rel_s_all = [], []
        for s, (p, g, ov) in per[m].items():
            shape, rd, rs = fail_shape(p, g, ov)
            for k in range(3):
                sh[k] += int((shape == k).sum())
            rel_d_all.append(rd)
            rel_s_all.append(rs)
        tot = int(sh.sum())
        result["shape"][m] = {
            "lost": int(sh[0]), "drift": int(sh[1]), "scale": int(sh[2]),
            "total_fail": tot,
            "lost_pct": (100.0 * sh[0] / tot) if tot else None,
            "drift_pct": (100.0 * sh[1] / tot) if tot else None,
            "scale_pct": (100.0 * sh[2] / tot) if tot else None,
        }
    if verbose:
        print("\n== 失效形态分布 ==")
        print("  %-8s %8s %8s %8s" % ("method", "lost%", "drift%", "scale%"))
        for m in methods:
            o = result["shape"][m]
            if o["total_fail"]:
                print("  %-8s %8.1f %8.1f %8.1f"
                      % (m, o["lost_pct"], o["drift_pct"], o["scale_pct"]))

    if out_json:
        d = os.path.dirname(out_json)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with io.open(out_json, "w", encoding="utf-8") as fp:
            json.dump(result, fp, indent=1, ensure_ascii=False)
        if verbose:
            print("\n写出 -> %s" % out_json.replace("\\", "/"))
    return 0


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------
def selftest():
    ok = True

    def chk(name, cond, extra=""):
        print("  [%s] %-46s %s" % ("OK" if cond else "XX", name, extra))
        return cond

    # 1 IoU 基础
    a = np.array([[0, 0, 10, 10]], dtype=np.float64)
    ok &= chk("IoU 完全重合 = 1", abs(iou_xywh(a, a)[0] - 1.0) < 1e-9)
    b = np.array([[5, 0, 10, 10]], dtype=np.float64)
    ok &= chk("IoU 半重叠 = 1/3", abs(iou_xywh(a, b)[0] - 1.0 / 3.0) < 1e-9, "%.4f" % iou_xywh(a, b)[0])
    c = np.array([[100, 100, 10, 10]], dtype=np.float64)
    ok &= chk("IoU 不相交 = 0", iou_xywh(a, c)[0] == 0.0)

    # 2 NaN 框当失败帧
    nanb = np.array([[np.nan, np.nan, np.nan, np.nan]], dtype=np.float64)
    ok &= chk("NaN 框 IoU = 0", iou_xywh(nanb, a)[0] == 0.0)

    # 3 SR 口径：全成功应 100
    ok &= chk("全成功 SR = 100", abs(sr_from_iou(np.ones(100)) - 100.0) < 1e-6,
              "%.2f" % sr_from_iou(np.ones(100)))

    # 4 SR 口径：全失败不是 0 而是 2.5（t=0 那一格占第一段的一半）
    s0 = sr_from_iou(np.zeros(100))
    ok &= chk("全失败 SR = 2.5 而非 0", abs(s0 - 2.5) < 0.01, "%.2f" % s0)

    # 5 SR 口径：只跟 40% 帧 -> 41.5
    half = np.concatenate([np.ones(40), np.zeros(60)])
    sv = sr_from_iou(half)
    ok &= chk("40% 帧成功 -> SR = 41.5", abs(sv - 41.5) < 0.01, "%.2f" % sv)

    # 6 PR
    err = np.array([0, 10, 20, 21], dtype=np.float64)
    ok &= chk("PR = err<=20 占比", abs(pr_from_err(err) - 75.0) < 1e-9, "%.2f" % pr_from_err(err))

    # 7 中心误差
    d = center_err(np.array([[0, 0, 10, 10]], dtype=np.float64),
                   np.array([[3, 4, 10, 10]], dtype=np.float64))
    ok &= chk("中心距离 3-4-5", abs(d[0] - 5.0) < 1e-9)

    # 8 kappa：完全一致 -> 1
    x = np.array([1, 0, 1, 1, 0], dtype=bool)
    ok &= chk("kappa 完全一致 = 1", abs(cohen_kappa(x, x) - 1.0) < 1e-9)

    # 9 runs
    ok &= chk("连续段长度", runs([0, 1, 1, 1, 0, 1, 0, 0, 1]) == [3, 1, 1],
              str(runs([0, 1, 1, 1, 0, 1, 0, 0, 1])))

    # 10 运动学：静止目标位移 0
    g = np.tile(np.array([[0, 0, 10, 10]], dtype=np.float64), (5, 1))
    kin = seq_kinematics(g)
    ok &= chk("静止目标归一化位移 = 0", np.allclose(kin["disp"], 0))
    ok &= chk("尺度 sqrt(100) = 10", abs(kin["scale"][0] - 10.0) < 1e-9)

    # 11 运动学：每帧右移 10px，尺度 10 -> 位移 1.0
    g2 = np.array([[i * 10, 0, 10, 10] for i in range(4)], dtype=np.float64)
    kin2 = seq_kinematics(g2)
    ok &= chk("每帧移一个尺度 -> disp = 1.0", abs(kin2["disp"][1] - 1.0) < 1e-9,
              "%.4f" % kin2["disp"][1])

    print("\nselftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=r"D:/rgbt_data/work")
    ap.add_argument("--out", default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    out = a.out or os.path.join(a.work, "anatomy.json")
    return analyse(a.work, out)


if __name__ == "__main__":
    sys.exit(main())
