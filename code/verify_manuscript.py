# -*- coding: utf-8 -*-
"""
verify_manuscript.py  --  投稿前机器体检

为什么要有这个脚本
------------------
稿子里的数字全部由 build_manuscript.py 从 results/*.json 读出来写进去，理论上不会错。
但「理论上」不是能交给审稿人的东西：改一行字、重跑一次、图换一版，都可能让某个数字
漂掉而没有人发现。这个脚本把「稿子里的数」和「JSON 里的数」逐条对上，对不上就退出码非 0。

四项检查
--------
1. 关键值必须出现：论文里立论用的那十几个数，必须在正文里以 JSON 算出的字面形式出现。
2. 摘要中的数字必须能在正文里找到（防止摘要与正文各说一套）。
3. 禁用措辞：simulat / synthetic / mock / our method / outperform / improve / SOTA。
4. 结构：图 7 张、按 Fig. 1..7 顺序首现、表 5 张、图宽不超版心。

用法
----
  python verify_manuscript.py                       # 用默认路径
  python verify_manuscript.py --docx a.docx --work D:/rgbt_data/work
退出码：0 全过 / 1 有问题
"""

from __future__ import print_function

import argparse
import io
import json
import os
import re
import sys

# 参考文献、声明里有大量卷期页与 DOI，它们是书目数据，不参与数字比对
STOP_MARKERS = ("References", "Declarations")

BANNED = ["simulat", "synthetic", "mock", "our method", "outperform",
          "improve", "state-of-the-art", "sota"]


def load_docx(path):
    """返回 (段落文本列表, 表格文本列表, docx 对象)。"""
    from docx import Document
    doc = Document(path)
    paras = [p.text for p in doc.paragraphs]
    cells = []
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                cells.append(c.text)
    return paras, cells, doc


def body_text(paras):
    """切掉参考文献与声明，只留正文。"""
    out, stop = [], False
    for p in paras:
        s = p.strip()
        if any(s.startswith(m) for m in STOP_MARKERS):
            stop = True
        if not stop:
            out.append(p)
    return "\n".join(out)


def f1(x):
    return "%.1f" % x


def f2(x):
    return "%.2f" % x


def f3(x):
    return "%.3f" % x


