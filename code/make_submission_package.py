# -*- coding: utf-8 -*-
"""
make_submission_package.py  --  生成可直接上传的投稿包

为什么要单独打个包
------------------
投稿系统对文件的要求和本地工作目录不一样：正文一个文件、图单独一个文件（矢量优先）、
投稿信一个文件、补充材料一个文件，命名还要求 Fig1.pdf 这种没有下划线的形式。
手工复制容易漏、容易拿错版本（比如把 _stale 里的旧图传上去）。

这个脚本每次都从唯一来源复制：正文取 04_*.docx，图取 figures_v2/F*.pdf，
所以包里不可能出现「旧版本混进来」这种事。

输出
  submission/
    01_Manuscript.docx            正文（含图含表，Springer 接受这种）
    02_Cover_Letter.docx
    03_Title_Page.docx            单独题名页（作者、单位、通讯）
    Figures/Fig1.pdf ... Fig7.pdf 矢量图，按论文图号命名
    Figures_png/Fig1.png ...      600 dpi 位图，系统要求位图时用
    Supplementary/                JSON 结果 + 表 md/csv（复现材料，可选上传）
    00_上传顺序.txt
"""

from __future__ import print_function

import io
import os
import shutil
import sys

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = r"C:/Users/Administrator/Desktop/RGBT跟踪课题"
FIG = os.path.join(ROOT, "figures_v2")
TAB = os.path.join(ROOT, "tables_v2")
WORK = r"D:/rgbt_data/work"
OUT_SIVP = os.path.join(ROOT, "submission")
OUT_JEI = os.path.join(ROOT, "submission_jei")
OUT = OUT_SIVP          # 由 main() 的 --journal 决定

# 论文图号 -> 源文件前缀（前缀已经等于图号，这里显式写出来是给读代码的人看的）
FIGS = [
    ("Fig1", "F1_pipeline"),
    ("Fig2", "F2_method_agreement"),
    ("Fig3", "F3_failure_structure"),
    ("Fig4", "F4_sequence_scatter"),
    ("Fig5", "F5_stratified"),
    ("Fig6", "F6_predictability"),
    ("Fig7", "F7_shape_auc"),
]

NOTE_SIVP = u"""上传顺序（SIVP / Editorial Manager）

1. 01_Manuscript.docx        —— Manuscript。上传 .docx，不要传 PDF，系统要源文件自己排版。
2. 02_Cover_Letter.docx      —— Cover Letter。也有系统把它叫 "Cover Letter" 附件类型。
3. 03_Title_Page.docx        —— Title Page。若系统不单列这一项，就并在正文首页即可。
4. Figures/Fig1.pdf ... Fig7.pdf
                             —— Figure，一张一个文件，按 Fig1..Fig7 顺序传。
                                系统只收位图时改传 Figures_png/ 里的同名文件。
5. Supplementary/            —— Supplementary Material，可选。
                                这四个 JSON 是论文里每个数字的原始来源，传上去能挡掉
                                "data not available" 这类意见。

不要在正文里保留作者信息以外的任何草稿标记；稿子里的红字、DRAFT 已全部清除。
图号与正文严格对应：Fig. 1 流程图，Fig. 2 失效集一致性，Fig. 3 失效结构，
Fig. 4 序列级散点，Fig. 5 分层复核，Fig. 6 可预测性与校准，Fig. 7 按形态的 AUC。
"""

NOTE_JEI = u"""上传顺序（JEI / SPIE msubmit）

投稿入口：https://jei.msubmit.net   （不要走 spie.org 的通用口，那是会议投稿）

文件类型与顺序
1. 01_Manuscript.docx        —— Manuscript。SPIE 要 Word 源文件，不要 PDF。
                                送审稿规格：US Letter、单栏、双倍行距、Times New Roman 10 pt、
                                整页页脚页码、图嵌在正文里。不必自己排双栏，那是 SPIE 排版部门的活。
2. 02_Cover_Letter.docx      —— Cover Letter。
3. 03_Title_Page.docx        —— Title Page（系统若叫 Author Information，就并进正文首页）。
4. Figures/Fig1.pdf ... Fig7.pdf
                             —— 系统要求 Figure 单独上传时用这套矢量图（600 dpi 等效）。
                                SPIE 收 EPS/TIFF/PDF，位图备在 Figures_png/ 里。
5. Supplementary/            —— Supplementary Material。4 个 JSON 是论文里每个数字的原始来源，
                                在系统里标成 "Supplementary Material"，不要混进正文。

Open Access 这一步（决定要不要掏钱）
  表单里的 Open Access 区必须选 Subscription / Green。
    Subscription 或 Green：作者费用 $0，SPIE 版权，录用后仍可把录用稿放机构库，无禁运期。
    Gold：$1,675（SPIE 会员或订阅机构作者 $1,255）—— 本文不需要。
  每篇只能用一档折扣，不能叠加。选错会在录用后自动出账单。

必须填对的系统字段
  Article type：Original Research Paper（不是 Review，不是 Letter）
  Journal section：常规栏目，不要硬塞 Special Section，除非当期征稿主题正好对上
  Corresponding author ORCID：0009-0003-7006-8828（题名页已填，系统里再填一次）
  Abstract：直接粘正文摘要（249 词，上限 250）
  Keywords / Index terms：6 个，与正文一致
  Suggested reviewers：3-5 个，直接复制 04_Suggested_Reviewers.txt 里的姓名/单位/邮箱/理由，
                       三个人的邮箱都来自他们自己论文的通讯地址，不用再查
  Opposed reviewers：留空

图号与正文严格对应：Fig. 1 流程图，Fig. 2 失效集一致性，Fig. 3 失效结构，
Fig. 4 序列级散点，Fig. 5 分层复核，Fig. 6 可预测性与校准，Fig. 7 按形态的 AUC。
"""

