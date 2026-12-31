#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""解说演示视频逐节对齐表编译器。

输入项目对齐表 JSON，校验解说文本逐字一致，按字数比例核算每节时长，
产出六段式提示词、起始帧生图清单与逐节对齐验收表。
"""
import json
import os
import re
import sys

CN_NUM = ['零', '一', '二', '三', '四', '五', '六', '七', '八', '九', '十',
          '十一', '十二', '十三', '十四', '十五', '十六', '十七', '十八', '十九', '二十']
SEGMENTS = ('主体定义', '摘要', '延续分析', '详细描述', '整体音效', '非叙事音乐')
RATE = 5.6
MARGIN = 0.25
BUFFER = 0.15


def chars(text):
    return len(re.sub(r'[，。、；：,.!?！？\s]', '', text))


def cn_num(n):
    if n < len(CN_NUM):
        return CN_NUM[n]
    if n < 100:
        return CN_NUM[n // 10] + '十' + (CN_NUM[n % 10] if n % 10 else '')
    return str(n)


def validate(data):
    sentences = data['sentences']
    units = data['units']
    by_sent = {}
    for u in units:
        by_sent.setdefault(int(u['sentence']), []).append(u)
    for idx, sent in enumerate(sentences, 1):
        got = ''.join(u['text'] for u in by_sent.get(idx, []))
        if got != sent:
            raise ValueError('句 %d 文本拼接不一致：\n got=%s\nwant=%s' % (idx, got, sent))
    keys = ['sentence', 'text', 'title', 'visual_start', 'visual_action', 'sfx']
    for i, u in enumerate(units, 1):
        miss = [k for k in keys if not str(u.get(k, '')).strip()]
        if miss:
            raise ValueError('第 %d 节缺字段：%s' % (i, '、'.join(miss)))
    return by_sent


def durations(data, by_sent):
    sentences = data['sentences']
    s_durs = data.get('sentence_durations') or [chars(s) / RATE + 0.6 for s in sentences]
    out = []
    for u in data['units']:
        sidx = int(u['sentence'])
        sib = by_sent[sidx]
        tot = sum(chars(x['text']) for x in sib) or 1
        prop = float(s_durs[sidx - 1]) * chars(u['text']) / tot
        need = chars(u['text']) / RATE + MARGIN
        out.append(round(max(prop, need) + BUFFER, 3))
    return out


def main():
    if len(sys.argv) < 3:
        raise SystemExit('用法：explainer_align.py <对齐表.json> <项目根>')
    spec_path, project = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    data = json.load(open(spec_path, encoding='utf-8'))
    by_sent = validate(data)
    durs = durations(data, by_sent)
    prefix = data['stage_prompt_prefix']
    title = data.get('title') or os.path.basename(project)

    head = ('# 六段式提示词 · %s\n\n'
            '> 声音模式：内置解说（内置旁白）。以原解说全文为唯一时轴拆为 %d 节；'
            '每节画面镜动作＝本节台词所述操作，画外配音镜头念本节台词，逐节拼接后音画对齐。\n'
            % (title, len(data['units'])))
    blocks = [head]
    imgs = []
    table = []
    for i, (u, d) in enumerate(zip(data['units'], durs), 1):
        scene = '场景' + cn_num(i)
        ref = '图片/scene_%02d.png' % i
        body = [
            '## %s（%.1fs）· %s' % (scene, d, u['title']),
            '',
            '**参考图**：`%s`、`图片/narrator_ref.png`' % ref,
            '**场景续接**：否',
            '',
            '### 主体定义',
            '```text',
            '<Subject 1> 是 <Picture 1> 中的场景。',
            '<Subject 2> 是 <Picture 2> 中的画外旁白声源，作为独立图片槽，不出现在画面中。',
            '```',
            '',
            '### 摘要',
            '```text',
            '[reference generation] 目标视频展示 <Subject 1> 中%s。<Subject 2> 在画面外。本段共 2 镜，以中景或近景画面镜切至配音镜头展开。' % u['title'],
            '```',
            '',
            '### 延续分析',
            '```text',
            '<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - <Picture 1>中场景环境、背景、空间层次、画面质感与画面中所有元素完全保留。',
            '<Subject 2> (appears in [Shot 2]): fully_preserved - <Picture 2>中画外旁白声源完全保留。',
            '```',
            '',
            '### 详细描述',
            '```text',
            '[Shot 1] 50mm 中近景，机位齐胸高度，正面平视，镜头保持固定并轻微缓推。画面第一帧就是 <Subject 1> 的实景：%s。<Subject 1> 中%s。动作完成即停，光线与投影稳定。'
            % (u['visual_start'], u['visual_action']),
            '[Shot 2] 配音镜头（画外隐藏镜头），<Subject 2> 在画面外。',
            'At 00:00.150, <Subject 2> (S1) 说：<d>[Chinese]%s</d>。' % u['text'],
            '```',
            '',
            '### 整体音效',
            '```text',
            '%s与柔和环境底噪。' % u['sfx'],
            '```',
            '',
            '### 非叙事音乐',
            '```text',
            '轻柔氛围音乐垫底，音量压低不抢旁白。',
            '```',
            '',
        ]
        blocks.append('\n'.join(body))
        imgs.append({'no': i, 'num': i - 1, 'tag': 'explainer_ref_%02d' % i,
                     'prompt': prefix + u['visual_start'] + '；画面零文字，无水印'})
        table.append({'section': i, 'sentence': int(u['sentence']), 'text': u['text'],
                      'title': u['title'], 'visual_start': u['visual_start'],
                      'visual_action': u['visual_action'], 'duration': d})
    open(os.path.join(project, '07_H3提示词转换_01_六段式提示词.md'), 'w', encoding='utf-8').write(''.join(blocks))
    json.dump(imgs, open(os.path.join(project, '生图清单.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    json.dump(table, open(os.path.join(project, '对齐验收表.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('[对齐] %d 节 / %.3fs，文本逐字校验 PASS' % (len(table), sum(durs)), flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
