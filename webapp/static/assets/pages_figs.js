/* 数据作图：图库（按图的用途选）→ 工作台（选数据、映射字段、出图）→ 我的图表。
 *
 * 为什么单独一个文件而不是塞进 pages.js
 * ------------------------------------
 * pages.js 是「一条命令一张表单」的工程视角；这里是「一张图一次点击」的医生视角：
 * 卡片、缩略图、字段只有 2–4 个、参数预置。两者共享 core.js 的 api/toast/modal，
 * 但不共享渲染逻辑，硬合并只会让两边都变难改。
 *
 * 数据与状态
 * ----------
 * 图库目录来自 /api/charts/catalog（模板 + 字段 + 预置参数都在后端）；
 * 收藏与「我的图表」存 localStorage —— 这是本机个人偏好，不上传、不进数据库。
 */
'use strict';

const FIG_PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860', '#DA8BC3', '#8C8C8C'];

const FigStore = {
  load(key, dft) {
    try {
      const v = JSON.parse(localStorage.getItem(key) || 'null');
      return v == null ? dft : v;
    } catch (e) { return dft; }
  },
  save(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) { /* 隐私模式忽略 */ }
  },
};

const FigState = {
  catalog: null,
  abilities: null,
  // 计算引擎状态（目前只有 R）：图库渲染时据此把「R 卡」标灰，
  // 免得用户点进去才看到「本机没找到 Rscript」
  engine: null,
  repaint: null,
  view: 'gallery',        // gallery | abilities
  fav: FigStore.load('kunai.fig.fav', []),
  mine: FigStore.load('kunai.fig.mine', []),
  // 最近打开的卡片 id（新的在前，最多 12 个）：图库顶部「最近打开」一排用
  recent: FigStore.load('kunai.fig.recent', []),
  cat: 'all',
  kw: '',
  onlyFav: false,
};

/* ============================ 缩略图 ============================ */
/* 纯 SVG 手绘示意：不下载图片、不依赖字体，先让人认出「这是哪类图」。
 * 缩略图不是数据预览 —— 换成真实缩略图需要后端逐图渲染，成本高且会误导
 * （用户以为预览就是结果）。 */
