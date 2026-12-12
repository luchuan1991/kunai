/* 面积图内核（overlapping area chart）
 *
 * 形态（对齐平台卡片）：
 *   多系列面积从基线 0 起填、**半透明叠加**（不是堆叠），后画的盖前面的；
 *   四周闭合的矩形边框、无网格；左 y 轴（Value）、下 x 轴（Group）带轴标题；
 *   右侧竖排图例（色块 + 名称，无边框）。
 *
 * 口径（从平台截图反推）：
 *   单层色观测值 a=#F5C7AF、b=#ADB3AC、c=#A49288，图例色块为 #E87437 / #808A7F / #683325 / #51DDD0。
 *   图例色块比单层面积深，说明图例不是同一透明度的取样；且各系列反推出的 alpha 并不一致
 *   （a≈0.41、b≈0.65、c≈0.55）。这里统一取 **alpha 0.55 + 基色 = 图例色**，
 *   单层观感与截图接近，重叠处自然变深。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    /* 原图配色：四个图例色块逐块采样 */
    original: {
      name: '原图配色',
      colors: ['#E87437', '#808A7F', '#683325', '#51DDD0', '#4C72B0', '#DD8452', '#55A868', '#C44E52'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '柔和四色',
      colors: ['#E39C6E', '#8FA396', '#7B4A38', '#5CD3C6'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],           /* 逐系列覆盖色 */
    fillAlpha: 0.5,       /* 折中值：实测平台各系列 alpha 并不一致（a≈0.42/b≈0.65/c≈0.55），
                             * 单一 alpha 只能取中间，重叠处的加深效果与截图一致 */
    lineWidth: 0,         /* 面积边界描边宽度，0 = 不描 */
    grid: false,
    gridColor: '#E8E8E8',
    frame: true,          /* 四周闭合边框（原图有） */
    frameColor: '#333333',
    frameWidth: 1,
    baseline: 0,          /* 填充基线 */
    yHeadroom: 1,      /* 1 = 不留额外余量（整齐刻度本身就会留一点）；>1 才加 */
    tickSize: 10,
    tickColor: '#333333',
    tickLen: 4,
    xlab: 'Group',
    ylab: 'Value',
    axisSize: 11,
    xLabel: true,
    yLabel: true,
    legend: true,
    legendSize: 10,
    legendKeyW: 22,
    legendKeyH: 14,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 820,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10);
  }
  function fmtTick(v, step) {
    const dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    const s = v.toFixed(Math.min(6, dec));
    return s.indexOf('.') >= 0 ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
  }

  /* 宽表：第一列 x 标签，其余每列一个系列 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));
    if (!rows.length) return { cats: [], series: [], nSeries: 0, nCat: 0, vmax: 0, vmin: 0, skipped: 0, empty: true };

    const head = rows[0] || [];
    const hasHead = head.length >= 2 && !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows;
    const nCol = Math.max(...rows.map((r) => r.length));

    const cats = [];
    const series = [];
    let skipped = 0;
    for (let j = 1; j < nCol; j++) {
      series.push({
        name: hasHead ? (String(head[j] == null ? '' : head[j]).trim() || ('S' + j)) : 'S' + j,
        vals: [],
      });
    }
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      cats.push(nm);
      series.forEach((s, k) => s.vals.push(isNum(r[k + 1]) ? +r[k + 1] : NaN));
    });

    let vmax = 0;
    let vmin = 0;
    series.forEach((s) => s.vals.forEach((v) => {
      if (!isFinite(v)) return;
      if (v > vmax) vmax = v;
      if (v < vmin) vmin = v;
    }));

    return { cats, series, nSeries: series.length, nCat: cats.length, vmax, vmin, skipped, empty: !cats.length || !series.length };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(240, +st.height || 520);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    const n = data.nCat;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第一列 x 标签，其余每列一个系列）</text></svg>');
      return out.join('');
    }

    /* y 轴范围：从基线到数据最大值向上取整 */
    const base = isFinite(+st.baseline) ? +st.baseline : 0;
    const hr = isFinite(+st.yHeadroom) && +st.yHeadroom >= 1 ? +st.yHeadroom : 1;
    const top0 = Math.max(base + 1e-9, data.vmax * hr);
    const step = niceStep(top0 - base, 5);
    const yMax = Math.ceil((top0 - base) / step - 1e-9) * step + base;
    const ticks = [];
    for (let v = base; v <= yMax + 1e-9; v += step) ticks.push(+v.toFixed(10));

    let top = 16;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const pad = 12;
    const yTitleW = st.ylab ? st.axisSize * 1.9 : 0;
    const xTitleH = st.xlab ? st.axisSize * 2.2 : 0;
    const legendW = st.legend
      ? Math.max(...data.series.map((s) => String(s.name).length)) * st.legendSize * 0.62
        + (+st.legendKeyW || 22) + 18 : 0;

    const left = pad + yTitleW + 34;
    const right = pad + legendW;
    const topPad = top + pad + 6;
    const botPad = pad + 22 + xTitleH;

    const plotW = Math.max(40, W - left - right);
    const plotH = Math.max(40, H - topPad - botPad);
    const baseY = topPad + plotH;
    const py = (v) => baseY - ((v - base) / (yMax - base)) * plotH;
    const px = (i) => left + (n > 1 ? (i / (n - 1)) * plotW : plotW / 2);

    /* 网格（默认关） */
    if (st.grid) {
      ticks.forEach((v) => {
        out.push('<line x1="' + left + '" y1="' + py(v).toFixed(2) + '" x2="' + (left + plotW).toFixed(2)
          + '" y2="' + py(v).toFixed(2) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      });
    }

    /* 面积：按系列顺序画（后面的盖前面的），半透明叠加 */
    data.series.forEach((s, si) => {
      const ov = Array.isArray(st.colors) && st.colors[si] ? st.colors[si] : '';
      const color = ov || pal.colors[si % pal.colors.length];
      let seg = [];
      const segs = [];
      s.vals.forEach((v, i) => {
        if (isFinite(v)) seg.push([i, v]);
        else if (seg.length) { segs.push(seg); seg = []; }
      });
      if (seg.length) segs.push(seg);

      segs.forEach((pts) => {
        if (!pts.length) return;
        const b = py(base);
        const d = ['M' + px(pts[0][0]).toFixed(2) + ' ' + b.toFixed(2)]
          .concat(pts.map((q) => 'L' + px(q[0]).toFixed(2) + ' ' + py(q[1]).toFixed(2)))
          .concat(['L' + px(pts[pts.length - 1][0]).toFixed(2) + ' ' + b.toFixed(2), 'Z']).join(' ');
        const stroke = (+st.lineWidth > 0)
          ? ' stroke="' + color + '" stroke-width="' + st.lineWidth + '" stroke-linejoin="round"' : '';
        out.push('<path d="' + d + '" fill="' + color + '" fill-opacity="'
          + Math.max(0, Math.min(1, +st.fillAlpha)) + '"' + stroke + '/>');
      });
    });

    /* 边框 */
    if (st.frame) {
      out.push('<rect x="' + left + '" y="' + topPad + '" width="' + plotW.toFixed(2) + '" height="' + plotH.toFixed(2)
        + '" fill="none" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
    } else {
      out.push('<line x1="' + left + '" y1="' + topPad + '" x2="' + left + '" y2="' + baseY
        + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
      out.push('<line x1="' + left + '" y1="' + baseY + '" x2="' + (left + plotW).toFixed(2) + '" y2="' + baseY
        + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
    }

    /* y 刻度 + 标签 */
    ticks.forEach((v) => {
      const y = py(v);
      out.push('<line x1="' + (left - st.tickLen) + '" y1="' + y.toFixed(2) + '" x2="' + left + '" y2="' + y.toFixed(2)
        + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
      if (st.yLabel) {
        out.push('<text x="' + (left - st.tickLen - 4) + '" y="' + (y + st.tickSize * 0.35).toFixed(2)
          + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="end">'
          + fmtTick(v, step) + '</text>');
      }
    });
    /* x 刻度 + 标签 */
    for (let i = 0; i < n; i++) {
      const x = px(i);
      out.push('<line x1="' + x.toFixed(2) + '" y1="' + baseY + '" x2="' + x.toFixed(2) + '" y2="' + (baseY + st.tickLen)
        + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
      if (st.xLabel) {
        out.push('<text x="' + x.toFixed(2) + '" y="' + (baseY + st.tickLen + st.tickSize + 3).toFixed(2)
          + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="middle">'
          + esc(data.cats[i]) + '</text>');
      }
    }

    /* 轴标题 */
    if (st.xlab) {
      out.push('<text x="' + (left + plotW / 2).toFixed(2) + '" y="' + (H - pad - 4).toFixed(2)
        + '" font-size="' + st.axisSize + '" fill="#222222" text-anchor="middle">' + esc(st.xlab) + '</text>');
    }
    if (st.ylab) {
      const cy = topPad + plotH / 2;
      out.push('<text x="' + (pad + st.axisSize).toFixed(2) + '" y="' + cy.toFixed(2) + '" font-size="'
        + st.axisSize + '" fill="#222222" text-anchor="middle" transform="rotate(-90 '
        + (pad + st.axisSize).toFixed(2) + ' ' + cy.toFixed(2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 图例：右侧竖排，色块 + 名称 */
    if (st.legend) {
      const kw = +st.legendKeyW || 22;
      const kh = +st.legendKeyH || 14;
      const itemH = kh + st.legendSize * 0.85;
      const totalH = data.series.length * itemH;
      let ly = topPad + Math.max(0, (plotH - totalH) / 2);
      const lx = W - pad - legendW + 6;
      data.series.forEach((s, si) => {
        const ov = Array.isArray(st.colors) && st.colors[si] ? st.colors[si] : '';
        const color = ov || pal.colors[si % pal.colors.length];
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + ly.toFixed(2) + '" width="' + kw + '" height="' + kh
          + '" fill="' + color + '"/>');
        out.push('<text x="' + (lx + kw + 8).toFixed(2) + '" y="' + (ly + kh / 2 + st.legendSize * 0.36).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#222222">' + esc(s.name) + '</text>');
        ly += itemH;
      });
    }

    out.push('</svg>');
    data.yMax = yMax;
    data.yStep = step;
    data.ticks = ticks;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['name'].concat(data.series.map((s) => s.name)).join(',')];
    data.cats.forEach((c, i) => {
      lines.push([c].concat(data.series.map((s) => (isFinite(s.vals[i]) ? s.vals[i] : ''))).join(','));
    });
    return lines.join('\n');
  }

  root.ARO = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceStep };
})(typeof window !== 'undefined' ? window : this);
