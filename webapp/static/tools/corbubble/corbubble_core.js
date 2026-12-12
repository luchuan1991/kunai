/* 相关性气泡图：多组变量分别与一列固定变量的相关性（纯 SVG，无依赖）
 *
 * 与「相关性气泡矩阵」的区别：那张画所有变量两两之间的相关矩阵；这张只选一列做基准，
 * 把其余变量与它的相关画成一行气泡。适合「多个指标 vs 一个临床终点」这种一拖多的场景。
 *
 * 统计口径复用 corrheat_core.js 的 CH.compute（Pearson / Spearman / Kendall 三种系数
 * 与 p 值，缺失按 pairwise complete），所以本脚本必须排在该文件之后加载。
 *
 * 视觉编码：y = r，气泡面积 ∝ |r|，红正蓝负，p<alpha 画圆、否则画方。
 * 右侧三组图例：P-value（圆/方）、cor（红/蓝）、|cor|（面积梯度）。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'pearson', name: 'pearson 皮尔逊',
      note: '度量线性关系。要求近似正态、无强离群点；关系是曲线时 r 会低估甚至接近 0。' },
    { id: 'spearman', name: 'spearman 斯皮尔曼',
      note: '对秩次求 Pearson，度量单调关系。不要求正态、抗离群；平台卡片默认方法。' },
    { id: 'kendall', name: 'kendall 肯德尔',
      note: '基于一致对/不一致对的 tau-b，小样本更稳。p 为正态近似，极小 p 请用 R 复核。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial',
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: '', yTitle: 'cor',
    labelSize: 8, labelColor: '#333333',
    numSize: 7, numColor: '#5A5A5A', showValue: true,
    grid: true, gridColor: '#E3E3E3',
    angle: 0,
    yMin: -1.2, yMax: 1.2, yStep: 0.3,
    posColor: '#F5333F', negColor: '#3A8DF5',
    background: '#FFFFFF',
    showLegend: true, legendSize: 8,
    plotW: 430, plotH: 340,
    bubbleBase: 20, bubbleGain: 330, bubbleScale: 1,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function fmtR(v, d) {
    if (!isFinite(v)) return 'NA';
    const s = v.toFixed(Math.max(0, Math.min(6, Number(d) || 0)));
    return /^-0(\.0+)?$/.test(s) ? s.slice(1) : s;
  }
  function fmtTick(v) {
    const s = v.toFixed(3);
    return /^-?0\.0+$/.test(s) ? '0' : String(Number(s));
  }
  function areaOf(cor, st) {
    return (Number(st.bubbleBase) + Number(st.bubbleGain) * Math.abs(cor)) * Number(st.bubbleScale);
  }
  function radiusOf(cor, st) { return Math.sqrt(Math.max(1, areaOf(cor, st)) / Math.PI); }

  /* ------------------------------ 统计 ------------------------------ */
  /* 复用 CH.compute 得到完整对称矩阵，再取固定列所在的那一列（不含自己）。 */
  function compute(rows, method, fixed) {
    if (typeof CH === 'undefined' || typeof CH.compute !== 'function') {
      throw new Error('统计核心没有加载：本工具依赖 corrheat_core.js');
    }
    if (!rows || rows.length < 3) throw new Error('至少要有表头和 2 行观测');
    const base = CH.compute(rows, method);
    const names = base.names.map((s) => String(s).trim());
    const fi = names.indexOf(String(fixed == null ? '' : fixed).trim());
    if (fi < 0) throw new Error('固定列 "' + fixed + '" 不在数据表里');
    const items = names.map((name, i) => ({
      name, r: base.R[fi][i], p: base.P[fi][i], n: base.N[fi][i], fixed: i === fi,
    })).filter((x) => !x.fixed);
    if (!items.length) throw new Error('固定列之外至少还要有一列变量');
    return { names, fixed: names[fi], method, items, nObs: base.nObs, nVar: base.n };
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const items = (data && data.items) || [];
    const head = '<svg xmlns="http://www.w3.org/2000/svg"';
    if (!items.length) return head + ' width="240" height="80"><text x="12" y="42">无数据</text></svg>';

    const k = items.length;
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const left = 58;
    const right = st.showLegend ? 178 : 20;
    const top = titleH + 14;
    const bottom = 48 + (st.xTitle ? Number(st.labelSize) + 10 : 0);
    const plotW = Math.max(160, Number(st.plotW) || 430);
    const plotH = Math.max(160, Number(st.plotH) || 340);
    const W = Math.ceil(left + plotW + right);
    const H = Math.ceil(top + plotH + bottom);
    /* 输入框清空时 TK.bind 会写入 null；这里退回默认值，而不是让 Number(null)=0
     * 把坐标轴变成 [0,0] 再抛错。用户手动填反上下界才提示，属于明确的输入错误。 */
    const validNum = (v) => v != null && v !== '' && isFinite(Number(v));
    const yMin = validNum(st.yMin) ? Number(st.yMin) : DEFAULT_STYLE.yMin;
    const yMax = validNum(st.yMax) ? Number(st.yMax) : DEFAULT_STYLE.yMax;
    const yStep = validNum(st.yStep) && Number(st.yStep) > 0
      ? Number(st.yStep) : DEFAULT_STYLE.yStep;
    if (!(yMax > yMin)) throw new Error('Y 轴最大值必须大于最小值');
    const mapY = (v) => top + plotH - (v - yMin) / (yMax - yMin) * plotH;
    const xOf = (i) => left + plotW * (i + 0.5) / k;
    const alphaRaw = data && data.alpha;
    const alpha = alphaRaw != null && alphaRaw !== '' && isFinite(Number(alphaRaw))
      ? Number(alphaRaw) : 0.05;

    const p = [];
    p.push(head + ' width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');

    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(top - titleH + Number(st.titleSize))
        + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
        + esc(st.title) + '</text>');
    }

    /* 网格：水平刻度线 + 每个变量一条竖线 */
    if (st.grid) {
      for (let v = yMin; v <= yMax + yStep * 1e-6; v += yStep) {
        const y = r2(mapY(v));
        p.push('<line x1="' + left + '" y1="' + y + '" x2="' + (left + plotW) + '" y2="' + y
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
      for (let i = 0; i < k; i++) {
        const x = r2(xOf(i));
        p.push('<line x1="' + x + '" y1="' + top + '" x2="' + x + '" y2="' + (top + plotH)
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
    }

    /* 坐标框、刻度、标题 */
    p.push('<rect x="' + left + '" y="' + top + '" width="' + plotW + '" height="' + plotH
      + '" fill="none" stroke="#333333" stroke-width="0.9"/>');
    for (let v = yMin; v <= yMax + yStep * 1e-6; v += yStep) {
      p.push('<text x="' + (left - 8) + '" y="' + r2(mapY(v)) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="end" dominant-baseline="middle">' + esc(fmtTick(v)) + '</text>');
    }
    items.forEach((it, i) => {
      const x = r2(xOf(i)), y = top + plotH + 14;
      const rot = Number(st.angle) || 0;
      const tr = rot ? ' transform="rotate(' + rot + ' ' + x + ' ' + y + ')"' : '';
      p.push('<text x="' + x + '" y="' + y + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="' + (rot ? 'start' : 'middle') + '"' + tr + '>' + esc(it.name) + '</text>');
    });
    if (st.yTitle) {
      p.push('<text x="16" y="' + r2(top + plotH / 2) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="middle" transform="rotate(-90 16 ' + r2(top + plotH / 2) + ')">'
        + esc(st.yTitle) + '</text>');
    }
    if (st.xTitle) {
      p.push('<text x="' + r2(left + plotW / 2) + '" y="' + (H - 8) + '" font-family="'
        + esc(family(st.font)) + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }

    /* 气泡：p<alpha 圆，否则方；数值标注贴着气泡外缘 */
    items.forEach((it, i) => {
      if (!isFinite(it.r)) return;
      const cx = r2(xOf(i)), cy = r2(mapY(it.r));
      const rad = radiusOf(it.r, st);
      const col = it.r >= 0 ? st.posColor : st.negColor;
      const tip = it.name + ' vs ' + data.fixed + '：r = ' + it.r.toFixed(4)
        + '，p = ' + (isFinite(it.p) ? it.p.toPrecision(3) : 'NA')
        + '，n = ' + it.n + '，' + ((isFinite(it.p) && it.p < alpha) ? '显著' : '不显著');
      if (isFinite(it.p) && it.p < alpha) {
        p.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + r2(rad) + '" fill="' + esc(col)
          + '" stroke="' + esc(col) + '" stroke-width="0.5"><title>' + esc(tip) + '</title></circle>');
      } else {
        const side = r2(rad * 1.772);
        p.push('<rect x="' + r2(cx - side / 2) + '" y="' + r2(cy - side / 2) + '" width="' + side
          + '" height="' + side + '" fill="' + esc(col) + '" stroke="' + esc(col)
          + '" stroke-width="0.5"><title>' + esc(tip) + '</title></rect>');
      }
      if (st.showValue) {
        const above = it.r >= 0;
        let ly = above ? cy - rad - 3 : cy + rad + 3 + Number(st.numSize);
        ly = Math.max(top + Number(st.numSize), Math.min(top + plotH - 2, ly));
        p.push('<text x="' + cx + '" y="' + r2(ly) + '" font-family="' + esc(family(st.font))
          + '" font-size="' + st.numSize + '" fill="' + esc(st.numColor)
          + '" text-anchor="middle">' + esc(fmtR(it.r, 4)) + '</text>');
      }
    });

    /* 右侧三组图例 */
    if (st.showLegend) {
      const lx = left + plotW + 34;
      const tx = lx + 34;
      const fs = Number(st.legendSize);
      const f = ' font-family="' + esc(family(st.font)) + '" font-size="' + fs + '" fill="#333333"';
      const sf = plotH / 340;   // 图高改变时整组图例等比上下排布
      const Y = (v) => r2(top + v * sf);
      function legendText(y, txt) {
        p.push('<text x="' + tx + '" y="' + Y(y) + '"' + f + ' dominant-baseline="middle">'
          + esc(txt) + '</text>');
      }
      function legendCircle(y, r, fill, stroke) {
        p.push('<circle cx="' + lx + '" cy="' + Y(y) + '" r="' + r2(r) + '" fill="' + esc(fill)
          + '" stroke="' + esc(stroke) + '" stroke-width="0.9"/>');
      }
      function legendSquare(y, side) {
        p.push('<rect x="' + r2(lx - side / 2) + '" y="' + r2(Y(y) - side / 2) + '" width="'
          + r2(side) + '" height="' + r2(side) + '" fill="none" stroke="#333333" stroke-width="0.9"/>');
      }

      p.push('<text x="' + lx + '" y="' + Y(-2) + '"' + f + ' font-weight="600">P-value</text>');
      legendCircle(20, 7, 'none', '#333333'); legendText(20, 'Significant');
      legendSquare(43, 12); legendText(43, 'NoSignificant');

      p.push('<text x="' + lx + '" y="' + Y(80) + '"' + f + ' font-weight="600">cor</text>');
      legendCircle(104, 7, st.posColor, st.posColor); legendText(104, '+');
      legendCircle(128, 7, st.negColor, st.negColor); legendText(128, '\u2212');

      p.push('<text x="' + lx + '" y="' + Y(162) + '"' + f + ' font-weight="600">|cor|</text>');
      [0.2, 0.4, 0.6, 0.8].forEach((mag, i) => {
        const y = 190 + i * 30;
        legendCircle(y, radiusOf(mag, st), '#333333', '#333333');
        legendText(y, mag.toFixed(1));
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const a = Number(data.alpha != null ? data.alpha : 0.05);
    const lines = ['variable,fixed,method,r,p,n,significant'];
    data.items.forEach((it) => {
      lines.push([it.name, data.fixed, data.method,
        isFinite(it.r) ? it.r.toFixed(6) : '',
        isFinite(it.p) ? it.p.toExponential(4) : '',
        it.n, (isFinite(it.p) && it.p < a) ? 'yes' : 'no'].join(','));
    });
    return lines.join('\n');
  }

  root.CB = { METHODS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
