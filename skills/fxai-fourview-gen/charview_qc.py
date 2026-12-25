# -*- coding: utf-8 -*-
# =====================================================================
# charview_qc —— 角色视图（四视图）生成后的头部一致性质检（有参考图才做）
# 用法：from charview_qc import audit, expectations
#       rep = audit(png, prompt, ref_rel="avatar/000.png")
#       rep["ok"] False → 按 rep["issues"] 换 seed 重出
# 判据全部来自程序测量，不依赖人工看图；比较基准是【本次提示词】，
# 参考图只作发色基线（同一角色发色不变，除非提示词写了染发）。
# =====================================================================
import os
import re
import sys
import json
import hashlib
import tempfile
from pathlib import Path

import cv2
import numpy as np

_WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fxai-workflow")
if _WF not in sys.path:
    sys.path.insert(0, _WF)
try:
    import comfy_client as C
except Exception:  # 单测时没装客户端也不该炸
    C = None

# ---- 阈值（集中一处，调整只改这里）-------------------------------------
_TH = {
    "panels": 4,             # 四视图应有的格数（1 特写 + 3 全身）
    "closeup_hw": 0.20,      # 头宽/块高 ≥ 此值 → 判为脸部特写格（不做发长比较）
    "tier_spread": 2,        # 各格发长档位跨度 ≥ 此值 → 判不一致
    "hair_de": 18.0,         # 各格发色两两 ΔE76 上限
    "ref_de": 22.0,          # 与参考图发色的 ΔE76 上限
    "prompt_tier_gap": 2,    # 实测档位与提示词要求相差 ≥ 此值 → 判不符
    "bottom_margin": 2,      # 全身块底边距画幅底 < 此像素 → 判脚部被裁
    "deco_min": 0.0,         # 头饰像素下限（提示词写了头饰才用）
}

# 发长档位：发尾长度 / 头宽（同一角色尺度归一，跨格可比）
_TIERS = ((1.05, "短发"), (1.60, "齐肩"), (2.20, "中长"), (99.0, "长发"))

# 提示词 → 期望档位（取最早出现的那一类，更具体的写法在后）
_TIER_WORDS = (
    (0, ("短发", "齐耳", "齐脖", "波波头", "寸头")),
    (1, ("齐肩", "锁骨发", "及肩")),
    (2, ("中长发", "过肩", "及胸", "垂至胸")),
    (3, ("长发", "及腰", "过腰", "长直发", "黑长直", "垂落", "瀑布发")),
)

# 提示词 → 期望发色
_COLOR_WORDS = (
    ("black", ("黑发", "乌发", "墨发", "一头黑")),
    ("white", ("银白", "白发", "银发", "雪发", "银丝")),
    ("brown", ("棕发", "栗色", "咖啡色", "深棕发")),
    ("blonde", ("金发", "亚麻", "浅金", "蜜金")),
    ("red", ("红发", "赤发", "酒红发")),
)

# 头饰词：命中即要求图里真画出来
_DECO_WORDS = ("发簪", "银簪", "玉簪", "金簪", "簪", "发钗", "珠钗", "步摇", "珠花",
               "花钿", "发冠", "凤冠", "发带", "额饰", "绢花", "蝴蝶结", "发箍",
               "耳坠", "耳环", "耳饰", "珠链")

# 服色词：提示词点名服色时，按服装区中位色核对
_GARMENT_COLORS = (
    ("dark_blue", ("靛蓝", "深蓝", "藏青", "靛青", "藏蓝", "深青")),
    ("black", ("玄色", "黑色", "墨色", "黑衣")),
    ("white", ("米白", "白色", "素白", "月白", "乳白")),
    ("brown", ("褐色", "棕色", "麻色", "土黄")),
    ("green", ("青色", "浅青", "草绿", "竹青")),
    ("red", ("朱红", "红色", "绯色", "绛色")),
    ("gray", ("灰色", "灰蓝", "青灰")),
)

# 题材词与禁用物：提示词声明古装题材时，现代物由视觉核对项硬门禁
_ERA_WORDS = ("唐", "宋", "明", "汉", "古装", "古风", "汉服", "襦", "短褐", "粗布")
_BAN_WORDS = ("眼镜", "墨镜", "牛仔", "西装", "领带", "卫衣", "运动鞋", "皮夹克", "拉杆箱")


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _imread(path):
    data = np.fromfile(path, dtype=np.uint8) if os.name == "nt" else None
    if data is not None:
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    else:
        img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise IOError("读不出图片：%s" % path)
    return img


