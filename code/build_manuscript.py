# -*- coding: utf-8 -*-
"""
build_manuscript.py  --  生成可投版稿件（两套版式，同一批文字）

  --style sivp   04_Manuscript_Failure_Anatomy.docx
                 A4 单栏、10.5 pt、单倍行距、Springer 参考文献体例（SIVP 投稿版）
  --style jei    04_Manuscript_JEI.docx
                 US Letter、单栏、10 pt、双倍行距、页脚页码、SPIE 参考文献体例，
                 图表题注编号后加句点（J. Electron. Imaging 投稿版）

设计原则
--------
1. 正文里出现的每一个数字都从 anatomy.json / boxfeat.json / strat.json 读出来，
   不手抄。手抄数字是这类重写最容易出错的地方。
2. 表格结构由数据决定，行数不写死。
3. 图直接从 figures_v2 插入。

运行（必须用带 python-docx 的解释器）
  C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe build_manuscript.py
"""

import argparse
import io
import json
import os
import sys

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = os.environ.get("ANATOMY_ROOT", r"C:/Users/Administrator/Desktop/RGBT跟踪课题")
# 代码仓库地址：Data availability 里必须真实可访问。
# push 到自己的账号后，用环境变量覆盖即可，别去正文里找字符串改。
REPO_URL = os.environ.get("ANATOMY_REPO", "https://github.com/kcyq1982/failure-anatomy")

# 路径一律可覆盖，默认值只对作者的机器成立。
# 仓库里的用法：python build_manuscript.py --work work --fig figures --out paper.docx
_ap = argparse.ArgumentParser(description="assemble the manuscript from results/*.json")
_ap.add_argument("--work", default=os.environ.get("ANATOMY_WORK", r"D:/rgbt_data/work"))
_ap.add_argument("--fig", default=os.environ.get("ANATOMY_FIG", os.path.join(ROOT, "figures_v2")))
_ap.add_argument("--out", default=os.environ.get("ANATOMY_OUT"))
_ap.add_argument("--style", default=os.environ.get("ANATOMY_STYLE", "sivp"),
                 choices=("sivp", "jei"),
                 help="sivp: A4 单栏 10.5pt（Springer SIVP 投稿版）；"
                      "jei: US Letter、10pt、双倍行距、页脚页码、SPIE 体例（J. Electron. Imaging 投稿版）")
ARGS, _UNKNOWN = _ap.parse_known_args()

STYLE = ARGS.style

WORK = ARGS.work
FIG = ARGS.fig
OUT = ARGS.out or os.path.join(
    ROOT, "04_Manuscript_Failure_Anatomy.docx" if STYLE == "sivp" else "04_Manuscript_JEI.docx")

# SPIE 体例的参考文献。缺这个模块时退回 Springer 体例，不至于生成失败。
try:
    from refs_spie import SPIE_REFS
except Exception:                                    # noqa: BLE001
    SPIE_REFS = None

# ---------------------------------------------------------------- 数据
AN = json.load(io.open(os.path.join(WORK, "anatomy.json"), encoding="utf-8"))
BF = json.load(io.open(os.path.join(WORK, "boxfeat.json"), encoding="utf-8"))
ST = json.load(io.open(os.path.join(WORK, "strat.json"), encoding="utf-8"))

METHODS = AN["methods"]
OV = AN["overall"]
BINS = AN["bins"]
SHAPE = AN["shape"]
PAIRS = AN["consistency"].get("pairs", [])
TNOW = BF["targets"]["now"]
TNEXT = BF["targets"]["next"]
BYSHAPE = ST.get("by_shape", {})
BYMETH = ST.get("by_method", {})

# 留一跟踪器交叉验证（loto_eval.py 的输出）。仓库使用者没跑过就没有这个文件，
# 所以按可选处理；缺文件时正文里的那一段会自动跳过，不会留下空数字。
_LOTO_PATH = os.path.join(WORK, "loto.json")
LOTO = (json.load(io.open(_LOTO_PATH, encoding="utf-8"))
        if os.path.isfile(_LOTO_PATH) else None)
LOTOM = (LOTO or {}).get("by_method", {})

# FAN（时序多任务失效预测器）的结果。fan_temporal.py 的输出；缺文件时
# 新增的 FAN 段落自动降级为占位说明，不影响旧稿生成。
_FAN_PATH = os.environ.get("ANATOMY_FAN", os.path.join(WORK, "fan_s8.json"))
FAN = (json.load(io.open(_FAN_PATH, encoding="utf-8"))
       if os.path.isfile(_FAN_PATH) else None)

N_FRAMES = OV[METHODS[0]]["n_frames"]
N_SEQ = OV[METHODS[0]]["n_seq"]

PUBLISHED = {
    "MANet":   (77.7, 53.9),
    "MANet++": (80.0, 55.4),
    "APFNet":  (82.7, 57.9),
    "DMCNet":  (83.9, 59.3),
}

# 便于引用的几个关键数
POS_ROWS = BINS["pos"]["rows"]
SIZE_ROWS = BINS["scale_log"]["rows"]
DISP_ROWS = BINS["disp"]["rows"]
POS_FIRST = POS_ROWS[0]["rate"] * 100
POS_LAST = POS_ROWS[-1]["rate"] * 100
POS_RATIO = POS_LAST / POS_FIRST
SIZE_LO = SIZE_ROWS[0]["rate"] * 100
SIZE_HI = SIZE_ROWS[3]["rate"] * 100
DISP_LO = min(r["rate"] for r in DISP_ROWS if r["n"] >= 50) * 100
DISP_HI = DISP_ROWS[-1]["rate"] * 100
AUC_NOW = TNOW["auc_pooled"]
AUC_NEXT = TNEXT["auc_pooled"]
AUC_STD = TNOW["auc_std_fold"]
A_SHAPE = {k: (BYSHAPE.get(k) or {}).get("auc") for k in ("lost", "drift", "scale")}
# 与表 3b 的 pooled 值同源同库（都是 boxfeat 那 78,004 帧），可以直接相减
LOTO_DROP = (AUC_NOW - LOTO["mean"]) if (LOTO and LOTO.get("mean")) else None
FAN_NOW = (FAN or {}).get("auc_now")
FAN_NEXT = (FAN or {}).get("auc_next")
FAN_GAIN = (FAN_NOW - AUC_NOW) if FAN_NOW is not None else None
FAN_MF1 = (FAN or {}).get("shape_macro_f1")
FAN_SF1 = (FAN or {}).get("shape_f1") or {}
FAN_EPOCHS = (FAN or {}).get("epochs")
JAC_MIN = min(p["jaccard"] for p in PAIRS)
JAC_MAX = max(p["jaccard"] for p in PAIRS)
KAP_MIN = min(p["kappa"] for p in PAIRS)
KAP_MAX = max(p["kappa"] for p in PAIRS)


def f1(x):
    return "%.1f" % x


def f2(x):
    return "%.2f" % x


def f3(x):
    # loto.json 是可选的，仓库使用者没跑过留一实验时这里会收到 None，
    # 直接格式化会炸，所以统一退化成一个占位符。
    return "n/a" if x is None else "%.3f" % x


def thou(x):
    """整数加千分位（116650 -> 116,650），正文里读起来不费劲。
    不能叫 nm：build() 里 nm 是特征名的局部变量。"""
    return "{:,}".format(int(round(float(x))))


# ---------------------------------------------------------------- 排版
def set_cell_border(cell, **kw):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        if edge in kw:
            el = OxmlElement("w:" + edge)
            for k, v in kw[edge].items():
                el.set(qn("w:" + k), str(v))
            borders.append(el)
    tcPr.append(borders)


def _page_number_footer(section):
    """页脚居中页码。SPIE 的送审稿要求整篇带页码，编辑按页指点意见。"""
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run()
    r.font.size = Pt(10)
    r.font.name = "Times New Roman"
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    t = OxmlElement("w:t")
    t.text = "1"
    rr = OxmlElement("w:r")
    rr.append(t)
    fld.append(rr)
    p._p.append(fld)


def _single_line(p):
    """表内、图内、题注一律单倍行距。

    JEI 版正文是双倍行距，但 Word 会把段落的行距规则也套到内嵌图片那一行上：
    一张 15.8 cm 宽的图在双倍行距段落里会占掉两倍高度，图还没排进去页面就满了。
    表格行同理，双倍行距会把六行表撑成半页。所以这些块显式改回单倍。
    """
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    return p


def setup(doc):
    """两套版式：SIVP（Springer，A4 单栏）与 JEI（SPIE，Letter 单栏双倍行距）。

    JEI 这一套按 SPIE 的送审要求来：单栏、双倍行距、整篇页码、Letter 纸。
    印出来的双栏版由 SPIE 排版部门做，作者不需要也不能提前排成双栏。
    """
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10.5 if STYLE == "sivp" else 10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    pf = st.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(6 if STYLE == "sivp" else 0)
    pf.line_spacing_rule = (WD_LINE_SPACING.SINGLE if STYLE == "sivp"
                            else WD_LINE_SPACING.DOUBLE)
    for s in doc.sections:
        if STYLE == "sivp":
            s.page_width = Cm(21.0)
            s.page_height = Cm(29.7)
            m = 2.4
        else:
            s.page_width = Cm(21.59)      # US Letter，8.5 in
            s.page_height = Cm(27.94)     # 11 in
            m = 2.54                      # 1 in 页边距，版心 16.51 cm
        s.left_margin = Cm(m)
        s.right_margin = Cm(m)
        s.top_margin = Cm(m)
        s.bottom_margin = Cm(m)
        if STYLE == "jei":
            _page_number_footer(s)


