/* 同比偏差图（composite deviation / YoY deviation）
 *
 * 三段共用一根横轴，纵轴切成三层：
 *   底层 —— 并列柱，A、B 两组原始值（柱体互相叠压，B 半透明压在 A 上）
 *   中层 —— 差值柱，B−A，正绿负红，零线居中
 *   顶层 —— 棒棒糖，圆点 + 竖茎，标签写 (B−A)/A 的百分比
 *
 * 版式（对齐平台原卡片「同比偏差图」）
 * ------------------------------------
 *   实测截图 1690×808（页面 DPR 1.56），换算到设计稿 980×640：
 *   绘图区 x 74~858（宽 784，8 类目 → 间距 98）；三条横线 y 109 / 278 / 581。
 *   底层柱宽 36、两柱中心相距 20（重叠 16），A 灰 #959595、B 青 #71b0a8 且 alpha 0.8
 *   —— 重叠处变深就是半透明叠出来的，不是另行配色。
 *   底层纵轴 0~50 步长 10（4.05px/单位）；中层零线 453、±26 占 56.5px；顶层零线 284、±26 占 58px。
 *   轴线与两条零线都是 1px #939498，只有左、下两条轴线，无网格、无边框。
 *
 * 关于顶层圆点的纵向位置
 * ------------------------------------
 *   原卡片的圆点位置并不按百分比排：125.00% 的圆点比 108.33% 更靠近零线。
 *   但 8 个点全部满足「圆心到零线距离 = |B−A| × 2.23」，误差在 1px 内。
 *   也就是说——圆点画的是差值、标签写的是百分比。默认按原卡片（差值定位），
 *   需要「位置也按百分比」时把 posBy 改成 'pct'。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  const DW = 980, DH = 640;        /* 设计稿尺寸 */
  const PL = 74, PR = 858;         /* 绘图区左右（宽 784） */
  const PW = PR - PL;
  const Y_TOP = 109;               /* 顶层零线 */
  const Y_MID = 278;               /* 中层零线 */
  const Y_BOT = 581;               /* 底层横轴 */
  const PAN_H = 202.5;             /* 底层 0~满量程的高度 */
  const HALF_MID = 56.5;           /* 中层零线到极值 */
  const HALF_TOP = 58;             /* 顶层零线到极值 */

  const DEFAULT_STYLE = {
    width: DW, height: DH, bg: '#ffffff',
    /* 底层并列柱 */
    barRatio: 0.367,               /* 柱宽 / 类目间距，原卡片 36/98 */
    dodgeRatio: 0.204,             /* 两柱中心距 / 类目间距，原卡片 20/98 */
    aColor: '#959595', aStroke: '#3d3d3d', aAlpha: 1,
    bColor: '#71b0a8', bStroke: '#3c514d', bAlpha: 0.8,
    strokeW: 1,
    /* 中层差值柱 */
    diffBarRatio: 0.347,           /* 原卡片 34/98 */
    posColor: '#00b04d', posStroke: '#053d10',
    negColor: '#b80701', negStroke: '#320909',
    /* 顶层棒棒糖 */
    dotR: 7, stemW: 1, stemColor: '#878787',
    dotPosColor: '#33c071', dotPosStroke: '#1d3b29',
    dotNegColor: '#c73935', dotNegStroke: '#421512',
    /* 文字 */
    font: 'Arial', baseSize: 15.5, tickColor: '#1a1a1a', tickWeight: '700',
    xSize: 16,
    valOn: true, valColor: '#3f3f3f', valSize: 15.5,
    pctOn: true, pctColor: '#5b5c5d', pctSize: 16.5, pctDec: 2,
    titleOn: false, title: '', titleSize: 17, titleColor: '#1a1a1a', titleBold: true,
    /* 轴 */
    yMin: '', yMax: '', yStep: '',
    axisColor: '#939498', axisW: 1,
    yTickLen: 4, xTickLen: 5, xTickColor: '#b0b1b6',
    xLabelOn: true, lineColor: '#939497',
    /* 图例 */
    legendOn: true, legendSize: 15, legendColor: '#333333',
    legendX: 886, legendY: 286, legendGap: 18, legendBox: 15,
    /* 顶层定位依据：'diff' 原卡片（按 B−A）/ 'pct' 按百分比 */
    posBy: 'diff',
    /* 面板高度（可在设置里微调，用于挤一挤或松一松） */
    midHalf: HALF_MID, topHalf: HALF_TOP,
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Helvetica Neue", "Microsoft YaHei", sans-serif'; }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '').replace(/\s/g, '').replace(/[%％]$/, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    return parseFloat(s);
  }
  function fmt(v, dec) {
    if (v == null || !isFinite(v)) return '';
    const d = dec == null ? 0 : dec;
    if (d === 0) return String(Math.round(v));
    return v.toFixed(d);
  }
  /* 百分比：86.36% —— 原卡片固定两位小数，负号保留 */
  function pctText(v, dec) {
    if (v == null || !isFinite(v)) return '—';
    return v.toFixed(dec == null ? 2 : dec) + '%';
  }
  function n1(v) { return (Math.round(v * 10) / 10).toFixed(1); }

  function T(x, y, txt, o) {
    o = o || {};
    return '<text x="' + n1(x) + '" y="' + n1(y) + '"'
      + ' font-family="' + fam(o.font || 'Arial') + '"'
      + ' font-size="' + (o.size || 15) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + (o.fill || '#1a1a1a') + '"'
      + ' text-anchor="' + (o.anchor || 'middle') + '"'
      + (o.opacity ? ' opacity="' + o.opacity + '"' : '')
      + '>' + esc(txt) + '</text>';
  }

  /* ---------------- 数据 ---------------- */
  /* 两种排布：
   *   宽表（原卡片）：第 1 行是横轴维度，第 2、3 行是两组数值，首格写组名
   *   长表：3 列「维度 / A / B」，一行一个维度
   */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表格是空的');
    const clean = rows.filter((r) => r && r.length);
    if (clean.length < 2) throw new Error('至少要有表头 + 两行数据');

    let head = '', names = [], aName = '', bName = '', aVals = [], bVals = [];

    const wide = clean.length === 3 || (clean[0].length > 3 && clean.length <= 4);
    if (wide) {
      const h = clean[0] || [];
      head = String(h[0] == null ? '' : h[0]);
      const r1 = clean[1] || [], r2 = clean[2] || [];
      aName = String(r1[0] == null ? '' : r1[0]).trim() || 'A';
      bName = String(r2[0] == null ? '' : r2[0]).trim() || 'B';
      const n = Math.max(h.length, r1.length, r2.length);
      for (let i = 1; i < n; i++) {
        const av = num(r1[i]), bv = num(r2[i]);
        if (av == null || bv == null) continue;         /* 有一格不是数就整列跳过 */
        const nm = String(h[i] == null ? '' : h[i]).trim() || String(i);
        names.push(nm); aVals.push(av); bVals.push(bv);
      }
    } else {
      const h = clean[0] || [];
      head = String(h[0] == null ? '' : h[0]);
      aName = String(h[1] == null ? '' : h[1]).trim() || 'A';
      bName = String(h[2] == null ? '' : h[2]).trim() || 'B';
      for (let i = 1; i < clean.length; i++) {
        const r = clean[i];
        const av = num(r[1]), bv = num(r[2]);
        if (av == null || bv == null) continue;
        names.push(String(r[0] == null ? '' : r[0]).trim() || String(i));
        aVals.push(av); bVals.push(bv);
      }
    }
    if (!names.length) throw new Error('没找到成对的数值：需要「维度 + A + B」这样的两列数');
    return { head: head, names: names, aName: aName, bName: bName, a: aVals, b: bVals, n: names.length };
  }

  function build(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const groups = d.names.map((nm, i) => {
      const a = d.a[i], b = d.b[i];
      const diff = b - a;
      const pct = a === 0 ? null : diff / a * 100;
      return { name: nm, a: a, b: b, diff: diff, pct: pct };
    });
    let maxAbs = 0, maxAbsPct = 0, maxVal = 0;
    groups.forEach((g) => {
      maxAbs = Math.max(maxAbs, Math.abs(g.diff));
      maxVal = Math.max(maxVal, g.a, g.b);
      if (g.pct != null) maxAbsPct = Math.max(maxAbsPct, Math.abs(g.pct));
    });
    return {
      n: groups.length, groups: groups,
      aName: d.aName, bName: d.bName, head: d.head,
      maxAbs: maxAbs, maxAbsPct: maxAbsPct, maxVal: maxVal,
      posBy: s.posBy === 'pct' ? 'pct' : 'diff',
    };
  }

  /* Y 轴：0 起，约 5 档 */
  function axisOf(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    let hi = d.maxVal;
    if (hi <= 0) hi = 1;
    const manMin = s.yMin === '' || s.yMin == null ? null : +s.yMin;
    const manMax = s.yMax === '' || s.yMax == null ? null : +s.yMax;
    const manStep = s.yStep === '' || s.yStep == null ? null : +s.yStep;
    if (isFinite(manMax) && manMax != null) hi = manMax;
    let step;
    if (isFinite(manStep) && manStep > 0) {
      step = manStep;
    } else {
      const raw = hi / 5;
      const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
      const norm = raw / mag;
      step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    }
    let max = Math.ceil(hi / step - 1e-9) * step;
    if (max <= 0) max = step;
    const min = isFinite(manMin) && manMin != null ? manMin : 0;
    const n = Math.max(1, Math.round((max - min) / step));
    return { min: min, max: max, step: step, n: n };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = +s.width || DW, H = +s.height || DH;
    const fs = +s.baseSize || 15.5;
    const ax = axisOf(d, s);
    const n = d.n;
    const pitch = PW / n;
    const cx = (i) => PL + pitch * (i + 0.5);

    const bw = Math.max(2, pitch * Math.max(0.05, Math.min(0.9, +s.barRatio || 0.367)));
    const dod = pitch * Math.max(0, Math.min(0.9, +s.dodgeRatio || 0.204));
    const dbw = Math.max(2, pitch * Math.max(0.05, Math.min(0.9, +s.diffBarRatio || 0.347)));
    const stemW = Math.max(0.4, +s.stemW || 1);
    const dotR = Math.max(2, +s.dotR || 7);

    const yOfBot = (v) => Y_BOT - (v - ax.min) / ((ax.max - ax.min) || 1) * PAN_H;
    /* 中层 / 顶层：量程各自撑满固定的半幅，极值贴着边界 */
    const halfMid = Math.max(10, +s.midHalf || HALF_MID);
    const halfTop = Math.max(10, +s.topHalf || HALF_TOP);
    const kMid = halfMid / (d.maxAbs || 1);
    const topBase = d.posBy === 'pct' ? (d.maxAbsPct || 1) : (d.maxAbs || 1);
    const kTop = halfTop / topBase;
    const yOfMid = (v) => Y_MID - v * kMid;
    const topVal = (g) => (d.posBy === 'pct' ? (g.pct == null ? 0 : g.pct) : g.diff);
    const yOfTop = (g) => Y_TOP - topVal(g) * kTop;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + DW + ' ' + DH + '">');
    out.push('<rect x="0" y="0" width="' + DW + '" height="' + DH + '" fill="' + s.bg + '"/>');

    /* ---------- 底层：并列柱 ----------
     * A 先画、B 后画；B 带透明度，重叠段自然变深，与原卡片同一套叠法 */
    let g = '<g stroke-width="' + (+s.strokeW || 1) + '">';
    for (let i = 0; i < n; i++) {
      const gr = d.groups[i];
      const x = cx(i) - dod / 2 - bw / 2;
      const yTop = yOfBot(gr.a);
      const h = Y_BOT - yTop;
      if (Math.abs(h) < 0.3) continue;
      g += '<rect x="' + n1(x) + '" y="' + n1(yTop) + '" width="' + n1(bw) + '" height="' + n1(h)
        + '" fill="' + s.aColor + '" fill-opacity="' + (+s.aAlpha || 1) + '" stroke="' + s.aStroke + '"/>';
    }
    for (let i = 0; i < n; i++) {
      const gr = d.groups[i];
      const x = cx(i) + dod / 2 - bw / 2;
      const yTop = yOfBot(gr.b);
      const h = Y_BOT - yTop;
      if (Math.abs(h) < 0.3) continue;
      g += '<rect x="' + n1(x) + '" y="' + n1(yTop) + '" width="' + n1(bw) + '" height="' + n1(h)
        + '" fill="' + s.bColor + '" fill-opacity="' + (+s.bAlpha || 1) + '" stroke="' + s.bStroke + '"/>';
    }
    out.push(g + '</g>');

    /* 底层数值：每根柱顶端外侧各写一个，A 在左、B 在右 */
    if (s.valOn) {
      const bl = [];
      for (let i = 0; i < n; i++) {
        const gr = d.groups[i];
        bl.push(T(cx(i) - dod / 2, yOfBot(gr.a) - 9, fmt(gr.a, 0), {
          font: s.font, size: +s.valSize || fs, weight: s.tickWeight, fill: s.valColor,
        }));
        bl.push(T(cx(i) + dod / 2, yOfBot(gr.b) - 9, fmt(gr.b, 0), {
          font: s.font, size: +s.valSize || fs, weight: s.tickWeight, fill: s.valColor,
        }));
      }
      out.push(bl.join(''));
    }

    /* ---------- 底层坐标轴 ---------- */
    const axisC = s.axisColor, aw = +s.axisW || 1;
    out.push('<g stroke="' + axisC + '" stroke-width="' + aw + '">');
    out.push('<line x1="' + PL + '" y1="' + Y_BOT + '" x2="' + PR + '" y2="' + Y_BOT + '"/>');
    out.push('<line x1="' + PL + '" y1="' + Y_BOT + '" x2="' + PL + '" y2="' + n1(yOfBot(ax.max)) + '"/>');
    out.push('</g>');

    /* Y 刻度：短线朝内（右侧），数字右对齐在轴左 12px */
    let yt = '<g stroke="' + axisC + '" stroke-width="' + aw + '">';
    const yl = [];
    for (let i = 0; i <= ax.n; i++) {
      const v = ax.min + i * ax.step;
      const Y = yOfBot(v);
      yt += '<line x1="' + PL + '" y1="' + n1(Y) + '" x2="' + n1(PL + (+s.yTickLen || 4)) + '" y2="' + n1(Y) + '"/>';
      yl.push(T(PL - 13, Y + fs * 0.35, fmt(v, Math.abs(ax.step - Math.round(ax.step)) < 1e-9 ? 0 : 1), {
        font: s.font, size: fs, weight: s.tickWeight, fill: s.tickColor, anchor: 'end',
      }));
    }
    out.push(yt + '</g>');
    out.push(yl.join(''));

    /* X 刻度短线 + 类目名 */
    if (s.xLabelOn) {
      let xt = '<g stroke="' + s.xTickColor + '" stroke-width="' + aw + '">';
      const xl = [];
      for (let i = 0; i < n; i++) {
        const X = cx(i);
        xt += '<line x1="' + n1(X) + '" y1="' + Y_BOT + '" x2="' + n1(X) + '" y2="' + n1(Y_BOT + (+s.xTickLen || 5)) + '"/>';
        xl.push(T(X, Y_BOT + 24, d.groups[i].name, {
          font: s.font, size: +s.xSize || fs, weight: s.tickWeight, fill: s.tickColor,
        }));
      }
      out.push(xt + '</g>');
      out.push(xl.join(''));
    }

    /* ---------- 中层：差值柱 ---------- */
    if (s.lineColor) {
      out.push('<line x1="' + PL + '" y1="' + Y_MID + '" x2="' + PR + '" y2="' + Y_MID
        + '" stroke="' + s.lineColor + '" stroke-width="' + aw + '"/>');
    }
    let mg = '<g stroke-width="' + (+s.strokeW || 1) + '">';
    const mlab = [];
    for (let i = 0; i < n; i++) {
      const gr = d.groups[i];
      const v = gr.diff;
      const y = yOfMid(v);
      const h = Math.abs(y - Y_MID);
      const x = cx(i) - dbw / 2;
      const pos = v >= 0;
      if (h >= 0.4) {
        mg += '<rect x="' + n1(x) + '" y="' + n1(Math.min(y, Y_MID)) + '" width="' + n1(dbw)
          + '" height="' + n1(h) + '" fill="' + (pos ? s.posColor : s.negColor)
          + '" stroke="' + (pos ? s.posStroke : s.negStroke) + '"/>';
      }
      if (s.valOn) {
        const ty = pos ? (Math.min(y, Y_MID) - 9) : (Math.max(y, Y_MID) + 9 + fs * 0.85);
        mlab.push(T(cx(i), ty, fmt(v, 0), {
          font: s.font, size: +s.valSize || fs, weight: s.tickWeight, fill: s.valColor,
        }));
      }
    }
    out.push(mg + '</g>');
    out.push(mlab.join(''));

    /* ---------- 顶层：棒棒糖 ---------- */
    if (s.lineColor) {
      out.push('<line x1="' + PL + '" y1="' + Y_TOP + '" x2="' + PR + '" y2="' + Y_TOP
        + '" stroke="' + s.lineColor + '" stroke-width="' + aw + '"/>');
    }
    let lg = '<g stroke="' + s.stemColor + '" stroke-width="' + stemW + '">';
    const dots = [], plab = [];
    for (let i = 0; i < n; i++) {
      const gr = d.groups[i];
      const y = yOfTop(gr);
      if (Math.abs(y - Y_TOP) > 0.6) {
        lg += '<line x1="' + n1(cx(i)) + '" y1="' + Y_TOP + '" x2="' + n1(cx(i)) + '" y2="' + n1(y) + '"/>';
      }
      const pos = topVal(gr) >= 0;
      dots.push('<circle cx="' + n1(cx(i)) + '" cy="' + n1(y) + '" r="' + dotR
        + '" fill="' + (pos ? s.dotPosColor : s.dotNegColor)
        + '" stroke="' + (pos ? s.dotPosStroke : s.dotNegStroke) + '" stroke-width="1"/>');
      if (s.pctOn) {
        const ty = pos ? (y - dotR - 7) : (y + dotR + 8.5 + (+s.pctSize || 16.5) * 0.78);
        plab.push(T(cx(i), ty, pctText(gr.pct, +s.pctDec), {
          font: s.font, size: +s.pctSize || 16.5, weight: s.tickWeight, fill: s.pctColor,
        }));
      }
    }
    out.push(lg + '</g>');
    out.push(dots.join(''));
    out.push(plab.join(''));

    /* ---------- 图例：绘图区右侧外，两行方块 ---------- */
    if (s.legendOn) {
      const lx = +s.legendX || (PR + 28);
      const ly = +s.legendY || (Y_MID - 62);
      const gap = +s.legendGap || 18;
      const box = +s.legendBox || 15;
      const lsz = +s.legendSize || 15;
      const items = [{ c: s.aColor, o: +s.aAlpha || 1, t: d.aName }, { c: s.bColor, o: +s.bAlpha || 1, t: d.bName }];
      let gl = '<g>';
      items.forEach((it, i) => {
        const y = ly + gap * i;
        gl += '<rect x="' + n1(lx) + '" y="' + n1(y) + '" width="' + box + '" height="' + box
          + '" fill="' + it.c + '" fill-opacity="' + it.o + '" stroke="' + (i ? s.bStroke : s.aStroke)
          + '" stroke-width="0.8"/>';
        gl += T(lx + box + 6, y + box - 3, it.t, {
          font: s.font, size: lsz, weight: s.tickWeight, fill: s.legendColor, anchor: 'start',
        });
      });
      out.push(gl + '</g>');
    }

    /* ---------- 标题 ---------- */
    if (s.titleOn && s.title) {
      out.push(T((PL + PR) / 2, 30, s.title, {
        font: s.font, size: +s.titleSize || 17, weight: s.titleBold ? '700' : '400', fill: s.titleColor,
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const lines = ['维度,' + d.aName + ',' + d.bName + ',差值(B-A),相对偏差(%)'];
    d.groups.forEach((g) => {
      lines.push([g.name, g.a, g.b, g.diff, g.pct == null ? '' : g.pct.toFixed(2)].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.YOY = {
    DW: DW, DH: DH,
    parseRows: parseRows, build: build, axisOf: axisOf, render: render, toCsv: toCsv,
    fmt: fmt, pctText: pctText, esc: esc,
    DEFAULT_STYLE: DEFAULT_STYLE,
  };
})(window);
