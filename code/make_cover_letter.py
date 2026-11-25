# -*- coding: utf-8 -*-
"""生成投稿信 05_Cover_Letter.docx（一页，SIVP 口径）。"""

import os

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

OUT = r"C:/Users/Administrator/Desktop/RGBT跟踪课题/05_Cover_Letter.docx"

PARAS = [
    ("To the Editor-in-Chief, Signal, Image and Video Processing", False),
    ("", False),
    ("Dear Editor,", False),
    ("", False),
    ("Please consider the enclosed manuscript, \u201cFailure Anatomy of RGB-T Tracking: "
     "Temporal Drift Dominates, and Box Dynamics Only See Part of It\u201d, for publication in "
     "Signal, Image and Video Processing as an original research article.", False),
    ("", False),
    ("The paper is a measurement study, not a new tracker, and I would rather say that here than "
     "have a referee discover it. Reported progress in RGB-T tracking is summarised by one "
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


def main():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10.5)
    for s in doc.sections:
        s.page_width = Cm(21.0)
        s.page_height = Cm(29.7)
        s.left_margin = Cm(2.5)
        s.right_margin = Cm(2.5)
        s.top_margin = Cm(2.5)
        s.bottom_margin = Cm(2.5)

    for text, bold in PARAS:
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

    doc.save(OUT)
    print("written:", OUT.replace("\\", "/"))


if __name__ == "__main__":
    main()
