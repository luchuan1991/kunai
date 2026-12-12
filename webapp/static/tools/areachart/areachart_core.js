/* 填充面积图内核（filled area plot）
 *
 * 形态（对齐平台卡片）：
 *   折线下方整块填充、顶部一条深色描边、每个数据点一个空心圆；
 *   左侧 y 轴刻度 + 竖排轴标题，底部类别标签 + 横排轴标题；浅灰横向网格。
 *   面积从基线（默认 0）填到折线，横向铺满整个绘图区（首点在 y 轴上、末点在右边框）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    purple: { name: '原图紫', colors: ['#CD79E7'], line: '#AA3CCB', fillA: 1 },
    pastel: {
      name: '柔和三色',
      colors: ['#9CC8E4', '#F5B26B', '#8FD1A8'],
      line: '#5A8FB8', fillA: 0.75,
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B'],
      line: '#1F4E79', fillA: 0.55,
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    fill: '#CD79E7',
    line: '#AA3CCB',
    fillAlpha: 1,
    lineWidth: 1.8,
    dot: true,            /* 数据点空心圆 */
    dotR: 3,
    dotFill: '#FFFFFF',
    grid: true,
    gridColor: '#EDEDED',
    baseline: 0,          /* 0 = 从 y=0 填；'min' 用数据最小值 */
    palette: 'purple',
    xlab: 'Group1',
    ylab: 'Value',
    axisSize: 11,
    tickSize: 10,
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    width: 880,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  /* 整齐步长：1/2/2.5/5 × 10^k */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10);
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少需要表头 + 1 行');
    const head = (rows[0] || []).map((v) => (v == null ? '' : String(v).trim()));
    const cats = [];
    for (let j = 1; j < head.length; j++) if (head[j] !== '') cats.push({ name: head[j], col: j });
    if (!cats.length) throw new Error('表头第一列之后至少要有 1 个类别列');

    const series = [];
    let skipped = 0, vmax = -Infinity, vmin = Infinity;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      const vals = cats.map((c) => {
        const raw = r[c.col];
        const v = raw === null || raw === undefined || raw === '' ? NaN : parseFloat(String(raw).replace(/,/g, ''));
        return isFinite(v) ? v : NaN;
      });
      if (vals.every((v) => isNaN(v))) { skipped++; continue; }
      vals.forEach((v) => {
        if (!isNaN(v)) { if (v > vmax) vmax = v; if (v < vmin) vmin = v; }
      });
      series.push({ name: name || ('系列' + (series.length + 1)), vals: vals });
    }
    if (!series.length) throw new Error('没有可用数据行');
    return {
      cats: cats.map((c) => c.name),
      nCat: cats.length,
      series: series,
      nSeries: series.length,
      vmin: vmin, vmax: vmax,
      skipped: skipped,
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, Math.round(st.width));
    const H = Math.max(300, Math.round(st.height));
    const pal = PALETTES[st.palette] || PALETTES.purple;
    const colorOf = (i) => (st.palette === 'purple' && data.nSeries === 1
      ? st.fill : pal.colors[i % pal.colors.length]);
    const lineOf = (i) => (st.palette === 'purple' && data.nSeries === 1
      ? st.line : pal.colors[i % pal.colors.length]);

    const titleText = String(st.titleText || '').trim();
    const titleH = titleText ? st.titleSize + 12 : 0;

    const yLabW = st.ylab ? st.axisSize + 10 : 0;
    const tickW = Math.max(...[data.vmax].map((v) => String(Math.round(v)).length)) * st.tickSize * 0.62 + 10;
    const padL = 10 + yLabW + tickW;
    const padR = 14;
    const padB = st.tickSize + st.axisSize + 24;
    const padT = 10 + titleH;

    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    /* y 轴：0（或最小值）到整齐上限 */
    const useMin = st.baseline === 'min';
    const lo = useMin ? data.vmin : 0;   /* min 模式从数据最小值起填，把差异放大 */
    const hi = data.vmax > lo ? data.vmax : lo + 1;
    const step = niceStep(hi - lo, 5);
    const yMax = Math.ceil(hi / step) * step;
    const yTicks = [];
    for (let v = lo; v <= yMax + 1e-9; v += step) yTicks.push(v);

    const x0 = padL, x1 = padL + plotW;
    const y0 = padT + plotH;               /* 基线 */
    const px = (i) => (data.nCat <= 1 ? x0 : x0 + (i / (data.nCat - 1)) * plotW);
    const py = (v) => y0 - ((isFinite(v) ? v : lo) - lo) / (yMax - lo) * plotH;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor + '" text-anchor="middle">'
        + esc(titleText) + '</text>');
    }

    /* 网格 + y 刻度 */
    yTicks.forEach((v) => {
      const y = py(v);
      if (st.grid && v !== lo) {
        out.push('<line x1="' + x0.toFixed(2) + '" y1="' + y.toFixed(2) + '" x2="' + x1.toFixed(2)
          + '" y2="' + y.toFixed(2) + '" stroke="' + st.gridColor + '" stroke-width="0.8"/>');
      }
      const label = Math.abs(v) >= 1000 ? String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ',') : String(Math.round(v * 100) / 100);
      out.push('<text x="' + (x0 - 6).toFixed(2) + '" y="' + (y + st.tickSize * 0.34).toFixed(2)
        + '" font-size="' + st.tickSize + '" fill="#333333" text-anchor="end">' + label + '</text>');
    });

    /* 坐标轴 */
    out.push('<line x1="' + x0.toFixed(2) + '" y1="' + padT.toFixed(2) + '" x2="' + x0.toFixed(2)
      + '" y2="' + y0.toFixed(2) + '" stroke="#333333" stroke-width="1.2"/>');
    out.push('<line x1="' + x0.toFixed(2) + '" y1="' + y0.toFixed(2) + '" x2="' + x1.toFixed(2)
      + '" y2="' + y0.toFixed(2) + '" stroke="#333333" stroke-width="1.2"/>');

    /* 面积 + 折线 + 点 */
    data.series.forEach((s, si) => {
      const pts = s.vals.map((v, i) => [px(i), py(v)]).filter((p, i) => !isNaN(s.vals[i]));
      if (!pts.length) return;
      const fill = colorOf(si);
      const lineC = lineOf(si);
      let d = 'M' + x0.toFixed(2) + ' ' + y0.toFixed(2);
      pts.forEach((p) => { d += 'L' + p[0].toFixed(2) + ' ' + p[1].toFixed(2); });
      d += 'L' + (x1).toFixed(2) + ' ' + y0.toFixed(2) + 'Z';
      out.push('<path d="' + d + '" fill="' + fill + '" fill-opacity="' + st.fillAlpha + '"/>');
      if (st.lineWidth > 0) {
        let l = 'M' + pts[0][0].toFixed(2) + ' ' + pts[0][1].toFixed(2);
        for (let i = 1; i < pts.length; i++) l += 'L' + pts[i][0].toFixed(2) + ' ' + pts[i][1].toFixed(2);
        out.push('<path d="' + l + '" fill="none" stroke="' + lineC + '" stroke-width="' + st.lineWidth
          + '" stroke-linejoin="round"/>');
      }
      if (st.dot) {
        pts.forEach((p) => {
          out.push('<circle cx="' + p[0].toFixed(2) + '" cy="' + p[1].toFixed(2) + '" r="' + st.dotR
            + '" fill="' + st.dotFill + '" stroke="' + lineC + '" stroke-width="1.2"/>');
        });
      }
    });

    /* 类别标签 + 轴标题 */
    data.cats.forEach((c, i) => {
      out.push('<text x="' + px(i).toFixed(2) + '" y="' + (y0 + st.tickSize + 6).toFixed(2)
        + '" font-size="' + st.tickSize + '" fill="#333333" text-anchor="middle">'
        + esc(c) + '</text>');
    });
    if (st.xlab) {
      out.push('<text x="' + ((x0 + x1) / 2).toFixed(2) + '" y="' + (y0 + st.tickSize + st.axisSize + 14).toFixed(2)
        + '" font-size="' + st.axisSize + '" font-weight="600" fill="#333333" text-anchor="middle">'
        + esc(st.xlab) + '</text>');
    }
    if (st.ylab) {
      const ly = padT + plotH / 2;
      out.push('<text x="' + (padL - tickW - 2).toFixed(2) + '" y="' + ly.toFixed(2)
        + '" font-size="' + st.axisSize + '" font-weight="600" fill="#333333" text-anchor="middle"'
        + ' transform="rotate(-90 ' + (padL - tickW - 2).toFixed(2) + ' ' + ly.toFixed(2) + ')">'
        + esc(st.ylab) + '</text>');
    }

    out.push('</svg>');
    data.yMax = yMax;
    data.yStep = step;
    data.ticks = yTicks;
    return out.join('');
  }

  function toCsv(data) {
    const head = ['name'].concat(data.cats);
    const lines = [head.join(',')];
    data.series.forEach((s) => lines.push([s.name].concat(s.vals.map((v) => (isNaN(v) ? '' : v))).join(',')));
    return lines.join('\n');
  }

  root.ARC = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceStep };
})(typeof window !== 'undefined' ? window : this);
