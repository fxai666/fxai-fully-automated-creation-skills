# -*- coding: utf-8 -*-
"""公众号写作 · 固化素材文本（程序即规则，素材写在程序里）。

通用固定文案写死在本程序的 MATERIALS 里——不靠记忆、不靠文档、不靠外部文件。
任务链开工第一步（gate.py norm）调本程序读取并返回给写稿方，写稿方照抄进正文；
门禁再校验正文确实用了程序里的原句，保证「素材从程序出、正文与素材一致」。

命令
----
  python writing_materials.py briefing        🔴 每次写稿开工第一步必跑：素材读出来返回给模型，输出带进对话，据此写稿
  python writing_materials.py all            吐出全部素材（带 key）
  python writing_materials.py get <key>      取单条素材原文
  python writing_materials.py keys          只列 key
  python writing_materials.py check <正文> <key>  校验正文是否含素材原句（给 gate.py 用，缺则退出 1）

新增素材：往 MATERIALS 加一条即可。两版分开的用 <key>_gzh / <key>_plat。
"""
import sys

# 固化素材文本（改这里＝改全局，所有文章开工都从这里读）
MATERIALS = {
    # 开场白第一句（公众号版固定、逐字照抄；平台版整句删，只有第二句「今天只聊一件事」按主题现写）。
    "opening_gzh": "给仙友们开讲啦——不整虚的，接着分享AI知识及实操经验。欢迎大伙儿在仙宫云选择凤希AI全自动创作镜像一起来学习与创作。",
    # 体系说明句：点明文中实操都在自家全自动化创作体系里跑出来。
    # 公众号版可点名品牌；平台版去品牌，只说「一套全自动化创作体系」。
    "system_note_gzh": "说明一句：文中涉及的这些实操和内容，都是在凤希AI全自动化创作体系里自动跑出来的。",
    "system_note_plat": "说明一句：文中涉及的这些实操和内容，都是在一套全自动化创作体系里自动跑出来的。",
    # 收束段身份句：公众号版固定、逐字照抄（含「仙宫云/镜像」，平台版删净不带此句）。
    # 合并成一段两句：先亮身份，紧接着落点，不再另起引导语。
    "identity_gzh": "我既是在仙宫云上给大伙儿做镜像的作者，也是天天拿这套东西干活的开发者和深度使用者。觉得靠谱、自己用得上，就照着我为您准备好的镜像与视频教程开始学习与实操吧。",
}


def _out(s):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(s)


def cmd_all():
    _out("=== 公众号写作固化素材（开工第一步读取，原样取用）===")
    for k, v in MATERIALS.items():
        _out("[%s]\n%s" % (k, v))
    _out("=== 以上素材写在程序内，正文须与原文一致 ===")


def cmd_briefing():
    """开工简报：把固化素材读出来返回给模型，输出作为对话的一部分带进写稿上下文。"""
    _out("【开工素材简报 · 写稿第一步必读】")
    _out("以下是固化素材，写稿时原样带进正文对应位置：")
    for k, v in MATERIALS.items():
        _out("- [%s] %s" % (k, v))
    _out("【简报结束 · 以上即为本次写稿须用的固化素材】")


def cmd_get(key):
    if key not in MATERIALS:
        _out("没有这个素材 key：%s" % key)
        sys.exit(1)
    _out(MATERIALS[key])


def cmd_keys():
    for k in MATERIALS:
        _out(k)


def cmd_check(path, key):
    if key not in MATERIALS:
        _out("没有这个素材 key：%s" % key)
        sys.exit(1)
    try:
        text = open(path, encoding="utf-8").read()
    except Exception as e:
        _out("读正文失败：%s" % e)
        sys.exit(1)
    if MATERIALS[key] not in text:
        _out("缺固化素材 [%s]，正文须原样含这句：\n%s" % (key, MATERIALS[key]))
        sys.exit(1)
    _out("√ 固化素材 [%s] 已在正文中" % key)


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg == "briefing":
        cmd_briefing()
    elif arg == "all":
        cmd_all()
    elif arg == "get" and len(sys.argv) > 2:
        cmd_get(sys.argv[2])
    elif arg == "keys":
        cmd_keys()
    elif arg == "check" and len(sys.argv) > 3:
        cmd_check(sys.argv[2], sys.argv[3])
    else:
        _out(__doc__)
