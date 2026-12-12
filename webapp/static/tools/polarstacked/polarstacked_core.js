/* 极坐标堆叠柱状图内核（Polar stacked bar, 单环多段）
 *
 * 与「极坐标分组堆叠柱状图(polar_stack)」的区别：
 *   - 这张**没有分组色带**，一圈只讲一件事：每格一根柱，柱内按系列从内到外堆叠；
 *   - 图例放在**中心孔里**（不是右侧）；
 *   - 径向刻度标签沿 12 点方向**竖排**、右对齐并带白描边（压得住柱子）；
 *   - 0 刻度就画在**孔边**，轴顶＝最大合计（最高那根正好顶到最外圈）。
 *
 * 口径（从截图量出来的，不是拍的）：
 *   - 圆心 ≈ (574,487)，外径（最外圈）271，孔半径 71 → 孔占比 0.262；
 *   - 0 刻度在孔边；300/600/…/1,800 六道圈，圈距 29.83px＝300 单位 → 0.0994 px/单位；
 *   - 轴顶 (271-71)/0.0994 ≈ 2010 与最大合计 1844 差 9%，按「轴顶=最大合计」还原后
 *     D03（1844）正好贴外圈，与截图一致；
 *   - 六段色（图例实色块取样，逐通道精确）：Phylum #FC04FD / Class #DE98BA /
 *     Order #C24BD4 / Family #E4322D / Genus #C8D834 / Species #AB7B85。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* ---- 图形 ---- */
    startDeg: 0,            /* 起点：0 = 12 点方向 */
    clockwise: true,
    holeR: 0.26,            /* 孔半径 / 外径（截图 0.262） */
    barWidth: 0.92,         /* 柱宽占格子的比例（剩下的是格间留白） */
    segEdge: 1.2,           /* 段与段之间的白色描边宽 */
    /* ---- 坐标轴 ---- */
    axisMax: null,          /* 空 = 自动（= 最大合计，最高那根贴外圈） */
    axisStep: null,         /* 空 = 自动（按最大合计挑整齐步长） */
    grid: true,
    gridColor: '#C9C9C9',
    gridWidth: 0.8,
    spine: true,
    spineColor: '#C9C9C9',
    tickSize: 12,
    tickColor: '#5A6270',
    tickHalo: true,         /* 刻度文字描白边（截图如此，压在柱子上才看得清） */
    /* ---- 类别名 ---- */
    catSize: 12,
    catColor: '#6E7480',
    catR: 1.055,            /* 相对外径 */
    catTick: true,          /* 标签与圆环之间的小引线 */
    catRotate: false,       /* 关 = 全部水平（截图如此） */
    /* ---- 图例 ---- */
    legend: 'hole',         /* hole / right / none */
    legendSize: 12,
    swatch: 11,
    legendTitle: '',
    /* ---- 标题 ---- */
    titleText: '',
    titleSize: 15,
    titleColor: '#2A2F3A',
    subText: '',
    subSize: 11,
    /* ---- 颜色 ---- */
    palette: 'original',
    seriesColors: [],
    /* ---- 其它 ---- */
    showValue: false,       /* 在段里写数值（段太窄会自动跳过） */
    valueSize: 8,
    valueColor: '#FFFFFF',
    plotScale: 1,
  };

  const PALETTES = {
    original: ['#FC04FD', '#DE98BA', '#C24BD4', '#E4322D', '#C8D834', '#AB7B85'],
    vivid: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B'],
    soft: ['#8FC7E8', '#F5B7B1', '#A9DFBF', '#F9E79F', '#D2B4DE', '#BFC9CA'],
    greys: ['#2B2B2B', '#565656', '#7E7E7E', '#A4A4A4', '#C4C4C4', '#DFDFDF'],
    cns: ['#A6CEE3', '#1F78B4', '#B2DF8A', '#33A02C', '#FB9A99', '#E31A1C'],
  };
  const PALETTE_NAMES = {
    original: '原图取色（洋红/粉/紫/红/黄绿/褐）',
    vivid: '标准色板 tab10',
    soft: '柔和粉彩',
    greys: '灰阶（深→浅）',
    cns: 'CNS 常用六色',
  };

  /* ---------------- 小工具 ---------------- */
  const isNum = (v) => {
    if (v == null || v === '') return false;
    if (typeof v === 'number') return isFinite(v);
    const s = String(v).trim().replace(/,/g, '');
    return s !== '' && isFinite(+s);
  };
  const num = (v) => (typeof v === 'number' ? v : +String(v).trim().replace(/,/g, ''));
  const n2 = (v) => {
    const r = Math.round(v * 100) / 100;
    return Object.is(r, -0) ? 0 : r;
  };
  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  /* 千分位：截图写的是 1,200 / 1,800 */
  function fmtNum(v) {
    let s = String(Math.round(v * 1e6) / 1e6);
    const neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    const parts = s.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + parts.join('.');
  }

  /* 刻度步长：挑“最小但圈数 ≤ 7”的整齐档位。
   * 1844 → 300（0…1,800 共 7 道，与截图一致）；按 axisMax/6 直接取整会跳到 400（只剩 5 道）。 */
  function niceStep(axisMax) {
    const mx = Math.max(+axisMax || 1, 1e-9);
    const mag = Math.pow(10, Math.floor(Math.log10(mx / 7)));
    const rat = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < rat.length; i++) {
      const stp = rat[i] * mag;
      const n = Math.floor(mx / stp + 1e-9) + 1;
      if (n <= 7) return stp;
    }
    return mx / 4;
  }

  /* ---------------- 解析 ---------------- */
  /* 宽表：第 1 列类别，其余每列一个系列（堆叠顺序＝列顺序，由内往外） */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const head = rows[0] || [];
    const nCol = head.length;
    if (nCol < 3) throw new Error('至少要 3 列：第 1 列类别，其后两列以上系列');

    /* 表头判定：第 2 格起有非数字 → 有表头 */
    let hasHead = false;
    for (let j = 1; j < nCol; j++) { if (!isNum(head[j]) && String(head[j] || '').trim() !== '') { hasHead = true; break; } }
    if (!hasHead && !String(head[0] || '').trim()) hasHead = true;

    const body = hasHead ? rows.slice(1) : rows.slice();
    const cols = [];
    for (let j = 1; j < nCol; j++) {
      cols.push(hasHead && String(head[j] || '').trim() !== '' ? String(head[j]).trim() : '系列' + j);
    }

    const cats = [];
    const seen = Object.create(null);
    let skipped = 0, maxTotal = 0;

    body.forEach((r) => {
      if (!r || !r.length) { skipped++; return; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) { skipped++; return; }
      const vals = [];
      let any = false;
      for (let j = 1; j < nCol; j++) {
        const v = isNum(r[j]) ? num(r[j]) : 0;
        if (isNum(r[j])) any = true;
        vals.push(Math.max(0, v));      /* 负值按 0：堆叠里负段画不出来 */
      }
      if (!any) { skipped++; return; }
      const segs = [];
      let cum = 0;
      vals.forEach((v, k) => {
        segs.push({ col: cols[k], v, c0: cum, c1: cum + v });
        cum += v;
      });
      if (!(cum > 0)) { skipped++; return; }
      if (seen[name] != null) {          /* 同名合并：把值累加进已有那条 */
        const prev = cats[seen[name]];
        prev.segs.forEach((s, k) => { s.v += segs[k].v; });
        prev.total += cum;
      } else {
        seen[name] = cats.length;
        cats.push({ name, segs, total: cum });
      }
      maxTotal = Math.max(maxTotal, cats[seen[name]].total);
    });

    if (!cats.length) throw new Error('没有可用的行：每行至少要有 1 个数值');

    /* 重算累计（同名合并后需要重排） */
    cats.forEach((c) => {
      let cum = 0;
      c.segs.forEach((s) => { s.c0 = cum; s.c1 = cum + s.v; cum += s.v; });
      c.total = cum;
    });
    maxTotal = Math.max.apply(null, cats.map((c) => c.total));

    return {
      cols, cats, nCat: cats.length, nSeries: cols.length,
      maxTotal, skipped, hasHead,
    };
  }

  /* 轴顶与步长（渲染期按参数再算一次，方便手填覆盖） */
  function axisOf(data, st) {
    const autoMax = data.maxTotal > 0 ? data.maxTotal : 1;
    const axisMax = +st.axisMax > 0 ? +st.axisMax : autoMax;
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(axisMax);
    const ticks = [];
    for (let v = 0; v <= axisMax + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
    return { axisMax, step, ticks };
  }

  function colorsOf(st, n) {
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    for (let i = 0; i < n; i++) {
      const c = Array.isArray(st.seriesColors) ? st.seriesColors[i] : null;
      out.push(c || pal[i % pal.length]);
    }
    return out;
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const o = opt || {};
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const s = Math.max(0.3, +st.plotScale || 1);
    const ax = axisOf(data, st);
    const colors = colorsOf(st, data.nSeries);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + n2(W) + '" height="' + n2(H)
      + '" viewBox="0 0 ' + n2(W) + ' ' + n2(H) + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + n2(W) + '" height="' + n2(H) + '" fill="#FFFFFF"/>');

    /* ---- 标题 ---- */
    let top = 14;
    const titleText = st.titleText || o.title || '';
    if (titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.titleSize || 15) * 0.9) + '" font-size="'
        + (+st.titleSize || 15) + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="700">'
        + esc(titleText) + '</text>');
      top += (+st.titleSize || 15) * 1.55;
    }
    if (st.subText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.subSize || 11) * 0.9) + '" font-size="'
        + (+st.subSize || 11) + '" fill="#8B94A5" text-anchor="middle">' + esc(st.subText) + '</text>');
      top += (+st.subSize || 11) * 1.7;
    }

    /* ---- 图例占位（右侧时挤掉宽度） ---- */
    const legendOn = st.legend !== 'none';
    const legendInHole = legendOn && st.legend === 'hole';
    const legendRight = legendOn && st.legend === 'right';
    const legW = legendRight
      ? Math.max(80, Math.round(String(st.legendTitle || '').length * (+st.legendSize || 12) * 0.62)
        + (+st.legendSize || 12) * 6.4)
      : 0;

    /* ---- 半径：给外圈类别名留位置 ---- */
    const maxLen = data.cats.reduce((a, c) => Math.max(a, String(c.name).length), 0);
    const labelPad = maxLen * (+st.catSize || 12) * 0.58 + (+st.catSize || 12) * 0.9 + 8;
    const cx = (W - legW) / 2;
    const cy = top + (H - top - 8) / 2;
    const availR = Math.min((W - legW) / 2 - labelPad, (H - top - 8) / 2 - (+st.catSize || 12) * 1.4);
    const R = Math.max(60, availR) * s;
    const r0 = R * Math.max(0, Math.min(0.6, +st.holeR || 0));
    const rOf = (v) => r0 + (v / ax.axisMax) * (R - r0);

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const sector = 360 / data.nCat;

    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    const wedge = (rr0, rr1, a0, a1) => {
      const lo = Math.min(a0, a1), hi = Math.max(a0, a1);
      const large = (hi - lo) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      const A = ptOf(a0, rr1), B = ptOf(a1, rr1), C = ptOf(a1, rr0), D = ptOf(a0, rr0);
      return 'M' + n2(A[0]) + ' ' + n2(A[1])
        + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1])
        + 'L' + n2(C[0]) + ' ' + n2(C[1])
        + 'A' + n2(rr0) + ' ' + n2(rr0) + ' 0 ' + large + ' ' + (1 - sweep) + ' ' + n2(D[0]) + ' ' + n2(D[1])
        + 'Z';
    };

    /* ---- 网格圈（先画，柱子压在上面） ---- */
    if (st.grid) {
      ax.ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rOf(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="' + (+st.gridWidth || 0.8) + '"/>');
      });
    }
    if (st.spine) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
        + st.spineColor + '" stroke-width="' + Math.max(0.6, (+st.gridWidth || 0.8)) + '"/>');
    }

    /* ---- 堆叠柱 ---- */
    const segTitle = [];
    data.cats.forEach((c, i) => {
      const mid = A0 + dir * (i + 0.5) * sector;
      const half = (sector * Math.max(0.3, Math.min(1, +st.barWidth || 0.92))) / 2;
      const a0 = mid - dir * half;
      const a1 = mid + dir * half;
      c.segs.forEach((sg, k) => {
        if (!(sg.v > 0)) return;
        const rr0 = rOf(sg.c0);
        const rr1 = rOf(Math.min(sg.c1, ax.axisMax));
        const d = wedge(rr0, rr1, a0, a1);
        out.push('<path d="' + d + '" fill="' + colors[k % colors.length] + '" stroke="#FFFFFF" stroke-width="'
          + (+st.segEdge || 0) + '" stroke-linejoin="round"><title>' + esc(c.name) + ' · ' + esc(sg.col)
          + '：' + sg.v + '</title></path>');
        segTitle.push({ c: c.name, k, v: sg.v, rr0, rr1 });
      });
      /* 段内数值（可选） */
      if (st.showValue) {
        c.segs.forEach((sg) => {
          const len = rOf(sg.c1) - rOf(sg.c0);
          if (!(sg.v > 0) || len < (+st.valueSize || 8) * 1.9) return;
          const p = ptOf(mid, (rOf(sg.c0) + rOf(sg.c1)) / 2);
          let rot = mid;
          if (rot > 90 && rot < 270) rot -= 180;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.valueSize || 8) * 0.34)
            + '" font-size="' + (+st.valueSize || 8) + '" fill="' + st.valueColor
            + '" text-anchor="middle" transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1])
            + ')">' + sg.v + '</text>');
        });
      }
    });

    /* ---- 径向刻度：沿起点方向竖排、右对齐、白描边 ---- */
    const tickHalo = st.tickHalo
      ? ' stroke="#FFFFFF" stroke-width="2.8" stroke-linejoin="round" paint-order="stroke"' : '';
    ax.ticks.forEach((v) => {
      const p = ptOf(A0, rOf(v));
      const off = (+st.tickSize || 12) * 0.55 + 3;
      /* 标签落在轴的“逆时针侧”（截图里在 12 点方向线的左边） */
      const th = (A0 * Math.PI) / 180;
      const nx = -Math.cos(th) * dir;   /* 轴向的左法线 */
      const ny = -Math.sin(th) * dir;
      const x = p[0] + nx * off;
      const y = p[1] + ny * off + (+st.tickSize || 12) * 0.34;
      out.push('<text x="' + n2(x) + '" y="' + n2(y) + '" font-size="' + (+st.tickSize || 12)
        + '" fill="' + st.tickColor + '" text-anchor="end"' + tickHalo + '>' + fmtNum(v) + '</text>');
    });

    /* ---- 类别名 + 小引线 ---- */
    /* 类别名落在**格与格的接缝**上（截图如此：A04 正好压在 12 点那条缝），
     * 柱则占接缝之间的那一格。这样 12 点的刻度数字落在缝里，不会被柱子糊住。 */
    data.cats.forEach((c, i) => {
      const mid = A0 + dir * i * sector;
      if (st.catTick) {
        const t0 = ptOf(mid, R * 1.005);
        const t1 = ptOf(mid, R * 1.035);
        out.push('<line x1="' + n2(t0[0]) + '" y1="' + n2(t0[1]) + '" x2="' + n2(t1[0]) + '" y2="' + n2(t1[1])
          + '" stroke="' + st.catColor + '" stroke-width="0.9" stroke-opacity="0.75"/>');
      }
      const p = ptOf(mid, R * (+st.catR || 1.055));
      let rot = st.catRotate ? mid : 0;
      if (rot > 90 && rot < 270) rot -= 180;
      let anchor = 'middle';
      if (st.catRotate) anchor = Math.cos((mid * Math.PI) / 180) >= 0 ? 'start' : 'end';
      const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.catSize || 12) * 0.34) + '" font-size="'
        + (+st.catSize || 12) + '" fill="' + st.catColor + '" text-anchor="' + anchor + '"'
        + tf + '>' + esc(c.name) + '</text>');
    });

    /* ---- 图例 ---- */
    const fs = Math.max(6, +st.legendSize || 12);
    const sw = Math.max(6, +st.swatch || 11);
    const items = data.cols.map((name, i) => ({ name, color: colors[i % colors.length] }));
    if (legendInHole) {
      let ih = fs * 1.55;
      if (items.length * ih > r0 * 2 - 6) ih = Math.max(fs * 1.05, (r0 * 2 - 6) / items.length);
      const blockH = items.length * ih;
      let y = cy - blockH / 2 + ih / 2;
      const textW = items.reduce((a, it) => Math.max(a, String(it.name).length * fs * 0.58), 0);
      const totalW = sw + 6 + textW;
      const x0 = cx - totalW / 2;
      items.forEach((it) => {
        out.push('<rect x="' + n2(x0) + '" y="' + n2(y - sw / 2) + '" width="' + n2(sw) + '" height="' + n2(sw)
          + '" rx="1.6" fill="' + it.color + '"/>');
        out.push('<text x="' + n2(x0 + sw + 6) + '" y="' + n2(y + fs * 0.36) + '" font-size="' + fs
          + '" fill="#2A2F3A">' + esc(it.name) + '</text>');
        y += ih;
      });
    } else if (legendRight) {
      const x0 = W - legW + 6;
      let y = top + 6;
      if (st.legendTitle) {
        out.push('<text x="' + n2(x0) + '" y="' + n2(y + fs * 0.9) + '" font-size="' + (fs + 1)
          + '" font-weight="700" fill="#2A2F3A">' + esc(st.legendTitle) + '</text>');
        y += fs * 1.7;
      }
      items.forEach((it) => {
        out.push('<rect x="' + n2(x0) + '" y="' + n2(y) + '" width="' + n2(sw) + '" height="' + n2(sw)
          + '" rx="1.6" fill="' + it.color + '"/>');
        out.push('<text x="' + n2(x0 + sw + 6) + '" y="' + n2(y + sw * 0.82) + '" font-size="' + fs
          + '" fill="#2A2F3A">' + esc(it.name) + '</text>');
        y += Math.max(sw, fs) * 1.55;
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const head = ['类别'].concat(data.cols);
    const lines = [head.join(',')];
    data.cats.forEach((c) => {
      lines.push([c.name].concat(c.segs.map((s) => s.v)).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  root.PSD = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, axisOf, render, toCsv, fmtNum, niceStep, colorsOf,
  };
})(typeof window !== 'undefined' ? window : this);
