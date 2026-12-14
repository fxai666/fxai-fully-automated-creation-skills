# -*- coding: utf-8 -*-
import os
import subprocess
import sys

GZH = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(GZH))
POSTER = os.path.join(SKILLS, "fxai-poster", "qc.py")
LOCAL = os.path.join(SKILLS, "fxai-local-server", "scripts", "preview.py")
PORT = 8765
TITLE_MAX = 32


def check_title(root):
    md = os.path.join(root, "doc", "正文.md")
    if not os.path.exists(md):
        md = os.path.join(root, "正文.md")
    title = ""
    with open(md, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# "):
                title = line[2:].strip()
                break
    n = len(title)
    print("标题校验：%d / %d 字符 · %s" % (n, TITLE_MAX, title), flush=True)
    if n > TITLE_MAX:
        sys.exit("标题超长：%d 字符，上限 %d，流水线拒交" % (n, TITLE_MAX))


def run(cmd, cwd=None):
    print("\n>>> " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        sys.exit("流水线中断，退出码 %d" % r.returncode)


def main():
    if len(sys.argv) < 2:
        sys.exit("用法: python pipeline.py <项目目录> [preview]")
    root = os.path.abspath(os.path.expanduser(sys.argv[1]))
    mode = sys.argv[2] if len(sys.argv) > 2 else "all"
    image = os.path.join(root, "image")

    check_title(root)

    if mode == "preview":
        run([sys.executable, LOCAL, root, str(PORT)])
        return

    figs = os.path.join(root, "_tmp", "make_figs.py")
    if os.path.exists(figs):
        run([sys.executable, figs])

    cover_title = os.environ.get("FXAI_COVER_TITLE", "全自动化创作|欢迎加入")
    cover_sub = os.environ.get("FXAI_COVER_SUB", "智能体 + 技能包 + 算力")
    run([sys.executable, os.path.join(GZH, "make_cover.py"),
         "--title", cover_title, "--subtitle", cover_sub, "--out", image])
    run([sys.executable, os.path.join(GZH, "export_figures.py"), "--dir", image])

    for name in sorted(f[:-4] for f in os.listdir(image)
                       if f.startswith("fig") and f.endswith(".png")):
        run([sys.executable, POSTER, "post", "--img", os.path.join(image, name + ".png")])

    run([sys.executable, LOCAL, root, str(PORT)])


if __name__ == "__main__":
    main()
