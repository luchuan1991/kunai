/* 多组分类柱状图（multi-category grouped bar：均值 + 误差 + 重复散点）
 *
 * 输入：宽表，第 1 列是分类（C1..C8，X 轴上会重复出现），其余每列一个指标（P1..P4）；
 *   同一个分类下的多行是**重复样本**：柱高取均值，误差棒按重复算，散点把每个重复点摊开。
 *
 * 版式：每个分类并排若干柱（一指标一色），柱顶各一根误差棒；组间留宽缝、组内留窄缝；
 *   Y 轴按「均值 + 误差」的最高点自动取整档；图例在顶部居中。
 *
 * 输出纯 SVG 字符串，导出即矢量。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '莫兰迪四色', colors: ['#5B8FC9', '#E8A33D', '#7FB069', '#C9707A', '#8E7CC3', '#4DB6AC'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#E07B39', '#5AA469', '#B5546A', '#7E6BAA', '#2F9E9E'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99'] },
    gray: { name: '灰阶', colors: ['#3A3F4B', '#6B7280', '#9AA1AC', '#C3C8D0', '#DDE0E5', '#8A8F99'] },
  };

  const DEFAULT_STYLE = {
    width: 780, height: 520,
    palette: 'original',
    colors: null,
    barRatio: 0.78,        /* 组内柱宽 / 单柱槽位 */
    groupGap: 0.34,        /* 组与组之间额外留白（相对单柱槽位） */
    /* 误差 */
    errMode: 'sd',         /* sd | se | ci | none */
    errColor: '#3A3F4B',
    errLine: 1.2,
    capRatio: 0.42,        /* 端帽半宽 / 柱宽 */
    /* 散点 */
    showPoints: true,
    pointR: 2.0,
    pointOpacity: 0.55,
    pointJitter: 0.62,     /* 抖动幅度 / 柱宽 */
    /* 轴 */
    yMax: null,
    yTicks: 5,
    axisColor: '#2B2F45',
    gridColor: '#E6EAF1',
    showGrid: true,
    axisSize: 10,
    yTitle: '',
    xTitle: '',
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    showValue: false,
    valueSize: 9,
    valueColor: '#3A4252',
    /* 图例 */
    showLegend: true,
    legendPos: 'top',      /* top | right | none */
    legendSize: 10,
    /* X 标签 */
    xLabelRotate: 0,
    xLabelSize: 10,
    whiteEdge: 0,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* ---------------- 统计 ---------------- */
  function mean(a) { return a.reduce((x, y) => x + y, 0) / a.length; }
  function sdOf(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) * (x - m), 0) / (a.length - 1));
  }
  /* 双尾 95% t 临界值（df 1..30 查表，>30 用 1.96） */
  const T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042];
  function t95(df) {
    if (df < 1) return 0;
    return df <= 30 ? T95[df - 1] : 1.96;
  }
  function errOf(rec, mode) {
    const n = rec.vals.length;
    if (mode === 'none' || n < 2) return 0;
    const sd = sdOf(rec.vals);
    if (mode === 'sd') return sd;
    const se = sd / Math.sqrt(n);
    if (mode === 'se') return se;
    return t95(n - 1) * se;      /* ci */
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 2) throw new Error('表头至少要两列：分类 + 一个指标');

    /* 指标列：表头非空，且从第 2 行起数字不比文字少 */
    const metricIdx = [];
    for (let c = 1; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) metricIdx.push(c);
    }
    if (!metricIdx.length) throw new Error('没认出数值列：除第 1 列外，至少要有一列是数字');

    const metrics = metricIdx.map((c) => head[c]);
    const order = [];
    const cellMap = {};
    let skipped = 0;

    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = metricIdx.map((c) => row[c]);
      if (vals.every((v) => v === '' || v == null)) { skipped++; continue; }
      if (!cellMap[name]) {
        cellMap[name] = {};
        metrics.forEach((m) => { cellMap[name][m] = []; });
        order.push(name);
      }
      vals.forEach((v, k) => {
        if (v === '' || v == null || !isNum(v)) return;
        cellMap[name][metrics[k]].push(+v);
      });
    }
    if (!order.length) throw new Error('没读到有效行：第 1 列要填分类名，其余列填数字');

    const groups = order.map((name) => ({
      name,
      cells: metrics.map((m) => {
        const vals = cellMap[name][m] || [];
        return {
          metric: m, vals, n: vals.length,
          mean: vals.length ? mean(vals) : 0,
          sd: sdOf(vals),
        };
      }),
    }));

    let nVals = 0;
    groups.forEach((g) => g.cells.forEach((c) => { nVals += c.n; }));

    return {
      metrics, groups, skipped,
      nGroups: groups.length,
      nMetrics: metrics.length,
      nVals,
      reps: Math.max.apply(null, groups.map((g) => Math.max.apply(null, g.cells.map((c) => c.n)))),
    };
  }

  /* ---------------- 取整 ---------------- */
  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
    return step * mag * Math.max(1, ticks);
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(280, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nGroups) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 上端：标题 + 图例 */
    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.7;
    }

    const legendOn = st.showLegend && st.legendPos !== 'none' && d.nMetrics > 0;
    let legendW = 0;
    if (legendOn && st.legendPos === 'right') {
      const longest = Math.max.apply(null, d.metrics.map((m) => String(m).length));
      legendW = Math.max(52, Math.min(160, 22 + longest * (+st.legendSize) * 0.62));
    }
    if (legendOn && st.legendPos === 'top') {
      const unit = (m) => String(m).length * (+st.legendSize) * 0.6 + (+st.legendSize) + 18;
      const total = d.metrics.reduce((a, m) => a + unit(m), 0);
      let lx = Math.max(6, (W - total) / 2);
      const ly = top + (+st.legendSize) + 2;
      d.metrics.forEach((m, i) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - (+st.legendSize) * 0.82) + '" width="' + (+st.legendSize)
          + '" height="' + (+st.legendSize) + '" rx="1.5" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(lx + (+st.legendSize) + 5) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(m) + '</text>');
        lx += unit(m);
      });
      top += (+st.legendSize) + 11;
    }

    /* 上界：均值 + 误差 的最高点，再留 8% 余量 */
    let peak = 0;
    d.groups.forEach((g) => g.cells.forEach((c) => {
      if (c.n) peak = Math.max(peak, c.mean + errOf(c, st.errMode));
    }));
    const yMax = isNum(st.yMax) && +st.yMax > 0 ? +st.yMax : niceMax(peak * 1.08, Math.max(2, +st.yTicks || 5));

    /* 左：Y 轴标题 + 刻度标签宽度 */
    const yTitleW = st.yTitle ? (+st.axisSize + 8) : 0;
    const labW = Math.max(24, String(n2(yMax)).length * (+st.axisSize) * 0.62);
    const L = 12 + yTitleW + labW + 8;
    const R = 12 + legendW;
    const B = (+st.axisSize) + (st.xTitle ? 20 : 6) + (+st.xLabelRotate ? 28 : 12);
    const plotTop = top + 6;
    const plotBot = H - B;
    const ph = Math.max(30, plotBot - plotTop);
    const pw = Math.max(60, W - L - R);

    const Y = (v) => plotBot - (Math.max(0, v) / yMax) * ph;

    /* 网格 + Y 刻度 */
    const ticks = Math.max(2, Math.min(10, +st.yTicks || 5));
    for (let k = 0; k <= ticks; k++) {
      const v = (yMax / ticks) * k;
      const yy = Y(v);
      if (st.showGrid && k > 0) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 7) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">'
        + (Math.abs(v - Math.round(v)) < 1e-9 ? Math.round(v) : n2(v)) + '</text>');
    }

    /* 槽位：一组 = nMetrics 根柱 + 组间留白 */
    const slotU = pw / (d.nGroups * (d.nMetrics + (+st.groupGap || 0)));
    const barW = Math.max(1.4, slotU * Math.max(0.3, Math.min(1, +st.barRatio || 0.78)));
    const groupW = slotU * (d.nMetrics + (+st.groupGap || 0));

    /* 坐标轴 */
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    const capH = Math.max(2.5, barW * (+st.capRatio || 0.42) / 2);

    d.groups.forEach((g, gi) => {
      const gx = L + groupW * gi + slotU * ((+st.groupGap || 0) / 2);
      g.cells.forEach((c, mi) => {
        if (!c.n) return;
        const cx = gx + slotU * (mi + 0.5);
        const yTop = Y(c.mean);
        const h = Math.max(0.6, plotBot - yTop);
        out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(yTop) + '" width="' + n2(barW) + '" height="'
          + n2(h) + '" fill="' + colorOf(mi) + '"'
          + (+st.whiteEdge > 0 ? ' stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge) + '"' : '')
          + '><title>' + esc(g.name) + ' · ' + esc(c.metric) + '：均值 ' + n2(c.mean).toFixed(2)
          + '（n=' + c.n + '，SD ' + n2(c.sd).toFixed(2) + '）</title></rect>');

        /* 误差棒 */
        const e = errOf(c, st.errMode);
        if (e > 0) {
          const y1 = Y(c.mean - e);
          const y2 = Y(c.mean + e);
          out.push('<line x1="' + n2(cx) + '" y1="' + n2(Math.min(plotBot, y1)) + '" x2="' + n2(cx) + '" y2="'
            + n2(Math.max(plotTop, y2)) + '" stroke="' + st.errColor + '" stroke-width="' + (+st.errLine) + '"/>');
          out.push('<line x1="' + n2(cx - capH) + '" y1="' + n2(y2) + '" x2="' + n2(cx + capH) + '" y2="' + n2(y2)
            + '" stroke="' + st.errColor + '" stroke-width="' + (+st.errLine) + '"/>');
        }

        /* 重复散点：按固定顺序抖动（不用随机数，导出结果每次一致） */
        if (st.showPoints && c.n > 1) {
          const jit = barW * Math.max(0.1, Math.min(1, +st.pointJitter || 0.62)) / 2;
          const step = c.n > 2 ? (jit * 2) / (c.n - 1) : 0;
          c.vals.forEach((v, k) => {
            const dx = c.n > 2 ? -jit + step * k : (k === 0 ? -jit * 0.5 : jit * 0.5);
            out.push('<circle cx="' + n2(cx + dx) + '" cy="' + n2(Y(v)) + '" r="' + (+st.pointR)
              + '" fill="#FFFFFF" fill-opacity="' + (+st.pointOpacity) + '" stroke="' + st.errColor
              + '" stroke-width="0.7"/>');
          });
        }

        if (st.showValue) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(yTop - 4) + '" font-size="' + st.valueSize + '" fill="'
            + st.valueColor + '" text-anchor="middle">' + n2(c.mean).toFixed(1) + '</text>');
        }
      });

      /* X 轴分类标签 */
      const lx = gx + slotU * d.nMetrics / 2;
      const ly = plotBot + (+st.axisSize) + 5;
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate) + ' ' + n2(lx) + ' ' + n2(ly) + ')">'
          + esc(g.name) + '</text>');
      } else {
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="middle">' + esc(g.name) + '</text>');
      }
    });

    if (st.xTitle) {
      out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(H - 5) + '" font-size="' + st.axisSize + '" fill="'
        + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 右侧竖排图例 */
    if (legendOn && st.legendPos === 'right') {
      const lh = Math.max(11, (+st.legendSize) + 4);
      const x0 = W - legendW + 6;
      d.metrics.forEach((m, i) => {
        const ly = plotTop + i * lh;
        out.push('<rect x="' + n2(x0) + '" y="' + n2(ly) + '" width="' + (+st.legendSize) + '" height="'
          + (+st.legendSize) + '" rx="1.5" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(x0 + (+st.legendSize) + 5) + '" y="' + n2(ly + (+st.legendSize) * 0.86)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(m) + '</text>');
      });
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, slotU, barW, groupW, yMax, ticks };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['category,metric,n,mean,sd,sem,ci95,values'];
    d.groups.forEach((g) => g.cells.forEach((c) => {
      const sem = c.n > 1 ? c.sd / Math.sqrt(c.n) : 0;
      rows.push([g.name, c.metric, c.n, c.mean.toFixed(4), c.sd.toFixed(4), sem.toFixed(4),
        (t95(c.n - 1) * sem).toFixed(4), c.vals.join('|')].join(','));
    }));
    return rows.join('\n');
  }

  root.MCB = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, errOf, sdOf, niceMax };
})(typeof window !== 'undefined' ? window : globalThis);
