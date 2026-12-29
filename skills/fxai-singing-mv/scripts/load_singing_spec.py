#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""演唱式 MV 规范加载器（程序化加载，替代翻 md 手册）。

14 册规范全文内置于 singing_spec_data.py（程序唯一真相源），本加载器是对外唯一出口：
- 输出规范全文：      python load_singing_spec.py 01 02
- 列全部键与指纹：    python load_singing_spec.py --list
- 写/验加载凭据：     --stamp <键> <项目根> / --check-stamp <键> <项目根>

任务链节点 spec 字段用本命令声明须读的规范；chain_run 执行当场输出该命令，
执行者跑命令取规范全文，不再翻 md。程序已实现的判据不进 spec、手册不复述。

用法：
  python load_singing_spec.py 01 10          # 输出规范 01、10 全文
  python load_singing_spec.py --list         # 列全部规范键与指纹
  python load_singing_spec.py --stamp 10 <项目>
  python load_singing_spec.py --check-stamp 10 <项目>
退出码：0 成功 / 1 凭据或参数失败 / 2 用法错。
"""
import argparse
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from singing_spec_data import SPEC

LABELS = {
    "01": "提交与节点",
    "02": "三种模式",
    "03": "分段与字幕",
    "04": "配置与归档",
    "05": "生产标准",
    "06": "安装与分发",
    "07": "双人对唱",
    "08": "音乐生成-Yue2",
    "09": "音乐生成-MiniMaxMusic3",
    "10": "提示词写作规范",
    "11": "多语种双语显示规范",
    "12": "间奏段写法实例",
    "13": "音乐生成前交接规范",
    "14": "音乐生成-ACE",
}


def available():
    return sorted(SPEC.keys())


def get(key):
    if key not in SPEC:
        raise RuntimeError("规范键 %r 不在 singing_spec_data.SPEC（可用 %s）"
                           % (key, " / ".join(available())))
    return SPEC[key]


def get_many(*keys):
    return "\n\n".join(get(k) for k in keys)


def fingerprint(key):
    return hashlib.sha256(get(key).encode("utf-8")).hexdigest()[:16]


def print_specs(keys):
    print("=" * 68)
    print("[演唱式 MV 规范] 入口先读规范（每次执行从程序加载，读完再设计/校验）")
    for k in keys:
        text = get(k)
        print("\n" + "-" * 68)
        print("【规范·%s】(程序内置·键%s·指纹%s)" % (LABELS.get(k, k), k, fingerprint(k)))
        print("-" * 68)
        print(text.rstrip())
    print("=" * 68 + "\n")


def _stamp_path(key, project):
    return os.path.join(project, ".workbuddy", "singing-spec-loaded-%s.json" % key)


def cmd_stamp(key, project):
    text = get(key)
    path = _stamp_path(key, project)
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    payload = {
        "key": key, "label": LABELS.get(key, ""), "fingerprint": fingerprint(key),
        "source": "fxai-singing-mv/scripts/load_singing_spec.py",
    }
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print("已写入规范加载凭据：" + path)
    return 0


def cmd_check_stamp(key, project):
    path = _stamp_path(key, project)
    if not os.path.isfile(path):
        print("FAIL 缺少规范加载凭据：%s —— 本环节开工必须先跑 --stamp" % path, file=sys.stderr)
        return 1
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print("FAIL 凭据不可解析：%s" % exc, file=sys.stderr)
        return 1
    want = fingerprint(key)
    if data.get("fingerprint") != want:
        print("FAIL 规范指纹不一致（需重跑 --stamp）：凭据 %s / 当前 %s"
              % (data.get("fingerprint"), want), file=sys.stderr)
        return 1
    print("PASS 规范 %s（%s）已加载，指纹 %s" % (key, LABELS.get(key, ""), want))
    return 0


def main():
    p = argparse.ArgumentParser(description="演唱式 MV 规范加载器（程序化，替代翻手册）")
    p.add_argument("keys", nargs="*", help="要输出的规范键，如 01 10")
    p.add_argument("--list", action="store_true")
    p.add_argument("--stamp", nargs=2, metavar=("KEY", "项目根"))
    p.add_argument("--check-stamp", nargs=2, metavar=("KEY", "项目根"))
    a = p.parse_args()
    if a.list:
        for k in available():
            print("%s  %-22s 指纹 %s" % (k, LABELS.get(k, ""), fingerprint(k)))
        return 0
    if a.stamp:
        return cmd_stamp(a.stamp[0], a.stamp[1])
    if a.check_stamp:
        return cmd_check_stamp(a.check_stamp[0], a.check_stamp[1])
    if not a.keys:
        p.print_help()
        return 2
    print("===== 演唱式 MV 规范已加载 · %s =====" % " + ".join(a.keys))
    print("（本输出即规范全文，直接消费，不必再翻手册）\n")
    print_specs(a.keys)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
