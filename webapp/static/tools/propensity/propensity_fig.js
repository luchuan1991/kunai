/* 倾向性匹配出图：左侧 love plot（匹配前后绝对标准化差异）+ 右侧平衡表
 * 纯 SVG，依赖 propensity_core.js 的计算结果。 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760, height: 600,
    font: 'Arial', fontSize: 9,
    beforeColor: '#111111', afterColor: '#111111',
    gridColor: '#E3E3E3', lineColor: '#333333',
    tableBg: '#FFFFFF', bg: '#FFFFFF',
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'Absolute Standardized Mean Difference',
    labelSize: 9, legendSize: 9,
  };
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function fmt(v) {
    if (!isFinite(v)) return 'NA';
    if (v === 0) return '0.00';
    const dec = Math.max(0, 2 - Math.floor(Math.log10(Math.abs(v))));
    return v.toFixed(dec);
  }
  function shortLabel(s) {
    return String(s).replace(/^age 1$/, 'age').replace(/^race_/, '');
  }

  function fig(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!res || !res.balance || !res.balance.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(700, Number(st.width) || 1080);
    const H = Math.max(400, Number(st.height) || 620);
    const titleH = st.title ? Number(st.titleSize) + 14 : 0;
    const leftW = Math.round(W * 0.38);
    const rightX = leftW + 24;
    const rightW = W - rightX - 16;
    const top = titleH + 26;
    const bottom = 56;
    const plotH = H - top - bottom;
    const fs = Number(st.fontSize) || 9;
    const rows = res.balance;
    const rowH = plotH / rows.length;
    const maxA = Math.max(2.5, Math.max.apply(null,
      rows.map((r) => Math.max(r.before.asmd, r.after.asmd))) * 1.06);
    const plotL = 86, plotR = leftW - 18;
    const mapX = (v) => plotL + v / maxA * (plotR - plotL);

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg) + '"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* ---- 左：love plot ---- */
    for (let g = 0; g <= maxA + 1e-9; g += 0.5) {
      const x = r2(mapX(g));
      p.push('<line x1="' + x + '" y1="' + top + '" x2="' + x + '" y2="' + (top + plotH)
        + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8" stroke-dasharray="3 3"/>');
      p.push('<text x="' + x + '" y="' + (top + plotH + 15) + '" font-size="' + fs
        + '" fill="#333333" text-anchor="middle">' + esc(g.toFixed(1)) + '</text>');
    }
    p.push('<line x1="' + r2(mapX(0)) + '" y1="' + top + '" x2="' + r2(mapX(0))
      + '" y2="' + (top + plotH) + '" stroke="#888888" stroke-width="0.8"/>');
    p.push('<line x1="' + plotL + '" y1="' + (top + plotH) + '" x2="' + plotR
      + '" y2="' + (top + plotH) + '" stroke="' + esc(st.lineColor) + '" stroke-width="0.9"/>');
    rows.forEach((r, i) => {
      const y = r2(top + (i + 0.5) * rowH);
      p.push('<text x="' + (plotL - 8) + '" y="' + r2(y + fs * 0.35) + '" font-size="'
        + st.labelSize + '" fill="#222222" text-anchor="end">' + esc(shortLabel(r.label)) + '</text>');
      p.push('<circle cx="' + r2(mapX(r.before.asmd)) + '" cy="' + y + '" r="3.6" fill="'
        + esc(st.beforeColor) + '"><title>' + esc(r.label + ' 匹配前 ASMD = ' + r.before.asmd.toFixed(4))
        + '</title></circle>');
      p.push('<circle cx="' + r2(mapX(r.after.asmd)) + '" cy="' + y + '" r="3.6" fill="#FFFFFF" stroke="'
        + esc(st.afterColor) + '" stroke-width="1.2"><title>'
        + esc(r.label + ' 匹配后 ASMD = ' + r.after.asmd.toFixed(4)) + '</title></circle>');
    });
    if (st.xTitle) {
      p.push('<text x="' + r2((plotL + plotR) / 2) + '" y="' + (H - 10)
        + '" font-size="' + fs + '" fill="#333333" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    /* 图例：实心 = 匹配前，空心 = 匹配后 */
    const lx = plotL, ly = top - 12;
    p.push('<circle cx="' + lx + '" cy="' + ly + '" r="3.4" fill="' + esc(st.beforeColor) + '"/>');
    p.push('<text x="' + (lx + 8) + '" y="' + r2(ly + 3) + '" font-size="' + st.legendSize
      + '" fill="#333333">Before</text>');
    p.push('<circle cx="' + (lx + 68) + '" cy="' + ly + '" r="3.4" fill="#FFFFFF" stroke="'
      + esc(st.afterColor) + '" stroke-width="1.2"/>');
    p.push('<text x="' + (lx + 76) + '" y="' + r2(ly + 3) + '" font-size="' + st.legendSize
      + '" fill="#333333">After</text>');

    /* ---- 右：平衡表（三线表） ---- */
    const tx0 = rightX, tx1 = W - 18;
    const yTop = top + 4;
    const lineCount = rows.length * 3;
    const bodyH = Math.min(plotH - 20, lineCount * 17);
    const yHead = yTop + 30;
    const yBot = yTop + bodyH;
    p.push('<rect x="' + tx0 + '" y="' + yTop + '" width="' + (tx1 - tx0)
      + '" height="' + (yBot - yTop) + '" fill="' + esc(st.tableBg) + '"/>');
    p.push('<line x1="' + tx0 + '" y1="' + yTop + '" x2="' + tx1 + '" y2="' + yTop
      + '" stroke="black" stroke-width="1.3"/>');
    p.push('<line x1="' + tx0 + '" y1="' + yHead + '" x2="' + tx1 + '" y2="' + yHead
      + '" stroke="black" stroke-width="0.7"/>');
    p.push('<line x1="' + tx0 + '" y1="' + yBot + '" x2="' + tx1 + '" y2="' + yBot
      + '" stroke="black" stroke-width="1.3"/>');
    /* 四个数值列：Before-T / Before-C / After-T / After-C，避免把两组值塞进一格 */
    const cw = (tx1 - tx0);
    const cVar = tx0 + 6;
    /* 0.25 时「Median [Min, Max]」标签会和第一列数值粘在一起，
     * 变量列至少要给到 0.30（按 760 宽画布实测） */
    const cBT = tx0 + cw * 0.30, cBC = tx0 + cw * 0.45,
      cAT = tx0 + cw * 0.62, cAC = tx0 + cw * 0.78, cP = tx1 - 5;
    const put = (x, y, txt, size, anchor, weight) => {
      p.push('<text x="' + r2(x) + '" y="' + r2(y) + '" font-size="' + (size || fs)
        + '"' + (weight ? ' font-weight="600"' : '') + ' text-anchor="' + (anchor || 'middle')
        + '">' + esc(txt) + '</text>');
    };
    put(cVar, yTop + 18, 'Variable', fs, 'start', true);
    put((cBT + cBC) / 2, yTop + 14, 'Before (n=' + res.nT + '/' + res.nC + ')', fs, 'middle', true);
    put((cAT + cAC) / 2, yTop + 14, 'After (n=' + res.pairs.length + '/' + res.pairs.length + ')', fs, 'middle', true);
    put(cP, yTop + 18, 'P value', fs, 'end', true);
    put(cBT, yTop + 27, 'Treat', fs - 1.5);
    put(cBC, yTop + 27, 'Control', fs - 1.5);
    put(cAT, yTop + 27, 'Treat', fs - 1.5);
    put(cAC, yTop + 27, 'Control', fs - 1.5);

    const step = (bodyH - 34) / lineCount;
    let yy = yHead + step;
    rows.forEach((r) => {
      const ms = (s) => fmt(s.mean) + ' (' + fmt(s.sd) + ')';
      const mr = (s) => fmt(s.med) + ' [' + fmt(s.min) + ', ' + fmt(s.max) + ']';
      put(cVar, yy, shortLabel(r.label), fs, 'start', true);
      yy += step;
      put(cVar + 8, yy, 'Mean (SD)', fs - 1, 'start');
      put(cBT, yy, ms(r.before.treated), fs - 1.5);
      put(cBC, yy, ms(r.before.control), fs - 1.5);
      put(cAT, yy, ms(r.after.treated), fs - 1.5);
      put(cAC, yy, ms(r.after.control), fs - 1.5);
      yy += step;
      put(cVar + 8, yy, 'Median [Min, Max]', fs - 1, 'start');
      put(cBT, yy, mr(r.before.treated), fs - 1.5);
      put(cBC, yy, mr(r.before.control), fs - 1.5);
      put(cAT, yy, mr(r.after.treated), fs - 1.5);
      put(cAC, yy, mr(r.after.control), fs - 1.5);
      const pv = isFinite(r.after.p) ? (r.after.p < 0.001 ? '<0.001' : r.after.p.toFixed(3)) : 'NA';
      put(cP, yy - step * 0.5, pv, fs - 1, 'end');
      yy += step;
    });

    p.push('</svg>');
    return p.join('');
  }

  root.PFIG = { DEFAULT_STYLE, fig };
})(window);
