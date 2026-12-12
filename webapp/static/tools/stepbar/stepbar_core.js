/* 阶梯折线柱状图内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 首列是类别（Mon…Sun），其余每列一个系列，**同一数据既画柱也画阶梯折线**；
 *   · 柱在组内并排，柱色=系列色，不描边；
 *   · 阶梯线在**类别中心**处竖直跳变，跳完的那一段沿下一个类别的值走（原图口径），
 *     折点打空心小圆环（白心 + 系列色描边）；线画在柱子**后面**，只在组间缝隙里露出来；
 *   · 纵轴 0 起，刻度 0/10/…/70 写在轴左侧；横轴只有底部实线 + 类别名；
 *   · 不给网格线；图例在绘图区右侧竖排，样例是「短线 + 圆环」。
 *
 * 口径（从截图量的，1715×756 原图）：
 *   绘图区左界 x=324、右界 x=776、0 线 y=692、顶（70）y=227 → 6.64px/单位；
 *   类别间距 63.8px，柱宽 21px、组内柱缝 5px、组间缝 17px → 组占槽 0.74、柱缝 0.24；
 *   折线宽 2px，圆环外径 9px、白心 3px；系列色 #0000FF / #FF0000（纯蓝纯红）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图双色（纯蓝 / 纯红）',
      colors: ['#0000FF', '#FF0000', '#008000', '#FF8C00', '#800080', '#00A0A0', '#8B4513', '#444444'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '低饱和四色',
      colors: ['#4A6FA5', '#C0504D', '#4F8A5B', '#C89B4A', '#7E6E9E', '#4A8A96', '#9A6B4F', '#6E6E6E'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    groupRatio: 0.74,     /* 一组柱占槽宽的比例 */
    barGap: 0.24,         /* 组内柱与柱之间的缝（占柱宽） */
    barShow: true,
    barStroke: 0,
    stepShow: true,
    stepFront: false,     /* false = 折线藏在柱后（原图那种，只在柱缝里露头）；true = 压在柱子上（三组以上建议开） */
    stepWidth: 2,
    stepMode: 'right',    /* right = 在类别中心先跳变（原图）；left = 走完一格再跳 */
    markerShow: true,
    markerR: 3.2,
    markerWidth: 2,
    axisShow: true,
    axisColor: '#333333',
    tickLen: 4,
    axisSize: 11,
    axisStep: 0,          /* 0 = 自动 */
    grid: false,
    gridColor: '#E6E6E6',
    xSize: 11,
    xColor: '#333333',
    legend: true,
    legendSize: 12,
    legendBold: true,
    legendGap: 26,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 760,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    const s = v.toFixed(Math.min(dec, 3));
    return s.replace(/\.0+$/, '');
  }

  /* 宽表：首列类别，其余每列一个系列（首行可当表头） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { cats: [], series: [], values: [], empty: true, skipped: 0, catName: 'Name' };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    /* 表头判定：第 2 格起多数不是数字就当表头 */
    const rest = head.slice(1).filter((h) => h !== '');
    const numHead = rest.filter((h) => isNum(h)).length;
    const hasHead = rest.length > 0 && numHead <= rest.length / 2;
    const body = hasHead ? rows.slice(1) : rows;

    const series = [];
    for (let j = 1; j < nCol; j++) {
      series.push(hasHead && head[j] ? head[j] : ('S' + j));
    }
    const cats = [];
    const values = series.map(() => []);
    let skipped = 0;
    body.forEach((r) => {
      const c = String(r[0] == null ? '' : r[0]).trim();
      if (!c) { skipped++; return; }
      cats.push(c);
      series.forEach((s, j) => {
        const v = r[j + 1];
        values[j].push(isNum(v) ? +v : 0);
      });
    });
    if (!cats.length || !series.length) return empty;

    let vmax = 0;
    let vmin = 0;
    values.forEach((arr) => arr.forEach((v) => {
      if (v > vmax) vmax = v;
      if (v < vmin) vmin = v;
    }));
    return {
      cats, series, values, vmax, vmin, skipped, empty: false,
      catName: hasHead && head[0] ? head[0] : 'Name',
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 760);
    const H = Math.max(300, +st.height || 560);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首列类别，其余每列一个系列）</text></svg>');
      return out.join('');
    }

    const nS = data.series.length;
    const nC = data.cats.length;

    /* ---- 纵轴量程：0 起，整齐步长，圈数 5~8 ---- */
    const top = Math.max(0, data.vmax) || 1;
    const bot = Math.min(0, data.vmin);
    let step = +st.axisStep > 0 ? +st.axisStep : niceStep(top - bot, 9);
    let axisMax = Math.ceil(top / step - 1e-9) * step;
    let axisMin = -Math.ceil(-bot / step - 1e-9) * step;
    if (axisMax <= axisMin) axisMax = axisMin + step;
    const ticks = [];
    for (let v = axisMin; v <= axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));

    /* ---- 版面 ---- */
    let yTopPad = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (yTopPad + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      yTopPad += st.titleSize * 1.9;
    }
    /* 图例宽度：短线 + 圆环 + 文字 */
    let legW = 0;
    if (st.legend) {
      let tw = 0;
      data.series.forEach((s) => {
        let w = 0;
        for (let i = 0; i < s.length; i++) w += s.charCodeAt(i) > 0x2000 ? 1 : 0.56;
        tw = Math.max(tw, w * st.legendSize);
      });
      legW = Math.min(W * 0.4, 26 + tw + 14);
    }
    const padL = Math.ceil(8 + String(fmtNum(axisMax, step)).length * st.axisSize * 0.62 + st.tickLen + 6);
    const padR = 16 + legW;
    const padB = st.axisSize + 14;
    const x0 = padL;
    const x1 = W - padR;
    const y0 = H - padB;            /* 0 线（若含负值则是轴底） */
    const yTop = yTopPad + 6;
    const plotW = Math.max(40, x1 - x0);
    const plotH = Math.max(40, y0 - yTop);
    const yOf = (v) => y0 - (v - axisMin) / (axisMax - axisMin) * plotH;
    const slot = plotW / nC;
    const xOf = (i) => x0 + (i + 0.5) * slot;

    /* ---- 网格 ---- */
    if (st.grid) {
      ticks.forEach((v) => {
        if (v === 0) return;
        out.push('<line x1="' + n2(x0) + '" y1="' + n2(yOf(v)) + '" x2="' + n2(x1) + '" y2="'
          + n2(yOf(v)) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      });
    }

    /* ---- 阶梯折线：按 stepFront 决定压在柱前还是柱后 ---- */
    const drawStep = () => {
      if (st.stepShow && +st.stepWidth > 0) {
      data.series.forEach((name, j) => {
        const color = (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length];
        const vals = data.values[j];
        const pts = [];
        for (let i = 0; i < nC; i++) {
          const x = xOf(i);
          const y = yOf(vals[i]);
          if (st.stepMode === 'left') {
            /* 先横着走到下一格，再跳 */
            if (i < nC - 1) {
              const y2 = yOf(vals[i + 1]);
              pts.push([x, y], [x + slot, y], [x + slot, y2]);
            } else {
              pts.push([x, y]);
            }
          } else {
            /* 原图：在类别中心先跳到下一格的值 */
            if (i < nC - 1) {
              const y2 = yOf(vals[i + 1]);
              pts.push([x, y], [x, y2], [x + slot, y2]);
            } else {
              pts.push([x, y]);
            }
          }
        }
        const d = pts.map((p, k) => (k ? 'L' : 'M') + n2(p[0]) + ' ' + n2(p[1])).join('');
        out.push('<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="' + st.stepWidth
          + '" stroke-linejoin="miter"><title>' + esc(name) + '（阶梯折线）</title></path>');
      });
      }
    };

    /* 折点亮环单独画一遍、压在柱子上面：柱比线高时环不会被柱身吃掉 */
    const drawMarkers = () => {
      if (!st.stepShow || !st.markerShow || !(+st.markerR > 0)) return;
      data.series.forEach((name, j) => {
        const color = (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length];
        for (let i = 0; i < nC; i++) {
          out.push('<circle cx="' + n2(xOf(i)) + '" cy="' + n2(yOf(data.values[j][i])) + '" r="'
            + st.markerR + '" fill="#FFFFFF" stroke="' + color + '" stroke-width="' + st.markerWidth + '"/>');
        }
      });
    };

    /* 原图口径：折线先画、柱子压住它；系列多于两组时压住就看不清了，默认反过来 */
    if (!st.stepFront) drawStep();

    /* ---- 柱 ---- */
    if (st.barShow) {
      const groupW = slot * Math.max(0.2, Math.min(1, +st.groupRatio || 0.74));
      const gapRatio = Math.max(0, Math.min(0.6, +st.barGap || 0));
      const barW = groupW / (nS + (nS - 1) * gapRatio);
      data.series.forEach((name, j) => {
        const color = (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length];
        for (let i = 0; i < nC; i++) {
          const v = data.values[j][i];
          const cx = xOf(i) - groupW / 2 + barW / 2 + j * barW * (1 + gapRatio);
          const yv = yOf(v);
          const yTopBar = Math.min(yv, yOf(0));
          const hBar = Math.abs(yOf(0) - yv);
          out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(yTopBar) + '" width="' + n2(barW)
            + '" height="' + n2(Math.max(0.6, hBar)) + '" fill="' + color + '"'
            + (+st.barStroke > 0 ? ' stroke="' + color + '" stroke-width="' + st.barStroke + '"' : '')
            + '><title>' + esc(data.cats[i]) + ' · ' + esc(name) + '：' + fmtNum(v, step) + '</title></rect>');
        }
      });
    }

    if (st.stepFront) drawStep();
    drawMarkers();

    /* ---- 坐标轴 ---- */
    if (st.axisShow) {
      const yBase = yOf(Math.max(axisMin, 0));
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(yTop) + '" x2="' + n2(x0) + '" y2="' + n2(yBase)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(yBase) + '" x2="' + n2(x1) + '" y2="' + n2(yBase)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      ticks.forEach((v) => {
        if (v < axisMin) return;
        const y = yOf(v);
        out.push('<line x1="' + n2(x0 - (+st.tickLen)) + '" y1="' + n2(y) + '" x2="' + n2(x0)
          + '" y2="' + n2(y) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        out.push('<text x="' + n2(x0 - (+st.tickLen) - 4) + '" y="' + n2(y + st.axisSize * 0.34)
          + '" font-size="' + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="end">'
          + fmtNum(v, step) + '</text>');
      });
    }

    /* ---- 类别名 ---- */
    data.cats.forEach((c, i) => {
      out.push('<text x="' + n2(xOf(i)) + '" y="' + n2(y0 + st.xSize + 8) + '" font-size="' + st.xSize
        + '" fill="' + st.xColor + '" text-anchor="middle">' + esc(c) + '</text>');
    });

    /* ---- 图例：短线 + 圆环 + 文字，竖排在右侧 ---- */
    if (st.legend && legW > 0) {
      const lx = x1 + 14;
      const rowH = st.legendSize * 2.1;
      let ly = (yTop + y0) / 2 - (nS - 1) * rowH / 2;
      data.series.forEach((name, j) => {
        const color = (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length];
        out.push('<line x1="' + n2(lx) + '" y1="' + n2(ly) + '" x2="' + n2(lx + 18) + '" y2="' + n2(ly)
          + '" stroke="' + color + '" stroke-width="' + st.stepWidth + '"/>');
        out.push('<circle cx="' + n2(lx + 9) + '" cy="' + n2(ly) + '" r="' + st.markerR + '" fill="#FFFFFF" stroke="'
          + color + '" stroke-width="' + st.markerWidth + '"/>');
        out.push('<text x="' + n2(lx + 24) + '" y="' + n2(ly + st.legendSize * 0.34) + '" font-size="'
          + st.legendSize + '" fill="#111111"' + (st.legendBold ? ' font-weight="700"' : '')
          + '>' + esc(name) + '</text>');
        ly += rowH;
      });
    }

    out.push('</svg>');
    data.axisMax = axisMax; data.stepUsed = step; data.slot = slot; data.x0 = x0;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['cat'].concat(data.series).join(',')];
    data.cats.forEach((c, i) => lines.push([c].concat(data.series.map((s, j) => data.values[j][i])).join(',')));
    return lines.join('\n');
  }

  root.STB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
