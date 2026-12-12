/* 极坐标气泡图 + 面积图内核（polar bubble + radial area）
 *
 * 两张同形宽表（地区 × 若干年/组）：
 *   面积表 → 每组一条闭合的平滑极坐标面积（填充半透明）
 *   气泡表 → 表中每个值画一个气泡，位置半径 = 值、大小也按值
 * 共用一根径向轴，网格圈与刻度按两表最大值取整。
 */
(function (root) {
  'use strict';

  const SERIES_COLORS = ['#7EDFBD', '#AEA1EE', '#9CC8E4', '#F5B26B', '#E98C8C', '#8FD1A8'];
  const BUBBLE_COLOR = '#C2B5F2';

  const PALETTES = {
    pastel: { name: '原图柔和色', colors: SERIES_COLORS, bubble: BUBBLE_COLOR },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B'],
      bubble: '#B0A8D8',
    },
    deep: {
      name: '深色',
      colors: ['#2E8B57', '#5B4FCF', '#2F7DB5', '#C4622D', '#8E44AD', '#16A085'],
      bubble: '#8E86C9',
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    areaAlpha: 0.34,
    innerHole: 0.20,   /* 中心留白（占半径比例）：原图中心是空的，网格线透过去 */
    areaWidth: 1.4,
    bubbleAlpha: 0.55,
    bubbleMinR: 2,
    bubbleMaxR: 16,
    showGrid: true,
    gridColor: '#DDDDDD',
    axisColor: '#8A8A8A',
    ticks: 0,            /* 0 = 自动取整齐档 */
    labelSize: 9,
    tickSize: 8.5,
    legend: true,
    legendSize: 9,
    palette: 'pastel',
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    scaleMode: 'each',   /* each = 面积/气泡各自归一（与原图一致）；shared = 都用两表最大值 */
    rmax: null,          /* 仅 shared 模式生效，留空 = 用两表最大值 */
    width: 900,
    height: 660,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  const fmtInt = (v) => {
    const n = Math.round(v);
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  };

  /* ---------------- 解析 ---------------- */
  function parseTable(rows, label) {
    if (!rows || rows.length < 2) throw new Error(label + '至少需要表头 + 1 行');
    const head = rows[0] || [];
    const cols = [];
    for (let j = 1; j < head.length; j++) {
      const h = head[j];
      if (h === null || h === undefined || String(h).trim() === '') continue;
      cols.push({ name: String(h).trim(), col: j });
    }
    if (!cols.length) throw new Error(label + '除第一列外至少要有 1 个数值列');
    const regions = [];
    const series = cols.map((c) => ({ name: c.name, vals: [] }));
    let skipped = 0, vmin = Infinity, vmax = -Infinity;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = cols.map((c) => {
        const raw = r[c.col];
        const v = raw === null || raw === undefined || raw === '' ? NaN : parseFloat(String(raw).replace(/,/g, ''));
        return isFinite(v) ? v : NaN;
      });
      if (vals.every((v) => isNaN(v))) { skipped++; continue; }
      regions.push(name);
      vals.forEach((v, k) => {
        series[k].vals.push(v);
        if (!isNaN(v)) { if (v < vmin) vmin = v; if (v > vmax) vmax = v; }
      });
    }
    if (!regions.length) throw new Error(label + '没有可用行');
    return { regions, series, vmin, vmax, skipped };
  }

  function parse(areaRows, bubbleRows) {
    const area = parseTable(areaRows, '面积表');
    const bubble = bubbleRows && bubbleRows.length > 1
      ? parseTable(bubbleRows, '气泡表')
      : { regions: [], series: [], vmin: NaN, vmax: NaN, skipped: 0 };
    return {
      area, bubble,
      regions: area.regions,
      nRegion: area.regions.length,
      nSeries: area.series.length,
      vmax: Math.max(isFinite(area.vmax) ? area.vmax : 0, isFinite(bubble.vmax) ? bubble.vmax : 0),
      vmin: Math.min(isFinite(area.vmin) ? area.vmin : 0, isFinite(bubble.vmin) ? bubble.vmin : 0),
      skipped: area.skipped + bubble.skipped,
    };
  }

  /* 整齐刻度：1/2/5 × 10^k，取 3~5 档 */
  function niceTicks(maxV) {
    if (!(maxV > 0)) return { ticks: [], rmax: 1 };
    const target = 4;
    const raw = maxV / target;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const step = mag * (f <= 1.5 ? 1 : f <= 3 ? 2 : f <= 7 ? 5 : 10);
    const ticks = [];
    for (let v = step; v <= maxV * 1.02 + 1e-9; v += step) ticks.push(v);
    const rmax = Math.max(maxV, ticks.length ? ticks[ticks.length - 1] : step);
    return { ticks, rmax, step };
  }

  /* 闭合平滑曲线：Catmull-Rom 转三次贝塞尔 */
  function smoothClosedPath(pts) {
    const n = pts.length;
    if (n < 3) return '';
    const at = (i) => pts[(i + n) % n];
    let d = 'M' + pts[0][0].toFixed(2) + ' ' + pts[0][1].toFixed(2);
    for (let i = 0; i < n; i++) {
      const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
      const c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = p1[1] + (p2[1] - p0[1]) / 6;
      const c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6;
      d += 'C' + c1x.toFixed(2) + ' ' + c1y.toFixed(2) + ' ' + c2x.toFixed(2) + ' ' + c2y.toFixed(2)
        + ' ' + p2[0].toFixed(2) + ' ' + p2[1].toFixed(2);
    }
    return d + 'Z';
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(480, Math.round(st.width));
    const H = Math.max(360, Math.round(st.height));
    const pal = PALETTES[st.palette] || PALETTES.pastel;

    const titleText = String(st.titleText || '').trim();
    const titleH = titleText ? st.titleSize + 12 : 0;
    const legendW = st.legend ? 104 : 0;
    const padL = 10, padR = 12;
    const availW = W - padL - padR - legendW;
    const availH = H - 12 - titleH;
    const cx = padL + availW / 2;
    const cy = 8 + titleH + availH / 2;
    const R = Math.min(availW, availH) / 2 * 0.80;

    const auto = (v) => v == null || v === '' || !isFinite(+v);
    const areaMax = data.area.vmax > 0 ? data.area.vmax : 1;
    const bubMax = data.bubble.vmax > 0 ? data.bubble.vmax : 1;
    const each = st.scaleMode !== 'shared';
    const sharedMax = auto(st.rmax) ? Math.max(areaMax, bubMax) : +st.rmax;
    /* 刻度只对应「面积层」：each 模式下气泡层是另一根看不见的轴（原图即如此） */
    const axisMax = each ? areaMax : sharedMax;
    const tickInfo = niceTicks(axisMax);
    const rmax = tickInfo.rmax;
    const ticks = (st.ticks > 0)
      ? Array.from({ length: Math.round(st.ticks) }, (_, i) => rmax * (i + 1) / Math.round(st.ticks))
      : tickInfo.ticks;
    const rOf = (v) => Math.max(0, Math.min(1.15, (isFinite(v) ? v : 0) / (rmax || 1))) * R;
    const rOfBubble = (v) => Math.max(0, Math.min(1.15, (isFinite(v) ? v : 0) / (each ? bubMax : rmax))) * R;

    const n = data.nRegion;
    const step = 360 / n;
    const angOf = (i) => (90 - (i + 0.5) * step) * Math.PI / 180;
    const pt = (i, v) => {
      const a = angOf(i), r = rOf(v);
      return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor + '" text-anchor="middle">'
        + esc(titleText) + '</text>');
    }

    /* 网格：同心圆 + 辐射线 */
    if (st.showGrid) {
      ticks.forEach((v) => {
        out.push('<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + rOf(v).toFixed(2)
          + '" fill="none" stroke="' + st.gridColor + '" stroke-width="0.9"/>');
      });
      for (let i = 0; i < n; i++) {
        const a = angOf(i);
        const x1 = cx + R * Math.cos(a), y1 = cy - R * Math.sin(a);
        out.push('<line x1="' + cx.toFixed(2) + '" y1="' + cy.toFixed(2) + '" x2="' + x1.toFixed(2)
          + '" y2="' + y1.toFixed(2) + '" stroke="' + st.gridColor + '" stroke-width="0.7"/>');
      }
    }

    /* 面积（先画，压在气泡下面）：外边界是数据曲线，内边界是中心留白圆，
     * 用 evenodd 让中间那块不被填充 —— 原图就是这样，网格线能透过去。 */
    const holeR = R * Math.max(0, Math.min(0.6, st.innerHole));
    const ringPath = (pts) => {
      const outer = smoothClosedPath(pts);
      if (holeR <= 0.5) return { d: outer, even: false };
      const N = 64;
      let inner = '';
      for (let k = 0; k < N; k++) {
        const a2 = (k / N) * Math.PI * 2;
        const x = cx + holeR * Math.cos(a2), y = cy + holeR * Math.sin(a2);
        inner += (k === 0 ? 'M' : 'L') + x.toFixed(2) + ' ' + y.toFixed(2);
      }
      return { d: outer + inner + 'Z', even: true };
    };
    data.area.series.forEach((s, si) => {
      const pts = s.vals.map((v, i) => pt(i, v));
      const color = pal.colors[si % pal.colors.length];
      const rp = ringPath(pts);
      out.push('<path d="' + rp.d + '" fill="' + color + '" fill-opacity="' + st.areaAlpha
        + (rp.even ? '" fill-rule="evenodd' : '')
        + '" stroke="' + color + '" stroke-width="' + st.areaWidth + '" stroke-linejoin="round"/>');
      /* 顶点小圆点（原图沿面积边界有一串同色小点） */
      pts.forEach((p) => {
        out.push('<circle cx="' + p[0].toFixed(2) + '" cy="' + p[1].toFixed(2) + '" r="2.1" fill="'
          + color + '" fill-opacity="0.85"/>');
      });
    });

    /* 气泡 */
    let bMin = Infinity, bMax = -Infinity;
    data.bubble.series.forEach((s) => s.vals.forEach((v) => {
      if (!isNaN(v)) { if (v < bMin) bMin = v; if (v > bMax) bMax = v; }
    }));
    if (!isFinite(bMin)) { bMin = 0; bMax = 1; }
    const spanB = (bMax - bMin) || 1;
    const rAt = (v) => st.bubbleMinR + (st.bubbleMaxR - st.bubbleMinR) * Math.sqrt(Math.max(0, (v - bMin) / spanB));
    const ptB = (i, v) => {
      const a = angOf(i), r = rOfBubble(v);
      return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
    };
    data.bubble.series.forEach((s, si) => {
      s.vals.forEach((v, i) => {
        if (isNaN(v)) return;
        const p = ptB(i, v);
        out.push('<circle cx="' + p[0].toFixed(2) + '" cy="' + p[1].toFixed(2) + '" r="' + rAt(v).toFixed(2)
          + '" fill="' + pal.bubble + '" fill-opacity="' + st.bubbleAlpha + '" stroke="'
          + pal.bubble + '" stroke-opacity="0.85" stroke-width="0.7"/>');
      });
    });

    /* 外圈 + 刻度短线 + 地区标签 */
    out.push('<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + R.toFixed(2)
      + '" fill="none" stroke="' + st.axisColor + '" stroke-width="1"/>');
    data.regions.forEach((name, i) => {
      const a = angOf(i);
      const ca = Math.cos(a), sa = Math.sin(a);
      out.push('<line x1="' + (cx + R * ca).toFixed(2) + '" y1="' + (cy - R * sa).toFixed(2)
        + '" x2="' + (cx + (R + 5) * ca).toFixed(2) + '" y2="' + (cy - (R + 5) * sa).toFixed(2)
        + '" stroke="' + st.axisColor + '" stroke-width="0.9"/>');
      const lx = cx + (R + 12) * ca, ly = cy - (R + 12) * sa;
      const anchor = Math.abs(ca) < 0.25 ? 'middle' : (ca > 0 ? 'start' : 'end');
      out.push('<text x="' + lx.toFixed(2) + '" y="' + (ly + st.labelSize * 0.34).toFixed(2)
        + '" font-size="' + st.labelSize + '" fill="#2B2F45" text-anchor="' + anchor + '">'
        + esc(name) + '</text>');
    });

    /* 径向刻度值：沿正上方那条线标（原图如此） */
    ticks.forEach((v) => {
      out.push('<text x="' + (cx + 5).toFixed(2) + '" y="' + (cy - rOf(v) + st.tickSize * 0.34).toFixed(2)
        + '" font-size="' + st.tickSize + '" fill="#6B7280">' + fmtInt(v) + '</text>');
    });

    /* 图例：气泡尺寸 + 分组颜色 */
    if (st.legend) {
      const lx = cx + R + 26;
      let ly = cy - 70;
      if (data.bubble.series.length) {
        out.push('<text x="' + lx.toFixed(2) + '" y="' + ly.toFixed(2) + '" font-size="'
          + (st.legendSize + 1) + '" font-weight="600" fill="#2B2F45">size</text>');
        ly += 18;
        [bMin, (bMin + bMax) / 2, bMax].forEach((v) => {
          const r = rAt(v);
          out.push('<circle cx="' + (lx + 14).toFixed(2) + '" cy="' + ly.toFixed(2) + '" r="' + r.toFixed(2)
            + '" fill="#ffffff" stroke="#9A9A9A" stroke-width="0.8"/>');
          out.push('<text x="' + (lx + 34).toFixed(2) + '" y="' + (ly + st.legendSize * 0.34).toFixed(2)
            + '" font-size="' + st.legendSize + '" fill="#2B2F45">'
            + (Math.abs(v) >= 100 ? fmtInt(v) : (Math.round(v * 10) / 10).toString()) + '</text>');
          ly += st.bubbleMaxR * 2 + 8;
        });
      }
      ly += 6;
      out.push('<text x="' + lx.toFixed(2) + '" y="' + ly.toFixed(2) + '" font-size="'
        + (st.legendSize + 1) + '" font-weight="600" fill="#2B2F45">group</text>');
      ly += 16;
      data.area.series.forEach((s, si) => {
        out.push('<rect x="' + (lx + 4).toFixed(2) + '" y="' + (ly - 5).toFixed(2) + '" width="9" height="9" fill="'
          + pal.colors[si % pal.colors.length] + '"/>');
        out.push('<text x="' + (lx + 18).toFixed(2) + '" y="' + (ly + st.legendSize * 0.3).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#2B2F45">' + esc(s.name) + '</text>');
        ly += st.legendSize * 1.6 + 4;
      });
    }

    out.push('</svg>');
    data.rmaxUsed = rmax;
    data.areaMaxUsed = areaMax;
    data.bubbleMaxUsed = bubMax;
    data.scaleMode = each ? 'each' : 'shared';
    data.rUsed = R;
    data.bubbleRange = [bMin, bMax];
    data.bubbleR = [st.bubbleMinR, st.bubbleMaxR];
    return out.join('');
  }

  function toCsv(data) {
    const head = ['地区'].concat(data.area.series.map((s) => s.name));
    const lines = [head.join(',')];
    data.regions.forEach((r, i) => {
      lines.push([r].concat(data.area.series.map((s) => (isNaN(s.vals[i]) ? '' : s.vals[i]))).join(','));
    });
    return lines.join('\n');
  }

  root.PBH = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, render, toCsv, niceTicks, smoothClosedPath, fmtInt,
  };
})(typeof window !== 'undefined' ? window : this);
