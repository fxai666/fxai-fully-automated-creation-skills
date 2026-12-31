# -*- coding: utf-8 -*-
"""交付视频码率验收（兼容入口）：转交 fxai-common/bitrate_guard.py 按短边分档判定。

规格见 scripts/load_std_spec.py 12；档位表与判据在 fxai-common/video_encode.py。
用法：python -B video_bitrate.py <成片.mp4> [<成片2.mp4> ...] [--json]
退出码：0 通过 / 1 未过 / 2 参数或文件错误。
"""
import os
import sys

sys.dont_write_bytecode = True
_HERE = os.path.dirname(os.path.abspath(__file__))
_COMMON = os.path.normpath(os.path.join(_HERE, "..", "..", "fxai-common"))
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)

import bitrate_guard  # noqa: E402


if __name__ == "__main__":
    sys.exit(bitrate_guard.main(sys.argv[1:]))