def _lab(rgb):
    """单色 sRGB → Lab（ΔE76 用）。"""
    px = np.array([[list(rgb)[::-1]]], dtype=np.float32)  # BGR 期望
    lab = cv2.cvtColor(px, cv2.COLOR_BGR2Lab)[0, 0]
    return lab.astype(np.float32)


def _de(c1, c2):
    return float(np.linalg.norm(_lab(c1) - _lab(c2)))


def _tier_of(ratio):
    for i, (lim, _name) in enumerate(_TIERS):
        if ratio < lim:
            return i
    return len(_TIERS) - 1


def _tier_name(i):
    return _TIERS[max(0, min(i, len(_TIERS) - 1))][1]


def split_blocks(img):
    """按列投影切出横向排布的视图格（白底分隔），返回每格包围盒。"""
    h, w = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = (g < 245).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    col = m.sum(0) / h
    runs, s = [], None
    for x in range(w):
        on = col[x] > 0.02
        if on and s is None:
            s = x
        elif not on and s is not None:
            if x - s > w * 0.01:
                runs.append((s, x))
            s = None
    if s is not None:
        runs.append((s, w))
    out = []
    for x0, x1 in runs:
        ys = np.where(m[:, x0:x1].sum(1) > 2)[0]
        if len(ys):
            out.append({"x0": x0, "x1": x1, "y0": int(ys[0]), "y1": int(ys[-1])})
    return out


def head_metrics(img, block):
    """单格头部特征：发色、发长（/头宽）、头饰像素、是否特写格。"""
    x0, x1, y0, y1 = block["x0"], block["x1"], block["y0"], block["y1"]
    bh = y1 - y0 + 1
    g = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    m = (g < 245).astype(np.uint8)
    band = m[int(bh * 0.03):int(bh * 0.09)]
    xs = np.where(band.sum(0) > 0)[0]
    hw = int(xs[-1] - xs[0] + 1) if len(xs) else max(1, int((x1 - x0) * 0.3))
    hcx = x0 + int((xs[0] + xs[-1]) / 2) if len(xs) else (x0 + x1) // 2

    sub = img[y0:y1, x0:x1]
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    V, S = hsv[:, :, 2].astype(int), hsv[:, :, 1].astype(int)
    hair = ((V < 105) & (S < 140)).astype(np.uint8)
    # 白发/银发识别：老年阶段头发是亮低饱和色，旧判据只认深色像素会把白发量成黑发
    hair_w = ((V >= 150) & (V <= 246) & (S <= 55)).astype(np.uint8)
    _topn0 = max(1, int(bh * 0.25))
    if int(hair_w[:_topn0].sum()) > int(hair[:_topn0].sum()) * 1.2:
        hair = hair_w

    # 发长：头中线带内自头顶向下连续的头发行
    cx0 = max(0, hcx - x0 - int(hw * 0.75))
    cx1 = min(x1 - x0, hcx - x0 + int(hw * 0.75))
    bandm = hair[:, cx0:cx1]
    need = max(3, int((cx1 - cx0) * 0.22))
    end, gap, started = y0, 0, False
    for i in range(bh):
        if bandm[i].sum() >= need:
            end, gap, started = y0 + i, 0, True
        elif started:
            gap += 1
            if gap > 6:
                break
    hair_px = (end - y0 + 1) if end > y0 else 0
    ratio = hair_px / float(hw)          # 发尾长度 / 头宽：跨格可比

    topn = max(1, int(bh * 0.25))
    px = sub[:topn][hair[:topn].astype(bool)]
    hair_rgb = [int(v) for v in np.median(px, 0)] if len(px) else [0, 0, 0]

    # 头饰：头顶到眉线之间、贴着头发、非发非肤的亮块或彩块
    # （区域收到眉线以上：发簪/发带/发冠在这一带；耳坠在下巴两侧，材质与皮肤高光难分，
    #   不计入，防止把白领口、皮肤高光误当装饰）
    top = sub[:max(1, int(bh * 0.12))]
    thsv = cv2.cvtColor(top, cv2.COLOR_BGR2HSV)
    TV, TS, TH_ = thsv[:, :, 2].astype(int), thsv[:, :, 1].astype(int), thsv[:, :, 0].astype(int)
    thm = ((TV < 105) & (TS < 140)).astype(np.uint8)
    near = cv2.dilate(thm, np.ones((9, 9), np.uint8)) > 0
    skin = (TH_ < 25) & (TS > 25) & (TV > 90)
    shiny = (((TV > 150) & (TS < 55)) | ((TS > 95) & (TV > 80))) & (TV < 238) & ~skin
    deco = int((shiny & near).astype(np.uint8).sum())

    return {
        "box": [x0, x1, y0, y1], "head_w": hw, "panel_h": bh,
        "closeup": (hw / float(max(1, bh))) >= _TH["closeup_hw"],
        "hair_ratio": round(ratio, 3), "hair_tier": _tier_of(ratio),
        "hair_tier_name": _tier_name(_tier_of(ratio)),
        "hair_rgb": hair_rgb, "deco_px": deco,
        "bottom_gap": int(img.shape[0] - 1 - y1),
    }


