const { EASE, windowPhase } = require('./eases');
const glowFocus = require('./glow_focus');

const PRESETS = {
  'fly-scale': {
    name: 'D-01 文字飞入飞出（由大缩小 / 由小放大）',
    compute(t, line) {
      const w = windowPhase(t, line.start, line.end, 0.28, 0.28);
      if (!w) return null;
      const enter = EASE.outBack(w.fin);
      const exit = EASE.inCubic(w.fout);
      const scale = (0.6 + 0.4 * enter) * (0.7 + 0.3 * exit);
      const y = (1 - enter) * 40 - (1 - exit) * 30;
      return { opacity: w.alpha, scale, y, blur: (1 - enter) * 6 };
    }
  },
  'keyword-pop': {
    name: 'D-02 关键词放大高亮',
    compute(t, line) {
      const w = windowPhase(t, line.start, line.end, 0.3, 0.3);
      if (!w) return null;
      const base = EASE.outCubic(w.fin) * w.fout;
      const kw = line.keywordIndex;
      const out = { opacity: w.alpha, scale: 1, y: 0, blur: 0, spans: {} };
      for (let i = 0; i < line.chars.length; i++) {
        if (i === kw) {
          const pop = EASE.outBack(clamp01((t - line.start - 0.1) / 0.35));
          out.spans[i] = { scale: 1 + 0.45 * pop * w.fout, bold: true, opacity: w.alpha };
        } else {
          out.spans[i] = { scale: 1, opacity: w.alpha * 0.82 };
        }
      }
      return out;
    }
  },
  'rise-fade': {
    name: 'D-03 逐行上浮淡入（基础款）',
    compute(t, line) {
      const w = windowPhase(t, line.start, line.end, 0.35, 0.35);
      if (!w) return null;
      const e = EASE.outCubic(w.fin) * w.fout;
      return { opacity: w.alpha, scale: 1, y: (1 - e) * 24, blur: 0 };
    }
  },
  'stagger-fly': {
    name: 'D-04 逐字由大缩小弹入（逐字回弹）',
    compute(t, line) {
      const w = windowPhase(t, line.start, line.end, 0.3, 0.35);
      if (!w) return null;
      const n = line.chars.length;
      const gap = 0.055;
      const out = { opacity: w.fout, scale: 1, y: 0, blur: 0, spans: {} };
      for (let i = 0; i < n; i++) {
        const t0 = line.start + i * gap;
        const p = clamp01((t - t0) / 0.42);
        const e = EASE.outBack(p);
        const sc = 1.9 - 0.9 * e;
        const op = clamp01(p * 2.4) * w.fout;
        const dy = (1 - e) * -22;
        const isKw = i === line.keywordIndex;
        out.spans[i] = {
          scale: sc,
          opacity: op,
          y: dy,
          bold: isKw,
          color: isKw ? '#ffd86b' : null
        };
      }
      return out;
    }
  },
  'karaoke': {
    name: 'D-05 逐字依次点亮（卡拉OK 变色）',
    compute(t, line) {
      const w = windowPhase(t, line.start, line.end, 0.25, 0.3);
      if (!w) return null;
      const n = line.chars.length;
      const span = Math.max(0.001, (line.end - line.start - 0.5) / n);
      const out = { opacity: w.fout, scale: 1, y: 0, blur: 0, spans: {} };
      for (let i = 0; i < n; i++) {
        const litAt = line.start + 0.25 + i * span;
        const lp = clamp01((t - litAt) / 0.18);
        const e = EASE.outCubic(lp);
        out.spans[i] = {
          scale: 1 + 0.18 * Math.sin(lp * Math.PI),
          opacity: w.fout,
          y: -4 * e,
          bold: lp > 0.5,
          color: lp > 0 ? '#ffd86b' : '#ffffff'
        };
      }
      return out;
    }
  },
  'glow-focus': {
    name: 'D-06 流光对焦（模糊逐字清晰 + 霓虹光晕 + 流光光带）',
    compute(t, line, cfg) { return glowFocus.compute(t, line, cfg); }
  }
};

function clamp01(x) { return Math.max(0, Math.min(1, x)); }

module.exports = { PRESETS };
