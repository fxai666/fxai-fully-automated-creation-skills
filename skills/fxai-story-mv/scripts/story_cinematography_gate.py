#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""摄影指导门禁：转调 AI军团 引擎，判据真相源在 fxai-ai-legion/data/roles/摄影指导.json。

用法：python story_cinematography_gate.py <项目目录>
退出码 0=通过、1=错误必须改、2=项目或档案错误。只读产物，不改任何文件。
"""
import os
import sys
import importlib.util as _iu

HERE = os.path.dirname(os.path.abspath(__file__))


def _engine_path():
    d = HERE
    for _ in range(6):
        c = os.path.join(d, "fxai-ai-legion", "scripts", "role_audit.py")
        if os.path.isfile(c):
            return c
        d = os.path.dirname(d)
    raise RuntimeError("未找到 fxai-ai-legion/scripts/role_audit.py")


def main():
    project = None
    for arg in sys.argv[1:]:
        if not arg.startswith("-"):
            project = arg
    if not project or not os.path.isdir(project):
        print("用法：story_cinematography_gate.py <项目目录>", file=sys.stderr)
        return 2
    engine = _engine_path()
    spec = _iu.spec_from_file_location("role_audit", engine)
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.argv = [engine, project, "--role", "摄影指导"]
    return mod.main()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
