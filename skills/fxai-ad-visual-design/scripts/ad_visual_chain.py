import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ad_visual_data as D

_std = os.path.dirname(os.path.dirname(HERE))
if _std not in sys.path:
    sys.path.insert(0, os.path.join(_std, "fxai-standard", "scripts"))
import video_chain_naming as NAMING

SOUND_MODES = ("内置台词", "外置配音", "内置解说")
VOICEOVER_CHARS_PER_SECOND = 5.6
SOUND_MODE_ALIASES = {
    "角色台词": "内置台词", "镜内台词": "内置台词", "画内台词": "内置台词",
    "外置语音": "外置配音", "外置旁白": "外置配音",
    "内置旁白": "内置解说", "内置配音": "内置解说", "内置画外音": "内置解说",
    "内置台词/画外音": "内置解说", "画外音": "内置解说", "旁白": "内置解说",
}


def normalize_sound_mode(value):
    v = str(value or "").strip()
    return SOUND_MODE_ALIASES.get(v, v if v in SOUND_MODES else "")


def _q(s):
    return '"%s"' % str(s).replace("\\", "/")


def resolve_sound_mode(project):
    root = os.path.abspath(project)
    making = os.path.join(root, "制作.json")
    if os.path.isfile(making):
        try:
            import json
            d = json.load(open(making, encoding="utf-8"))
            explicit = normalize_sound_mode(d.get("sound_mode"))
            if explicit:
                return explicit
        except Exception:
            pass
    voice = os.path.join(root, "配音时间码.json")
    if os.path.isfile(voice):
        try:
            import json
            d = json.load(open(voice, encoding="utf-8"))
            if d.get("voice_route"):
                return "外置配音"
        except Exception:
            pass
    if os.path.isfile(making):
        try:
            import json
            d = json.load(open(making, encoding="utf-8"))
            if d.get("voice") or d.get("narrative_mode") == "解说式":
                return "内置解说"
        except Exception:
            pass
    chain = os.path.join(root, "任务链.json")
    if os.path.isfile(chain):
        try:
            import json
            d = json.load(open(chain, encoding="utf-8"))
            explicit = normalize_sound_mode(d.get("sound_mode") or d.get("expression"))
            if explicit:
                return explicit
        except Exception:
            pass
    return "内置解说"


def node(width, height, style="ensemble", ratio="landscape"):
    script = os.path.join(HERE, "ad_visual_design.py")
    feed = os.path.join(HERE, "ad_visual_feed.py")
    cover = D.cover_name(int(width), int(height), ratio)
    py = _q(sys.executable.replace("\\", "/"))
    return {
        "id": NAMING.standard("ad_visual")["id"],
        "name": NAMING.standard("ad_visual")["name"],
        "source": "generate",
        "role": "视觉设计师",
        "run": "%s %s . --style %s --ratio %s" % (py, _q(script), style, ratio),
        "outputs": [cover],
        "spec": [
            "fxai-ad-visual-design/scripts/load_ad_visual_spec.py 01",
            "fxai-ad-visual-design/scripts/load_ad_visual_spec.py 02",
            "fxai-ad-visual-design/scripts/load_ad_visual_spec.py 03",
        ],
        "feeds": [{
            "layer": "ad_visual_feed", "stage": "supply", "role": "视觉设计师",
            "when": "广告视觉设计前必读：读取项目角色库、品牌信息、母版与封面规格供料包",
            "读取命令": "%s %s . --json" % (py, _q(feed)),
        }],
        "gate": "%s %s . --check" % (py, _q(script)),
    }