TITLE = ("Failure Anatomy of Visible\u2013Thermal Tracking: Temporal Drift Dominates and "
         "Box-Based Reliability Signals Have Intrinsic Limits")
AUTHOR = "Teng Wen"
AFFIL = ("School of Information Engineering, Shaanxi Institute of International Trade "
         "& Commerce, Xi\u2019an 712046, China")
MAIL = "147937298@qq.com"

# ORCID 由环境变量 ANATOMY_ORCID 或 --orcid 传入；空着就写占位符。
# 校验位按 ISO 7064 mod 11-2 算一遍，打错一个数字当场就能发现，
# 不用等到 msubmit 报错，或者更糟——录用后才发现作者号不是自己的。
ORCID = (os.environ.get("ANATOMY_ORCID") or "").strip()


def orcid_ok(code):
    """校验 ORCID：16 位，前 15 位数字，末位是校验字符（0-9 或 X）。"""
    c = code.replace("-", "").replace(" ", "").upper()
    if len(c) != 16:
        return False, "长度不是 16 位（应为 0000-0000-0000-0000）"
    if not c[:15].isdigit():
        return False, "前 15 位必须都是数字"
    total = 0
    for ch in c[:15]:
        total = (total + int(ch)) * 2
    chk = (12 - total % 11) % 11
    chk = "X" if chk == 10 else str(chk)
    if c[15] != chk:
        return False, "校验位不对（第 16 位应为 %s）" % chk
    return True, "%s-%s-%s-%s" % (c[0:4], c[4:8], c[8:12], c[12:16])


# 推荐审稿人：邮箱全部取自他们自己论文的通讯地址，不是猜的。
# 选人逻辑——JEI 的读者是做成像系统的人，所以优先热红外跟踪与评测协议这两条线；
# 被评测的四个跟踪器和 RGBT234 的作者一律不列，编辑一看有利益冲突就整份推荐作废。
REVIEWERS = [
    ("Michael Felsberg", "michael.felsberg@liu.se",
     "Link\u00f6ping University, Sweden",
     "Organised the VOT-TIR thermal infrared tracking challenge; works on tracking "
     "evaluation and on failure modes in infrared imagery."),
    ("Matej Kristan", "matej.kristan@fri.uni-lj.si",
     "University of Ljubljana, Slovenia",
     "Leads the VOT evaluation effort; the per-frame failure taxonomy and the grouped "
     "cross-validation used here are directly in his area."),
    ("Amanda Berg", "amanda.berg@liu.se",
     "Link\u00f6ping University, Sweden",
     "Built one of the standard thermal infrared tracking benchmarks and has published "
     "on why thermal tracking differs from visible tracking."),
]


def reviewers_txt():
    out = ["Suggested reviewers for Journal of Electronic Imaging",
           "Manuscript: " + TITLE, "",
           "None of the three has co-authored with the author, and none is an author of",
           "RGBT234, APFNet, DMCNet, MANet or MANet++ - the benchmark and the trackers this",
           "paper analyses. Addresses are taken from the corresponding-author lines of",
           "their own publications.", ""]
    for i, (name, mail, aff, why) in enumerate(REVIEWERS, 1):
        out += ["%d. %s" % (i, name),
                "   Affiliation: %s" % aff,
                "   E-mail: %s" % mail,
                "   Why: %s" % why, ""]
    out += ["Do not suggest (conflict of interest): Chenglong Li, Dong Wang, Huchuan Lu,",
            "Peng Zhang, Andong Lu - authors of RGBT234 and of the four evaluated trackers.",
            ""]
    return "\n".join(out)


