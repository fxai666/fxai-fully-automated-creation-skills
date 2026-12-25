const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require('playwright-core');
const { EASE, clamp01, windowPhase } = require('../templates/eases');

function ensureFontFiles(fontFiles, pythonExe) {
  const missing = Object.values(fontFiles).filter(p => !fs.existsSync(p));
  if (!missing.length) return;
  const names = missing.map(p => path.basename(p));
  const skillDir = path.resolve(__dirname, '..', '..', 'fxai-font-install', 'scripts');
  const script = path.join(skillDir, 'install_fonts.py');
  const pyCode = `import sys;sys.path.insert(0,${JSON.stringify(skillDir)});from install_fonts import ensure_fonts;ensure_fonts(${JSON.stringify(names)})`;
  console.log('[ensure] 缺失字体:', names.join(', '), '-> 按清单自动下载');
  execFileSync(pythonExe || 'python', ['-c', pyCode], { stdio: 'inherit' });
}

function defaultFontFiles() {
  const dir = path.resolve(__dirname, '..', '..', 'fxai-common', 'fonts');
  const names = {
    LongCang: 'LongCang-Regular.ttf',
    LiuJian: 'LiuJianMaoCao-Regular.ttf',
    ZhiMang: 'ZhiMangXing-Regular.ttf',
    MaShan: 'MaShanZheng-Regular.ttf',
    Yozai: 'Yozai-Regular.ttf',
    LXGW: 'LXGWWenKai-Regular.ttf',
    Chenyu: 'ChenYuluoyan-Thin.ttf'
  };
  const out = {};
  for (const alias of Object.keys(names)) out[alias] = path.join(dir, names[alias]);
  return out;
}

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
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function cssFont(f) { return `'${f}'`; }

function fontFaces(aliases) {
  return aliases.map(alias =>
    `@font-face{font-family:'${alias}';src:url('fonts/${alias}.ttf') format('truetype')}`
  ).join('\n');
}

function charSpan(ch, st, cls) {
  const tr = `translate(${st.dx.toFixed(1)}px,${st.dy.toFixed(1)}px) scale(${st.scale.toFixed(3)})`;
  return `<span class="${cls}" style="opacity:${st.op.toFixed(3)};filter:blur(${st.blur.toFixed(1)}px);transform:${tr}">${esc(ch)}</span>`;
}

