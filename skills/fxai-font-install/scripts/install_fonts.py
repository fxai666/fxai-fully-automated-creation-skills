import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILLS_ROOT = SKILL_DIR.parent
REGISTRY = SKILL_DIR / "data" / "fonts.json"
GLOBAL_CFG = Path.home() / ".workbuddy" / "fxai_global.json"


def load_registry():
    with open(REGISTRY, "r", encoding="utf-8") as f:
        return json.load(f)


def common_font_dir():
    return SKILLS_ROOT / "fxai-common" / "fonts"


def system_font_dir():
    if os.name == "nt":
        return Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for p in (Path.home() / ".fonts", Path("/usr/local/share/fonts")):
        if p.exists():
            return p
    return Path("/usr/share/fonts")


def cache_dir():
    return Path(os.environ.get("TEMP", "/tmp")) / "fxai-font-install-cache"


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_weights(reg, font_id=None):
    for font in reg["fonts"]:
        if font_id and font["id"] != font_id:
            continue
        for w in font["weights"]:
            yield font, w


def cmd_list(reg, args):
    print(f"{'字体':<14}{'字重':<10}{'协议':<14}{'版本':<10}{'文件'}")
    print("-" * 78)
    for font, w in iter_weights(reg, args.font):
        print(f"{font['name']:<14}{w['weight']:<10}{font['license']:<14}{font['version']:<10}{w['file']}")
    print(f"\n共 {sum(len(f['weights']) for f in reg['fonts'])} 个字体文件")


def download(url, dest, size_hint=""):
    if dest.exists() and dest.stat().st_size > 1024:
        print(f"  [缓存] {dest.name} ({dest.stat().st_size} bytes)")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  [下载] {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    tmp = dest.with_suffix(dest.suffix + ".part")
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=180, context=ctx) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    os.replace(tmp, dest)
    print(f"  [完成] {dest.name} ({dest.stat().st_size} bytes)")
    return dest


def verify_file(path, w):
    actual = sha256_of(path)
    expect = w.get("sha256", "")
    if not expect:
        print(f"  [校验] {path.name} sha256={actual}（清单未登记基准值，仅记录）")
        return True
    if actual == expect:
        print(f"  [校验] {path.name} OK")
        return True
    print(f"  [校验失败] {path.name} 期望 {expect} 实得 {actual}", file=sys.stderr)
    return False


def cmd_install(reg, args):
    cache = cache_dir()
    fontdir = Path(args.font_dir) if args.font_dir else common_font_dir()
    cache.mkdir(parents=True, exist_ok=True)
    fontdir.mkdir(parents=True, exist_ok=True)
    installed = []
    for font, w in iter_weights(reg, args.font):
        src = cache / w["file"]
        try:
            download(w["url"], src, w.get("size_hint", ""))
        except Exception as e:
            print(f"  [下载失败] {w['file']}: {e}", file=sys.stderr)
            if not args.force:
                continue
            raise
        if not verify_file(src, w) and not args.no_verify:
            print(f"  [跳过] {w['file']} 校验不通过", file=sys.stderr)
            continue
        target = fontdir / w["file"]
        if args.dry_run:
            print(f"  [预演] 将复制 {w['file']} -> {target}")
            continue
        try:
            shutil.copy2(src, target)
            print(f"  [安装] {target}")
            installed.append({"file": w["file"], "target": str(target), "sha256": sha256_of(src)})
        except PermissionError:
            print(f"  [权限不足] 需要管理员权限写入 {target}", file=sys.stderr)
            print(f"  [手动] 已将字体下载到 {src}，可手动复制到 {target}", file=sys.stderr)
    receipt = {
        "font_dir": str(fontdir),
        "cache_dir": str(cache),
        "installed": installed,
    }
    receipt_path = cache / "install_receipt.json"
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)
    print(f"\n回执：{receipt_path}（成功 {len(installed)} 个）")


def cmd_verify(reg, args):
    fontdir = Path(args.font_dir) if args.font_dir else common_font_dir()
    ok = 0
    for font, w in iter_weights(reg, args.font):
        p = fontdir / w["file"]
        if not p.exists():
            print(f"  [缺失] {p}")
            continue
        if verify_file(p, w):
            ok += 1
    print(f"\n已安装并通过校验：{ok} 个")


def cmd_urls(reg, args):
    for font, w in iter_weights(reg, args.font):
        print(w["url"])


def ensure_fonts(filenames, font_dir=None, auto_install=True):
    """公共接口：确保字体文件在字体库中，缺失则按清单下载安装。
    返回 {文件名: 绝对路径}；找不到清单项或安装失败时抛异常。"""
    reg = load_registry()
    target_dir = Path(font_dir) if font_dir else common_font_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    wanted = set(filenames)
    index = {}
    for font, w in iter_weights(reg):
        if w["file"] in wanted:
            index[w["file"]] = (font, w)

    result = {}
    for name in filenames:
        src = target_dir / name
        if src.exists() and src.stat().st_size > 1024:
            result[name] = str(src)
            continue
        if name not in index:
            raise FileNotFoundError(f"字体 {name} 缺失，且清单 fonts.json 中未登记下载地址")
        if not auto_install:
            raise FileNotFoundError(f"字体 {name} 缺失（auto_install=False，未自动下载）")
        font, w = index[name]
        print(f"[ensure_fonts] 缺失 {name}，按清单下载安装…", file=sys.stderr)
        cache = cache_dir()
        cache.mkdir(parents=True, exist_ok=True)
        cached = download(w["url"], cache / w["file"])
        if not verify_file(cached, w):
            raise RuntimeError(f"字体 {name} 校验失败，已终止")
        shutil.copy2(cached, src)
        result[name] = str(src)
        print(f"[ensure_fonts] 已安装 {src}", file=sys.stderr)
    return result


def main():
    ap = argparse.ArgumentParser(description="凤希AI 字体资源安装器")
    ap.add_argument("action", choices=["list", "install", "verify", "urls"])
    ap.add_argument("--font", help="只处理指定字体 id（如 lxgw-wenkai / yozai）")
    ap.add_argument("--font-dir", help="字体安装目标目录，默认取技能包公共字体库 fxai-common/fonts；想装系统字体库传 C:/Windows/Fonts")
    ap.add_argument("--dry-run", action="store_true", help="只下载校验不安装")
    ap.add_argument("--no-verify", action="store_true", help="跳过 sha256 校验")
    ap.add_argument("--force", action="store_true", help="下载失败时中断而非跳过")
    args = ap.parse_args()
    reg = load_registry()
    {"list": cmd_list, "install": cmd_install, "verify": cmd_verify, "urls": cmd_urls}[args.action](reg, args)


if __name__ == "__main__":
    main()
