# -*- coding: utf-8 -*-
"""对外渠道码 · 单一真源（推广码 / 邀请码变了只改这一处）。

各技能一律 import 本模块取值，源头只此一处：
  · WorkBuddy 推广下载链接  WB_DOWNLOAD（打包器 --download 默认值、README、安装说明）
  · 仙宫云邀请码与两条链接  XGY_INVITE_CODE / XGY_REG_URL / XGY_IMAGE_URL
    （仙宫云部署、公众号产线、环境配置文档）

文档与仓库说明里的码由门禁统一校验：
  python fxai-share-skill-package/scripts/publish_docs_gate.py <目录...> [--fix]
改码流程：改本文件两处码 → 对技能源与发布仓库分别跑 gate --fix → 复检 0 不一致即通过。
"""
WB_INVITE_CODE = "y6c1aqy0oaolg62"
WB_DOWNLOAD = "https://www.workbuddy.cn/events/invitee/?inviteCode=" + WB_INVITE_CODE

XGY_INVITE_CODE = "9LWQ36"
XGY_IMAGE_ID = "9463d4ca-2f86-45cf-b0a3-a81ba6f3b27c"
XGY_REG_URL = "https://www.xiangongyun.com/register/" + XGY_INVITE_CODE
XGY_IMAGE_URL = "https://www.xiangongyun.com/image/detail/%s?r=%s" % (
    XGY_IMAGE_ID, XGY_INVITE_CODE)
