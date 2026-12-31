#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目目录整洁自检（只读，不删任何文件）。

用法：
    python check_project_clean.py <项目目录> [--json] [--strict]

判据见 scripts/load_std_spec.py 01，与客户端 tool/project/js/projectkit.js 同源：
  - 垃圾：__pycache__ / *.pyc / node_modules / .git / .ipynb_checkpoints /
    Thumbs.db / desktop.ini / ~$* / *.tmp / *.part —— 出现在项目根与交付目录即不合规。
  - 过程目录：`_` 前缀目录（白名单 _base 除外）属中间产物，交付时删除。
  - 归档目录：`_归档*` / `_backup*` / `备份` / `历史版本` / `旧版` 一律交付即清。
  - 过程文件：代码 / 日志 / 进程号 / 中间态 / 自检帧，交付时删除。
  - 过程区残留：`_tmp` 等过程区内仍有文件即不合规（交付前清空到 0）。
  - 历史版本：交付目录里同一交付物的旧版 / 变体（去品牌条 / v2 / 备份 / draft…）
    与最终版并存即不合规，判据见 01 册「产物落点」。
  - 分层目录：video / music / doc / audio / output 属旧布局，交付物一律放项目根
    （图片多才允许 image/）。
  - 文本格式：项目内（过程区除外）与清单 deliver 段的 .txt 一律不合规，文本交付物用 .md。
  - 清单素材路径：交付清单.json 任一字段值出现本机盘符绝对路径即不合规，服务端素材只记相对路径。
  - 原片登记：制作.json 的 result_token 为 video/merged|<文件名> 的项目，交付清单须有「原片」行（本地 原版_<宽>x<高>.mp4 + 服务端原片文件名），且本地原片文件在项目根，见 01 册。
  - 生成服务地址：_fxai_project.json 须有 runtime.生成服务地址（http(s)），提交生成时写入。
  - 分段生成保存目录（fxai_outputdir）：_fxai_project.json 须有 runtime.fxai_outputdir（服务端固定目录白名单内），所有生成视频的管线项目均须写入。
  - 项目定义目录字段：project_def.json 须写全 slug / server_subdir / video_subdir（均白名单合法），且 video_subdir 与 runtime.fxai_outputdir 一致；建档即写，验收硬拦。
  - 提示词文档：项目根须有 六段式提示词.md（兼容旧名 提示词.md），六段小标题齐全且每段一个独立代码块（程序落盘）。
  - 项目清单：项目根须写 _fxai_project.json（category + title），缺项即不合规。
  - 项目记忆：项目根须有 `_fxai_memory.md`，且项目目录内自带记忆空间
    `.workbuddy/memory/`（MEMORY.md 指向口径真身、日志落这里），缺一即不合规。
  - 接口唯一出口：项目内代码不得出现 ComfyUI 原生接口路径与直连请求调用。

