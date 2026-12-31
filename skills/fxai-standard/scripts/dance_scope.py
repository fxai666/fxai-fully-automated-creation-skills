# -*- coding: utf-8 -*-
"""舞蹈镜判定（fxai 公共真源 · 设计阶段条件供料用）。"""
from __future__ import print_function
import json
import os
import re
import sys

DANCE_RE = re.compile(
    r"舞蹈|跳舞|编舞|齐舞|群舞|独舞|双人舞|三人舞|舞步|舞种|舞段|舞句|舞曲|"
    r"卡点|踩点|八拍|广场舞|街舞|霹雳舞|震感舞|锁舞|爵士|芭蕾|拉丁舞|"
    r"标准舞|华尔兹|探戈|恰恰|伦巴|桑巴|牛仔|斗牛|狐步|快步|K-Pop|"
    r"古典舞|民族舞|民间舞|傣族舞|藏族舞|蒙古族舞|朝鲜族舞|维吾尔|彝族|苗族|土家族|秧歌|"
    r"赛乃姆|长鼓舞|芦笙舞|摆手舞|阿细跳月|花鼓灯|水袖|孔雀舞|"
    r"迪斯科|的士高|舞会|舞池|领舞|伴舞|舞姿|曳步舞|鬼步舞|踢踏舞|肚皮舞|宝莱坞|"
    r"弗拉门戈|卡波耶拉|方块舞|康特拉|波尔卡|哈斯尔|巴尔博亚|查尔斯顿|林迪|摇摆|"
    r"西岸|东岸|巴恰塔|萨尔萨|梅伦格|曼波|波莱罗|米隆加|布鲁斯|乡村两拍|动画舞|高跟舞|"
    r"现代舞|当代舞|宅舞|女团舞|男团舞|律动|队形变换|走位|"
    r"choreography|hip-hop|breaking|popping|locking|house dance|house|waacking|voguing|krump|"
    r"disco|salsa|bachata|merengue|mambo|bolero|milonga|lindy|balboa|hustle|polka|"
    r"kizomba|zouk|blues|flamenco|capoeira|bollywood|amapiano|reggaeton|tutting|"
    r"footwork|shuffle|stepdance|jazz|swing|vals|pas de deux|two step|square dance|"
    r"heels|animation", re.IGNORECASE)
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


def validate_styles():
    """程序即规则：fxai-dance-design/data/styles.json 每个舞种名必须能触发本判定。

    有舞种名命中不了判定正则，就可能出现整条需求只写该舞种（如「迪斯科」）时
    dance 层供料被整条跳过、语料库不进生成环节。FAIL 即需补正则再提交。
    """
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, "fxai-dance-design", "data", "styles.json")
    try:
        styles = json.load(open(path, encoding="utf-8")).get("styles", [])
    except (OSError, ValueError) as exc:
        print(json.dumps({"styles_check": "FAIL", "error": str(exc)}, ensure_ascii=False))
        return 1
    miss = []
    for s in styles:
        name = str(s.get("name") or "")
        parts = name.split()
        zh = parts[0] if parts else name
        if not (detect_text(zh)[0] or detect_text(name)[0]):
            miss.append(name)
    if miss:
        print(json.dumps({"styles_check": "FAIL", "未覆盖舞种": miss}, ensure_ascii=False))
        print("FAIL %d 个舞种名命中不了舞蹈镜判定，需补 DANCE_RE：" % len(miss))
        for m in miss:
            print("  - %s" % m)
        return 1
    print(json.dumps({"styles_check": "PASS", "覆盖舞种数": len(styles)}, ensure_ascii=False))
    print("PASS 舞种名全覆盖（%d/%d），含舞蹈词的需求必触发 dance 层供料。" % (len(styles), len(styles)))
    return 0


def main():
    a = sys.argv[1:]
    if a and a[0] == "--validate-styles":
        return validate_styles()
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