function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s)) {
    h ^= ch.codePointAt(0);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function pickHero(ln, cfg) {
  if (ln.before !== undefined || ln.hero !== undefined || ln.after !== undefined) return ln;
  const chars = Array.from(ln.text || '');
  if (!chars.length) throw new Error('歌词行缺少 text 或 before/hero/after');
  const cols = ln.small_cols || cfg.small_cols || 7;
  const h = hashStr(ln.text);
  let idx;
  if (chars.length > cols + 1) idx = 0;
  else if (chars.length <= 4) idx = h % chars.length;
  else idx = [0, chars.length - 1, Math.floor((chars.length - 1) / 2)][h % 3];
  return Object.assign({}, ln, {
    before: chars.slice(0, idx).join(''),
    hero: chars[idx],
    after: chars.slice(idx + 1).join('')
  });
}

function lineSide(ln, cfg) {
  if (ln.side) return ln.side;
  if (cfg.side) return cfg.side;
  const cols = ln.small_cols || cfg.small_cols || 7;
  const before = Array.from(ln.before || '');
  const after = Array.from(ln.after || '');
  const wraps = before.length > cols || after.length > cols;
  if (wraps) return 'left';
  const text = ln.text || (before.join('') + ln.hero + after.join(''));
  if (Array.from(text).length <= 4) return 'center';
  return hashStr(text) % 2 === 0 ? 'left' : 'right';
}

function pickEntry(ln, cfg, side, box, W, H) {
  const text = ln.text || ln.hero || '';
  const h = hashStr(text + '|entry');
  const P = {
    TL: [0.12, 0.16], TC: [0.50, 0.12], TR: [0.88, 0.16],
    ML: [0.10, 0.50], MR: [0.90, 0.50],
    BL: [0.12, 0.84], BC: [0.50, 0.88], BR: [0.88, 0.84]
  };
  let keys;
  if (side === 'left') keys = ['TL', 'TC', 'TR', 'MR'];
  else if (side === 'right') keys = ['TL', 'TC', 'TR', 'ML'];
  else keys = ['TL', 'TC', 'TR', 'ML', 'MR', 'BL', 'BC', 'BR'];
  const k = keys[h % keys.length];
  const sx = P[k][0] * W, sy = P[k][1] * H;
  return { dx: sx - box.x, dy: sy - box.y, dir: k };
}

function heroState(t, ln, cfg, offset) {
  const w = windowPhase(t, ln.start, ln.end, 0.5, 0.5);
  if (!w) return null;
  const entryDur = ln.entry_dur !== undefined ? ln.entry_dur : (cfg.entry_dur !== undefined ? cfg.entry_dur : 0.9);
  const entryScale = ln.entry_scale !== undefined ? ln.entry_scale : (cfg.entry_scale !== undefined ? cfg.entry_scale : 1.55);
  const yellowLead = ln.yellow_lead !== undefined ? ln.yellow_lead : (cfg.yellow_lead !== undefined ? cfg.yellow_lead : 0.45);

  const ep = clamp01((t - ln.start) / entryDur);
  const ee = EASE.outCubic(ep);
  const hero = {
    op: ee * w.fout,
    blur: (1 - ee) * 6,
    dx: (offset.dx) * (1 - ee),
    dy: (offset.dy) * (1 - ee),
    scale: entryScale + (1 - entryScale) * ee
  };

  const before = Array.from(ln.before || '');
  const after = Array.from(ln.after || '');
  const gap = 0.05;
  const mk = (chars, offsetIndex) => chars.map((ch, i) => {
    const p = clamp01((t - ln.start - yellowLead - (offsetIndex + i) * gap) / 0.5);
    const e = EASE.outCubic(p);
    return {
      op: e * w.fout,
      blur: (1 - e) * 8,
      dx: (1 - e) * -14,
      dy: (1 - e) * 8,
      scale: 1
    };
  });
  return { hero, before: mk(before, 0), after: mk(after, before.length + 1) };
}

function layoutScale(cfg, W) {
  const base = Number(cfg.base_width || 1280);
  const k = Math.min(1, W / base);
  return cfg.scale_min !== undefined ? Math.max(cfg.scale_min, k) : k;
}

function renderHero(st, ln, cfg, opts) {
  const k = cfg._scale || 1;
  const W = Number(cfg.width || 1280);
  const heroSize = (ln.hero_size || cfg.hero_size || 340) * k;
  const rawSmall = ln.small_size || cfg.small_size || 100;
  const smallSize = Math.min(rawSmall, cfg.small_size_max || 100) * k;
  const heroFont = ln.hero_font || cfg.hero_font || 'LongCang';
  const smallFont = cfg.small_font || cfg.hero_font || 'LongCang';
  const cols = ln.small_cols || cfg.small_cols || 7;
  const dySingle = (ln.yellow_dy !== undefined ? ln.yellow_dy : (cfg.yellow_dy !== undefined ? cfg.yellow_dy : -70)) * k;
  const dyMulti = (ln.yellow_dy_multi !== undefined ? ln.yellow_dy_multi : (cfg.yellow_dy_multi !== undefined ? cfg.yellow_dy_multi : 0)) * k;
  const bottomPx = (ln.bottom_px !== undefined ? ln.bottom_px : (cfg.bottom_px !== undefined ? cfg.bottom_px : 52)) * k;

  const before = Array.from(ln.before || '');
  const after = Array.from(ln.after || '');
  const zero = { op: 0, blur: 12, dx: -14, dy: 8, scale: 1 };

  const renderYellow = (chars, states) => {
    if (!chars.length) return '';
    const parts = [];
    const side = lineSide(ln, cfg);
    const heroW = heroSize * 0.62;
    const avail = W - heroW - W * 0.04 - 12;
    const perLine = Math.max(2, Math.min(cols, Math.floor(avail / smallSize)));
    if (chars.length <= perLine) {
      parts.push(`<div class="yline">${chars.map((c, i) => charSpan(c, states[i] || zero, 'ch')).join('')}</div>`);
    } else {
      const lineCount = Math.ceil(chars.length / perLine);
      const size = Math.ceil(chars.length / lineCount);
      for (let li = 0; li < lineCount; li++) {
        const seg = chars.slice(li * size, (li + 1) * size);
        parts.push(`<div class="yline">${seg.map((c, i) => charSpan(c, states[li * size + i] || zero, 'ch')).join('')}</div>`);
      }
    }
    const dy = parts.length > 1 ? dyMulti : dySingle;
    const thin = (cfg.thin !== undefined ? cfg.thin : 0.5) > 0 ? 'filter:url(#thin);' : '';
    return `<span class="yellow${parts.length > 1 ? ' multi' : ''}" style="font-size:${smallSize}px;font-family:${cssFont(smallFont)};${thin}transform:translateY(${dy}px)">${parts.join('')}</span>`;
  };

  const h = st ? st.hero : (opts && opts.rest ? { op: 1, blur: 0, dx: 0, dy: 0, scale: 1 } : zero);
  const heroHtml = `<span class="hero" style="font-family:${cssFont(heroFont)};font-size:${heroSize}px;opacity:${h.op.toFixed(3)};filter:blur(${h.blur.toFixed(1)}px);transform:translate(${h.dx.toFixed(1)}px,${h.dy.toFixed(1)}px) scale(${h.scale.toFixed(3)})">${esc(ln.hero)}</span>`;

  const side = lineSide(ln, cfg);
  const anchor = ln.anchor || cfg.anchor || (side === 'center' ? 'center' : 'bottom');
  const anchorClass = anchor === 'center' ? ' anchor-center' : '';
  const styles = [`bottom:${bottomPx}px`];
  if (side === 'left') styles.push('justify-content:flex-start', 'padding-left:2%');
  else if (side === 'right') styles.push('justify-content:flex-end', 'padding-right:2%');
  const bs = st ? st.before : [], as = st ? st.after : [];
  return `<div class="row${anchorClass}" style="${styles.join(';')}">${renderYellow(before, bs)}${heroHtml}${renderYellow(after, as)}</div>`;
}

function htmlShell(W, H, body, aliases, thin) {
  const thinDef = thin > 0
    ? `<svg width="0" height="0" style="position:absolute"><filter id="thin" x="-20%" y="-20%" width="140%" height="140%"><feMorphology operator="erode" radius="${thin}"/></filter></svg>`
    : '';
  return `<!doctype html><html><head><meta charset="utf-8"><style>
  ${fontFaces(aliases)}
  *{margin:0;padding:0;box-sizing:border-box}
  html,body{width:${W}px;height:${H}px;background:transparent;overflow:hidden}
  #stage{position:relative;width:${W}px;height:${H}px}
  .row{position:absolute;left:0;right:0;bottom:2%;
    display:flex;align-items:flex-end;justify-content:center;gap:6px}
  .row.anchor-center{top:50%;bottom:auto;transform:translateY(-50%);align-items:center}
  .hero{display:inline-block;line-height:0.9;color:#fff;font-weight:400;white-space:nowrap;
    text-shadow:0 0 16px rgba(255,255,255,.7),0 0 44px rgba(255,255,255,.4),0 6px 20px rgba(0,0,0,.5)}
  .yellow{display:inline-flex;color:#ffdf1a;font-weight:400;line-height:1.12}
  .yellow.multi{flex-direction:column}
  .yline{white-space:nowrap}
  .ch{display:inline-block;text-shadow:0 3px 10px rgba(0,0,0,.5)}
  </style></head><body>${thinDef}<div id="stage">${body}</div></body></html>`;
}

async function main() {
  const a = parseArgs(process.argv);
  const cfg = JSON.parse(fs.readFileSync(a.timeline, 'utf-8'));
  const W = Number(cfg.width || 1280), H = Number(cfg.height || 768);
  cfg._scale = layoutScale(cfg, W);
  const fps = Number(cfg.fps || 24), dur = Number(cfg.duration);
  const outDir = path.resolve(a['frames-dir'] || path.join(path.dirname(a.timeline), '_frames_hero'));
  fs.mkdirSync(outDir, { recursive: true });

  let pythonExe = a.python || 'python';
  let chromePath = a.chrome;
  try {
    const gc = JSON.parse(fs.readFileSync(path.join(require('os').homedir(), '.workbuddy', 'fxai_global.json'), 'utf-8'));
    if (gc.python_exe) pythonExe = gc.python_exe;
    if (!chromePath && gc.chrome_path) chromePath = gc.chrome_path;
  } catch (e) {}
  const fontFiles = Object.assign(defaultFontFiles(), cfg.font_files || {});
  ensureFontFiles(fontFiles, pythonExe);

  cfg.lines = cfg.lines.map(ln => {
    const full = pickHero(ln, cfg);
    if (full.text && Array.from(full.before || '').concat([full.hero], Array.from(full.after || '')).join('') !== full.text) {
      throw new Error('题眼字序不匹配，before+hero+after 必须还原原句: ' + full.text);
    }
    return full;
  });

  const webDir = path.join(outDir, '_web');
  const fontDir = path.join(webDir, 'fonts');
  fs.mkdirSync(fontDir, { recursive: true });
  const aliases = Object.keys(fontFiles);
  for (const alias of aliases) {
    const src = fontFiles[alias];
    if (!fs.existsSync(src)) throw new Error('字体文件不存在: ' + src);
    fs.copyFileSync(src, path.join(fontDir, alias + '.ttf'));
  }
  const htmlPath = path.join(webDir, 'render.html');
  fs.writeFileSync(htmlPath, htmlShell(W, H, '', aliases, cfg.thin !== undefined ? cfg.thin : 0.5));

  const commonArgs = ['--no-sandbox', '--force-color-profile=srgb'];
  const args = a.gpu
    ? commonArgs.concat(['--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--enable-zero-copy', '--use-gl=angle', '--use-angle=d3d11'])
    : commonArgs.concat(['--disable-gpu']);
  const browser = await chromium.launch({
    executablePath: chromePath,
    headless: true,
    args
  });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.goto('file:///' + htmlPath.replace(/\\/g, '/'));
  await page.evaluate(() => document.fonts.ready);

  const offsets = [];
  for (const ln of cfg.lines) {
    const body = renderHero(null, ln, cfg, { rest: true });
    await page.evaluate((b) => { document.getElementById('stage').innerHTML = b; }, body);
    const box = await page.evaluate(() => {
      const r = document.querySelector('.hero').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    });
    offsets.push(pickEntry(ln, cfg, lineSide(ln, cfg), box, W, H));
  }

  const total = Math.ceil(dur * fps), pad = String(total).length;
  let blank = null, prevBody = null, prevFp = null, reused = 0;
  for (let f = 0; f < total; f++) {
    const t = f / fps;
    const active = [];
    cfg.lines.forEach((ln, idx) => {
      const st = heroState(t, ln, cfg, offsets[idx]);
      if (st) active.push({ ln, st, idx });
    });
    const fp = path.join(outDir, `f${String(f).padStart(pad, '0')}.png`);
    if (!active.length) {
      if (!blank) {
        // 关键：测量 offsets 时最后一行题眼字残留在 stage 上，必须先清空再截空白帧，
        // 否则这张"空白帧"带着残留字（如末行题眼"全"），被复制到所有前奏/间奏/尾奏帧。
        await page.evaluate(() => { document.getElementById('stage').innerHTML = ''; });
        blank = fp; await page.screenshot({ path: blank, omitBackground: true });
      }
      else fs.copyFileSync(blank, fp);
      prevBody = null;
      continue;
    }
    const body = active.map(({ ln, st }) => renderHero(st, ln, cfg)).join('');
    if (body === prevBody) {
      fs.copyFileSync(prevFp, fp);
      reused++;
    } else {
      await page.evaluate((b) => { document.getElementById('stage').innerHTML = b; }, body);
      await page.screenshot({ path: fp, omitBackground: true });
      prevBody = body;
      prevFp = fp;
    }
    if (f % 48 === 0) process.stderr.write(`frame ${f}/${total} t=${t.toFixed(2)}\n`);
  }
  await browser.close();
  fs.writeFileSync(path.join(outDir, '_meta.json'), JSON.stringify({
    width: W, height: H, fps, frames: total, duration: dur, layout: 'hero-inline',
    web_dir: webDir, fonts_embedded: true
  }, null, 2));
  console.log(`HERO_DONE frames=${total} reused=${reused} rendered=${total - reused} dir=${outDir}`);
}
main().catch(e => { console.error('HERO_FAIL', e.stack); process.exit(1); });
