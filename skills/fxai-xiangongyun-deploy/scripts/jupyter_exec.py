# -*- coding: utf-8 -*-
"""通过 Jupyter kernel 在云端执行 shell 命令（SSH 被网关 RST 时的备用通道）。

SSH 报 kex_exchange_identification: Connection reset by peer 但 API/Jupyter 健康时，
用这个脚本走 Jupyter 的 python3 kernel + websocket 执行任意 shell 命令。

凭证自动从 secrets/xianggongyun.json 读 jupyter_token（先用 xgy_api.get_instance 拿）。

用法：
    python jupyter_exec.py run <instance_id> '<shell 命令>'
    python jupyter_exec.py run <instance_id> --file <本地脚本.py>   # 上传脚本内容作为 python 执行
    python jupyter_exec.py token <instance_id>   # 打印 jupyter_token / url
"""
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

# 关代理
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(k, None)
os.environ["NO_PROXY"] = "*"

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def opener():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=CTX),
    )


def get_creds(iid):
    """从 xgy_api.get_instance 拿 jupyter_token / jupyter_url；api_token 从 secrets 读。"""
    here = os.path.dirname(os.path.abspath(__file__))
    # 找项目 secrets/xianggongyun.json（skill scripts 在 ~/.workbuddy/skills/.../scripts）
    tok = None
    roots = [os.environ.get("XGY_WORKSPACE", ""), os.environ.get("FXAI_WORKSPACE", "")]
    gpath = os.path.expanduser("~/.workbuddy/fxai_global.json")
    if os.path.isfile(gpath):
        try:
            g = json.load(open(gpath, encoding="utf-8"))
            sp = g.get("xgy_secrets") or ""
            if sp:
                roots.append(os.path.dirname(os.path.dirname(sp)))
            pr = (g.get("projects") or {}).get("root") or ""
            if pr:
                roots.append(os.path.join(pr, "仙宫云"))
        except (OSError, ValueError):
            pass
    for root in roots:
        p = os.path.join(root, "secrets", "xianggongyun.json") if root else ""
        if p and os.path.isfile(p):
            cfg = json.load(open(p, encoding="utf-8"))
            tok = (cfg.get(iid) or cfg.get("default") or {}).get("api_token")
            if tok:
                break
    if not tok:
        tok = os.environ.get("XGY_API_TOKEN")
    if not tok:
        raise SystemExit("找不到 api_token：设 XGY_WORKSPACE 或 XGY_API_TOKEN")
    import importlib.util
    spec = importlib.util.spec_from_file_location("xgy_api", os.path.join(here, "xgy_api.py"))
    x = importlib.util.module_from_spec(spec); spec.loader.exec_module(x)
    d = x.get_instance(tok, iid)
    data = (d.get("data") or {})
    if isinstance(data, list):
        data = data[0] if data else {}
    return data["jupyter_token"], data["jupyter_url"]


class KernelExec:
    def __init__(self, base, token):
        import websocket
        self.base, self.token = base.rstrip("/"), token
        self.op = opener()
        self.ws = None
        self.msg_id = 0

    def _api(self, path, method="GET", body=None):
        url = self.base + path + ("&" if "?" in path else "?") + "token=" + self.token
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        with self.op.open(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "replace")
        return json.loads(raw) if raw.strip() else None

    def start(self):
        import websocket as _ws
        k = self._api("/api/kernels", "POST", {"name": "python3"})
        self.kid = k["id"]
        ws_url = self.base.replace("https://", "wss://").replace("http://", "ws://")
        ws_url += "/api/kernels/%s/channels?token=%s" % (self.kid, self.token)
        self.ws = _ws.create_connection(ws_url, timeout=180, sslopt={"cert_reqs": ssl.CERT_NONE})
        return self.kid

    def _send(self, msg_type, content):
        self.msg_id += 1
        mid = "jx-%d" % self.msg_id
        msg = {
            "header": {"msg_id": mid, "username": "xgy", "session": "jx-session",
                       "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "msg_type": msg_type, "version": "5.3"},
            "parent_header": {}, "metadata": {}, "content": content, "channel": "shell",
        }
        self.ws.send(json.dumps(msg))
        return mid

    def execute(self, code, timeout=300):
        """执行 python code，返回 (stdout, result_repr, error)。"""
        mid = self._send("execute_request", {
            "code": code, "silent": False, "store_history": True,
            "user_expressions": {}, "allow_stdin": False, "stop_on_error": True,
        })
        stdout_lines, errors, result = [], [], None
        deadline = time.time() + timeout
        got_idle = False
        while time.time() < deadline:
            try:
                raw = self.ws.recv()
            except Exception as e:
                errors.append("WS recv: %s" % e)
                break
            m = json.loads(raw)
            if m.get("parent_header", {}).get("msg_id") != mid:
                continue
            mt = m.get("msg_type")
            c = m.get("content", {})
            if mt == "stream":
                stdout_lines.append(c.get("text", ""))
            elif mt == "execute_result":
                result = c.get("data", {}).get("text/plain")
            elif mt == "display_data":
                stdout_lines.append(c.get("data", {}).get("text/plain", ""))
            elif mt == "error":
                errors.append("\n".join(c.get("traceback", []) or [c.get("evalue", "")]))
            elif mt == "status" and c.get("execution_state") == "idle":
                got_idle = True
                break
        if not got_idle:
            errors.append("TIMEOUT waiting for idle")
        return "".join(stdout_lines), result, "\n".join(errors)

    def stop(self):
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        try:
            self._api("/api/kernels/" + self.kid, "DELETE")
        except Exception:
            pass


def shell_payload(cmd):
    """把 shell 命令包成 python 子进程执行，输出 stdout+stderr+rc。"""
    # 用 base64 传命令避免引号地狱
    import base64
    b64 = base64.b64encode(cmd.encode("utf-8")).decode("ascii")
    return (
        "import base64,subprocess\n"
        "cmd=base64.b64decode('%s').decode('utf-8')\n"
        "r=subprocess.run(cmd,shell=True,executable='/bin/bash',capture_output=True,text=True,timeout=600)\n"
        "print('===STDOUT===')\nprint(r.stdout)\nprint('===STDERR===')\nprint(r.stderr)\nprint('===RC===',r.returncode)\n"
        % b64
    )


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    action, iid = sys.argv[1], sys.argv[2]
    token, url = get_creds(iid)
    if action == "token":
        print("TOKEN=" + token); print("URL=" + url); return
    if action == "run":
        if sys.argv[3] == "--file":
            code = open(sys.argv[4], encoding="utf-8").read()
        else:
            code = shell_payload(sys.argv[3])
        parts = urllib.parse.urlsplit(url)
        base = "%s://%s" % (parts.scheme, parts.netloc)
        ke = KernelExec(base, token)
        ke.start()
        try:
            out, res, err = ke.execute(code, timeout=660)
            print(out)
            if res:
                print("RESULT:", res)
            if err:
                print("ERROR:", err)
        finally:
            ke.stop()
        return
    print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main()
