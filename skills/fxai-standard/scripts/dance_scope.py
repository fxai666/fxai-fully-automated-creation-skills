# -*- coding: utf-8 -*-
"""舞蹈镜判定（fxai 公共真源 · 设计阶段条件供料用）。"""
from __future__ import print_function
import json
import os
import re
import sys

DANCE_RE = re.compile(
    r"舞蹈|跳舞|编舞|齐舞|群舞|独舞|双人舞|三人舞|舞步|舞种|舞段|舞句|舞曲|"
    r"卡点|踩点|八拍|广场舞|街舞|霹雳舞|震感舞|锁舞|爵士舞|芭蕾|拉丁舞|"
    r"标准舞|华尔兹|探戈|恰恰|伦巴|桑巴|牛仔舞|斗牛舞|狐步|K-Pop|kpop|"
    r"古典舞|民族舞|民间舞|傣族舞|藏族舞|蒙古族舞|朝鲜族舞|秧歌|"
    r"现代舞|当代舞|宅舞|女团舞|男团舞|律动|队形变换|走位|"
    r"choreography|hip-hop|breaking|popping|locking|house dance|waacking|voguing|krump")
_SCAN_HINTS = ("需求", "分镜", "提示词", "故事线", "编排", "方案")
_EXCLUDE_DIRS = {".workbuddy", "__pycache__", "node_modules"}
_EXCLUDE_NAME_HINTS = ("交付验收", "验收表", "清单")


def _candidate_files(project):
    out = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in _EXCLUDE_DIRS]
        for fn in files:
            if not fn.lower().endswith((".md", ".json")):
                continue
            if any(h in fn for h in _EXCLUDE_NAME_HINTS):
                continue
            if any(h in fn for h in _SCAN_HINTS):
                out.append(os.path.join(root, fn))
    return out


def detect_text(text):
    hits = set(m.group(0) for m in DANCE_RE.finditer(text or ""))
    return bool(hits), sorted(hits)


def detect(project):
    hits = set()
    for path in _candidate_files(project):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        _yes, words = detect_text(text)
        hits.update(words)
    return bool(hits), sorted(hits)


def main():
    a = sys.argv[1:]
    if a and a[0] == "--text":
        if len(a) < 2:
            print("用法：python dance_scope.py --text \"文本\"", file=sys.stderr)
            return 2
        yes, hits = detect_text(a[1])
    else:
        if len(a) < 1:
            print("用法：python dance_scope.py <项目目录> | --text \"文本\"", file=sys.stderr)
            return 2
        project = a[0]
        if not os.path.isdir(project):
            print("项目目录不存在：%s" % project, file=sys.stderr)
            return 2
        yes, hits = detect(project)
    print(json.dumps({"dance": yes, "hits": hits[:30], "hit_count": len(hits)},
                     ensure_ascii=False))
    print("DANCE" if yes else "NO_DANCE")
    return 0 if yes else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        import os as _os
        try:
            _os.dup2(_os.open(_os.devnull, _os.O_WRONLY), 1)
        except OSError:
            pass
        raise SystemExit(0)
