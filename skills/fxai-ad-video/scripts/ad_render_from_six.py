#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片画面混排：从现行六段式提示词走短剧多参考批量链路重渲染。

单一职责：解析本项目的六段式提示词真值 -> 参考图校验 -> 复用
fxai-short-drama/drama_pipeline.py 的 build_lines_data / build_workflow /
submit_workflow / wait_for_merged 一次提交全部镜头 -> 落项目根目录母版与
时间线.json。不另写渲染逻辑、不重画角色四视图。

用法（cwd=项目根）：python ad_render_from_six.py . [--dry]
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
for m in ("fxai-short-drama", "fxai-h3-video-prompt", "fxai-workflow", "fxai-common",
          "fxai-ad-visual-design", "fxai-standard"):
    p = os.path.join(SKILLS, m)
    if p not in sys.path:
        sys.path.insert(0, p)
_avis = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts")
if _avis not in sys.path:
    sys.path.insert(0, _avis)
import drama_pipeline as DP
import video_chain_naming as NAMING
import comfy_client as C
import file_index as fi
import ad_visual_chain as ADVIS

SEGMENTS = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")
PID_FILE = "_tmp/drama_pid.json"


def parse_shots(project):
    path = fi.path(project, "六段式提示词.md")
    text = open(path, encoding="utf-8").read()
    pat = re.compile(
        r"^##\s*场景[一二三四五六七八九十百]+(?:[^\n（(]*)（(\d+(?:\.\d+)?)s）[^\n]*\n(.*?)"
        r"(?=\n##\s*(?:场景|画外镜头|附)|\Z)", re.M | re.S)
    shots = []
    for m in pat.finditer(text):
        dur, block = float(m.group(1)), m.group(2)
        sec = {}
        for sm in re.finditer(r"###\s*(%s)\s*\n\s*```text\s*\n(.*?)\n\s*```"
                              % "|".join(SEGMENTS), block, re.S):
            sec[sm.group(1)] = sm.group(2).strip()
        miss = [k for k in SEGMENTS if k not in sec]
        if miss:
            raise RuntimeError("镜头 %d 缺段：%s" % (len(shots) + 1, "、".join(miss)))
        rm = re.search(r"^\*\*参考图\*\*：(.+)$", block, re.M)
        refs = []
        for token in re.findall(r"`([^`]+)`", rm.group(1) if rm else ""):
            pm = re.search(r"（([^（）]+)）", token)
            refs.append((pm.group(1) if pm else token).strip().replace("\\", "/"))
        if not refs:
            raise RuntimeError("镜头 %d 缺参考图" % (len(shots) + 1))
        rel = re.search(r"^\*\*场景续接\*\*：(.+)$", block, re.M)
        relay = None
        if rel:
            relay = rel.group(1).strip().startswith("续下一镜")
        scene = ""
        for im in reversed(refs):
            if "avatar/" not in im and "charview/" not in im:
                scene = im
                break
        prompt = "\n".join(x for name in SEGMENTS for x in (name, sec[name]))
        shots.append({"no": len(shots) + 1, "duration": dur, "images": refs,
                      "prompt": prompt, "scene": scene, "relay": relay})
    if not shots:
        raise RuntimeError("六段式提示词未解析到镜头：" + path)
    return shots


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def verify_refs(project, rels):
    pd = json.load(open(os.path.join(project, "project_def.json"), encoding="utf-8"))
    sd = pd.get("server_subdir") or "shortdrama_ad17me"
    by_pref = {}
    for r in sorted(set(rels)):
        pref, base = r.split("/", 1)
        by_pref.setdefault(pref, []).append(base)
    bad = []
    for pref, bases in by_pref.items():
        names = set(C._list_files(pref))
        for base in bases:
            if base not in names and ("%s/%s" % (pref, base)) not in names:
                bad.append("%s/%s 服务端不存在" % (pref, base))
    sources = (json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
               .get("scene_sources") or {})
    for i, meta in sorted(sources.items(), key=lambda kv: str(kv[0])):
        if not isinstance(meta, dict) or meta.get("server") not in by_pref.get(sd, []):
            continue
        lp = os.path.join(project, meta.get("rel") or "")
        if not os.path.isfile(lp):
            continue
        base = meta["server"].split("/", 1)[1]
        tmp = os.path.join(tempfile.gettempdir(), "ad17me_chk_%s" % base)
        try:
            C._download("image/%s|%s" % (sd, base), tmp)
            if md5(tmp) != md5(lp):
                bad.append("%s/%s 服务端内容与本地不一致" % (sd, base))
        except Exception as e:
            bad.append("%s/%s 内容校验失败：%s" % (sd, base, str(e)[:60]))
    return bad


