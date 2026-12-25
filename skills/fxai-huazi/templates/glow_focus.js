// D-06 流光对焦：整句先失焦模糊，再逐字由模糊变清晰，伴随霓虹光晕、
// 弧形流光光带。无星芒、无星点小点装饰。全部状态由 t 纯函数算出，无时钟、无随机数。
const { EASE, clamp01 } = require('./eases');
const { rgba, resolveTheme } = require('./themes');

function num(v, d) { return v === undefined || v === null ? d : Number(v); }

function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s)) {
    h ^= ch.codePointAt(0);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function compute(t, line, cfg) {
  const w = windowPhase(t, line.start, line.end, num(line.fade_in, 0.18), num(line.fade_out, 0.42));
  if (!w) return null;
  const gap = num(line.gap, num(cfg && cfg.gap, 0.085));
  const focusDur = num(line.focus_dur, num(cfg && cfg.focus_dur, 0.55));
  const blurStart = num(line.blur_start, num(cfg && cfg.blur_start, 14));
  const n = line.chars.length;
  const spans = {};
  for (let i = 0; i < n; i++) {
    const p = clamp01((t - line.start - i * gap) / focusDur);
    const e = EASE.outCubic(p);
    const blur = blurStart * (1 - e) + (1 - w.fout) * 4;
    spans[i] = {
      blur,
      opacity: (0.26 + 0.74 * e) * w.fout,
      scale: 1,
      y: (1 - e) * 5
    };
  }
  const trailDur = num(line.trail_dur, num(cfg && cfg.trail_dur, 1.8));
  const tp = clamp01((t - line.start - 0.06) / trailDur);
  const trailAlpha = (tp > 0 && tp < 1) ? Math.pow(Math.sin(tp * Math.PI), 0.65) * w.fout : 0;
  return {
    opacity: w.fout,
    scale: 1,
    y: 0,
    blur: 0,
    spans,
    deco: { trailP: tp, trailAlpha },
    theme: line.theme,
    colors: line.colors
  };
}

function windowPhase(t, start, end, fadeIn, fadeOut) {
  if (t < start || t > end) return null;
  const dur = Math.max(0.001, end - start);
  const fin = fadeIn > 0 ? clamp01((t - start) / fadeIn) : 1;
  const fout = fadeOut > 0 ? clamp01((end - t) / fadeOut) : 1;
  return { p: clamp01((t - start) / dur), fin, fout, alpha: Math.min(fin, fout), dur };
}

// 横竖排自适应：横版画面里短句（默认 ≤6 字）走竖排贴短边，长句走横排；竖版画面反过来。
// vertical=true/false 可强制；缺省或 'auto' 走自适应。
function lineVertical(ln, cfg, W, H) {
  const mode = cfg && cfg.vertical;
  if (mode === true || mode === 'true') return true;
  if (mode === false || mode === 'false') return false;
  if (mode !== undefined && mode !== 'auto' && String(mode).toLowerCase() !== 'auto') {
    return String(mode).toLowerCase() === 'vertical';
  }
  const isWide = Number(W) >= Number(H);
  const n = (ln && ln.chars) ? ln.chars.length : Array.from(String((ln && ln.text) || '')).length;
  const shortLine = n <= num(cfg && cfg.short_line_chars, 6);
  return isWide ? shortLine : !shortLine;
}

// 竖排贴边：按歌词文本哈希确定性选左/右，也可 vertical_side=left|right|center 固定
function lineSide(ln, cfg) {
  const s = String((ln && ln.vertical_side) || (cfg && cfg.vertical_side) || 'auto').toLowerCase();
  if (s === 'left' || s === 'right' || s === 'center') return s;
  return (hashStr(String((ln && ln.text) || '') + '|side') & 1) ? 'left' : 'right';
}

// 流光走位：按歌词文本哈希确定性派生走位 + 弧度幅度，始终贴近文字。
// 横排 → 水平从左到右扫过（上 / 中 / 下）；竖排 → 沿文字列从上到下扫过（左 / 中 / 右）。
// 默认方向固定（横 lr、竖 tb）；如需反向或随机，用 trail_dir = rl|bt|random。
// 同一句每次渲染一致（逐帧可复现），不同句自然错落。
function trailGeometry(ln, cfg, W, H) {
  const h = hashStr(String(ln.text || '') + '|trail|' + (ln.idx || 0));
  const lanes = ['below', 'above', 'through'];
  const laneCfg = String((ln && ln.trail_lane) || (cfg && cfg.trail_lane) || 'random').toLowerCase();
  const lane = lanes.indexOf(laneCfg) >= 0 ? lanes.indexOf(laneCfg) : (h % 3);
  const dirCfg = String((ln && ln.trail_dir) || (cfg && cfg.trail_dir) || 'lr').toLowerCase();
  const flip = (dirCfg === 'rl' || dirCfg === 'bt') ? true
    : (dirCfg === 'lr' || dirCfg === 'tb') ? false
      : (((h >>> 3) & 1) === 1);
  const amp = 0.015 + (((h >>> 6) % 100) / 100) * 0.032;
  const tilt = ((((h >>> 14) % 100) / 100) - 0.5) * 0.05;
  const vertical = lineVertical(ln, cfg, W, H);
  const fs = num(cfg && cfg.font_size, 76) * Math.min(1, W / num(cfg && cfg.base_width, 1280));

  let x0, x1, x2, x3, y0, y1, y2, y3;
  if (vertical) {
    const side = lineSide(ln, cfg);
    const xText = side === 'left' ? W * 0.10 + fs * 0.55
      : side === 'right' ? W * 0.90 - fs * 0.55 : W * 0.5;
    const offX = lane === 0 ? fs * 0.72 : lane === 1 ? -fs * 0.72 : 0;
    const baseX = xText + offX;
    // 弧线开口朝文字侧：流光在左→朝右抱（"(" 形），在右→朝左抱（")" 形），
    // 两端贴近文字、中部向外弯，视觉上把整列文字环抱起来；
    // 穿过文字时走 S 形曲线，左右摆过文字列，不死板
    const hug = lane === 0 ? -1 : lane === 1 ? 1 : (side === 'right' ? -1 : 1);
    const bend = fs * (0.55 + amp * 8);
    const endPull = fs * 0.42;
    const sway = tilt * W * 0.25;
    if (lane === 2) {
      x0 = baseX - hug * bend * 0.55 + sway;
      x3 = baseX + hug * bend * 0.55 - sway;
      x1 = baseX + hug * bend;
      x2 = baseX - hug * bend;
    } else {
      x0 = baseX + hug * endPull + sway;
      x3 = baseX + hug * endPull - sway;
      x1 = baseX - hug * bend + sway * 0.4;
      x2 = baseX - hug * bend * 0.85 - sway * 0.4;
    }
    y0 = H * (0.08 + (((h >>> 20) % 8) / 100));
    y3 = H * (0.84 + (((h >>> 24) % 8) / 100));
    y1 = y0 + (y3 - y0) * 0.34;
    y2 = y0 + (y3 - y0) * 0.68;
    if (flip) {
      const cy = (y0 + y3) / 2;
      y0 = 2 * cy - y0; y1 = 2 * cy - y1;
      y2 = 2 * cy - y2; y3 = 2 * cy - y3;
    }
  } else {
    let bp = 34;
    if (cfg && cfg.bottom !== undefined && cfg.bottom !== null) {
      const b = String(cfg.bottom);
      if (b.endsWith('px')) bp = 100 * (1 - parseFloat(b) / H);
      else bp = parseFloat(b);
      if (!isFinite(bp)) bp = 34;
    }
    const yText = H * (1 - bp / 100);
    const off = lane === 0 ? fs * 0.56 : lane === 1 ? -fs * 1.20 : -fs * 0.48;
    const baseY = yText + off;
    y0 = baseY + tilt * H * 0.5;
    y3 = baseY - tilt * H * 0.5;
    y1 = baseY + (amp + tilt * 0.3) * H;
    y2 = baseY + (-amp * 0.55 + tilt * 0.4) * H;
    x0 = W * (0.06 + (((h >>> 20) % 10) / 100));
    x3 = W * (0.85 + (((h >>> 24) % 10) / 100));
    x1 = x0 + (x3 - x0) * 0.34;
    x2 = x0 + (x3 - x0) * 0.68;
    if (flip) { x0 = W - x0; x1 = W - x1; x2 = W - x2; x3 = W - x3; }
  }
  const pathD = `M ${x0.toFixed(1)} ${y0.toFixed(1)} Q ${x1.toFixed(1)} ${y1.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)} T ${x3.toFixed(1)} ${y3.toFixed(1)}`;
  return { pathD, x3, y3, lane, flip, vertical };
}

function decoHtml(t, ln, st, cfg, W, H) {
  const d = st.deco;
  if (!d || d.trailAlpha <= 0.001) return '';
  const theme = resolveTheme(st.theme || (cfg && cfg.theme), st.colors || (cfg && cfg.colors));
  const uid = 'gf' + (ln.idx || 0);
  const geo = trailGeometry(ln, cfg, W, H);
  const pathD = geo.pathD;
  const dash = (1000 * (1 - d.trailP)).toFixed(1);

  let parts = [];
  parts.push(`<svg class="gf-deco" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg">`);
  parts.push(`<defs>
    <filter id="${uid}blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="6"/></filter>
    <linearGradient id="${uid}grad" ${geo.vertical ? `x1="0" y1="${geo.flip ? 1 : 0}" x2="0" y2="${geo.flip ? 0 : 1}"` : `x1="${geo.flip ? 1 : 0}" y1="0" x2="${geo.flip ? 0 : 1}" y2="0"`}>
      <stop offset="0%" stop-color="${theme.trail}" stop-opacity="0"/>
      <stop offset="35%" stop-color="${theme.trail}" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="${theme.trail}" stop-opacity="1"/>
    </linearGradient>
  </defs>`);

  parts.push(`<g opacity="${d.trailAlpha.toFixed(3)}">`);
  parts.push(`<path d="${pathD}" fill="none" stroke="url(#${uid}grad)" stroke-width="18" stroke-linecap="round"
    pathLength="1000" stroke-dasharray="1000" stroke-dashoffset="${dash}" filter="url(#${uid}blur)" opacity="0.8"/>`);
  parts.push(`<path d="${pathD}" fill="none" stroke="url(#${uid}grad)" stroke-width="3.2" stroke-linecap="round"
    pathLength="1000" stroke-dasharray="1000" stroke-dashoffset="${dash}"/>`);
  parts.push('</g>');
  parts.push('</svg>');
  return parts.join('');
}

module.exports = { compute, decoHtml, lineVertical, lineSide, hashStr, windowPhase };
