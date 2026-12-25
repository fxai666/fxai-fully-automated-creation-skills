const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright-core');
const { PRESETS } = require('../templates/presets');
const { clamp01, windowPhase } = require('../templates/eases');
const { resolveTheme, rgba } = require('../templates/themes');
const glowFocus = require('../templates/glow_focus');

function parseArgs(argv) {
  const a = {};
  for (let i = 2; i < argv.length; i++) {
    if (argv[i].startsWith('--')) {
      const k = argv[i].slice(2);
      if (argv[i + 1] !== undefined && !argv[i + 1].startsWith('--')) a[k] = argv[++i];
      else a[k] = true;
    }
  }
  return a;
}

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function fontFamilyToCss(family, fontFiles) {
  if (fontFiles && fontFiles[family]) return `'${family}'`;
  return `'${family}', 'Microsoft YaHei', sans-serif`;
}

function fontFaces(fontFiles) {
  return Object.keys(fontFiles).map(alias =>
    `@font-face{font-family:'${alias}';src:url('fonts/${alias}.ttf') format('truetype')}`
  ).join('\n');
}

function layoutScale(cfg, W) {
  const base = Number(cfg.base_width || 1280);
  const k = Math.min(1, W / base);
  return cfg.scale_min !== undefined ? Math.max(cfg.scale_min, k) : k;
}

