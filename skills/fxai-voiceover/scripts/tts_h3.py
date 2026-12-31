#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""MiniMax H3 纯配音入口：台词 → 六段式英文标题提示词 → ComfyUI API 工作流。"""
import argparse
import json
import os
import re
import sys

SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILLS, 'fxai-workflow'))
import comfy_client

DEFAULT_SPEED = 5.2
DEFAULT_IMAGES = 'views/000.png,views/010.png,scene/001.png'
DEFAULT_SPEAKERS = [
    {'name': '女主', 'gender': '女子', 'sid': 2, 'avatar': 'views/000.png', 'voice': '配音/001_4秒音色.wav'},
    {'name': '男主', 'gender': '男子', 'sid': 1, 'avatar': 'views/010.png', 'voice': '配音/004_20秒.wav'},
]

FPS = 24  # H3 音频时长档：只接受 17k+5 帧（(17k+5)/24 秒），k≥1


def quantize_duration(sec, fps=FPS):
    """按 H3 「17k+5 帧」档四舍五入（可上可下），返回 (档时长秒, k)。与短剧/剧情MV
    分镜时长算法同源：台词折算时长（纯台词，无动作链）取最近可用档，档内余量当气口。"""
    k = max(1, round((sec * fps - 5) / 17))
    return (17 * k + 5) / fps, k


def count_chars(text):
    return len(re.findall(r'[\u4e00-\u9fff0-9A-Za-z]', text))


