# -*- coding: utf-8 -*-
"""从已有四视图裁出右侧三视图（正/侧/背），上传为服务端 avatar/<name>.png 作下一阶段参考图。

用途：四视图左格「锚脸特写」照参考图原样出，参考图里的现代物（眼镜等）靠 prompt 挡不住；
右侧三格才是按提示词生成的干净造型。同一人物跨年龄阶段（时间线叙事）出下一阶段时，
拿上一阶段四视图裁出的右侧三视图当参考图，即可绕开左格脏造型、锁住同一张脸与干净发型。

用法：
  python crop_threeview_ref.py <四视图.png> --name 001_clean [--out <本地保存目录>] [--no-upload]
输出：裁出的三视图本地路径 + 服务端相对路径（avatar/<name>.png）。
"""
import os
import sys
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
_WF = os.path.join(_HERE, "..", "fxai-workflow")
for _p in (_HERE, _WF):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
from PIL import Image
import charview_qc as q
import comfy_client as C


def crop_threeview(src, out_dir=None, pad=30):
    img = q._imread(src)
    blocks = q.split_blocks(img)
    if len(blocks) < 4:
        raise ValueError("四视图分块数 %d < 4，无法裁出右侧三视图：%s" % (len(blocks), src))
    body = blocks[1:4]
    h, w = img.shape[0], img.shape[1]
    x0 = max(0, min(b["x0"] for b in body) - pad * 2)
    x1 = min(w, max(b["x1"] for b in body) + pad * 2)
    y0 = max(0, min(b["y0"] for b in body) - pad)
    y1 = min(h, max(b["y1"] for b in body) + pad)
    crop = Image.fromarray(np.ascontiguousarray(img[y0:y1, x0:x1][:, :, ::-1]))
    stem = os.path.splitext(os.path.basename(src))[0]
    out_dir = out_dir or os.path.dirname(os.path.abspath(src))
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, stem + "_3view.png")
    crop.save(dst)
    return dst, crop.size


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--name", required=True, help="上传到服务端 avatar/ 下的文件名（不含扩展名）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    dst, size = crop_threeview(a.src, a.out)
    print("[裁三视图] %s -> %s %s" % (a.src, dst, size))
    if a.no_upload:
        return
    fn = C.upload_image(dst, subdir="avatar", filename=a.name + ".png", overwrite=True)
    rel = "avatar/%s" % fn
    print("[上传] 服务端参考图 = %s" % rel)


if __name__ == "__main__":
    main()