function _lcg(seed) {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

function _svg(inner, label) {
  return '<svg viewBox="0 0 160 100" class="thumb" role="img" aria-label="' + esc(label || '') + '">'
    + '<rect x="0" y="0" width="160" height="100" rx="6" fill="#fff"></rect>'
    + inner + '</svg>';
}

const Thumbs = {
  /* 3D 曲面：三层色带拼出一个山包 + 盒子轮廓，别的不画 */
  surface(seed) {
    const bands = [
      { c: '#2c7bb6', y: 74 },
      { c: '#7fc7bd', y: 64 },
      { c: '#f2cf63', y: 54 },
      { c: '#e2603f', y: 44 },
    ];
    let s = '';
    bands.forEach((b, k) => {
      s += '<path d="M22,' + (b.y + 8) + ' C48,' + (b.y - 16 + k * 2) + ' 66,' + (b.y - 2)
        + ' 84,' + (b.y - 20 + k * 3) + ' C104,' + (b.y - 34 + k * 3) + ' 126,' + (b.y - 4)
        + ' 140,' + (b.y + 4) + ' L140,' + (b.y + 16) + ' L22,' + (b.y + 16) + ' Z" fill="' + b.c
        + '" opacity="' + (0.85 - k * 0.06) + '"/>';
    });
    s += '<path d="M22,38 L140,38 L140,86 L22,86 Z" fill="none" stroke="#c9d0dd" stroke-width="0.8"/>'
      + '<path d="M22,86 L40,94 L158,94 L140,86" fill="none" stroke="#c9d0dd" stroke-width="0.8"/>'
      + '<path d="M140,38 L158,46 L158,94" fill="none" stroke="#c9d0dd" stroke-width="0.8"/>';
    return _svg(s, '3D 曲面图');
  },
  bar(seed) {
    const rnd = _lcg(seed), n = 5, w = 18;
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    for (let i = 0; i < n; i++) {
      const h = 18 + rnd() * 52;
      s += '<rect x="' + (22 + i * 25) + '" y="' + (86 - h) + '" width="' + w + '" height="' + h
        + '" rx="2" fill="' + FIG_PAL[i % FIG_PAL.length] + '" opacity="0.88"></rect>';
      s += '<line x1="' + (22 + i * 25 + w / 2) + '" y1="' + (86 - h - 6) + '" x2="'
        + (22 + i * 25 + w / 2) + '" y2="' + (86 - h) + '" stroke="#5b6472" stroke-width="1.4"/>';
    }
    return _svg(s, '柱状图');
  },
  grouped(seed) {
    const rnd = _lcg(seed), n = 4, w = 8;
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    for (let i = 0; i < n; i++) {
      for (let g = 0; g < 3; g++) {
        const h = 16 + rnd() * 50;
        s += '<rect x="' + (24 + i * 30 + g * 9) + '" y="' + (86 - h) + '" width="' + w
          + '" height="' + h + '" rx="1.5" fill="' + FIG_PAL[g] + '" opacity="0.85"></rect>';
      }
    }
    return _svg(s, '分组柱状图');
  },
  stacked(seed) {
    const rnd = _lcg(seed), n = 4;
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    for (let i = 0; i < n; i++) {
      let y = 86;
      for (let g = 0; g < 3; g++) {
        const h = 14 + rnd() * 18;
        s += '<rect x="' + (24 + i * 30) + '" y="' + (y - h) + '" width="20" height="' + h
          + '" rx="1" fill="' + FIG_PAL[g] + '" opacity="0.9"></rect>';
        y -= h;
      }
    }
    return _svg(s, '堆叠柱状图');
  },
  barh(seed) {
    const rnd = _lcg(seed), n = 5;
    let s = '<line x1="16" y1="12" x2="16" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    for (let i = 0; i < n; i++) {
      const w = 20 + rnd() * 100;
      s += '<rect x="18" y="' + (18 + i * 14) + '" width="' + w + '" height="9" rx="2" fill="'
        + FIG_PAL[i % FIG_PAL.length] + '" opacity="0.88"></rect>';
    }
    return _svg(s, '条形图');
  },
  dist(seed, kind) {
    const rnd = _lcg(seed);
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    if (kind === 'hist') {
      for (let i = 0; i < 11; i++) {
        const h = 12 + Math.sin(i / 2.2) * 22 + rnd() * 12 + 26;
        s += '<rect x="' + (20 + i * 11.4) + '" y="' + (86 - h) + '" width="10" height="' + h
          + '" fill="' + FIG_PAL[0] + '" opacity="0.72" rx="1"></rect>';
      }
    } else if (kind === 'ecdf') {
      let d = 'M18,86', y = 86;
      for (let i = 0; i < 9; i++) {
        const x1 = 18 + i * 14, y2 = 86 - (i + 1) * 8;
        d += ' L' + x1 + ',' + y + ' L' + x1 + ',' + y2;
        y = y2;
      }
      d += ' L146,' + y;
      s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="2"></path>';
    } else if (kind === 'qq') {
      s += '<line x1="22" y1="84" x2="80" y2="20" stroke="#c9d0dd" stroke-width="1.2" stroke-dasharray="3 3"/>';
      for (let i = 0; i < 16; i++) {
        const t = i / 15;
        s += '<circle cx="' + (22 + t * 104) + '" cy="' + (84 - t * 66 + (rnd() - .5) * 14)
          + '" r="1.8" fill="' + FIG_PAL[0] + '" opacity="0.8"></circle>';
      }
    } else {
      // 箱线 / 小提琴 / 雨云：三组分布的横向示意
      for (let g = 0; g < 3; g++) {
        const cx = 42 + g * 38, w = kind === 'violin' || kind === 'raincloud' ? 26 : 18;
        if (kind === 'violin' || kind === 'raincloud') {
          s += '<path d="M' + cx + ',24 C' + (cx + w) + ',38 ' + (cx + w) + ',70 ' + cx + ',80 C'
            + (cx - w) + ',70 ' + (cx - w) + ',38 ' + cx + ',24 Z" fill="' + FIG_PAL[g]
            + '" opacity="0.28"></path>';
        }
        s += '<rect x="' + (cx - 9) + '" y="36" width="18" height="32" rx="2" fill="none" stroke="'
          + FIG_PAL[g] + '" stroke-width="1.6"></rect>';
        s += '<line x1="' + (cx - 9) + '" y1="36" x2="' + (cx + 9) + '" y2="36" stroke="' + FIG_PAL[g] + '" stroke-width="1.6"/>';
        s += '<line x1="' + (cx - 9) + '" y1="68" x2="' + (cx + 9) + '" y2="68" stroke="' + FIG_PAL[g] + '" stroke-width="1.6"/>';
        s += '<line x1="' + cx + '" y1="28" x2="' + cx + '" y2="76" stroke="' + FIG_PAL[g] + '" stroke-width="1.3"/>';
        s += '<line x1="' + (cx - 5) + '" y1="52" x2="' + (cx + 5) + '" y2="52" stroke="' + FIG_PAL[g] + '" stroke-width="2.2"/>';
      }
    }
    return _svg(s, '分布图');
  },
  scatter(seed, kind) {
    const rnd = _lcg(seed);
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>'
      + '<line x1="16" y1="86" x2="16" y2="14" stroke="#c9d0dd" stroke-width="1"/>';
    if (kind === 'volcano' || kind === 'manhattan') {
      for (let i = 0; i < 46; i++) {
        const x = 20 + rnd() * 122, y = 80 - Math.abs(rnd() - .5) * 100 * rnd();
        const up = x > 78;
        s += '<circle cx="' + x + '" cy="' + y + '" r="1.6" fill="'
          + (kind === 'manhattan' ? FIG_PAL[i % FIG_PAL.length] : (up ? '#C44E52' : '#4C72B0'))
          + '" opacity="0.75"></circle>';
      }
      s += '<line x1="78" y1="14" x2="78" y2="86" stroke="#c9d0dd" stroke-dasharray="3 3"></line>';
    } else if (kind === 'paired') {
      for (let i = 0; i < 9; i++) {
        const y1 = 30 + rnd() * 44, y2 = y1 + (rnd() - .65) * 26;
        s += '<line x1="52" y1="' + y1 + '" x2="108" y2="' + y2 + '" stroke="#b9c2d4" stroke-width="1"></line>'
          + '<circle cx="52" cy="' + y1 + '" r="2.6" fill="' + FIG_PAL[0] + '"></circle>'
          + '<circle cx="108" cy="' + y2 + '" r="2.6" fill="' + FIG_PAL[1] + '"></circle>';
      }
    } else {
      const bubble = kind === 'bubble';
      for (let i = 0; i < 26; i++) {
        const x = 24 + rnd() * 116, y = 80 - rnd() * 60;
        s += '<circle cx="' + x + '" cy="' + y + '" r="' + (bubble ? 2 + rnd() * 5 : 2)
          + '" fill="' + FIG_PAL[bubble ? Math.floor(rnd() * 5) : 0] + '" opacity="0.7"></circle>';
      }
      if (kind === 'scatter') {
        s += '<line x1="24" y1="76" x2="138" y2="26" stroke="#C44E52" stroke-width="1.4" stroke-dasharray="4 3"></line>';
      }
    }
    return _svg(s, '散点图');
  },
  /* 3D 散点：一个正中透视角的小盒子 + 几颗彩色点，替掉“二维散点 + 斜线”的旧缩略 */
  scat3d(seed) {
    const rnd = _lcg(seed || 11);
    const P = (u, v, w) => [26 + 86 * u + 28 * v, 80 - 10 * u - 30 * v - 38 * w];
    const pt = (a) => a[0].toFixed(1) + ',' + a[1].toFixed(1);
    const _ln = (a, b) => '<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1)
      + '" x2="' + b[0].toFixed(1) + '" y2="' + b[1].toFixed(1)
      + '" stroke="#fff" stroke-width="1" opacity="0.9"/>';
    let s = '';
    s += '<polygon points="' + [P(0, 0, 0), P(1, 0, 0), P(1, 1, 0), P(0, 1, 0)].map(pt).join(' ')
      + '" fill="#f1f3f7" stroke="#d3d9e3" stroke-width="1"/>';
    s += '<polygon points="' + [P(0, 0, 0), P(0, 1, 0), P(0, 1, 1), P(0, 0, 1)].map(pt).join(' ')
      + '" fill="#e9ecf2" stroke="#d3d9e3" stroke-width="1"/>';
    s += '<polygon points="' + [P(0, 1, 0), P(1, 1, 0), P(1, 1, 1), P(0, 1, 1)].map(pt).join(' ')
      + '" fill="#eef0f5" stroke="#d3d9e3" stroke-width="1"/>';
    for (let i = 0; i <= 4; i++) {
      const t = i / 4;
      s += _ln(P(t, 0, 0), P(t, 1, 0)) + _ln(P(0, t, 0), P(1, t, 0)) + _ln(P(t, 1, 0), P(t, 1, 1));
    }
    for (let i = 0; i < 12; i++) {
      const p = P(0.08 + rnd() * 0.84, 0.08 + rnd() * 0.84, 0.05 + rnd() * 0.9);
      s += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="1.9" fill="'
        + FIG_PAL[i % FIG_PAL.length] + '" opacity="0.95"/>';
    }
    return _svg(s, '3D 散点图');
  },
  /* 三维散点图·色阶与尺寸：透视盒子 + 五色气泡 + 三面墙上的投影小点 */
  scat3dMap(seed) {
    const rnd = _lcg(seed || 7);
    const pal = ['#0761dd', '#815d9b', '#fa5858', '#de3232', '#c10b0b'];
    const D0 = [80, 50], A0 = [22, 74], C0 = [143, 68], T0 = [80, 8];   /* 远下 / 左下 / 右下 / 远上 */
    const P = (u, v, w) => [
      D0[0] + (A0[0] - D0[0]) * u + (C0[0] - D0[0]) * v + 0 * w,
      D0[1] + (A0[1] - D0[1]) * u + (C0[1] - D0[1]) * v + (T0[1] - D0[1]) * w,
    ];
    const pt = (a) => a[0].toFixed(1) + ',' + a[1].toFixed(1);
    const poly = (pts, fill, op) => '<polygon points="' + pts.map(pt).join(' ') + '" fill="' + fill
      + '" opacity="' + op + '"/>';
    const seg = (a, b) => '<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
      + '" y2="' + b[1].toFixed(1) + '" stroke="#fff" stroke-width="0.9" opacity="0.85"/>';
    let s = '<defs><linearGradient id="s3dcm' + (seed || 7) + '" x1="0" y1="0" x2="0" y2="1">'
      + '<stop offset="0" stop-color="#1ba9e8"/><stop offset="1" stop-color="#9c9a80"/></linearGradient></defs>'
      + '<rect x="0" y="0" width="160" height="100" rx="6" fill="url(#s3dcm' + (seed || 7) + ')"/>';
    s += poly([P(0, 0, 0), P(1, 0, 0), P(1, 0, 1), P(0, 0, 1)], '#fff', 0.05)
      + poly([P(0, 0, 0), P(0, 1, 0), P(0, 1, 1), P(0, 0, 1)], '#fff', 0.05)
      + poly([P(0, 0, 0), P(1, 0, 0), P(1, 1, 0), P(0, 1, 0)], '#fff', 0.04);
    for (let i = 0; i <= 4; i++) {
      const t = i / 4;
      s += seg(P(t, 0, 0), P(t, 0, 1)) + seg(P(0, 0, t), P(1, 0, t));
      s += seg(P(0, t, 0), P(0, t, 1)) + seg(P(0, 0, t), P(0, 1, t));
      s += seg(P(t, 0, 0), P(t, 1, 0)) + seg(P(0, t, 0), P(1, t, 0));
    }
    for (let i = 0; i < 12; i++) {
      const u = 0.12 + rnd() * 0.76, v = 0.12 + rnd() * 0.76, w = 0.2 + rnd() * 0.7;
      const p = P(u, v, w);
      s += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + (1.8 + rnd() * 2.2).toFixed(1)
        + '" fill="' + pal[Math.min(4, Math.floor(rnd() * 5))] + '" stroke="#e8eaf0" stroke-width="0.5"/>';
    }
    for (let i = 0; i < 12; i++) {
      const p = P(0.12 + rnd() * 0.76, 0.12 + rnd() * 0.76, 0);
      s += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="1" fill="#ff1a1a"/>';
    }
    return _svg(s, '三维散点图');
  },
  line(seed, kind) {
    const rnd = _lcg(seed);
    let s = '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd" stroke-width="1"/>';
    if (kind === 'roc') {
      s += '<line x1="16" y1="86" x2="148" y2="86" stroke="#c9d0dd"></line>'
        + '<line x1="16" y1="86" x2="16" y2="14" stroke="#c9d0dd"></line>'
        + '<path d="M16,86 C46,26 92,18 146,18" fill="none" stroke="' + FIG_PAL[3] + '" stroke-width="2"></path>'
        + '<line x1="16" y1="86" x2="146" y2="18" stroke="#b9c2d4" stroke-dasharray="3 3"></line>';
    } else if (kind === 'calib') {
      s += '<line x1="20" y1="84" x2="140" y2="20" stroke="#b9c2d4" stroke-dasharray="3 3"></line>';
      let d = 'M20,82';
      for (let i = 1; i <= 6; i++) d += ' L' + (20 + i * 20) + ',' + (80 - i * 10 - rnd() * 6);
      s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="1.8"></path>';
    } else if (kind === 'km') {
      let d = 'M18,26', y = 26;
      for (let i = 0; i < 7; i++) {
        const x1 = 18 + i * 17, y2 = y + 6 + i * 3.4;
        d += ' L' + x1 + ',' + y + ' L' + x1 + ',' + y2;
        y = y2;
      }
      s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="2"></path>'
        + '<path d="M18,26 L36,26 L36,40 L56,40 L56,52 L78,52 L78,62 L104,62 L104,70 L146,70"'
        + ' fill="none" stroke="' + FIG_PAL[3] + '" stroke-width="2" opacity="0.85"></path>';
    } else if (kind === 'pca' || kind === 'funnel') {
      for (let i = 0; i < 8; i++) {
        const h = 62 - i * 6.4;
        s += '<rect x="' + (22 + i * 15) + '" y="' + (86 - h) + '" width="10" height="' + h
          + '" rx="1.5" fill="' + FIG_PAL[0] + '" opacity="' + (0.85 - i * 0.07) + '"></rect>';
      }
    } else if (kind === 'cluster') {
      s += '<path d="M18,80 C34,80 34,42 46,42 C58,42 58,62 70,62" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="1.6"></path>'
        + '<path d="M70,62 C84,62 84,30 96,30 C110,30 110,50 122,50 C134,50 134,74 144,74" fill="none" stroke="' + FIG_PAL[2] + '" stroke-width="1.6"></path>';
    } else if (kind === 'gsea') {
      let d = 'M18,84';
      for (let i = 1; i <= 12; i++) d += ' L' + (18 + i * 10.7) + ',' + (84 - Math.pow(i / 12, 2.4) * 58 - rnd() * 6);
      d += ' L146,26';
      s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[2] + '" stroke-width="2"></path>';
      for (let i = 0; i < 18; i++) {
        const x = 20 + rnd() * 120;
        const hh = 3 + rnd() * 7;
        s += '<line x1="' + x + '" y1="86" x2="' + x + '" y2="' + (86 - hh) + '" stroke="' + FIG_PAL[3]
          + '" stroke-width="1.4" opacity="0.8"></line>';
      }
    } else {
      // 折线 / 面积 / 轨迹
      const n = 6;
      for (let g = 0; g < 2; g++) {
        let d = '';
        for (let i = 0; i < n; i++) {
          const x = 20 + i * 23, y = 26 + g * 14 + Math.sin(i * 1.1 + g) * 12 + rnd() * 8;
          d += (i ? ' L' : 'M') + x + ',' + y;
        }
        if (kind === 'area') {
          s += '<path d="' + d + ' L135,86 L20,86 Z" fill="' + FIG_PAL[g] + '" opacity="0.25"></path>';
        }
        s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[g] + '" stroke-width="1.8"></path>';
      }
    }
    return _svg(s, '曲线图');
  },
  pie(seed, kind) {
    if (kind === 'treemap') {
      return _svg('<rect x="18" y="16" width="62" height="66" rx="3" fill="' + FIG_PAL[0] + '" opacity="0.85"></rect>'
        + '<rect x="82" y="16" width="34" height="38" rx="3" fill="' + FIG_PAL[1] + '" opacity="0.85"></rect>'
        + '<rect x="118" y="16" width="26" height="24" rx="3" fill="' + FIG_PAL[2] + '" opacity="0.85"></rect>'
        + '<rect x="118" y="42" width="26" height="40" rx="3" fill="' + FIG_PAL[3] + '" opacity="0.85"></rect>'
        + '<rect x="82" y="56" width="34" height="26" rx="3" fill="' + FIG_PAL[4] + '" opacity="0.85"></rect>', '树图');
    }
    const donut = kind === 'donut';
    let s = '<circle cx="76" cy="50" r="30" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="' + (donut ? 16 : 30)
      + '" stroke-dasharray="' + (donut ? '57 200' : '57 200') + '" transform="rotate(-90 76 50)"></circle>'
      + '<circle cx="76" cy="50" r="30" fill="none" stroke="' + FIG_PAL[1] + '" stroke-width="' + (donut ? 16 : 30)
      + '" stroke-dasharray="42 200" transform="rotate(58 76 50)"></circle>'
      + '<circle cx="76" cy="50" r="30" fill="none" stroke="' + FIG_PAL[2] + '" stroke-width="' + (donut ? 16 : 30)
      + '" stroke-dasharray="30 200" transform="rotate(154 76 50)"></circle>'
      + '<circle cx="76" cy="50" r="30" fill="none" stroke="' + FIG_PAL[3] + '" stroke-width="' + (donut ? 16 : 30)
      + '" stroke-dasharray="22 200" transform="rotate(238 76 50)"></circle>';
    if (donut) s += '<text x="76" y="55" text-anchor="middle" font-size="12" fill="#5b6472">100%</text>';
    return _svg(s, donut ? '环形图' : '饼图');
  },
  heat(seed, kind) {
    const rnd = _lcg(seed), n = 7, cell = 14;
    let s = '';
    const warm = ['#f3d7cf', '#e9b6a5', '#d98a72', '#c25f47', '#a33a2a', '#7d2418'];
    const cool = ['#dbe7f5', '#b6cdea', '#8cb0da', '#5f8cc4', '#3f6ba8', '#2b4b7d'];
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = rnd();
        const c = v > .5 ? warm[Math.min(5, Math.floor((v - .5) * 12))] : cool[Math.min(5, Math.floor(v * 12))];
        if (kind === 'oncoplot' && rnd() > .55) {
          s += '<rect x="' + (26 + j * cell) + '" y="' + (16 + i * cell) + '" width="' + (cell - 1.5)
            + '" height="' + (cell - 1.5) + '" fill="#eef1f6"></rect>';
          continue;
        }
        s += '<rect x="' + (26 + j * cell) + '" y="' + (16 + i * cell) + '" width="' + (cell - 1.5)
          + '" height="' + (cell - 1.5) + '" fill="' + c + '"></rect>';
      }
    }
    // 左侧树状图
    s += '<path d="M22,20 L22,44 M14,26 L22,26 M14,38 L22,38 M14,26 L14,38" stroke="#9aa4b5" fill="none" stroke-width="1"></path>';
    return _svg(s, '热图');
  },
  flow(seed, kind) {
    const rnd = _lcg(seed);
    if (kind === 'sankey') {
      return _svg('<rect x="18" y="18" width="8" height="26" fill="' + FIG_PAL[0] + '"></rect>'
        + '<rect x="18" y="52" width="8" height="30" fill="' + FIG_PAL[1] + '"></rect>'
        + '<rect x="76" y="20" width="8" height="20" fill="' + FIG_PAL[2] + '"></rect>'
        + '<rect x="76" y="48" width="8" height="14" fill="' + FIG_PAL[3] + '"></rect>'
        + '<rect x="76" y="68" width="8" height="14" fill="' + FIG_PAL[4] + '"></rect>'
        + '<rect x="136" y="26" width="8" height="56" fill="' + FIG_PAL[5] + '"></rect>'
        + '<path d="M26,24 C52,24 52,26 76,26 L76,26 C52,38 52,44 26,58 Z" fill="' + FIG_PAL[0] + '" opacity="0.28"></path>'
        + '<path d="M26,64 C52,64 52,54 76,54 L76,54 C52,66 52,74 26,78 Z" fill="' + FIG_PAL[1] + '" opacity="0.28"></path>'
        + '<path d="M84,30 C110,30 110,40 136,42 L136,42 C110,52 110,56 84,58 Z" fill="' + FIG_PAL[2] + '" opacity="0.24"></path>', '桑基图');
    }
    if (kind === 'tree') {
      return _svg('<path d="M30,20 L30,50 M30,32 L60,32 M30,50 L60,50 M60,32 L90,24 M60,32 L90,40 M60,50 L90,58 M60,50 L90,76" stroke="#9aa4b5" fill="none" stroke-width="1.2"></path>'
        + '<circle cx="30" cy="20" r="3" fill="' + FIG_PAL[0] + '"></circle>'
        + '<circle cx="90" cy="24" r="3" fill="' + FIG_PAL[2] + '"></circle>'
        + '<circle cx="90" cy="40" r="3" fill="' + FIG_PAL[2] + '"></circle>'
        + '<circle cx="90" cy="58" r="3" fill="' + FIG_PAL[3] + '"></circle>'
        + '<circle cx="90" cy="76" r="3" fill="' + FIG_PAL[3] + '"></circle>', '进化树');
    }
    // network / chord
    let s = '';
    const pts = [[46, 34], [78, 26], [104, 44], [92, 70], [58, 76], [34, 56], [70, 52]];
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        if (rnd() > .55) {
          s += '<line x1="' + pts[i][0] + '" y1="' + pts[i][1] + '" x2="' + pts[j][0] + '" y2="'
            + pts[j][1] + '" stroke="#cfd6e2" stroke-width="1"></line>';
        }
      }
    }
    pts.forEach((p, i) => {
      s += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + (4 + rnd() * 4)
        + '" fill="' + FIG_PAL[i % FIG_PAL.length] + '" opacity="0.85"></circle>';
    });
    return _svg(s, '网络图');
  },
  forest(seed) {
    const rnd = _lcg(seed), n = 5;
    let s = '<line x1="86" y1="14" x2="86" y2="88" stroke="#c9d0dd" stroke-dasharray="3 3"></line>';
    for (let i = 0; i < n; i++) {
      const y = 20 + i * 14, x = 86 + (rnd() - .5) * 70, w = 6 + rnd() * 18;
      s += '<line x1="' + (x - w) + '" y1="' + y + '" x2="' + (x + w) + '" y2="' + y + '" stroke="#5b6472" stroke-width="1.2"></line>'
        + '<rect x="' + (x - 3) + '" y="' + (y - 3) + '" width="6" height="6" fill="' + FIG_PAL[0] + '"></rect>';
    }
    s += '<path d="M22,88 L130,88 L146,76 L146,88 Z" fill="#eef1f6"></path>';
    return _svg(s, '森林图');
  },
  radar(seed) {
    const rnd = _lcg(seed);
    const cx = 80, cy = 52, R = 34, n = 5;
    let s = '';
    for (let k = 1; k <= 3; k++) {
      let d = '';
      for (let i = 0; i < n; i++) {
        const a = -Math.PI / 2 + i * 2 * Math.PI / n;
        d += (i ? ' L' : 'M') + (cx + Math.cos(a) * R * k / 3) + ',' + (cy + Math.sin(a) * R * k / 3);
      }
      s += '<path d="' + d + ' Z" fill="none" stroke="#dfe4ee" stroke-width="1"></path>';
    }
    for (let g = 0; g < 2; g++) {
      let d = '';
      for (let i = 0; i < n; i++) {
        const a = -Math.PI / 2 + i * 2 * Math.PI / n;
        const r = R * (0.45 + rnd() * 0.5);
        d += (i ? ' L' : 'M') + (cx + Math.cos(a) * r) + ',' + (cy + Math.sin(a) * r);
      }
      s += '<path d="' + d + ' Z" fill="' + FIG_PAL[g] + '" fill-opacity="0.18" stroke="' + FIG_PAL[g] + '" stroke-width="1.5"></path>';
    }
    return _svg(s, '雷达图');
  },
  panel(seed, kind) {
    if (kind === 'save') {
      return _svg('<rect x="44" y="22" width="46" height="56" rx="3" fill="#fff" stroke="#9aa4b5"></rect>'
        + '<rect x="52" y="32" width="30" height="4" fill="#c9d0dd"></rect>'
        + '<rect x="52" y="42" width="22" height="4" fill="#c9d0dd"></rect>'
        + '<path d="M70,50 L70,72 M62,64 L70,72 L78,64" stroke="' + FIG_PAL[0] + '" fill="none" stroke-width="2"></path>', '导出');
    }
    return _svg('<rect x="16" y="16" width="60" height="30" rx="3" fill="#eef2f8" stroke="#c9d0dd"></rect>'
      + '<rect x="84" y="16" width="60" height="30" rx="3" fill="#eef2f8" stroke="#c9d0dd"></rect>'
      + '<rect x="16" y="54" width="60" height="30" rx="3" fill="#eef2f8" stroke="#c9d0dd"></rect>'
      + '<rect x="84" y="54" width="60" height="30" rx="3" fill="#eef2f8" stroke="#c9d0dd"></rect>'
      + '<text x="22" y="28" font-size="9" font-weight="700" fill="#5b6472">A</text>'
      + '<text x="90" y="28" font-size="9" font-weight="700" fill="#5b6472">B</text>'
      + '<text x="22" y="66" font-size="9" font-weight="700" fill="#5b6472">C</text>'
      + '<text x="90" y="66" font-size="9" font-weight="700" fill="#5b6472">D</text>', '拼图');
  },
  umap(seed) {
    const rnd = _lcg(seed);
    let s = '';
    const clusters = [[52, 36], [96, 30], [110, 66], [66, 70], [40, 58]];
    clusters.forEach((c, ci) => {
      for (let i = 0; i < 16; i++) {
        const a = rnd() * 6.28, r = rnd() * 14;
        s += '<circle cx="' + (c[0] + Math.cos(a) * r) + '" cy="' + (c[1] + Math.sin(a) * r)
          + '" r="1.8" fill="' + FIG_PAL[ci % FIG_PAL.length] + '" opacity="0.75"></circle>';
      }
    });
    return _svg(s, 'UMAP');
  },
  table(seed) {
    const rnd = _lcg(seed);
    let s = '<rect x="18" y="16" width="124" height="68" rx="4" fill="#fff" stroke="#dfe5ef"></rect>'
      + '<rect x="18" y="16" width="124" height="14" fill="#eef3fb"></rect>';
    for (let r = 0; r < 5; r++) {
      const y = 36 + r * 10;
      s += '<line x1="18" y1="' + y + '" x2="142" y2="' + y + '" stroke="#eef1f7"></line>';
    }
    s += '<line x1="52" y1="16" x2="52" y2="84" stroke="#eef1f7"></line>'
      + '<line x1="98" y1="16" x2="98" y2="84" stroke="#eef1f7"></line>';
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 3; c++) {
        const w = 8 + rnd() * 16;
        s += '<rect x="' + (24 + c * 46) + '" y="' + (40 + r * 10) + '" width="' + w
          + '" height="3" rx="1.5" fill="#c9d4e6"></rect>';
      }
    }
    return _svg(s, '基线表');
  },
  flowchart(seed) {
    const nodes = [[34, 50, 'X'], [80, 30, 'M'], [126, 50, 'Y']];
    let s = '<line x1="52" y1="46" x2="66" y2="36" stroke="#b9c2d4" stroke-width="1.4"></line>'
      + '<line x1="94" y1="36" x2="110" y2="46" stroke="#b9c2d4" stroke-width="1.4"></line>'
      + '<line x1="52" y1="56" x2="110" y2="56" stroke="#b9c2d4" stroke-width="1.4"'
      + ' stroke-dasharray="4 3"></line>'
      + '<text x="80" y="66" text-anchor="middle" font-size="7" fill="#9aa4b5">c′</text>';
    nodes.forEach((n, i) => {
      s += '<rect x="' + (n[0] - 17) + '" y="' + (n[1] - 13) + '" width="34" height="26" rx="6"'
        + ' fill="' + FIG_PAL[i] + '" opacity="0.16" stroke="' + FIG_PAL[i] + '"></rect>'
        + '<text x="' + n[0] + '" y="' + (n[1] + 4) + '" text-anchor="middle" font-size="11"'
        + ' font-weight="700" fill="' + FIG_PAL[i] + '">' + n[2] + '</text>';
    });
    return _svg(s, '中介路径图');
  },
  lollipop(seed) {
    const rnd = _lcg(seed), n = 5;
    let s = '';
    for (let i = 0; i < n; i++) {
      const y = 20 + i * 14, w = 28 + rnd() * 86;
      s += '<line x1="20" y1="' + y + '" x2="' + (20 + w) + '" y2="' + y
        + '" stroke="#c9d4e6" stroke-width="1.4"></line>'
        + '<circle cx="' + (20 + w) + '" cy="' + y + '" r="3.2" fill="'
        + FIG_PAL[i % FIG_PAL.length] + '"></circle>';
    }
    return _svg(s, '棒棒糖图');
  },
  /* 棒棒糖图·排序：短线到长线排成台阶，红点 + 浅紫棒，对齐原卡片 */
  lollipopRank(seed) {
    const rnd = _lcg(seed), n = 6;
    let s = '<line x1="22" y1="14" x2="22" y2="82" stroke="#4f4f4f" stroke-width="1.2"></line>'
      + '<line x1="22" y1="82" x2="154" y2="82" stroke="#4f4f4f" stroke-width="1.2"></line>';
    for (let i = 0; i < n; i++) {
      s += '<line x1="' + (22 + i * 24) + '" y1="14" x2="' + (22 + i * 24) + '" y2="82"'
        + ' stroke="#ececec" stroke-width="1"></line>';
    }
    for (let i = 0; i < n; i++) {
      const y = 22 + i * 12, w = 16 + i * 18 + rnd() * 6;
      s += '<line x1="22" y1="' + y + '" x2="' + (22 + w) + '" y2="' + y
        + '" stroke="#9577ee" stroke-width="1.5"></line>'
        + '<circle cx="' + (22 + w) + '" cy="' + y + '" r="4.2" fill="#ff0040"'
        + ' stroke="#6bf96b" stroke-width="0.9"></circle>';
    }
    return _svg(s, '棒棒糖图');
  },
  /* 连线柱状图：7 根双色柱 + 穿过柱顶的平滑曲线 + 金色顶点 */
  linkedBar(seed) {
    const rnd = _lcg(seed || 11), n = 7;
    const v = [0.42, 0.28, 0.78, 0.62, 0.30, 0.70, 0.50];
    const a = [0.22, 0.12, 0.58, 0.44, 0.18, 0.50, 0.34];
    const X0 = 18, X1 = 150, Y0 = 12, Y1 = 84;
    const px = (i) => X0 + (X1 - X0) * (i + 0.5) / n;
    const py = (t) => Y1 - (Y1 - Y0) * t;
    let s = '<rect x="' + X0 + '" y="' + Y0 + '" width="' + (X1 - X0) + '" height="' + (Y1 - Y0)
      + '" fill="none" stroke="#e2e7f3" stroke-width="1"></rect>';
    for (let i = 1; i <= 4; i++) {
      const y = Y0 + (Y1 - Y0) * i / 5;
      s += '<line x1="' + X0 + '" y1="' + y.toFixed(1) + '" x2="' + X1 + '" y2="' + y.toFixed(1)
        + '" stroke="#f0f0f0" stroke-width="1"></line>';
    }
    for (let i = 1; i < n; i++) {
      const x = X0 + (X1 - X0) * i / n;
      s += '<line x1="' + x.toFixed(1) + '" y1="' + Y0 + '" x2="' + x.toFixed(1) + '" y2="' + Y1
        + '" stroke="#f0f0f0" stroke-width="1"></line>';
    }
    const bw = (X1 - X0) / n * 0.62;
    for (let i = 0; i < n; i++) {
      const x = px(i) - bw / 2;
      const yT = py(v[i]), yM = py(a[i]);
      s += '<rect x="' + x.toFixed(1) + '" y="' + yT.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + (Y1 - yT).toFixed(1) + '" fill="#9b73eb"></rect>'
        + '<rect x="' + x.toFixed(1) + '" y="' + yM.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + (Y1 - yM).toFixed(1) + '" fill="#df4af4"></rect>';
    }
    const P = v.map((t, i) => [px(i), py(t)]);
    let d = 'M' + P[0][0].toFixed(1) + ' ' + P[0][1].toFixed(1);
    for (let i = 0; i < n - 1; i++) {
      const p0 = P[i - 1] || P[i], p1 = P[i], p2 = P[i + 1], p3 = P[i + 2] || P[i + 1];
      const t = 0.5 / 3;
      d += ' C' + (p1[0] + (p2[0] - p0[0]) * t).toFixed(1) + ' ' + (p1[1] + (p2[1] - p0[1]) * t).toFixed(1)
        + ' ' + (p2[0] - (p3[0] - p1[0]) * t).toFixed(1) + ' ' + (p2[1] - (p3[1] - p1[1]) * t).toFixed(1)
        + ' ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    s += '<path d="' + d + '" fill="none" stroke="#01c4af" stroke-width="1.3"></path>';
    P.forEach((q) => {
      s += '<circle cx="' + q[0].toFixed(1) + '" cy="' + q[1].toFixed(1) + '" r="2.1" fill="#e9c27e"></circle>';
    });
    return _svg(s, '连线柱状图');
  },
  /* 误差柱状图：6 根淡蓝柱 + 更深的误差棒，只留左下轴线和横网格 */
  errbar(seed) {
    const n = 6;
    const v = [0.581, 0.304, 0.567, 0.282, 0.171, 0.314];
    const e = [0.242, 0.021, 0.039, 0.061, 0.079, 0.063];
    const X0 = 18, X1 = 150, Y0 = 12, Y1 = 84;
    const px = (i) => X0 + (X1 - X0) * (i + 0.5) / n;
    const py = (t) => Y1 - (Y1 - Y0) * t;
    let s = '';
    for (let i = 0; i <= 5; i++) {
      const y = py(i / 5).toFixed(1);
      s += '<line x1="' + X0 + '" y1="' + y + '" x2="' + X1 + '" y2="' + y
        + '" stroke="#e3e8f2" stroke-width="1"></line>';
    }
    const bw = (X1 - X0) / n * 0.687;
    for (let i = 0; i < n; i++) {
      const x = px(i), yT = py(v[i]);
      s += '<rect x="' + (x - bw / 2).toFixed(1) + '" y="' + yT.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + (Y1 - yT).toFixed(1) + '" fill="#add8fa"></rect>';
      const yh = py(Math.min(1, v[i] + e[i])).toFixed(1), yl = py(Math.max(0, v[i] - e[i])).toFixed(1);
      s += '<line x1="' + x.toFixed(1) + '" y1="' + yh + '" x2="' + x.toFixed(1) + '" y2="' + yl
        + '" stroke="#7cc0f6" stroke-width="1.1"></line>'
        + '<line x1="' + (x - 3.2).toFixed(1) + '" y1="' + yh + '" x2="' + (x + 3.2).toFixed(1) + '" y2="' + yh
        + '" stroke="#7cc0f6" stroke-width="1.1"></line>'
        + '<line x1="' + (x - 3.2).toFixed(1) + '" y1="' + yl + '" x2="' + (x + 3.2).toFixed(1) + '" y2="' + yl
        + '" stroke="#7cc0f6" stroke-width="1.1"></line>';
    }
    s += '<line x1="' + X0 + '" y1="' + Y0 + '" x2="' + X0 + '" y2="' + Y1 + '" stroke="#b9bac0" stroke-width="1"></line>'
      + '<line x1="' + X0 + '" y1="' + Y1 + '" x2="' + X1 + '" y2="' + Y1 + '" stroke="#b9bac0" stroke-width="1"></line>';
    return _svg(s, '误差柱状图');
  },
  /* 瀑布图：接龙柱 + 末尾灰合计，横竖淡网格 */
  wfall(seed) {
    const vals = [0.14, 0.07, 0.14, 0.21, -0.07, 0.28, 0.07, -0.105, 0.14, -0.07, -0.042, -0.014];
    const X0 = 13, X1 = 153, Y0 = 9, Y1 = 83;
    let run = 0;
    const steps = vals.map((v) => { const f = run; run += v; return { f: f, t: run, v: v }; });
    const total = run;
    let hi = 0;
    steps.forEach((x) => { hi = Math.max(hi, x.f, x.t); });
    hi = Math.max(hi, total) * 1.1;
    const py = (v) => Y1 - (v / hi) * (Y1 - Y0);
    const n = steps.length + 1;
    const pw = (X1 - X0) / n;
    const bw = pw * 0.58;
    const px = (i) => X0 + pw * (i + 0.5);
    let s = '';
    for (let i = 0; i <= 4; i++) {
      const y = (Y1 - (Y1 - Y0) * i / 4).toFixed(1);
      s += '<line x1="' + X0 + '" y1="' + y + '" x2="' + X1 + '" y2="' + y + '" stroke="#f4f4f4" stroke-width="1"></line>';
    }
    /* 竖线隔一个类目画一条：160px 画 14 条会和柱子糊在一起 */
    for (let i = 0; i <= n; i += 2) {
      const x = (X0 + pw * i).toFixed(1);
      s += '<line x1="' + x + '" y1="' + Y0 + '" x2="' + x + '" y2="' + Y1 + '" stroke="#f4f4f4" stroke-width="1"></line>';
    }
    for (let i = 0; i < n - 1; i++) {
      const y = py(steps[i].t).toFixed(1);
      s += '<line x1="' + (px(i) + bw / 2).toFixed(1) + '" y1="' + y + '" x2="' + (px(i + 1) - bw / 2).toFixed(1)
        + '" y2="' + y + '" stroke="#e0e0e0" stroke-width="0.8" stroke-dasharray="2 2"></line>';
    }
    steps.forEach((st, i) => {
      const c = st.v < 0 ? '#2caffe' : '#544fc5';
      const ya = py(Math.max(st.f, st.t)), yb = py(Math.min(st.f, st.t));
      s += '<rect x="' + (px(i) - bw / 2).toFixed(1) + '" y="' + ya.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + Math.max(0.8, yb - ya).toFixed(1) + '" fill="' + c + '"></rect>';
    });
    s += '<rect x="' + (px(n - 1) - bw / 2).toFixed(1) + '" y="' + py(total).toFixed(1) + '" width="' + bw.toFixed(1)
      + '" height="' + (Y1 - py(total)).toFixed(1) + '" fill="#8c8c8c"></rect>'
      + '<line x1="' + X0 + '" y1="' + Y1 + '" x2="' + X1 + '" y2="' + Y1 + '" stroke="#d8e0f0" stroke-width="1"></line>';
    return _svg(s, '基础瀑布图');
  },
  /* 动态排名图：横条按长短排队，右端圆头、左端贴轴，只有竖网格 */
  /* 分组分面条形图：6 个小面板并排，每个面板各自一根刻度、几根彩条 */
  /* 正负柱状图（内嵌）：零线上下两段 + 中间一小块灰，一眼认出 */
  posneg(seed) {
    const X0 = 30, X1 = 154, Y0 = 12, Y1 = 88, ZERO = 55;
    const n = 5, pitch = (X1 - X0) / n, bw = pitch * 0.52, nw = bw * 0.4;
    const up = [10, 26, 34, 40, 48], dn = [-18, -23, -30, -32, -35], net = [-8, 3, 4, 8, 13];
    const sc = (ZERO - Y0) / 60;
    let s = '';
    s += '<line x1="' + X0 + '" y1="' + Y0 + '" x2="' + X0 + '" y2="' + Y1 + '" stroke="#6e6f74" stroke-width="1"></line>';
    s += '<line x1="' + X0 + '" y1="' + Y1 + '" x2="' + X1 + '" y2="' + Y1 + '" stroke="#6e6f74" stroke-width="1"></line>';
    s += '<line x1="' + X0 + '" y1="' + ZERO + '" x2="' + X1 + '" y2="' + ZERO + '" stroke="#adaeb0" stroke-width="1"></line>';
    for (let i = 0; i < n; i++) {
      const cx = X0 + pitch * (i + 0.5);
      const hU = up[i] * sc, hD = -dn[i] * sc;
      s += '<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + (ZERO - hU).toFixed(1) + '" width="'
        + bw.toFixed(1) + '" height="' + hU.toFixed(1) + '" fill="#576d84"></rect>';
      s += '<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + ZERO + '" width="'
        + bw.toFixed(1) + '" height="' + hD.toFixed(1) + '" fill="#b03633"></rect>';
      const hv = Math.abs(net[i]) * sc;
      s += '<rect x="' + (cx - nw / 2).toFixed(1) + '" y="' + (net[i] > 0 ? ZERO - hv : ZERO).toFixed(1)
        + '" width="' + nw.toFixed(1) + '" height="' + Math.max(1, hv).toFixed(1) + '" fill="#bbbbbb"></rect>';
    }
    return _svg(s, '正负柱状图（内嵌）');
  },
  facetbar(seed) {
    const C = ['#ff876e', '#63d4a5', '#a87cff', '#ff95de', '#c94c4c', '#4ed9e0', '#ffdd7d', '#303030'];
    const N = 6, X0 = 13, X1 = 149, Y0 = 18, Y1 = 90;
    const pw = (X1 - X0) / N, inner = pw - 3;
    let s = '';
    for (let p = 0; p < N; p++) {
      const x = X0 + p * pw;
      s += '<rect x="' + x.toFixed(1) + '" y="' + (Y0 - 8) + '" width="' + inner.toFixed(1)
        + '" height="6" fill="#cdcdcd" stroke="#3a3a3a" stroke-width="0.7"></rect>';
      s += '<rect x="' + x.toFixed(1) + '" y="' + Y0 + '" width="' + inner.toFixed(1)
        + '" height="' + (Y1 - Y0) + '" fill="#fff" stroke="#3a3a3a" stroke-width="0.7"></rect>';
      const rows = 6, rh = (Y1 - Y0) / rows;
      for (let r = 0; r < rows; r++) {
        const w = inner * (0.15 + ((p * 7 + r * 3) % 10) / 12);
        s += '<rect x="' + (x + 0.6).toFixed(1) + '" y="' + (Y0 + r * rh + rh * 0.2).toFixed(1)
          + '" width="' + Math.max(1.2, w).toFixed(1) + '" height="' + (rh * 0.6).toFixed(1)
          + '" fill="' + C[(r + p) % C.length] + '"></rect>';
      }
    }
    return _svg(s, '分组分面条形图');
  },
  rankbar(seed) {
    const C = ['#32cd32', '#da70d6', '#ff7f50', '#f5ad1d', '#35ab33', '#4587e7'];
    const X0 = 34, X1 = 152, Y0 = 11, Y1 = 89;
    const n = 6, pitch = (Y1 - Y0) / n, bh = pitch * 0.66, r = bh / 2;
    const vals = [0.94, 0.80, 0.66, 0.53, 0.40, 0.27];
    let s = '';
    for (let i = 1; i <= 3; i++) {
      const x = (X0 + (X1 - X0) * i / 4).toFixed(1);
      s += '<line x1="' + x + '" y1="' + Y0 + '" x2="' + x + '" y2="' + Y1 + '" stroke="#eff3f9" stroke-width="1"></line>';
    }
    s += '<line x1="' + X0 + '" y1="' + Y0 + '" x2="' + X0 + '" y2="' + Y1 + '" stroke="#8a8c94" stroke-width="1"></line>';
    vals.forEach((v, i) => {
      const w = Math.max(6, (X1 - X0) * v);
      const y = Y0 + pitch * i + (pitch - bh) / 2;
      s += '<path d="M' + X0 + ' ' + (y + bh).toFixed(1) + ' V' + y.toFixed(1)
        + ' H' + (X0 + w - r).toFixed(1)
        + ' A' + r.toFixed(1) + ' ' + r.toFixed(1) + ' 0 0 1 ' + (X0 + w).toFixed(1) + ' ' + (y + r).toFixed(1)
        + ' V' + (y + bh - r).toFixed(1)
        + ' A' + r.toFixed(1) + ' ' + r.toFixed(1) + ' 0 0 1 ' + (X0 + w - r).toFixed(1) + ' ' + (y + bh).toFixed(1)
        + ' Z" fill="' + C[i % C.length] + '"></path>';
    });
    return _svg(s, '动态排名图');
  },
  /* 同比偏差图：上中下三层（棒棒糖 / 差值柱 / 并列柱）一眼认出结构 */
  yoy(seed) {
    const A = [22, 40, 37, 44, 16, 14, 37, 24];
    const B = [41, 14, 32, 41, 36, 26, 35, 50];
    const X0 = 14, X1 = 152;
    const Y_BOT = 92, Y_TOP50 = 52;      /* 底层 0~50 */
    const Y_MID = 42, Y_TOP = 22;        /* 中层 / 顶层零线 */
    const n = 8, pw = (X1 - X0) / n;
    const px = (i) => X0 + pw * (i + 0.5);
    const py = (v) => Y_BOT - (v / 50) * (Y_BOT - Y_TOP50);
    const diffs = A.map((a, i) => B[i] - a);
    let maxA = 0;
    diffs.forEach((v) => { maxA = Math.max(maxA, Math.abs(v)); });
    const kMid = 9 / (maxA || 1), kTop = 10 / (maxA || 1);
    const bw = pw * 0.38;
    let s = '';
    /* 底层：灰柱先、青柱后，叠压处自然深一档 */
    for (let i = 0; i < n; i++) {
      const y = py(A[i]);
      s += '<rect x="' + (px(i) - bw * 0.85).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + (Y_BOT - y).toFixed(1) + '" fill="#959595"></rect>';
    }
    for (let i = 0; i < n; i++) {
      const y = py(B[i]);
      s += '<rect x="' + (px(i) - bw * 0.15).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + (Y_BOT - y).toFixed(1) + '" fill="#71b0a8" fill-opacity="0.8"></rect>';
    }
    s += '<line x1="' + X0 + '" y1="' + Y_BOT + '" x2="' + X1 + '" y2="' + Y_BOT + '" stroke="#939498" stroke-width="1"></line>';
    /* 中层：差值柱 */
    s += '<line x1="' + X0 + '" y1="' + Y_MID + '" x2="' + X1 + '" y2="' + Y_MID + '" stroke="#939497" stroke-width="0.8"></line>';
    for (let i = 0; i < n; i++) {
      const h = Math.abs(diffs[i]) * kMid;
      if (h < 0.6) continue;
      const top = diffs[i] >= 0 ? Y_MID - h : Y_MID;
      s += '<rect x="' + (px(i) - bw * 0.45).toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + (bw * 0.9).toFixed(1)
        + '" height="' + h.toFixed(1) + '" fill="' + (diffs[i] >= 0 ? '#00b04d' : '#b80701') + '"></rect>';
    }
    /* 顶层：竖茎 + 圆点 */
    s += '<line x1="' + X0 + '" y1="' + Y_TOP + '" x2="' + X1 + '" y2="' + Y_TOP + '" stroke="#939497" stroke-width="0.8"></line>';
    for (let i = 0; i < n; i++) {
      const dy = diffs[i] * kTop;
      const cy = Y_TOP - dy;
      s += '<line x1="' + px(i).toFixed(1) + '" y1="' + Y_TOP + '" x2="' + px(i).toFixed(1) + '" y2="' + cy.toFixed(1)
        + '" stroke="#878787" stroke-width="0.8"></line>';
      s += '<circle cx="' + px(i).toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="2.4" fill="'
        + (diffs[i] >= 0 ? '#33c071' : '#c73935') + '"></circle>';
    }
    return _svg(s, '同比偏差图');
  },
  density(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let g = 0; g < 2; g++) {
      const cx = 60 + g * 34, w = 30 + rnd() * 10;
      const d = 'M16,86 C' + (cx - w) + ',86 ' + (cx - w * .6) + ',26 ' + cx + ',26 C'
        + (cx + w * .6) + ',26 ' + (cx + w) + ',86 146,86';
      s += '<path d="' + d + ' L146,86 L16,86 Z" fill="' + FIG_PAL[g]
        + '" opacity="0.18"></path>'
        + '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[g]
        + '" stroke-width="1.8"></path>';
    }
    return _svg(s, '密度曲线');
  },
  /* ---- 基础分析扩展（gallery）缩略图：都是示意画法，与真实渲染无参数耦合 ---- */
  sunburst(seed) {
    const cx = 80, cy = 50;
    let s = '';
    const arcs = [
      [32, 13, FIG_PAL[0], ['52 200', '42 200', '30 200', '22 200']],
      [17, 11, FIG_PAL[2], ['26 120', '22 120', '30 120', '18 120']],
    ];
    arcs.forEach((a, ri) => {
      const [r, w, c, dashes] = a;
      dashes.forEach((d, i) => {
        const col = ri === 0 ? FIG_PAL[i] : FIG_PAL[(i + 1) % FIG_PAL.length];
        s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + col
          + '" stroke-width="' + w + '" stroke-dasharray="' + d
          + '" transform="rotate(' + (i * 37 - 90) + ' ' + cx + ' ' + cy + ')"></circle>';
      });
      if (ri === 0) s += '';
    });
    return _svg(s, '旭日图');
  },
  polar(seed) {
    const cx = 80, cy = 50, n = 12;
    let s = '<circle cx="' + cx + '" cy="' + cy + '" r="42" fill="none" stroke="#e6ebf4"></circle>';
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 - Math.PI / 2;
      const r = 16 + ((i * 7) % 9) * 2.6;
      s += '<line x1="' + cx + '" y1="' + cy + '" x2="' + (cx + Math.cos(a) * r)
        + '" y2="' + (cy + Math.sin(a) * r) + '" stroke="' + FIG_PAL[i % FIG_PAL.length]
        + '" stroke-width="5" stroke-linecap="round" opacity="0.8"></line>';
    }
    return _svg(s, '极坐标图');
  },
  rose(seed) {
    const cx = 80, cy = 52, n = 10;
    let s = '';
    for (let i = 0; i < n; i++) {
      const a0 = (i / n) * Math.PI * 2 - Math.PI / 2, a1 = ((i + 0.92) / n) * Math.PI * 2 - Math.PI / 2;
      const r = 18 + ((i * 5) % 7) * 3;
      s += '<path d="M' + cx + ',' + cy + ' L' + (cx + Math.cos(a0) * r) + ',' + (cy + Math.sin(a0) * r)
        + ' A' + r + ',' + r + ' 0 0 1 ' + (cx + Math.cos(a1) * r) + ',' + (cy + Math.sin(a1) * r)
        + ' Z" fill="' + FIG_PAL[i % FIG_PAL.length] + '" opacity="0.85"></path>';
    }
    return _svg(s, '玫瑰图');
  },
  /* 相关性矩阵饼图：5×5 三角阵，每个小饼都看得清灰底 + 红/蓝扇形 */
  matrix_pie(seed) {
    const n = 5, cell = 17, R = 7;
    const x0 = 46, y0 = 24;
    const grey = '#c9c9c9', red = '#e8272b', blue = '#1f4fd8';
    const gw = n * cell;
    let s = '<rect x="' + x0 + '" y="' + (y0 - 8) + '" width="' + (gw * 0.45) + '" height="4.5" fill="#8c7bd6"/>'
      + '<rect x="' + (x0 + gw * 0.45) + '" y="' + (y0 - 8) + '" width="' + (gw * 0.33) + '" height="4.5" fill="#f5822b"/>'
      + '<rect x="' + (x0 + gw * 0.78) + '" y="' + (y0 - 8) + '" width="' + (gw * 0.22) + '" height="4.5" fill="#7ec17e"/>'
      + '<rect x="' + (x0 - 8) + '" y="' + y0 + '" width="4.5" height="' + (gw * 0.6) + '" fill="#8c7bd6"/>'
      + '<rect x="' + (x0 - 8) + '" y="' + (y0 + gw * 0.6) + '" width="4.5" height="' + (gw * 0.4) + '" fill="#f5822b"/>';
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n - r; c++) {
        const cx = x0 + c * cell + cell / 2, cy = y0 + r * cell + cell / 2;
        const diag = c === n - 1 - r;
        s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + R + '" fill="'
          + (diag ? red : grey) + '"/>';
        if (diag) continue;
        const k = (r * 2 + c) % 5;
        if (k === 1) {
          s += '<path d="M' + cx.toFixed(1) + ',' + cy.toFixed(1) + 'L' + cx.toFixed(1) + ',' + (cy - R)
            + 'A' + R + ',' + R + ' 0 0 1 ' + (cx + R) + ',' + cy.toFixed(1) + 'Z" fill="' + red + '"/>';
        } else if (k === 3) {
          s += '<path d="M' + cx.toFixed(1) + ',' + cy.toFixed(1) + 'L' + (cx - R) + ',' + cy.toFixed(1)
            + 'A' + R + ',' + R + ' 0 0 1 ' + cx.toFixed(1) + ',' + (cy - R) + 'Z" fill="' + blue + '"/>';
        } else if (k === 4) {
          s += '<path d="M' + cx.toFixed(1) + ',' + cy.toFixed(1) + 'L' + cx.toFixed(1) + ',' + (cy - R)
            + 'A' + R + ',' + R + ' 0 0 1 ' + (cx - R * 0.71).toFixed(1) + ',' + (cy - R * 0.71).toFixed(1)
            + 'Z" fill="' + red + '"/>';
          s += '<path d="M' + cx.toFixed(1) + ',' + cy.toFixed(1) + 'L' + (cx + R * 0.71).toFixed(1) + ','
            + (cy - R * 0.71).toFixed(1) + 'A' + R + ',' + R + ' 0 0 1 ' + (cx + R) + ',' + cy.toFixed(1)
            + 'Z" fill="' + blue + '"/>';
        }
      }
    }
    return _svg(s, '相关性矩阵饼图');
  },
  /* 子母环饼图：左边小饼 + 淡色连接带 + 右边开口环，缩到 160×100 也能认出是「拽出来放大」 */
  pieOfPie() {
    const P = FIG_PAL;
    const cx = 40, cy = 50, R = 25, rx = 108, ry = 50, ri = 10, ro = 20;
    const rad = Math.PI / 180;
    const at = (ox, oy, a, r) => [(ox + r * Math.cos(a * rad)).toFixed(1), (oy - r * Math.sin(a * rad)).toFixed(1)];
    const wedge = (a0, a1, fill) => {
      const p0 = at(cx, cy, a0, R);
      const p1 = at(cx, cy, a1, R);
      return '<path d="M' + cx + ',' + cy + ' L' + p0.join(',') + ' A' + R + ',' + R + ' 0 '
        + ((a0 - a1) > 180 ? 1 : 0) + ' 1 ' + p1.join(',') + ' Z" fill="' + fill + '"></path>';
    };
    const segs = [[72, -72, P[1]], [-72, -126, P[3]], [-126, -198, P[0]], [-198, -270, P[2]]];
    let s = '';
    /* 连接带：饼的首行外弧 → 环的内弧 */
    const b0 = at(cx, cy, 72, R);
    const b1 = at(cx, cy, -72, R);
    const b2 = at(rx, ry, -100, ri);
    const b3 = at(rx, ry, 100, ri);
    s += '<path d="M' + b0.join(',') + ' A' + R + ',' + R + ' 0 0 1 ' + b1.join(',')
      + ' L' + b2.join(',') + ' A' + ri + ',' + ri + ' 0 1 0 ' + b3.join(',') + ' Z" fill="#E7E2F5"></path>';
    segs.forEach((w) => { s += wedge(w[0], w[1], w[2]); });
    /* 环：一段 200°，五段按 15/25/30/10/20 切 */
    const rMid = (ri + ro) / 2;
    const C = 2 * Math.PI * rMid;
    const arcLen = C * 200 / 360;
    let acc = 0;
    [0.15, 0.25, 0.30, 0.10, 0.20].forEach((f, i) => {
      const len = f * arcLen;
      /* 起点要往下走（顺时针），rotate 是顺时针为正，所以这里是 −100 + 已扫过的度数 */
      const rot = -100 + (acc / C) * 360;
      acc += len;
      s += '<circle cx="' + rx + '" cy="' + ry + '" r="' + rMid + '" fill="none" stroke="'
        + P[i % P.length] + '" stroke-width="' + (ro - ri) + '" stroke-dasharray="' + len.toFixed(1)
        + ' 300" transform="rotate(' + rot.toFixed(1) + ' ' + rx + ' ' + ry + ')"></circle>';
    });
    return _svg(s, '子母环饼图');
  },
  /* 堆叠柱状图：六段一柱、柱顶合计；截断版在底部加断口 */
  stackBarTool(broken) {
    const P = ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC'];
    let s = '';
    const base = 86, x0 = 24, bw = 12, gap = 8, n = 4;
    const heights = broken ? [22, 24, 20, 60] : [34, 46, 52, 40];
    for (let i = 0; i < n; i++) {
      const x = x0 + i * (bw + gap);
      let y = base;
      const total = heights[i];
      for (let k = 0; k < 6; k++) {
        const h = (total / 6) * (0.8 + ((i + k) % 3) * 0.12);
        y -= h;
        s += '<rect x="' + x + '" y="' + y + '" width="' + bw + '" height="' + h + '" fill="' + P[k] + '"></rect>';
      }
    }
    if (broken) {
      /* 断口：轴上两道斜线 + 断口处的留白 */
      s += '<line x1="12" y1="44" x2="16" y2="40" stroke="#8b94a5" stroke-width="1"></line>'
        + '<line x1="12" y1="50" x2="16" y2="46" stroke="#8b94a5" stroke-width="1"></line>'
        + '<line x1="12" y1="56" x2="16" y2="52" stroke="#8b94a5" stroke-width="1"></line>';
    }
    s += '<line x1="16" y1="20" x2="16" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="16" y1="' + base + '" x2="140" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, broken ? '截断堆积柱状图' : '堆叠柱状图');
  },
  /* 复合柱饼图：柱顶一个小饼 */
  barPie() {
    const P = ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3'];
    let s = '';
    const base = 88, x0 = 26, bw = 14, gap = 12, n = 4;
    [30, 26, 40, 34].forEach((h, i) => {
      const x = x0 + i * (bw + gap);
      s += '<rect x="' + x + '" y="' + (base - h) + '" width="' + bw + '" height="' + h + '" fill="' + P[0] + '" fill-opacity="0.9"></rect>';
      /* 小饼 */
      const cx = x + bw / 2, cy = base - h - 12, r = 8;
      let a = -Math.PI / 2;
      const shares = [0.28, 0.22, 0.18, 0.16, 0.16];
      shares.forEach((f, k) => {
        const a1 = a + f * Math.PI * 2;
        const p0 = [cx + r * Math.cos(a), cy + r * Math.sin(a)];
        const p1 = [cx + r * Math.cos(a1), cy + r * Math.sin(a1)];
        const large = (a1 - a) > Math.PI ? 1 : 0;
        s += '<path d="M' + cx + ' ' + cy + ' L' + p0[0].toFixed(1) + ' ' + p0[1].toFixed(1)
          + ' A' + r + ' ' + r + ' 0 ' + large + ' 1 ' + p1[0].toFixed(1) + ' ' + p1[1].toFixed(1)
          + ' Z" fill="' + P[k] + '" stroke="#FFFFFF" stroke-width="0.6"></path>';
        a = a1;
      });
    });
    s += '<line x1="18" y1="26" x2="18" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="18" y1="' + base + '" x2="132" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '复合柱饼图');
  },
  /* 力圈：一条横线绕 0 基线双向堆叠，两端 MinMax */
  forceCircle() {
    const NEG = '#1E7BF0', POS = '#F5264E';
    const rows = [
      { neg: [10, 16, 12, 34, 44], pos: [44, 72] },
      { neg: [24], pos: [72, 14, 48, 34, 24, 5] },
    ];
    const x0 = 22, x1 = 150, zx = 74, top = 30, bh = 13, gap = 26;
    const maxNeg = Math.max.apply(null, rows.map((r) => r.neg.reduce((a, v) => a + v, 0)));
    const maxPos = Math.max.apply(null, rows.map((r) => r.pos.reduce((a, v) => a + v, 0)));
    const px = Math.min((zx - x0 - 4) / maxNeg, (x1 - zx - 4) / maxPos);   /* 两侧共用一把尺 */
    let s = '';
    rows.forEach((r, ri) => {
      const y = top + ri * gap;
      let cx = zx;
      r.neg.forEach((v, k) => {                     /* 负值向左接 */
        cx -= v * px;
        s += '<rect x="' + cx.toFixed(1) + '" y="' + y + '" width="' + (v * px).toFixed(1) + '" height="' + bh
          + '" fill="' + (k % 2 ? '#4E9BF5' : NEG) + '" stroke="#FFFFFF" stroke-width="0.6"></rect>';
      });
      let cx2 = zx;
      r.pos.forEach((v, k) => {                     /* 正值向右接 */
        s += '<rect x="' + cx2.toFixed(1) + '" y="' + y + '" width="' + (v * px).toFixed(1) + '" height="' + bh
          + '" fill="' + (k % 2 ? '#F86A82' : POS) + '" stroke="#FFFFFF" stroke-width="0.6"></rect>';
        cx2 += v * px;
      });
      s += '<line x1="' + Math.max(x0, cx - 14).toFixed(1) + '" y1="' + (y - 4) + '" x2="' + (cx - 1).toFixed(1)
        + '" y2="' + (y - 4) + '" stroke="#B9C0CC" stroke-width="1"></line>'
        + '<line x1="' + (cx2 + 1).toFixed(1) + '" y1="' + (y - 4) + '" x2="' + Math.min(x1, cx2 + 14).toFixed(1)
        + '" y2="' + (y - 4) + '" stroke="#B9C0CC" stroke-width="1"></line>';
    });
    s += '<line x1="' + zx + '" y1="' + (top - 10) + '" x2="' + zx + '" y2="' + (top + gap + bh + 6)
      + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '力圈');
  },
  /* 折纸河流图：五条对称色带、折角分明 */
  riverFold() {
    const P = ['#5B8FC9', '#E8A33D', '#7FB069', '#C9707A'];   /* 与 shares 的列数一致 */
    const xs = [24, 62, 100, 138];
    const half = [20, 32, 24, 14];                 /* 每个时间点的半高 */
    const shares = [[0.34, 0.26, 0.22, 0.18], [0.30, 0.28, 0.24, 0.18],
      [0.26, 0.30, 0.26, 0.18], [0.24, 0.28, 0.28, 0.20]];
    const mid = 50;
    let s = '';
    P.forEach((col, k) => {
      const up = [], lo = [];
      xs.forEach((x, i) => {
        let before = 0;
        for (let j = 0; j < k; j++) before += shares[i][j];
        const after = before + shares[i][k];
        up.push(x + ',' + (mid - half[i] * (1 - 2 * before)).toFixed(1));
        lo.push(x + ',' + (mid - half[i] * (1 - 2 * after)).toFixed(1));
      });
      s += '<polygon points="' + up.join(' ') + ' ' + lo.reverse().join(' ') + '" fill="' + col
        + '" stroke="#FFFFFF" stroke-width="0.7"></polygon>';
    });
    return _svg(s, '折纸河流图');
  },

  /* 复合连线堆叠柱：三个分面、每面三根堆叠柱、红线连柱顶 */
  facetLine() {
    const P = ['#4A6E8A', '#C9A227', '#7FB069'];
    let s = '';
    const base = 84, top = 24, fx0 = 20, fw = 40, bw = 6, gap = 6;
    for (let f = 0; f < 3; f++) {
      const fx = fx0 + f * (fw + 8);
      const tops = [0.62, 0.82, 0.55].map((r) => r * (0.9 + f * 0.05));
      tops.forEach((r, i) => {
        const x = fx + i * (bw + gap);
        const h = (base - top) * r;
        const y = base - h;
        const split = h * 0.62;
        s += '<rect x="' + x + '" y="' + (base - split) + '" width="' + bw + '" height="' + split + '" fill="' + P[0] + '"></rect>'
          + '<rect x="' + x + '" y="' + y + '" width="' + bw + '" height="' + (h - split) + '" fill="' + P[1] + '"></rect>';
      });
      /* 连本分面三根柱顶 */
      const pts = tops.map((r, i) => [fx + i * (bw + gap) + bw / 2, base - (base - top) * r]);
      s += '<polyline points="' + pts.map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ')
        + '" fill="none" stroke="#C0392B" stroke-width="1.2"></polyline>';
      pts.forEach((p) => {
        s += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="1.4" fill="#FFFFFF" stroke="#C0392B" stroke-width="0.9"></circle>';
      });
    }
    s += '<line x1="16" y1="' + top + '" x2="16" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="16" y1="' + base + '" x2="140" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '复合连线堆叠柱状图');
  },
  /* 3D 分组堆叠柱：前后两排、带顶面与右侧面 */
  g3dStack() {
    const P = ['#4A7EBB', '#E8A33D', '#7FB069', '#C9707A', '#8E7CC3'];
    const dk = (hex, k) => {
      const n = hex.replace('#', '');
      const rgb2 = [0, 2, 4].map((i) => parseInt(n.slice(i, i + 2), 16));
      return '#' + rgb2.map((c) => ('0' + Math.max(0, Math.min(255, Math.round(c * k))).toString(16)).slice(-2)).join('');
    };
    let s = '';
    const base = 84, dx = 10, dy = 6, w = 16;
    const groups = [[26, [0.34, 0.26, 0.20, 0.12, 0.08]], [96, [0.30, 0.28, 0.22, 0.12, 0.08]]];
    /* 远排先画 */
    [1, 0].forEach((zi) => {
      groups.forEach((gr) => {
        const x = gr[0] + zi * dx;
        const by = base - zi * dy;
        let acc = 0;
        gr[1].forEach((p, k) => {
          const h = 34 * (1 - zi * 0.06) * p * 2.6;
          const y1 = by - acc - h;
          s += '<rect x="' + x + '" y="' + y1 + '" width="' + w + '" height="' + h + '" fill="' + P[k] + '"></rect>'
            + '<polygon points="' + (x + w) + ',' + y1 + ' ' + (x + w + dx) + ',' + (y1 - dy) + ' '
            + (x + w + dx) + ',' + (y1 - dy + h) + ' ' + (x + w) + ',' + (y1 + h) + '" fill="' + dk(P[k], 0.82) + '"></polygon>';
          acc += h;
          if (k === gr[1].length - 1) {
            s += '<polygon points="' + x + ',' + y1 + ' ' + (x + w) + ',' + y1 + ' ' + (x + w + dx) + ',' + (y1 - dy)
              + ' ' + (x + dx) + ',' + (y1 - dy) + '" fill="' + dk(P[k], 1.2) + '"></polygon>';
          }
        });
      });
    });
    s += '<line x1="14" y1="18" x2="14" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="14" y1="' + base + '" x2="140" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '3D 分组堆叠柱状图');
  },
  /* 矩阵堆叠柱状图：3 行 × 2 列的小柱，零线居中、正上负下 */
  matrixStack(counts) {
    const P = ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC'];
    let s = '';
    const rows = 3, cols = 2, x0 = 24, y0 = 18, cw = 56, ch = 30, bw = 12;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const cx = x0 + c * cw + cw / 2;
        const cy = y0 + r * ch + ch / 2;
        if (c > 0) s += '<line x1="' + (x0 + c * cw) + '" y1="' + y0 + '" x2="' + (x0 + c * cw) + '" y2="'
          + (y0 + rows * ch) + '" stroke="#EDF0F5" stroke-width="1"></line>';
        s += '<line x1="' + (cx - bw) + '" y1="' + cy + '" x2="' + (cx + bw) + '" y2="' + cy
          + '" stroke="#C9D2DE" stroke-width="1"></line>';
        const up = [0.30, 0.24, 0.18][r] + c * 0.02;
        const dn = [0.26, 0.30, 0.34][r] - c * 0.02;
        let yy = cy;
        [up * 0.55, up * 0.45].forEach((h, k) => {
          const hh = ch * 0.42 * h;
          yy -= hh;
          s += '<rect x="' + (cx - bw / 2) + '" y="' + yy + '" width="' + bw + '" height="' + hh
            + '" fill="' + P[k] + '"></rect>';
        });
        yy = cy;
        [dn / 5, dn / 5, dn / 5, dn / 5, dn / 5].forEach((h, k) => {
          const hh = ch * 0.42 * h;
          s += '<rect x="' + (cx - bw / 2) + '" y="' + yy + '" width="' + bw + '" height="' + hh
            + '" fill="' + P[(k + 2) % P.length] + '"></rect>';
          yy += hh;
        });
      }
    }
    return _svg(s, '矩阵堆叠柱状图');
  },
  /* 堆叠柱泡图：三根柱，柱内每段一个泡 */
  bubbleStack() {
    const P = ['#2E5E8C', '#5B9BD5', '#A8C5DA', '#D6E4F0'];
    let s = '';
    const base = 88, x0 = 30, bw = 18, gap = 14;
    [0.42, 0.28, 0.18, 0.12].forEach(() => {});
    [[0.34, 0.26, 0.22, 0.18], [0.30, 0.30, 0.20, 0.20], [0.26, 0.24, 0.26, 0.24]].forEach((shares, ci) => {
      const x = x0 + ci * (bw + gap);
      let y = base;
      const totalH = 52 + ci * 8;
      shares.forEach((sh, k) => {
        const hh = totalH * sh;
        s += '<rect x="' + x + '" y="' + (y - hh) + '" width="' + bw + '" height="' + hh
          + '" fill="' + P[k] + '" fill-opacity="0.95"></rect>';
        const r = Math.min(hh / 2, bw / 2) * 0.8;
        s += '<circle cx="' + (x + bw / 2) + '" cy="' + (y - hh / 2) + '" r="' + r
          + '" fill="#FFFFFF" fill-opacity="0.55"></circle>';
        y -= hh;
      });
    });
    s += '<line x1="20" y1="' + (base - 66) + '" x2="20" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="20" y1="' + base + '" x2="130" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '堆叠柱泡图');
  },
  /* 百分比堆积组合图：左 5 根细柱 + 右 2 根柱，共用配色 */
  pctStackCombo() {
    const P = ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3'];
    let s = '';
    const base = 88, top = 20;
    /* 左panel：5 根 */
    for (let i = 0; i < 5; i++) {
      const x = 20 + i * 11, w = 7;
      let y = base;
      [0.33, 0.09, 0.18, 0.22, 0.18].forEach((p, k) => {
        const h = (base - top) * p * (0.9 + (i % 3) * 0.05);
        y -= h;
        s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + P[k] + '"></rect>';
      });
    }
    /* 右panel：2 根 */
    for (let i = 0; i < 2; i++) {
      const x = 86 + i * 18, w = 10;
      let y = base;
      [0.34, 0.10, 0.20, 0.18, 0.18].forEach((p, k) => {
        const h = (base - top) * p * (0.95 + i * 0.06);
        y -= h;
        s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + P[k] + '"></rect>';
      });
    }
    s += '<line x1="16" y1="' + top + '" x2="16" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="16" y1="' + base + '" x2="76" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="82" y1="' + base + '" x2="132" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '百分比堆积组合图');
  },
  /* 多组分类柱状图：每组四根并排柱，柱顶误差棒 + 一个散点 */
  multiCatBar() {
    const P = ['#5B8FC9', '#E8A33D', '#7FB069', '#C9707A'];
    let s = '';
    const base = 86, top = 18, bw = 6, gap = 1.5, ggap = 7, x0 = 22, n = 6;
    for (let g = 0; g < n; g++) {
      const gx = x0 + g * (bw * 4 + gap * 3 + ggap);
      for (let k = 0; k < 4; k++) {
        const x = gx + k * (bw + gap);
        const v = [0.62, 0.12, 0.38, 0.24][k] * (0.82 + ((g + k) % 3) * 0.11);
        const h = (base - top) * v;
        const y = base - h;
        s += '<rect x="' + x + '" y="' + y + '" width="' + bw + '" height="' + h + '" fill="' + P[k] + '"></rect>';
        const e = h * 0.16;
        s += '<line x1="' + (x + bw / 2) + '" y1="' + (y - e) + '" x2="' + (x + bw / 2) + '" y2="' + y
          + '" stroke="#3A3F4B" stroke-width="0.7"></line>'
          + '<line x1="' + (x + bw / 2 - 1.6) + '" y1="' + (y - e) + '" x2="' + (x + bw / 2 + 1.6) + '" y2="' + (y - e)
          + '" stroke="#3A3F4B" stroke-width="0.7"></line>';
      }
    }
    s += '<line x1="16" y1="' + top + '" x2="16" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="16" y1="' + base + '" x2="' + (x0 + n * (bw * 4 + gap * 3 + ggap) - ggap) + '" y2="' + base
      + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '多组分类柱状图');
  },
  /* 比例柱状图：每组两根、每根归一到 1.0 的双色柱 */
  proportionBar() {
    const P = ['#5CB85C', '#F0A030'];
    let s = '';
    const base = 84, top = 24, n = 9, bw = 7, bgap = 2, ggap = 6, x0 = 22;
    for (let g = 0; g < n; g++) {
      const gx = x0 + g * (bw * 2 + bgap + ggap);
      for (let r = 0; r < 2; r++) {
        const x = gx + r * (bw + bgap);
        const frac = 0.58 + ((g + r) % 4) * 0.03;
        const h1 = (base - top) * frac;
        s += '<rect x="' + x + '" y="' + (base - h1) + '" width="' + bw + '" height="' + h1 + '" fill="' + P[0] + '"></rect>'
          + '<rect x="' + x + '" y="' + top + '" width="' + bw + '" height="' + ((base - top) - h1) + '" fill="' + P[1] + '"></rect>';
      }
    }
    s += '<line x1="16" y1="' + top + '" x2="16" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="16" y1="' + base + '" x2="148" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '比例柱状图');
  },
  /* 批量矩阵条形图：五列小面板，每格一根 100% 横条 */
  matrixBar() {
    const P = ['#4DB6AC', '#4C78A8', '#F5858A'];
    let s = '';
    const cols = 5, rows = 5, x0 = 14, y0 = 22, cw = 27, rh = 13, bw = 18, bh = 7;
    for (let c = 0; c < cols; c++) {
      const cx = x0 + c * cw;
      s += '<rect x="' + (cx + 1) + '" y="14" width="' + (bw) + '" height="4" fill="#DDE3EC"></rect>';
      for (let r = 0; r < rows; r++) {
        const y = y0 + r * rh;
        if (c === 4 && r > 3) break;
        const parts = [0.34 + ((r + c) % 3) * 0.08, 0.36 - ((r + c) % 2) * 0.1];
        parts.push(1 - parts[0] - parts[1]);
        let x = cx;
        parts.forEach((p, k) => {
          const w = bw * Math.max(0.08, p);
          s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + bh + '" fill="' + P[k] + '"></rect>';
          x += w;
        });
      }
    }
    s += '<line x1="' + x0 + '" y1="' + (y0 + rows * rh) + '" x2="' + (x0 + cols * cw - 6) + '" y2="'
      + (y0 + rows * rh) + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '批量矩阵条形图');
  },
  /* 堆积截断柱状图：柱到半腰断开，轴上有断口斜线 */
  pctStackCut() {
    const P = ['#4A6FBF', '#7CB342', '#E07A5F', '#9B8EC4', '#F2B23C'];
    let s = '';
    const base = 88, top = 20, cutTop = 56, cutBot = 62, w = 20, gap = 10, x0 = 26;
    for (let i = 0; i < 4; i++) {
      const x = x0 + i * (w + gap);
      /* 下半截 0–25 */
      s += '<rect x="' + x + '" y="' + cutBot + '" width="' + w + '" height="' + (base - cutBot) + '" fill="' + P[0] + '"></rect>';
      /* 上半截剩下的段 */
      let y = cutTop;
      [0.30, 0.18, 0.12, 0.10].forEach((p, k) => {
        const h = (cutTop - top) * p * (1 + i * 0.04);
        s += '<rect x="' + x + '" y="' + (y - h) + '" width="' + w + '" height="' + h + '" fill="' + P[(k + 1) % P.length] + '"></rect>';
        y -= h;
      });
    }
    s += '<line x1="18" y1="' + top + '" x2="18" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<path d="M14 ' + (cutTop + 1) + ' l8 4 M14 ' + (cutBot - 3) + ' l8 4" stroke="#8b94a5" stroke-width="1" fill="none"></path>'
      + '<line x1="18" y1="' + base + '" x2="148" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '堆积截断柱状图');
  },
  /* 双向分组柱状图：零线居中，正右负左 */
  divergingGroup() {
    const P = ['#2E86AB', '#5BA3C7', '#8FBFD8', '#7FB069', '#C9D6A3', '#E8A33D', '#E07A5F', '#C94F4F'];
    let s = '';
    const x0 = 80, base = 86, h = 8, gap = 4;
    const rows = [[0.9, [0.55, 0.25, 0.1]], [0.72, [0.4, 0.2, 0.12]], [0.62, [0.3, 0.18, 0.14]],
      [-0.55, [0.3, 0.15, 0.1]], [-0.78, [0.4, 0.25, 0.13]], [-0.6, [0.32, 0.16, 0.12]]];
    const W = 46;
    rows.forEach((r, i) => {
      const y = 18 + i * (h + gap);
      let acc = 0;
      r[1].forEach((frac, k) => {
        const w = W * frac;
        const x = r[0] > 0 ? x0 + acc : x0 - acc - w;
        s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + P[(i + k) % P.length] + '"></rect>';
        acc += w;
      });
    });
    s += '<line x1="' + x0 + '" y1="14" x2="' + x0 + '" y2="' + (18 + 6 * (h + gap) - gap + 2) + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="18" y1="' + (18 + 6 * (h + gap) - gap + 2) + '" x2="142" y2="' + (18 + 6 * (h + gap) - gap + 2) + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '双向分组柱状图');
  },
  /* 物种丰度堆积柱状图：一排细条 + 底部三段分组带 + 灰条说明 */
  abundanceGroup() {
    const P = ['#B39DDB', '#66BB6A', '#FFB74D', '#9FA8DA', '#4DB6AC', '#EF9A9A'];
    const B = ['#4DD0E1', '#E040C0', '#F4511E'];
    let s = '';
    const n = 60, x0 = 18, base = 86, top = 22, w = 1.9;
    for (let i = 0; i < n; i++) {
      let y = base;
      const segs = [0.30 + 0.12 * Math.sin(i / 5), 0.22 + 0.1 * Math.cos(i / 7), 0.18, 0.14, 0.10, 0.06];
      const tot = segs.reduce((a, b) => a + b, 0);
      segs.forEach((p, k) => {
        const h = (base - top) * (p / tot);
        y -= h;
        s += '<rect x="' + (x0 + i * w) + '" y="' + y + '" width="' + w + '" height="' + h
          + '" fill="' + P[k % P.length] + '"></rect>';
      });
    }
    [[0, 20], [20, 40], [40, 60]].forEach((rg, bi) => {
      s += '<rect x="' + (x0 + rg[0] * w) + '" y="' + (base + 2) + '" width="' + ((rg[1] - rg[0]) * w)
        + '" height="7" fill="' + B[bi] + '"></rect>';
    });
    s += '<rect x="' + x0 + '" y="' + (base + 11) + '" width="' + (n * w) + '" height="7" fill="#E6E6E6" stroke="#B0B0B0"></rect>'
      + '<line x1="' + x0 + '" y1="' + top + '" x2="' + x0 + '" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<text x="' + (x0 - 3) + '" y="' + (top + 2) + '" font-size="6" fill="#6B7280" text-anchor="end">100%</text>'
      + '<text x="' + (x0 - 3) + '" y="' + base + '" font-size="6" fill="#6B7280" text-anchor="end">0%</text>';
    return _svg(s, '物种丰度堆积柱状图');
  },
  /* 李克特图：中间零线、左右各两段、两端写合计 */
  likert() {
    const P = ['#2F4B8F', '#98A8CE', '#F4A3A3', '#E62A21'];
    let s = '';
    const x0 = 80, h = 9, gap = 6, W = 66;
    const rows = [[0.30, 0.16, 0.18, 0.36], [0.24, 0.18, 0.20, 0.38], [0.18, 0.14, 0.22, 0.46], [0.12, 0.10, 0.24, 0.54]];
    rows.forEach((r, i) => {
      const y = 22 + i * (h + gap);
      let xl = x0, xr = x0;
      /* 左：外(深) 内(浅) */
      const dl = W * r[1], dl2 = W * r[0];
      s += '<rect x="' + (xl - dl) + '" y="' + y + '" width="' + dl + '" height="' + h + '" fill="' + P[1] + '"></rect>';
      s += '<rect x="' + (xl - dl - dl2) + '" y="' + y + '" width="' + dl2 + '" height="' + h + '" fill="' + P[0] + '"></rect>';
      const dr = W * r[2], dr2 = W * r[3];
      s += '<rect x="' + xr + '" y="' + y + '" width="' + dr + '" height="' + h + '" fill="' + P[2] + '"></rect>';
      s += '<rect x="' + (xr + dr) + '" y="' + y + '" width="' + dr2 + '" height="' + h + '" fill="' + P[3] + '"></rect>';
    });
    s += '<line x1="' + x0 + '" y1="18" x2="' + x0 + '" y2="' + (22 + 4 * (h + gap) - gap + 2) + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '李克特图');
  },
  /* 堆积条形图：横向 100% 堆积 + 右侧竖排图例 */
  hbarPct() {
    const P = ['#B39DDB', '#9FA8DA', '#EF9A9A', '#FFB74D', '#66BB6A'];
    let s = '';
    const x0 = 30, w = 100, h = 10, gap = 5;
    const parts = [[0.18, 0.20, 0.24, 0.22, 0.16], [0.30, 0.18, 0.20, 0.18, 0.14],
      [0.14, 0.26, 0.22, 0.24, 0.14], [0.24, 0.22, 0.18, 0.20, 0.16]];
    parts.forEach((ps, i) => {
      let x = x0;
      const y = 20 + i * (h + gap);
      ps.forEach((v, k) => {
        const ww = w * v;
        s += '<rect x="' + x + '" y="' + y + '" width="' + ww + '" height="' + h + '" fill="' + P[k] + '"></rect>';
        x += ww;
      });
    });
    s += '<line x1="' + x0 + '" y1="16" x2="' + x0 + '" y2="' + (20 + 4 * (h + gap) - gap) + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="' + x0 + '" y1="' + (20 + 4 * (h + gap) - gap) + '" x2="' + (x0 + w) + '" y2="' + (20 + 4 * (h + gap) - gap) + '" stroke="#8b94a5" stroke-width="1"></line>';
    for (let k = 0; k < 5; k++) {
      s += '<rect x="138" y="' + (22 + k * 11) + '" width="6" height="6" fill="' + P[k] + '"></rect>';
    }
    return _svg(s, '堆积条形图');
  },
  /* 分组百分比堆积柱状图：柱都顶到 100%，右侧一列分页图例 */
  stackGroupPct() {
    const P = ['#3B6BB5', '#E8863B', '#2E9E97', '#4CAF50', '#8E44AD', '#F2D14B'];
    const B = ['#4DD0E1', '#E040C0', '#F4511E'];
    const base = 88, top = 20, w = 13, gap = 5, n = 6, x0 = 16;
    let s = '';
    [[0, 2], [2, 4], [4, 6]].forEach((rg, bi) => {
      const bx = x0 + rg[0] * (w + gap) - 1;
      const bw = (rg[1] - rg[0]) * (w + gap) - gap + 2;
      s += '<rect x="' + bx + '" y="' + (top - 8) + '" width="' + bw + '" height="6" fill="' + B[bi] + '"></rect>';
    });
    for (let i = 0; i < n; i++) {
      let y = base;
      const parts = [0.26, 0.18, 0.14, 0.10, 0.12, 0.12, 0.08];
      parts.forEach((p, k) => {
        const h = (base - top) * p;
        y -= h;
        s += '<rect x="' + (x0 + i * (w + gap)) + '" y="' + y + '" width="' + w + '" height="' + h
          + '" fill="' + P[k % P.length] + '" stroke="#fff" stroke-width="0.6"></rect>';
      });
    }
    s += '<line x1="12" y1="' + base + '" x2="' + (x0 + n * (w + gap) + 4) + '" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="12" y1="' + (top - 2) + '" x2="12" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    /* 右侧分页图例 */
    for (let k = 0; k < 5; k++) {
      const ly = 26 + k * 11;
      s += '<rect x="118" y="' + ly + '" width="6" height="6" fill="' + P[k % P.length] + '"></rect>'
        + '<rect x="127" y="' + ly + '" width="' + (28 - k * 3) + '" height="6" fill="#DDE3EC"></rect>';
    }
    s += '<path d="M118 84 l3 -4 l3 4 Z" fill="#8b94a5"></path>'
      + '<path d="M118 92 l3 4 l3 -4 Z" fill="#8b94a5"></path>'
      + '<text x="128" y="92" font-size="6" fill="#8b94a5">1 / 2</text>';
    return _svg(s, '分组百分比堆积柱状图');
  },
  /* 分组堆积柱状图：柱 + 顶部三段大组色带 */
  stackGroup() {
    const P = ['#3B6BB5', '#E8863B', '#2E9E97', '#4CAF50', '#8E44AD', '#F2D14B'];
    const B = ['#4DD0E1', '#E040C0', '#F4511E'];
    const base = 88, top = 24, w = 13, gap = 5, n = 6;
    const x0 = 16 + (128 - n * w - (n - 1) * gap) / 2;
    let s = '';
    /* 色带：2 / 2 / 2 三段 */
    [[0, 2], [2, 4], [4, 6]].forEach((rg, bi) => {
      const bx = x0 + rg[0] * (w + gap) - 1;
      const bw = (rg[1] - rg[0]) * (w + gap) - gap + 2;
      s += '<rect x="' + bx + '" y="' + (top - 12) + '" width="' + bw + '" height="7" fill="' + B[bi] + '"></rect>';
    });
    for (let i = 0; i < n; i++) {
      let y = base;
      const parts = [0.26, 0.18, 0.14, 0.10, 0.12, 0.08];
      const shift = (i % 3) * 0.03;
      parts.forEach((p, k) => {
        const h = (base - top) * Math.min(0.9, p + (k === 1 ? shift : 0));
        y -= h;
        s += '<rect x="' + (x0 + i * (w + gap)) + '" y="' + y + '" width="' + w + '" height="' + h
          + '" fill="' + P[k % P.length] + '" stroke="#fff" stroke-width="0.6"></rect>';
      });
    }
    s += '<line x1="14" y1="' + base + '" x2="152" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="14" y1="' + (top - 6) + '" x2="14" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '分组堆积柱状图');
  },
  /* 百分比堆积柱状图：四根柱都顶到同一根 100% 虚线，柱顶写合计 */
  pctStack() {
    const P = ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759'];
    const base = 88, top = 26, w = 20, gap = 8;
    let s = '';
    s += '<line x1="14" y1="' + top + '" x2="152" y2="' + top + '" stroke="#C7CEDA" stroke-width="1" stroke-dasharray="3 3"></line>';
    const mix = [[0.22, 0.30, 0.20, 0.28], [0.52, 0.18, 0.18, 0.12], [0.36, 0.24, 0.22, 0.18], [0.28, 0.22, 0.26, 0.24]];
    mix.forEach((parts, i) => {
      let y = base;
      const x = 20 + i * (w + gap);
      parts.forEach((p, k) => {
        const h = (base - top) * p;
        y -= h;
        s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + P[k]
          + '" stroke="#fff" stroke-width="0.8"></rect>';
      });
      s += '<text x="' + (x + w / 2) + '" y="' + (top - 4) + '" font-size="7" fill="#6B7280" text-anchor="middle">'
        + (120 + i * 35) + '</text>';
    });
    s += '<line x1="14" y1="' + base + '" x2="152" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="14" y1="' + top + '" x2="14" y2="' + base + '" stroke="#8b94a5" stroke-width="1"></line>';
    return _svg(s, '百分比堆积柱状图');
  },
  /* 双形态堆积柱状图：上下两块，上计数下百分比，同 x 同色 */
  dualStack() {
    const P = ['#6A8CC7', '#7FB069', '#4FB3A9', '#F2C14E', '#E07A5F', '#9B8EC4'];
    let s = '';
    const x0 = 16, w = 128, n = 6, bw = 12, gapx = 3;
    const panel = (yTop, yBot, pct) => {
      let d = '';
      for (let i = 0; i < n; i++) {
        let y = yBot;
        const cells = pct
          ? [0.30, 0.18, 0.12, 0.10, 0.18, 0.12]
          : [0.22, 0.14, 0.09, 0.08, 0.13, 0.09];
        const jitter = ((i * 7) % 5) / 60;
        cells.forEach((c, k) => {
          const h = (pct ? 38 : 40) * Math.min(0.9, c + jitter);
          y -= h;
          d += '<rect x="' + (x0 + i * (bw + gapx)) + '" y="' + y + '" width="' + bw + '" height="' + h
            + '" fill="' + P[k % P.length] + '"></rect>';
        });
      }
      return '<line x1="' + x0 + '" y1="' + yTop + '" x2="' + x0 + '" y2="' + yBot + '" stroke="#8b94a5" stroke-width="1"></line>'
        + '<line x1="' + x0 + '" y1="' + yBot + '" x2="' + (x0 + w) + '" y2="' + yBot + '" stroke="#8b94a5" stroke-width="1"></line>' + d;
    };
    s += panel(20, 56, false);
    s += panel(66, 96, true);
    return _svg(s, '双形态堆积柱状图');
  },
  /* 堆叠蝴蝶图：中间一列年份、左右镜像堆叠横条 + 顶部镜像刻度 */
  stackButterfly() {
    const P = ['#1F3A5F', '#F0656B', '#F5A73B', '#4FC3E8'];
    let s = '';
    const yA = 22;
    s += '<line x1="8" y1="' + yA + '" x2="66" y2="' + yA + '" stroke="#8b94a5" stroke-width="1"></line>'
      + '<line x1="94" y1="' + yA + '" x2="152" y2="' + yA + '" stroke="#8b94a5" stroke-width="1"></line>';
    [0, 1, 2].forEach((k) => {
      const xl = 66 - k * 29;
      const xr = 94 + k * 29;
      s += '<line x1="' + xl + '" y1="18" x2="' + xl + '" y2="22" stroke="#8b94a5" stroke-width="1"></line>'
        + '<line x1="' + xr + '" y1="18" x2="' + xr + '" y2="22" stroke="#8b94a5" stroke-width="1"></line>';
    });
    /* 每行左右各一条堆叠横条，从左到右：P0 P1 P2 P3 | 年份 | P3 P2 P1 P0 */
    const widths = [[16, 12, 7, 7], [12, 16, 6, 6], [10, 14, 6, 6]];
    for (let r = 0; r < 3; r++) {
      const y = 34 + r * 18;
      let x = 66;
      /* 左侧从零线往左：P3 P2 P1 P0 */
      for (let k = 3; k >= 0; k--) {
        const w = widths[r][3 - k];
        x -= w;
        s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="11" fill="' + P[k] + '"></rect>';
      }
      let xr = 94;
      for (let k = 3; k >= 0; k--) {
        const w = widths[r][3 - k];
        s += '<rect x="' + xr + '" y="' + y + '" width="' + w + '" height="11" fill="' + P[k] + '"></rect>';
        xr += w;
      }
    }
    return _svg(s, '堆叠蝴蝶图');
  },
  /* 堆叠误差柱状图：两根柱、柱内分两段、柱顶各挑一根误差棒 */
  stackErr() {
    const P = FIG_PAL;
    const base = 86, h = 62, w = 22;
    const bar = (x, seg1, seg2, err) => {
      const h1 = h * seg1;
      const h2 = h * seg2;
      let s = '<rect x="' + x + '" y="' + (base - h1) + '" width="' + w + '" height="' + h1 + '" fill="' + P[3] + '"></rect>'
        + '<rect x="' + x + '" y="' + (base - h1 - h2) + '" width="' + w + '" height="' + h2 + '" fill="' + P[1] + '"></rect>';
      const top = base - h1 - h2 - 4;
      const cx = x + w / 2;
      s += '<line x1="' + cx + '" y1="' + (top - err) + '" x2="' + cx + '" y2="' + (top + err) + '" stroke="#2B2F45" stroke-width="1.2"></line>'
        + '<line x1="' + (cx - 4) + '" y1="' + (top - err) + '" x2="' + (cx + 4) + '" y2="' + (top - err) + '" stroke="#2B2F45" stroke-width="1.2"></line>'
        + '<line x1="' + (cx - 4) + '" y1="' + (top + err) + '" x2="' + (cx + 4) + '" y2="' + (top + err) + '" stroke="#2B2F45" stroke-width="1.2"></line>';
      return s;
    };
    let s = bar(26, 0.30, 0.55, 5) + bar(70, 0.60, 0.25, 6) + bar(114, 0.42, 0.40, 4);
    s += '<line x1="14" y1="' + base + '" x2="152" y2="' + base + '" stroke="#8b94a5" stroke-width="1.2"></line>'
      + '<line x1="14" y1="18" x2="14" y2="' + base + '" stroke="#8b94a5" stroke-width="1.2"></line>';
    return _svg(s, '堆叠误差柱状图');
  },
  /* 阶梯 3D 饼图：真投影画三个不同高度的扇柱，缩到 160×100 也一眼看出高低 */
  pie_steps(seed) {
    const cx = 80, cy = 66, R = 44, ky = 0.42;
    const cols = ['#8e24aa', '#d81b60', '#1fa463', '#f2a007', '#2a6fe0'];
    const rad = Math.PI / 180;
    const P = (a, r, z) => {
      const x = cx + r * Math.cos(a * rad), y = cy - (z || 0) - ky * r * Math.sin(a * rad);
      return x.toFixed(1) + ',' + y.toFixed(1);
    };
    const dk = (hex, f) => {
      const n = parseInt(hex.slice(1), 16);
      const r = Math.round(((n >> 16) & 255) * (1 - f));
      const g = Math.round(((n >> 8) & 255) * (1 - f));
      const b = Math.round((n & 255) * (1 - f));
      return 'rgb(' + r + ',' + g + ',' + b + ')';
    };
    const wedges = [
      { a0: 92, a1: 20, h: 6, c: cols[3] },
      { a0: 20, a1: -40, h: 26, c: cols[0] },
      { a0: -40, a1: -120, h: 13, c: cols[1] },
      { a0: -120, a1: -205, h: 5, c: cols[2] },
      { a0: -205, a1: -268, h: 18, c: cols[4] },
    ];
    let s = '<ellipse cx="' + cx + '" cy="' + (cy + 2) + '" rx="' + (R + 2) + '" ry="' + (ky * R + 2)
      + '" fill="#eef1f7"/>';
    /* 从后往前：mid 角 sin 大的先画 */
    const order = wedges.slice().sort((p, q) => Math.sin((q.a0 + q.a1) / 2 * rad) - Math.sin((p.a0 + p.a1) / 2 * rad));
    order.forEach((w) => {
      /* 正面墙段（sin<0 的那段弧吃满高度） */
      const lo = Math.max(w.a1, -360), hi = w.a0;
      let run = null;
      const walls = [];
      for (let a = lo; a <= hi; a += 6) {
        if (Math.sin(a * rad) < 0) {
          if (!run) run = [a, a]; else run[1] = a;
        } else if (run) { walls.push(run); run = null; }
      }
      if (run) walls.push(run);
      walls.forEach((r) => {
        let d = 'M' + P(r[0], R, w.h);
        for (let a = r[0] + 6; a < r[1]; a += 6) d += 'L' + P(a, R, w.h);
        d += 'L' + P(r[1], R, w.h) + 'L' + P(r[1], R, 0);
        for (let a = r[1] - 6; a > r[0]; a -= 6) d += 'L' + P(a, R, 0);
        d += 'L' + P(r[0], R, 0) + 'Z';
        s += '<path d="' + d + '" fill="' + dk(w.c, 0.34) + '"/>';
      });
      /* 两个径向侧壁：把不同高度的顶面之间那道缝填上 */
      [w.a0, w.a1].forEach((a) => {
        s += '<path d="M' + P(a, 0, 0) + 'L' + P(a, R, 0) + 'L' + P(a, R, w.h) + 'L'
          + P(a, 0, w.h) + 'Z" fill="' + dk(w.c, 0.22) + '"/>';
      });
      /* 顶面 */
      let d = 'M' + P((w.a0 + w.a1) / 2, 0, w.h);
      for (let a = w.a1; a <= w.a0; a += 6) d += 'L' + P(a, R, w.h);
      d += 'L' + P(w.a0, R, w.h) + 'Z';
      s += '<path d="' + d + '" fill="' + w.c + '"/>';
    });
    return _svg(s, '三维阶梯饼图');
  },
  pie3d(seed) {
    let s = '';
    for (let k = 6; k > 0; k--) {
      s += '<ellipse cx="80" cy="' + (50 + k * 2) + '" rx="34" ry="16" fill="' + FIG_PAL[0]
        + '" opacity="' + (0.30 + k * 0.03) + '"></ellipse>';
    }
    s += '<ellipse cx="80" cy="50" rx="34" ry="16" fill="' + FIG_PAL[0] + '"></ellipse>'
      + '<path d="M80,50 L80,34 A34,16 0 0 1 108,44 Z" fill="' + FIG_PAL[1] + '"></path>'
      + '<path d="M80,50 L108,44 A34,16 0 0 1 96,60 Z" fill="' + FIG_PAL[2] + '"></path>';
    return _svg(s, '3D饼图');
  },
  funnel(seed) {
    const rows = [[18, 124], [30, 104], [42, 82], [54, 62]];
    let s = '';
    rows.forEach((r, i) => {
      const y = 14 + i * 19;
      s += '<path d="M' + r[0] + ',' + y + ' L' + (r[0] + r[1]) + ',' + y + ' L'
        + (r[0] + r[1] - 9) + ',' + (y + 15) + ' L' + (r[0] + 8) + ',' + (y + 15)
        + ' Z" fill="' + FIG_PAL[i] + '" opacity="0.9"></path>';
    });
    return _svg(s, '漏斗图');
  },
  pyramid(seed) {
    let s = '<line x1="80" y1="10" x2="80" y2="90" stroke="#c9d0dd"></line>';
    for (let i = 0; i < 5; i++) {
      const y = 18 + i * 15, w = 42 - i * 5;
      s += '<rect x="' + (78 - w) + '" y="' + y + '" width="' + w + '" height="9" rx="1.5" fill="'
        + FIG_PAL[0] + '" opacity="0.85"></rect>'
        + '<rect x="82" y="' + y + '" width="' + (w - 4) + '" height="9" rx="1.5" fill="'
        + FIG_PAL[2] + '" opacity="0.85"></rect>';
    }
    return _svg(s, '金字塔图');
  },
  diverging(seed) {
    let s = '<line x1="80" y1="12" x2="80" y2="88" stroke="#33415c" stroke-width="1"></line>';
    for (let i = 0; i < 6; i++) {
      const y = 16 + i * 13, w = 16 + ((i * 9) % 40);
      s += '<rect x="' + (78 - w) + '" y="' + y + '" width="' + w + '" height="8" rx="1.5" fill="'
        + FIG_PAL[0] + '" opacity="0.85"></rect>'
        + '<rect x="82" y="' + y + '" width="' + (w * 0.6 + 6) + '" height="8" rx="1.5" fill="'
        + FIG_PAL[3] + '" opacity="0.85"></rect>';
    }
    return _svg(s, '正负条形图');
  },
  dot(seed) {
    let s = '';
    for (let i = 0; i < 6; i++) {
      const y = 16 + i * 13, w = 20 + ((i * 11) % 62);
      s += '<line x1="22" y1="' + y + '" x2="' + (22 + w) + '" y2="' + y + '" stroke="#dbe2ee"></line>'
        + '<circle cx="' + (22 + w) + '" cy="' + y + '" r="3.4" fill="' + FIG_PAL[i % 5] + '"></circle>';
    }
    return _svg(s, '点图');
  },
  river(seed) {
    let s = '';
    for (let g = 0; g < 3; g++) {
      const off = 16 + g * 10;
      s += '<path d="M14,' + (60 - off) + ' C50,' + (44 - off) + ' 96,' + (72 - off) + ' 146,' + (52 - off)
        + ' L146,' + (74 - off) + ' C96,' + (92 - off) + ' 50,' + (66 - off) + ' 14,' + (78 - off)
        + ' Z" fill="' + FIG_PAL[g] + '" opacity="0.55"></path>';
    }
    return _svg(s, '河流图');
  },
  slope(seed) {
    let s = '<line x1="40" y1="10" x2="40" y2="90" stroke="#e6ebf4"></line>'
      + '<line x1="120" y1="10" x2="120" y2="90" stroke="#e6ebf4"></line>';
    for (let i = 0; i < 4; i++) {
      const y1 = 22 + i * 17, y2 = 30 + ((i * 13) % 4) * 12;
      s += '<line x1="40" y1="' + y1 + '" x2="120" y2="' + y2 + '" stroke="' + FIG_PAL[i]
        + '" stroke-width="1.8"></line>'
        + '<circle cx="40" cy="' + y1 + '" r="3" fill="' + FIG_PAL[i] + '"></circle>'
        + '<circle cx="120" cy="' + y2 + '" r="3" fill="' + FIG_PAL[i] + '"></circle>';
    }
    return _svg(s, '坡道图');
  },
  dumbbell(seed) {
    let s = '';
    for (let i = 0; i < 5; i++) {
      const y = 18 + i * 15, x1 = 34 + ((i * 9) % 26), x2 = 92 + ((i * 7) % 34);
      s += '<line x1="' + x1 + '" y1="' + y + '" x2="' + x2 + '" y2="' + y + '" stroke="#dbe2ee" stroke-width="3"></line>'
        + '<circle cx="' + x1 + '" cy="' + y + '" r="4" fill="' + FIG_PAL[0] + '"></circle>'
        + '<circle cx="' + x2 + '" cy="' + y + '" r="4" fill="' + FIG_PAL[3] + '"></circle>';
    }
    return _svg(s, '哑铃图');
  },
  ridge(seed) {
    let s = '';
    for (let g = 3; g >= 0; g--) {
      const base = 26 + g * 15;
      s += '<path d="M16,' + base + ' C40,' + (base - 26) + ' 54,' + (base - 4) + ' 74,' + base
        + ' C92,' + (base + 8) + ' 118,' + (base - 22) + ' 146,' + base
        + ' L146,' + (base + 4) + ' L16,' + (base + 4) + ' Z" fill="' + FIG_PAL[g]
        + '" opacity="0.7"></path>';
    }
    return _svg(s, '山脊图');
  },
  beeswarm(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let g = 0; g < 3; g++) {
      const cx = 42 + g * 38;
      for (let i = 0; i < 9; i++) {
        s += '<circle cx="' + (cx + ((i % 3) - 1) * 5 + rnd() * 2) + '" cy="' + (26 + i * 6)
          + '" r="2.4" fill="' + FIG_PAL[g] + '" opacity="0.75"></circle>';
      }
    }
    return _svg(s, '蜂群图');
  },
  /* 蜂群图·排布可调：中间宽两头窄的菱形簇，五组五色，对齐原卡片 */
  swarmFan(seed) {
    const rnd = _lcg(seed);
    const pal = ['#d6a376', '#9d2cb1', '#7a83d8', '#efc1c6', '#91bcb7'];
    let s = '<line x1="14" y1="8" x2="14" y2="96" stroke="#a3a5ab" stroke-width="1"></line>'
      + '<line x1="14" y1="96" x2="150" y2="96" stroke="#a3a5ab" stroke-width="1"></line>';
    for (let g = 0; g < 5; g++) {
      const cx = 23 + g * 27;
      for (let i = 0; i < 9; i++) {
        const k = Math.round((1 - Math.abs(i - 4) / 5.2) * 2);   /* 中间三行最宽，两头收成一点 */
        for (let j = -k; j <= k; j++) {
          s += '<circle cx="' + (cx + j * 3.8) + '" cy="' + (26 + i * 7.2)
            + '" r="1.9" fill="' + pal[g] + '" opacity="0.85"></circle>';
        }
      }
    }
    return _svg(s, '蜂群图');
  },
  hexbin(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let row = 0; row < 5; row++) {
      for (let col = 0; col < 8; col++) {
        const x = 20 + col * 16 + (row % 2 ? 8 : 0), y = 18 + row * 14;
        const r = 2 + rnd() * 4;
        s += '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="'
          + FIG_PAL[Math.min(4, Math.floor(rnd() * 5))] + '" opacity="0.8"></circle>';
      }
    }
    return _svg(s, '六边形分箱');
  },
  pack(seed) {
    return _svg('<circle cx="66" cy="52" r="30" fill="' + FIG_PAL[0] + '" opacity="0.9"></circle>'
      + '<circle cx="104" cy="38" r="20" fill="' + FIG_PAL[1] + '" opacity="0.9"></circle>'
      + '<circle cx="108" cy="74" r="15" fill="' + FIG_PAL[2] + '" opacity="0.9"></circle>'
      + '<circle cx="40" cy="82" r="10" fill="' + FIG_PAL[3] + '" opacity="0.9"></circle>', '包泡图');
  },
  matrix(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        const x0 = 16 + j * 44, y0 = 12 + i * 28;
        s += '<rect x="' + x0 + '" y="' + y0 + '" width="40" height="24" rx="2" fill="#f6f8fc" stroke="#e6ebf4"></rect>';
        if (i > j) {
          for (let k = 0; k < 7; k++) {
            s += '<circle cx="' + (x0 + 4 + rnd() * 32) + '" cy="' + (y0 + 3 + rnd() * 18)
              + '" r="1.5" fill="#5b6472" opacity="0.6"></circle>';
          }
        } else if (i === j) {
          s += '<path d="M' + (x0 + 6) + ',' + (y0 + 18) + ' Q' + (x0 + 20) + ',' + (y0 - 3) + ' '
            + (x0 + 34) + ',' + (y0 + 18) + '" fill="none" stroke="' + FIG_PAL[0] + '" stroke-width="1.6"></path>';
        }
      }
    }
    return _svg(s, '散点矩阵');
  },
  /* ---- 高阶分析（advanced）缩略图 ---- */
  venn(seed) {
    return _svg('<circle cx="66" cy="44" r="26" fill="' + FIG_PAL[0] + '" opacity="0.32"></circle>'
      + '<circle cx="94" cy="44" r="26" fill="' + FIG_PAL[1] + '" opacity="0.32"></circle>'
      + '<circle cx="80" cy="66" r="26" fill="' + FIG_PAL[2] + '" opacity="0.32"></circle>'
      + '<text x="58" y="40" font-size="9" fill="#5b6472">12</text>'
      + '<text x="100" y="40" font-size="9" fill="#5b6472">9</text>'
      + '<text x="80" y="86" font-size="9" fill="#5b6472">7</text>'
      + '<text x="80" y="52" font-size="10" font-weight="700" fill="#33415c">4</text>', '韦恩图');
  },
  upset(seed) {
    let s = '';
    const hs = [30, 24, 18, 14];
    hs.forEach((h, i) => {
      s += '<rect x="' + (24 + i * 26) + '" y="' + (58 - h) + '" width="18" height="' + h
        + '" rx="1.5" fill="' + FIG_PAL[0] + '" opacity="0.85"></rect>';
    });
    s += '<line x1="18" y1="62" x2="142" y2="62" stroke="#dfe5ef"></line>';
    for (let r = 0; r < 3; r++) {
      for (let i = 0; i < 4; i++) {
        const on = (i + r) % 3 === 0;
        s += '<circle cx="' + (33 + i * 26) + '" cy="' + (72 + r * 9) + '" r="3" fill="'
          + (on ? '#33415c' : '#dbe2ee') + '"></circle>';
      }
    }
    return _svg(s, 'UpSet');
  },
  calendar(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let m = 0; m < 5; m++) {
      for (let d = 0; d < 10; d++) {
        const v = rnd();
        s += '<rect x="' + (24 + d * 11) + '" y="' + (18 + m * 13) + '" width="9" height="11" rx="1.5" fill="'
          + FIG_PAL[0] + '" opacity="' + (0.12 + v * 0.78) + '"></rect>';
      }
    }
    return _svg(s, '日历热图');
  },
  dotplot(seed) {
    const rnd = _lcg(seed);
    let s = '';
    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 4; c++) {
        const v = rnd();
        s += '<circle cx="' + (40 + c * 28) + '" cy="' + (20 + r * 14) + '" r="'
          + (3 + v * 5) + '" fill="' + FIG_PAL[Math.min(4, Math.floor(v * 5))] + '" opacity="0.85"></circle>';
      }
    }
    return _svg(s, '标志基因点图');
  },
  parallel(seed) {
    const rnd = _lcg(seed);
    let s = '<line x1="28" y1="18" x2="28" y2="84" stroke="#e6ebf4"></line>'
      + '<line x1="66" y1="18" x2="66" y2="84" stroke="#e6ebf4"></line>'
      + '<line x1="104" y1="18" x2="104" y2="84" stroke="#e6ebf4"></line>'
      + '<line x1="138" y1="18" x2="138" y2="84" stroke="#e6ebf4"></line>';
    for (let g = 0; g < 5; g++) {
      let d = '';
      [28, 66, 104, 138].forEach((x, i) => {
        d += (i ? ' L' : 'M') + x + ',' + (22 + rnd() * 58);
      });
      s += '<path d="' + d + '" fill="none" stroke="' + FIG_PAL[g % FIG_PAL.length]
        + '" stroke-width="1.6" opacity="0.7"></path>';
    }
    return _svg(s, '平行坐标');
  },
  /* ---- 地图/词云/弦图/三元图/动态图（extra）缩略图 ---- */
  wordcloud(seed) {
    const items = [['血管通路', 15, 62, 40, 0], ['糖尿病肾病', 12, 60, 62, 1],
      ['血液透析', 10, 18, 52, 2], ['转录组', 9, 104, 34, 3],
      ['列线图', 8, 26, 30, 4], ['证候', 8, 118, 62, 5],
      ['机器学习', 7, 40, 76, 6], ['队列', 7, 102, 78, 7]];
    return _svg(items.map((t) => '<text x="' + t[2] + '" y="' + t[3] + '" font-size="' + t[1]
      + '" font-weight="700" fill="' + FIG_PAL[t[4] % FIG_PAL.length] + '" opacity="0.9">'
      + t[0] + '</text>').join(''), '词云');
  },
  chinamap(seed) {
    return _svg('<path d="M18,42 L30,32 L44,36 L52,26 L66,22 L78,26 L88,20 L100,24 L112,20 L122,28'
      + ' L132,26 L138,34 L132,42 L138,50 L130,58 L134,68 L124,74 L112,72 L104,78 L96,70 L84,74'
      + ' L74,66 L62,70 L52,60 L40,58 L32,50 Z" fill="' + FIG_PAL[1] + '" opacity="0.55"'
      + ' stroke="#ffffff" stroke-width="1.2"></path>'
      + '<ellipse cx="120" cy="52" rx="4" ry="6" fill="' + FIG_PAL[4] + '" opacity="0.8"></ellipse>'
      + '<rect x="108" y="60" width="34" height="30" rx="2" fill="#f7f9fc" stroke="#9aa4b5"'
      + ' stroke-width="0.8"></rect>'
      + '<text x="125" y="70" text-anchor="middle" font-size="6" fill="#5b6472">南海诸岛</text>'
      + '<path d="M116,76 L118,88 M126,74 L130,86 M122,80 L124,90" stroke="#5b6472"'
      + ' stroke-width="1.2"></path>', '中国地图');
  },
  worldmap(seed) {
    return _svg('<path d="M20,26 L38,22 L44,34 L38,48 L44,62 L34,76 L26,66 L20,50 Z" fill="'
      + FIG_PAL[1] + '" opacity="0.55"></path>'
      + '<path d="M50,58 L62,66 L58,80 L48,84 L44,72 Z" fill="' + FIG_PAL[3] + '" opacity="0.5"></path>'
      + '<path d="M66,26 L84,22 L96,30 L92,42 L80,44 L70,38 Z" fill="' + FIG_PAL[0] + '" opacity="0.5"></path>'
      + '<path d="M68,46 L86,44 L92,60 L82,78 L72,66 Z" fill="' + FIG_PAL[2] + '" opacity="0.5"></path>'
      + '<path d="M100,26 L126,24 L136,36 L130,52 L138,62 L124,72 L108,64 L100,50 L96,36 Z" fill="'
      + FIG_PAL[4] + '" opacity="0.5"></path>'
      + '<path d="M124,74 L136,72 L134,82 L124,82 Z" fill="' + FIG_PAL[5] + '" opacity="0.5"></path>', '世界地图');
  },
  chord(seed) {
    const cx = 80, cy = 52, r = 34;
    let s = '';
    for (let i = 0; i < 5; i++) {
      const a0 = i * 1.256 - Math.PI / 2;
      const a1 = a0 + 1.05;
      s += '<path d="M' + (cx + Math.cos(a0) * r) + ',' + (cy + Math.sin(a0) * r)
        + ' Q' + cx + ',' + cy + ' ' + (cx + Math.cos(a0 + 2.2) * r) + ','
        + (cy + Math.sin(a0 + 2.2) * r)
        + '" fill="none" stroke="' + FIG_PAL[i] + '" stroke-width="7" opacity="0.35"></path>';
      s += '<path d="M' + (cx + Math.cos(a0) * r) + ',' + (cy + Math.sin(a0) * r)
        + ' A' + r + ',' + r + ' 0 0 1 ' + (cx + Math.cos(a1) * r) + ','
        + (cy + Math.sin(a1) * r) + '" fill="none" stroke="' + FIG_PAL[i]
        + '" stroke-width="8"></path>';
    }
    return _svg(s, '弦图');
  },
  ternary(seed) {
    const h = 74, top = [80, 14], left = [24, 86], right = [136, 86];
    let s = '<path d="M' + left[0] + ',' + left[1] + ' L' + top[0] + ',' + top[1] + ' L'
      + right[0] + ',' + right[1] + ' Z" fill="#f7f9fc" stroke="#9aa4b5" stroke-width="1.2"></path>';
    for (let t = 1; t < 4; t++) {
      const f = t / 4;
      const a = [left[0] + (top[0] - left[0]) * f, left[1] + (top[1] - left[1]) * f];
      const b = [right[0] + (top[0] - right[0]) * f, right[1] + (top[1] - right[1]) * f];
      const c = [left[0] + (right[0] - left[0]) * f, left[1]];
      s += '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + b[0] + '" y2="' + b[1]
        + '" stroke="#e2e8f2" stroke-width="1"></line>'
        + '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + c[0] + '" y2="' + c[1]
        + '" stroke="#e2e8f2" stroke-width="1"></line>'
        + '<line x1="' + b[0] + '" y1="' + b[1] + '" x2="' + c[0] + '" y2="' + c[1]
        + '" stroke="#e2e8f2" stroke-width="1"></line>';
    }
    const rnd = _lcg(seed);
    for (let i = 0; i < 14; i++) {
      const u = rnd(), v = rnd();
      const fx = u > v ? 1 - u + v * 0.5 : u * 0.5 + v * 0.5;
      const fy = Math.abs(u - v) * 0.6 + 0.2;
      s += '<circle cx="' + (40 + fx * 76) + '" cy="' + (86 - fy * 60)
        + '" r="2.6" fill="' + FIG_PAL[i % 3] + '" opacity="0.8"></circle>';
    }
    return _svg(s, '三元图');
  },
  animate(seed) {
    let s = '';
    [ [58, 0], [42, 1], [30, 2], [20, 3] ].forEach((b) => {
      s += '<rect x="26" y="' + (20 + b[1] * 16) + '" width="' + b[0] + '" height="10" rx="2" fill="'
        + FIG_PAL[b[1]] + '" opacity="0.85"></rect>';
    });
    s += '<path d="M120,26 L138,40 L120,54 Z" fill="#5b6472" opacity="0.8"></path>'
      + '<text x="26" y="88" font-size="8" fill="#5b6472">2024Q1 → 2026Q4</text>';
    return _svg(s, '动态条形图');
  },
  empty(label) {
    return _svg('<text x="80" y="52" text-anchor="middle" font-size="11" fill="#9aa4b5">' + esc(label) + '</text>', label);
  },
};

