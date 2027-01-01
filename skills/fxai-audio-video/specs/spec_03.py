# -*- coding: utf-8 -*-

LABEL = '模块函数清单与外部依赖'

TEXT = (
    '# 模块函数清单与外部依赖'
    '\n'
    ''
    '\n'
    '**何时读**：查某个函数在哪个文件、或这个件依赖哪些工作流时'
    '\n'
    ''
    '\n'
    '- `audio_video.py`：`gen_video` / `gen_videos` / `build_ref2va_prompt` / `build_fl2va_prompt` /'
    '\n'
    '  `fl2va_body` / `build_multiref_lines` / `build_multiline_prompt` / `h3_segments` /'
    '\n'
    '  `h3_segment_count` / `h3_actual_seconds` / `audio_duration` / `max_edge` / `concat_videos` /'
    '\n'
    '  `probe_duration`。'
    '\n'
    '- `concat_videos(paths, dst, tone=None)`：拼段。`tone=True` 先做影调/接缝对齐'
    '\n'
    '  （调 `fxai-common/video_tone.py` 的 `align()`），`tone` 传 dict 可细调，默认不做。'
    '\n'
    '- 依赖 `fxai-workflow/comfy_client.py`、`fxai-workflow/mv-minimax-{single,multi,multiref}.json`。'
    '\n'
)
