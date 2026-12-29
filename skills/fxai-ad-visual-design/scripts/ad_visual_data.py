import os
import sys

SKILLS_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

POSTER_DIR = os.path.join(SKILLS_ROOT, "fxai-poster")
SCENE_DIR = os.path.join(SKILLS_ROOT, "fxai-scene-gen")
COMMON_DIR = os.path.join(SKILLS_ROOT, "fxai-common")
STANDARD_DIR = os.path.join(SKILLS_ROOT, "fxai-standard")
if STANDARD_DIR not in sys.path:
    sys.path.insert(0, STANDARD_DIR)
import video_chain_naming as NAMING

QC_PY = os.path.join(POSTER_DIR, "qc.py")
AIGC_MARK_PY = os.path.join(COMMON_DIR, "aigc_mark.py")

FONTS = {
    "title": ["SmileySans-Oblique.otf", "Smiley Sans", "得意黑", "LXGWWenKai-Medium.ttf"],
    "body": ["Noto Sans SC Bold (TrueType).otf", "Noto Sans SC (TrueType).otf", "Noto Sans SC",
             "LXGWWenKai-Regular.ttf"],
}
FONT_DIRS = ["C:/Windows/Fonts", os.path.join(COMMON_DIR, "fonts")]

STYLES = {
    "ensemble": {
        "label": "群像合影",
        "framing": "中景到大中景商业广告合影，平视机位，主角居中靠前，其余角色左右对称分两排形成半环，肩线错落，每人面部完整受光且清晰可见",
        "gaze": "全体视线朝向镜头或向中心主角汇聚，表情松弛微笑、情绪统一",
        "light": "主光从镜头斜上方四十五度打亮面部，暖白轮廓光勾出肩线与发梢，背景压暗一档突出人物",
        "depth": "f/2.8 级浅景深，人物锐利，背景柔化",
        "whitespace": "人物整体下沉、头顶落在画面高度 38% 以下，画面顶部留出连续空区承载主标题，留白区占画面高度约 30%",
    },
    "duo": {
        "label": "双人呼应",
        "framing": "中景双人合影，平视机位，两人身体微转相对，手部或视线在画面中心形成连接",
        "gaze": "视线朝向镜头或彼此相望，表情含蓄放松",
        "light": "主光从镜头斜上方四十五度打亮面部，轮廓光勾出两人肩线",
        "depth": "f/2.8 级浅景深，人物锐利，背景柔化",
        "whitespace": "画面左侧留出连续空区承载主标题，留白区占画面宽度约四分之一",
    },
    "hero": {
        "label": "主角特写",
        "framing": "中近景单人肖像，平视机位，主角占画面右侧三分之二，身体微转朝向镜头",
        "gaze": "视线朝向镜头，表情笃定温和",
        "light": "主光从镜头斜上方四十五度打亮面部，轮廓光勾出发梢与肩线",
        "depth": "f/2.8 级浅景深，人物锐利，背景柔化",
        "whitespace": "画面左侧留出连续空区承载主标题与品牌信息，留白区占画面宽度约三分之一",
    },
    "keyframe": {
        "label": "剧情高光",
        "framing": "中景剧情定格，平视机位，人物动作停在因果成立的瞬间，前后景分层",
        "gaze": "视线朝向剧情对象，表情克制而有张力",
        "light": "主光从镜头斜上方四十五度打亮面部，轮廓光勾出肩线，背景压暗一档",
        "depth": "f/2.8 级浅景深，人物锐利，背景柔化",
        "whitespace": "人物整体下沉、头顶落在画面高度 38% 以下，画面顶部留出连续空区承载主标题，留白区占画面高度约 30%",
    },
}

PALETTES = {
    "治愈奇幻": {"main": "暖金 + 深蓝紫", "accent": "象牙白", "rim": "暖白轮廓光", "bar": "#D9B36C", "ink": "#F7F2E8"},
    "高级质感": {"main": "墨黑 + 香槟金", "accent": "石灰灰", "rim": "侧逆光", "bar": "#C9A86A", "ink": "#F2EDE3"},
    "清新明亮": {"main": "奶油白 + 浅青", "accent": "蜜桃粉", "rim": "柔散射光", "bar": "#6BB7B0", "ink": "#1E2B32"},
    "科幻冷调": {"main": "深空蓝 + 青绿", "accent": "银白", "rim": "冷边缘光", "bar": "#62D5E8", "ink": "#EDF7FB"},
}

RATIO_SPECS = {
    "landscape": {"key": "horiz_16x9", "kind": "video_cover_h", "suffix": ""},
    "square": {"key": "square_1x1", "kind": "social_square", "suffix": "_1080x1080"},
    "portrait": {"key": "vert_9x16", "kind": "video_cover", "suffix": "_720x1280"},
}

DEFAULT_REF_LIMIT = 8
DEFAULT_RATIO = "landscape"
SUPPORTED_STYLES = tuple(STYLES)
SUPPORTED_RATIOS = tuple(RATIO_SPECS)
HOOKS = ("反差反转", "身份标签")


def resolve_font(kind):
    for base in FONT_DIRS:
        for name in FONTS[kind]:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
    raise RuntimeError("找不到白名单字体：" + kind)


def size_for(ratio, video_size):
    vw, vh = int(video_size[0]), int(video_size[1])
    if ratio == "landscape":
        return vw, vh
    if ratio == "square":
        return 1080, 1080
    if ratio == "portrait":
        return 720, 1280
    raise ValueError("未知比例：" + ratio)


def cover_name(width, height, ratio):
    return NAMING.cover_image(width, height)