/* 染色体结构图缩略图：几条高低不一的长条 + 色段 + 小标签，缩到 160×100 也认得出 */
function idiogramThumb(seed) {
  const C = ['#dceaf7', '#9cc4e4', '#f3e3a4', '#efa055', '#cf4436'];
  const r = _lcg(seed || 11);
  let s = '';
  const n = 9;
  const w = 9, gap = 6, x0 = 16;
  for (let i = 0; i < n; i++) {
    const h = 74 * (1 - i * 0.075) * (0.9 + r() * 0.2);
    const x = x0 + i * (w + gap);
    const y = 84 - h;
    s += '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="2" fill="#5b86b3"></rect>';
    let cy = y + 3;
    while (cy < 80) {
      const bh = 4 + r() * 6;
      s += '<rect x="' + x + '" y="' + cy + '" width="' + w + '" height="' + Math.min(bh, 84 - cy)
        + '" fill="' + C[Math.floor(r() * 5)] + '"></rect>';
      cy += bh;
    }
    if (i % 3 === 1) {
      s += '<circle cx="' + (x + w / 2) + '" cy="' + (y + h * 0.45) + '" r="2" fill="#e8703a" stroke="#fff" stroke-width="0.6"></circle>';
    }
  }
  s += '<line x1="12" y1="84" x2="148" y2="84" stroke="#c9d0dd"></line>';
  return _svg(s, '染色体结构图');
}