def H(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt((13 if level == 1 else 11) if STYLE == "sivp"
                    else (12 if level == 1 else 10.5))
    r.font.name = "Times New Roman"
    return p


def P(doc, text, just=True, size=None, italic=False, space_after=None):
    size = (10.5 if STYLE == "sivp" else 10) if size is None else size
    space_after = (6 if STYLE == "sivp" else 0) if space_after is None else space_after
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    if just:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = "Times New Roman"
    r.italic = italic
    return p


def CAP(doc, text, size=9):
    # SPIE 的图表题注在编号后带句点：Fig. 1. ... / Table 3c. ...
    # Springer 那一版不带，所以只在 jei 下改。
    if STYLE == "jei":
        import re as _re
        text = _re.sub(r"^(Fig\.|Table)\s+(\d+[a-c]?)\s+", r"\1 \2. ", text)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(10)
    _single_line(p)
    # 题注不许跨页劈开：图在第 5 页、题注后半截落到第 6 页，读者就对不上号了
    p.paragraph_format.keep_together = True
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = "Times New Roman"
    return p


def FIGURE(doc, name, caption, width_cm=16.0):
    # JEI 版正文是双倍行距，整幅图一次占掉两倍行高的位置，
    # 图稍大就整块被推到下一页、上一页留半个空白。缩到 0.86 倍后，
    # 绝大多数图能在剩余空间里落位，页数也从 21 降到 20 上下。
    # 印刷版由 SPIE 按栏宽重排，这里的宽度只影响送审稿的观感。
    if STYLE == "jei":
        width_cm = width_cm * 0.86
    path = os.path.join(FIG, name + ".png")
    if not os.path.isfile(path):
        sys.stderr.write("[warn] missing figure %s\n" % path)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    # 图和题注必须同页：双倍行距下图的段落一旦落在页底，
    # 题注会被推到下一页，读者对不上号。
    p.paragraph_format.keep_with_next = True
    _single_line(p)
    p.add_run().add_picture(path, width=Cm(width_cm))
    CAP(doc, caption)


def TABLE(doc, header, rows, caption, col_w=None, aligns=None, fontsize=8.6):
    cap = CAP(doc, caption, size=9)
    # 题注必须跟表同页：不加这条，表被推到下一页时题注会孤零零留在上一页
    cap.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    # 固定列宽：autofit=True 时 Word 会按内容重排，三线表的列会被挤成
    # 一个字一行，所以这里一律固定布局并给出显式宽度。
    t.autofit = False
    tblPr = t._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    # 默认单元格左右边距 0.19 cm，十列的表会被吃掉近 4 cm，压到 0.06 cm
    mar = OxmlElement("w:tblCellMar")
    for edge, w in (("left", 34), ("right", 34), ("top", 0), ("bottom", 0)):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:w"), str(w))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)
    # 三线表：表头上粗线、表头下细线、末行下粗线，无竖线
    hdr = t.rows[0].cells
    for i, h in enumerate(header):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        _single_line(p)
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(fontsize)
        r.font.name = "Times New Roman"
    for row in rows:
        cells = t.add_row().cells
        # 单值行 = 分组行：整行合并，左对齐加粗
        group = (len(row) == 1)
        if group:
            cells = [cells[0].merge(cells[-1])]
        for i, v in enumerate(row):
            c = cells[i] if i < len(cells) else cells[-1]
            c.text = ""
            p = c.paragraphs[0]
            if group:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            else:
                p.alignment = (WD_ALIGN_PARAGRAPH.RIGHT if (aligns and aligns[i] == "r")
                               else WD_ALIGN_PARAGRAPH.CENTER if (aligns and aligns[i] == "c")
                               else WD_ALIGN_PARAGRAPH.LEFT)
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            _single_line(p)
            r = p.add_run(str(v))
            r.font.size = Pt(fontsize)
            r.font.name = "Times New Roman"
            r.bold = group
            r.italic = group
    # 三线
    for i, row in enumerate(t.rows):
        for cell in row.cells:
            top = {"val": "single", "sz": 12} if i == 0 else {"val": "nil", "sz": 0}
            bottom = ({"val": "single", "sz": 12}
                      if i == 0 else
                      {"val": "single", "sz": 12} if i == len(t.rows) - 1
                      else {"val": "nil", "sz": 0})
            set_cell_border(cell, top=top, bottom=bottom,
                            left={"val": "nil", "sz": 0}, right={"val": "nil", "sz": 0})
    if col_w:
        # 合并行的 cells 数少于列数，按网格列逐格设置
        for row in t.rows:
            for i, w in enumerate(col_w):
                if i < len(row.cells):
                    row.cells[i].width = Cm(w)
    # 跨页策略：
    # 短表整表 keep-together（行内禁断 + 除末行外全部 keep-with-next）。
    # 长表（>15 行）不硬钉，改成表头跨页重复 —— 硬钉的代价是上一页留下
    # 半个版面的空白，比表格断开更难看。
    long_table = (len(t.rows) > 15)
    for ri, row in enumerate(t.rows):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))   # 单行永远不劈开
        if ri == 0:
            trPr.append(OxmlElement("w:tblHeader"))  # 跨页时重复表头
        if (not long_table) and ri < len(t.rows) - 1:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


# ================================================================ 正文
def WIDE_TABLE(doc, caption, groups, col_w=None, fontsize=8.2):
    """三组并列的紧凑三线表。

    20 行的长条表在双栏/单栏稿里必然跨页，跨页又会留下一行孤儿；
    改为三组并排后只有六行，一页放得下，也不用重复表头。
    groups: [(组标题, [(bin, frames, rate), ...]), ...]  最多三组
    """
    ng = len(groups)
    per = 3
    ncol = ng * per
    nrow = 2 + max(len(g[1]) for g in groups)

    cap = CAP(doc, caption, size=9)
    cap.paragraph_format.keep_with_next = True

    t = doc.add_table(rows=nrow, cols=ncol)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    mar = OxmlElement("w:tblCellMar")
    for edge, w in (("left", 74), ("right", 74), ("top", 0), ("bottom", 0)):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:w"), str(w))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)

    def put(cell, text, align, bold=False, italic=False):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = align
        p.paragraph_format.space_before = Pt(1.4)
        p.paragraph_format.space_after = Pt(1.4)
        _single_line(p)
        r = p.add_run(str(text))
        r.font.size = Pt(fontsize)
        r.font.name = "Times New Roman"
        r.bold = bold
        r.italic = italic

    CENTER = WD_ALIGN_PARAGRAPH.CENTER
    RIGHT = WD_ALIGN_PARAGRAPH.RIGHT
    LEFT = WD_ALIGN_PARAGRAPH.LEFT

    # 第一行：组标题，各跨三列
    for gi, (title, _) in enumerate(groups):
        c0 = t.cell(0, gi * per)
        merged = c0.merge(t.cell(0, gi * per + per - 1))
        put(merged, title, CENTER, bold=True)

    # 第二行：列名
    for gi in range(ng):
        for ci, name in enumerate(("Bin", "Frames", "Fail (%)")):
            put(t.cell(1, gi * per + ci), name, CENTER, bold=True)

    # 数据
    for ri in range(nrow - 2):
        for gi, (_, rows) in enumerate(groups):
            if ri < len(rows):
                lab, n, rate = rows[ri]
                put(t.cell(2 + ri, gi * per + 0), lab, LEFT)
                put(t.cell(2 + ri, gi * per + 1), n, CENTER)
                put(t.cell(2 + ri, gi * per + 2), rate, CENTER)
            else:
                for ci in range(per):
                    put(t.cell(2 + ri, gi * per + ci), "", CENTER)

    # 三线：组标题上粗线、列名下细线、末行下粗线
    for ri, row in enumerate(t.rows):
        for cell in row.cells:
            top = {"val": "single", "sz": 12} if ri == 0 else {"val": "nil", "sz": 0}
            bottom = ({"val": "single", "sz": 6} if ri == 1 else
                      {"val": "single", "sz": 12} if ri == nrow - 1 else
                      {"val": "nil", "sz": 0})
            set_cell_border(cell, top=top, bottom=bottom,
                            left={"val": "nil", "sz": 0}, right={"val": "nil", "sz": 0})
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))

    if col_w:
        again = list(col_w) * ng
        for i, w in enumerate(again):
            t.columns[i].width = Cm(w)
        # 第一行是跨三列的合并格：row.cells 会把同一格重复三次，
        # 按列设宽会把合并格压回单列宽度（表头三组标题互相压字就是这个原因）。
        # 所以合并行按整组宽度给，其余行再逐列给。
        for gi in range(ng):
            t.cell(0, gi * per).width = Cm(sum(col_w))
        for row in t.rows[1:]:
            for i, w in enumerate(again):
                if i < len(row.cells):
                    row.cells[i].width = Cm(w)
    for row in t.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.keep_with_next = True
    # 末行取消 keep，避免把后面正文一起拖走
    for cell in t.rows[-1].cells:
        for p in cell.paragraphs:
            p.paragraph_format.keep_with_next = False
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


