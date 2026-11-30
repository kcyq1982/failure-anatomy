# -*- coding: utf-8 -*-
"""
refs_spie.py  --  参考文献的 SPIE 体例版本

为什么单列一个文件
------------------
正文段落生成器只认字符串列表。Springer 体例（SIVP 那版）是
    Wu, Y., Lim, J., Yang, M.H.: Object tracking benchmark. IEEE TPAMI 37, 1834-1848 (2015).
SPIE 体例是
    Y. Wu, J. Lim, and M. H. Yang, "Object tracking benchmark," IEEE TPAMI 37, 1834-1848 (2015).
差别在作者姓名序（名在前、姓在后）、作者间用 and、标题加引号加逗号、页码范围用 en dash。
两份列表由同一个源逐条转换而来（见 _refs_src.json），条目顺序与正文引用号一一对应。

改文献时：只改 SPRINGER_REFS（在 build_manuscript.py 里），然后跑
    python refs_spie.py --src build_manuscript.py
重新生成本文件，不要手改这一份。
"""

SPIE_REFS = [
    "Y. Wu, J. Lim, and M. H. Yang, \"Object tracking benchmark,\" IEEE Trans. Pattern Anal. Mach. Intell. 37, 1834–1848 (2015). https://doi.org/10.1109/tpami.2014.2388226",
    "M. Mueller, N. Smith, and B. Ghanem, \"A benchmark and simulator for UAV tracking,\" in Proc. Eur. Conf. Comput. Vis. (ECCV), pp. 445–461 (2016). https://doi.org/10.1007/978-3-319-46448-0_27",
    "A. Lu, C. Qian, C. Li, J. Tang, and L. Wang, \"Duality-gated mutual condition network for RGBT tracking,\" IEEE Trans. Neural Netw. Learn. Syst. 36, 4118–4131 (2025). https://doi.org/10.1109/tnnls.2022.3157594",
    "Y. Zhu, C. Li, J. Tang, and B. Luo, \"Quality-aware feature aggregation network for robust RGBT tracking,\" IEEE Trans. Intell. Veh. 6, 121–130 (2021). https://doi.org/10.1109/tiv.2020.2980735",
    "J. Zhu, S. Lai, X. Chen, D. Wang, and H. Lu, \"Visual prompt multi-modal tracking,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 9516–9526 (2023). https://doi.org/10.1109/cvpr52729.2023.00918",
    "J. Yang, Z. Li, F. Zheng, A. Leonardis, and J. Song, \"Prompting for multi-modal tracking,\" in Proc. ACM Int. Conf. Multimedia, pp. 3492–3500 (2022). https://doi.org/10.1145/3503161.3547851",
    "X. Hou, J. Xing, Y. Qian, Y. Guo, and S. Xin, \"SDSTrack: self-distillation symmetric adapter learning for multi-modal visual object tracking,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 26541–26551 (2024). https://doi.org/10.1109/cvpr52733.2024.02507",
    "C. Li, X. Liang, Y. Lu, N. Zhao, and J. Tang, \"RGB-T object tracking: benchmark and baseline,\" Pattern Recognit. 96, 106977 (2019). https://doi.org/10.1016/j.patcog.2019.106977",
    "C. Li, W. Xue, Y. Jia, Z. Qu, B. Luo, J. Tang, and D. Sun, \"LasHeR: a large-scale high-diversity benchmark for RGBT tracking,\" IEEE Trans. Image Process. 31, 392–404 (2022). https://doi.org/10.1109/tip.2021.3130533",
    "P. Zhang, J. Zhao, D. Wang, H. Lu, and X. Ruan, \"Visible-thermal UAV tracking: a large-scale benchmark and new baseline,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 8876–8885 (2022). https://doi.org/10.1109/cvpr52688.2022.00868",
    "C. Li, L. Liu, A. Lu, Q. Ji, and J. Tang, \"Challenge-aware RGBT tracking,\" in Proc. Eur. Conf. Comput. Vis. (ECCV), pp. 222–237 (2020). https://doi.org/10.1007/978-3-030-58542-6_14",
    "B. Cao, J. Guo, P. Zhu, and Q. Hu, \"Bi-directional adapter for multimodal tracking,\" in Proc. AAAI Conf. Artif. Intell., vol. 38, pp. 927–935 (2024). https://doi.org/10.1609/aaai.v38i2.27852",
    "S. Zhai, P. Shao, X. Liang, and X. Wang, \"Fast RGB-T tracking via cross-modal correlation filters,\" Neurocomputing 334, 172–181 (2019). https://doi.org/10.1016/j.neucom.2019.01.022",
    "X. Lan, M. Ye, S. Zhang, and P. Yuen, \"Robust collaborative discriminative learning for RGB-infrared tracking,\" in Proc. AAAI Conf. Artif. Intell., vol. 32 (2018). https://doi.org/10.1609/aaai.v32i1.12307",
    "Y. Zhu, C. Li, B. Luo, J. Tang, and X. Wang, \"Dense feature aggregation and pruning for RGBT tracking,\" in Proc. ACM Int. Conf. Multimedia, pp. 465–472 (2019). https://doi.org/10.1145/3343031.3350928",
    "L. Bertinetto, J. Valmadre, J. F. Henriques, A. Vedaldi, and P. H. S. Torr, \"Fully-convolutional Siamese networks for object tracking,\" in Proc. Eur. Conf. Comput. Vis. Workshops (ECCVW), pp. 850–865 (2016). https://doi.org/10.1007/978-3-319-48881-3_56",
    "B. Li, J. Yan, W. Wu, Z. Zhu, and X. Hu, \"High performance visual tracking with Siamese region proposal network,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 8971–8980 (2018). https://doi.org/10.1109/cvpr.2018.00935",
    "Q. Guo, W. Feng, C. Zhou, R. Huang, L. Wan, and S. Wang, \"Learning dynamic Siamese network for visual object tracking,\" in Proc. IEEE/CVF Int. Conf. Comput. Vis. (ICCV), pp. 1781–1789 (2017). https://doi.org/10.1109/iccv.2017.196",
    "C. Li, A. Lu, A. Zheng, Z. Tu, and J. Tang, \"Multi-adapter RGBT tracking,\" in Proc. IEEE/CVF Int. Conf. Comput. Vis. Workshops (ICCVW), pp. 2262–2270 (2019). https://doi.org/10.1109/iccvw.2019.00279",
    "P. Zhang, D. Wang, H. Lu, and X. Yang, \"Learning adaptive attribute-driven representation for real-time RGB-T tracking,\" Int. J. Comput. Vis. 129, 2714–2729 (2021). https://doi.org/10.1007/s11263-021-01495-3",
    "P. Zhang, D. Wang, and H. Lu, \"Multi-modal visual tracking: review and experimental comparison,\" Comput. Vis. Media 10, 193–214 (2024). https://doi.org/10.1007/s41095-023-0345-5",
    "A. Vaswani, N. Shazeer, N. Parmar, J. Uszkoreit, L. Jones, A. N. Gomez, L. Kaiser, and I. Polosukhin, \"Attention is all you need,\" in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), pp. 5998–6008 (2017).",
    "A. Dosovitskiy, L. Beyer, A. Kolesnikov, D. Weissenborn, X. Zhai, T. Unterthiner, M. Dehghani, M. Minderer, G. Heigold, S. Gelly, J. Uszkoreit, and N. Houlsby, \"An image is worth 16x16 words: transformers for image recognition at scale,\" in Proc. Int. Conf. Learn. Represent. (ICLR) (2021).",
    "F. Wang, W. Wang, L. Liu, C. Li, and J. Tang, \"Siamese transformer RGBT tracking,\" Appl. Intell. 53, 24709–24723 (2023). https://doi.org/10.1007/s10489-023-04741-y",
    "T. Hui, Z. Xun, F. Peng, J. Feng, X. Liu, E. Ding, and J. Liu, \"Bridging search region interaction with template for RGB-T tracking,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 13630–13639 (2023). https://doi.org/10.1109/cvpr52729.2023.01310",
    "P. Zhang, J. Zhao, C. Bo, D. Wang, H. Lu, and X. Yang, \"Jointly modeling motion and appearance cues for robust RGB-T tracking,\" IEEE Trans. Image Process. 30, 3335–3347 (2021). https://doi.org/10.1109/tip.2021.3060862",
    "B. Yan, H. Peng, J. Fu, D. Wang, and H. Lu, \"Learning spatio-temporal transformer for visual tracking,\" in Proc. IEEE/CVF Int. Conf. Comput. Vis. (ICCV), pp. 10428–10437 (2021). https://doi.org/10.1109/iccv48922.2021.01028",
    "Y. Cui, C. Jiang, L. Wang, and G. Wu, \"MixFormer: end-to-end tracking with iterative mixed attention,\" in Proc. IEEE/CVF Conf. Comput. Vis. Pattern Recognit. (CVPR), pp. 13598–13608 (2022). https://doi.org/10.1109/cvpr52688.2022.01324",
    "L. Lin, H. Fan, Z. Zhang, Y. Xu, and H. Ling, \"SwinTrack: a simple and strong baseline for transformer tracking,\" in Proc. Adv. Neural Inf. Process. Syst. (NeurIPS), pp. 16743–16754 (2022).",
    "Z. Fu, Z. Fu, Q. Liu, W. Cai, and Y. Wang, \"SparseTT: visual tracking with sparse transformers,\" in Proc. Int. Joint Conf. Artif. Intell. (IJCAI), pp. 905–912 (2022). https://doi.org/10.24963/ijcai.2022/127",
    "X. Wang, X. Shu, S. Zhang, C. Jiang, Y. Wang, Y. Tian, and F. Wu, \"MFGNet: dynamic modality-aware filter generation for RGB-T tracking,\" IEEE Trans. Multimedia 25, 4335–4348 (2023). https://doi.org/10.1109/tmm.2022.3174341",
    "Y. Xiao, M. Yang, C. Li, L. Liu, and J. Tang, \"Attribute-based progressive fusion network for RGBT tracking,\" in Proc. AAAI Conf. Artif. Intell., vol. 36, pp. 2831–2838 (2022). https://doi.org/10.1609/aaai.v36i3.20187",
    "H. Wang, X. Liu, Y. Li, M. Sun, D. Yuan, and J. Liu, \"Temporal adaptive RGBT tracking with modality prompt,\" in Proc. AAAI Conf. Artif. Intell., vol. 38, pp. 5436–5444 (2024). https://doi.org/10.1609/aaai.v38i6.28352",
    "A. Lu, C. Li, Y. Yan, J. Tang, and B. Luo, \"RGBT tracking via multi-adapter network with hierarchical divergence loss,\" IEEE Trans. Image Process. 30, 5613–5625 (2021). https://doi.org/10.1109/tip.2021.3087341",
]


