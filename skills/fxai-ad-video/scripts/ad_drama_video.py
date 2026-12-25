#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""剧情式·画面混排：复用短剧多参考批量链路（drama_pipeline），一次提交全部镜头。

链路与短剧/剧情 MV 完全一致：标准六段式 shots -> build_workflow -> submit_workflow
（一次提交，1130.lines_data 装全部镜头，993.结束索引=-1）-> wait_for_merged 等服务端
For 循环批量生成并合并 -> 落无字幕母版 + 时间线.json。音频=系统生成（H3 按 <d> 台词
在场景里自己开口），不叠画外旁白、不依赖外部 TTS 音源。
"""
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILLS = os.path.dirname(os.path.dirname(_HERE))
for m in ("fxai-short-drama", "fxai-h3-video-prompt", "fxai-workflow"):
    sys.path.insert(0, os.path.join(_SKILLS, m))
import drama_pipeline as DP
import comfy_client as C
from h3_format_gate import enforce_h3_conversion, retention_body, summary_scene_phrase

SD = "song_ref_scene"
SIX_FILE = "六段式提示词.md"
TIMECODE = "配音时间码.json"
TIMELINE = "时间线.json"
PID_FILE = "_tmp/drama_pid.json"
MASTER = "_clips/剧情式母版.mp4"
WIDTH, HEIGHT, FPS = 1280, 720, 25

P_MAN = "<Subject %d> 是 <Picture 1> 中的%s。"
KEEP_PERSON = ("<Subject %d> (appears in [Shot 1]): fully_preserved - "
               + retention_body("人物", 1))
KEEP_PROP = ("<Subject %d> (appears in [Shot 1]): fully_preserved - "
             + retention_body("道具", 1))


def six(defs, station, goal, keep, style, setup, beats, sfx, music):
    # 摘要按公共门禁统一口径：只提本镜主体「在画面中演绎剧情」（广告两模式都演绎剧情），
    # 动作短语走 summary_scene_phrase 唯一出口，不写具体画面位置 / 构图坐标。
    _tags = []
    for _part in station.split("<Subject "):
        if ">" in _part:
            _tag = "<Subject " + _part.split(">", 1)[0] + ">"
            if _tag not in _tags:
                _tags.append(_tag)
    _scene_line = summary_scene_phrase("narrative", "、".join(_tags) if _tags else None).rstrip("。")
    return "\n".join([
        "主体定义", "\n".join(defs),
        "摘要", "[reference generation] " + _scene_line + "。" + goal + "。",
        "延续分析", "\n".join(keep),
        "详细描述", style + "\n[Shot 1] " + setup + "\n" + "\n".join(beats),
        "整体音效", sfx,
        "非叙事音乐", music,
    ])


def dline(t, s, text):
    return "At %s, <Subject %d> (S%d)说：<d>[Chinese]%s</d>" % (t, s, s, text)


def aline(t, s, text):
    return "At %s, <Subject %d> %s" % (t, s, text)


def build_shots():
    """9 镜标准六段式；台词真值一字不改，时长按短剧台词装得下的门禁配平。"""
    return [
        dict(no=1, duration=6.0, images=["%s/场景1.png" % SD], prompt=six(
            [P_MAN % (1, "男子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面中央，<Subject 2> 铺开在 <Subject 1> 身前的台面",
            "目标视频是<Subject 1> 食指按下 <Subject 2> 发光键，光环自触点沿台面扩散",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷静克制的冷银光调科技工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 垂目看向 <Subject 2> 发光按键，手悬于按键上方。",
            [dline("00:00.400", 1, "别人还在逐帧改，你的一句话，片子已经出来了。"),
             aline("00:05.600", 1, "食指从悬停位向下按落到发光键，按键随 <Subject 1> 按下由暗转亮，一圈光环随按落自触点沿台面平稳向外扩散。")],
            "低沉机房底噪，伴随按键触发的清脆一响。",
            "明亮电子脉冲起拍，强度低，单点铺入。")),

        dict(no=2, duration=6.0, images=["%s/场景2.png" % SD], prompt=six(
            [P_MAN % (1, "男子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面左侧，<Subject 2> 铺开在 <Subject 1> 身前",
            "目标视频是<Subject 2> 屏面上的旧时间轴光标沿刻度向右缓行",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷蓝暗调的旧剪辑室风格。",
            "齐胸高度侧面固定机位。<Subject 1> 侧影映在 <Subject 2> 暗调屏前，屏面密布旧时间轴刻度与多窗口边框。",
            [dline("00:00.500", 1, "一个人，一台屏，改到天亮。"),
             aline("00:03.400", 2, "细光标沿刻度向右匀速缓行，窗格逐格变暗，屏外一缕晨光落在台角。")],
            "低频嗡鸣，伴随光标轻点刻度的细响。",
            "电子脉冲压低，音色收窄，铺垫转折。")),

        dict(no=3, duration=7.0, images=["%s/场景3.png" % SD], prompt=six(
            [P_MAN % (1, "男子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面中央，<Subject 2> 铺开在 <Subject 1> 身前的台面",
            "目标视频是<Subject 1> 指尖落到 <Subject 2> 光面，光轨自触点向外延展",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷银光调转亮的科技工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 回正身位，指尖将触 <Subject 2> 光心，环状光轨自触点延伸。",
            [dline("00:00.600", 1, "现在，只要把想要的样子，说出口。"),
             aline("00:04.400", 1, "抬手令指尖平稳落向台面光心，一道细光自触点沿环轨向外延展，逐段接通整圈光轨。")],
            "机房底噪渐清，伴随光轨接通的连贯电子音。",
            "电子脉冲抬升，加入琶音，能量回升。")),

        dict(no=4, duration=7.0, images=["%s/场景4.png" % SD], prompt=six(
            [P_MAN % (1, "女子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面左侧，<Subject 2> 铺开在 <Subject 1> 身前",
            "目标视频是<Subject 1> 抬手一引，<Subject 2> 十二个节点沿轨依次点亮",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷白科技光调的工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 立于 <Subject 2> 悬浮光轨一端，手臂自然垂放，光轨排列十二个待点亮节点。",
            [dline("00:00.500", 1, "一句话落下，十二个环节自己排成一条链。"),
             aline("00:05.200", 1, "右臂平举向前轻引，十二枚节点随 <Subject 1> 手臂前引顺轨由近及远逐次亮起，连成一条贯通的冷白光链。")],
            "机械底噪，伴随节点逐次点亮的清脆连音。",
            "电子脉冲按节点节拍递进，强度中低。")),

        dict(no=5, duration=7.0, images=["%s/场景5.png" % SD], prompt=six(
            [P_MAN % (1, "女子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面左侧，<Subject 2> 铺开在 <Subject 1> 身前",
            "目标视频是<Subject 1> 掌心前推，<Subject 2> 连续光门顺次放行",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷白科技光调的工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 掌心朝向 <Subject 2> 第一道光门，光门后各接一枚节点。",
            [dline("00:00.500", 1, "机器人先拆链，一道门，一道门地放行。"),
             aline("00:04.600", 1, "手臂平稳前推，光门依次亮绿放行，门后节点逐个转为通透青绿，光带顺着链条一路贯通。")],
            "机械底噪，伴随光门依次放行的低频确认音。",
            "电子脉冲加入稳定节拍，强度中。")),

        dict(no=6, duration=7.0, images=["%s/场景6.png" % SD], prompt=six(
            [P_MAN % (1, "女子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面中央，<Subject 2> 悬浮在 <Subject 1> 翼下",
            "目标视频是<Subject 1> 蝶翼缓缓张开，<Subject 2> 场景光片接连立体成形",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是淡紫银与珠光青柔和光调的幻境风格。",
            "齐胸高度正面固定机位。<Subject 1> 双手平举，巨大半透明蝶翼收拢于背后，<Subject 2> 薄光片悬浮翼下。",
            [dline("00:00.500", 1, "小精灵展开蝶翼，策划、分镜、场景接连成形。"),
             aline("00:05.200", 1, "背后蝶翼缓缓舒展至全幅，翼下三枚薄光片随蝶翼舒展依次浮起、转为立体场景轮廓，完整场景悬浮定格。")],
            "轻风底噪，伴随蝶翼舒展的细碎流光声。",
            "电子脉冲叠入柔和弦色，情绪转明。")),

        dict(no=7, duration=7.0, images=["%s/场景7.png" % SD], prompt=six(
            [P_MAN % (1, "女子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面右侧，<Subject 2> 铺开在 <Subject 1> 身前",
            "目标视频是<Subject 1> 目光横扫，<Subject 2> 波形与光块依次定格、验收环点亮",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是深空灰与星尘微光调的工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 静立于 <Subject 2> 验收台侧，竖瞳平视前方，台面悬浮配音波形与包装光块。",
            [dline("00:00.500", 1, "外星人竖瞳一扫，配音、包装、验收一次落定。"),
             aline("00:05.200", 1, "竖瞳向台面平稳一扫，悬浮波形与包装光块随目光依次凝稳定格，一枚验收环在台心亮起。")],
            "细微星尘底噪，伴随波形定格的清亮一声。",
            "电子脉冲收束为干净拍点，强度中高。")),

        dict(no=8, duration=10.0, images=["%s/场景8.png" % SD], prompt=six(
            [P_MAN % (1, "男子"), P_MAN % (2, "女子"), P_MAN % (3, "道具")],
            "<Subject 1> 站在 <Subject 3> 的画面中央，<Subject 2> 分列 <Subject 3> 两侧，<Subject 3> 贯通台面",
            "目标视频是四位角色同步就位，<Subject 3> 光轨由中向两侧铺亮",
            [KEEP_PERSON % 1, KEEP_PERSON % 2, KEEP_PROP % 3],
            "目标视频是冷银与淡紫银融合光调的工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 立于 <Subject 3> 台前，机器人女主、小精灵女主、外星人女主分列台侧，光轨贯通台面。",
            [dline("00:00.400", 1, "角色不用重画，库里现成的，直接就位。"),
             aline("00:04.600", 1, "四人姿态同步沉稳就位，贯通的光轨自台心向两端铺亮。"),
             dline("00:05.200", 1, "你没碰一个窗口，片子已经跑到了尽头。")],
            "环境底噪，伴随光轨铺亮的绵长电子音。",
            "全编制铺开，明亮推进到高点。")),

        dict(no=9, duration=11.0, images=["%s/场景9.png" % SD], prompt=six(
            [P_MAN % (1, "男子"), P_MAN % (2, "道具")],
            "<Subject 1> 站在 <Subject 2> 的画面中央，<Subject 2> 并列在 <Subject 1> 身前台面",
            "目标视频是<Subject 2> 成片光框与清单卡依次亮定，<Subject 1> 收回手",
            [KEEP_PERSON % 1, KEEP_PROP % 2],
            "目标视频是冷银光调转净的工坊风格。",
            "齐胸高度正面固定机位。<Subject 1> 站定 <Subject 2> 台前，成片光框与交付清单卡并列台面，后方留出干净光区。",
            [dline("00:00.400", 1, "成片出来了，交付清单也摆在了手边。"),
             aline("00:04.600", 1, "成片光框先亮定，旁的交付清单卡随后亮定，<Subject 1> 将手平稳收回身侧。"),
             dline("00:05.000", 1, "从一句话，到一条片子，全自动。"),
             dline("00:09.000", 1, "说出你的一句话。")],
            "底噪渐净，伴随成片与清单亮定的两声轻响。",
            "电子脉冲收于干净品牌音标，留尾韵。")),
    ]


def ensure_refs(project, shots):
    rels = sorted(set(r for s in shots for r in s["images"]))
    for rel in rels:
        fn = rel.split("/", 1)[1]
        local = os.path.join(project, "图片", fn)
        if os.path.isfile(local):
            C.upload_image(local, subdir=SD)
    bad = DP.verify_project_assets(project, rels, quiet=True)
    if bad:
        raise RuntimeError("参考图门禁未过：%s" % bad)
    print("[门禁] 参考图 %d 张全部就位" % len(rels), flush=True)


def export_six(project, shots):
    lines = ["# 六段式提示词（短剧多参考批量链路提交真值）", "",
             "**规格**：%dx%d ｜ %d 镜 / %.1fs ｜ 音频=系统生成 ｜ 一次提交全部镜头" %
             (WIDTH, HEIGHT, len(shots), sum(s["duration"] for s in shots)), ""]
    for s in shots:
        lines += ["## 镜头%d（%.0fs）" % (s["no"], s["duration"]), "",
                  "**参考图**：`%s`" % "`、`".join(s["images"]), "",
                  "```text", s["prompt"], "```", ""]
    p = os.path.join(project, "_tmp", SIX_FILE)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return p


def main():
    project = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    shots = build_shots()
    total = round(sum(s["duration"] for s in shots), 3)

    rows = json.loads(DP.build_lines_data(shots))
    bad = enforce_h3_conversion([{"prompt": r[1], "images": s["images"]}
                                 for r, s in zip(rows, shots)],
                                project=project, profile="drama",
                                summary_action="narrative", require_review=False)
    bad += DP.audit_shot_speech(shots)
    if bad:
        raise RuntimeError("六段式门禁未过（%d 项）：\n  - %s" % (len(bad), "\n  - ".join(bad)))
    print("[门禁] 六段式 %d 镜 / %.1fs 全绿" % (len(shots), total), flush=True)

    ensure_refs(project, shots)
    export_six(project, shots)

    build_kw = dict(
        width=WIDTH, height=HEIGHT, fps=FPS,
        audio_mode="系统生成", save_dir="sucai",
        h3_format_gate=False, narrative_gate=False,
        scene_spec_gate=False, segment_merge_gate=False, export_six_prompt=False,
        min_episode_seconds=None, ep_dir=project, pattern="narration",
    )
    pid_file = os.path.join(project, PID_FILE)
    os.makedirs(os.path.dirname(pid_file), exist_ok=True)
    pid = ""
    if os.path.isfile(pid_file):
        pid = str(json.load(open(pid_file, encoding="utf-8")).get("pid") or "").strip()
    if not pid:
        wf = DP.build_workflow(shots, **build_kw)
        assert len(json.loads(wf["1130"]["inputs"]["lines_data"])) == len(shots)
        assert wf["993"]["inputs"]["结束索引"] == -1
        pid = DP.submit_workflow(wf)
        json.dump({"pid": pid, "shots": len(shots), "total": total},
                  open(pid_file, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("[提交] 短剧多参考批量一次提交 %d 镜，PID=%s" % (len(shots), pid), flush=True)
    else:
        print("[提交] 复用已提交 PID=%s" % pid, flush=True)

    url = DP.wait_for_merged(pid)
    if not url or "merged" not in str(url):
        raise RuntimeError("未拿到 merged 令牌：%r" % url)
    fd, stage = tempfile.mkstemp(prefix="fxai_ad_", suffix=".mp4")
    os.close(fd)
    os.remove(stage)
    try:
        C._download(url, stage)
        dur = DP.probe_video_size(stage) if hasattr(DP, "probe_video_size") else 0
        size = os.path.getsize(stage)
        if size < 1024 * 1024:
            raise RuntimeError("合并片体积仅 %d 字节，疑似无效" % size)
        master = os.path.join(project, MASTER)
        os.makedirs(os.path.dirname(master), exist_ok=True)
        import shutil
        shutil.copyfile(stage, master)
        print("[母版] %s（%.1fMB）" % (master, size / 1048576.0), flush=True)
    finally:
        if os.path.exists(stage):
            os.remove(stage)

    cursor = 0.0
    segs = []
    for s in shots:
        segs.append({"i": s["no"], "start": round(cursor, 3),
                     "end": round(cursor + s["duration"], 3),
                     "media": MASTER})
        cursor += s["duration"]
    tl = {
        "narrative_mode": "剧情式",
        "render_mode": "shortdrama_multiref_batch",
        "canvas": {"w": WIDTH, "h": HEIGHT, "fps": FPS},
        "pid": pid,
        "merged": MASTER,
        "total": total,
        "segments": segs,
    }
    with open(os.path.join(project, TIMELINE), "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)
    print("[时间线] %d 镜 / %.1fs，母版=%s" % (len(segs), total, MASTER), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
