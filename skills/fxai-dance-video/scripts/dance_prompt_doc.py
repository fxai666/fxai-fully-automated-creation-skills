#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""H3提示词转换出口门禁：校验 六段式提示词.md 标准版式与六段式。"""
import argparse
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(SKILLS, "fxai-standard", "scripts"))
sys.path.insert(0, os.path.join(SKILLS, "fxai-h3-video-prompt"))
import check_project_clean as C  # noqa: E402
import h3_format_gate as G  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    a = ap.parse_args()
    root = os.path.abspath(a.project)
    bad = C.check_prompt_doc(root)
    if bad:
        print("FAIL " + bad, file=sys.stderr)
        return 1
    doc = C.prompt_doc_path(root)
    with io.open(doc, encoding="utf-8") as f:
        body = f.read()
    name = os.path.basename(doc)
    for seg in G.SEG_ORDER:
        if seg not in body:
            print("FAIL %s 缺 %s 段" % (name, seg), file=sys.stderr)
            return 1
    if "触发词" in body and re.search(r"(?m)^触发词[:：]", body):
        print("FAIL %s 含触发词行" % name, file=sys.stderr)
        return 1
    if re.search(r"(?m)^##\s+镜头\d+\s*·", body) or re.search(r"（[\d.]+[–-][\d.]+\s*秒）", body):
        print("FAIL %s 含自造镜名标题或起止秒区间，须用 export_shot_prompts.py::export_md 标准版式" % name,
              file=sys.stderr)
        return 1
    sections = re.split(r"(?m)^##\s+(?:镜头|分镜|场景)", body)[1:]
    if not sections:
        print("FAIL %s 缺镜头节" % name, file=sys.stderr)
        return 1
    for i, sec in enumerate(sections, 1):
        if "**参考图**" not in sec:
            print("FAIL 场景%d 节下缺参考图备注" % i, file=sys.stderr)
            return 1
    for i, sec in enumerate(sections, 1):
        shots = set(re.findall(r"\[Shot\s*(\d+)\]", sec))
        if not 3 <= len(shots) <= 4:
            print("FAIL 镜头%d 有 %d 个 [Shot N]，同一分镜需编 3–4 个镜头" % (i, len(shots)),
                  file=sys.stderr)
            return 1
    sys.path.insert(0, os.path.join(SKILLS, "fxai-story-mv", "scripts"))
    import engine_duration as ED
    spans = re.findall(r"(?m)^##\s+(?:场景|镜头)[一二三四五六七八九十百\d]+（([\d.]+)s）", body)
    if not spans:
        print("FAIL %s 缺分镜单段时长标注（标准版式 ## 场景一（9.41667s））" % name, file=sys.stderr)
        return 1
    seg_durs = [round(float(s), 5) for s in spans]
    for i, d in enumerate(seg_durs, 1):
        if not ED.is_grid_seconds("MiniMax H3", d):
            print("FAIL 镜头%d %.5fs 未按 H3 17k+5 网格对齐" % (i, d), file=sys.stderr)
            return 1
    blocks = re.split(r"(?m)^##\s+(?:场景|镜头)", body)[1:]
    if len(blocks) != len(seg_durs):
        print("FAIL 镜头节数 %d 与分镜时长标注数 %d 不一致" % (len(blocks), len(seg_durs)), file=sys.stderr)
        return 1
    for i, (blk, seg_dur) in enumerate(zip(blocks, seg_durs), 1):
        plain = re.sub(r"(?m)^###\s+", "", blk)
        plain = plain.replace("```text\n", "").replace("\n```", "")
        secs, _ = G._split_sections(plain)
        p = "\n".join("%s\n\n%s" % (k, secs[k]) for k in G.SEG_ORDER)
        bad = G.enforce_h3_conversion([p], profile="audio_driven",
                                      require_review=False, raise_on_fail=False,
                                      segment_seconds=seg_dur)
        if bad:
            print("FAIL 分镜%d 段内时间轴门禁：" % i + "；".join(bad[:6]), file=sys.stderr)
            return 1
    if not re.search(r"定格.{0,8}(?:1\.5|2|两|二)\s*秒", body):
        print("FAIL 结尾定格缺 1.5–2 秒绝对秒数口径", file=sys.stderr)
        return 1
    print("PASS H3提示词转换：六段式版式、每镜头节 3–4 个镜头、17k+5 网格对齐与结尾定格通过")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
