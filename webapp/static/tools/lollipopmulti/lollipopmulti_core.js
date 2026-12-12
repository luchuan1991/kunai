/* 分组棒棒糖图内核（pie-lollipop）
 *
 * 输入：四列 X / Y / Type / Value。
 *   同一 X 下多个 Type，每个 X 一个位置：竖线从 y=0 连到该 X 的 Y；
 *   线顶画一个**小饼图**，扇区按各 Type 的 Value 占比分（这就是 Value 列的用途），
 *   不是三个点错开并列。
 *
 * 口径
 * ----
 * 1. X 轴按 Y 升序排列（截图口径：左低右高），X 的显示顺序与源表行序无关。
 * 2. 同一 X 下所有 Type 共用一个 Y（同一水平高度），若组内 Y 不一致取第一个并给出提示。
 * 3. 扇形从 12 点方向顺时针，依次按 Type 首次出现顺序分配，角度 ∝ Value / 该 X 的 Value 合计。
 * 4. Value 全为 0 或缺失的 X，画成空心灰点（无法分配扇区），状态栏报数目。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    echarts: ['#55B4EA', '#F0E440', '#D65D00', '#7DD87D', '#B06BE0', '#F58FB0'],
    set1: ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#a65628'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b'],
    pastel: ['#fb8072', '#80b1d3', '#b3de69', '#fccde5', '#bc80bd', '#ccebc5'],
  };
  const PALETTE_NAMES = {
    echarts: '原卡三色（蓝 / 黄 / 橙）', set1: 'Set1（明亮）', set2: 'Set2（柔和）',
    dark: 'Dark（深色）', pastel: 'Pastel（粉彩）',
  };
  const DEFAULT_STYLE = {
    width: 860, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'X', ylab: 'y', xlabSize: 12, ylabSize: 12,
    axisColor: '#4d4d4d', axisTicks: 5, grid: true, gridColor: '#eef0f4',
    labelSize: 9, labelColor: '#333333', xlabRotate: -45,
    legend: true, legendSize: 10,
    palette: 'echarts', stickColor: '#000000', stickWidth: 1.2, pieR: 9,
    pieStroke: '#ffffff', pieStrokeW: 0.6,
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    /* 阈值放宽到 2.5：目标 5 档时 0~1 得 0.2 一档（6 个刻度），而不是跳到 0.5 只剩 3 个 */
    return mag * (f <= 1 ? 1 : f <= 2.5 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    /* 整数刻度不带小数尾巴（0、1 而不是 0.0、1.0），与平台卡片一致 */
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  /* 扇形路径：从 a0 顺时针到 a1（弧度，0 为 3 点方向，-PI/2 为 12 点） */
  function slicePath(cx, cy, r, a0, a1) {
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const large = (a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + r2(cx) + ' ' + r2(cy) + ' L' + r2(x0) + ' ' + r2(y0)
      + ' A' + r2(r) + ' ' + r2(r) + ' 0 ' + large + ' 1 ' + r2(x1) + ' ' + r2(y1) + ' Z';
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const findCol = (re) => head.findIndex((h) => re.test(h));

    let ix = findCol(/^(x|x轴|类别|标签)$/i);
    let iy = findCol(/^(y|y轴|数值|高度)$/i);
    let it = findCol(/^(type|group|类型|分组|组别)$/i);
    let iv = findCol(/^(value|数值|值|大小)$/i);
    if (ix < 0) ix = 0;
    if (iy < 0) iy = 1;
    if (it < 0) it = 2;
    if (iv < 0) iv = 3;

    /* 按 X 聚合：X -> { y, items:[{type, value}] } */
    const order = [];
    const map = {};
    const types = [];
    let skipped = 0, yConflict = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const xk = r[ix] == null ? '' : String(r[ix]).trim();
      const yv = parseFloat(r[iy]);
      if (!xk || !isFinite(yv)) { skipped++; continue; }
      if (!map[xk]) { map[xk] = { x: xk, y: yv, items: [] }; order.push(xk); }
      else if (Math.abs(map[xk].y - yv) > 1e-9) yConflict++;
      const ty = r[it] == null || String(r[it]).trim() === '' ? '未分组' : String(r[it]).trim();
      const vv = isNum(r[iv]) ? Math.max(0, parseFloat(r[iv])) : 0;
      if (types.indexOf(ty) < 0) types.push(ty);
      map[xk].items.push({ type: ty, value: vv });
    }
    if (!order.length) throw new Error('没有可用的 X / Y 数值行');

    /* 按 Y 升序排 X（左低右高） */
    const cats = order.map((k) => map[k]).sort((a, b) => a.y - b.y);
    cats.forEach((c) => {
      c.total = c.items.reduce((s, it) => s + it.value, 0);
    });

    let ymin = Infinity, ymax = -Infinity;
    cats.forEach((c) => { if (c.y < ymin) ymin = c.y; if (c.y > ymax) ymax = c.y; });
    const nPie = cats.filter((c) => c.total > 0).length;
    return {
      cats: cats, types: types, skipped: skipped, yConflict: yConflict,
      ymin: ymin, ymax: ymax, nPie: nPie, nEmpty: cats.length - nPie,
      xname: head[ix] || 'X', yname: head[iy] || 'y',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 860), H = Math.max(340, +st.height || 560);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    const ml = 56, mr = showLegend ? 104 : 36, mt = st.title ? 52 : 34, mb = 76;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    const y0 = Math.min(0, data.ymin), y1 = data.ymax + (data.ymax - data.ymin || 1) * 0.08;
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const N = data.cats.length;
    const band = (R - L) / N;
    const X = (i) => L + band * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 + Y 刻度 */
    const yt = ticksOf(y0, y1, +st.axisTicks || 5);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }
    const axCol = st.axisColor || '#4d4d4d';
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt
      + '" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');
    const tSize = +st.labelSize || 9;
    yt.ticks.forEach((v) => {
      out.push(T(L - 8, Y(v) + tSize * 0.35, fmt(v, yt.step),
        { size: tSize, font: font, fill: '#333', anchor: 'end' }));
    });

    /* 颜色 */
    const pal = PALETTES[st.palette] || PALETTES.echarts;
    const colorOf = (ty) => pal[data.types.indexOf(ty) % pal.length];

    /* 竖线 + 饼 */
    const sw = +st.stickWidth || 1.2, pr = +st.pieR || 9;
    data.cats.forEach((c, i) => {
      const cx = X(i), cy = Y(c.y);
      out.push('<line x1="' + r2(cx) + '" y1="' + Bt + '" x2="' + r2(cx) + '" y2="' + r2(cy)
        + '" stroke="' + esc(st.stickColor || '#000') + '" stroke-width="' + sw + '"/>');
      if (c.total > 0) {
        /* 扇形：12 点起顺时针，顺序按 types 首次出现 */
        let a = -Math.PI / 2;
        data.types.forEach((ty) => {
          const it = c.items.find((q) => q.type === ty);
          if (!it || !(it.value > 0)) return;
          const frac = it.value / c.total;
          const a2 = a + frac * Math.PI * 2;
          /* 单个成分占满整圆时用整圆，避免 arc 起终点重合画不出来 */
          if (frac > 0.9999) {
            out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(pr)
              + '" fill="' + esc(colorOf(ty)) + '" stroke="' + esc(st.pieStroke || '#fff')
              + '" stroke-width="' + (+st.pieStrokeW || 0.6) + '"/>');
          } else {
            out.push('<path d="' + slicePath(cx, cy, pr, a, a2) + '" fill="' + esc(colorOf(ty))
              + '" stroke="' + esc(st.pieStroke || '#fff') + '" stroke-width="'
              + (+st.pieStrokeW || 0.6) + '"/>');
          }
          a = a2;
        });
      } else {
        /* 无 Value 的 X：空心灰点 */
        out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(pr * 0.8)
          + '" fill="#fff" stroke="#bbb" stroke-width="1"/>');
      }
    });

    /* X 轴标签（默认 -45°） */
    const rot = st.xlabRotate == null ? -45 : +st.xlabRotate;
    data.cats.forEach((c, i) => {
      out.push(T(X(i), Bt + tSize * 1.5, c.x, {
        size: tSize, font: font, fill: st.labelColor || '#333333',
        anchor: rot ? 'end' : 'middle', rotate: rot || 0,
      }));
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: +st.xlabSize || 12, font: font, fill: '#222', anchor: 'middle' }));
    if (st.ylab) out.push(T(16, (Tp + Bt) / 2, st.ylab, { size: +st.ylabSize || 12, font: font, fill: '#222', anchor: 'middle' }));

    /* 图例 */
    if (showLegend) {
      let ly = Tp + 16;
      const gap = Math.max(22, (+st.legendSize || 10) + 12);
      const lx = R + 22;
      data.types.forEach((ty) => {
        out.push('<rect x="' + lx + '" y="' + r2(ly - 8) + '" width="11" height="11" fill="'
          + esc(colorOf(ty)) + '" stroke="' + esc(st.pieStroke || '#fff') + '" stroke-width="0.5"/>');
        out.push(T(lx + 18, ly, ty, { size: +st.legendSize || 10, font: font, fill: '#333' }));
        ly += gap;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const head = ['X', 'Y', 'Type', 'Value', '_share'];
    const out = [head.join(',')];
    data.cats.forEach((c) => {
      c.items.forEach((it) => {
        const share = c.total > 0 ? (it.value / c.total * 100).toFixed(4) : '';
        out.push([c.x, c.y, it.type, it.value, share].join(','));
      });
    });
    return '\ufeff' + out.join('\n');
  }

  root.LPM = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