/* 缩略图缓存：同一 kind+seed 的 SVG 完全一致，反复搜/切分类不必重算 */
const _thumbCache = new Map();
function figThumbCached(kind, seed) {
  const k = kind + '|' + seed;
  let v = _thumbCache.get(k);
  if (v == null) { v = figThumb(kind, seed); _thumbCache.set(k, v); }
  return v;
}

function figThumb(kind, seed) {
  const s = (seed || 7);
  switch (kind) {
    case 'surface': case 'surface3d':
      return Thumbs.surface(s);
    case 'hist': case 'ecdf': case 'qq': case 'box': case 'violin': case 'raincloud':
      return Thumbs.dist(s, kind);
    case 'scatter': case 'bubble': case 'paired': case 'volcano': case 'manhattan':
      return Thumbs.scatter(s, kind);
    case 'scatter3d':
      return Thumbs.scat3d(s);
    case 'scatter3d_map':
      return Thumbs.scat3dMap(s);
    case 'linkedBar':
      return Thumbs.linkedBar(s);
    case 'barerr':
      return Thumbs.errbar(s);
    case 'wfall':
      return Thumbs.wfall(s);
    case 'yoy':
      return Thumbs.yoy(s);
    case 'rankbar':
      return Thumbs.rankbar(s);
    case 'facetbar':
      return Thumbs.facetbar(s);
    case 'posneg':
      return Thumbs.posneg(s);
    case 'line': case 'area': case 'trajectory': case 'roc': case 'calib': case 'km':
    case 'gsea': case 'pca': case 'cluster': case 'funnel':
      return Thumbs.line(s, kind);
    case 'pie': case 'donut': case 'treemap':
      return Thumbs.pie(s, kind);
    case 'heatmap': case 'corr': case 'oncoplot':
      return Thumbs.heat(s, kind);
    case 'sankey': case 'network': case 'chord': case 'tree':
      return Thumbs.flow(s, kind);
    case 'forest': case 'nomogram':
      return Thumbs.forest(s);
    case 'radar':
      return Thumbs.radar(s);
    case 'panel': case 'save':
      return Thumbs.panel(s, kind);
    case 'umap':
      return Thumbs.umap(s);
    case 'bar_grouped': case 'grouped': case 'barline':
      return Thumbs.grouped(s);
    case 'stacked':
      return Thumbs.stacked(s);
    case 'barh':
      return Thumbs.barh(s);
    case 'table':
      return Thumbs.table(s);
    case 'flow':
      return Thumbs.flowchart(s);
    case 'lollipop':
      return Thumbs.lollipop(s);
    case 'lollipop_rank':
      return Thumbs.lollipopRank(s);
    case 'density':
      return Thumbs.density(s);
    case 'sunburst':
      return Thumbs.sunburst(s);
    case 'polar':
      return Thumbs.polar(s);
    case 'rose':
      return Thumbs.rose(s);
    case 'pie3d':
      return Thumbs.pie3d(s);
    case 'pie_steps':
      return Thumbs.pie_steps(s);
    case 'pie_of_pie':
      return Thumbs.pieOfPie();
    case 'stack_err':
      return Thumbs.stackErr();
    case 'stack_butterfly':
      return Thumbs.stackButterfly();
    case 'dual_stack':
      return Thumbs.dualStack();
    case 'pct_stack':
      return Thumbs.pctStack();
    case 'stack_group':
      return Thumbs.stackGroup();
    case 'stack_group_pct':
      return Thumbs.stackGroupPct();
    case 'likert':
      return Thumbs.likert();
    case 'abundance_group':
      return Thumbs.abundanceGroup();
    case 'diverging_group':
      return Thumbs.divergingGroup();
    case 'pct_stack_cut':
      return Thumbs.pctStackCut();
    case 'matrix_bar':
      return Thumbs.matrixBar();
    case 'proportion_bar':
      return Thumbs.proportionBar();
    case 'multi_cat_bar':
      return Thumbs.multiCatBar();
    case 'pct_stack_combo':
      return Thumbs.pctStackCombo();
    case 'bubble_stack':
      return Thumbs.bubbleStack();
    case 'matrix_stack_tool':
      return Thumbs.matrixStack();
    case 'matrix_pct_tool':
      return Thumbs.matrixStack();
    case 'g3d_stack_tool':
      return Thumbs.g3dStack();
    case 'facet_line_tool':
      return Thumbs.facetLine();
    case 'river_fold_tool':
      return Thumbs.riverFold();
    case 'stack_bar_tool':
      return Thumbs.stackBarTool(false);
    case 'stack_bar_break_tool':
      return Thumbs.stackBarTool(true);
    case 'bar_pie_tool':
      return Thumbs.barPie();
    case 'force_circle_tool':
      return Thumbs.forceCircle();
    case 'hbar_pct':
      return Thumbs.hbarPct();
    case 'matrix_pie':
      return Thumbs.matrix_pie(s);
    case 'funnel':
      return Thumbs.funnel(s);
    case 'pyramid':
      return Thumbs.pyramid(s);
    case 'diverging':
      return Thumbs.diverging(s);
    case 'dot':
      return Thumbs.dot(s);
    case 'river':
      return Thumbs.river(s);
    case 'slope':
      return Thumbs.slope(s);
    case 'dumbbell':
      return Thumbs.dumbbell(s);
    case 'ridge':
      return Thumbs.ridge(s);
    case 'beeswarm':
      return Thumbs.beeswarm(s);
    case 'swarm_fan':
      return Thumbs.swarmFan(s);
    case 'hexbin':
      return Thumbs.hexbin(s);
    case 'pack':
      return Thumbs.pack(s);
    case 'matrix':
      return Thumbs.matrix(s);
    case 'bar3d':
      return Thumbs.grouped(s);
    case 'venn':
      return Thumbs.venn(s);
    case 'upset':
      return Thumbs.upset(s);
    case 'calendar':
      return Thumbs.calendar(s);
    case 'dotplot':
      return Thumbs.dotplot(s);
    case 'parallel':
      return Thumbs.parallel(s);
    case 'wordcloud':
      return Thumbs.wordcloud(s);
    case 'idiogram':
      return idiogramThumb(s);
    case 'chinamap':
      return Thumbs.chinamap(s);
    case 'worldmap':
      return Thumbs.worldmap(s);
    case 'chord':
      return Thumbs.chord(s);
    case 'ternary':
      return Thumbs.ternary(s);
    case 'animate':
      return Thumbs.animate(s);
    default:
      return Thumbs.bar(s);
  }
}