def expectations(prompt):
    """从提示词抽期望：发长档、发色、头饰、服色、题材、禁用物。"""
    text = prompt or ""
    want_tier, tier_at = None, None
    for tier, words in _TIER_WORDS:
        for w in words:
            k = text.find(w)
            if k >= 0 and (tier_at is None or k < tier_at):
                want_tier, tier_at = tier, k
    want_color = None
    for name, words in _COLOR_WORDS:
        if any(w in text for w in words):
            want_color = name
            break
    deco = [w for w in _DECO_WORDS if w in text]
    garment = []
    for name, words in _GARMENT_COLORS:
        if any(w in text for w in words):
            garment.append(name)
    banned = [w for w in _BAN_WORDS if w in text]
    era = any(w in text for w in _ERA_WORDS)
    return {"want_tier": want_tier, "want_color": want_color, "deco_words": deco,
            "garment_colors": garment, "banned_words": banned, "era": era}


def _color_name(rgb):
    """实测发色归到 black/brown/blonde/white/red（HSV 判据）。"""
    b, g, r = [int(v) for v in rgb]
    px = np.array([[[b, g, r]]], dtype=np.uint8)
    h, s, v = cv2.cvtColor(px, cv2.COLOR_BGR2HSV)[0, 0]
    h, s, v = int(h), int(s), int(v)
    if v > 170 and s < 45:
        return "white"
    if v < 110 and s < 140:
        return "black"
    if s > 60 and (h < 12 or h > 160):
        return "red"
    if s > 90 and 12 <= h <= 35 and v > 150:
        return "blonde"
    if s > 25 and 5 <= h <= 30:
        return "brown"
    return "black"


def _garment_name(rgb):
    b, g, r = [int(v) for v in rgb]
    px = np.array([[[b, g, r]]], dtype=np.uint8)
    h, s, v = [int(x) for x in cv2.cvtColor(px, cv2.COLOR_BGR2HSV)[0, 0]]
    if v > 190 and s < 50:
        return "white"
    if 95 <= h <= 140 and s > 25 and v < 185:
        return "dark_blue"
    if v < 75 and s < 75:
        return "black"
    if s > 35 and 35 <= h <= 95:
        return "green"
    if s > 35 and 5 <= h <= 30:
        return "brown"
    if s > 45 and (h < 10 or h > 165):
        return "red"
    if 80 <= v <= 190 and s < 45:
        return "gray"
    return "other"


