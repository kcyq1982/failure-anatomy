# -*- coding: utf-8 -*-
"""生成投稿信（一页）。

两个口径：
  --journal sivp  -> 05_Cover_Letter.docx      投 Signal, Image and Video Processing
  --journal jei   -> 05_Cover_Letter_JEI.docx  投 Journal of Electronic Imaging（SPIE）

两封信的正文骨架相同，差别在抬头、刊名、以及投 JEI 时多出来的一段：
说明文章的落点是成像系统的评测与性能分析（JEI 的收稿范围），
并声明走订阅（Green）通道、不申请开放获取、因此不产生 APC。
"""

import argparse
import io
import json
import os

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = r"C:/Users/Administrator/Desktop/RGBT跟踪课题"

# FAN 的数字从结果文件读，不在正文里手抄。缺文件时退回最后一次实测值。
_FAN_JSON = os.environ.get("ANATOMY_FAN", "D:/rgbt_data/work/fan_full.json")
_FAN = None
if os.path.isfile(_FAN_JSON):
    with io.open(_FAN_JSON, encoding="utf-8") as _fp:
        _FAN = json.load(_fp)
FAN_NOW = "%.3f" % _FAN["auc_now"] if _FAN else "0.711"
FAN_NEXT = "%.3f" % _FAN["auc_next"] if _FAN else "0.710"

HEAD_SIVP = ("To the Editor-in-Chief, Signal, Image and Video Processing", False)
HEAD_JEI = ("To the Editor-in-Chief, Journal of Electronic Imaging", False)

PARAS = [
    HEAD_SIVP,
    ("", False),
    ("Dear Editor,", False),
    ("", False),
    ("Please consider the enclosed manuscript, \u201cFailure Anatomy and Anticipation of "
     "Visible\u2013Thermal Tracking: Temporal Context Recovers Part of a Structurally Limited "
     "Signal\u201d, for publication in "
     "Signal, Image and Video Processing as an original research article.", False),
    ("", False),
    ("The paper combines a frame-level diagnosis with a new prediction method, and I would rather "
     "state that plainly here than have a referee infer it. Reported progress in visible\u2013thermal "
     "tracking is summarised by one "
     "precision and one success number per benchmark, and those numbers do not say where the "
     "remaining failures are. Using the official RGBT234 annotations and the per-frame outputs "
     "that four published trackers (APFNet, DMCNet, MANet, MANet++) have released, the paper "
     "dissects all 116,650 frames and reports four findings:", False),
    ("", False),
    ("(i) Failure is not stationary: it rises from 11.3% over the first fifth of a sequence to "
     "58.5% over the last, and the growth survives control for target size and motion, so it is "
     "accumulated drift rather than a proxy for harder targets appearing late.", False),
    ("(ii) It concentrates on small and fast targets, yet sequence-level averages of those "
     "quantities predict sequence difficulty hardly at all (Spearman rho = -0.13 and 0.14). A "
     "static prior cannot drive a gate; the decision has to be taken per frame.", False),
    ("(iii) It splits into three geometric shapes - lost, drift, scale mismatch - whose "
     "composition is stable across trackers, so it is a property of the benchmark rather than of "
     "one architecture.", False),
    ("(iv) An eight-number summary of the tracker\u2019s own output boxes, with no access to "
     "image content, predicts failure at AUC 0.669 under grouped five-fold cross-validation, and "
     "0.669 one frame ahead. Its ceiling is structural: 0.692 on abrupt losses but 0.625 and "
     "0.631 on the gradual shapes, which together are about two fifths of all failures. A "
     "geometric signal cannot see a box that slides off the target slowly, because within that "
     "signal it looks like correct tracking.", False),
    ("", False),
    ("(v) To recover what a per-frame summary discards, the paper introduces a failure "
     "anticipation network (FAN): a 4,085-parameter temporal model with causal and dilated "
     "convolutions over a 16-frame window of the same box statistics, trained jointly to predict "
     "failure now, failure one frame ahead, and the failure shape. On the same folds it lifts AUC "
     "from 0.669 to " + FAN_NOW + " and reaches " + FAN_NEXT + " one frame ahead, without any new annotation or image "
     "input. Its shape head still confuses drift with scale mismatch, which is the evidence that "
     "the remaining blind spot is structural rather than a matter of capacity. The method is the "
     "novel component of the paper and is released with the diagnostic code.", False),
    ("", False),
    ("I think the result suits the journal because it has a direct practical reading: it tells a "
     "reader who is building a reliability-gated tracker which failures a cheap gate can catch "
     "and which ones need appearance evidence, and it does so with a method that runs in minutes "
     "on a laptop CPU. It is also fully reproducible. The annotation export, the format "
     "normalisation, the failure decomposition, the feature extraction, the grouped "
     "cross-validation and the figure generation are released, so every number and figure is "
     "regenerated from public data by those scripts, and the paper opens with a reproduction "
     "check that pins our evaluation convention to within 1.77 points of the published values "
     "before any new claim is made.", False),
    ("", False),
    ("The manuscript is original, has not been published elsewhere, and is not under "
     "consideration by another journal. The author declares no competing interests. Only public "
     "benchmarks and public tracker outputs were used.", False),
    ("", False),
    ("Thank you for your time and for considering the submission.", False),
    ("", False),
    ("Sincerely,", False),
    ("", False),
    ("Teng Wen", True),
    ("School of Information Engineering, Shaanxi Institute of International Trade & Commerce, "
     "Xi\u2019an 712046, China \u00b7 147937298@qq.com", False),
]