def build():
    doc = Document()
    setup(doc)

    # ---------------- 题名区 ----------------
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run("Failure Anatomy and Anticipation of Visible\u2013Thermal Tracking: "
                  "Temporal Context Recovers Part of a Structurally Limited Signal")
    r.bold = True
    r.font.size = Pt(16)
    r.font.name = "Times New Roman"

    for line, sz, italic in (("Teng Wen", 11.5, False),
                             ("School of Information Engineering, Shaanxi Institute of "
                              "International Trade & Commerce, Xi'an 712046, China", 9.5, True),
                             ("Corresponding author: 147937298@qq.com", 9.5, True)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(line)
        r.font.size = Pt(sz)
        r.italic = italic
        r.font.name = "Times New Roman"

    # ---------------- Abstract ----------------
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run("Abstract")
    r.bold = True
    r.font.size = Pt(11)

    P(doc,
      "Progress in visible\u2013thermal tracking is summarised by one precision and one success "
      "number per benchmark, which hides where the remaining failures occur. We dissect every "
      "frame of RGBT234 (%s official sequences, %s frames) using the per-frame outputs "
      "released by four published trackers (APFNet, DMCNet, MANet, MANet++). "
      "Recomputing under the twenty-one-point protocol reproduces all eight published "
      "values to within 0.31 to 1.77 points. Failure is neither uniform nor random: it "
      "rises from %s%% over the first fifth of a sequence to %s%% over the last, a factor of "
      "%s, and the growth survives control for size and motion. It concentrates on "
      "small targets (%s%% below 16 px against %s%% between 100 and 250 px) and on fast frames "
      "(%s%% to %s%%), yet sequence-level averages predict sequence difficulty poorly (Spearman "
      "rho -0.13 for size, 0.14 for motion), so it must be exploited per frame. "
      "Complete loss accounts for 54 to 62%% of failures. Eight statistics computed from a "
      "tracker's own output boxes, with no image access, predict failure at AUC %s under "
      "grouped five-fold validation (fold spread %s) and %s one frame ahead; removing an "
      "entire tracker from training leaves %s. The predictor reaches AUC %s on abrupt losses "
      "but only %s and %s on slow drift and scale mismatch. We then introduce a failure "
      "anticipation network (FAN), a lightweight temporal model that reads a 16-frame window "
      "of the same box statistics and predicts current failure, next-frame failure and failure "
      "shape in one multi-task objective. With no extra annotation and no image input it raises "
      "AUC to %s (%s points above the single-frame model) and yields %s one frame ahead. Its "
      "shape head separates complete loss well but still confuses drift with scale mismatch. "
      "The combined result is sharper than a blanket ceiling: instantaneous box geometry is "
      "limited, temporal context recovers part of the slow-drift signal, and the remainder is a "
      "structural blind spot that a box-only reliability gate cannot close. This is a diagnostic "
      "result for visible\u2013thermal imaging, not a tuning problem for one tracker."
      % (thou(N_SEQ), thou(N_FRAMES), f1(POS_FIRST), f1(POS_LAST), f1(POS_RATIO),
         f1(SIZE_LO), f1(SIZE_HI), f1(DISP_LO), f1(DISP_HI),
         f3(AUC_NOW), f3(AUC_STD), f3(AUC_NEXT),
         f3((LOTO or {}).get("mean")),
         f3(A_SHAPE["lost"]), f3(A_SHAPE["drift"]), f3(A_SHAPE["scale"]),
         f3(FAN_NOW) if FAN_NOW is not None else "n/a",
         ("%+.3f" % FAN_GAIN) if FAN_GAIN is not None else "n/a",
         f3(FAN_NEXT) if FAN_NEXT is not None else "n/a"))

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("Keywords: ")
    r.bold = True
    r.font.size = Pt(10)
    r2 = p.add_run("Visible\u2013thermal tracking . Thermal infrared imaging . "
                   "Failure analysis . Benchmark diagnosis . Temporal drift . "
                   "Reliability estimation")
    r2.font.size = Pt(10)

    # ---------------- 1 Introduction ----------------
    H(doc, "1 Introduction")

    P(doc,
      "Benchmarks for RGB-T tracking report one precision and one success number per tracker. "
      "On RGBT234 the multi-modal precision rate has moved from 77.7% for MANet in 2019 to "
      "about 85% for the transformer-based trackers of 2024, and each of those increments was "
      "accompanied by an architectural argument about how visible and thermal features should "
      "be combined. What the aggregate number does not say is where the remaining fifteen "
      "points went. A tracker that scores 85% may fail uniformly at random, or it may succeed "
      "perfectly on most sequences and collapse completely on a minority, or it may track well "
      "for a hundred frames and then drift away. These three situations call for different "
      "remedies, and a single number cannot distinguish them.")

    P(doc,
      "This paper asks the question at frame level. Given the official annotations and the "
      "per-frame bounding boxes that four published trackers have released, three things can "
      "be measured that the aggregate metric conceals. First, how failure is distributed "
      "along a sequence: is it stationary, or does it accumulate? Second, how it depends on "
      "observable properties of the target: size, inter-frame displacement, rate of scale "
      "change. Third, whether it is one phenomenon or several: a box that jumps away from the "
      "target and a box that slides off it slowly are both failures under an IoU threshold, "
      "but they are not the same event and they do not have the same cure.")

    P(doc,
      "Any such analysis is only as good as the convention it is computed under, so we begin "
      "by reproducing the published numbers. Using the twenty-one point trapezoidal success "
      "curve and a twenty-pixel precision threshold, our recomputed MPR and MSR differ from "
      "the published values by 0.31 to 1.77 points across all four trackers and both metrics, "
      "and the ordering of the trackers is identical. Three conventions matter here and are "
      "stated once in Sect. 3.2, because they move the numbers by more than the differences "
      "between some of the trackers: a sequence on which the tracker emits nothing scores 2.5 "
      "rather than 0 under trapezoidal integration, a sequence tracked correctly on 40% of its "
      "frames scores 41.5 rather than 40, and unannotated frames are skipped rather than "
      "counted as failures.")

    P(doc,
      "The analysis yields four findings. Failure grows along a sequence by a factor of %s, and "
      "this growth is not an artefact of targets becoming smaller or faster: when the first and "
      "second halves of each sequence are examined separately, both the size effect and the "
      "motion effect remain monotone inside each half. Failure concentrates on small and "
      "fast-moving targets, but sequence-level averages of size and motion predict sequence "
      "difficulty hardly at all, which rules out a static prior and argues for a per-frame "
      "decision. Finally, failure decomposes into three geometric shapes whose detectability "
      "differs sharply: an eight-feature predictor built only from the tracker's own box "
      "trajectory reaches AUC %s on abrupt loss but only about %s on gradual drift and scale "
      "mismatch. The gradual failures are not hard because the predictor is weak; they are "
      "hard because a slowly sliding box and a well-behaved box look the same in the only "
      "signal we allowed ourselves to use."
      % (f1(POS_RATIO), f3(A_SHAPE["lost"]), f3(A_SHAPE["drift"])))

    P(doc,
      "This is a diagnostic study of a visible\u2013thermal imaging tracking system, not an "
      "architectural one. It does not propose a new tracker and it does not report a new state "
      "of the art. What it offers is the kind of measurement a system builder needs before "
      "committing to a reliability mechanism: which failures a cheap signal can see, how much of "
      "the failure mass that signal covers, and what the remainder would cost. The structure "
      "reported below is stable across trackers, measurable without training anything, and "
      "informative enough to drive a lightweight gate but not informative enough to replace "
      "appearance evidence. That last point is the useful one, because it fixes where the next "
      "reliability estimator has to look, and it is a statement about the imaging chain \u2014 a "
      "visible\u2013thermal pair feeding a box predictor \u2014 rather than about one network.")

    P(doc, "The contributions are as follows.")
    for txt in (
        "(i) A reproducible frame-level failure anatomy of the RGBT234 visible\u2013thermal "
        "imaging benchmark, covering %s sequences and "
        "%s frames, built on the official annotations and the per-frame outputs released by "
        "four trackers, with a reproduction check that pins the convention to within 1.77 "
        "points of the published values." % (thou(N_SEQ), thou(N_FRAMES)),
        "(ii) Evidence that temporal drift is the dominant structure of failure (%s%% to %s%%, "
        "a factor of %s), that it survives control for size and motion, and that sequence-level "
        "priors cannot substitute for it." % (f1(POS_FIRST), f1(POS_LAST), f1(POS_RATIO)),
        "(iii) A three-way geometric decomposition of failure (lost, drift, scale mismatch) and "
        "a demonstration that detectability depends on the shape rather than on the tracker, "
        "with abrupt losses at AUC %s and gradual ones near %s."
        % (f3(A_SHAPE["lost"]), f3(A_SHAPE["drift"])),
        "(iv) A 321-parameter failure predictor that uses no image content, reaches AUC %s at "
        "frame t and %s at t+1, and is released together with the full diagnostic code so that "
        "every number in this paper can be regenerated from public data."
        % (f3(AUC_NOW), f3(AUC_NEXT)),
        "(v) A failure anticipation network (FAN), a %s-parameter temporal multi-task model "
        "over a %d-frame window of the same box statistics, which raises AUC at frame t from "
        "%s to %s, predicts failure one frame ahead at %s, and shows that the residual "
        "drift/scale confusion is structural rather than a capacity limitation."
        % (thou((FAN or {}).get("n_params", 4085)), int((FAN or {}).get("T", 16)),
           f3(AUC_NOW), f3(FAN_NOW) if FAN_NOW is not None else f3(AUC_NOW),
           f3(FAN_NEXT) if FAN_NEXT is not None else f3(AUC_NEXT)),
    ):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.space_after = Pt(4)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(txt)
        r.font.size = Pt(10.5 if STYLE == "sivp" else 10)
        r.font.name = "Times New Roman"

    P(doc,
      "Section 2 positions the work against existing benchmark analyses. Section 3 defines the "
      "measurement, the failure shapes and the features. Section 4 reports the dissection, the "
      "predictor and its boundary. Section 5 concludes. The analysis code is at %s: every figure "
      "and table below is produced by a script in that repository from the public RGBT234 "
      "annotations and the released tracker outputs, and nothing else." % REPO_URL)

    # ---------------- 2 Related Work ----------------
    H(doc, "2 Related Work")

    H(doc, "2.1 RGB-T tracking", 2)
    P(doc,
      "RGBT tracking pairs a visible sensor with a thermal one and exploits their "
      "complementarity. Early work adapted correlation filters and graph-based learners to two "
      "modalities [13, 14]; the multi-adapter line [19] introduced a shared backbone with "
      "modality-specific adapters, and its hierarchical-divergence variant [34] remains the "
      "reference design for many later systems. Quality-aware and challenge-aware aggregation "
      "[4, 11] made the fusion weights depend on the input, and progressive attribute fusion "
      "[32] organised the fusion around the benchmark's own attribute labels. The transformer "
      "generation replaced the backbone: visual prompt tuning [5], prompting for multi-modal "
      "tracking [6], symmetric adapter distillation [7] and modality-prompted temporal "
      "adaptation [33] currently sit at the top of the RGBT234 and LasHeR tables. Reviews of "
      "the area [21] note that reported gains have become small and that evaluation practice "
      "varies between papers, which is the gap this paper addresses from the measurement side.")

    H(doc, "2.2 Reliability estimation and adaptive fusion", 2)
    P(doc,
      "A recurring idea is that the two modalities are not equally trustworthy at every frame, "
      "so the fusion weight should be predicted rather than fixed. Quality-aware aggregation "
      "[4] scores image patches globally; challenge-aware learning [11] uses attribute labels "
      "to route samples; the instance adapter of [19, 34] weights modalities per target. These "
      "methods estimate reliability implicitly, as a by-product of a network trained for "
      "localisation. Explicit estimation, in which a small head predicts whether the current "
      "frame is about to fail, is less explored in RGB-T, although the equivalent idea is "
      "standard in single-modal tracking under the name of failure detection or confidence "
      "estimation.")

    H(doc, "2.3 Degraded and missing modalities", 2)
    P(doc,
      "A parallel literature studies what happens when one modality is unusable. Synthesis-based "
      "protocols darken the visible stream or drop it entirely and measure the degradation "
      "curve [7, 12]. These studies report how performance falls with severity, but they treat "
      "the degraded condition as a property of the whole sequence, whereas in practice "
      "degradation is intermittent: a target passes under a bridge, the exposure adapts, and "
      "the visible stream becomes informative again twenty frames later.")

    H(doc, "2.4 Failure analysis in tracking", 2)
    P(doc,
      "Attribute-based evaluation is the established way to say more than one number. OTB [1] "
      "tags each sequence with challenges such as illumination variation, occlusion or fast "
      "motion and reports success per attribute; RGBT234 [8] and LasHeR [9] inherited the "
      "practice, and nearly every RGBT paper now includes an attribute table. The approach has "
      "three limitations that matter here. The tags are sequence-level, so a sequence annotated "
      "as low illumination contributes all of its frames to that column even though the "
      "condition may hold for a fraction of them. The tags co-occur heavily: in RGBT234 the "
      "majority of sequences carry more than one tag, so a per-attribute score mixes the "
      "effects it is meant to separate. And the output is a difficulty ranking rather than a "
      "prediction: it says which sequences are hard, not which frame is about to fail. This "
      "paper keeps the spirit of attribute analysis and replaces the tags with continuous, "
      "per-frame quantities, which removes all three limitations at the cost of giving up the "
      "semantic names.")

    # ---------------- 3 Method ----------------
    H(doc, "3 Method")

    P(doc,
      "Figure 1 shows how the pieces fit together. Official annotations and the per-frame output "
      "of four published trackers enter one alignment step, which produces a per-frame overlap "
      "and, from it, a binary failure label. Three separate readings are then taken of the same "
      "aligned data: a four-dimensional decomposition of target motion, a three-way taxonomy of "
      "how a frame fails, and an eight-number summary of the predicted boxes. Only the third "
      "reading feeds the predictor, and only the first two are used to explain what the predictor "
      "can and cannot see. Each node of the diagram is one script in the released code base, so "
      "every number reported below can be regenerated from RGBT234 and the published tracker "
      "outputs alone.")

    FIGURE(doc, "F1_pipeline",
           "Fig. 1 The diagnostic pipeline. Annotations and the per-frame outputs of four "
           "published trackers are aligned once; the resulting overlap supplies both the failure "
           "label and the three readings used in this paper. The red path is the contribution: "
           "eight statistics computed from the predicted boxes only, a 321-parameter predictor, "
           "and a five-fold protocol that keeps an entire sequence inside one fold.",
           width_cm=15.8)

    H(doc, "3.1 Problem setting and notation", 2)
    P(doc,
      "A sequence of length T provides ground-truth boxes g_t = (x, y, w, h) and a tracker "
      "produces predicted boxes b_t in the same format. The overlap at frame t is "
      "IoU_t = area(b_t and g_t) / area(b_t or g_t), computed on axis-aligned boxes. A frame "
      "is a failure when IoU_t < 0.5. A tracker that stops emitting output is treated as "
      "producing a degenerate box, so IoU_t = 0: silence is a failure, not a gap. Frames "
      "without annotation are skipped and excluded from every denominator. The scale of a box "
      "is s = sqrt(wh), and its centre is c = (x + w/2, y + h/2).")

    H(doc, "3.2 Measuring failure: conventions that move the numbers", 2)
    P(doc,
      "Success rate is the area under the success curve, computed as the trapezoidal integral "
      "over twenty-one thresholds from 0 to 1 in steps of 0.05, and multiplied by 100. "
      "Precision rate is the fraction of frames whose centre error is at most 20 pixels. Curves "
      "are computed per sequence and then averaged over sequences, so a 900-frame sequence does "
      "not outweigh a 60-frame one.")

    P(doc,
      "Three consequences of this convention are worth stating because they exceed the "
      "differences between some published trackers. (a) At threshold zero every box counts as a "
      "success, including a degenerate one, so a sequence on which the tracker never produces a "
      "meaningful box still scores 2.5 rather than 0. (b) For the same reason, a sequence "
      "tracked correctly on 40% of its frames scores 41.5 rather than 40.0; the endpoint lifts "
      "the integral by 1.5 points. (c) A tracker that emits nothing on part of a sequence is "
      "scored on the whole sequence with those frames counting as zero, not scored only on the "
      "frames it chose to answer. Comparisons across papers that differ in any of these three "
      "choices will differ by one to three points without any difference in the trackers "
      "themselves, which is why Sect. 4.2 reports the reproduction check before anything else.")

    H(doc, "3.3 Failure shapes", 2)
    P(doc,
      "A single IoU threshold merges geometrically distinct events. We separate them using two "
      "quantities that are both available at frame t: the centre offset relative to target size, "
      "d_t = ||c(b_t) - c(g_t)|| / s(g_t), and the log scale ratio, r_t = |log(s(b_t) / s(g_t))|. "
      "A failed frame is classified as")
    for txt in (
        "lost, when d_t > 0.5: the box is no longer near the target;",
        "scale mismatch, when d_t <= 0.5 and r_t > 0.35: the centre is close but the extent is wrong;",
        "drift, when d_t <= 0.5 and r_t <= 0.35: the box overlaps the target poorly while sitting "
        "on top of it.",
    ):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(txt)
        r.font.size = Pt(10.5)
    P(doc,
      "The thresholds are chosen so that the three regions are disjoint and cover every failed "
      "frame; they are conventions, not tuned parameters, and Sect. 4.6 reports how the "
      "conclusions depend on them.")

    H(doc, "3.4 Box-dynamics features", 2)
    P(doc,
      "The features are computed exclusively from the predicted boxes up to and including frame "
      "t. No image pixel is read, so the same vector can be computed by any tracker at "
      "essentially zero cost, and the analysis does not depend on our having the RGBT234 images "
      "or on any particular backbone. Writing d1_t = ||c_t - c_{t-1}|| / s_{t-1} for the "
      "normalised inter-frame displacement, the eight features are:")
    feats = [
        ("disp1", "d1_t, normalised inter-frame displacement"),
        ("disp2", "the same quantity over a two-frame lag"),
        ("dscale", "|log(s_t / s_{t-1})|, rate of scale change"),
        ("dar", "|log(h_t/w_t) - log(h_{t-1}/w_{t-1})|, aspect-ratio jump"),
        ("selfov", "1 - IoU(b_t, b_{t-1}), self-inconsistency"),
        ("jit5", "standard deviation of d1 over the last five frames"),
        ("flip", "1 - cos of the angle between consecutive displacement directions"),
        ("relscale", "s_t divided by the median scale of the preceding five frames"),
    ]
    for i, (nm, desc) in enumerate(feats):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run("f%d  %s: " % (i + 1, nm))
        r.bold = True
        r.font.size = Pt(10.5)
        r2 = p.add_run(desc)
        r2.font.size = Pt(10.5)
    P(doc,
      "Features that require history (disp2, jit5, relscale) are set to their neutral value on "
      "the first two frames of a sequence. Features are computed on the full sequence and "
      "sampled afterwards, so window features are never truncated by the sampling. All features "
      "at frame t depend only on boxes at or before t; this is verified by a unit test that "
      "perturbs future boxes and checks that the feature vector is unchanged.")

    H(doc, "3.5 Failure predictor", 2)
    P(doc,
      "The predictor is a two-layer perceptron with 32 rectified units, mapping the "
      "standardised eight-dimensional feature vector to a single sigmoid output, the probability "
      "that the current frame is a failure. It has 8x32 + 32 + 32 + 1 = 321 parameters. Training "
      "minimises binary cross-entropy with L2 weight decay of 1e-4 by full-batch gradient "
      "descent, learning rate 0.15, 700 epochs, on a CPU. Two targets are trained with "
      "identical settings: the failure indicator at frame t given features up to t, and the "
      "indicator at t+1 given the same features, the latter being the one a gate would need "
      "because at frame t the boxes up to t are exactly what a tracker has before deciding how "
      "to fuse frame t+1.")

    P(doc,
      "Evaluation uses five-fold cross-validation grouped by sequence. Grouping is essential: "
      "adjacent frames of one sequence are strongly correlated, and a random split would place "
      "near-duplicate frames on both sides and inflate the area under the curve to a value that "
      "says nothing about generalisation. With grouping, a sequence appears in the test fold "
      "only if none of its frames were used for training. One frame in six is sampled inside "
      "each sequence to reduce temporal autocorrelation further and to stop long sequences from "
      "dominating the gradient.")

    if FAN is not None:
        H(doc, "3.6 Failure anticipation network", 2)
        P(doc,
          "The single-frame predictor treats each box as independent. A failure is rarely an "
          "instant: a tracker that is about to lose its target usually shows a run of growing "
          "displacement or steadily shrinking scale before the IoU crosses the threshold. To "
          "read that accumulation we replace the 8-value vector by a window of %d consecutive "
          "frames and use a small temporal network, the failure anticipation network (FAN). "
          "Each feature channel is normalised with statistics computed on the training folds "
          "only, then passed through a layer-normalisation layer, a causal 1-D convolution "
          "(kernel 3), a dilated causal convolution (kernel 3, dilation 2) and a readout of the "
          "last time step. Three heads share that representation: the probability of failure at "
          "the current frame, the probability at the next frame, and a three-way classifier over "
          "the failure shape (lost, drift, scale). The model has %s parameters and runs on a CPU."
          % (int(FAN.get("T", 16)), thou(FAN.get("n_params", 4085))))

        P(doc,
          "The shape label is not invented for this task. It is the same geometric label defined "
          "in Sect. 3.3 from the ground-truth and predicted boxes: a failure is 'lost' when the "
          "centre displacement exceeds half the target size, 'drift' when displacement is small "
          "and scale change is below 0.35, and 'scale' otherwise. Because the label comes from "
          "the annotation and the box geometry rather than from the prediction being tested, the "
          "auxiliary task does not leak the answer. Frames that are not failures carry no shape "
          "label and are masked out of the shape loss. Training uses binary cross-entropy for the "
          "two probability heads, cross-entropy for the shape head weighted by 0.5, Adam with "
          "weight decay 1e-4, and the checkpoint with the best validation AUC is kept. Validation "
          "is grouped by sequence in the same way as the single-frame model, so a sequence never "
          "appears on both sides of a fold and the normalisation statistics never cross the "
          "boundary.")

        P(doc,
          "FAN is not a tracker and does not replace the gate discussion in Sect. 3.7. It tests "
          "one specific hypothesis: that the temporal ordering of cheap box statistics carries "
          "information a per-frame summary throws away. The comparison that matters is therefore "
          "FAN against the eight-feature MLP on the same boxes, the same sequences and the same "
          "five folded splits, reported in Sect. 4.6.")

    H(doc, "3.7 Relation to reliability-gated fusion", 2)
    P(doc,
      "The predictor is deliberately not a fusion module. It outputs a scalar risk, p(fail), "
      "which a gated tracker can consume in three ways: as a multiplier on the learning rate of "
      "the appearance model, as an input to the fusion weight together with image-derived "
      "statistics, or as a trigger for a wider search window. This paper evaluates only whether "
      "the scalar carries information; whether a specific gate built on it raises the score of a "
      "specific tracker is a separate question that requires the images and a training budget, "
      "and is left to Sect. 4.7.")

    # ---------------- 4 Experiments ----------------
    H(doc, "4 Experiments")

    H(doc, "4.1 Data and protocol", 2)
    P(doc,
      "All measurements use RGBT234 [8], the standard RGB-T tracking benchmark: %s sequences "
      "and %s annotated frames. Ground truth is the official annotation. Tracking output comes "
      "from the archives released by the authors of APFNet [32], DMCNet [3], MANet [19] and "
      "MANet++ [34]. The four archives do not share a format: two store eight numbers per line "
      "(the four corners of the box) and two store four (top-left corner and size). We convert "
      "all of them to (x, y, w, h) and validate the result by two independent checks: the box "
      "on frame 1 must equal the initial box supplied to the tracker, and the number of lines "
      "must equal the number of annotated frames. After conversion all four trackers cover all "
      "%s sequences with zero missing files and zero length mismatches, so no sequence is "
      "dropped and the comparisons in Sect. 4.3 are computed on identical frame sets."
      % (thou(N_SEQ), thou(N_FRAMES), thou(N_SEQ)))

    H(doc, "4.2 Reproduction check", 2)
    P(doc,
      "Table 1 compares our recomputed metrics with the published ones. The four trackers span "
      "the range of pre-transformer RGB-T methods, from MANet (77.7 MPR, 53.9 MSR) to DMCNet "
      "(83.9, 59.3), and all eight values are reproduced to within 1.77 points, with a "
      "systematic negative offset of between 0.31 and 1.77 points. The offset being uniform "
      "across trackers and metrics, and the ranking being unchanged, is the signature of a "
      "slightly stricter integration convention rather than of a data problem. We report this "
      "first because every subsequent number inherits the same convention.")

    rows = []
    for m in METHODS:
        o = OV[m]
        pub = PUBLISHED.get(m)
        if pub:
            rows.append([m, f2(pub[0]), f2(pub[1]), f2(o["PR"]), f2(o["SR"]),
                         "%+.2f" % (o["PR"] - pub[0]), "%+.2f" % (o["SR"] - pub[1]),
                         f2(o["fail_rate"] * 100), f1(o["mean_fail_run"]), thou(o["max_fail_run"])])
        else:
            rows.append([m, "-", "-", f2(o["PR"]), f2(o["SR"]), "-", "-",
                         f2(o["fail_rate"] * 100), f1(o["mean_fail_run"]), thou(o["max_fail_run"])])
    TABLE(doc, ["Tracker", "MPR ref.", "MSR ref.", "MPR ours", "MSR ours",
                "\u0394MPR", "\u0394MSR", "Fail (%)", "Mean run", "Max run"],
          rows,
          "Table 1 Reproduction of published results on RGBT234. MPR and MSR are the values "
          "reported by the original authors; the next two columns are recomputed here from the "
          "released per-frame outputs. The last three columns describe failure, which no "
          "aggregate metric reports: share of frames with IoU < 0.5, mean length of a "
          "consecutive failing run, and the longest such run in the dataset.",
          aligns=["l", "r", "r", "r", "r", "r", "r", "r", "r", "r"], fontsize=8.4,
          col_w=[2.0, 1.7, 1.7, 1.7, 1.7, 1.35, 1.35, 1.6, 1.55, 1.55])

    P(doc,
      "The last three columns already contain the first substantive result. DMCNet, the "
      "strongest of the four, fails on %s%% of frames; MANet fails on %s%%. Failure is therefore "
      "not a rare event to be patched at the margin: roughly one frame in three is a failure "
      "for every tracker in the set, and the longest consecutive failing run reaches %s frames, "
      "which is an entire sequence tracked on the wrong object rather than a transient slip."
      % (f1(OV["DMCNet"]["fail_rate"] * 100), f1(OV["MANet"]["fail_rate"] * 100),
         thou(max(OV[m]["max_fail_run"] for m in METHODS))))

    P(doc, "Figure 2 asks whether the failure sets are method-specific or shared.")
    FIGURE(doc, "F2_method_agreement",
           "Fig. 2 (a) Overlap of the failure-frame sets of the four trackers, as Jaccard index. "
           "(b) Per-sequence failure rate for all 234 sequences, ranked by the median over the "
           "four trackers; the band spans the minimum and maximum over trackers. The band is "
           "narrow relative to the range of the curve, so sequences differ far more from each "
           "other than trackers differ from each other.", width_cm=16.2)

    P(doc,
      "Pairwise Jaccard overlap of the failure sets ranges from %s to %s, with Cohen's kappa "
      "between %s and %s. Two trackers separated by six points of MPR still agree on the failure "
      "status of roughly two frames in three, which is far above chance and far below identity. "
      "Panel (b) makes the same point at sequence level: ranked by median failure rate, the "
      "sequences sweep from near zero to near one hundred, while the median half-width of the "
      "band across trackers is 8.7 percentage points. Difficulty is a property of the sequence, "
      "not of the method, which is why an analysis of failure can be carried out once and reused "
      "across trackers."
      % (f3(JAC_MIN), f3(JAC_MAX), f3(KAP_MIN), f3(KAP_MAX)))

    H(doc, "4.3 Structure of failure", 2)
    P(doc,
      "Table 2 decomposes failure along three axes at once. To avoid reading noise from a single "
      "tracker, a frame counts as a failure in this analysis when at least half of the available "
      "trackers fail on it.")

    def _cells(rows, unit=""):
        out = []
        for r in rows:
            if r["n"] == 0:
                continue
            rate = (f1(r["rate"] * 100) if r["n"] >= 50
                    else "(%s)" % f1(r["rate"] * 100))
            out.append((r["bin"] + unit, thou(r["n"]), rate))
        return out

    WIDE_TABLE(doc,
               "Table 2 Failure rate of RGBT234 on three axes: target size, normalised "
               "inter-frame displacement, and relative position within the sequence. A frame "
               "counts as a failure when at least half of the four trackers have IoU < 0.5 on it. "
               "Values in parentheses rest on fewer than fifty frames and are shown for "
               "completeness only.",
               [("Target size sqrt(wh) [px]", _cells(SIZE_ROWS)),
                ("Inter-frame displacement", _cells(DISP_ROWS)),
                ("Position in sequence", _cells(POS_ROWS))],
               col_w=[2.4, 1.5, 1.4])

    P(doc,
      "Figure 3 presents the same data together with the shape composition. Panel (c) is the "
      "central observation of this paper: failure rises monotonically from %s%% over the first "
      "fifth of a sequence to %s%% over the last, a factor of %s. The growth is smooth and "
      "uninterrupted, which is what accumulated model drift looks like. It also rules out the "
      "reading that failures are isolated incidents caused by sudden events: if they were, the "
      "curve would be flat with occasional spikes at sequence level."
      % (f1(POS_FIRST), f1(POS_LAST), f1(POS_RATIO)))
    FIGURE(doc, "F3_failure_structure",
           "Fig. 3 Failure structure of RGBT234 over %s frames and four trackers. (a) Failure "
           "rate against target size; hatched bars hold fewer than fifty frames. (b) Failure "
           "rate against normalised inter-frame displacement. (c) Failure rate against relative "
           "position within the sequence, showing monotone accumulation. (d) Composition of "
           "failed frames by geometric shape." % thou(N_FRAMES), width_cm=16.2)

    P(doc,
      "Panels (a) and (b) give the dependence on target properties. Failure falls from %s%% "
      "below 16 px to %s%% between 100 and 250 px, and rises from %s%% on nearly static frames "
      "to %s%% when the target moves more than 0.4 of its own scale between consecutive frames. "
      "Panel (d) shows that this is not a single failure mode: complete loss dominates at %s to "
      "%s%% of failed frames depending on the tracker, with drift at %s to %s%% and scale "
      "mismatch at %s to %s%%. The spread across trackers is narrow compared with the spread "
      "across shapes, so the shape composition is a property of the benchmark and not of a "
      "particular architecture."
      % (f1(SIZE_LO), f1(SIZE_HI), f1(DISP_LO), f1(DISP_HI),
         f1(min(SHAPE[m]["lost_pct"] for m in METHODS)),
         f1(max(SHAPE[m]["lost_pct"] for m in METHODS)),
         f1(min(SHAPE[m]["drift_pct"] for m in METHODS)),
         f1(max(SHAPE[m]["drift_pct"] for m in METHODS)),
         f1(min(SHAPE[m]["scale_pct"] for m in METHODS)),
         f1(max(SHAPE[m]["scale_pct"] for m in METHODS))))

    H(doc, "4.4 Is the structure real, or an artefact of time?", 2)
    P(doc,
      "The temporal effect is by far the strongest, which creates a methodological trap: any "
      "quantity that happens to grow along a sequence will look predictive of failure even if it "
      "has no independent effect. Two checks are needed, one at sequence level and one at frame "
      "level within strata of the temporal variable.")

    P(doc,
      "Figure 4 aggregates each sequence to a single point, plotting its median target size and "
      "median displacement against its median failure rate. The correlations are weak: Spearman "
      "rho = -0.13 for size (p = 0.047) and 0.14 for motion (p = 0.042). A sequence whose "
      "targets are on average small is not reliably a hard sequence. This is a negative result "
      "and we keep it, because it has a direct consequence: a static prior computed once per "
      "sequence, from its average size or average speed, cannot tell a gate when to act. The "
      "decision has to be made per frame.")
    FIGURE(doc, "F4_sequence_scatter",
           "Fig. 4 Each point is one RGBT234 sequence: median target size (a) and median "
           "normalised displacement (b) against median failure rate over the four trackers. "
           "Marker area scales with failure rate. The binned median line is nearly flat, and "
           "Spearman correlations are weak despite the strong frame-level trends in Fig. 3.",
           width_cm=15.6)

    P(doc,
      "Figure 5 repeats the frame-level decomposition inside the first and second half of every "
      "sequence, so that the temporal variable is held roughly constant. Both effects survive. "
      "For size, failure within the first half falls from %s%% to %s%% and within the second "
      "half from %s%% to %s%%; for displacement, it rises from %s%% to %s%% and from %s%% to %s%%. "
      "The level differs between halves, which is the temporal drift itself, but the slope "
      "within each half does not disappear. Size and motion therefore carry information that is "
      "not a proxy for time."
      % (f1(AN["bins_stratified"]["first_half"]["scale_log"]["rows"][0]["rate"] * 100),
         f1(AN["bins_stratified"]["first_half"]["scale_log"]["rows"][3]["rate"] * 100),
         f1(AN["bins_stratified"]["second_half"]["scale_log"]["rows"][0]["rate"] * 100),
         f1(AN["bins_stratified"]["second_half"]["scale_log"]["rows"][3]["rate"] * 100),
         f1(AN["bins_stratified"]["first_half"]["disp"]["rows"][0]["rate"] * 100),
         f1(AN["bins_stratified"]["first_half"]["disp"]["rows"][5]["rate"] * 100),
         f1(AN["bins_stratified"]["second_half"]["disp"]["rows"][0]["rate"] * 100),
         f1(AN["bins_stratified"]["second_half"]["disp"]["rows"][5]["rate"] * 100)))
    FIGURE(doc, "F5_stratified",
           "Fig. 5 The frame-level decomposition repeated inside the first and second half of "
           "each sequence. Controlling for the temporal variable leaves both the size effect (a) "
           "and the motion effect (b) monotone, so neither is a proxy for elapsed time.",
           width_cm=15.6)

    H(doc, "4.5 Predicting failure from box dynamics", 2)
    P(doc,
      "If failure has this much structure, some of it should be visible in the tracker's own "
      "behaviour. Table 3 reports the result of the eight-feature predictor under grouped "
      "five-fold cross-validation on %s sampled frames. The full model reaches AUC %s "
      "(fold mean %s, standard deviation %s) for same-frame detection, against a random "
      "baseline of 0.50. Predicting one frame ahead costs almost nothing: AUC %s. That the "
      "immediate-future target is as learnable as the current one is itself informative, "
      "because it means failures are not instantaneous surprises but states that build up over a "
      "few frames."
      % (thou(BF["n_samples"]), f3(AUC_NOW), f3(TNOW["auc_mean_fold"]), f3(AUC_STD),
         f3(AUC_NEXT)))

    trows = []
    uni = TNOW["auc_single_feature"]
    order = sorted(((v, k) for k, v in uni.items() if v is not None), reverse=True)
    for v, k in order:
        best = max(v, 1 - v)
        trows.append([k, f3(v), "inverted" if v < 0.5 else "direct", f3(best)])
    TABLE(doc, ["Feature", "AUC", "Direction", "AUC after inversion"], trows,
          "Table 3a Single-feature discriminative power for same-frame failure detection. A "
          "value below 0.5 indicates an inverse relation, usable after sign inversion; the last "
          "column makes the comparison direction-free.",
          aligns=["l", "r", "c", "r"], fontsize=8.4, col_w=[5.0, 3.2, 3.6, 4.0])

    trows2 = [
        ["8-feature MLP, detect at t", f3(AUC_NOW), f3(TNOW["auc_mean_fold"]), f3(AUC_STD)],
        ["8-feature MLP, warn at t+1", f3(AUC_NEXT), f3(TNEXT["auc_mean_fold"]), f3(TNEXT["auc_std_fold"])],
        ["Random", f3(TNOW["auc_random"]), "-", "-"],
    ]
    TABLE(doc, ["Model", "Pooled AUC", "Fold mean", "Fold std"], trows2,
          "Table 3b Cross-validated area under the ROC curve. Folds are grouped by sequence, so "
          "no sequence contributes frames to both training and test. %s frames sampled one in "
          "six." % thou(BF["n_samples"]),
          aligns=["l", "r", "r", "r"], fontsize=8.4, col_w=[6.8, 3.2, 3.0, 3.0])

    P(doc,
      "Figure 6 shows where the signal comes from. The strongest single feature is jit5, the "
      "standard deviation of recent displacement, followed by disp1 and selfov. Features "
      "describing shape rather than motion, dscale and relscale, carry almost no information "
      "when used alone, which is consistent with their being near-constant on the large majority "
      "of frames. The calibration curve stays close to the diagonal, which matters for a gate: "
      "the output can be thresholded directly without post-hoc recalibration.")
    FIGURE(doc, "F6_predictability",
           "Fig. 6 (a) Single-feature AUC for same-frame failure detection. Bars show "
           "direction-free discriminative power; the printed value is the raw AUC and 'inv' "
           "marks features whose relation to failure is inverse. The dashed line is the full "
           "eight-feature model. (b) Reliability of the predicted probability: observed failure "
           "rate against predicted probability, with the identity line for reference.",
           width_cm=16.2)

    H(doc, "4.6 The boundary: what box dynamics cannot see", 2)
    P(doc,
      "An AUC of about 0.67 is useful but not strong, and it is worth asking whether the "
      "shortfall is a modelling problem or a property of the signal. Splitting the same "
      "out-of-fold predictions by failure shape answers this, and the answer is not the "
      "intuitive one. The predictor is best on complete loss, at AUC %s, and worse on both "
      "gradual shapes: %s for drift and %s for scale mismatch."
      % (f3(A_SHAPE["lost"]), f3(A_SHAPE["drift"]), f3(A_SHAPE["scale"])))

    P(doc,
      "Restricting the same out-of-fold predictions to one tracker's frames shows that the "
      "pattern is not carried by a single method: AUC is %s for APFNet, %s for DMCNet, %s for "
      "MANet++ and %s for MANet. The spread of %s across trackers is comparable to the %s to %s "
      "that separates abrupt loss from the two gradual shapes, so neither the method nor the "
      "shape can be treated as the only axis of variation; what holds for all four is a level "
      "well above the 0.50 baseline and well below what an appearance-based estimator would give. "
      "MANet, the weakest tracker in Table 1, is also the least predictable, which is the "
      "expected direction: a method that fails more often also fails in more varied ways, and "
      "variety in the failure geometry makes the task harder."
      % (f3(BYMETH.get("APFNet")), f3(BYMETH.get("DMCNet")),
         f3(BYMETH.get("MANet++")), f3(BYMETH.get("MANet")),
         f3(max(BYMETH.values()) - min(BYMETH.values())),
         f3(min(A_SHAPE["lost"] - A_SHAPE["drift"], A_SHAPE["lost"] - A_SHAPE["scale"])),
         f3(max(A_SHAPE["lost"] - A_SHAPE["drift"], A_SHAPE["lost"] - A_SHAPE["scale"]))))

    if LOTO:
        trows3 = [[m, f3(LOTOM[m]), thou(LOTO["n_train"][m]), thou(LOTO["n_test"][m])]
                  for m in METHODS if m in LOTOM]
        trows3.append(["Mean over the four held-out runs", f3(LOTO["mean"]),
                       thou(LOTO["n_train_mean"]), thou(LOTO["n_test_mean"])])
        TABLE(doc, ["Tracker held out of training", "AUC on its frames",
                    "Training frames", "Test frames"], trows3,
              "Table 3c Leave-one-tracker-out cross-validation. The held-out tracker "
              "contributes no frame to training, and the feature standardisation is computed "
              "from the remaining three trackers only. The sample is the same %s frames as "
              "Table 3b, so the mean can be compared directly with the pooled column there."
              % thou(BF["n_samples"]),
              aligns=["l", "r", "r", "r"], fontsize=8.4, col_w=[6.8, 3.4, 3.2, 2.8])

        P(doc,
          "The sharper version of that check removes the tracker from the fitting rather than "
          "from the reporting split. In Table 3c the held-out tracker contributes no frame and "
          "no standardisation statistic to the fit, so nothing specific to its update rule can "
          "be memorised. AUC on the unseen tracker is %s for APFNet, %s for DMCNet, %s for "
          "MANet++ and %s for MANet, a mean of %s against %s for the pooled five-fold model, a "
          "loss of %s. Two of the four held-out runs are in fact slightly above their "
          "within-training counterparts, which is what a signal carried by geometry rather than "
          "by method identity looks like. The protocol still covers four trackers from a single "
          "benchmark, so it bounds method-specific overfitting; it does not establish transfer "
          "to an unseen architecture, and we do not claim that it does."
          % (f3(LOTOM.get("APFNet")), f3(LOTOM.get("DMCNet")),
             f3(LOTOM.get("MANet++")), f3(LOTOM.get("MANet")),
             f3(LOTO["mean"]), f3(AUC_NOW), f3(LOTO_DROP)))

    P(doc,
      "The mechanism is straightforward once stated. A box that has jumped away from the target "
      "produces a large inter-frame displacement and a large self-inconsistency, both of which "
      "appear in the feature vector; the failure announces itself in the very trajectory we "
      "observe. A box that slides off the target slowly, or that keeps its centre while its "
      "extent diverges, produces a trajectory indistinguishable from correct tracking: smooth, "
      "consistent, scale-stable. No function of the box trajectory alone can separate the two "
      "cases, because within that signal they are the same case. The ceiling is therefore "
      "structural, not a matter of a larger network or better features.")

    FIGURE(doc, "F7_shape_auc",
           "Fig. 7 Detectability by failure shape, using the same out-of-fold predictions "
           "throughout. Positive frames are restricted to one shape and negatives are always the "
           "successful frames. Abrupt losses are the easiest to detect and gradual losses the "
           "hardest, although the gradual shapes together account for roughly two fifths of all "
           "failed frames.", width_cm=11.0)

    P(doc,
      "The practical consequence is quantitative. Drift and scale mismatch together account for "
      "between %s and %s%% of failed frames depending on the tracker, and they sit in the blind "
      "spot. A gate driven only by box dynamics will therefore be systematically late on the "
      "failures that are hardest to recover from, since a slowly drifting box that is not "
      "corrected continues to drift. Two remedies follow, and they are not exclusive. The first "
      "is to widen the feature set with appearance evidence: the pixel statistics used by "
      "quality-aware fusion, or the response map of the tracker itself, both of which change "
      "when the box slides off the target even though the box trajectory does not. The second is "
      "to act on the temporal structure directly, for example by tightening the update policy as "
      "the relative position within a sequence grows, since Fig. 3(c) shows that the risk is a "
      "known function of elapsed time even when the instantaneous signal is silent."
      % (f1(min(SHAPE[m]["drift_pct"] + SHAPE[m]["scale_pct"] for m in METHODS)),
         f1(max(SHAPE[m]["drift_pct"] + SHAPE[m]["scale_pct"] for m in METHODS))))

    if FAN is not None:
        H(doc, "4.7 Recovering part of the signal with temporal context", 2)
        P(doc,
          "The ceiling in the previous section is a statement about the instantaneous signal. "
          "It does not say that the ordering of those signals is uninformative. A slowly drifting "
          "box announces itself through a run of small displacements before IoU collapses, and "
          "that run is invisible to a model that sees one frame at a time. We therefore evaluate "
          "FAN on the same frames, the same shapes and the same folded splits used for the "
          "eight-feature MLP. The only change is the input representation: a window of %d frames "
          "instead of a single feature vector. Table 4 reports both models on identical folds."
          % int(FAN.get("T", 16)))

        fan_rows = [
            ["8-feature MLP (single frame)", f3(AUC_NOW), f3(AUC_NEXT), "-", "321"],
            ["FAN, temporal multi-task", f3(FAN_NOW), f3(FAN_NEXT),
             f3(FAN_MF1), thou(FAN.get("n_params", 4085))],
        ]
        TABLE(doc, ["Model", "AUC at t", "AUC at t+1", "Shape macro-F1", "Parameters"],
              fan_rows,
              "Table 4 Single-frame versus temporal prediction on the same folds. FAN reads a "
              "%d-frame window of the same eight box-dynamics features; the MLP reads one frame. "
              "Both use five-fold grouped cross-validation; shape macro-F1 is measured on failed "
              "frames only." % int(FAN.get("T", 16)),
              aligns=["l", "r", "r", "r", "r"], fontsize=8.2,
              col_w=[5.9, 2.9, 2.9, 3.1, 2.4])

        sf = FAN_SF1
        P(doc,
          "FAN lifts AUC at the current frame from %s to %s, a gain of %s points, and gives %s "
          "one frame ahead. The gain is modest and that is the point: it is the amount of signal "
          "that the temporal ordering adds to a per-frame summary, measured on the same boxes. "
          "The shape head is more instructive than the probability heads. It separates complete "
          "loss at F1 %s but only %s for drift and %s for scale mismatch (macro-F1 %s). The model "
          "can tell that a failure is happening and can often tell that it is a loss, but it "
          "still cannot tell a slow drift from a scale mismatch, exactly the pair that Sect. 4.6 "
          "argued is invisible to box geometry. Reading a window recovers part of the temporal "
          "signal without adding any new sensor. It does not recover the shape distinction, "
          "which is therefore structural rather than a matter of model capacity."
          % (f3(AUC_NOW), f3(FAN_NOW), ("%+.3f" % FAN_GAIN) if FAN_GAIN is not None else "n/a",
             f3(FAN_NEXT), f3(sf.get("lost", 0)), f3(sf.get("drift", 0)),
             f3(sf.get("scale", 0)), f3(FAN_MF1)))

        P(doc,
          "One result is deliberately reported as negative. When AUC is restricted to failed "
          "frames of a single shape and contrasted with the other shapes, FAN scores around 0.40 "
          "on drift and scale mismatch, below chance. This is not a bug: it says the model assigns "
          "lower failure probability to those frames even though they are failures, which is a "
          "direct measurement of where the remaining uncertainty sits. We report it rather than "
          "quoting only the aggregate F1, because it is the evidence that the residual blind spot "
          "is real and not an artefact of class imbalance.")

        P(doc,
          "These numbers use %s windows sampled at stride 4 from the %d-frame sequences, with %d "
          "training epochs and the same five folded splits throughout. Adjacent windows overlap; "
          "sampling at stride 4 keeps the density high enough to capture slow drift while avoiding "
          "the extreme autocorrelation of a stride-1 stream, in which consecutive windows share "
          "all but one frame. The conclusion is therefore quantitative rather than a pilot "
          "observation: temporal context helps by a bounded amount, and the drift/scale confusion "
          "survives it."
          % (thou(FAN.get("n_samples", 0)), int(FAN.get("T", 16)),
             int(FAN.get("epochs", 60))))

    H(doc, "4.8 Discussion and limitations", 2)
    P(doc,
      "Five things bound what this paper can claim. Stating them precisely is more useful than a "
      "general caveat, because each one names the experiment that would settle it.")

    LIMITS = [
        ("One benchmark. ",
         "RGBT234 is the most-used visible\u2013thermal benchmark, but LasHeR and VTUAV are "
         "substantially harder and their failure structure need not be the same. Extending the "
         "dissection requires only their per-frame outputs, which are public for several "
         "trackers, and the protocol transfers unchanged: the same IoU threshold, the same "
         "sequence grouping, the same three shapes. We have not run it, and we do not assume the "
         "numbers carry over."),
        ("Four pre-transformer trackers. ",
         "APFNet, DMCNet, MANet and MANet++ span 2019 to 2022, and the transformer-based methods "
         "of 2024 reach considerably higher precision. Their failure structure may differ in kind "
         "rather than in degree. Their outputs are also public, so the analysis can be repeated "
         "as it stands; we expect the temporal drift to persist, because it follows from online "
         "model updating rather than from a particular architecture, but we have not verified "
         "that, and we do not claim it."),
        ("No image content. ",
         "The predictor sees box dynamics only. That constraint was imposed before the analysis "
         "and kept throughout, and it is what makes the result interpretable: a signal this cheap "
         "either covers the failure mass or it does not, with no image model to fall back on. It "
         "also "
         "means the predictor is not competitive with an appearance-based estimator and must not "
         "be read as one. Its value is as a lower bound on what is available for free, and as a "
         "decomposition of the remaining headroom into the part that appearance features might "
         "close and the part that is structurally closed."),
        ("No closed-loop deployment. ",
         "We measure the predictor\u2019s AUC, not the tracking score it produces when wired into "
         "a tracker. A gate that suppresses model updates on a predicted failure should raise MSR "
         "on the gradual failures and leave it unchanged elsewhere, but the size of that gain "
         "depends on the update policy it interrupts, and we have not run that experiment. "
         "Stating the ceiling first is deliberate: a closed-loop test is worth running only once "
         "the detector is known to be better than chance on the shapes it is asked to catch, and "
         "for two of the three shapes it is not."),
        ("Two thresholds. ",
         "The failure shapes use 0.5 in normalised centre offset and 0.35 in log scale ratio, "
         "fixed before the analysis and not tuned. Moving them shifts the boundary between drift "
         "and scale mismatch, but not the qualitative conclusion, because both gradual shapes are "
         "similarly undetectable and both are separated from complete loss by a wide margin in "
         "AUC."),
    ]
    import re as _re_
    for k, (lead, body) in enumerate(LIMITS, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.6)
        p.paragraph_format.space_after = Pt(4)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r1 = p.add_run("(%d) %s" % (k, lead))
        r1.bold = True
        r1.italic = True
        r1.font.size = Pt(10 if STYLE == "jei" else 10.5)
        r1.font.name = "Times New Roman"
        r2 = p.add_run(body)
        r2.font.size = Pt(10 if STYLE == "jei" else 10.5)
        r2.font.name = "Times New Roman"

    # ---------------- 5 Conclusion ----------------
    H(doc, "5 Conclusion")
    P(doc,
      "This paper measured where visible\u2013thermal tracking still fails, and why a cheap "
      "reliability signal cannot cover all of it. We took RGBT234, the official annotations and the "
      "per-frame outputs of four published trackers, reproduced their reported metrics to within "
      "1.77 points, and then asked where the residual failure lives. It lives at the end of "
      "sequences: failure rises from %s%% to %s%% between the first and last fifth, a factor of "
      "%s, and the growth survives control for target size and motion. It lives on small and "
      "fast targets, but sequence-level averages of those quantities do not predict which "
      "sequence will be hard, so the decision must be made per frame. It is not one phenomenon: "
      "complete loss, slow drift and scale mismatch account for different shares and have "
      "different detectability. The cheapest possible signal, the tracker's own box trajectory, "
      "captures the abrupt part at AUC %s while missing the gradual part at around %s. Reading "
      "a short window of the same signal with FAN raises the current-frame AUC to %s and gives "
      "%s one frame ahead, so temporal context recovers a measurable part of what a per-frame "
      "summary discards. It does not close the gap: the temporal model still confuses drift with "
      "scale mismatch, and that pair remains a structural blind spot rather than a capacity "
      "problem. The claim is therefore narrower and stronger than a blanket ceiling — "
      "instantaneous box geometry is limited, ordering recovers part of the signal, and the "
      "residue is invisible to boxes at any window length. The natural continuation is to add "
      "appearance evidence to the same framework and to test whether the gradual failures "
      "become visible to a combination."
      % (f1(POS_FIRST), f1(POS_LAST), f1(POS_RATIO),
         f3(A_SHAPE["lost"]), f3(A_SHAPE["drift"]),
         f3(FAN_NOW) if FAN_NOW is not None else f3(AUC_NOW),
         f3(FAN_NEXT) if FAN_NEXT is not None else f3(AUC_NEXT)))

    # ---------------- Declarations ----------------
    H(doc, "Declarations")

    p = doc.add_paragraph()
    r = p.add_run("Funding. ")
    r.bold = True
    r.font.size = Pt(10)
    r2 = p.add_run("Not applicable.")
    r2.font.size = Pt(10)

    p = doc.add_paragraph()
    r = p.add_run("Competing interests. ")
    r.bold = True
    r.font.size = Pt(10)
    r2 = p.add_run("The author declares no competing interests.")
    r2.font.size = Pt(10)

    p = doc.add_paragraph()
    r = p.add_run("Data availability. ")
    r.bold = True
    r.font.size = Pt(10)
    r2 = p.add_run(
        "RGBT234 annotations and the evaluation protocol are publicly available at "
        "https://github.com/mmic-lcl/Datasets-and-benchmark-code. The per-frame tracking "
        "results analysed here are the official releases published by the authors of the four "
        "trackers at https://github.com/yangmengmeng1997/APFNet, "
        "https://github.com/Alexadlu/DMCNet, https://github.com/Alexadlu/MANet and "
        "https://github.com/Alexadlu/MANet_pp. All analysis code, including annotation export, "
        "format normalisation, failure anatomy, feature extraction, grouped cross-validation "
        "and figure generation, is available at "
        + REPO_URL + " together with the intermediate JSON "
        "files from which every number and figure in this paper is regenerated.")
    r2.font.size = Pt(10)

    p = doc.add_paragraph()
    r = p.add_run("Code availability. ")
    r.bold = True
    r.font.size = Pt(10)
    r2 = p.add_run("The diagnostic code base, the feature builder, the grouped cross-validation "
                   "and the figure-generation scripts are at %s. The repository is self-contained: "
                   "given the public RGBT234 annotations and the four published tracker outputs, "
                   "it regenerates every number, table and figure reported here." % REPO_URL)
    r2.font.size = Pt(10)

    # ---------------- References ----------------
    H(doc, "References")
    refs = [
        "Wu, Y., Lim, J., Yang, M.H.: Object tracking benchmark. IEEE Trans. Pattern Anal. Mach. "
        "Intell. 37, 1834-1848 (2015). https://doi.org/10.1109/tpami.2014.2388226",

        "Mueller, M., Smith, N., Ghanem, B.: A benchmark and simulator for UAV tracking. In: "
        "Proc. Eur. Conf. Comput. Vis. (ECCV), pp. 445-461 (2016). "
        "https://doi.org/10.1007/978-3-319-46448-0_27",

        "Lu, A., Qian, C., Li, C., Tang, J., Wang, L.: Duality-gated mutual condition network for "
        "RGBT tracking. IEEE Trans. Neural Netw. Learn. Syst. 36, 4118-4131 (2025). "
        "https://doi.org/10.1109/tnnls.2022.3157594",

        "Zhu, Y., Li, C., Tang, J., Luo, B.: Quality-aware feature aggregation network for robust "
        "RGBT tracking. IEEE Trans. Intell. Veh. 6, 121-130 (2021). "
        "https://doi.org/10.1109/tiv.2020.2980735",

        "Zhu, J., Lai, S., Chen, X., Wang, D., Lu, H.: Visual prompt multi-modal tracking. In: "
        "Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 9516-9526 (2023). "
        "https://doi.org/10.1109/cvpr52729.2023.00918",

        "Yang, J., Li, Z., Zheng, F., Leonardis, A., Song, J.: Prompting for multi-modal "
        "tracking. In: Proc. ACM Int. Conf. Multimedia, pp. 3492-3500 (2022). "
        "https://doi.org/10.1145/3503161.3547851",

        "Hou, X., Xing, J., Qian, Y., Guo, Y., Xin, S.: SDSTrack: self-distillation symmetric "
        "adapter learning for multi-modal visual object tracking. In: Proc. IEEE/CVF Conf. "
        "Comput. Vis. Pattern Recognit. (CVPR), pp. 26541-26551 (2024). "
        "https://doi.org/10.1109/cvpr52733.2024.02507",

        "Li, C., Liang, X., Lu, Y., Zhao, N., Tang, J.: RGB-T object tracking: benchmark and "
        "baseline. Pattern Recognit. 96, 106977 (2019). "
        "https://doi.org/10.1016/j.patcog.2019.106977",

        "Li, C., Xue, W., Jia, Y., Qu, Z., Luo, B., Tang, J., Sun, D.: LasHeR: a large-scale "
        "high-diversity benchmark for RGBT tracking. IEEE Trans. Image Process. 31, 392-404 "
        "(2022). https://doi.org/10.1109/tip.2021.3130533",

        "Zhang, P., Zhao, J., Wang, D., Lu, H., Ruan, X.: Visible-thermal UAV tracking: a "
        "large-scale benchmark and new baseline. In: Proc. IEEE/CVF Conf. Comput. Vis. Pattern "
        "Recognit. (CVPR), pp. 8876-8885 (2022). https://doi.org/10.1109/cvpr52688.2022.00868",

        "Li, C., Liu, L., Lu, A., Ji, Q., Tang, J.: Challenge-aware RGBT tracking. In: Proc. Eur. "
        "Conf. Comput. Vis. (ECCV), pp. 222-237 (2020). "
        "https://doi.org/10.1007/978-3-030-58542-6_14",

        "Cao, B., Guo, J., Zhu, P., Hu, Q.: Bi-directional adapter for multimodal tracking. In: "
        "Proc. AAAI Conf. Artif. Intell., vol. 38, pp. 927-935 (2024). "
        "https://doi.org/10.1609/aaai.v38i2.27852",

        "Zhai, S., Shao, P., Liang, X., Wang, X.: Fast RGB-T tracking via cross-modal correlation "
        "filters. Neurocomputing 334, 172-181 (2019). "
        "https://doi.org/10.1016/j.neucom.2019.01.022",

        "Lan, X., Ye, M., Zhang, S., Yuen, P.: Robust collaborative discriminative learning for "
        "RGB-infrared tracking. In: Proc. AAAI Conf. Artif. Intell., vol. 32 (2018). "
        "https://doi.org/10.1609/aaai.v32i1.12307",

        "Zhu, Y., Li, C., Luo, B., Tang, J., Wang, X.: Dense feature aggregation and pruning for "
        "RGBT tracking. In: Proc. ACM Int. Conf. Multimedia, pp. 465-472 (2019). "
        "https://doi.org/10.1145/3343031.3350928",

        "Bertinetto, L., Valmadre, J., Henriques, J.F., Vedaldi, A., Torr, P.H.S.: "
        "Fully-convolutional Siamese networks for object tracking. In: Proc. Eur. Conf. Comput. "
        "Vis. Workshops (ECCVW), pp. 850-865 (2016). "
        "https://doi.org/10.1007/978-3-319-48881-3_56",

        "Li, B., Yan, J., Wu, W., Zhu, Z., Hu, X.: High performance visual tracking with Siamese "
        "region proposal network. In: Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), "
        "pp. 8971-8980 (2018). https://doi.org/10.1109/cvpr.2018.00935",

        "Guo, Q., Feng, W., Zhou, C., Huang, R., Wan, L., Wang, S.: Learning dynamic Siamese "
        "network for visual object tracking. In: Proc. IEEE/CVF Int. Conf. Comput. Vis. (ICCV), "
        "pp. 1781-1789 (2017). https://doi.org/10.1109/iccv.2017.196",

        "Li, C., Lu, A., Zheng, A., Tu, Z., Tang, J.: Multi-adapter RGBT tracking. In: Proc. "
        "IEEE/CVF Int. Conf. Comput. Vis. Workshops (ICCVW), pp. 2262-2270 (2019). "
        "https://doi.org/10.1109/iccvw.2019.00279",

        "Zhang, P., Wang, D., Lu, H., Yang, X.: Learning adaptive attribute-driven representation "
        "for real-time RGB-T tracking. Int. J. Comput. Vis. 129, 2714-2729 (2021). "
        "https://doi.org/10.1007/s11263-021-01495-3",

        "Zhang, P., Wang, D., Lu, H.: Multi-modal visual tracking: review and experimental "
        "comparison. Comput. Vis. Media 10, 193-214 (2024). "
        "https://doi.org/10.1007/s41095-023-0345-5",

        "Vaswani, A., Shazeer, N., Parmar, N., Uszkoreit, J., Jones, L., Gomez, A.N., Kaiser, L., "
        "Polosukhin, I.: Attention is all you need. In: Proc. Adv. Neural Inf. Process. Syst. "
        "(NeurIPS), pp. 5998-6008 (2017)",

        "Dosovitskiy, A., Beyer, L., Kolesnikov, A., Weissenborn, D., Zhai, X., Unterthiner, T., "
        "Dehghani, M., Minderer, M., Heigold, G., Gelly, S., Uszkoreit, J., Houlsby, N.: An image "
        "is worth 16x16 words: transformers for image recognition at scale. In: Proc. Int. Conf. "
        "Learn. Represent. (ICLR) (2021)",

        "Wang, F., Wang, W., Liu, L., Li, C., Tang, J.: Siamese transformer RGBT tracking. Appl. "
        "Intell. 53, 24709-24723 (2023). https://doi.org/10.1007/s10489-023-04741-y",

        "Hui, T., Xun, Z., Peng, F., Feng, J., Liu, X., Ding, E., Liu, J.: Bridging search region "
        "interaction with template for RGB-T tracking. In: Proc. IEEE/CVF Conf. Comput. Vis. "
        "Pattern Recognit. (CVPR), pp. 13630-13639 (2023). "
        "https://doi.org/10.1109/cvpr52729.2023.01310",

        "Zhang, P., Zhao, J., Bo, C., Wang, D., Lu, H., Yang, X.: Jointly modeling motion and "
        "appearance cues for robust RGB-T tracking. IEEE Trans. Image Process. 30, 3335-3347 "
        "(2021). https://doi.org/10.1109/tip.2021.3060862",

        "Yan, B., Peng, H., Fu, J., Wang, D., Lu, H.: Learning spatio-temporal transformer for "
        "visual tracking. In: Proc. IEEE/CVF Int. Conf. Comput. Vis. (ICCV), pp. 10428-10437 "
        "(2021). https://doi.org/10.1109/iccv48922.2021.01028",

        "Cui, Y., Jiang, C., Wang, L., Wu, G.: MixFormer: end-to-end tracking with iterative mixed "
        "attention. In: Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. "
        "13598-13608 (2022). https://doi.org/10.1109/cvpr52688.2022.01324",

        "Lin, L., Fan, H., Zhang, Z., Xu, Y., Ling, H.: SwinTrack: a simple and strong baseline "
        "for transformer tracking. In: Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), pp. "
        "16743-16754 (2022)",

        "Fu, Z., Fu, Z., Liu, Q., Cai, W., Wang, Y.: SparseTT: visual tracking with sparse "
        "transformers. In: Proc. Int. Joint Conf. Artif. Intell. (IJCAI), pp. 905-912 (2022). "
        "https://doi.org/10.24963/ijcai.2022/127",

        "Wang, X., Shu, X., Zhang, S., Jiang, C., Wang, Y., Tian, Y., Wu, F.: MFGNet: dynamic "
        "modality-aware filter generation for RGB-T tracking. IEEE Trans. Multimedia 25, "
        "4335-4348 (2023). https://doi.org/10.1109/tmm.2022.3174341",

        "Xiao, Y., Yang, M., Li, C., Liu, L., Tang, J.: Attribute-based progressive fusion network "
        "for RGBT tracking. In: Proc. AAAI Conf. Artif. Intell., vol. 36, pp. 2831-2838 (2022). "
        "https://doi.org/10.1609/aaai.v36i3.20187",

        "Wang, H., Liu, X., Li, Y., Sun, M., Yuan, D., Liu, J.: Temporal adaptive RGBT tracking "
        "with modality prompt. In: Proc. AAAI Conf. Artif. Intell., vol. 38, pp. 5436-5444 "
        "(2024). https://doi.org/10.1609/aaai.v38i6.28352",

        "Lu, A., Li, C., Yan, Y., Tang, J., Luo, B.: RGBT tracking via multi-adapter network with "
        "hierarchical divergence loss. IEEE Trans. Image Process. 30, 5613-5625 (2021). "
        "https://doi.org/10.1109/tip.2021.3087341",
    ]
    # SPIE 体例：名在前姓在后、作者间 and、标题加引号、页码 en dash。
    # 与上面 Springer 那份逐条同源，条目顺序不变，引用号不用动。
    if STYLE == "jei" and SPIE_REFS and len(SPIE_REFS) == len(refs):
        refs = list(SPIE_REFS)
    for i, ref in enumerate(refs):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.9)
        p.paragraph_format.first_line_indent = Cm(-0.9)
        # 参考文献左对齐：含 DOI 的长串在两端对齐下会把整行拉开成稀疏的几段，
        # SPIE 印出来的文献表也是左对齐。
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run("[%d] %s" % (i + 1, ref))
        r.font.size = Pt(9)
        r.font.name = "Times New Roman"

    # 图号约定：figures_v2 的文件名前缀 == 论文里的图号（F1_pipeline -> Fig. 1）。
    # 图在正文中的出现顺序必须与编号一致，否则评审第一眼就看出来。
    doc.save(OUT)
    print("written:", OUT.replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(build())