/* ============================ 图库 ============================ */
async function loadFigCatalog() {
  if (FigState.catalog) return FigState.catalog;
  FigState.catalog = await api('/api/charts/catalog');
  return FigState.catalog;
}

/* 引擎状态单独一个接口，且不阻塞图库渲染：探测 R 要起子进程（1–4 秒），
 * 等它回来再画目录的话，每次进图库都要空白几秒。 */
async function loadEngine(force) {
  if (FigState.engine && !force) return FigState.engine;
  try {
    FigState.engine = await api(force ? '/api/engines/refresh' : '/api/engines', force ? { method: 'POST' } : undefined);
  } catch (e) {
    FigState.engine = { r: { available: null, detail: e.message } };
  }
  if (FigState.repaint) FigState.repaint();
  return FigState.engine;
}

/* R 卡 + 引擎不可用 = 这张卡现在点了也跑不了 */
function engineBlocked(c) {
  const e = FigState.engine;
  return !!((c.needs_r || c.badge === 'R') && e && e.r && e.r.available === false);
}

function figSelectedCat() { return FigState.cat; }

/* 图库左栏的分段：按科研流程排，而不是按后端分类的注册顺序。
 * 后端新增的分类不在这里时，图库会把它收进「其他」，不会丢。 */
const FIG_STAGES = [
  { t: '整理数据', ids: ['prep'] },
  { t: '描述与比较', ids: ['basic', 'advanced'] },
  { t: '关系与建模', ids: ['relation', 'model', 'ml', 'surv'] },
  { t: '组学与成稿', ids: ['omics', 'flow'] },
];

