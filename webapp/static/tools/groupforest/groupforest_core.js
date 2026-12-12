/* 分组森林图：分组 ID + 物质 ID + 效应量 + 下限 + 上限 + P/Q → SVG 森林图
 *
 * 版式对齐平台卡片：同一物质一行，各分组在行内上下错位叠加（A 黑 / B 红 / C 橙），
 * 斑马纹背景、x=0 竖向虚线、右侧显著性星号、右侧分组图例。
 * 全部用 SVG 手绘，不依赖任何图表库。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial',
    title: '', titleSize: 13, titleColor: '#1c2230',
    colors: ['#4D4D4D', '#C00000', '#F5A623', '#2E7D32', '#7B1FA2', '#00838F'],
    band: '#F2F2F2', background: '#FFFFFF',
    width: 700, height: 560,
    labelSize: 9, axisSize: 9, starSize: 8,
    pointSize: 4.6, lineWidth: 1.2, capSize: 3, offset: 0.22,
    showStar: true, showLegend: true, legendSize: 9,
    xTitle: '', zeroLine: true,
    xMin: null, xMax: null,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9fff\uff00-\uffef]/.test(ch) ? 1 : 0.58;
    return w * size;
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function starsOf(p) {
    if (!isFinite(p)) return '';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return '';
  }

  /* rows[0] = [分组ID, 物质ID, β, 下限, 上限, P/Q]
   * 说明：列名识别按位置，不按文字，兼容中文/英文表头。 */
  function compute(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要表头 + 2 行数据');
    const groups = [], variables = [], items = [], dropped = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[0] == null ? '' : r[0]).trim();
      const v = String(r[1] == null ? '' : r[1]).trim();
      const b = num(r[2]), lo = num(r[3]), hi = num(r[4]), p = num(r[5]);
      if (!g || !v || !isFinite(b) || !isFinite(lo) || !isFinite(hi)) { dropped.push(i + 1); continue; }
      if (!groups.includes(g)) groups.push(g);
      if (!variables.includes(v)) variables.push(v);
      items.push({ group: g, variable: v, beta: b, low: lo, high: hi, p, stars: starsOf(p) });
    }
    if (!items.length) throw new Error('没有有效的森林图记录');
    if (groups.length < 1 || variables.length < 1) throw new Error('分组或物质列为空');
    const lo = Math.min.apply(null, items.map((x) => x.low));
    const hi = Math.max.apply(null, items.map((x) => x.high));
    const span = (hi - lo) || 1;
    return { groups, variables, items, dropped,
      rawMin: lo, rawMax: hi, xMin: lo - 0.15 * span, xMax: hi + 0.15 * span };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const items = data.items, vars = data.variables, groups = data.groups;
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const left = Math.max(58, Math.ceil(Math.max.apply(null,
      vars.map((v) => textW(v, st.labelSize)))) + 18);
    const right = st.showLegend ? 74 : 26;
    const top = titleH + 18;
    const bottom = 46 + (st.xTitle ? 20 : 0);
    const W = Math.max(360, Number(st.width) || 700);
    const H = Math.max(320, Number(st.height) || 560);
    const plotW = Math.max(120, W - left - right);
    const plotH = Math.max(120, H - top - bottom);
    const xMin = st.xMin != null && isFinite(Number(st.xMin)) ? Number(st.xMin) : data.xMin;
    const xMax = st.xMax != null && isFinite(Number(st.xMax)) ? Number(st.xMax) : data.xMax;
    if (!(xMax > xMin)) throw new Error('X 轴最大值必须大于最小值');
    const mapX = (v) => left + (v - xMin) / (xMax - xMin) * plotW;
    const rowH = plotH / vars.length;
    const yOf = (i, gi) => top + rowH * (i + 0.5)
      + (gi - (groups.length - 1) / 2) * rowH * Number(st.offset);

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(top - titleH + Number(st.titleSize))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 斑马纹 */
    vars.forEach((_, i) => {
      if (i % 2 === 1) {
        p.push('<rect x="' + left + '" y="' + r2(top + i * rowH) + '" width="' + plotW
          + '" height="' + r2(rowH) + '" fill="' + esc(st.band) + '"/>');
      }
    });

    /* x=0 无效线 */
    if (st.zeroLine && xMin <= 0 && xMax >= 0) {
      const x0 = r2(mapX(0));
      p.push('<line x1="' + x0 + '" y1="' + top + '" x2="' + x0 + '" y2="' + (top + plotH)
        + '" stroke="#333333" stroke-width="1" stroke-dasharray="4 3"/>');
    }

    /* 误差线、点、星号 */
    items.forEach((it) => {
      const gi = groups.indexOf(it.group), i = vars.indexOf(it.variable);
      const col = st.colors[gi % st.colors.length];
      const y = r2(yOf(i, gi));
      const x1 = r2(mapX(it.low)), x2 = r2(mapX(it.high));
      const cap = Number(st.capSize);
      p.push('<line x1="' + x1 + '" y1="' + y + '" x2="' + x2 + '" y2="' + y
        + '" stroke="' + esc(col) + '" stroke-width="' + st.lineWidth + '"/>');
      [x1, x2].forEach((x) => {
        p.push('<line x1="' + x + '" y1="' + r2(y - cap) + '" x2="' + x + '" y2="' + r2(y + cap)
          + '" stroke="' + esc(col) + '" stroke-width="' + st.lineWidth + '"/>');
      });
      p.push('<circle cx="' + r2(mapX(it.beta)) + '" cy="' + y + '" r="' + st.pointSize
        + '" fill="' + esc(col) + '"><title>' + esc(it.group + ' · ' + it.variable
          + '：β=' + it.beta.toFixed(4) + '，95%CI [' + it.low.toFixed(4) + ', '
          + it.high.toFixed(4) + ']，p=' + (isFinite(it.p) ? it.p.toPrecision(3) : 'NA'))
        + '</title></circle>');
      if (st.showStar && it.stars) {
        p.push('<text x="' + r2(x2 + 5) + '" y="' + r2(y + st.starSize * 0.35)
          + '" font-size="' + st.starSize + '" fill="' + esc(col) + '">'
          + esc(it.stars) + '</text>');
      }
    });

    /* Y 轴变量名 */
    vars.forEach((v, i) => {
      p.push('<text x="' + (left - 10) + '" y="' + r2(top + rowH * (i + 0.5))
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="end"'
        + ' dominant-baseline="middle">' + esc(v) + '</text>');
    });

    /* X 轴与刻度 */
    p.push('<line x1="' + left + '" y1="' + (top + plotH) + '" x2="' + (left + plotW)
      + '" y2="' + (top + plotH) + '" stroke="#333333" stroke-width="0.9"/>');
    const step = niceStep(xMax - xMin, 8);
    const dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    for (let v = Math.ceil(xMin / step - 1e-9) * step; v <= xMax + 1e-9; v += step) {
      const x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + (top + plotH) + '" x2="' + x + '" y2="'
        + (top + plotH + 3) + '" stroke="#333333" stroke-width="0.8"/>');
      p.push('<text x="' + x + '" y="' + (top + plotH + 14) + '" font-size="' + st.axisSize
        + '" fill="#222222" text-anchor="middle">' + esc(v.toFixed(dec)) + '</text>');
    }
    if (st.xTitle) {
      p.push('<text x="' + r2(left + plotW / 2) + '" y="' + (H - 8)
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="middle">'
        + esc(st.xTitle) + '</text>');
    }

    /* 图例 */
    if (st.showLegend) {
      const lx = left + plotW + 16;
      const ly = top + plotH / 2 - groups.length * 11;
      groups.forEach((g, gi) => {
        const y = ly + gi * 22;
        p.push('<circle cx="' + lx + '" cy="' + y + '" r="5" fill="'
          + esc(st.colors[gi % st.colors.length]) + '"/>');
        p.push('<text x="' + (lx + 11) + '" y="' + (y + st.legendSize * 0.35)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['group,variable,beta,low,high,p,significance'];
    data.items.forEach((x) => lines.push([x.group, x.variable, x.beta, x.low, x.high,
      isFinite(x.p) ? x.p : '', x.stars || 'ns'].join(',')));
    return lines.join('\n');
  }

  root.GF = { DEFAULT_STYLE, compute, render, toCsv };
})(window);
