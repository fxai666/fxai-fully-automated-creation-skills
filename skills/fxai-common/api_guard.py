#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""服务端接口唯一出口判据：统一信源。

服务端请求只经 comfy_client.py 与 fxai_common.py 的封装方法发起；
禁止 ComfyUI 原生默认接口与直连 HTTP 调用。
"""
import ast
import io
import os
import re
import sys
import tokenize

ALLOWED_MODULES = frozenset(("comfy_client.py", "fxai_common.py", "api_guard.py",
                             "check_standard.py", "check_project_clean.py"))

ALLOWED_SCOPES = frozenset((
    "fxai-workflow/comfy_client.py",
    "fxai-common/fxai_common.py",
    "fxai-common/api_guard.py",
    "fxai-standard/check_standard.py",
    "fxai-standard/check_project_clean.py",
    "fxai-standard/check_gpu_gate.py",
    "fxai-comfyui-watcher/comfy_watch.py",
    "fxai-short-drama/drama_pipeline.py",
    "fxai-video-relay-frame/relay_frame.py",
    "fxai-workflow/shot_query.py",
    "fxai-xiangongyun-deploy/xgy_api.py",
))

CUSTOM_PREFIX = "/fxai/"

NATIVE_URL = re.compile(
    r"^(?:https?://[^/\s\"']+)?/"
    r"(?:view\s*\?|prompt(?:\?|/|$)|history(?:\?|/|$)|queue(?:\?|/|$)|"
    r"object_info(?:\?|/|$)|system_stats(?:\?|/|$)|upload/image(?:\?|/|$)|"
    r"input/|output/)",
    re.I,
)

DIRECT_HTTP = re.compile(
    r"\b(?:urllib\.request\.urlopen|requests\.(?:get|post|put|delete|request)|"
    r"httpx\.(?:get|post|put|delete|request))\s*\("
)

COMFY_HOST = re.compile(r"COMFY|comfyui|comfy_url|8188|_OPENER\.open", re.I)


def _docstring_lines(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if not body:
                continue
            first = body[0]
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                end = getattr(first, "end_lineno", first.lineno) or first.lineno
                out.update(range(first.lineno, end + 1))
    return out


def _string_lines(code):
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(code).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return []
    out = []
    for tok in tokens:
        if tok.type != tokenize.STRING:
            continue
        raw = tok.string
        try:
            val = ast.literal_eval(raw)
        except Exception:
            val = raw
        if not isinstance(val, str):
            continue
        if NATIVE_URL.match(val.strip()):
            out.append((tok.start[0], val.strip()[:80]))
    return out


def _scope_key(path):
    parts = os.path.abspath(str(path or "")).replace("\\", "/").split("/")
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].startswith("fxai-"):
            return parts[i] + "/" + parts[-1]
    return ""


def audit_code(path, code):
    name = os.path.basename(str(path or ""))
    scope = _scope_key(path)
    if scope in ALLOWED_SCOPES or (not scope and name in ALLOWED_MODULES):
        return []
    code = code or ""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        tree = None
    skip = _docstring_lines(tree) if tree is not None else set()
    bad = []
    for lineno, val in _string_lines(code):
        if lineno in skip:
            continue
        bad.append("%s:%d 原生接口 %s → 改用封装方法" % (name, lineno, val))
    for i, line in enumerate(code.splitlines(), 1):
        if i in skip:
            continue
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if DIRECT_HTTP.search(s) and (COMFY_HOST.search(s) or NATIVE_URL.search(s)):
            bad.append("%s:%d 直连请求 → 改用封装方法" % (name, i))
    return sorted(set(bad), key=lambda x: int(x.split(":")[1].split(" ")[0]))


def audit_text(text, label="执行代码"):
    return audit_code(label, text)


def audit_project(project):
    bad = []
    root = os.path.abspath(project)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".workbuddy", "__pycache__", ".git")]
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            p = os.path.join(dirpath, fn)
            try:
                with open(p, encoding="utf-8") as f:
                    code = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            bad += audit_code(p, code)
    return bad


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else "."
    bad = audit_project(project)
    if bad:
        print("[接口唯一出口] 未通过（%d 项）：" % len(bad))
        for x in bad:
            print("  - " + x)
        return 1
    print("[接口唯一出口] 通过：服务端请求只经封装方法")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