const FX_SEARCH_ICO = '<svg class="fx-search-ico" width="15" height="15" viewBox="0 0 24 24" fill="none"'
  + ' stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
  + '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>';

const FIG_VIEWS = [
  { id: 'gallery', cn: '图库' },
  { id: 'abilities', cn: '能力清单' },
  { id: 'commands', cn: '全部命令' },
  { id: 'omics', cn: '组学分析' },
];

function figHeadHtml(active, mid, right) {
  const tabs = FIG_VIEWS.map((v) => '<a class="segbtn' + (v.id === active ? ' on' : '')
    + '" href="#/figures/' + v.id + '" data-view="' + v.id + '"'
    + (v.id === active ? ' aria-current="page"' : '') + '>' + v.cn + '</a>').join('');
  return '<div class="figbar fx-head"><nav class="seg" id="fig-seg" aria-label="数据作图">'
    + tabs + '</nav><div class="fx-mid">' + mid + '</div><div class="fx-right">'
    + (right || '') + '</div></div>';
}

function figSearch(id, label, value = '') {
  return '<label class="fx-search">' + FX_SEARCH_ICO + '<input class="search" type="search" id="'
    + id + '" autocomplete="off" aria-label="' + label + '" placeholder="' + label
    + '" value="' + esc(value) + '"></label>';
}

function figLink(chart, demo = false) {
  if (chart.id === 'ml_workflow' && !demo) return '#/ml';
  return '#/figure/' + encodeURIComponent(chart.id) + (demo ? '?demo=1' : '');
}

/* 打开一张卡就记一笔，图库顶部「最近打开」据此排 */
function figTouchRecent(id) {
  if (!id) return;
  FigState.recent = [id].concat(FigState.recent.filter((x) => x !== id)).slice(0, 12);
  FigStore.save('kunai.fig.recent', FigState.recent);
}

Pages.figures = function (view, sub) {
  setTitle('数据作图', '<a href="#/">概览</a> / 数据作图', 'figures');
  view.innerHTML = '<div class="empty">载入图库…</div>';
  // 侧栏是常驻元素，用 onclick 覆盖而不是 addEventListener，否则每次进页面
  // 都会叠一层监听器，点一次卡片跳转两次。
  view.onclick = null;
  view.onkeydown = null;
  const route = location.hash;
  FigState.repaint = null;
  FigState.view = FIG_VIEWS.some((v) => v.id === sub) ? sub : 'gallery';
  loadEngine();
  /* ?cat=model：直接落到某个分类。图库有 200 多张卡，微信里发"去统计与模型里找"
   * 不如直接给链接；顺手也让分类页能被截图核对。 */
  const _fq = new URLSearchParams((location.hash.split('?')[1] || ''));
  if (_fq.get('cat')) FigState.cat = _fq.get('cat');
  loadFigCatalog().then(() => {
    if (location.hash !== route) return;
    if (sub === 'mine') { renderFigMine(view); return; }
    if (FigState.view === 'abilities') return renderFigAbilities(view);
    if (FigState.view === 'commands') { renderFigCommands(view); return; }
    if (FigState.view === 'omics') return renderFigOmics(view);
    renderFigGallery(view);
  }).catch((e) => {
    if (location.hash !== route) return;
    view.innerHTML = '<div class="card"><b>图库载入失败</b><div class="sub">' + esc(e.message)
      + '</div><div class="hint">后端可能还在导出能力目录，几秒后刷新重试。</div></div>';
  });
};

