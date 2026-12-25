# -*- coding: utf-8 -*-
"""公众号产线的程序化规则数据（程序即规范，不读 MD 手册）。

原 references 里的固定口径/判据固化在这里；规则改动只改本文件，全局生效。
调用方一律 import 本模块取数，不读任何 MD 规则册。
"""
import os

SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 素材来源环节核定的「发仙宫云版本」字段。判断双版只看这条核定，不看本机服务器配置。
XGY_MATERIAL_KEY = "仙宫云版本"


def xgy_approved(src):
    """公众号文章必然走仙宫云版本 → 强制双版。

    程序级别固化：公众号产线一律执行仙宫云那套程序环节（开场白/胶囊/福利块/邀请码 +
    平台版删净），不再有「未命中→单版」分支，也不再读素材核定字段做判定。
    """
    return True

# 固定文案（对应原 writing_materials.py + 仙宫云双版本模板硬口径）
OPENING_GZH = "给仙友们开讲啦——不整虚的，接着分享AI知识及实操经验。欢迎大伙儿在仙宫云选择凤希AI全自动创作镜像一起来学习与创作。"
NOTE_GZH = "说明一句：文中涉及的这些实操和内容，都是在凤希AI全自动化创作体系里自动跑出来的。"
NOTE_PLAT = "文中涉及的这些实操和内容，都是在一套全自动化创作体系里自动跑出来的。"
# 收束段身份句（公众号版固定，逐字照抄；与 writing_materials.py 的 identity_gzh 保持一致）
IDENTITY_GZH = "我既是在仙宫云上给大伙儿做镜像的作者，也是天天拿这套东西干活的开发者和深度使用者。觉得靠谱、自己用得上，就照着我为您准备好的镜像与视频教程开始学习与实操吧。"
PILL = "::pill 文末有仙友专属福利"
SIGN = "文章内容及图片皆由凤希AI生成"
INVITE_CODE = "9LWQ36"
TITLE_MAX = 32

# 正文 HTML 命名（程序即规范，不用 news.html / plat.html）
HTML_GZH = "公众号版.html"
HTML_PLAT = "平台版.html"

# 公众号版必备元素
GZH_REQUIRED = {
    "开场白固定句": OPENING_GZH,
    "固化素材句": NOTE_GZH,
    "身份句": IDENTITY_GZH,
    "胶囊": PILL,
    "福利块": "仙友专属福利",
    "邀请码": INVITE_CODE,
    "署名": SIGN,
    "入口-镜像广场": "镜像广场",
    "入口-24G": "24G",
}

# 平台版禁止元素（仙宫云营销一律删净）
PLAT_BANNED = [INVITE_CODE, "仙宫云", PILL, "仙友专属福利", "镜像广场"]

# 通用硬判据
BANNED_SELF_PRAISE = ["最强", "最好", "最全", "全网最低", "远低于官方", "行业第一", "第一品牌", "天下第一"]
BANNED_UPDATE_LOG = ["新增 7 个技能", "相对 V3.1", "这一版添了 7 个", "本次更新", "升级口径"]

# 第二人称：正文一律敬称「您」，不得出现裸「你」
SECOND_PERSON_BANNED = "你"

# 每节配图下限（正文章节数 → 图数）
MIN_FIG_PER_SECTION = 1
FIG_SIZE = (1152, 760)
COVER_SIZE = (1152, 512)


def required_for(kind):
    """返回该形态的必备元素字典。"""
    return dict(GZH_REQUIRED)


def title_ok(title):
    return 0 < len(title) <= TITLE_MAX