async function main() {
  const a = parseArgs(process.argv);
  let chromePath = a.chrome;
  try {
    const gc = JSON.parse(fs.readFileSync(path.join(require('os').homedir(), '.workbuddy', 'fxai_global.json'), 'utf-8'));
    if (!chromePath && gc.chrome_path) chromePath = gc.chrome_path;
  } catch (e) {}
  const timeline = JSON.parse(fs.readFileSync(a.timeline, 'utf-8'));
  const W = Number(timeline.width || 1280);
  const H = Number(timeline.height || 768);
  const fps = Number(timeline.fps || 24);
  const dur = Number(timeline.duration);
  const presetKey = a.preset || timeline.preset || 'fly-scale';
  const preset = PRESETS[presetKey];
  if (!preset) throw new Error('未知花字模板 preset: ' + presetKey);
  const font = a.font || timeline.font || (presetKey === 'glow-focus' ? 'Maoken' : 'LXGW WenKai');
  const scale = layoutScale(timeline, W);
  const fontSize = Number(a['font-size'] || timeline.font_size || 52) * scale;
  const outDir = path.resolve(a['frames-dir'] || path.join(path.dirname(a.timeline), '_frames'));
  fs.mkdirSync(outDir, { recursive: true });

  // 色系：CLI > timeline > 模板默认（glow-focus 默认 pink-purple；色系表来自公共样式集）
  let cliColors = {};
  if (a.colors) {
    try { cliColors = JSON.parse(a.colors); }
    catch (e) { throw new Error('--colors 需为 JSON 对象: ' + e.message); }
  }
  const colors = {
    ...(timeline.colors || {}),
    ...cliColors,
    ...(a.color ? { core: a.color } : {}),
    ...(a.glow ? { glow: a.glow } : {}),
    ...(a.trail ? { trail: a.trail } : {})
  };
  const cfg = {
    ...timeline,
    theme: a.theme || timeline.theme || (presetKey === 'glow-focus' ? 'pink-purple' : 'white'),
    colors,
    bottom: a.bottom !== undefined ? a.bottom : timeline.bottom,
    _w: W, _h: H, _scale: scale
  };
  const theme = resolveTheme(cfg.theme, colors);

  let fontFiles = timeline.font_files || {};
  if (a['font-files']) {
    try { fontFiles = { ...fontFiles, ...JSON.parse(a['font-files']) }; }
    catch (e) { throw new Error('--font-files 需为 JSON 对象: ' + e.message); }
  }

  // 流光对焦按单行字幕设计：忽略歌词里的换行，整句一行显示（其他模板保留多行能力）
  const singleLine = presetKey === 'glow-focus';
  const lines = timeline.lines.map((ln, idx) => {
    const text = singleLine
      ? String(ln.text || '').replace(/[\r\n]+/g, '')
      : String(ln.text || '');
    const rows = text.split('\n').map(r => Array.from(r));
    return { ...ln, idx, rows, chars: rows.reduce((acc, r) => acc.concat(r), []) };
  });

  // 字体走网页目录相对路径 @font-face（系统族名在 Chrome 下对毛笔/手写体不可靠）
  const webDir = path.join(outDir, '_web');
  const fontDir = path.join(webDir, 'fonts');
  fs.mkdirSync(fontDir, { recursive: true });
  for (const alias of Object.keys(fontFiles)) {
    const src = fontFiles[alias];
    if (!fs.existsSync(src)) throw new Error('字体文件不存在: ' + src);
    fs.copyFileSync(src, path.join(fontDir, alias + '.ttf'));
  }
  const htmlPath = path.join(webDir, 'render.html');
  fs.writeFileSync(htmlPath, htmlShell(W, H, '', cfg, font, fontSize, fontFiles, presetKey, theme));

  const browser = await chromium.launch({
    executablePath: chromePath,
    headless: true,
    args: ['--no-sandbox', '--disable-gpu', '--force-color-profile=srgb']
  });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.goto('file:///' + htmlPath.replace(/\\/g, '/'));
  await page.evaluate(() => document.fonts.ready);

  const totalFrames = Math.ceil(dur * fps);
  const pad = String(totalFrames).length;
  let blankPath = null, prevBody = null, prevFp = null, reused = 0;

  for (let f = 0; f < totalFrames; f++) {
    const t = f / fps;
    const states = [];
    for (const ln of lines) {
      const activePreset = (ln.preset && PRESETS[ln.preset]) ? PRESETS[ln.preset] : preset;
      const st = activePreset.compute(t, ln, cfg);
      if (st) states.push({ ln, st, key: ln.preset || presetKey });
    }
    const framePath = path.join(outDir, `f${String(f).padStart(pad, '0')}.png`);
    if (states.length === 0) {
      if (!blankPath) {
        await page.evaluate(() => { document.getElementById('stage').innerHTML = ''; });
        blankPath = framePath;
        await page.screenshot({ path: blankPath, omitBackground: true });
      } else {
        fs.copyFileSync(blankPath, framePath);
      }
      prevBody = null;
      continue;
    }
    const body = renderLines(states, cfg, fontSize, W, H, fontFiles, theme, t);
    if (body === prevBody) {
      fs.copyFileSync(prevFp, framePath);
      reused++;
    } else {
      await page.evaluate((b) => { document.getElementById('stage').innerHTML = b; }, body);
      await page.screenshot({ path: framePath, omitBackground: true });
      prevBody = body;
      prevFp = framePath;
    }
    if (f % 48 === 0) process.stderr.write(`frame ${f}/${totalFrames} t=${t.toFixed(2)}\n`);
  }
  await browser.close();
  fs.writeFileSync(path.join(outDir, '_meta.json'), JSON.stringify({
    width: W, height: H, fps, frames: totalFrames, duration: dur,
    preset: preset.name, preset_key: presetKey, theme: theme.name, font
  }, null, 2));
  console.log(`RENDER_DONE frames=${totalFrames} reused=${reused} dir=${outDir}`);
}

function htmlShell(W, H, body, cfg, font, fontSize, fontFiles, presetKey, theme) {
  const isGlow = presetKey === 'glow-focus';
  const bottom = cfg.bottom !== undefined ? cfg.bottom : (isGlow ? 34 : 14);
  const bottomCss = String(bottom).endsWith('px') ? bottom : bottom + '%';
  const lh = cfg.line_height || 1.28;
  // 流光对焦：发光统一加在每个 .ch 上（强度恒定，不随单字清晰进度变化），
  // 避免已清晰的字光晕膨胀、看起来像「点睛大字」
  const txtCss = isGlow
    ? `color:${theme.core};font-size:${fontSize}px;font-weight:400;line-height:${lh};letter-spacing:0.06em;
       -webkit-text-stroke:0.8px ${rgba(theme.core, .4)};paint-order:stroke fill;`
    : `color:#fff;font-size:${fontSize}px;font-weight:700;
       -webkit-text-stroke:2px rgba(0,0,0,.55);paint-order:stroke fill;
       text-shadow:0 6px 18px rgba(0,0,0,.55);transform-origin:center center`;
  return `<!doctype html><html><head><meta charset="utf-8"><style>
  ${fontFaces(fontFiles)}
  *{margin:0;padding:0;box-sizing:border-box}
  html,body{width:${W}px;height:${H}px;background:transparent;overflow:hidden}
  #stage{position:relative;width:${W}px;height:${H}px;font-family:${fontFamilyToCss(font, fontFiles)}}
  .line{position:absolute;left:0;right:0;bottom:${bottomCss};text-align:center;white-space:nowrap}
  .lrow{line-height:${lh}}
  .vrow{display:flex;flex-direction:column;align-items:center;line-height:1.16}
  .vrow .ch{display:block;text-align:center}
  .txt{display:inline-block;${txtCss}transform-origin:center center}
  .ch{display:inline-block;transform-origin:center center;white-space:pre}
  .gf-deco{position:absolute;left:0;top:0;pointer-events:none}
  </style></head><body><div id="stage">${body}</div></body></html>`;
}