function renderFigGallery(view) {
  const cat = FigState.catalog;
  const cats = cat.cats || [];
  const charts = cat.charts || [];

  /* 页头一条：视图切换 + 搜索 + 收藏 / 我的图表。
   * 原来视图切换、搜索、收藏分散在两行，流程条下面再叠一行，首屏看不到卡片。 */
  view.innerHTML = '<div class="figx">'
    + figHeadHtml('gallery',
      figSearch('fig-search', '搜索图表、英文名或用途', FigState.kw),
      '<button class="btn sm" id="fig-onlyfav" aria-pressed="' + (FigState.onlyFav ? 'true' : 'false') + '">'
      + (FigState.onlyFav ? '★ 仅收藏 ' : '☆ 收藏 ') + FigState.fav.length + '</button>'
      + '<a class="btn sm" href="#/figures/mine">我的图表 <b>' + FigState.mine.length + '</b></a>')
    // 组学入口已独立成「组学分析」视图：图库里再放一条同样用途的入口条，
    // 会让人以为两边内容不一样
    + '<div class="figwrap">'
    + '  <aside class="figcats" id="fig-cats" aria-label="图表分类"></aside>'
    + '  <div class="figmain" id="fig-main"></div>'
    + '</div></div>';

  /* 分类按科研流程分段：先整理数据，再描述比较、看关系、建模，最后组学与成稿。
   * 后端新增的分类不在映射里时落到「其他」，不会凭空消失。 */
  const catById = {};
  cats.forEach((c) => { catById[c.id] = c; });
  const used = new Set();
  const groups = FIG_STAGES.map((g) => ({
    t: g.t, items: g.ids.map((id) => catById[id]).filter(Boolean),
  }));
  groups.forEach((g) => g.items.forEach((c) => used.add(c.id)));
  const rest = cats.filter((c) => !used.has(c.id));
  if (rest.length) groups.push({ t: '其他', items: rest });
  const catBtn = (c) => '<button class="figcat' + (FigState.cat === c.id ? ' on' : '') + '" data-cat="'
    + esc(c.id) + '"' + (FigState.cat === c.id ? ' aria-current="true"' : '') + '>'
    + '<b>' + esc(c.cn) + '</b><i>' + (c.count || 0) + '</i></button>';
  $('#fig-cats').innerHTML = catBtn({ id: 'all', cn: '全部图表', count: charts.length })
    + groups.filter((g) => g.items.length).map((g) => '<div class="fx-grp"><div class="fx-grp-t">'
      + esc(g.t) + '</div>' + g.items.map(catBtn).join('') + '</div>').join('')
    + '<div class="fx-outputs"><a href="#/figlab">插图排版 ↗</a><a href="#/figure/save">格式导出 ↗</a></div>';

  let paintGen = 0;
  const paint = () => {
    if (!view.querySelector('#fig-main') || FigState.repaint && FigState.repaint !== paint) return;
    const gen = ++paintGen;
    const kw = FigState.kw.trim().toLowerCase();
    const favSet = new Set(FigState.fav);
    let list = charts.filter((c) => {
      if (FigState.cat !== 'all' && c.cat !== FigState.cat) return false;
      if (FigState.onlyFav && !favSet.has(c.id)) return false;
      if (!kw) return true;
      return (c.name + ' ' + c.en + ' ' + c.desc + ' ' + (c.badge || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#fig-main').innerHTML = '<div class="empty">没有匹配的图。换个关键词，或点「全部图表」。</div>';
      return;
    }
    const byCat = {};
    list.forEach((c) => { (byCat[c.cat] = byCat[c.cat] || []).push(c); });
    const order = (FigState.cat === 'all' ? groups.reduce((a, g) => a.concat(g.items.map((c) => c.id)), [])
      : [FigState.cat]);
    /* 卡片的 cat 不在后端分类表里时（如 g3d_stack_tool 的 3d），旧版直接漏掉这张卡；
     * 这里按出现顺序补到末尾，保证「全部图表」的张数与目录一致。 */
    if (FigState.cat === 'all') Object.keys(byCat).forEach((k) => { if (!order.includes(k)) order.push(k); });
    const secs = order.filter((k) => byCat[k]).map((k) => ({
      meta: cats.find((c) => c.id === k) || { cn: '其他', desc: '未归入分类的图' },
      items: byCat[k],
    }));
    /* 「全部图表」且没在搜索时，先给两排捷径：最近打开 + 投稿常用。
     * 358 张卡里找上周用过的那张，比重新翻分类快得多。 */
    if (FigState.cat === 'all' && !kw && !FigState.onlyFav) {
      const byId = {};
      charts.forEach((c) => { byId[c.id] = c; });
      const recent = FigState.recent.map((id) => byId[id]).filter(Boolean).slice(0, 6);
      const common = ['box', 'scatter', 'heatmap', 'forest', 'bar', 'roc', 'km', 'volcano']
        .map((id) => byId[id]).filter(Boolean);
      secs.unshift({ pin: true, meta: { cn: '常用图表', desc: '选择模板或直接试跑本地示例' }, items: common });
      if (recent.length) secs.unshift({ pin: true, meta: { cn: '最近打开', desc: '本机记录' }, items: recent });
    }

    /* 先把九个分区壳子铺出来，卡片再分帧填 —— 三百多张卡的缩略图都是内联 SVG，
       一次性 innerHTML 会让这一屏白等一秒多，搜索框还会跟着卡顿。 */
    const main = $('#fig-main');
    main.innerHTML = secs.map((s, i) => '<section class="figsec' + (s.pin ? ' pin' : '') + '">'
      + '<div class="figsec-h"><b>' + esc(s.meta.cn) + '</b><span class="sub">' + esc(s.meta.desc || '')
      + '</span><i>' + s.items.length + '</i></div>'
      + '<div class="figgrid" data-sec="' + i + '"></div></section>').join('');

    let si = 0, ci = 0;
    const CHUNK = 12;          /* 每帧最多 12 张：先看见第一屏，剩下的在空闲时间铺 */
    /* 引擎探测回来、搜索、切分类都会重画：旧一轮的分帧循环必须停下，
     * 否则它会按同样的 data-sec 往新网格里再填一遍，卡片成双出现。 */
    const step = () => {
      if (gen !== paintGen || !main.isConnected) return;
      const t0 = performance.now();
      while (si < secs.length && performance.now() - t0 < 10) {
        const grid = main.querySelector('[data-sec="' + si + '"]');
        if (!grid) { si++; ci = 0; continue; }
        const items = secs[si].items;
        let html = '';
        const end = Math.min(items.length, ci + CHUNK);
        for (; ci < end; ci++) html += figCard(items[ci]);
        if (html) grid.insertAdjacentHTML('beforeend', html);
        if (ci >= items.length) { si++; ci = 0; }
      }
      if (si < secs.length && main.querySelector('[data-sec="' + si + '"]')) setTimeout(step, 0);
    };
    /* 用 setTimeout 而不是 rAF：切到后台标签页时 rAF 会被冻结，回来还是一片空白 */
    setTimeout(step, 0);
  };

  const figCard = (c) => {
    const fav = FigState.fav.includes(c.id);
    const noR = engineBlocked(c);
    return '<div class="figcard' + (c.ready ? '' : ' off') + (noR ? ' noengine' : '')
      + '" data-open="' + esc(c.id) + '"'
      + (noR ? ' title="这台机器没检测到 R，这张卡需要 R 才能算"' : '') + '>'
      + '<div class="figthumb">' + figThumbCached(c.thumb || 'bar', c.id.length * 13 + 5)
      + '<button class="star' + (fav ? ' on' : '') + '" data-fav="' + esc(c.id)
      + '" aria-label="收藏' + esc(c.name) + '" aria-pressed="' + fav + '">' + (fav ? '★' : '☆') + '</button>'
      + (noR ? '<span class="figbadge off">缺 R</span>' : '')
      + (!c.ready ? '<span class="figbadge off">需配套数据</span>' : '')
      + '</div>'
      + '<div class="figmeta"><b>' + esc(c.name) + '</b><span class="en">' + esc(c.en) + '</span></div>'
      + '<div class="figdesc">' + esc(c.desc) + '</div>'
      + '<div class="figfoot"><a href="' + figLink(c) + '">' + (c.tool ? '打开工具' : '打开模板') + '</a>'
      + (noR || !c.ready ? '<span class="sub">' + (noR ? '需安装 R' : '需数据') + '</span>'
        : '<a class="fx-try" href="' + figLink(c, true) + '">试跑示例</a>') + '</div></div>';
  };

  paint();
  // 引擎状态比目录慢（要起子进程探测 R）；回来之后重画一次，卡片标记才准
  FigState.repaint = paint;

  let kwTimer = 0;
  $('#fig-search').addEventListener('input', (e) => {
    FigState.kw = e.target.value;
    clearTimeout(kwTimer);
    kwTimer = setTimeout(paint, 120);      /* 敲字时不要每键都重排三百张卡 */
  });
  $('#fig-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    FigState.cat = b.dataset.cat;
    $$('.figcat', view).forEach((x) => {
      x.classList.toggle('on', x === b);
      if (x === b) x.setAttribute('aria-current', 'true');
      else x.removeAttribute('aria-current');
    });
    $('#fig-main').scrollIntoView({ block: 'start' });
    paint();
  });
  const favBtn = $('#fig-onlyfav');
  favBtn.addEventListener('click', () => {
    FigState.onlyFav = !FigState.onlyFav;
    favBtn.setAttribute('aria-pressed', FigState.onlyFav ? 'true' : 'false');
    favBtn.textContent = (FigState.onlyFav ? '★ 仅收藏' : '☆ 收藏') + ' ' + FigState.fav.length;
    paint();
  });
  view.onclick = (e) => {
    if (e.target.closest('a')) return;
    const star = e.target.closest('[data-fav]');
    if (star) {
      e.stopPropagation();
      const id = star.dataset.fav;
      const i = FigState.fav.indexOf(id);
      if (i >= 0) FigState.fav.splice(i, 1); else FigState.fav.push(id);
      FigStore.save('kunai.fig.fav', FigState.fav);
      view.querySelectorAll('[data-fav]').forEach((button) => {
        if (button.dataset.fav !== id) return;
        button.classList.toggle('on', i < 0);
        button.setAttribute('aria-pressed', String(i < 0));
        button.textContent = i < 0 ? '★' : '☆';
      });
      favBtn.textContent = (FigState.onlyFav ? '★ 仅收藏' : '☆ 收藏') + ' ' + FigState.fav.length;
      if (FigState.onlyFav) paint();
      return;
    }
    const card = e.target.closest('[data-open]');
    if (!card) return;
    location.hash = figLink({ id: card.dataset.open });
  };
}

function figAnalysisItem(active, item) {
  const href = '#/figures/' + active + '?analysis=' + encodeURIComponent(item.id);
  return { ...item, analysis: true, code: item.en, href, action: '打开分析', demo: href + '&demo=1' };
}

function openOmicsAnalysis(item) {
  const link = figAnalysisItem('omics', item);
  location.replace(parseHash().query.get('demo') === '1' ? link.demo : link.href);
}

/* 能力、命令和组学共用目录，按研究任务筛选后可直接进入对应示例。 */
async function figDirectory(view, active, groups, searchId, placeholder) {
  const items = groups.flatMap((g) => g.items);
  const query = parseHash().query;
  const analysis = items.find((item) => item.analysis && item.id === query.get('analysis'));
  const result = items.find((item) => (item.analysis || item.result) && item.id === query.get('result'));
  if (analysis || result) {
    const route = location.hash;
    await EnsureRoute('figresults');
    if (result?.id === 'mb-pcoa3d') await EnsureTool('scat3d');
    if (route !== location.hash) return;
    if (analysis) return renderFigAnalysis(view, active, analysis, query.get('demo') === '1');
    return renderFigResult(view, active, result);
  }
  const available = items.filter((item) => item.demo).length;
  const pending = items.filter((item) => item.result).length;
  const filters = [{ id: '', cn: '全部', items }, ...groups];
  let selected = '';
  view.innerHTML = '<div class="figx">' + figHeadHtml(active, figSearch(searchId, placeholder),
    '<span class="fx-count">本地示例 <b>' + available + '</b></span>'
    + (pending ? '<button class="btn sm" aria-pressed="false" id="fx-pending">仅结果作图 ' + pending + '</button>' : ''))
    + '<div class="figwrap"><aside class="figcats" aria-label="分类">'
    + filters.map((g) => '<button class="figcat" data-group="' + esc(g.id) + '"><b>'
      + esc(g.cn) + '</b><i>' + g.items.length + '</i></button>').join('')
    + '</aside><div class="figmain" id="fx-list"></div></div></div>';
  const list = $('#fx-list');
  const search = $('#' + searchId);
  const pendingButton = $('#fx-pending');
  const row = (item) => '<article class="fx-row"><div><b>' + esc(item.name) + '</b>'
    + (item.code ? '<code>' + esc(item.code) + '</code>' : '')
    + '<p>' + esc(item.desc) + '</p>'
    + (item.note ? '<details><summary>查看说明</summary>' + esc(item.note) + '</details>' : '') + '</div>'
    + '<div class="fx-actions">' + (item.href ? '<a href="' + esc(item.href) + '">' + item.action + '</a>' : '')
    + (item.demo ? '<a class="fx-try" href="' + esc(item.demo) + '">' + (item.result ? '结果表示例' : '试跑示例') + '</a>'
      : '<span class="sub">待接入</span>') + '</div></article>';
  function paint() {
    const kw = search.value.trim().toLowerCase();
    const onlyPending = pendingButton?.getAttribute('aria-pressed') === 'true';
    view.querySelectorAll('[data-group]').forEach((b) => {
      b.classList.toggle('on', b.dataset.group === selected);
      b.setAttribute('aria-pressed', String(b.dataset.group === selected));
    });
    list.innerHTML = groups.filter((g) => !selected || g.id === selected).map((g) => {
      const matches = g.items.filter((item) => (!onlyPending || item.result)
        && [g.cn, item.name, item.code, item.desc, item.note].join(' ').toLowerCase().includes(kw));
      if (!matches.length) return '';
      const ordered = matches.sort((a, b) => Number(!!a.result) - Number(!!b.result));
      return '<section class="figsec"><div class="figsec-h">'
        + (g.icon ? ic(g.icon, 18) : '') + '<b>' + esc(g.cn) + '</b><i>' + matches.length + '</i>'
        + (g.href ? '<a href="' + g.href + '">进入模块 →</a>' : '') + '</div>'
        + '<div class="fx-rows">' + ordered.map(row).join('') + '</div></section>';
    }).join('') || '<div class="empty">没有匹配项，请调整分类或搜索词。</div>';
  }
  view.querySelector('.figcats').onclick = (e) => {
    const button = e.target.closest('[data-group]');
    if (!button) return;
    selected = button.dataset.group;
    paint();
    list.scrollIntoView({ block: 'start' });
  };
  if (pendingButton) pendingButton.onclick = () => {
    pendingButton.setAttribute('aria-pressed', String(pendingButton.getAttribute('aria-pressed') !== 'true'));
    paint();
  };
  search.oninput = paint;
  paint();
}

function figCommandItem(cap, model) {
  const href = '#/run/' + encodeURIComponent(cap.entry)
    + (model ? '?p=' + encodeURIComponent(JSON.stringify({ model })) : '');
  return { href, action: '设置参数', demo: cap.example ? href + (model ? '&' : '?') + 'demo=1' : '' };
}

function renderFigCommands(view) {
  const caps = (App.catalog?.caps || []).filter((c) => c.line === 'viz');
  const order = new Set(['基础图形', '关系与矩阵', '生存曲线', '图库合集', '组图与导出', ...caps.map((c) => c.group)]);
  const groups = [...order].map((id) => ({
    id, cn: id, items: caps.filter((c) => c.group === id).map((c) => ({
      ...figCommandItem(c), name: c.title || c.desc.split(/[：:。]/)[0], code: c.name,
      desc: (c.example?.data || '示例图片').split('/').pop() + ' · ' + c.params.length + ' 个参数',
      note: [c.desc, ...(c.needs || [])].join(' · '),
    })),
  })).filter((g) => g.items.length);
  return figDirectory(view, 'commands', groups, 'cap-search', '搜索命令名或说明');
}

const OMICS_MODULES = [
  { cn: '微生物生信', href: '#/microbiome', icon: 'omics',
    desc: 'OTU 表 → α/β 多样性、物种组成、差异、共现网络、进化树',
    items: () => MB_ITEMS },
  { cn: '肿瘤生信', href: '#/tumor', icon: 'pathology',
    desc: '突变数据 → 瀑布图、泳道图、TMB、共突变、克隆演化',
    items: () => TB_ITEMS },
  { cn: '单细胞分析', href: '#/sc', icon: 'cell',
    desc: '表达矩阵 → 质控、降维聚类、标记基因、细胞比例、拟时序',
    items: () => SC_ITEMS },
  { cn: '转录组分析', href: '#/tr', icon: 'rna',
    desc: '表达矩阵 → 差异表达、富集、GSEA、WGCNA、免疫浸润',
    items: () => TR_ITEMS },
  { cn: '蛋白·代谢·基因组', href: '#/om', icon: 'spectra',
    desc: '蛋白/代谢组学、基因组变异与机器学习建模',
    items: () => OM_ITEMS },
  { cn: '表格处理', href: '#/table', icon: 'data',
    desc: '转置、长宽互转、多表合并与筛选、三线表出图',
    items: () => TBL_ITEMS },
];


function omList(getter) {
  // 目录脚本在主脚本之后加载；直接引用可能撞上暂时性死区，用 try 兜住
  try { return getter() || []; } catch (e) { return []; }
}

function renderFigOmics(view) {
  const groups = OMICS_MODULES.map((m) => ({
    ...m, id: m.href.slice(2), items: omList(m.items).map((item) => {
      if (item.analysis) return figAnalysisItem('omics', item);
      const href = m.href + '/' + encodeURIComponent(item.id);
      return { id: item.id, result: item.status === 'planned', name: item.name, code: item.en, desc: item.desc, href,
        action: item.status === 'ready' ? '打开分析' : '查看要求',
        demo: item.id === 'ml-flow' ? '#/figure/ml_workflow?demo=1'
          : item.status === 'ready' ? href + '?demo=1' : '#/figures/omics?result=' + encodeURIComponent(item.id) };
    }),
  }));
  return figDirectory(view, 'omics', groups, 'om-search', '搜索分析方法、数据类型或模块');
}

async function renderFigAbilities(view) {
  const route = location.hash;
  if (!FigState.abilities) FigState.abilities = await api('/api/charts/abilities');
  if (route !== location.hash) return;
  const d = FigState.abilities;
  const groups = d.groups.map((g) => ({
    ...g, items: d.abilities.filter((a) => a.group === g.id).map((a) => {
      if (a.route?.startsWith('figures/abilities?analysis=')) return figAnalysisItem('abilities', a);
      if (a.status === 'planned') return { ...a, result: true, demo: '#/figures/abilities?result=' + encodeURIComponent(a.id) };
      if (a.route) return { ...a, action: '打开分析', href: '#/' + a.route, demo: '#/' + a.route + '?demo=1' };
      const chart = FigState.catalog.charts.find((c) => c.id === a.chart);
      if (chart) return { ...a, action: '打开模板', href: figLink(chart), demo: figLink(chart, true) };
      const cap = App.catalog?.caps.find((c) => c.entry === a.entry);
      return cap ? { ...a, ...figCommandItem(cap, a.model) } : a;
    }),
  }));
  return figDirectory(view, 'abilities', groups, 'ab-search', '搜索能力、模型或统计方法');
}

/* ============================ 我的图表 ============================ */
function renderFigMine(view) {
  const rows = FigState.mine.slice().sort((a, b) => b.ts - a.ts);
  view.onclick = null;
  view.innerHTML = ''
    + '<div class="card tight"><div class="row spread">'
    + '  <div><b>我的图表</b><div class="sub">本机记录（localStorage），换电脑不同步；'
    + '产物文件仍在服务器 runs/ 目录，可直接下载。</div></div>'
    + '  <div class="row"><a class="btn sm" href="#/figures">← 回到图库</a>'
    + '  <button class="btn sm danger" id="mine-clear">清空记录</button></div>'
    + '</div></div>'
    + (rows.length ? '<div class="card" style="padding:0;overflow:auto"><table class="grid">'
      + '<thead><tr><th style="width:64px">缩略</th><th>图表</th><th>数据</th><th>时间</th>'
      + '<th style="width:150px">操作</th></tr></thead><tbody>'
      + rows.map((r) => {
        const url = '/api/caps/jobs/' + encodeURIComponent(r.jobId) + '/file?rel='
          + encodeURIComponent(r.figRel || '');
        return '<tr><td>' + (r.thumb ? '<div class="mini">' + figThumb(r.thumb, r.cid.length * 7)
          + '</div>' : '—') + '</td>'
          + '<td><b>' + esc(r.name) + '</b><div class="sub mono">' + esc(r.jobId) + '</div></td>'
          + '<td class="sub ellip">' + esc(r.dataName || '—') + '</td>'
          + '<td class="sub">' + new Date(r.ts).toLocaleString('zh-CN') + '</td>'
          + '<td><div class="row" style="gap:6px">'
          + '<a class="btn sm" href="' + url + '" target="_blank" rel="noopener">预览</a>'
          + '<a class="btn sm" href="' + url + '&download=1" download>下载</a>'
          + '<button class="btn sm ghost" data-del="' + esc(r.jobId) + '">删除</button>'
          + '</div></td></tr>';
      }).join('')
      + '</tbody></table></div>'
      : '<div class="empty">还没有出过图。去图库挑一张，点「用本卡示例数据试跑」就能先生成一张。</div>');

  const clr = $('#mine-clear');
  if (clr) clr.addEventListener('click', () => {
    if (!confirm('清空本机的图表记录？服务器上的产物文件不会被删除。')) return;
    FigState.mine = [];
    FigStore.save('kunai.fig.mine', []);
    renderFigMine(view);
  });
  view.onclick = (e) => {
    const b = e.target.closest('[data-del]');
    if (!b) return;
    FigState.mine = FigState.mine.filter((r) => r.jobId !== b.dataset.del);
    FigStore.save('kunai.fig.mine', FigState.mine);
    renderFigMine(view);
  };
}

/* ============================ 工作台 ============================ */
Pages.figure = function (view, cid) {
  const chart = (FigState.catalog && FigState.catalog.charts || []).find((c) => c.id === cid);
  if (!chart && FigState.catalog) {
    view.innerHTML = '<div class="empty">没有这张图：' + esc(cid) + '</div>';
    return;
  }
  if (!chart) {
    const route = location.hash;
    loadFigCatalog().then(() => {
      if (route === location.hash) Pages.figure(view, cid);
    }).catch(() => {
      if (route !== location.hash) return;
      view.innerHTML = '<div class="empty">没有这张图：' + esc(cid) + '</div>';
    });
    return;
  }
  setTitle(chart.name, '<a href="#/">概览</a> / <a href="#/figures">数据作图</a> / ' + esc(chart.name), 'figures');
  view.onclick = null;
  FigState.repaint = null;
  figTouchRecent(chart.id);
  /* 前端工具页：同一套「左图右面板」交互，数据与算法都在浏览器里，不走后端命令 */
  if (window.OpenToolPage && OpenToolPage(view, chart, function () { Pages.figure(view, cid); })) return;
  if (chart.tool && Pages['tool_' + chart.tool]) {
    Pages['tool_' + chart.tool](view, chart);
    return;
  }

  const st = {
    chart, ref: null, name: '', rows: 0, cols: [], jobId: null, fig: null,
    polling: null, dirty: true, dtypes: {},
    /* 本卡示例数据：只有这张表能把「角色 → 列名」直接回填 */
    demoRef: null, demoFills: null,
  };
  /* 上游工具页把结果直接交过来：站内跳转走 sessionStorage，跨窗口分享走 URL 参数。
   * 两种来源都没有时 handoff 为 null，下面流程与原来完全一致。 */
  let handoff = null;
  try {
    const raw = sessionStorage.getItem('kunai.handoff');
    if (raw) {
      const h = JSON.parse(raw);
      if (h && h.cid === chart.id && h.ref) { handoff = h; sessionStorage.removeItem('kunai.handoff'); }
    }
  } catch (e) { handoff = null; }
  const _qs = new URLSearchParams((location.hash.split('?')[1] || ''));
  if (!handoff && _qs.get('ref')) {
    handoff = {
      cid: chart.id, ref: _qs.get('ref'), name: _qs.get('name') || '',
      cols: (_qs.get('cols') || '').split('|').filter(Boolean),
      rows: Number(_qs.get('rows') || 0),
    };
  }
  if (handoff && handoff.ref) {
    st.ref = handoff.ref;
    /* 上游已经知道「哪一列当结局、哪一列当时间」时（论文配图就是这么来的），
     * 把它当成一次示例回填：setColumns → applyDemo 会走 demoFills 那条路。
     * 少了这一步，用户跳过来还要把 5 个字段再点一遍，预填就白做了。 */
    if (handoff.fills && Object.keys(handoff.fills).length) {
      st.demoRef = handoff.ref;
      st.demoFills = handoff.fills;
    }
    /* 等这一帧的界面渲染完再填列名，否则拿不到列选择器节点 */
    setTimeout(() => {
      try { setColumns(handoff.cols || [], handoff.rows || 0, handoff.name || '上游结果'); } catch (e) { /* 忽略 */ }
      toast('已接收上游数据：' + (handoff.name || '') + '，确认列映射后直接运行');
    }, 0);
  }

  // 「可选」写在标签里就按非必填处理：模板字段比签名更清楚哪些能空着
  const isOptional = (f) => f.required === false || /可选/.test(f.label || '');

  if (!chart.ready) {
    view.innerHTML = ''
      + '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(chart.name) + '</h2>'
      + '<a class="btn sm" href="#/figures">← 图库</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这张图需要额外的数据结构，当前平台尚未接入</b>'
      + '<div class="sub" style="margin-top:6px">' + esc(chart.note || '') + '</div></div>'
      + '<div class="kv" style="margin-top:12px"><div class="k">需要什么</div><div>' + esc(chart.need) + '</div>'
      + '<div class="k">现在能替代</div><div>' + esc(chart.alt || '—') + '</div></div>'
      + '<div class="hint">我们宁可标注「暂未接入」，也不放一个点进去必然报错的入口。</div></div>';
    return;
  }

  view.innerHTML = ''
    + '<div class="tk-page">'
    + '  <div class="tk-head">'
    + '    <div class="tk-title"><b>' + esc(chart.name) + '</b>'
    + '      <span class="tk-sub">' + esc(chart.desc) + '</span></div>'
    + '    <div class="tk-chips" id="fig-chips"></div>'
    + '    <div class="tk-actions" id="fig-actions">'
    + '      <button class="btn sm" data-exp="svg">SVG</button>'
    + '      <button class="btn sm" data-exp="png">PNG</button>'
    + '      <button class="btn sm" data-exp="pdf">PDF</button>'
    + '      <button class="btn sm" data-exp="tiff">TIFF</button>'
    + '      <a class="btn sm ghost" href="#/figures">← 图库</a>'
    + '    </div>'
    + '  </div>'
    + '  <div class="tk-body">'
    + '    <section class="tk-stage">'
    + '      <div class="enginebar" id="fig-engine"></div>'
    + '      <div class="tk-status" id="fig-status"></div>'
    + '      <div id="fig-out"></div>'
    + '    </section>'
    + '    <aside class="tk-panel figpanel">'
    + '      <nav class="tk-tabs" id="fig-tabs">'
    /* 页签按出图顺序编号：数据 → 字段 → 外观；「说明」不是步骤，不编号 */
    + (chart.no_data ? '' : '        <button class="tk-tab fx-step on" data-pane="fp-data"><i>1</i>数据</button>')
    + '        <button class="tk-tab fx-step' + (chart.no_data ? ' on' : '') + '" data-pane="fp-fields"><i>'
    + (chart.no_data ? '1' : '2') + '</i>字段</button>'
    + '        <button class="tk-tab fx-step" data-pane="fp-style"><i>' + (chart.no_data ? '2' : '3') + '</i>外观</button>'
    + '        <button class="tk-tab" data-pane="fp-note">说明</button>'
    + '      </nav>'
    + '      <div class="tk-panes">'
    + (chart.no_data ? ''
      : '        <div class="tk-pane on" id="fp-data"><div class="card tight"><div class="row spread">'
        + '        <b>数据</b><a class="btn sm ghost" href="#/figures">换一张图</a></div>'
        + '        <div class="fx-need"><span>这张图需要</span>' + esc(chart.need || 'CSV / Excel 表') + '</div>'
        + '        <label class="fx-drop">'
        + '          <b>上传数据</b><span>CSV / XLSX / XLS，点此选择文件</span>'
        + '          <input type="file" id="fig-file" accept=".csv,.xlsx,.xls" hidden></label>'
        // 示例数据下拉单独占一行：和上传按钮并排时，选项文字撑开会顶出卡片边界
        + '        <div class="wfield" style="margin:8px 0 0">'
        + '          <select id="fig-demo"><option value="">用示例数据试跑…</option></select>'
        + '        </div>'
        + '        <div class="hint" style="margin:8px 0 2px">最近上传的数据</div>'
        + '        <div class="wfield" style="margin:0">'
        + '          <select id="fig-recent"><option value="">（从本机上传）</option></select>'
        + '        </div>'
        + '        <div class="hint" id="fig-datainfo">尚未选择数据</div>'
        + '        <div id="fig-cols" class="colchips"></div>'
        + '      </div></div>')
    + '        <div class="tk-pane' + (chart.no_data ? ' on' : '') + '" id="fp-fields"><div class="card tight" id="fig-fields-card">'
    + '        <b>字段</b>'
    + '        <div class="hint" style="margin:6px 0 10px">只问必要信息，其余参数已按期刊惯例预置</div>'
    + '        <div id="fig-fields"></div>'
    + '      </div></div>'
    + '        <div class="tk-pane" id="fp-style"><div class="card tight">'
    + '          <b>外观</b>'
    + '          <div class="hint" style="margin:6px 0 10px">只影响这张图的外观，不改数据与统计口径。改完重新生成。</div>'
    + '          <div class="wfield"><label>字号倍率 <span id="ffs-font-v" class="mono" style="float:right">1.0×</span></label>'
    + '            <input type="range" id="ffs-font" min="0.8" max="1.6" step="0.1" value="1" style="width:100%">'
    + '          </div>'
    + '          <div class="wfield" style="margin-bottom:0"><label>配色主题</label>'
    + '            <select id="ffs-theme">'
    + '              <option value="">默认（蓝紫）</option>'
    + '              <option value="nature">Nature（红蓝青）</option>'
    + '              <option value="lancet">Lancet（深蓝红绿）</option>'
    + '              <option value="jama">JAMA（灰橙蓝）</option>'
    + '              <option value="nejm">NEJM（砖红深蓝）</option>'
    + '              <option value="okabe-ito">色盲友好（Okabe-Ito）</option>'
    + '              <option value="grayscale">灰度</option>'
    + '            </select>'
    + '          </div>'
    + '          <div class="hint" style="margin-top:10px">配色只换主色循环，红绿仍保留语义（上调/下调）。</div>'
    + '        </div></div>'
    + '        <div class="tk-pane" id="fp-note"><div class="card tight"><b>这张图怎么用</b>'
    + '        <div class="sub" style="margin-top:6px">' + esc(chart.desc) + '</div>'
    + (chart.badge ? '<div style="margin-top:8px"><span class="chip">' + esc(chart.badge) + '</span></div>' : '')
    + '        <div class="hint" style="margin-top:8px">产物落 <span class="mono">_data/_outputs/runs/</span>，'
    + '图注与参数一并记录，便于方法学部分复现。</div>'
    + '      </div>'
    // 同一件事有 Python/R 两个版本时，直接给一句差异 + 跳转，免得用户在两张卡之间瞎猜
    + (chart.sibling
      ? '      <div class="card tight" style="margin-top:13px">'
        + '<b>另一种引擎</b>'
        + '<div class="sub" style="margin-top:6px">' + esc(chart.sibling_note || '') + '</div>'
        + '<div class="row" style="margin-top:10px">'
        + '<a class="btn sm" href="#/figure/' + esc(chart.sibling) + '">打开另一版 →</a>'
        + '</div></div>'
      : '')
    + '      </div>'
    + '      </div>'
    /* 按钮条对所有卡都要有：无数据的卡（拼图、导出）也要能把参数提交上去，
     * 少了这一条它们就是点进去无法执行的死入口。 */
    + '      <div class="fig-foot">'
    + '<button class="btn primary" id="fig-run">生成图表</button>'
    + '<button class="btn sm ghost" id="fig-reset">重置</button></div>'
    + '    </aside>'
    + '  </div>'
    + '</div>';

  /* 顶部四格式导出：与工具页同一套 VExport（吃 SVG 字符串）。
   * 后端现在会同时落一份 .svg，这里按 png 的相对路径推出 svg 的相对路径。 */
  const FIG = { svg: '', name: '', pngUrl: '' };
  const expBtn = (k) => {
    const b = view.querySelector('#fig-actions [data-exp="' + k + '"]');
    return b;
  };
  const bindExport = () => {
    const bar = view.querySelector('#fig-actions');
    if (!bar) return;
    bar.addEventListener('click', async (e) => {
      const b = e.target.closest('[data-exp]');
      if (!b) return;
      const k = b.dataset.exp;
      if (!FIG.svg) {
        if (FIG.pngUrl && k === 'png') { window.open(FIG.pngUrl, '_blank'); return; }
        if (typeof Tools !== 'undefined' && Tools.toast) Tools.toast('还没有图可导出', true);
        return;
      }
      const base = FIG.name || chart.id;
      b.disabled = true;
      try {
        if (k === 'svg') VExport.saveSvg(FIG.svg, base);
        if (k === 'png') await VExport.savePng(FIG.svg, base, 2);
        if (k === 'pdf') await VExport.savePdf(FIG.svg, base, 2);
        if (k === 'tiff') await VExport.saveTiff(FIG.svg, base, 2);
        if (typeof Tools !== 'undefined' && Tools.toast) Tools.toast('已导出 ' + k.toUpperCase());
      } catch (err) {
        if (typeof Tools !== 'undefined' && Tools.toast) Tools.toast('导出失败：' + err.message, true);
      } finally { b.disabled = false; }
    });
  };
  bindExport();

  /* R 卡在这台机器上跑不了时，别等用户点「生成图表」才报错。
   * 提示里直接给装 R / 装包的路径，文案取自后端探测结果。 */
  const paintEngineNote = () => {
    const host = view.querySelector('#fig-engine');
    if (!host || !(chart.needs_r || chart.badge === 'R')) return;
    const e = FigState.engine;
    if (!e || !e.r) { host.innerHTML = ''; return; }
    if (e.r.available !== false) { host.innerHTML = ''; return; }
    host.innerHTML = '<div class="enginewarn"><b>这台机器没检测到 R</b>'
      + '<div class="sub">这张卡要用 R 计算（' + esc(chart.entry || '') + '）。'
      + (e.r.detail ? '探测结果：' + esc(e.r.detail) : '')
      + '</div>'
      + '<div class="hint" style="margin-top:6px">装好 R 后不用重启服务，点「重新探测」即可。'
      + (st.fig ? '这张图是之前跑出来的结果，导出不受影响。' : '') + '</div>'
      + '<div class="row" style="margin-top:8px">'
      + '<button class="btn sm" id="fig-engine-recheck">重新探测</button></div></div>';
    const btn = host.querySelector('#fig-engine-recheck');
    if (btn) {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        await loadEngine(true);
        btn.disabled = false;
        paintEngineNote();
      });
    }
  };
  paintEngineNote();
  if (!FigState.engine) loadEngine().then(paintEngineNote);

  const tabBar = view.querySelector('#fig-tabs');
  if (tabBar && _qs.get('tab')) {
    // ?tab=note 之类：分享链接直接落在说明/图形设置页，省得对方再找
    const want = tabBar.querySelector('[data-pane="fp-' + _qs.get('tab') + '"]');
    if (want) setTimeout(() => want.click(), 0);
  }
  if (tabBar) {
    tabBar.addEventListener('click', (e) => {
      const b = e.target.closest('.tk-tab');
      if (!b) return;
      Array.from(tabBar.children).forEach((x) => x.classList.toggle('on', x === b));
      view.querySelectorAll('.tk-panel .tk-pane').forEach((pn) => {
        pn.classList.toggle('on', pn.id === b.dataset.pane);
      });
    });
  }

  const out = $('#fig-out');
  const paintOut = (html) => { out.innerHTML = html; };

  /* 空状态直接给「用示例数据试跑」：示例表与字段映射都对得上，点一下就出图，
   * 不用先去右侧下拉里找。本卡没有示例时按钮会提示改为上传。 */
  const emptyHtml = '<div class="card figempty fx-empty">'
    + '<div class="fx-empty-thumb">' + figThumbCached(chart.thumb || 'bar', chart.id.length * 13 + 5) + '</div>'
    + '<b>还没有图</b>'
    + '<div class="sub">' + (chart.no_data
      ? '这张图直接用文件操作，不需要数据表：在右侧填好参数，再点「生成图表」。'
      : '在右侧选数据、确认字段，再点「生成图表」。第一次可以先用示例数据看效果。') + '</div>'
    + ('<div class="row" style="justify-content:center;margin-top:12px">'
        + '<button class="btn primary" id="fig-trydemo">用示例数据试跑</button></div>')
    + '</div>';
  paintOut(emptyHtml);
  out.addEventListener('click', (e) => {
    if (!e.target.closest('#fig-trydemo')) return;
    if (chart.no_data) {
      applyFills(chart.demo);
      run();
      return;
    }
    const sel = $('#fig-demo');
    const opt = sel && sel.querySelector('optgroup option');
    if (!opt) { toast('这张图没有内置示例，请上传自己的数据', true); return; }
    sel.value = opt.value;
    sel.dispatchEvent(new Event('change', { bubbles: true }));
    run();
  });

  /* 出图前导出按钮置灰（仍可点，点了会提示「还没有图可导出」） */
  const setExportReady = (on) => {
    view.querySelectorAll('#fig-actions [data-exp]').forEach((b) => b.classList.toggle('fx-wait', !on));
  };
  setExportReady(false);

  /* ---- 字段渲染 ---- */
  function renderFields() {
    const host = $('#fig-fields');
    // 主数据字段（data/df）已经由上面的「① 数据」卡承载，这里不再重复一个上传框，
    // 否则同一份表要传两次，医生会以为没生效。
    const fields = (chart.fields || []).filter((f) =>
      !(f.type === 'data' && (f.name === 'data' || f.name === 'df')));
    if (!fields.length) {
      host.innerHTML = '<div class="hint">这张图不需要额外字段，参数已全部预置。</div>';
      return;
    }
    host.innerHTML = fields.map((f) => {
      const id = 'ff-' + f.name;
      const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
      const req = f.required === false ? '' : '<em>必填</em>';
      let ctl = '';
      if (f.type === 'columns') {
        const boxes = (st.cols || []).map((c) => '<label><input type="checkbox" value="' + esc(c) + '">'
          + esc(c) + '</label>').join('') || '<div class="sub">先选数据文件</div>';
        ctl = '<div class="columns-picker" id="' + id + '">' + boxes + '</div>';
      } else if (f.type === 'column') {
        const opts = ['<option value="">（选择列）</option>'].concat((st.cols || []).map((c) =>
          '<option value="' + esc(c) + '">' + esc(c) + '</option>')).join('');
        ctl = '<select id="' + id + '">' + opts + '</select>';
      } else if (f.type === 'select') {
        const opts = (f.choices || []).map((c) => '<option value="' + esc(c) + '"'
          + (String(c) === String(f.default) ? ' selected' : '') + '>' + esc(c) + '</option>').join('');
        ctl = '<select id="' + id + '">' + opts + '</select>';
      } else if (f.type === 'bool') {
        ctl = '<label class="switch"><input type="checkbox" id="' + id + '"'
          + (f.default ? ' checked' : '') + '> 是</label>';
      } else if (f.type === 'data') {
        ctl = '<div class="row" style="gap:6px"><input type="text" id="' + id
          + '" placeholder="上传后自动填入，也可手写路径"><label class="btn sm" style="margin:0">上传'
          + '<input type="file" hidden data-filefield="' + esc(f.name) + '"></label></div>';
      } else {
        const type = (f.type === 'int' || f.type === 'float') ? 'number' : 'text';
        ctl = '<input type="' + type + '" id="' + id + '" placeholder="' + esc(f.hint || '') + '"'
          + (f.default != null ? ' value="' + esc(f.default) + '"' : '') + '>';
      }
      return '<div class="wfield" data-field="' + esc(f.name) + '">'
        + '<label for="' + id + '">' + esc(f.label) + req + '</label>' + ctl + hint + '</div>';
    }).join('');

    // 字段内的文件上传（role=data 且不是主数据）
    $$('[data-filefield]', host).forEach((inp) => {
      inp.addEventListener('change', async () => {
        const file = inp.files && inp.files[0];
        if (!file) return;
        try {
          const info = await uploadFigData(file);
          const target = $('#ff-' + inp.dataset.filefield);
          target.value = info.file_id;
          toast('已上传：' + info.filename + '（' + info.rows + ' 行）');
          if (!st.cols.length) setColumns(info.columns, info.rows, info.filename);
        } catch (e) { toast('上传失败：' + e.message, true); }
      });
    });
  }

  function setColumns(cols, rows, name) {
    st.cols = cols || [];
    st.rows = rows || 0;
    st.name = name || '';
    const info = $('#fig-datainfo');
    if (info) {
      info.textContent = st.name
        ? st.name + ' · ' + st.rows + ' 行 × ' + st.cols.length + ' 列'
        : '尚未选择数据';
    }
    const chips = $('#fig-cols');
    if (chips) {
      chips.innerHTML = st.cols.slice(0, 14).map((c) => '<span class="colchip">' + esc(c) + '</span>').join('')
        + (st.cols.length > 14 ? '<span class="colchip">+' + (st.cols.length - 14) + '</span>' : '');
    }
    renderFields();
    applyDemo();
  }

  /* 把「角色 → 列名」回填到字段表单。示例表选错的时候硬套会填错列，
   * 所以只在数据确实是这张卡的示例表时才调用。 */
  function applyFills(fills) {
    Object.keys(fills).forEach((k) => {
      const el = $('#ff-' + k);
      if (!el) return;
      const val = fills[k];
      if (el.classList.contains('columns-picker')) {
        $$('input', el).forEach((x) => { x.checked = (val || []).includes(x.value); });
      } else if (el.type === 'checkbox') {
        el.checked = !!val;
      } else {
        el.value = val == null ? '' : val;
      }
    });
  }

  function applyDemo() {
    if (!st.name) return;
    // 当前数据就是后端指定的那张示例表（下拉第一项）时，按后端给的映射回填，
    // 不再靠文件名正则猜——地图/弦图/轨迹这些卡的示例表不叫 clinic。
    if (st.demoRef && st.ref === st.demoRef && st.demoFills) {
      applyFills(st.demoFills);
      return;
    }
    if (!chart.demo) return;
    // 用户自己传的表如果恰好就是示例表（列名一致），也照旧套一遍
    const hint = chart.demo_file || 'clinic';
    if (!new RegExp(hint, 'i').test(st.name)) return;
    applyFills(chart.demo);
  }

  function collect() {
    const params = Object.assign({}, chart.preset || {});
    let dataRef = st.ref;
    (chart.fields || []).forEach((f) => {
      const el = $('#ff-' + f.name);
      if (!el) return;
      let v;
      if (el.classList.contains('columns-picker')) {
        v = $$('input:checked', el).map((x) => x.value);
        if (!v.length) return;
      } else if (el.type === 'checkbox') {
        v = el.checked;
      } else {
        v = el.value;
        // 文件类字段没填时，用数据卡里已选的文件兜底：医生只会传一次表，
        // 不该为了「flows / edges / expr」再传一遍同一个文件。
        if (v === '' && f.type === 'data' && st.ref) v = st.ref;
        if (v === '') return;
        if (f.type === 'int') v = parseInt(v, 10);
        if (f.type === 'float') v = parseFloat(v);
      }
      // 主数据（热图/雨云/KM 的 data 参数）走 body.data，由后端注入 DataFrame；
      // 其余文件字段（sankey.flows、deg.expr、enrich.genes）走 params 的路径。
      if (f.type === 'data' && (f.name === 'data' || f.name === 'df')) {
        dataRef = v;
        return;
      }
      params[f.name] = v;
    });
    return { entry: chart.entry, params, data: dataRef };
  }

  function run() {
    const body = collect();
    const fEl = $('#ffs-font');
    const tEl = $('#ffs-theme');
    const fs = fEl ? parseFloat(fEl.value) : 1;
    const th = tEl ? tEl.value : '';
    if ((fs && Math.abs(fs - 1) > 1e-3) || th) {
      body.style = {};
      if (fs && Math.abs(fs - 1) > 1e-3) body.style.font_scale = fs;
      if (th) body.style.theme = th;
    }
    const hasFileField = (chart.fields || []).some((f) => f.type === 'data');
    if (!chart.no_data && !body.data && !hasFileField) {
      toast('先选择数据文件', true); return;
    }
    const missing = (chart.fields || []).filter((f) => {
      if (isOptional(f)) return false;
      const el = $('#ff-' + f.name);
      if (!el) return false;
      if (el.classList.contains('columns-picker')) return !$$('input:checked', el).length;
      if (el.type === 'checkbox') return false;
      if (el.value) return false;
      // 文件字段留空但数据卡已选文件时，由 collect 兜底，不算缺
      return !(f.type === 'data' && st.ref);
    }).map((f) => f.label);
    if (missing.length) { toast('还差：' + missing.join('、'), true); return; }

    paintOut('<div class="card"><div class="row spread"><b>正在出图…</b>'
      + '<span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">首次调用要加载绘图模块，通常 3–15 秒。</div>'
      + '<div class="progress"><i></i></div></div>');
    api('/api/caps/run', { method: 'POST', body: JSON.stringify(body) }).then((r) => {
      st.jobId = r.job.id;
      pollFigJob(r.job.id);
    }).catch((e) => {
      paintOut('<div class="card"><b>启动失败</b><div class="note err" style="margin-top:8px">'
        + esc(e.message) + '</div></div>');
    });
  }

  function pollFigJob(jobId) {
    clearTimeout(st.polling);
    let tries = 0;
    const tick = async () => {
      try {
        const d = await api('/api/caps/jobs/' + encodeURIComponent(jobId));
        if (!out.isConnected || st.jobId !== jobId) return;
        const j = d.job;
        if (j.status === 'running' || j.status === 'finishing') {
          if (++tries > 180) {          // 3 分钟还不结束，别让轮询永远挂着
            paintOut('<div class="card"><b>仍在运行</b><div class="sub" style="margin-top:6px">'
              + '任务没有在 3 分钟内结束，已停止等待。<a href="#/jobs">到运行记录看进度</a>。</div></div>');
            return;
          }
          st.polling = setTimeout(tick, 1000);
          return;
        }
        const m = j.result || {};
        if (j.status === 'succeeded' || (m.figures || []).length) {
          showFig(j, m);
        } else {
          const last = (j.lines || []).filter((l) => l.kind === 'err' || l.kind === 'error').map((l) => l.text);
          /* 后端的 error 有时是整段 JSON（含 traceback），直接贴出来满屏都是引号和转义符；
           * 能解析就只取里面那句 error，解析不了才原样显示。 */
          let errMsg = j.error || '运行失败';
          const tryParse = (s) => { try { return JSON.parse(s); } catch (e) { return null; } };
          /* 后端这段有时带外层花括号、有时只有内部键值对（但结尾的 } 还在），几种组合都试 */
          const p = tryParse(errMsg) || tryParse('{' + errMsg) || tryParse('{' + errMsg + '}');
          if (p && p.error) errMsg = String(p.error);
          paintOut('<div class="card"><div class="row spread"><b>没能出图</b>'
            + '<span class="chip err">失败</span></div>'
            + '<div class="note err" style="margin-top:10px">' + esc(errMsg) + '</div>'
            + (last.length ? '<div class="hint mono" style="margin-top:8px">' + esc(last.slice(-4).join(' · ')) + '</div>' : '')
            + '<div class="row" style="margin-top:12px"><button class="btn sm" id="fig-again">改参数再试</button>'
            + '<a class="btn sm ghost" href="#/jobs">看完整日志</a></div></div>');
          const again = $('#fig-again');
          if (again) again.addEventListener('click', () => paintOut('<div class="card figempty">'
            + '<b>调整左侧字段后重新生成</b><div class="sub">常见原因：分组列选成了连续变量、'
            + '数值列里混有文本、分组水平过多。</div></div>'));
        }
      } catch (e) {
        if (out.isConnected && st.jobId === jobId) st.polling = setTimeout(tick, 1600);
      }
    };
    tick();
  }

  function showFig(j, m, index = 0) {
    const figs = m.figures || [];
    if (!figs.length) {
      // 表类模板（基线表、差异性分析）本来就不出图：把表直接摆出来，
      // 比丢一句"去运行记录看"有用得多。
      const tkeys = Object.keys(m.tables || {});
      if (tkeys.length) { showTables(j, m, tkeys); return; }
      paintOut('<div class="card"><b>运行成功但没有可展示的产物</b>'
        + '<div class="sub" style="margin-top:6px">这条命令只写了日志，'
        + '<a href="#/jobs">到运行记录</a>里看完整输出。</div></div>');
      return;
    }
    const f = figs[index];
    const url = '/api/caps/jobs/' + encodeURIComponent(j.id) + '/file?rel=' + encodeURIComponent(f.rel);
    const note = (m.text || []).join(' ');
    const params = j.params || {};
    const paramTxt = Object.keys(params).map((k) => k + '=' + params[k]).join('，');
    /* 回看（?job=）时没有选过数据，别硬编一个"数据表"出来 */
    const caption = chart.name + (st.name ? '（' + st.name + '）' : '') + (note ? '。' + note : '');
    st.fig = { rel: f.rel, url, caption };

    /* 后端现在同时落一份 .svg：顶部 SVG/PNG/PDF/TIFF 靠它，
     * 展示也换成矢量（浏览器里缩放不糊，和工具页观感一致）。 */
    FIG.pngUrl = url;
    FIG.name = chart.name;
    FIG.svg = '';
    setExportReady(true);
    if (f.svg !== false && /\.png$/i.test(f.rel)) fetch(url.replace(/\.png(\?|$)/i, '.svg$1'))
      .then((r2) => (r2.ok ? r2.text() : ''))
      .then((txt) => {
        if (!out.isConnected || FIG.pngUrl !== url || !txt || txt.indexOf('<svg') < 0) return;
        FIG.svg = txt;
        const img = document.querySelector('#fig-out .figbig img');
        if (img) img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(txt);
      })
      .catch(() => {});

    const chipHost = view.querySelector('#fig-chips');
    if (chipHost) {
      chipHost.innerHTML = (st.name ? '<span class="chip">' + esc(st.name) + '</span>' : '')
        + (st.rows ? '<span class="chip">n=<b>' + st.rows + '</b></span>' : '')
        + (st.name ? '' : '<span class="chip">回看</span>')
        + '<span class="chip ok">' + fmtDur(j.elapsed || 0) + '</span>';
    }
    /* #fig-status 只负责"运行中/失败"这类瞬时状态；
     * 成功后的说明已经写在结果卡片里，两头都写会重复一行同样的字 */
    const stHost = view.querySelector('#fig-status');
    if (stHost) stHost.textContent = '';

    paintOut(''
      + '<div class="card figresult">'
      + '  <div class="row spread"><b>' + esc(chart.name) + '</b>'
      + '    <span class="chip ok">已完成 · ' + fmtDur(j.elapsed || 0) + '</span></div>'
      + (figs.length > 1 ? '<div class="row" style="margin-top:12px;flex-wrap:wrap">'
        + figs.map((figure, i) => '<button class="btn sm' + (i === index ? ' primary' : '')
          + '" data-output="' + i + '" aria-pressed="' + (i === index) + '">'
          + esc(figure.name) + '</button>').join('') + '</div>' : '')
      + '  <div class="figbig"><img src="' + url + '" data-zoom="' + url + '" data-name="'
      + esc(f.name) + '" alt="' + esc(chart.name) + '"></div>'
      + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + '    <a class="btn sm primary" href="' + url + '&download=1" download="' + esc(f.name) + '">下载图片</a>'
      + '    <button class="btn sm" id="fig-save">加入我的图表</button>'
      + '    <button class="btn sm" id="fig-copy">复制图注</button>'
      + '    <button class="btn sm ghost" id="fig-rerun">按原参数重跑</button>'
      + '  </div>'
      + '</div>'
      + '<div class="card tight"><div class="kv">'
      + '<div class="k">图注</div><div id="fig-caption">' + esc(caption) + '</div>'
      + '<div class="k">参数</div><div class="mono">' + esc(paramTxt || '（全部预置）') + '</div>'
      + '<div class="k">产物</div><div class="mono ellip">' + esc(m.run_dir || j.run_dir || '') + '</div>'
      + '</div>'
      + '<div class="hint" style="margin-top:10px">投稿前记得核对图注里的 n、误差线口径与统计方法；'
      + '平台负责画对，写对仍是作者的责任。</div></div>');

    out.querySelectorAll('[data-output]').forEach((button) => {
      button.onclick = () => showFig(j, m, Number(button.dataset.output));
    });
    $('#fig-save').addEventListener('click', () => {
      const rec = {
        cid: chart.id, name: chart.name, thumb: chart.thumb, jobId: j.id,
        figRel: f.rel, figName: f.name, dataName: st.name, ts: Date.now(),
        params,
      };
      FigState.mine = FigState.mine.filter((r) => r.jobId !== j.id).concat([rec]).slice(-200);
      FigStore.save('kunai.fig.mine', FigState.mine);
      toast('已加入我的图表（共 ' + FigState.mine.length + ' 张）');
    });
    $('#fig-copy').addEventListener('click', () => {
      const txt = $('#fig-caption').textContent;
      if (navigator.clipboard) {
        navigator.clipboard.writeText(txt).then(() => toast('图注已复制'))
          .catch(() => toast('复制失败，请手动选中', true));
      } else { toast('当前浏览器不支持剪贴板', true); }
    });
    $('#fig-rerun').addEventListener('click', run);
  }

  function showTables(j, m, tkeys) {
    const host = tkeys.map((name) => {
      const t = m.tables[name] || {};
      const cols = t.columns || [];
      const prev = t.preview || [];
      const csv = t.csv ? '/api/caps/jobs/' + encodeURIComponent(j.id)
        + '/file?rel=' + encodeURIComponent(t.csv) : '';
      return '<div class="card"><div class="row spread"><b>' + esc(name) + '</b>'
        + '<span class="sub">' + (t.rows != null ? t.rows + ' 行 × ' + t.cols + ' 列' : '')
        + (csv ? ' <a href="' + csv + '&download=1" download>下载 CSV</a>' : '') + '</span></div>'
        + (prev.length
          ? '<div class="tbl" style="margin-top:10px"><table><thead><tr>'
            + cols.map((c) => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>'
            + prev.map((r) => '<tr>' + cols.map((c) => '<td>'
              + esc(typeof r[c] === 'number' ? fmtNum(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('')
            + '</tbody></table></div>'
          : '<div class="hint" style="margin-top:8px">表内容较大，请下载 CSV 查看。</div>')
        + '</div>';
    }).join('');
    paintOut('<div class="card tight"><div class="row spread"><b>' + esc(chart.name) + '</b>'
      + '<span class="chip ok">已完成 · ' + fmtDur(j.elapsed || 0) + '</span></div>'
      + '<div class="hint" style="margin-top:6px">这张表不出图；数值可直接写进结果段，'
      + '或拿去「数据作图」画成森林图/条形图。</div></div>' + host
      + '<div class="card tight"><div class="row" style="gap:8px">'
      + '<a class="btn sm" href="#/jobs">运行记录</a>'
      + '<a class="btn sm ghost" href="#/figures">去画图</a></div></div>');
  }

  /* ---- 数据来源 ---- */
  async function uploadFigData(file) {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/caps/upload', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({ ok: false, error: '返回不是 JSON' }));
    if (!res.ok || data.ok === false) throw new Error(data.error || res.statusText);
    return data;
  }

  const fileInput = $('#fig-file');
  if (fileInput) {
    fileInput.addEventListener('change', async (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      const info = $('#fig-datainfo');
      if (info) info.textContent = '上传中…';
      try {
        const r = await uploadFigData(file);
        st.ref = r.file_id;
        setColumns(r.columns, r.rows, r.filename);
        toast('已上传：' + r.filename);
      } catch (err) {
        if (info) info.textContent = '上传失败：' + err.message;
        toast('上传失败：' + err.message, true);
      }
    });
  }

  if (!chart.no_data) api('/api/caps/demo-files?chart=' + encodeURIComponent(chart.id)).then((d) => {
    if (!out.isConnected) return;
    const sel = $('#fig-demo');
    if (!sel) return;
    const files = d.files || [];
    let plan = d.plan || {};
    /* 后端没跟上时本地兜底（旧版本接口没有 chart 参数、或前端被缓存）：
     * demo 里写死的文件优先，否则按 demo_file / clinic 在示例表里找。
     * 没有这层兜底，接口少一个字段，下拉就只剩一句"暂无示例"。 */
    if (!plan.ref) {
      const frefs = Object.values(chart.demo || {})
        .filter((v) => typeof v === 'string' && /\.(csv|xlsx?)$/i.test(v));
      if (frefs.length) {
        plan = { ref: frefs[0], fills: chart.demo };
      } else if (Object.keys(chart.demo || {}).length) {
        const hint = (chart.demo_file || 'clinic').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const hit = files.find((f) => f.source === '内置示例'
          && new RegExp(hint, 'i').test(f.name || ''));
        if (hit) plan = { ref: hit.ref, fills: chart.demo };
      }
    }
    /* 只有后端按本卡 demo 映射解析出来的那张表，选中才保证一次出图；
     * 其它内置示例（曼哈顿、弦图、WGCNA…）列名对不上，列出来就是让人踩雷。 */
    const own = plan.ref ? files.find((f) => f.ref === plan.ref) : null;
    if (own) {
      st.demoRef = own.ref;
      st.demoFills = plan.fills || chart.demo || {};
    }
    const optFor = (f) => {
      // 用文件在原数组里的下标做 value：分组只影响展示顺序，
      // 不能拿渲染顺序当索引，否则选 A 出来的可能是 B。
      const i = files.indexOf(f);
      return '<option value="' + i + '">' + esc(f.name) + '（' + f.rows + ' 行）</option>';
    };
    // 自备表不混进这个下拉：它的用途是「示例试跑」，混进 600 多张 data/ 下的表，
    // 选中就报「找不到列」。自己的表走上面「上传数据」或下面「最近上传的数据」。
    const head = plan.ref
      ? '用本卡示例数据试跑…'
      : '（本卡暂无示例，请上传数据）';
    sel.innerHTML = '<option value="">' + esc(head) + '</option>'
      + (own ? '<optgroup label="本卡示例 · 自动填好字段，直接出图">' + optFor(own) + '</optgroup>' : '');
    sel.disabled = !own;
    sel.addEventListener('change', () => {
      const i = parseInt(sel.value, 10);
      if (isNaN(i)) return;
      const f = files[i];
      if (!f) return;
      st.ref = f.ref;
      setColumns(f.columns || [], f.rows || 0, f.name || '');
      if (own && f.ref === own.ref) toast('已用本卡示例：' + f.name + '，字段已按模板填好');
    });

    /* ?demo=1：打开就自动用示例数据跑一次。
     * 给分享链接、截图和演示用——合作者点开就能看到图，不用先自己找数据。 */
    if (_qs.get('demo') === '1' && !st.ref) {
      if (!own) {
        toast('缺少本卡示例数据，请检查本地示例文件', true);
        return;
      }
      st.ref = own.ref;
      setColumns(own.columns || [], own.rows || 0, own.name || '');
      run();
    }
  }).catch((error) => {
    if (out.isConnected) toast('示例载入失败：' + error.message, true);
  });

  /* 最近上传：平台里传过的表（含工具页「存为数据集」的产物）可以直接选，
   * 省掉「下载到本地再上传」这一步。接口不通时只剩本机上传，不影响原流程。 */
  (function mountRecentData() {
    const sel = $('#fig-recent');
    /* Tools 是 tool_kit.js 里的顶层 const，不挂在 window 上，只能用 typeof 判存在 */
    if (!sel || typeof Tools === 'undefined' || !Tools.bindRecent) return;
    Tools.bindRecent(sel, (rows, name, text, meta) => {
      st.ref = (meta && meta.file_id) || '';
      setColumns((meta && meta.columns) || (rows[0] || []),
        (meta && meta.rows) || Math.max(0, rows.length - 1),
        (meta && meta.filename) || name);
      renderFields();
      toast('已载入：' + ((meta && meta.filename) || name));
    });
  }());

  /* ?job=<id>：直接渲染某次已完成任务的结果，不再重跑。
   * 结果链接可以直接发给合作者；出问题时也能就地把当时的图调出来看。 */
  if (_qs.get('job')) {
    st.jobId = _qs.get('job');
    pollFigJob(st.jobId);
  }

  /* 无数据的卡（拼图、导出这类）不出底部按钮条：这里必须判空，
   * 否则 addEventListener 抛错，后面的字段渲染整段都跑不到。 */
  const runBtn = $('#fig-run');
  if (runBtn) runBtn.addEventListener('click', run);
  const resetBtn = $('#fig-reset');
  if (resetBtn) resetBtn.addEventListener('click', () => {
    st.ref = null; st.name = ''; st.cols = []; st.rows = 0;
    const info = $('#fig-datainfo');
    if (info) info.textContent = '尚未选择数据';
    const chips = $('#fig-cols');
    if (chips) chips.innerHTML = '';
    const sel = $('#fig-demo');
    if (sel) sel.value = '';
    renderFields();
    FIG.svg = ''; FIG.pngUrl = '';
    setExportReady(false);
    paintOut(emptyHtml);
  });

  const fsEl = $('#ffs-font');
  const fsVal = $('#ffs-font-v');
  if (fsEl && fsVal) {
    const sync = () => { fsVal.textContent = Number(fsEl.value).toFixed(1) + '×'; };
    fsEl.addEventListener('input', sync);
    sync();
  }

  renderFields();
  if (chart.no_data && _qs.get('demo') === '1') {
    applyFills(chart.demo);
    run();
  }
  if (App.runner) { App.runner.destroy(); App.runner = null; }
};
