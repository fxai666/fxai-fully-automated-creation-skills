#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告片规范/模板加载器（程序化加载，替代翻 md 手册）。

规范与模板全文已按"自己的数据自己维护"拆成 specs/ 目录下 17 份独立数据文件
（规范 01..09 + 模板 8 个），每份自带 KEY / LABEL / TEXT。本加载器动态发现并
聚合这些文件，是唯一对外出口；对外接口与拆分前完全一致：
- 输出规范全文（键 01..09）：python load_ad_spec.py 01 02
- 输出模板全文：            python load_ad_spec.py --template 广告策划案
- 列全部键与指纹：          python load_ad_spec.py --list
- 写/验规范加载凭据：       --stamp <键|template:名> <项目根> / --check-stamp ...

任务链节点 spec 字段用加载命令声明须读的规范；chain_run 执行当场输出该命令，
执行者跑命令取规范全文，不再翻 md。

用法：
  python load_ad_spec.py                      # 帮助
  python load_ad_spec.py 01 07                # 输出规范 01、07 全文
  python load_ad_spec.py --list               # 列规范/模板键与指纹
  python load_ad_spec.py --template 口播稿    # 输出模板全文
  python load_ad_spec.py --stamp 03 <项目>    # 写加载凭据
  python load_ad_spec.py --check-stamp 03 <项目>  # 验加载凭据
退出码：0 成功 / 1 凭据或参数失败 / 2 用法错。
"""
import argparse
import hashlib
import importlib.util as _iu
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SPEC_DIR = os.path.join(SKILL_DIR, "specs")
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _scan():
    """扫描 specs/ 动态聚合：每份数据文件只维护自己那份，加载器不含任何规范正文。"""
    specs, templates, labels = {}, {}, {}
    if not os.path.isdir(SPEC_DIR):
        raise RuntimeError("规范数据目录不存在：%s" % SPEC_DIR)
    for i, fn in enumerate(sorted(os.listdir(SPEC_DIR))):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        s = _iu.spec_from_file_location("_adspec_%d" % i, os.path.join(SPEC_DIR, fn))
        m = _iu.module_from_spec(s)
        s.loader.exec_module(m)
        key = getattr(m, "KEY", None)
        text = getattr(m, "TEXT", None)
        if key is None or text is None:
            continue
        labels[key] = getattr(m, "LABEL", key)
        if key.startswith("template:"):
            templates[key.split(":", 1)[1]] = text
        else:
            specs[key] = text
    return specs, templates, labels


SPEC, TEMPLATES, LABELS = _scan()


def available_specs():
    return sorted(SPEC.keys())


def available_templates():
    return sorted(TEMPLATES.keys())


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键 %r 不在 specs/（可用 %s）"
                           % (key, " / ".join(available_specs())))
    return SPEC[key]


def get_template(name):
    if name not in TEMPLATES:
        raise RuntimeError("模板 %r 不在 specs/（可用 %s）"
                           % (name, " / ".join(available_templates())))
    return TEMPLATES[name]


def label_of(key):
    if key.startswith("template:"):
        return key.split(":", 1)[1]
    return LABELS.get(key, key)


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def print_specs(keys):
    for k in keys:
        text = get(k)
        print("\n" + "-" * 68)
        print("【广告规范·%s】(程序内置·键%s·指纹%s)" % (label_of(k), k, fingerprint(text)))
        print("-" * 68)
        print(text.rstrip())
    print()


def print_template(name):
    text = get_template(name)
    print("【广告模板·%s】(程序内置·指纹%s)" % (name, fingerprint(text)))
    print("-" * 68)
    print(text.rstrip())


def _parse_token(token):
    """token: '03' 为规范；'template:口播稿' 为模板。返回 (kind, key, text, label)。"""
    if token.startswith("template:"):
        name = token.split(":", 1)[1]
        return "template", name, get_template(name), name
    return "spec", token, get(token), label_of(token)


def _stamp_path(token, project):
    safe = token.replace(":", "_").replace("/", "_")
    return os.path.join(project, ".workbuddy", "ad-spec-loaded-%s.json" % safe)


def cmd_stamp(token, project):
    kind, key, text, label = _parse_token(token)
    path = _stamp_path(token, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "token": token, "kind": kind, "label": label,
        "fingerprint": fingerprint(text),
        "source": "fxai-ad-video/scripts/load_ad_spec.py",
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(token, project):
    path = _stamp_path(token, project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    kind, key, text, label = _parse_token(token)
    want = fingerprint(text)
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (token, label, want))
    return 0


def main():
    p = argparse.ArgumentParser(description="广告片规范/模板加载器（程序化，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 01 07")
    p.add_argument("--list", action="store_true", help="列全部规范/模板键与指纹")
    p.add_argument("--template", help="输出指定模板全文（键名见 --list）")
    p.add_argument("--stamp", nargs=2, metavar=("TOKEN", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("TOKEN", "项目根"))
    a = p.parse_args()
    if a.list:
        print("== 规范（specs/ 逐份独立数据）==")
        for k in available_specs():
            print("%s  %-14s 指纹 %s" % (k, label_of(k), fingerprint(SPEC[k])))
        print("== 模板（specs/ 逐份独立数据）==")
        for k in available_templates():
            print("template:%s  指纹 %s" % (k, fingerprint(TEMPLATES[k])))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if a.template:
        print_template(a.template)
        return 0
    if not a.keys:
        p.print_help()
        return 2
    print("===== 广告规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print_specs(a.keys)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