def garment_metrics(img, blocks):
    """各格服装区中位色，供提示词点名服色时核对。"""
    out = []
    for b in blocks:
        x0, x1, y0, y1 = b["x0"], b["x1"], b["y0"], b["y1"]
        sub = img[y0:y1 + 1, x0:x1 + 1]
        h, w = sub.shape[:2]
        if h < 80:
            continue
        low = sub[int(h * 0.50):int(h * 0.94)]
        hsv = cv2.cvtColor(low, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        mask = (V < 225) & ~((H < 25) & (S > 25) & (V > 90))
        px = low[mask]
        if len(px) < 50:
            continue
        med = [int(v) for v in np.median(px, axis=0)]
        out.append({"color": _garment_name(med), "rgb": med})
    return out


def _ref_local(ref_rel, ref_local=None):
    """参考图的本地副本：给了本地路径就用；否则经下载接口取临时副本。"""
    if ref_local and os.path.isfile(ref_local):
        return ref_local, None
    if not ref_rel or C is None:
        return None, None
    tmp = os.path.join(tempfile.mkdtemp(prefix="fxai_qcref_"), "ref.png")
    try:
        parts = ref_rel.replace("\\", "/").split("/", 1)
        token = ref_rel if ("|" in ref_rel or ref_rel.startswith("image/")) else (
            "image/" + parts[0] + "|" + parts[1] if len(parts) == 2 else "image|" + ref_rel)
        C._download(token, tmp)
        return tmp, os.path.dirname(tmp)
    except Exception:
        return None, None


def audit(png, prompt, ref_rel=None, ref_local=None, panels=None,
          visual_audit=None, require_visual_audit=False):
    """四视图成图核定。返回 report（ok/issues/metrics/expect/garment）。"""
    img = _imread(png)
    want_panels = _TH["panels"] if panels is None else int(panels)
    blocks = split_blocks(img)
    metrics = [head_metrics(img, b) for b in blocks]
    garment = garment_metrics(img, blocks)
    exp = expectations(prompt)
    issues, warns = [], []

    if len(metrics) != want_panels:
        issues.append("格数 %d ≠ 应为 %d（四视图 = 1 脸部特写 + 3 全身）"
                      % (len(metrics), want_panels))

    # 全身格脚部不得被裁
    for i, mt in enumerate(metrics):
        if not mt["closeup"] and mt["bottom_gap"] < _TH["bottom_margin"]:
            warns.append("第 %d 格底边贴画幅（脚部可能被裁）" % (i + 1))

    # 跨格发长一致性：只看右三格（正/侧/背）。
    # 左格是「锚脸特写」，工作流支路决定它照参考图原样走（见 references/01），
    # 参考图与本次提示词的造型本就可能不同，把它算进跨度会每次都必然失败。
    body = [mt for mt in metrics if not mt["closeup"]]
    closeups = [mt for mt in metrics if mt["closeup"]]
    if not body:
        body = metrics
    tiers = [mt["hair_tier"] for mt in body]
    spread = max(tiers) - min(tiers)
    if spread >= _TH["tier_spread"]:
        short = min(body, key=lambda x: x["hair_tier"])
        long_ = max(body, key=lambda x: x["hair_tier"])
        issues.append("各格发型不一致：发长跨度 %d 档（%s）；第 %d 格%s、第 %d 格%s"
                      % (spread,
                         "→".join("%s(%.2f)" % (mt["hair_tier_name"], mt["hair_ratio"])
                                  for mt in body),
                         metrics.index(short) + 1, short["hair_tier_name"],
                         metrics.index(long_) + 1, long_["hair_tier_name"]))

    # 左格造型与提示词不同：工作流支路行为，如实告警（要换就得先改参考图造型）
    for mt in closeups:
        if exp["want_tier"] is not None and abs(mt["hair_tier"] - exp["want_tier"]) >= _TH["prompt_tier_gap"]:
            warns.append("第 %d 格（锚脸特写）发型为「%s」，提示词要求「%s」：该格照参考图原样走，"
                         "要换造型需先改参考图（avatar/%s）"
                         % (metrics.index(mt) + 1, mt["hair_tier_name"],
                            _tier_name(exp["want_tier"]), Path(ref_rel or ref_local or "").name or "xxx.png"))

    # 与提示词要求的发长对比
    if exp["want_tier"] is not None and tiers:
        if min(tiers) <= exp["want_tier"] - _TH["prompt_tier_gap"]:
            issues.append("发长与提示词不符：要求「%s」，但最短一格只有「%s」"
                          % (_tier_name(exp["want_tier"]), _tier_name(min(tiers))))
        elif max(tiers) >= exp["want_tier"] + _TH["prompt_tier_gap"]:
            issues.append("发长超出提示词：要求「%s」，但最长一格到「%s」"
                          % (_tier_name(exp["want_tier"]), _tier_name(max(tiers))))

    # 发色：各格互比
    base = None
    worst, pair = 0.0, None
    for i in range(len(body)):
        for j in range(i + 1, len(body)):
            d = _de(body[i]["hair_rgb"], body[j]["hair_rgb"])
            if d > worst:
                worst, pair = d, (metrics.index(body[i]) + 1, metrics.index(body[j]) + 1)
    if worst > _TH["hair_de"]:
        issues.append("各格发色不一致：第 %d/%d 格色差 ΔE=%.1f（上限 %.0f）"
                      % (pair[0], pair[1], worst, _TH["hair_de"]))
    if body:
        base = max(body, key=lambda x: x["hair_ratio"])["hair_rgb"]
        if exp["want_color"]:
            got = _color_name(base)
            if got != exp["want_color"]:
                issues.append("发色与提示词不符：要求 %s，实测 %s"
                              % (exp["want_color"], got))

    # 与参考图的发色基线
    tmpdir = None
    if ref_rel or ref_local:
        rpath, tmpdir = _ref_local(ref_rel, ref_local)
        if rpath:
            try:
                rmt = head_metrics(_imread(rpath), split_blocks(_imread(rpath))[0])
                d = _de(base or rmt["hair_rgb"], rmt["hair_rgb"])
                if d > _TH["ref_de"] and not exp["want_color"]:
                    issues.append("发色与参考图不一致：ΔE=%.1f（上限 %.0f）"
                                  % (d, _TH["ref_de"]))
            except Exception as e:
                warns.append("参考图比对跳过：%s" % e)
        if tmpdir:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)

    # 头饰：提示词点名却一格都没画出来
    if exp["deco_words"]:
        total = sum(mt["deco_px"] for mt in metrics)
        if total <= _TH["deco_min"]:
            issues.append("头饰缺失：提示词写了「%s」，四格均未检出装饰物"
                          % "/".join(exp["deco_words"][:3]))

    # 服色：提示词点名服色时，各格服装区中位色至少一格命中
    if exp["garment_colors"] and garment:
        hit = [g for g in garment if g["color"] in exp["garment_colors"]]
        if not hit:
            issues.append("服装颜色与提示词不符：要求 %s，实测 %s"
                          % ("/".join(exp["garment_colors"]),
                             "/".join(sorted({g["color"] for g in garment}))))

    # 题材禁用物 / 图文一致：视觉核对结论由看图人写入规格，程序硬门禁
    if require_visual_audit:
        va = visual_audit or {}
        for k in ("prompt_match", "no_modern_items"):
            if va.get(k) is not True:
                issues.append("视觉核对项 %s 未确认为 true —— 成图与提示词一致性未生效"
                              % k)
        if not va.get("verified_by") or not va.get("verified_at"):
            issues.append("视觉核对缺少 verified_by / verified_at —— 未落核对人与时间")
        if va.get("image_md5") and va["image_md5"] != _md5(png):
            issues.append("视觉核对绑定的图与本次成图不一致（md5=%s）" % va["image_md5"][:12])

    return {
        "ok": not issues, "png": png,
        "issues": issues, "warns": warns,
        "expect": exp,
        "metrics": metrics,
        "garment": garment,
    }