def expected_values(an, bf, st, loto=None):
    """从三个 JSON 算出论文里必须出现的字面值。

    每条是 (标签, 字面串)。只挑立论用的，不追求覆盖全部。
    """
    meth = an["methods"]
    ov = an["overall"]
    bins = an["bins"]
    shape = an["shape"]
    pairs = an["consistency"]["pairs"]

    pos = bins["pos"]["rows"]
    size = bins["scale_log"]["rows"]
    disp = bins["disp"]["rows"]
    disp_ok = [r for r in disp if r["n"] >= 50]

    now = bf["targets"]["now"]
    nxt = bf["targets"]["next"]

    v = []
    v.append(("序列数", "{:,}".format(int(ov[meth[0]]["n_seq"]))))
    v.append(("帧数", "{:,}".format(int(ov[meth[0]]["n_frames"]))))

    # 时序漂移
    v.append(("首段失效率", f1(pos[0]["rate"] * 100)))
    v.append(("末段失效率", f1(pos[-1]["rate"] * 100)))
    v.append(("漂移倍数", f1(pos[-1]["rate"] / pos[0]["rate"])))
    # 尺度两端
    v.append(("最小尺度失效率", f1(size[0]["rate"] * 100)))
    v.append(("100-250px 失效率", f1(size[3]["rate"] * 100)))
    # 位移两端
    v.append(("最小位移失效率", f1(min(r["rate"] for r in disp_ok) * 100)))
    v.append(("最大位移失效率", f1(disp[-1]["rate"] * 100)))

    # 形态构成：正文只给跨方法区间，逐方法的值在 Fig. 3(d) 里
    losts = [shape[m]["lost_pct"] for m in meth]
    v.append(("lost 下限", f1(min(losts))))
    v.append(("lost 上限", f1(max(losts))))
    # 一致度
    v.append(("Jaccard 最小", f3(min(p["jaccard"] for p in pairs))))
    v.append(("Jaccard 最大", f3(max(p["jaccard"] for p in pairs))))
    v.append(("kappa 最小", f3(min(p["kappa"] for p in pairs))))
    v.append(("kappa 最大", f3(max(p["kappa"] for p in pairs))))

    # 预测器
    v.append(("AUC t", f3(now["auc_pooled"])))
    v.append(("AUC t+1", f3(nxt["auc_pooled"])))
    v.append(("AUC fold 均值", f3(now["auc_mean_fold"])))
    v.append(("AUC fold 标准差", f3(now["auc_std_fold"])))
    v.append(("随机基线", f3(now["auc_random"])))
    v.append(("参数量", str(int(bf["n_params"]))))
    v.append(("样本数", "{:,}".format(int(bf["n_samples"]))))

    # 形态 AUC 与逐方法 AUC
    for k in ("lost", "drift", "scale"):
        v.append(("AUC %s" % k, f3(st["by_shape"][k]["auc"])))
    for m, a in st["by_method"].items():
        v.append(("AUC %s" % m, f3(a)))

    # 留一跟踪器：均值得进摘要，逐方法与降幅得进 §4.6 与表 3c
    if loto:
        v.append(("LOTO 均值", f3(loto["mean"])))
        v.append(("LOTO 降幅", f3(now["auc_pooled"] - loto["mean"])))
        v.append(("LOTO 训练帧", "{:,}".format(int(loto["n_train_mean"]))))
        v.append(("LOTO 测试帧", "{:,}".format(int(loto["n_test_mean"]))))
        for m, a in loto["by_method"].items():
            v.append(("LOTO %s" % m, f3(a)))

    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docx", default=r"C:/Users/Administrator/Desktop/RGBT跟踪课题/"
                                     r"04_Manuscript_Failure_Anatomy.docx")
    ap.add_argument("--work", default=r"D:/rgbt_data/work")
    a = ap.parse_args()

    an = json.load(io.open(os.path.join(a.work, "anatomy.json"), encoding="utf-8"))
    bf = json.load(io.open(os.path.join(a.work, "boxfeat.json"), encoding="utf-8"))
    st = json.load(io.open(os.path.join(a.work, "strat.json"), encoding="utf-8"))
    _lp = os.path.join(a.work, "loto.json")
    loto = json.load(io.open(_lp, encoding="utf-8")) if os.path.isfile(_lp) else None

    paras, cells, doc = load_docx(a.docx)
    body = body_text(paras)
    # 有些数只在表里（随机基线 0.499、逐方法运行长度），所以比对语料要含表格
    corpus = body + "\n" + "\n".join(cells)
    low = body.lower()
    ok = True

    def chk(name, cond, detail=""):
        print(("  PASS  " if cond else "  FAIL  ") + name + ("  " + detail if detail else ""))
        return cond

    # ---- 1 关键值
    print("[1] 关键值必须出现在正文")
    missing = []
    for label, lit in expected_values(an, bf, st, loto):
        if lit not in corpus:
            missing.append("%s=%s" % (label, lit))
    _ev = expected_values(an, bf, st, loto)
    ok &= chk("关键值 %d 项" % len(_ev), not missing,
              "" if not missing else "缺 " + ", ".join(missing[:6]))

    # ---- 2 摘要 ⊆ 正文
    print("[2] 摘要里的数字必须能在正文找到")
    ab_i = next(i for i, p in enumerate(paras) if p.strip() == "Abstract")
    kw_i = next(i for i, p in enumerate(paras) if p.strip().startswith("Keywords"))
    abstract = "\n".join(paras[ab_i + 1:kw_i])
    body_wo_ab = body.replace(abstract, "")
    anums = set(re.findall(r"\d+(?:[.,]\d+)?", abstract))
    # 年份、单节号这类不算；只比对带小数或带千分位的数
    anums = set(n for n in anums if ("," in n or "." in n))
    miss2 = sorted(n for n in anums if n not in body_wo_ab)
    ok &= chk("摘要数字 %d 个" % len(anums), not miss2,
              "" if not miss2 else "正文找不到 " + ", ".join(miss2[:8]))

    # ---- 3 禁用措辞
    print("[3] 禁用措辞")
    hits = []
    for w in BANNED:
        n = low.count(w)
        if n:
            hits.append("%s x%d" % (w, n))
    ok &= chk("零命中", not hits, "" if not hits else "命中 " + ", ".join(hits))

    # ---- 4 结构
    print("[4] 结构与排版")
    imgs = [r for r in doc.part.rels.values() if "image" in r.reltype]
    ok &= chk("插图 7 张", len(imgs) == 7, "实际 %d" % len(imgs))
    ok &= chk("表格 5 张", len(doc.tables) == 5, "实际 %d" % len(doc.tables))

    order, seen = [], set()
    for m in re.finditer(r"Fig\. (\d)\b", body):
        n = int(m.group(1))
        if n not in seen:
            seen.add(n)
            order.append(n)
    ok &= chk("图号首现顺序 1..7", order == list(range(1, 8)), "实际 %s" % order)

    tabs, order_t = set(), []
    for m in re.finditer(r"Table (\d[ab]?)", body):
        if m.group(1) not in tabs:
            tabs.add(m.group(1))
            order_t.append(m.group(1))
    ok &= chk("表号首现顺序", order_t[:2] == ["1", "2"], "实际 %s" % order_t)

    width_limit = 16.2
    wide = [round(s.width.cm, 2) for s in doc.inline_shapes if s.width.cm > width_limit + 0.05]
    ok &= chk("图宽不超版心 %.1f cm" % width_limit, not wide, "" if not wide else "超宽 %s" % wide)

    # §3.2 的三个口径必须写出来
    for token, name in (("2.5 rather than 0", "全失败序列得 2.5"),
                        ("41.5 rather than 40", "40% 帧得 41.5"),
                        ("counting as zero", "停输出计 0")):
        ok &= chk("§3.2 口径：%s" % name, token in body)

    print()
    print("RESULT:", "ALL PASS" if ok else "HAS FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