JEI_SCOPE = (
    "The paper suits the journal because it combines a system-level measurement with a method "
    "that acts on it. The readership builds and integrates imaging systems, and the question "
    "here is a system question: inside a thermal-visible tracking pipeline, which failures can be "
    "detected from the tracker\u2019s own output at no extra sensing cost, which cannot, and how "
    "much of the gap can be closed by reading the order of those signals. The answer is "
    "quantitative, obtained on the standard public benchmark under the field\u2019s evaluation "
    "convention: FAN raises same-frame AUC from 0.669 to " + FAN_NOW + " using only box geometry, while the "
    "drift/scale confusion survives it and still needs appearance evidence. The whole "
    "measurement and training chain is released as scripts, so a reader can re-run it and a "
    "designer can budget against it."
)

JEI_OA = (
    "The manuscript is submitted under the subscription route of the journal\u2019s hybrid "
    "open-access model. I do not request gold open access, and no article processing charge "
    "applies to this submission."
)


def paras_for(journal):
    """按目标刊改抬头、刊名，并把"为什么适合这个刊"那一段换成该刊的落点。"""
    out = []
    for text, bold in PARAS:
        if text.startswith("To the Editor-in-Chief"):
            text = HEAD_JEI[0] if journal == "jei" else HEAD_SIVP[0]
        if "as an original research article" in text:
            name = ("Journal of Electronic Imaging" if journal == "jei"
                    else "Signal, Image and Video Processing")
            text = text.replace("Signal, Image and Video Processing", name)
        if text.startswith("I think the result suits the journal"):
            text = JEI_SCOPE if journal == "jei" else text
            out.append((text, bold))
            if journal == "jei":
                out.append(("", False))
                out.append((JEI_OA, False))
            continue
        out.append((text, bold))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", default="sivp", choices=("sivp", "jei"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    out_path = a.out or os.path.join(
        ROOT, "05_Cover_Letter.docx" if a.journal == "sivp" else "05_Cover_Letter_JEI.docx")

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10.5)
    for s_ in doc.sections:
        # 两刊都用 A4：信是给编辑看的，不参与排版，A4 在任何系统里都不会变形
        s_.page_width = Cm(21.0)
        s_.page_height = Cm(29.7)
        s_.left_margin = Cm(2.5)
        s_.right_margin = Cm(2.5)
        s_.top_margin = Cm(2.5)
        s_.bottom_margin = Cm(2.5)

    for text, bold in paras_for(a.journal):
        # 空行不生成空段落：空段落也占一整行，十来个就能把信顶到第二页
        if not text:
            continue
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(7)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(text)
        r.bold = bold
        r.font.name = "Times New Roman"
        r.font.size = Pt(10.5)

    doc.save(out_path)
    print("written:", out_path.replace("\\", "/"))


if __name__ == "__main__":
    main()