def tc(sec):
    ms = int(round(sec * 1000))
    return '%02d:%02d.%03d' % (ms // 60000, (ms % 60000) // 1000, ms % 1000)


def parse_script(path):
    text = open(path, encoding='utf-8').read().replace('\r\n', '\n')
    blocks, cur = [], []
    for ln in text.split('\n'):
        ln = ln.strip()
        if not ln:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        m = re.match(r'^([^：:]+)[：:]\s*(.+)$', ln)
        if m:
            cur.append((m.group(1).strip(), m.group(2).strip()))
        else:
            cur.append(('', ln))
    if cur:
        blocks.append(cur)
    return blocks


def build_rows(blocks, speakers, speed=DEFAULT_SPEED, time_format='range',
               images=DEFAULT_IMAGES, shot_desc=True, quantize=True):
    names = [s['name'] for s in speakers]
    subj = {s['name']: i + 1 for i, s in enumerate(speakers)}
    order = []
    for blk in blocks:
        for who, txt in blk:
            if who not in subj:
                raise ValueError('台词角色 %r 不在音色配置里（可用：%s）' % (who, ', '.join(names)))
            if who not in order:
                order.append(who)
    # 说话人编号：台词里出现过的按出场顺序编；没出场的角色回退音色配置里的 sid，防 KeyError
    sid = {who: i + 1 for i, who in enumerate(order)}
    for s in speakers:
        if s['name'] in sid and s.get('sid'):
            sid[s['name']] = int(s['sid'])
        elif s['name'] not in sid:
            sid[s['name']] = int(s.get('sid') or len(sid) + 1)
    # 六段式只描述出场角色：没台词的角色不进 subject_definitions/retention，避免引用空音色
    speakers = [s for s in speakers if s['name'] in order]

    defs = ['<Subject %d> 是 <Picture %d> 中的%s。' % (i + 1, i + 1, s.get('gender') or '人物')
            for i, s in enumerate(speakers)]
    defs.append('<Subject %d> 是 <Picture %d> 中的场景。' % (len(speakers) + 1, len(speakers) + 1))
    for i, s in enumerate(speakers):
        defs.append('<Audio %d> 是 <Subject %d> (%s) 的参考音色。'
                    % (i + 1, i + 1, 'S%d' % sid[s['name']]))
    retention = ['<Subject %d> (appears in [Shot 1]): fully_preserved' % (i + 1)
                 for i in range(len(speakers) + 1)]
    for i, s in enumerate(speakers):
        retention.append('<Audio %d>: reference - <Subject %d> 的说话音色参照 <Audio %d>，不复制原始信号。'
                         % (i + 1, i + 1, i + 1))
    talkers = ' 和 '.join('<Subject %d>' % (i + 1) for i in range(min(2, len(speakers)))) or '<Subject 1>'
    summary = '[reference generation + audio reference] %s 在场景里对话。' % talkers
    if len(speakers) == 1:
        shot_line = '[Shot 1] 近景镜头，<Subject 1> 在场景中说话。'
    else:
        shot_line = '[Shot 1] 近景镜头，%s 两人同框。' % talkers if shot_desc else '[Shot 1]'

    rows = []
    for blk in blocks:
        total = sum(count_chars(txt) for _, txt in blk)
        est = total / speed
        dur, spd = est, speed
        if quantize:
            dur, _k = quantize_duration(est)      # 每镜绝对时长落 17k+5 档（四舍五入）
            spd = total / dur if dur else speed   # 镜内行时间码按档内实际语速折算
        acc = 0
        lines = [shot_line]
        for who, txt in blk:
            start = tc(acc / spd)
            acc += count_chars(txt)
            end = tc(acc / spd)
            who_tag = '<Subject %d> (S%d)' % (subj[who], sid[who])
            if time_format == 'at':
                lines.append('At %s, %s 说：<d>[Chinese]%s</d>。' % (start, who_tag, txt))
            else:
                lines.append('%s-%s, %s 说：<d>[Chinese]%s</d>。' % (start, end, who_tag, txt))
        prompt = '\n'.join([
            'subject_definitions:', '\n'.join(defs), '',
            'summary:', summary, '',
            'retention_analysis:', '\n'.join(retention), '',
            'detailed_description:', '\n'.join(lines), '',
            'overall_soundscape:', '无', '',
            'non_diegetic_music:', '无',
        ])
        rows.append([round(dur, 3), prompt, images, 0])
    return rows


def server_audio_list(subdir, cat='audio', url=None):
    """列服务端音频目录（/fxai/files/list）。subdir 形如 'tts'、'语音生成'；
    返回 [{name,size,duration}, ...]。目录为空或不存在返回 []。"""
    import urllib.request
    import urllib.parse
    base = (comfy_client.comfy_url(url) if url else comfy_client.comfy_url()).rstrip('/')
    u = base + '/fxai/files/list?dir=' + urllib.parse.quote(cat) + '&subdir=' + urllib.parse.quote(subdir)
    with urllib.request.urlopen(u, timeout=20) as r:
        data = json.loads(r.read().decode())
    return data.get(cat) or data.get(cat + 's') or []


def server_audio_get(subdir, name, dst, cat='audio', url=None):
    """按令牌 <cat>/<subdir>|<name> 下载单个服务端音频文件到 dst。"""
    token = '%s/%s|%s' % (cat, subdir, name)
    return comfy_client._download(token, dst, url=url)


def server_audio_pull(subdir, out_dir, cat='audio', url=None):
    """整目录拉取：把服务端音频目录里全部文件下载到 out_dir，返回本地路径列表。"""
    import shutil
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for it in server_audio_list(subdir, cat=cat, url=url):
        nm = it.get('name') or ''
        if not nm:
            continue
        dst = os.path.join(out_dir, nm)
        ok = server_audio_get(subdir, nm, dst, cat=cat, url=url)
        if ok:
            paths.append(dst)
            print('[ls] 下载 %s（%.1fKB，%.2fs）→ %s' % (nm, it.get('size', 0) / 1024,
                                                        it.get('duration') or -1, dst), flush=True)
    return paths


def main():
    ap = argparse.ArgumentParser(description='MiniMax H3 纯配音（文本转语音）')
    ap.add_argument('--script', default='', help='台词文本：空行分段，段内每行「角色：台词」（--ls/--pull 时可省）')
    ap.add_argument('--speakers', help='音色配置 JSON（默认女主/男主）')
    ap.add_argument('--speed', type=float, default=DEFAULT_SPEED, help='基准语速（字/秒，默认 5.2，用于预估取档）')
    ap.add_argument('--no-quantize', action='store_true',
                    help='不落 17k+5 时长档（默认每镜绝对时长按 17k+5 帧四舍五入取档）')
    ap.add_argument('--time-format', choices=['range', 'at'], default='range')
    ap.add_argument('--images', default=DEFAULT_IMAGES)
    ap.add_argument('--no-shot-desc', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='只打印提示词，不提交')
    ap.add_argument('--url', default='', help='ComfyUI 地址覆盖')
    ap.add_argument('--project', default='', help='项目名：连同 --root 把产物登记进 <root>/<项目>/delivery.json 的 h3 键')
    ap.add_argument('--root', default='.', help='项目根（配 --project）')
    ap.add_argument('--out', default='', help='合并音频本地保存路径（默认只在服务端保存、打印 token）')
    ap.add_argument('--ls', default='', metavar='子目录',
                    help='列服务端音频目录的文件（如 --ls tts 列分片：000.wav/001.wav…），不提交配音')
    ap.add_argument('--pull', default='', metavar='子目录',
                    help='把服务端音频目录全部文件下载到 --out-dir（默认 server_audio/<子目录>），不提交配音')
    ap.add_argument('--out-dir', default='', help='--pull 下载目录')
    a = ap.parse_args()

    if a.ls:
        for it in server_audio_list(a.ls):
            print('%-40s %9.1fKB  %8.2fs' % (it.get('name'), it.get('size', 0) / 1024,
                                             it.get('duration') or -1))
        return
    if a.pull:
        out_dir = a.out_dir or os.path.join('server_audio', a.pull)
        paths = server_audio_pull(a.pull, out_dir)
        print('[pull] 共 %d 个文件 → %s' % (len(paths), os.path.abspath(out_dir)), flush=True)
        return

    speakers = json.load(open(a.speakers, encoding='utf-8')) if a.speakers else DEFAULT_SPEAKERS
    blocks = parse_script(a.script)
    if not blocks:
        raise SystemExit('台词文件为空')
    rows = build_rows(blocks, speakers, a.speed, a.time_format, a.images,
                      not a.no_shot_desc, quantize=not a.no_quantize)
    # 档位清单：每镜实际时长（17k+5 档）+ 累计切点，供下游把合并音频精确切回逐段
    cut, marks = 0.0, []
    for i, r in enumerate(rows, 1):
        cut += r[0]
        marks.append({'index': i, 'duration_sec': r[0], 'end_sec': round(cut, 3)})
    man = os.path.splitext(a.script)[0] + '_档位时长.json'
    with open(man, 'w', encoding='utf-8') as f:
        json.dump({'fps': FPS, 'rule': '17k+5帧四舍五入', 'total_sec': round(cut, 3),
                   'segments': marks}, f, ensure_ascii=False, indent=1)
    print('[档位清单] %s（每镜实际时长=%s）' % (man, '17k+5档' if not a.no_quantize else '字数估算'), flush=True)
    for i, r in enumerate(rows, 1):
        print('镜 %2d · %.3fs' % (i, r[0]), flush=True)
    if a.dry_run:
        for i, r in enumerate(rows, 1):
            print('=== 镜 %d · %.3fs ===' % (i, r[0]))
            print(r[1])
        return

    wf_path = comfy_client.resolve_wf('tts', 'minimax-h3')
    wf = json.load(open(wf_path, encoding='utf-8'))
    wf['1130']['inputs']['lines_data'] = json.dumps(rows, ensure_ascii=False)
    url = a.url or None
    print('[MiniMax H3 配音] %d 镜 · %.3fs · %s · 语速 %s 字/秒%s'
          % (len(rows), sum(r[0] for r in rows), a.time_format, a.speed,
             '' if not a.no_quantize else '（未取档）'), flush=True)
    res = comfy_client.run_workflow(wf, tag='tts-h3', kind='tts', url=url)
    print('[MiniMax H3 配音] 完成：%s' % res, flush=True)
    out_path = ''
    if a.out:
        ok = comfy_client._download(res, a.out, url=url)
        out_path = a.out if ok else ''
        print('[MiniMax H3 配音] 已下载：%s（%s）' % (out_path, ok), flush=True)
    if a.project:
        _register_delivery(a.project, a.root, res, out_path, a, marks)


def _register_delivery(project, root, token, out_path, args, marks):
    """把 H3 配音产物按固定键 `h3` 登记进项目 delivery.json（程序即文档：
    每镜档位时长+累计切点+整条音频落点，下游切分/对轨一律从清单读，不再读临时文件）。"""
    import os
    dp = os.path.join(root or '.', project, 'delivery.json')
    if not os.path.isfile(dp):
        print('[MiniMax H3 配音] 未找到 %s，跳过登记' % dp, flush=True)
        return
    with open(dp, encoding='utf-8') as f:
        d = json.load(f)
    d['h3'] = {'rule': '17k+5帧四舍五入', 'speed': args.speed,
               'merged_token': token, 'merged_file': out_path,
               'total_sec': marks[-1]['end_sec'] if marks else 0,
               'segments': marks, 'registered_at': __import__('time').strftime('%Y-%m-%d %H:%M:%S')}
    with open(dp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print('[MiniMax H3 配音] 已登记 delivery.json h3 键（%d 镜，合计 %.3fs）'
          % (len(marks), marks[-1]['end_sec'] if marks else 0), flush=True)


if __name__ == '__main__':
    main()