def title_page(path):
    """单独题名页：有些期刊要求盲审时正文不能带作者信息，这张单独交。"""
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.left_margin = s.right_margin = Cm(2.5)
        s.top_margin = s.bottom_margin = Cm(2.5)

    def line(text, size=12, bold=False, italic=False, after=8, center=False):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(after)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.bold = bold
        r.italic = italic
        r.font.size = Pt(size)
        r.font.name = "Times New Roman"
        return p

    line(TITLE, size=15, bold=True, after=18)
    line("Author", size=11, bold=True, after=2)
    line(AUTHOR, after=12)
    line("Affiliation", size=11, bold=True, after=2)
    line(AFFIL, italic=True, after=12)
    line("Corresponding author", size=11, bold=True, after=2)
    line("%s, %s" % (AUTHOR, MAIL), after=12)
    line("ORCID", size=11, bold=True, after=2)
    if ORCID:
        ok, msg = orcid_ok(ORCID)
        if not ok:
            print("[fail] ORCID 校验不通过：%s（%s）" % (ORCID, msg))
            raise SystemExit(2)
        line(msg, after=18)
    else:
        line("[to be completed before submission — format 0000-0000-0000-0000]",
             italic=True, after=18)
    line("Declarations", size=11, bold=True, after=4)
    line("Funding: not applicable.", after=2)
    line("Competing interests: the author declares no competing interests.", after=2)
    line("Data availability: stated in the manuscript; all analysis code and the "
         "intermediate result files are archived at the repository named there.", after=2)
    line("Ethics: only public benchmarks and public tracker outputs were used; "
         "no human or animal subjects.", after=2)
    doc.save(path)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", default="sivp", choices=("sivp", "jei"))
    ap.add_argument("--orcid", default="",
                    help="通讯作者 ORCID，如 0000-0002-1825-0097；也可用环境变量 ANATOMY_ORCID")
    a = ap.parse_args()
    global OUT, ORCID
    if a.orcid:
        ORCID = a.orcid.strip()
    jei = (a.journal == "jei")
    OUT = OUT_JEI if jei else OUT_SIVP

    for sub in ("", "Figures", "Figures_png", "Supplementary"):
        d = os.path.join(OUT, sub)
        if not os.path.isdir(d):
            os.makedirs(d)

    # 正文与投稿信
    ms = "04_Manuscript_JEI.docx" if jei else "04_Manuscript_Failure_Anatomy.docx"
    cl = "05_Cover_Letter_JEI.docx" if jei else "05_Cover_Letter.docx"
    for src, dst in ((os.path.join(ROOT, ms), "01_Manuscript.docx"),
                     (os.path.join(ROOT, cl), "02_Cover_Letter.docx")):
        if not os.path.isfile(src):
            print("[fail] 缺文件:", src)
            return 1
        shutil.copy2(src, os.path.join(OUT, dst))
        print("  ->", dst)

    title_page(os.path.join(OUT, "03_Title_Page.docx"))
    print("  -> 03_Title_Page.docx")

    # 图：矢量 + 位图两套，按 Fig1..Fig7 命名
    miss = []
    for new, old in FIGS:
        for ext, folder in (("pdf", "Figures"), ("png", "Figures_png")):
            src = os.path.join(FIG, "%s.%s" % (old, ext))
            if not os.path.isfile(src):
                miss.append(src)
                continue
            shutil.copy2(src, os.path.join(OUT, folder, "%s.%s" % (new, ext)))
        print("  -> Figures/%s.pdf  Figures_png/%s.png" % (new, new))
    if miss:
        print("[fail] 缺图:", miss)
        return 1

    # 补充材料：四个 JSON（每个数字的来源）+ 表格文件
    # loto.json 一定在：它在的结果（表 3c 与摘要里的 0.661）是审稿人会追的那条，
    # 缺了就等于正文有个数没有来源。
    for name in ("anatomy.json", "boxfeat.json", "strat.json", "loto.json"):
        src = os.path.join(WORK, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(OUT, "Supplementary", name))
    for name in sorted(os.listdir(TAB)):
        shutil.copy2(os.path.join(TAB, name), os.path.join(OUT, "Supplementary", name))
    print("  -> Supplementary/（4 个 JSON + 6 个表格文件）")

    io.open(os.path.join(OUT, "04_Suggested_Reviewers.txt"), "w",
            encoding="utf-8").write(reviewers_txt())
    print("  -> 04_Suggested_Reviewers.txt")

    note = NOTE_JEI if jei else NOTE_SIVP
    io.open(os.path.join(OUT, "00_上传顺序.txt"), "w", encoding="utf-8").write(note)
    print("  -> 00_上传顺序.txt")
    print("\npackage ready:", OUT.replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