def report_text(rep):
    lines = ["[charview-qc] %s ｜ %s" % ("PASS" if rep["ok"] else "FAIL", rep["png"])]
    for mt in rep["metrics"]:
        lines.append("  第%d格 发长 %.2f 头宽=%s 发色=%s 装饰像素=%d 特写=%s"
                     % (rep["metrics"].index(mt) + 1, mt["hair_ratio"],
                        mt["hair_tier_name"], mt["hair_rgb"], mt["deco_px"],
                        mt["closeup"]))
    if rep.get("garment"):
        lines.append("  服装区中位色：%s"
                     % " / ".join("%s%s" % (g["color"], g["rgb"]) for g in rep["garment"]))
    for s in rep["issues"]:
        lines.append("  ✗ %s" % s)
    for s in rep["warns"]:
        lines.append("  ! %s" % s)
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        print("用法：python charview_qc.py <四视图.png> <提示词文件或文本> [--ref avatar/000.png]")
        raise SystemExit(2)
    png = sys.argv[1]
    arg = sys.argv[2]
    prompt = open(arg, encoding="utf-8").read() if os.path.isfile(arg) else arg
    ref = ""
    if "--ref" in sys.argv:
        ref = sys.argv[sys.argv.index("--ref") + 1]
    rep = audit(png, prompt, ref_rel=ref or None)
    print(report_text(rep))
    print(json.dumps(rep["expect"], ensure_ascii=False))