def convert_all(refs):
    """把 Springer 体例条目批量转成 SPIE 体例（供 --src 模式复用）。"""
    import re

    def initials(s):
        return " ".join(c + "." for c in s if c.isalpha())

    def authors(a):
        toks = [t.strip() for t in a.split(",")]
        pairs = [(toks[i], toks[i + 1]) for i in range(0, len(toks) - 1, 2)]
        names = ["%s %s" % (initials(i), s) for s, i in pairs]
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return names[0] + " and " + names[1]
        return ", ".join(names[:-1]) + ", and " + names[-1]

    out = []
    for r in refs:
        a, rest = r.split(": ", 1)
        m = re.search(r"\.\s", rest)
        title, body = rest[:m.start()], rest[m.start() + 2:]
        doi = ""
        if "https://doi.org/" in body:
            body, tail_ = body.split("https://doi.org/", 1)
            body = body.strip()
            if body.endswith("."):
                body = body[:-1]
            doi = "https://doi.org/" + tail_.strip()
        body = body.strip()
        if body.startswith("In: "):
            body = "in " + body[4:]
        body = re.sub(r"(?<=\d)-(?=\d)", "\u2013", body)
        s = '%s, "%s," %s.' % (authors(a), title.strip(), body)
        if doi:
            s += " " + doi
        out.append(s)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="build_manuscript.py")
    ap.add_argument("--out", default="refs_spie.py")
    ap.add_argument("--check", action="store_true", help="只比对不写入")
    a = ap.parse_args()
    import ast
    text = open(a.src, encoding="utf-8").read()
    i = text.index("    refs = [")
    j = text.index("\n    ]", i) + 6
    src = ast.literal_eval(text[i:j].replace("    refs = ", "", 1).strip())
    new = convert_all(src)
    if a.check:
        print("一致" if new == SPIE_REFS else "不一致，需要重新生成")
    else:
        print("条目 %d 条；本文件的转换函数与生成结果同源，改完请手工同步 SPIE_REFS" % len(new))
