# -*- coding: utf-8 -*-
"""场景图人物门禁（公共库第24册·程序即规范）。

回答一个问题：**这个场景该不该有人？该空的场景里绝不能出现人物（主角/群演/NPC 都不行）。**

两道关：
  关1 设计关 audit_prompt —— 场景规格 figure_policy=no_figure 时，场景图提示词禁止出现
      人物数量词/动作词（"站一人/容两人/两人对峙/脚踏飞剑"等），这些词会让文生图模型把
      人物画进场景图。几何语义（可容两人交锋）只写进场景规格 JSON，不写进生图提示词。
  关2 验收关 audit_image —— 场景图生成后，用 person 检测模型复核：no_figure 场景检出
      高置信人物即拦，不许流入提示词/渲染。

figure_policy：
  no_figure  —— 空场景，画面里不允许任何人物（本剧《御剑双锋》三场景均属此类）
  allow_crowd—— 需要群演/NPC 的场景（如集市、酒馆），允许人物，跳过两道关。

用法：
  python scene_figure_gate.py --root <项目根>            # 全量验三场景规格+图
  python scene_figure_gate.py --root <项目根> --prompt-files <提示词文件...>  # 额外验设计提示词
  python scene_figure_gate.py --check-model              # 只检查检测模型是否可用

依赖：ultralytics（pip 装包即可）+ ComfyUI 安装目录下的 models/ultralytics/segm/person_yolov8m-seg.pt
（ComfyUI 根目录从用户级全局配置 fxai_global.json 的 comfyui.root 解析，可用环境变量 FXAI_GLOBAL_CONFIG 改写配置路径）
阈值 0.70 经实测分离：带人场景 person conf 0.74-0.87，纯空镜误报 0.54-0.61。
"""
import os, sys, json, glob, argparse

# 人物数量词/动作词：写进场景图提示词会让文生图画人（关1黑名单）
_PERSON_WORDS = [
    "一人", "两人", "三人", "一人", "各站", "站一人", "站一人作", "可站", "可稳站",
    "可容两人", "容两人", "两人对峙", "两人交锋", "两人相向", "两人脚踏", "两人御剑",
    "两个剑客", "两个武士", "两个人", "一名", "一众", "人群", "士兵", "路人", "宾客",
    "顾客", "群演", "NPC", "人物常驻", "御剑飞行的人", "持剑的人", "对打的人",
]

# 检测模型（本地已有，不联网）：ComfyUI 根目录从全局配置解析，不写死本机盘符
def _comfy_root():
    cfg_path = os.environ.get(
        "FXAI_GLOBAL_CONFIG",
        os.path.join(os.path.expanduser("~"), ".workbuddy", "fxai_global.json"))
    try:
        cfg = json.load(open(cfg_path, encoding="utf-8"))
    except Exception:
        return ""
    return (cfg.get("comfyui") or {}).get("root", "") or ""


_MODEL_PATH = os.path.join(
    _comfy_root(), "models", "ultralytics", "segm", "person_yolov8m-seg.pt")
_CONF = 0.70  # 实测分离阈值


def _load_model():
    try:
        from ultralytics import YOLO
        if not os.path.isfile(_MODEL_PATH):
            return None, "检测模型缺失：%s" % _MODEL_PATH
        return YOLO(_MODEL_PATH), None
    except Exception as e:
        return None, "ultralytics 不可用：%s" % e


def audit_prompt(prompt_text, policy="no_figure", label=""):
    """关1：设计关——no_figure 场景提示词不得含人物数量词/动作词。"""
    problems = []
    if policy != "no_figure":
        return problems
    for w in _PERSON_WORDS:
        if w in prompt_text:
            problems.append("%s 场景图提示词含人物词「%s」——no_figure 场景只写环境，"
                            "几何语义（可容两人交锋）写进场景规格 JSON，不写进提示词" % (label, w))
    return problems


def audit_image(image_path, policy="no_figure", label=""):
    """关2：验收关——no_figure 场景图检出高置信人物即拦。返回 (problems, info)。"""
    problems, info = [], {"path": image_path, "policy": policy, "persons": 0, "confs": []}
    if policy != "no_figure" or not os.path.isfile(image_path):
        return problems, info
    model, err = _load_model()
    if err:
        problems.append("%s 无法验收人物（%s）——门禁不可用" % (label, err))
        return problems, info
    try:
        r = model.predict(image_path, conf=0.25, verbose=False, device="cpu")[0]
        confs = [float(c) for c in r.boxes.conf]
        hi = [c for c in confs if c >= _CONF]
        info["persons"] = len(hi)
        info["confs"] = [round(c, 2) for c in confs]
        if hi:
            problems.append("%s 场景图检出 %d 个高置信人物(≥%.2f, conf=%s)——"
                            "no_figure 场景须为纯空镜，主角由参考图在渲染阶段注入，场景图不得自带人物"
                            % (label, len(hi), _CONF, [round(c, 2) for c in hi]))
    except Exception as e:
        problems.append("%s 人物检测失败：%s" % (label, e))
    return problems, info


def audit_all(root, prompt_files=None):
    """全量：遍历场景规格，按 figure_policy 验设计提示词（若有）与最终场景图。"""
    problems, infos = [], []
    specs_dir = os.path.join(root, "assets", "场景规格")
    specs = sorted(glob.glob(os.path.join(specs_dir, "*.json")))
    if not specs:
        return ["assets/场景规格/ 无规格文件"], infos
    # 提示词文件（可选）：拼起来按场景分段扫人物词
    prompt_text = ""
    for pf in prompt_files or []:
        if os.path.isfile(pf):
            prompt_text += open(pf, encoding="utf-8").read() + "\n"
    for sp in specs:
        try:
            d = json.load(open(sp, encoding="utf-8"))
        except Exception as e:
            problems.append("场景规格 %s 读取失败：%s" % (os.path.basename(sp), e))
            continue
        policy = d.get("figure_policy", "no_figure")  # 缺省按空场景（最严）
        title = d.get("scene_id") or d.get("title") or os.path.basename(sp)
        rel = d.get("image") or ""
        img = rel if os.path.isabs(rel) else os.path.join(root, rel)
        p, info = audit_image(img, policy, title)
        problems += p
        info["scene"] = title
        infos.append(info)
    if prompt_text:
        problems += audit_prompt(prompt_text, "no_figure", "场景图设计提示词")
    return problems, infos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--prompt-files", nargs="*", default=[])
    ap.add_argument("--check-model", action="store_true")
    a = ap.parse_args()
    if a.check_model:
        m, err = _load_model()
        print("[人物检测模型] OK" if m else "[人物检测模型] 不可用：%s" % err)
        sys.exit(0 if m else 2)
    problems, infos = audit_all(os.path.abspath(a.root), a.prompt_files)
    for i in infos:
        print("  场景「%s」 policy=%s 检出人物=%d conf=%s" %
              (i.get("scene"), i.get("policy"), i.get("persons"), i.get("confs")))
    if problems:
        print("[场景图人物门禁] 未通过（%d 项）：" % len(problems), file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        sys.exit(1)
    print("[场景图人物门禁] 通过：%d 个 no_figure 场景均为纯空镜" % len(infos))
    sys.exit(0)


if __name__ == "__main__":
    main()
