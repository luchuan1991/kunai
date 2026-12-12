/* K-means 聚类：肘部图 + 散点图 + 聚类结果表
 *
 * 三张图都只吃 core 算好的一份结果，换配色、改字号不重算。
 * 散点图的椭圆是 χ² 口径的置信椭圆（默认 95%），不是 ±1SD 十字、也不是凸包：
 * 凸包在簇边缘有离群点时会拉成一个奇怪的多边形，读者会误读成"簇的形状"。
 */
(function (root) {
  'use strict';

  const C = {
    ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5', axis: '#c9d0dd', grid: '#eef1f7',
    line: '#8C5A3C', point: '#E8963C', ref: '#b9c1cd',
  };

  /* 簇配色：沿用 factoextra/ggplot 的观感（与文献里的图一眼能对上） */
  const PAL = ['#E49444', '#8E7CC3', '#D65FA0', '#5B8FF9', '#3BA272', '#E05C5C',
    '#9A7B4F', '#4FB3D9', '#B5A642', '#7E6BC4'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function famOf(f) {
    const m = {
      Arial: 'Arial, Helvetica, sans-serif',
      Times: "'Times New Roman', Times, serif",
      Georgia: 'Georgia, serif',
      SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
      'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
    };
    return m[f] || m.Arial;
  }

  function textW(s, size) {
    let w = 0;
    const str = String(s == null ? '' : s);
    for (let i = 0; i < str.length; i++) w += str.charCodeAt(i) > 0x2e80 ? size : size * 0.56;
    return w;
  }

  function fmt(v, d) {
    if (!isFinite(v)) return '—';
    const s = Math.abs(v) >= 1000 ? v.toFixed(0) : (+v).toFixed(d == null ? 2 : d);
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  function tx(x, y, s, o) {
    const op = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '" font-size="'
      + (op.size || 10) + '" fill="' + (op.fill || C.ink) + '"'
      + (op.anchor ? ' text-anchor="' + op.anchor + '"' : '')
      + (op.weight ? ' font-weight="' + op.weight + '"' : '')
      + (op.rotate ? ' transform="rotate(' + op.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + ' font-family="' + (op.font || famOf()) + '"'
      + '>' + esc(s) + '</text>';
  }

  function ticksIn(lo, hi, count) {
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) return [lo];
    const raw = (hi - lo) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function head(W, H, st, font, defTitle) {
    const out = [];
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (st.bg || '#ffffff') + '"/>');
    const ts = +(st.titleSize || 15);
    let top = 16;
    if (st.title) {
      out.push(tx(W / 2, top + ts * 0.85, st.title, {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink, weight: st.titleBold === false ? '' : '600', font,
      }));
      top += ts + 10;
    } else if (defTitle) {
      out.push(tx(W / 2, top + ts * 0.85, defTitle, {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink, weight: '600', font,
      }));
      top += ts + 10;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 9, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute, font }));
      top += 18;
    }
    return { out, top };
  }

  function wrap(W, H, out) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 '
      + W + ' ' + H + '" font-family="' + famOf() + '">' + out.join('') + '</svg>';
  }

  /* ============================ 图1：肘部图 ============================ */
  function elbowFig(res, st0) {
    const st = st0 || {};
    const W = Math.max(420, Math.round(+st.width || 700));
    const H = Math.max(320, Math.round(+st.height || 500));
    const font = famOf(st.font);
    const h = head(W, H, st, font, 'Optimal number of clusters');
    const out = h.out;

    const pts = res.elbow.points;
    const axisSize = +(st.axisSize || 10.5);
    const leftW = Math.max(58, textW('Total Within Sum of Square', axisSize) * 0.62 + 26);
    /* 底部要放三行：刻度、轴标题、脚注。只留 40px 时三行会压在一起 */
    const bottom = axisSize + 54;
    const x0 = leftW, y0 = h.top + 16;
    const plotW = W - leftW - 26;
    const plotH = H - y0 - bottom;

    const ymax = Math.max.apply(null, pts.map((o) => o.wss)) * 1.06 || 1;
    const xmin = 1, xmax = Math.max(2, pts[pts.length - 1].k);
    const sx = (k) => x0 + ((k - xmin) / (xmax - xmin || 1)) * plotW;
    const sy = (v) => y0 + plotH - (v / ymax) * plotH;

    /* 网格与 y 轴刻度 */
    const yt = ticksIn(0, ymax, 5);
    const yd = tickDec(yt);
    yt.forEach((v) => {
      out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(x0 - 8, sy(v) + 3.4, v.toFixed(yd), {
        size: axisSize, anchor: 'end', fill: C.mute, font,
      }));
    });

    /* 建议 k 的参考线画在曲线下面 */
    const kSug = res.elbow.suggest;
    if (st.showSuggest !== false && kSug >= xmin && kSug <= xmax) {
      out.push('<line x1="' + sx(kSug).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(kSug).toFixed(1)
        + '" y2="' + (y0 + plotH) + '" stroke="' + C.ref + '" stroke-dasharray="5 4"/>');
      out.push(tx(sx(kSug), y0 - 3, '肘部 k = ' + kSug, {
        size: 10, anchor: kSug >= xmax - 0.5 ? 'end' : 'middle', fill: C.ink2, font, weight: '600',
      }));
    }

    /* 曲线 + 点 */
    const d = pts.map((o, i) => (i ? 'L' : 'M') + sx(o.k).toFixed(1) + ' ' + sy(o.wss).toFixed(1)).join(' ');
    out.push('<path d="' + d + '" fill="none" stroke="' + (st.lineColor || C.line)
      + '" stroke-width="' + (+st.lineWidth || 1.5) + '" stroke-linejoin="round"/>');
    pts.forEach((o) => {
      const isK = o.k === res.k;
      out.push('<circle cx="' + sx(o.k).toFixed(1) + '" cy="' + sy(o.wss).toFixed(1) + '" r="'
        + (isK ? 4.4 : 3.2) + '" fill="' + (st.pointColor || C.point) + '" stroke="'
        + (isK ? C.ink : '#ffffff') + '" stroke-width="' + (isK ? 1.4 : 0.9) + '">'
        + '<title>' + esc('k=' + o.k + '：WSS ' + o.wss.toFixed(3) + '，R² ' + (o.r2 * 100).toFixed(1) + '%')
        + '</title></circle>');
    });

    /* 坐标轴 */
    out.push('<line x1="' + x0 + '" y1="' + (y0 + plotH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + plotH)
      + '" stroke="' + C.axis + '"/>');
    const stepK = xmax - xmin > 12 ? 2 : 1;
    for (let k = xmin; k <= xmax; k += stepK) {
      out.push('<line x1="' + sx(k).toFixed(1) + '" y1="' + (y0 + plotH) + '" x2="' + sx(k).toFixed(1)
        + '" y2="' + (y0 + plotH + 4) + '" stroke="' + C.axis + '"/>');
      out.push(tx(sx(k), y0 + plotH + axisSize + 6, String(k), {
        size: axisSize, anchor: 'middle', fill: C.mute, font,
      }));
    }
    out.push(tx(x0 + plotW / 2, y0 + plotH + axisSize + 26, st.xLabel || 'Number of clusters k', {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));
    out.push('<text transform="translate(' + (axisSize + 4) + ',' + (y0 + plotH / 2).toFixed(1)
      + ') rotate(-90)" font-size="' + (axisSize + 0.5) + '" fill="' + C.ink2
      + '" text-anchor="middle" font-family="' + font + '">'
      + esc(st.yLabel || 'Total Within Sum of Square') + '</text>');

    if (st.showNote !== false) {
      out.push(tx(x0, H - 4, '点越小说明簇越紧凑；拐点之后再加 k 的回报骤减（当前 k=' + res.k
        + '，WSS=' + fmt(res.wss, 2) + '，解释 ' + (res.r2 * 100).toFixed(1) + '% 的总变异）', {
        size: 9, fill: C.mute, font,
      }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 图2：散点图 ============================ */
  function ellipsePath(el, x0, yBottom, xlo, ylo, scaleX, scaleY) {
    /* 参数方程取 96 个点再连成闭合路径：直接写 <ellipse> 无法表达旋转 + 两轴不同尺度，
     * 必须逐点算到像素坐标。
     * 注意这里一定要减 xlo / ylo：只乘 scale 会把整簇椭圆平移到画布外
     * （点用 sx/sy 映射、椭圆用另一套变换，两套不一致时会看起来"椭圆跑到别处去了"）。 */
    const N = 96;
    const cos = Math.cos(el.ang), sin = Math.sin(el.ang);
    const parts = [];
    for (let i = 0; i <= N; i++) {
      const t = (i / N) * Math.PI * 2;
      const u = el.rx * Math.cos(t), v = el.ry * Math.sin(t);
      const px = x0 + (el.cx + u * cos - v * sin - xlo) * scaleX;
      const py = yBottom - (el.cy + u * sin + v * cos - ylo) * scaleY;
      parts.push((i ? 'L' : 'M') + px.toFixed(1) + ' ' + py.toFixed(1));
    }
    return parts.join(' ') + ' Z';
  }

  function scatterFig(res, st0) {
    const st = st0 || {};
    const W = Math.max(460, Math.round(+st.width || 760));
    const H = Math.max(340, Math.round(+st.height || 560));
    const font = famOf(st.font);
    const h = head(W, H, st, font, res.projKind === 'pca' ? 'Cluster plot (PCA)' : 'Cluster plot');
    const out = h.out;

    const axisSize = +(st.axisSize || 10.5);
    const showLegend = st.showLegend !== false;
    const legendW = showLegend ? Math.min(168, Math.max(96, 26 + Math.max.apply(null,
      res.clusters.map((c) => textW('Cluster ' + c.id + ' (n=' + c.n + ')', 10)))) + 10) : 12;
    const leftW = 52, rightW = legendW + 14;
    /* 底部三行：刻度、轴标题、脚注。留 34px 时轴标题会和脚注压在同一行 */
    const bottom = axisSize + 52;
    const top = h.top + 10;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const x0 = leftW, y0 = top;

    /* 范围：点 + 椭圆都要在内，否则椭圆会被裁掉一半 */
    let xlo = Infinity, xhi = -Infinity, ylo = Infinity, yhi = -Infinity;
    for (let i = 0; i < res.n; i++) {
      xlo = Math.min(xlo, res.xs[i]); xhi = Math.max(xhi, res.xs[i]);
      ylo = Math.min(ylo, res.ys[i]); yhi = Math.max(yhi, res.ys[i]);
    }
    res.clusters.forEach((c) => {
      const e = c.ellipse;
      if (!e) return;
      const r = Math.max(e.rx, e.ry);
      xlo = Math.min(xlo, e.cx - r); xhi = Math.max(xhi, e.cx + r);
      ylo = Math.min(ylo, e.cy - r); yhi = Math.max(yhi, e.cy + r);
    });
    const padX = (xhi - xlo) * 0.06 || 1, padY = (yhi - ylo) * 0.06 || 1;
    xlo -= padX; xhi += padX; ylo -= padY; yhi += padY;

    const sx = (v) => x0 + ((v - xlo) / (xhi - xlo || 1)) * plotW;
    const sy = (v) => y0 + plotH - ((v - ylo) / (yhi - ylo || 1)) * plotH;
    const scaleX = plotW / (xhi - xlo || 1);
    const scaleY = plotH / (yhi - ylo || 1);

    /* 网格 */
    const xt = ticksIn(xlo, xhi, 5), yt = ticksIn(ylo, yhi, 4);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1)
        + '" y2="' + (y0 + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), y0 + plotH + axisSize + 6, v.toFixed(xd), {
        size: axisSize, anchor: 'middle', fill: C.mute, font,
      }));
    });
    yt.forEach((v) => {
      out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(x0 - 8, sy(v) + 3.4, v.toFixed(yd), {
        size: axisSize, anchor: 'end', fill: C.mute, font,
      }));
    });

    const colors = res.clusters.map((c, i) => (st.colors && st.colors[i]) || PAL[i % PAL.length]);

    /* 椭圆先画：垫在点下面，点才不会被半透明填充糊住 */
    if (st.showEllipse !== false) {
      res.clusters.forEach((c, i) => {
        if (!c.ellipse) return;
        out.push('<path d="' + ellipsePath(c.ellipse, x0, y0 + plotH, xlo, ylo, scaleX, scaleY)
          + '" fill="' + colors[i] + '" fill-opacity="0.16" stroke="' + colors[i]
          + '" stroke-opacity="0.62" stroke-width="1.1"/>');
      });
    }

    /* 点 */
    const r = +(st.pointSize || 2.9);
    res.clusters.forEach((c, i) => {
      c.idx.forEach((idx) => {
        out.push('<circle cx="' + sx(res.xs[idx]).toFixed(1) + '" cy="' + sy(res.ys[idx]).toFixed(1)
          + '" r="' + r + '" fill="' + colors[i] + '" fill-opacity="0.86">'
          + '<title>' + esc(res.ids[idx] + '（Cluster ' + c.id + (res.names ? '）' : '')) + '</title></circle>');
      });
    });

    /* 样本名：默认关（50 个州全标会糊），打开后只标密度低的方向 */
    if (st.showLabels) {
      res.clusters.forEach((c, i) => {
        c.idx.forEach((idx) => {
          out.push(tx(sx(res.xs[idx]) + 4, sy(res.ys[idx]) - 4, res.ids[idx], {
            size: 8, fill: colors[i], font,
          }));
        });
      });
    }

    /* 质心 */
    if (st.showCentroid !== false) {
      res.clusters.forEach((c, i) => {
        const px = sx(c.cx2), py = sy(c.cy2);
        out.push('<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="4.6" fill="'
          + colors[i] + '" stroke="#ffffff" stroke-width="1.4"/>');
        out.push('<path d="M' + (px - 2.1).toFixed(1) + ' ' + py.toFixed(1) + 'h4.2M' + px.toFixed(1) + ' '
          + (py - 2.1).toFixed(1) + 'v4.2" stroke="#ffffff" stroke-width="1.1"/>');
      });
    }

    /* 坐标轴与标题 */
    out.push('<line x1="' + x0 + '" y1="' + (y0 + plotH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(x0 + plotW / 2, y0 + plotH + axisSize + 24, st.xLabel || res.axisX, {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));
    out.push('<text transform="translate(' + (axisSize + 4) + ',' + (y0 + plotH / 2).toFixed(1)
      + ') rotate(-90)" font-size="' + (axisSize + 0.5) + '" fill="' + C.ink2
      + '" text-anchor="middle" font-family="' + font + '">'
      + esc(st.yLabel || res.axisY) + '</text>');

    /* 图例：色块 + 簇号 + 样本数 */
    if (showLegend) {
      const gx = W - legendW + 4;
      let gy = y0 + 4;
      res.clusters.forEach((c, i) => {
        out.push('<rect x="' + gx + '" y="' + (gy - 7) + '" width="10" height="10" rx="2" fill="'
          + colors[i] + '" fill-opacity="0.85"/>');
        out.push(tx(gx + 15, gy + 2, 'Cluster ' + c.id + ' (n=' + c.n + ')', {
          size: 10, fill: st.legendColor || C.ink, font,
        }));
        gy += 16;
      });
    }
    if (st.showNote !== false) {
      out.push(tx(x0, H - 6, '点 = 样本；' + (st.showEllipse === false ? '' : res.level * 100
        + '% 置信椭圆（χ² 口径）；') + '十字 = 簇中心', { size: 9, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 表：聚类结果 ============================ */
  /* 画布高度按行数算：固定 520 在 50 行时会把表格拉出画布底部。 */
  function tableFig(res, st0) {
    const st = st0 || {};
    const W = Math.max(420, Math.round(+st.width || 620));
    const font = famOf(st.font);
    const fs = +(st.valueSize || 10.5);
    const rowH = fs + 7;

    /* 行太多时截断：这张表是给人核对分组的，不是数据备份，超过 60 行没人看 */
    const cap = 60;
    const nRow = Math.min(res.n, cap);
    const more = res.n > cap ? res.n - cap : 0;

    const headH = (+(st.titleSize || 15) + 10) + (st.subtitle ? 18 : 0);
    const H = Math.round(Math.max(300, 40 + headH + (rowH + 3) + nRow * rowH + 40));
    const h = head(W, H, st, font, 'Cluster assignment');
    const out = h.out;

    const x0 = 16, y0 = h.top + 8;
    const colW = [W * 0.40, W * 0.20, W * 0.20, W * 0.14];
    const totalW = colW.reduce((a, b) => a + b, 0);

    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + totalW + '" height="' + (rowH + 3)
      + '" fill="#f2f5fa"/>');
    out.push(tx(x0 + 8, y0 + rowH - 2, '样本', { size: fs - 0.5, fill: C.ink, weight: '600', font }));
    out.push(tx(x0 + colW[0] + colW[1] - 8, y0 + rowH - 2,
      res.projKind === 'pca' ? 'PC1' : res.names[0], {
        size: fs - 0.5, fill: C.ink, weight: '600', anchor: 'end', font,
      }));
    out.push(tx(x0 + colW[0] + colW[1] + colW[2] - 8, y0 + rowH - 2,
      res.projKind === 'pca' ? 'PC2' : res.names[1], {
        size: fs - 0.5, fill: C.ink, weight: '600', anchor: 'end', font,
      }));
    out.push(tx(x0 + totalW - 8, y0 + rowH - 2, '簇', {
      size: fs - 0.5, fill: C.ink, weight: '600', anchor: 'end', font,
    }));

    const colors = res.clusters.map((c, i) => (st.colors && st.colors[i]) || PAL[i % PAL.length]);
    for (let k = 0; k < nRow; k++) {
      const y = y0 + rowH + 3 + k * rowH;
      if (k % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y.toFixed(1) + '" width="' + totalW + '" height="' + rowH
          + '" fill="#fafbfd"/>');
      }
      out.push(tx(x0 + 8, y + rowH - 3, res.ids[k], { size: fs, fill: C.ink, font }));
      out.push(tx(x0 + colW[0] + colW[1] - 8, y + rowH - 3, res.xs[k].toFixed(2), {
        size: fs, fill: C.ink2, anchor: 'end', font,
      }));
      out.push(tx(x0 + colW[0] + colW[1] + colW[2] - 8, y + rowH - 3, res.ys[k].toFixed(2), {
        size: fs, fill: C.ink2, anchor: 'end', font,
      }));
      const ci = res.asg[k];
      out.push('<circle cx="' + (x0 + totalW - 22) + '" cy="' + (y + rowH / 2 - 3) + '" r="4" fill="'
        + (colors[ci] || C.mute) + '"/>');
      out.push(tx(x0 + totalW - 8, y + rowH - 3, String(ci + 1), {
        size: fs, fill: C.ink, anchor: 'end', font, weight: '600',
      }));
    }

    const endY = y0 + rowH + 3 + nRow * rowH;
    if (more) {
      out.push(tx(x0 + 8, endY + rowH - 4, '⋯ 另有 ' + more + ' 行未显示（完整清单请导出 CSV）', {
        size: fs - 0.5, fill: C.mute, font,
      }));
    }
    if (st.showNote !== false) {
      out.push(tx(x0 + 8, H - 6, '共 ' + res.n + ' 个样本，k=' + res.k + '；簇号按大小排（1 = 最大簇）', {
        size: 9, fill: C.mute, font,
      }));
    }
    return wrap(W, H, out);
  }

  root.KMEANSF = { elbowFig, scatterFig, tableFig, PAL, fmt, esc };
}(typeof window !== 'undefined' ? window : globalThis));