function renderLines(states, cfg, fontSize, W, H, fontFiles, cfgTheme, t) {
  return states.map(({ ln, st, key }) => {
    const isGlow = key === 'glow-focus';
    const vertical = isGlow && glowFocus.lineVertical(ln, cfg, W, H);
    const rowCls = vertical ? 'vrow' : 'lrow';
    const axis = vertical ? 'translateX' : 'translateY';
    let lineStyle = '';
    if (vertical) {
      const side = glowFocus.lineSide(ln, cfg);
      const pos = side === 'left' ? 'left:10%;right:auto;'
        : side === 'right' ? 'right:10%;left:auto;' : 'left:0;right:0;';
      lineStyle = ` style="${pos}top:50%;bottom:auto;transform:translateY(-50%)"`;
    }
    const scale = st.scale !== undefined ? st.scale : 1;
    const y = st.y || 0;
    const blur = st.blur || 0;
    const op = st.opacity !== undefined ? st.opacity : 1;
    const theme = resolveTheme(st.theme || cfg.theme, st.colors || cfg.colors);
    const filter = blur > 0.1 ? `filter:blur(${blur.toFixed(1)}px);` : '';
    let inner;
    if (st.spans) {
      let gi = 0;
      inner = ln.rows.map(row => `<div class="${rowCls}">` + row.map(ch => {
        const s = st.spans[gi++] || {};
        const sc = s.scale !== undefined ? s.scale : 1;
        const dy = s.y || 0;
        const sb = s.blur || 0;
        const col = s.color || (isGlow ? theme.core : (s.bold ? '#ffd86b' : '#fff'));
        const fw = s.bold ? 900 : (isGlow ? 400 : 700);
        const sop = s.opacity !== undefined ? s.opacity : 1;
        const tr = `transform:${axis}(${dy.toFixed(1)}px) scale(${sc.toFixed(3)});`;
        const fl = sb > 0.1 ? `filter:blur(${sb.toFixed(1)}px);` : '';
        const sh = isGlow ? `text-shadow:0 0 10px ${rgba(theme.core, .95)},`
          + `0 0 26px ${rgba(theme.glow, .9)},`
          + `0 0 54px ${rgba(theme.glow2, .72)},0 2px 10px rgba(0,0,0,.35);` : '';
        return `<span class="ch" style="${tr}${fl}color:${col};font-weight:${fw};opacity:${sop.toFixed(3)};${sh}">${esc(ch)}</span>`;
      }).join('') + '</div>').join('');
    } else {
      inner = ln.rows.map(row => `<div class="${rowCls}">${vertical
        ? Array.from(row).map(ch => `<span class="ch">${esc(ch)}</span>`).join('')
        : esc(row.join(''))}</div>`).join('');
    }
    const deco = isGlow && st.deco ? glowFocus.decoHtml(t || 0, ln, st, cfg, W, H) : '';
    return deco + `<div class="line"${lineStyle}><span class="txt" style="opacity:${op.toFixed(3)};transform:translateY(${y.toFixed(1)}px) scale(${scale.toFixed(3)});${filter}">${inner}</span></div>`;
  }).join('');
}

main().catch(e => { console.error('RENDER_FAIL', e.stack); process.exit(1); });
