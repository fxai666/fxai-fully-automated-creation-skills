// 由 fxai-common/subtitle_style_set.py --export-js 生成，色系唯一真相源在公共样式集。
// 颜色全部可覆盖（timeline.colors / line.colors / CLI --color --glow --trail）。
const THEMES = {
  "pink-purple": {
    "label": "粉紫流光（参考款）",
    "core": "#fff4fc",
    "glow": "#ff74e2",
    "glow2": "#a478ff",
    "trail": "#e6f6ff",
    "sparkle": "#ffffff",
    "outline": "#0e3f3a"
  },
  "sakura": {
    "label": "樱粉（甜美/情感）",
    "core": "#fff5f8",
    "glow": "#ff8fbe",
    "glow2": "#ff5f9e",
    "trail": "#fff0f6",
    "sparkle": "#ffffff",
    "outline": "#3c1e2e"
  },
  "ice": {
    "label": "冰蓝（清冷/空灵）",
    "core": "#f2fbff",
    "glow": "#62d8ff",
    "glow2": "#7f9bff",
    "trail": "#e6faff",
    "sparkle": "#ffffff",
    "outline": "#182846"
  },
  "mint": {
    "label": "薄荷青（解说/全局默认款）",
    "core": "#e8fbf5",
    "glow": "#6bf0c4",
    "glow2": "#5cc9ff",
    "trail": "#e8fff6",
    "sparkle": "#ffffff",
    "outline": "#0e3f3a"
  },
  "gold": {
    "label": "香槟金（大气/副歌感）",
    "core": "#fff9e8",
    "glow": "#ffd46b",
    "glow2": "#ff9f45",
    "trail": "#fff3d4",
    "sparkle": "#fffbe8",
    "outline": "#46320e"
  },
  "cream": {
    "label": "奶油暖黄（温馨/怀旧向）",
    "core": "#fffaf0",
    "glow": "#ffdca0",
    "glow2": "#f0a868",
    "trail": "#fff4e2",
    "sparkle": "#ffffff",
    "outline": "#462810"
  },
  "white": {
    "label": "经典白（纯净/克制）",
    "core": "#ffffff",
    "glow": "#d9ecff",
    "glow2": "#b9d2ff",
    "trail": "#ffffff",
    "sparkle": "#ffffff",
    "outline": "#1c1a18"
  }
};

function hexRgb(s) {
  const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(String(s || '').trim());
  if (!m) return null;
  let h = m[1];
  if (h.length === 3) h = h.split('').map(c => c + c).join('');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

function rgba(hex, a) {
  const c = hexRgb(hex) || [255, 255, 255];
  return `rgba(${c[0]},${c[1]},${c[2]},${a})`;
}

function resolveTheme(name, override) {
  const base = THEMES[name] || THEMES['pink-purple'];
  const o = override || {};
  return {
    name: name && THEMES[name] ? name : 'pink-purple',
    label: base.label,
    core: o.core || o.color || base.core,
    glow: o.glow || base.glow,
    glow2: o.glow2 || base.glow2,
    trail: o.trail || base.trail,
    sparkle: o.sparkle || base.sparkle,
    outline: o.outline || base.outline || '#0e3f3a'
  };
}

module.exports = { THEMES, resolveTheme, rgba, hexRgb };
