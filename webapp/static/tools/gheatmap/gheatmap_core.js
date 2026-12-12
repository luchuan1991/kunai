/* 分组热图内核（grouped heatmap + significance glyph）
 *
 * 两份数据：
 *   数据一 corr：Group / ID / 若干特征列  → 格子底色（连续色标）
 *   数据二 p   ：ID / 若干特征列          → 格子里的符号（p < 阈值写「+」，否则「−」）
 *
 * 版式（对齐平台卡片）：
 *   列 = ID（按 Group 分段，顶部有名称为分组条、底部再来一条无色名的）
 *   行 = 特征列（自下而上排，最后一列落在最上面）
 *   行标签在矩阵右侧，列标签旋转 45°；图例是横向渐变色条 + effect direction 标题
 */
(function (root) {
  'use strict';

  const GROUP_COLORS = ['#3A7AB8', '#95D3BC', '#EAFFC7', '#F2925F', '#A00940',
    '#7B5EA7', '#C9A227', '#4F8A5B', '#B05A7A', '#5C7C99'];

  const DEFAULT_STYLE = {
    /* 连续色标：低 → 中 → 高（从平台卡片图例渐变条采样） */
    colLow: '#F9A50E',
    colMid: '#FFFBF0',
    colHigh: '#1B1F9C',
    vmin: null,         /* 留空 = 用数据最小值 */
    vmax: null,         /* 留空 = 用数据最大值 */
    pCut: 0.05,         /* 显著性阈值 */
    posMark: '+',
    negMark: '−',
    cellGap: 0.06,      /* 格子留白（占格子尺寸比例） */
    groupBar: 'both',   /* top | bottom | both | none */
    barH: 9,            /* 分组条高度 */
    barLabel: true,     /* 顶部是否写分组名 */
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    cellSize: 0.62,     /* 单元格符号字号系数（相对格子尺寸） */
    cellColor: '#33354A',
    markerAuto: true,   /* 深底色格子自动把符号改成白色，否则看不清 */
    labelSize: 9,       /* 行标签字号 */
    xLabelSize: 7,      /* 列标签字号 */
    legend: true,
    legendW: 190,
    legendSize: 11,
    width: 980,
    height: 700,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  const numOrNaN = (v) => {
    if (v == null || v === '') return NaN;
    const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : NaN;
  };

  function hex2rgb(h) {
    const s = String(h || '').replace('#', '');
    const v = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
    return [parseInt(v.slice(0, 2), 16) || 0, parseInt(v.slice(2, 4), 16) || 0, parseInt(v.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => ('0' + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2)).join('');
  }
  /* 三段线性插值：t∈[0,0.5] 低→中，t∈[0.5,1] 中→高 */
  function ramp(t, low, mid, high) {
    const k = Math.max(0, Math.min(1, t));
    const a = k <= 0.5 ? hex2rgb(low) : hex2rgb(mid);
    const b = k <= 0.5 ? hex2rgb(mid) : hex2rgb(high);
    const f = k <= 0.5 ? k / 0.5 : (k - 0.5) / 0.5;
    return rgb2hex([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
  }

  /* ---------------- 解析 ---------------- */
  function parse(corrRows, pRows) {
    if (!corrRows || corrRows.length < 2) throw new Error('数据一至少要有表头 + 1 行');
    const ch = (corrRows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (ch.length < 3) throw new Error('数据一要三列以上：Group / ID / 各特征列');
    const feats = [];
    for (let j = 2; j < ch.length; j++) if (ch[j]) feats.push({ name: ch[j], col: j });
    if (!feats.length) throw new Error('数据一没有可用的特征列');

    const idx = new Map(feats.map((f, k) => [f.name, k]));
    const rows = [];
    const groups = [];
    let skipped = 0;
    for (let i = 1; i < corrRows.length; i++) {
      const r = corrRows[i];
      if (!r) { skipped++; continue; }
      const grp = String(r[0] == null ? '' : r[0]).trim();
      const id = String(r[1] == null ? '' : r[1]).trim();
      if (!grp || !id) { skipped++; continue; }
      const vals = feats.map((f) => numOrNaN(r[f.col]));
      if (vals.every((v) => isNaN(v))) { skipped++; continue; }
      if (groups.indexOf(grp) < 0) groups.push(grp);
      rows.push({ group: grp, id: id, vals: vals });
    }
    if (!rows.length) throw new Error('数据一没有可用行（Group / ID 不能为空，且至少要有一个数值）');

    /* 数据二：ID + 同名特征列 */
    const pMap = new Map();
    let pSkipped = 0;
    if (pRows && pRows.length > 1) {
      const ph = (pRows[0] || []).map((v) => String(v == null ? '' : v).trim());
      const pIdx = ph.map((name, j) => (j === 0 ? -1 : (idx.has(name) ? idx.get(name) : -1)));
      for (let i = 1; i < pRows.length; i++) {
        const r = pRows[i];
        if (!r) { pSkipped++; continue; }
        const id = String(r[0] == null ? '' : r[0]).trim();
        if (!id) { pSkipped++; continue; }
        const pv = new Array(feats.length).fill(NaN);
        for (let j = 1; j < ph.length; j++) {
          const k = pIdx[j];
          if (k >= 0) pv[k] = numOrNaN(r[j]);
        }
        pMap.set(id, pv);
      }
    }

    /* 每行挂上 p 值 */
    let pMissing = 0;
    rows.forEach((row) => {
      const pv = pMap.get(row.id);
      row.p = pv || new Array(feats.length).fill(NaN);
      if (!pv) pMissing++;
    });

    /* 列顺序：按 Group 首次出现分组，组内保持原顺序 */
    const order = [];
    groups.forEach((g) => rows.forEach((r, i) => { if (r.group === g) order.push(i); }));
    const cols = order.map((i) => rows[i]);

    let vmin = Infinity, vmax = -Infinity, n = 0;
    rows.forEach((r) => r.vals.forEach((v) => {
      if (!isNaN(v)) { n++; if (v < vmin) vmin = v; if (v > vmax) vmax = v; }
    }));
    if (!n) throw new Error('数据一没有有效数值');

    return {
      featNames: feats.map((f) => f.name),
      rows: rows, cols: cols, groups: groups,
      vmin: vmin, vmax: vmax,
      nRow: feats.length, nCol: rows.length,
      skipped: skipped, pSkipped: pSkipped, pMissing: pMissing,
      hasP: pMap.size > 0,
      nSig: 0,
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(520, Math.round(st.width));
    const H = Math.max(360, Math.round(st.height));

    const autoV = (v) => v == null || v === '' || !isFinite(+v);
    const vmin = autoV(st.vmin) ? data.vmin : +st.vmin;
    const vmax = autoV(st.vmax) ? data.vmax : +st.vmax;
    const span = (vmax - vmin) || 1;
    const colorOf = (v) => (isNaN(v) ? '#F2F3F7' : ramp((v - vmin) / span, st.colLow, st.colMid, st.colHigh));

    const nR = data.nRow, nC = data.nCol;
    const titleText = String(st.titleText || '').trim();
    const titleH = titleText ? st.titleSize + 12 : 0;
    const barH = (st.groupBar === 'none' ? 0 : st.barH);
    const barTop = (st.groupBar === 'top' || st.groupBar === 'both') ? barH : 0;
    const barBottom = (st.groupBar === 'bottom' || st.groupBar === 'both') ? barH : 0;
    const barNameH = (barTop && st.barLabel) ? st.labelSize + 6 : 0;

    /* 右侧行标签宽度（按最长的特征名估） */
    const rowLabW = Math.min(230, 12 + Math.max(...data.featNames.map((s) => s.length)) * st.labelSize * 0.56);
    /* 底部列标签（45° 斜排，anchor=end 向左上延伸）：竖直投影 ≈ 0.707 × 文字长度 */
    const maxIdLen = Math.max(...data.rows.map((r) => r.id.length));
    const xLabH = Math.min(150, maxIdLen * st.xLabelSize * 0.45 + 10);

    const padL = 10, padR = 12;
    const plotW = W - padL - padR - rowLabW;
    const legendH = st.legend ? 58 : 0;   /* 渐变条 + 标题 + 两端值，必须留出高度 */
    const plotH = H - 12 - titleH - barTop - barBottom - barNameH - xLabH - legendH;
    const cellW = plotW / nC, cellH = plotH / nR;
    const x0 = padL;
    const y0 = 8 + titleH + barNameH + barTop;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    /* 渐变定义 */
    out.push('<defs><linearGradient id="ghm-ramp" x1="0" y1="0" x2="1" y2="0">'
      + '<stop offset="0" stop-color="' + st.colLow + '"/>'
      + '<stop offset="0.5" stop-color="' + st.colMid + '"/>'
      + '<stop offset="1" stop-color="' + st.colHigh + '"/></linearGradient></defs>');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor + '" text-anchor="middle">'
        + esc(titleText) + '</text>');
    }

    const gapX = cellW * st.cellGap, gapY = cellH * st.cellGap;
    const markerFont = Math.max(4, Math.min(cellW, cellH) * 0.95 * st.cellSize);
    let sig = 0, nonsig = 0, noP = 0;

    /* 格子 */
    for (let ci = 0; ci < nC; ci++) {
      const col = data.cols[ci];
      for (let ri = 0; ri < nR; ri++) {
        /* 行自下而上：特征 0 在最下面 */
        const px = x0 + ci * cellW;
        const py = y0 + (nR - 1 - ri) * cellH;
        const v = col.vals[ri];
        const p = col.p[ri];
        out.push('<rect x="' + (px + gapX / 2).toFixed(2) + '" y="' + (py + gapY / 2).toFixed(2)
          + '" width="' + (cellW - gapX).toFixed(2) + '" height="' + (cellH - gapY).toFixed(2)
          + '" fill="' + colorOf(v) + '"/>');
        if (isNaN(p)) { noP++; continue; }
        const mark = p < st.pCut ? st.posMark : st.negMark;
        if (p < st.pCut) sig++; else nonsig++;
        let ink = st.cellColor;
        if (st.markerAuto) {
          const c = hex2rgb(colorOf(v));
          const lum = (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
          if (lum < 0.52) ink = '#FFFFFF';
        }
        out.push('<text x="' + (px + cellW / 2).toFixed(2) + '" y="' + (py + cellH / 2 + markerFont * 0.36).toFixed(2)
          + '" font-size="' + markerFont.toFixed(1) + '" fill="' + ink
          + '" text-anchor="middle">' + esc(mark) + '</text>');
      }
    }

    /* 顶部 / 底部 分组条 */
    if (barTop || barBottom) {
      let ci = 0;
      data.groups.forEach((g) => {
        const start = ci;
        while (ci < nC && data.cols[ci].group === g) ci++;
        const w = (ci - start) * cellW;
        const bx = x0 + start * cellW;
        const color = GROUP_COLORS[data.groups.indexOf(g) % GROUP_COLORS.length];
        if (barTop) {
          out.push('<rect x="' + bx.toFixed(2) + '" y="' + (y0 - barTop).toFixed(2) + '" width="' + w.toFixed(2)
            + '" height="' + barTop + '" fill="' + color + '"/>');
          if (st.barLabel) {
            out.push('<text x="' + (bx + w / 2).toFixed(2) + '" y="' + (y0 - barTop - 4).toFixed(2)
              + '" font-size="' + st.labelSize + '" fill="#2B2F45" text-anchor="middle">' + esc(g) + '</text>');
          }
        }
        if (barBottom) {
          out.push('<rect x="' + bx.toFixed(2) + '" y="' + (y0 + plotH).toFixed(2) + '" width="' + w.toFixed(2)
            + '" height="' + barBottom + '" fill="' + color + '"/>');
        }
      });
    }

    /* 行标签（右侧） */
    for (let ri = 0; ri < nR; ri++) {
      const py = y0 + (nR - 1 - ri) * cellH;
      out.push('<text x="' + (x0 + plotW + 6).toFixed(2) + '" y="' + (py + cellH / 2 + st.labelSize * 0.34).toFixed(2)
        + '" font-size="' + st.labelSize + '" fill="#2B2F45">' + esc(data.featNames[ri]) + '</text>');
    }

    /* 列标签（45° 斜排，锚点在轴下方） */
    const yLab = y0 + plotH + barBottom + 4;
    for (let ci = 0; ci < nC; ci++) {
      const cx = x0 + ci * cellW + cellW / 2;
      /* rotate(-45) + anchor=end：文字从锚点向左下延伸、右端贴着轴，与平台一致
       * （写成 rotate(45) 会把文字甩到矩阵内部去） */
      out.push('<text x="' + cx.toFixed(2) + '" y="' + yLab.toFixed(2) + '" font-size="' + st.xLabelSize
        + '" fill="#2B2F45" text-anchor="end" transform="rotate(-45 ' + cx.toFixed(2) + ' ' + yLab.toFixed(2)
        + ')">' + esc(data.cols[ci].id) + '</text>');
    }

    /* 图例：横向渐变条 + 标题 + 两端值 */
    if (st.legend) {
      const lw = Math.min(st.legendW, plotW * 0.42);
      const lx = x0 + (plotW - lw) / 2;
      /* 图例放在斜排标签下方，避免与标签文字重叠（平台原图是塞在标签带右上角） */
      const ly = yLab + xLabH + 16;
      out.push('<text x="' + (lx + lw / 2).toFixed(2) + '" y="' + (ly - 6).toFixed(2) + '" font-size="'
        + (st.legendSize + 2) + '" font-weight="600" fill="#2B2F45" text-anchor="middle">effect direction</text>');
      out.push('<rect x="' + lx.toFixed(2) + '" y="' + ly.toFixed(2) + '" width="' + lw.toFixed(2)
        + '" height="10" fill="url(#ghm-ramp)"/>');
      out.push('<text x="' + lx.toFixed(2) + '" y="' + (ly + 24).toFixed(2) + '" font-size="' + st.legendSize
        + '" fill="#2B2F45">' + Math.round(vmin) + '</text>');
      out.push('<text x="' + (lx + lw).toFixed(2) + '" y="' + (ly + 24).toFixed(2) + '" font-size="' + st.legendSize
        + '" fill="#2B2F45" text-anchor="end">' + Math.round(vmax) + '</text>');
    }

    out.push('</svg>');
    data.nSig = sig;
    data.nNonSig = nonsig;
    data.nNoP = noP;
    data.vminUsed = vmin;
    data.vmaxUsed = vmax;
    data.markerFont = markerFont;
    return out.join('');
  }

  function toCsv(data) {
    const head = ['Group', 'ID'].concat(data.featNames);
    const lines = [head.join(',')];
    data.rows.forEach((r) => lines.push([r.group, r.id].concat(r.vals.map((v) => (isNaN(v) ? '' : v))).join(',')));
    return lines.join('\n');
  }

  root.GHM = {
    DEFAULT_STYLE, GROUP_COLORS,
    parse, render, toCsv, ramp,
  };
})(typeof window !== 'undefined' ? window : this);