def probe_segments(project, shots, work_dir):
    """探测服务端原生分段的实际时长，供时间线按镜对齐；不裁切、不重编码。"""
    import subprocess
    ffprobe = (shutil.which("ffprobe") or "").replace("ffmpeg", "ffprobe")
    if not ffprobe or not os.path.isfile(ffprobe):
        return [s["duration"] for s in shots]
    out = []
    for s in shots:
        name = "%03d.mp4" % (s["no"] - 1)
        src = os.path.join(work_dir, name)
        try:
            C._download("video/sucai|" + name, src)
            r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1:nk=1", src],
                               capture_output=True, text=True, timeout=30)
            dur = float(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else s["duration"]
        except Exception:
            dur = s["duration"]
        out.append(round(dur, 3))
        try:
            os.remove(src)
        except OSError:
            pass
    return out


def main():
    project = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    dry = "--dry" in sys.argv
    shots = parse_shots(project)
    total = round(sum(s["duration"] for s in shots), 3)
    if ADVIS.resolve_sound_mode(project) == "内置解说":
        for s in shots:
            s["rate"] = ADVIS.VOICEOVER_CHARS_PER_SECOND
    making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8"))
    w, h = (making.get("video_size") or [1280, 720])[:2]
    fps = int(making.get("fps") or 24)
    print("[画面混排] 解析 %d 镜 / %.1fs，%dx%d" % (len(shots), total, w, h), flush=True)
    rels = [r for s in shots for r in s["images"]]
    bad = verify_refs(project, rels)
    if bad:
        raise RuntimeError("参考图校验未过：\n  - %s" % "\n  - ".join(bad))
    print("[画面混排] 参考图校验通过：%d 个唯一路径" % len(set(rels)), flush=True)

    rows = json.loads(DP.build_lines_data(shots))
    print("[画面混排] lines_data %d 行，场景续接 %s" %
          (len(rows), [bool(r[3]) for r in rows]), flush=True)
    if dry:
        return 0

    build_kw = dict(
        width=int(w), height=int(h), fps=fps,
        audio_mode="系统生成", save_dir="sucai",
        h3_format_gate=False, narrative_gate=False,
        scene_spec_gate=False, segment_merge_gate=False, export_six_prompt=False,
        min_episode_seconds=None, ep_dir=None, pattern="narration",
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
        print("[提交] 多参考批量一次提交 %d 镜，PID=%s" % (len(shots), pid), flush=True)
    else:
        print("[提交] 复用已提交 PID=%s（重渲染请删除 %s）" % (pid, pid_file), flush=True)

    url = DP.wait_for_merged(pid)
    if not url or "merged" not in str(url):
        raise RuntimeError("未拿到 merged 令牌：%r" % url)
    work_dir = os.path.join(project, "_tmp", "probe")
    os.makedirs(work_dir, exist_ok=True)
    actual = probe_segments(project, shots, work_dir)
    master = NAMING.master_video(w, h)
    fd, stage = tempfile.mkstemp(prefix="fxai_ad_", suffix=".mp4")
    os.close(fd)
    os.remove(stage)
    try:
        C._download(url, stage)
        size = os.path.getsize(stage)
        if size < 1024 * 1024:
            raise RuntimeError("合并片体积仅 %d 字节，疑似无效" % size)
        shutil.copyfile(stage, os.path.join(project, master))
        print("[母版] %s（%.1fMB，服务端原生自动拼接）" % (master, size / 1048576.0), flush=True)
    finally:
        if os.path.exists(stage):
            os.remove(stage)

    cursor = 0.0
    segs = []
    for s, dur in zip(shots, actual):
        segs.append({"i": s["no"], "start": round(cursor, 3),
                     "end": round(cursor + dur, 3), "media": master})
        cursor += dur
    tl = {"narrative_mode": making.get("narrative_mode") or "解说式",
          "render_mode": "shortdrama_multiref_batch",
          "canvas": {"w": int(w), "h": int(h), "fps": fps}, "pid": pid,
          "merged": master, "total": round(cursor, 3), "segments": segs}
    with open(os.path.join(project, "时间线.json"), "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)
    print("[时间线] %d 镜 / %.3fs，母版=%s" % (len(segs), cursor, master), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