退出码：0 = 干净；1 = 有不合规项；2 = 目录不存在。
全部判据默认即失败（2026-12-06 起不再分「提示项」）：过程目录 / 归档目录 / 过程区残留 /
过程文件 / 分层目录 / 历史版本 / 清单缺失 / 文本格式 / 清单路径 / 服务地址 / 保存目录 /
项目定义目录字段 / 提示词文档 / 项目记忆（含记忆空间）任一项不满足即退出码 1。`--strict` 保留为兼容参数，行为与默认一致。
不删除、不移动、不修改任何文件——只出报告，整改由调用方执行。
"""
import sys

sys.dont_write_bytecode = True

import json
import os
import re

# 六段式段名表与公共门禁同源（不在此处写死段名）
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(
    _HERE, '..', '..', 'fxai-h3-video-prompt')))

JUNK_DIRS = {
    '__pycache__', 'node_modules', '.git', '.svn', '.hg', '.idea', '.vscode',
    '.vs', '.ipynb_checkpoints', '.pytest_cache', '.mypy_cache', '.ruff_cache',
    '.cache', '.thumbnails', '$recycle.bin', 'system volume information',
    'lost+found', '__macosx',
}
JUNK_FILES = {'thumbs.db', 'ehthumbs.db', 'desktop.ini', '.ds_store'}
JUNK_EXT = {'.pyc', '.pyo', '.pyd', '.tmp', '.temp', '.part', '.crdownload', '.download', '.swp', '.swo'}

# 技能约定的中间产物目录：允许存在，内容不计为交付物；交付时须清空
WORK_DIRS = {'_tmp', '_work', '_cache', '_logs', '_debug'}

# 归档 / 备份类目录：项目内一律交付即清（源码在仓库、成片已交付）
ARCHIVE_DIR_RE = re.compile(
    r'^(?:_?归档|_?备份|_?backup|_?archive|_?历史版本|_?旧版|_?历史|_?存档)', re.I)

# 「_」开头但确实是交付物的目录（发布/_base 存各平台封面）
PROCESS_DIR_ALLOW = {'_base'}

# 过程文件判据（与 projectkit.js 的 PROCESS_FILE_RE 同源）
PROCESS_FILE_RE = re.compile(
    r'\.(py|pyc|pyo|pyd|log|pid|sh|bat|ps1|cmd|tmp|temp|part|crdownload|swp|swo)$'
    r'|\.whisper_wl\.|\.words$|\.(bak|old|broken)[^.]*$',
    re.I,
)
MEDIA_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.mp4', '.mov', '.mkv', '.avi', '.webm'}
PID_TXT_RE = re.compile(r'(^|_)(pid|log|debug|trace|dryrun)(_|\.|=|$)')

# 历史版本标记：命中即视为旧版候选，由调用方确认后清掉（判据见 01 册「产物落点」）
STALE_WORD_RE = re.compile(
    r'去品牌条|去水印|遮挡|遮罩|修复版|重做|旧版|副本|备份|历史版|draft|wip'
    r'|(?:^|_)old|(?:^|_)bak|(?:^|_)backup|(?:^|_)temp|(?:^|_)test', re.I)
STALE_VER_RE = re.compile(r'(?:^|[_\-])v\d+(?:[_\-]|$)|v\d+(?=\.)|(?:^|[_\-])final[_\-]?\d+', re.I)
DELIVER_EXT = MEDIA_EXT | {'.mp3', '.wav', '.flac', '.m4a', '.pdf', '.md', '.docx', '.pptx', '.xlsx'}

# 文本交付物格式：纯文本一律 .md；.txt 只允许出现在过程区（_tmp 等，交付时清空）
TEXT_WRONG_EXT = '.txt'
TEXT_OK_EXT = '.md'

# 旧的分层布局目录：交付物一律放项目根，图片多才允许 image/
LAYER_DIRS = {'video', 'videos', 'music', 'doc', 'docs', 'audio', 'output', 'outputs', '成片', '视频', '音频'}

MANIFEST = '_fxai_project.json'
MEMORY = '_fxai_memory.md'
try:
    from catkit import CATEGORIES as _CATEGORIES  # 类别表唯一事实源
    CATEGORIES = set(_CATEGORIES)
except ImportError:  # 类别表缺失时兜底
    CATEGORIES = {'drama', 'anime', 'storymv', 'mv', 'dance', 'music', 'image', 'voiceover', 'slide',
                  'ad', 'ecommerce', 'novel', 'wechat', 'remake', 'other'}

MAX_DEPTH = 8


def is_junk_file(name):
    low = name.lower()
    if low in JUNK_FILES:
        return True
    if low.startswith('~$') or low.endswith('~'):
        return True
    return os.path.splitext(low)[1] in JUNK_EXT


def is_process_file(name):
    low = name.lower()
    if PROCESS_FILE_RE.search(low):
        return True
    if low.startswith('_') and os.path.splitext(low)[1] in MEDIA_EXT:
        return True
    if low.endswith('.txt') and PID_TXT_RE.search(low):
        return True
    return False


def is_stale_version(name):
    """交付目录里疑似历史版本的文件名（只读判据，命中不等于必须删）。"""
    if os.path.splitext(name.lower())[1] not in DELIVER_EXT:
        return False
    return bool(STALE_WORD_RE.search(name) or STALE_VER_RE.search(name))


def scan(root):
    junk, work, stray, procs, layers, stale, text_wrong = [], [], [], [], [], [], []
    for cur, dirs, files in os.walk(root):
        rel = os.path.relpath(cur, root)
        rel = '' if rel == '.' else rel.replace('\\', '/')
        depth = 0 if not rel else rel.count('/') + 1
        keep = []
        for d in sorted(dirs):
            low = d.lower()
            path = (rel + '/' + d).lstrip('/')
            if ARCHIVE_DIR_RE.match(low):
                junk.append({'path': path, 'kind': 'dir', 'why': '归档/备份目录（交付即删）'})
                continue
            if low in WORK_DIRS:
                work.append(path)
                continue
            if low in JUNK_DIRS:
                junk.append({'path': path, 'kind': 'dir', 'why': d})
                continue
            if d.startswith('_') and low not in PROCESS_DIR_ALLOW:
                # 整目录只报一次，内部文件逐条跳过
                stray.append(path)
                continue
            if low in LAYER_DIRS:
                layers.append(path)
            keep.append(d)
        dirs[:] = keep if depth < MAX_DEPTH else []
        for f in sorted(files):
            path = (rel + '/' + f).lstrip('/')
            if is_junk_file(f):
                junk.append({'path': path, 'kind': 'file', 'why': f})
            elif is_process_file(f):
                procs.append(path)
            elif os.path.splitext(f)[1].lower() == TEXT_WRONG_EXT:
                text_wrong.append({'path': path, 'should': f[:-len(TEXT_WRONG_EXT)] + TEXT_OK_EXT})
            elif is_stale_version(f):
                stale.append(path)
    # 过程区残留：_tmp 等交付时应清空到 0
    tmp_left = {'files': 0, 'bytes': 0}
    for w in work:
        for cur, _, fs in os.walk(os.path.join(root, w.replace('/', os.sep))):
            for f in fs:
                tmp_left['files'] += 1
                try:
                    tmp_left['bytes'] += os.path.getsize(os.path.join(cur, f))
                except OSError:
                    pass
    return junk, work, stray, procs, layers, stale, text_wrong, tmp_left


def check_manifest(root):
    p = os.path.join(root, MANIFEST)
    if not os.path.isfile(p):
        return {'ok': False, 'msg': '%s 缺失：页面无法识别项目类型' % MANIFEST}
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            obj = json.load(fp)
    except Exception as e:
        return {'ok': False, 'msg': '%s 解析失败：%s' % (MANIFEST, e)}
    if not isinstance(obj, dict):
        return {'ok': False, 'msg': '%s 不是对象' % MANIFEST}
    cat = str(obj.get('category') or obj.get('type') or '').strip()
    if not cat:
        return {'ok': False, 'msg': '%s 缺 category' % MANIFEST}
    if cat not in CATEGORIES:
        return {'ok': False, 'msg': '%s 的 category「%s」不在约定取值内' % (MANIFEST, cat)}
    if not str(obj.get('title') or '').strip():
        return {'ok': False, 'msg': '%s 缺 title' % MANIFEST}
    return {'ok': True, 'msg': ''}


# 服务端素材在交付清单里只记服务端相对路径（<子目录>/<文件名>）；
# 清单字段值只写服务端相对路径或环境解析后的路径。
ABS_DRIVE_RE = re.compile(r'(?:^|[^\w])[A-Za-z]:[\\/]')


PROMPT_DOC_NAMES = ("六段式提示词.md", "提示词.md")


def prompt_doc_path(root):
    try:
        import file_index as fi
        p = fi.path(root, '六段式提示词.md')
        if os.path.isfile(p):
            return p
    except Exception:
        pass
    for name in PROMPT_DOC_NAMES:
        p = os.path.join(root, name)
        if os.path.isfile(p):
            return p
    return ""


def is_gen_project(root):
    """本项目是否提交过生成（ComfyUI 路线）。

    判据：项目根有 六段式提示词.md（或旧名 提示词.md），或 交付清单.json 的
    「生成链路.后端/脚本」非空，或 _fxai_project.json 已记录 runtime.生成服务地址。
    纯本地项目（封面 HTML 渲染、剪辑合成、转写烧字幕）两项判 N/A；
    生成项目硬查 runtime_url 与 prompt_doc。
    """
    if prompt_doc_path(root):
        return True
    p = os.path.join(root, '交付清单.json')
    if os.path.isfile(p):
        try:
            with open(p, 'r', encoding='utf-8') as fp:
                gl = json.load(fp).get('生成链路') or {}
            if str(gl.get('后端') or '').strip() or str(gl.get('脚本') or '').strip():
                return True
        except Exception:
            pass
    p = os.path.join(root, MANIFEST)
    if os.path.isfile(p):
        try:
            with open(p, 'r', encoding='utf-8') as fp:
                rt = json.load(fp).get('runtime') or {}
            if str(rt.get('生成服务地址') or '').strip():
                return True
        except Exception:
            pass
    return False


def check_runtime_url(root):
    """提交生成须在 _fxai_project.json 记录实际服务地址；缺项即不合规。"""
    if not is_gen_project(root):
        return ''
    p = os.path.join(root, MANIFEST)
    if not os.path.isfile(p):
        return '缺 %s，无法记录生成服务地址' % MANIFEST
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            obj = json.load(fp)
    except Exception as e:
        return '%s 解析失败：%s' % (MANIFEST, e)
    rt = obj.get('runtime') or {}
    if not isinstance(rt, dict):
        return 'runtime 段不是对象'
    u = str(rt.get('生成服务地址') or '').strip()
    if not u:
        return '缺 runtime.生成服务地址：提交生成前须记录实际服务地址'
    if not re.match(r'^https?://', u):
        return 'runtime.生成服务地址 不是合法的 http(s) 地址：%s' % u
    return ''


def check_runtime_out_dir(root):
    """提交分段生成的视频项目须在 _fxai_project.json 记录服务端固定保存目录。"""
    if not is_gen_project(root):
        return ''
    p = os.path.join(root, MANIFEST)
    if not os.path.isfile(p):
        return '缺 %s，无法记录fxai_outputdir' % MANIFEST
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            obj = json.load(fp)
    except Exception as e:
        return '%s 解析失败：%s' % (MANIFEST, e)
    rt = obj.get('runtime') or {}
    if not isinstance(rt, dict):
        return 'runtime 段不是对象'
    seg = str(rt.get('fxai_outputdir') or '').strip()
    if not seg:
        return '缺 runtime.fxai_outputdir：提交分段生成前须记录服务端固定保存目录'
    from fxai_project import _server_subdir_ok
    ok, _white = _server_subdir_ok(seg)
    if not ok:
        return 'runtime.fxai_outputdir「%s」不在服务端固定目录白名单内' % seg
    return ''


def check_project_def_dirs(root):
    """生成视频项目须在 project_def.json 写全目录三字段，并与 fxai_outputdir 一致。"""
    if not is_gen_project(root):
        return ''
    p = os.path.join(root, 'project_def.json')
    if not os.path.isfile(p):
        return '缺 project_def.json（须记录 slug/server_subdir/video_subdir）'
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            pd = json.load(fp)
    except (OSError, ValueError) as e:
        return 'project_def.json 解析失败：%s' % e
    if not isinstance(pd, dict):
        return 'project_def.json 不是对象'
    slug = str(pd.get('slug') or '').strip()
    sd = str(pd.get('server_subdir') or '').strip()
    vd = str(pd.get('video_subdir') or '').strip()
    if not re.match(r'^[A-Za-z0-9_]+$', slug):
        return '缺或不合法 slug（项目真实 token，字母/数字/下划线）'
    from fxai_project import _server_subdir_ok
    for k, v in (('server_subdir', sd), ('video_subdir', vd)):
        ok, white = _server_subdir_ok(v)
        if not ok:
            return 'project_def.%s「%s」不在服务端固定目录白名单内（%s）' % (k, v, white)
    try:
        with open(os.path.join(root, MANIFEST), 'r', encoding='utf-8') as fp:
            out = str(((json.load(fp).get('runtime') or {}).get('fxai_outputdir') or '')).strip()
    except (OSError, ValueError, AttributeError):
        out = ''
    if out and vd != out:
        return 'project_def.video_subdir「%s」与 runtime.fxai_outputdir「%s」不一致' % (vd, out)
    return ''


def check_delivery_refs(root):
    """交付清单里出现本机盘符绝对路径即判不合规；返回命中字段路径与值。"""
    p = os.path.join(root, '交付清单.json')
    if not os.path.isfile(p):
        return []
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            obj = json.load(fp)
    except Exception:
        return []
    bad = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, '%s.%s' % (path, k) if path else str(k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, '%s[%d]' % (path, i))
        elif isinstance(node, str) and ABS_DRIVE_RE.search(node):
            bad.append({'field': path, 'value': node[:120]})

    walk(obj, '')
    return bad


def delivery_list_path(root):
    for name in ('交付清单.md', '交付清单.json'):
        p = os.path.join(root, name)
        if os.path.isfile(p):
            return p
    try:
        import file_index as fi
        p = fi.path(root, '交付清单.md')
        if os.path.isfile(p):
            return p
    except Exception:
        pass
    return ''


def check_original_row(root):
    """result_token 为 video/merged|<文件> 的生成视频项目，交付清单须登记「原片」行。

    返回 '' 表示通过或 N/A，否则返回不合规原因。
    """
    mj = os.path.join(root, '制作.json')
    if not os.path.isfile(mj):
        return ''
    try:
        with open(mj, 'r', encoding='utf-8') as fp:
            tok = str(json.load(fp).get('result_token') or '').strip()
    except Exception:
        return ''
    if not tok.startswith('video/merged|'):
        return ''
    fn = tok.split('|', 1)[1].strip()
    if not fn:
        return '制作.json.result_token 缺原片文件名'
    p = delivery_list_path(root)
    if not p:
        return '缺 交付清单.md，无法登记原片 %s' % fn
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            body = fp.read()
    except Exception as e:
        return '交付清单读取失败：%s' % e
    if '原片' not in body:
        return '交付清单缺「原片」行：须登记 %s 与服务端路径' % fn
    if fn not in body:
        return '交付清单「原片」行未写出服务端原片文件名 %s' % fn
    local = ''
    try:
        import glob
        origs = sorted(glob.glob(os.path.join(root, '原版_*.mp4')))
        if origs:
            local = os.path.basename(origs[0])
    except Exception:
        local = ''
    if local:
        if local not in body:
            return '交付清单「原片」行未写出本地文件名 %s' % local
        if not os.path.isfile(os.path.join(root, local)):
            return '缺本地原片 %s（须从服务端原片下载到项目根）' % local
    else:
        import glob
        if not glob.glob(os.path.join(root, '原版_*.mp4')):
            return '缺本地原片 原版_<宽>x<高>.mp4（须从服务端原片下载到项目根）'
    return ''


def check_prompt_doc(root):
    """交付必须有标准六块版式的 六段式提示词.md（程序落盘，非手写随意排版）。

    判据：文件存在 → 六段小标题齐全 → 每段一个独立 ```text 代码块 →
    块内正文非空。段名与顺序取公共门禁 SEG_ORDER，本脚本不另立段名表。
    返回 '' 表示通过，否则返回不合规原因。
    """
    if not is_gen_project(root):
        return ''
    p = prompt_doc_path(root)
    if not p:
        return '缺 六段式提示词.md（提交生成时由程序生成）'
    label = os.path.basename(p)
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            body = fp.read()
    except Exception as e:
        return '%s 读取失败：%s' % (label, e)
    try:
        import h3_format_gate as gate
        segs = gate.SEG_ORDER
    except Exception:
        return '公共门禁 h3_format_gate 不可用，无法校验提示词版式'
    shots = re.findall(r'(?m)^##\s+(镜头|分镜|场景)\s*(?:\d+|[一二三四五六七八九十百]+)', body)
    if not shots:
        return '%s 缺场景节（标准版式 ## 场景一（9.41667s），见 07 册）' % label
    heads = re.findall(r'(?m)^###\s+(.+?)\s*$', body)
    missing = [s for s in segs if s not in heads]
    if missing:
        return '%s 缺六段小标题：%s（当前 %s）' % (label, '、'.join(missing), '、'.join(heads) or '无')
    blocks = re.findall(r'```(?:text|plaintext)?\s*\n(.*?)\n```', body, re.S | re.I)
    if len(blocks) < len(segs):
        return '%s 代码块只有 %d 个，六段须各自独立成块（见 07 册）' % (label, len(blocks))
    if any(not b.strip() for b in blocks[:len(segs)]):
        return '%s 有空的段落代码块' % label
    return ''


def check_memory(root):
    p = os.path.join(root, MEMORY)
    if not os.path.isfile(p):
        return {'ok': False, 'msg': '%s 缺失：跨会话续做无口径可接' % MEMORY}
    try:
        with open(p, 'r', encoding='utf-8') as fp:
            body = fp.read()
    except Exception as e:
        return {'ok': False, 'msg': '%s 读取失败：%s' % (MEMORY, e)}
    if not body.strip():
        return {'ok': False, 'msg': '%s 为空' % MEMORY}
    # 项目记忆空间必须在项目目录内（2026-12-06 用户定：记忆随项目走，不散在工作区）
    try:
        import project_memory as _pm
    except Exception as e:
        return {'ok': False, 'msg': '记忆空间校验不可用：%s' % e}
    ok, msg, _d = _pm.check(root)
    if not ok:
        return {'ok': False, 'msg': '项目记忆空间不合规：' + msg}
    return {'ok': True, 'msg': '%d 字符 / %s' % (len(body), msg)}


def check_api_gate(root):
    _common = os.path.normpath(os.path.join(_HERE, '..', '..', 'fxai-common'))
    if _common not in sys.path:
        sys.path.insert(0, _common)
    try:
        import api_guard
    except Exception as e:
        return ['接口唯一出口校验不可用：%s' % e]
    return api_guard.audit_project(root)


def brief(items, limit=15):
    lines = ['  ' + str(x) for x in items[:limit]]
    if len(items) > limit:
        lines.append('  …另有 %d 项，加 --json 看全量' % (len(items) - limit))
    return lines


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('-')]
    as_json = '--json' in argv
    strict = '--strict' in argv
    if not args:
        print(__doc__)
        return 2
    root = os.path.abspath(args[0])
    if not os.path.isdir(root):
        print('目录不存在：%s' % root)
        return 2

    junk, work, stray, procs, layers, stale, text_wrong, tmp_left = scan(root)
    man = check_manifest(root)
    mem = check_memory(root)
    abs_refs = check_delivery_refs(root)
    runtime_err = check_runtime_url(root)
    out_err = check_runtime_out_dir(root)
    def_err = check_project_def_dirs(root)
    prompt_err = check_prompt_doc(root)
    orig_err = check_original_row(root)
    api_err = check_api_gate(root)
    soft = (len(stray) + len(procs) + len(layers) + len(stale)
            + (1 if tmp_left['files'] else 0)
            + (0 if man['ok'] else 1))
    # 全部判据默认硬失败（2026-12-06 用户定：能程序判断的一律当失败项，
    # --strict 为兼容参数，行为同默认）。
    failed = (bool(junk) or bool(text_wrong) or bool(abs_refs) or bool(runtime_err)
              or bool(out_err) or bool(def_err) or bool(prompt_err) or bool(orig_err)
              or bool(api_err) or (not mem['ok']) or soft > 0)

    if as_json:
        print(json.dumps({
            'root': root,
            'ok': not failed,
            'junk': junk,
            'work_dirs': work,
            'tmp_left': tmp_left,
            'stray_dirs': stray,
            'process_files': procs,
            'layer_dirs': layers,
            'stale_versions': stale,
            'text_format': text_wrong,
            'abs_refs': abs_refs,
            'runtime_url': runtime_err or 'OK',
            'fxai_outputdir': out_err or 'OK',
            'project_def_dirs': def_err or 'OK',
            'prompt_doc': prompt_err or 'OK',
            'original_row': orig_err or 'OK',
            'api_gate': api_err or 'OK',
            'manifest': man,
            'memory': mem,
        }, ensure_ascii=False, indent=2))
        return 1 if failed else 0

    print('项目目录：%s' % root)
    if junk:
        print('不合规项 %d 个（交付即删，不留档、不迁 _tmp）：' % len(junk))
        for j in junk:
            print('  [%s] %s    <- %s' % ('目录' if j['kind'] == 'dir' else '文件', j['path'], j['why']))
    else:
        print('垃圾文件：干净（无 __pycache__ / .git / *.pyc / Thumbs.db 等）')
    print('过程区：%s' % ('、'.join(work) if work else '无'))
    if tmp_left['files']:
        print('过程区残留 %d 个文件 / %.1f MB（交付前清空到 0，见 01 册「交付即清中间产物」）'
              % (tmp_left['files'], tmp_left['bytes'] / 1048576.0))
    if stray:
        print('过程/备份目录 %d 个（_ 前缀，交付时删除）：' % len(stray))
        print('\n'.join(brief(stray)))
    if procs:
        print('过程文件 %d 个（代码/日志/自检帧，交付时删除）：' % len(procs))
        print('\n'.join(brief(procs)))
    if layers:
        print('分层目录 %d 个（旧布局，交付物放项目根；图片多才允许 image/）：' % len(layers))
        print('\n'.join(brief(layers)))
    if stale:
        print('疑似历史版本 %d 个（交付结果只留最终版，见 01 册「产物落点」）：' % len(stale))
        print('\n'.join(brief(stale)))
    if text_wrong:
        print('文本格式不合规 %d 个（纯文本一律 .md，见 01 册「文本类交付物」）：' % len(text_wrong))
        for t in text_wrong:
            print('  %s  ->  %s' % (t['path'], t['should']))
    if abs_refs:
        print('清单素材路径不合规 %d 处（服务端素材只记相对路径，见 10 册）：' % len(abs_refs))
        for a in abs_refs:
            print('  %s = %s' % (a['field'], a['value']))
    gen = is_gen_project(root)
    if runtime_err:
        print('生成服务地址：不合规 — %s（提交生成前须写入项目清单）' % runtime_err)
    elif not gen:
        print('生成服务地址：N/A（本项目无 ComfyUI 生成提交）')
    if out_err:
        print('分段生成保存目录（fxai_outputdir）：不合规 — %s' % out_err)
    elif not gen:
        print('分段生成保存目录（fxai_outputdir）：N/A（本项目无 ComfyUI 分段生成提交）')
    else:
        try:
            with open(os.path.join(root, MANIFEST), 'r', encoding='utf-8') as fp:
                _seg = (json.load(fp).get('runtime') or {}).get('fxai_outputdir') or ''
        except Exception:
            _seg = ''
        print('分段生成保存目录（fxai_outputdir）：OK（video/%s）' % _seg)
    if def_err:
        print('项目定义目录字段：不合规 — %s（见 01 册「项目定义目录字段」）' % def_err)
    elif not gen:
        print('项目定义目录字段：N/A（本项目无 ComfyUI 分段生成提交）')
    else:
        try:
            with open(os.path.join(root, 'project_def.json'), 'r', encoding='utf-8') as fp:
                _pd = json.load(fp)
            print('项目定义目录字段：OK（slug=%s，server_subdir=%s，video_subdir=%s）'
                  % (_pd.get('slug'), _pd.get('server_subdir'), _pd.get('video_subdir')))
        except Exception:
            print('项目定义目录字段：OK')
    if prompt_err:
        print('提示词文档：不合规 — %s（见 07 册「人读版排版」）' % prompt_err)
    elif not gen:
        print('提示词文档：N/A（本项目无生成提示词）')
    if orig_err:
        print('原片登记：不合规 — %s（见 01 册「交付清单强制登记原片行」）' % orig_err)
    elif not gen:
        print('原片登记：N/A（本项目无 AI 合并原片）')
    else:
        try:
            with open(os.path.join(root, '制作.json'), 'r', encoding='utf-8') as fp:
                _tok = str(json.load(fp).get('result_token') or '')
        except Exception:
            _tok = ''
        if _tok.startswith('video/merged|'):
            print('原片登记：OK（%s）' % _tok.split('|', 1)[1].strip())
        else:
            print('原片登记：N/A（制作.json 无 video/merged 原片令牌）')
    if api_err:
        print('接口唯一出口不合规 %d 处（服务端请求只经封装方法，禁用 ComfyUI 原生接口）：' % len(api_err))
        print('\n'.join(brief(api_err, 15)))
    else:
        print('接口唯一出口：通过（无原生接口路径与直连请求）')
    print('项目清单：%s' % ('%s OK' % MANIFEST if man['ok'] else '不合规 — ' + man['msg']))
    print('项目记忆：%s' % ('%s OK（%s）' % (MEMORY, mem['msg']) if mem['ok']
                          else '不合规 — %s（项目口径与记忆空间只落项目目录，见 01 册「记忆分层」）' % mem['msg']))
    tail = '不合规，按上面清单整改后重跑' if failed else '通过'
    print('结论：%s' % tail)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
