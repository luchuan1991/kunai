/* 极坐标误差柱状图（显著性字母）内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 10 个扇区沿圆周等分，每扇区 4 根柱并排；柱从**外圈往圆心长**（r 越大值越大 → 半径越小），
 *     这是原图的写法：轴上 0 在外圈、最大值在圆心，柱子是"从边缘往里挂"的；
 *   · 每根柱在外端画一段**径向误差棒**（±sd，两端带小横帽）；
 *   · 柱身靠外侧写**显著性字母**，字随扇区方向转；
 *   · 12 点方向一根径向轴，刻度 0/2/4/…/10 + 轴顶 11，数字写在轴右侧；
 *   · 扇区边界有细的浅蓝引线；扇区名写在圆外，水平。
 *
 * 口径（从截图量的）：
 *   圆心 (349,369)、外径 214、每单位 19.5px（轴 155→369 共 11 格）；
 *   四组柱色 #8B1BCF / #F48F5B / #6F90F5 / #BC9851；
 *   轴顶 11 = ceil(max(mean+sd)) = ceil(9.97+0.63)=11，刻度步长 2 再补一个轴顶。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图四色',
      colors: ['#8B1BCF', '#F48F5B', '#6F90F5', '#BC9851', '#4DAF4A', '#E377C2', '#17BECF', '#7F7F7F'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '低饱和四色',
      colors: ['#8C6BB1', '#E39C6E', '#6B8CBF', '#B9A277', '#7FA98B', '#B98BA0', '#7FA3A0', '#9A9A9A'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    startDeg: 0,          /* 0 = 12 点起顺时针；原图 S1 在 12 点右侧、S10 在左侧 */
    invert: true,         /* true = 柱子从外圈往圆心长（原图如此） */
    barWidth: 0.86,
    gapDeg: 0,
    strokeWidth: 1,
    strokeColor: '#FFFFFF',
    errColor: '#222222',
    errWidth: 1.6,
    capLen: 0.5,         /* 误差棒横帽长度（占柱弧宽的比例） */
    signSize: 13,
    signColor: '#222222',
    signPos: 0.45,        /* 字母放在柱长的哪个位置（从外端算） */
    axis: true,
    axisColor: '#7A7A7A',
    axisSize: 13,
    axisStep: 0,          /* 0 = 自动（约 5 格） */
    tickLen: 6,
    grid: false,          /* 同心圈网格，原图没有 */
    gridColor: '#E4E4E4',
    spokes: true,         /* 扇区边界细引线 */
    spokeColor: '#B9CFF0',
    catSize: 13,
    catColor: '#1A1A1A',
    catR: 1.06,
    legend: true,
    legendSize: 12,
    legendPos: 0.42,      /* 图例离圆心的距离（占外径） */
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 780,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    return v.toFixed(Math.min(dec, 3));
  }

  /* 长表：类别 / 分组 / 均值 / 误差(可选) / 字母(可选)
   * 表头名可能被写反（本例 type 里放的是 A~D、group 里放的是 S1~S10），
   * 所以再按「取值更多的那个当圆周类别」校正一次。 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { cats: [], series: [], leaves: [], axisMax: 0, empty: true, skipped: 0, nCat: 0, nSer: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const hasHead = low.some((h) => /^(type|category|sample|sector|group|mean|sd|std|sign|类别|分组)/.test(h));
    const body = hasHead ? rows.slice(1) : rows;

    const find = (re, dflt) => { for (let i = 0; i < low.length; i++) { if (re.test(low[i])) return i; } return dflt; };
    const iMean = hasHead ? find(/^(mean|value|avg|mean_value|平均|均值|值)$/, -1) : -1;
    const iSd = hasHead ? find(/^(sd|std|se|error|标准差|误差)$/, -1) : -1;
    const iSign = hasHead ? find(/^(sign|letter|sig|字母|显著性|标记)$/, -1) : -1;

    /* 两个分类列：按取值个数决定谁是圆周类别 */
    const textCols = [];
    for (let j = 0; j < nCol; j++) {
      if (j === iMean || j === iSd || j === iSign) continue;
      const vals = body.map((r) => String(r[j] == null ? '' : r[j]).trim()).filter((v) => v !== '');
      const numish = vals.length > 0 && vals.filter((v) => isNum(v)).length > vals.length * 0.8;
      if (!numish || vals.length === 0) {
        const uniq = [];
        vals.forEach((v) => { if (uniq.indexOf(v) < 0) uniq.push(v); });
        textCols.push({ j, uniq });
      }
    }
    let iCat = textCols.length ? textCols[0].j : 0;
    let iSer = textCols.length > 1 ? textCols[1].j : -1;
    if (textCols.length > 1 && textCols[0].uniq.length < textCols[1].uniq.length) {
      iCat = textCols[1].j; iSer = textCols[0].j;
    }
    const iVal = iMean >= 0 ? iMean : (function () {
      for (let j = 0; j < nCol; j++) {
        if (j === iCat || j === iSer || j === iSign) continue;
        if (body.length && isNum(body[0][j])) return j;
      }
      return 2;
    })();
    /* 显著性字母列：剩下的那列非数值列 */
    let iLet = iSign;
    if (iLet < 0) {
      for (let j = 0; j < nCol; j++) {
        if (j === iCat || j === iSer || j === iVal || j === iSd) continue;
        const v = body.length ? String((body[0] || [])[j] == null ? '' : body[0][j]).trim() : '';
        if (v && !isNum(v)) { iLet = j; break; }
      }
    }

    const catNames = [];
    const serNames = [];
    const map = new Map();
    let skipped = 0;
    let top = 0;
    body.forEach((r) => {
      const c = String(r[iCat] == null ? '' : r[iCat]).trim();
      const s = iSer >= 0 ? String(r[iSer] == null ? '' : r[iSer]).trim() : '值';
      const v = r[iVal];
      if (!c || !isNum(v)) { skipped++; return; }
      if (catNames.indexOf(c) < 0) catNames.push(c);
      if (serNames.indexOf(s) < 0) serNames.push(s);
      const sd = iSd >= 0 && isNum(r[iSd]) ? +r[iSd] : 0;
      const letter = iLet >= 0 ? String(r[iLet] == null ? '' : r[iLet]).trim() : '';
      map.set(c + '\u0001' + s, { cat: c, ser: s, mean: +v, sd, letter });
      if (+v + sd > top) top = +v + sd;
    });
    if (!map.size) return empty;

    const leaves = [];
    catNames.forEach((c) => serNames.forEach((s) => {
      const lf = map.get(c + '\u0001' + s);
      if (lf) leaves.push(lf);
    }));
    const axisMax = Math.max(1, Math.ceil(top - 1e-9));
    return {
      cats: catNames, series: serNames, leaves, axisMax,
      nCat: catNames.length, nSer: serNames.length,
      vmax: Math.max.apply(null, leaves.map((l) => l.mean + l.sd)),
      skipped, empty: false,
      hasSd: iSd >= 0, hasLetter: iLet >= 0,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 780);
    const H = Math.max(320, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（类别 / 分组 / 均值，另可带 sd 与字母）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const legSpace = st.legend ? st.legendSize * 2.6 : 0;
    const pad = 16;
    const cx = W / 2;
    const cy = top + (H - top - pad - legSpace) / 2;
    const R = Math.min(W, H - top - pad - legSpace) / 2 - st.catSize * 2.2;
    const axMax = data.axisMax;
    const u = R / axMax;
    const step = +st.axisStep > 0 ? +st.axisStep : Math.max(1, Math.round(axMax / 5));
    const ticks = [];
    for (let v = 0; v <= axMax + 1e-9; v += step) ticks.push(+v.toFixed(10));
    if (ticks[ticks.length - 1] < axMax - 1e-9) ticks.push(axMax);

    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    const rOf = (v) => (st.invert ? R - v * u : v * u);
    const ann = (d0, d1, ra, rb) => {
      const big = (d1 - d0) > 180 ? 1 : 0;
      const p1 = pt(d0, ra);
      const p2 = pt(d1, ra);
      const p3 = pt(d1, rb);
      const p4 = pt(d0, rb);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(ra) + ' ' + n2(ra) + ' 0 ' + big + ' 1 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(rb) + ' ' + n2(rb) + ' 0 ' + big + ' 0 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };

    const nC = data.nCat;
    const nS = Math.max(1, data.nSer);
    const sector = 360 / nC;
    const slot = sector / nS;
    const half = slot * (+st.barWidth || 0.86) / 2;
    const gap = Math.max(0, +st.gapDeg || 0) / 2;

    /* ---- 同心圈网格（默认关） ---- */
    if (st.grid) {
      ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rOf(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="1"/>');
      });
    }

    /* ---- 扇区边界细引线 ---- */
    if (st.spokes) {
      for (let i = 0; i < nC; i++) {
        const a = a0 + i * sector;
        const p1 = pt(a, 0);
        const p2 = pt(a, R);
        out.push('<line x1="' + n2(p1[0]) + '" y1="' + n2(p1[1]) + '" x2="' + n2(p2[0]) + '" y2="'
          + n2(p2[1]) + '" stroke="' + st.spokeColor + '" stroke-width="0.9"/>');
      }
    }

    /* ---- 柱 + 误差棒 + 字母 ---- */
    data.cats.forEach((c, ci) => {
      data.series.forEach((s, si) => {
        const lf = data.leaves.find((l) => l.cat === c && l.ser === s);
        if (!lf) return;
        const mid = a0 + ci * sector + (si + 0.5) * slot;
        const d0 = mid - half + gap;
        const d1 = mid + half - gap;
        if (d1 <= d0) return;
        const color = (Array.isArray(st.colors) && st.colors[si]) || pal.colors[si % pal.colors.length];
        const rTip = rOf(lf.mean);
        const rBase = st.invert ? R : 0;
        out.push('<path d="' + ann(d0, d1, Math.min(rTip, rBase), Math.max(rTip, rBase)) + '" fill="' + color
          + '" stroke="' + st.strokeColor + '" stroke-width="' + (+st.strokeWidth || 0) + '"><title>'
          + esc(c) + ' · ' + esc(s) + '：' + lf.mean + (lf.sd ? ' ± ' + lf.sd : '')
          + (lf.letter ? '（' + lf.letter + '）' : '') + '</title></path>');

        /* 误差棒：沿径向 ±sd，两端横帽 */
        if (lf.sd > 0 && +st.errWidth > 0) {
          const r1 = rOf(Math.max(0, lf.mean - lf.sd));
          const r2 = rOf(lf.mean + lf.sd);
          const pa = pt(mid, r1);
          const pb = pt(mid, r2);
          out.push('<line x1="' + n2(pa[0]) + '" y1="' + n2(pa[1]) + '" x2="' + n2(pb[0]) + '" y2="'
            + n2(pb[1]) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          const capHalf = (slot * Math.PI / 180) * r1 * (+st.capLen || 0.34);
          [[r1, pa], [r2, pb]].forEach((q) => {
            const rr = q[0];
            const q1 = pt(mid - 2.2, rr);
            const q2 = pt(mid + 2.2, rr);
            const dx = q2[0] - q1[0];
            const dy = q2[1] - q1[1];
            const len = Math.sqrt(dx * dx + dy * dy) || 1;
            const k = capHalf / len;
            out.push('<line x1="' + n2(q[0][0] - dx * k) + '" y1="' + n2(q[0][1] - dy * k)
              + '" x2="' + n2(q[0][0] + dx * k) + '" y2="' + n2(q[0][1] + dy * k) + '" stroke="'
              + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          });
        }

        /* 显著性字母：靠近柱的外端，随扇区转 */
        if (lf.letter) {
          const rl = st.invert ? R - lf.mean * u * (+st.signPos || 0.45) : lf.mean * u * (+st.signPos || 0.45);
          const p = pt(mid, rl);
          let rot = mid;
          if (rot > 90 && rot < 270) rot -= 180;
          const ty = p[1] + st.signSize * 0.34;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(ty) + '" font-size="'
            + st.signSize + '" fill="' + st.signColor + '" text-anchor="middle" font-weight="600"'
            + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(ty) + ')">'
            + esc(lf.letter) + '</text>');
        }
      });
    });

    /* ---- 径向轴（12 点方向，数字在轴右侧） ---- */
    if (st.axis) {
      const p0 = pt(a0, rOf(0));
      const p1 = pt(a0, rOf(axMax));
      out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="'
        + n2(p1[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
      ticks.forEach((v) => {
        const q = pt(a0, rOf(v));
        const q2 = pt(a0, rOf(v));
        out.push('<line x1="' + n2(q[0]) + '" y1="' + n2(q[1]) + '" x2="' + n2(q2[0] + st.tickLen)
          + '" y2="' + n2(q2[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
        out.push('<text x="' + n2(q[0] + st.tickLen + 4) + '" y="' + n2(q[1] + st.axisSize * 0.34)
          + '" font-size="' + st.axisSize + '" fill="#2B2B2B" text-anchor="start">'
          + fmtNum(v, step) + '</text>');
      });
    }

    /* ---- 扇区名 ---- */
    data.cats.forEach((c, ci) => {
      const mid = a0 + ci * sector + sector / 2;
      const p = pt(mid, R * (+st.catR || 1.06));
      const right = Math.cos((mid - 90) * Math.PI / 180) >= 0;
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.catSize
        + '" fill="' + st.catColor + '" text-anchor="' + (right ? 'start' : 'end')
        + '" dominant-baseline="middle">' + esc(c) + '</text>');
    });

    /* ---- 图例：底部横排 ---- */
    if (st.legend) {
      const items = data.series.map((s, si) => ({
        name: s,
        color: (Array.isArray(st.colors) && st.colors[si]) || pal.colors[si % pal.colors.length],
      }));
      const fs = st.legendSize;
      const kx = fs;
      const widths = items.map((it) => kx + 6 + String(it.name).length * fs * 0.62);
      const totalW = widths.reduce((a, b) => a + b, 0) + fs * 1.6 * (items.length - 1);
      let lx = cx - totalW / 2;
      const ly = cy + R + st.catSize * 2.4 + fs * 0.6;
      items.forEach((it, i) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - fs * 0.82) + '" width="' + n2(kx) + '" height="'
          + n2(fs) + '" fill="' + it.color + '"/>');
        out.push('<text x="' + n2(lx + kx + 6) + '" y="' + n2(ly) + '" font-size="' + fs
          + '" fill="#222222">' + esc(it.name) + '</text>');
        lx += widths[i] + fs * 1.6;
      });
    }

    out.push('</svg>');
    data.R = R; data.u = u; data.ticks = ticks; data.axisStepUsed = step;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['category,series,mean,sd,letter'];
    data.leaves.forEach((l) => lines.push([l.cat, l.ser, l.mean, l.sd, l.letter].join(',')));
    return lines.join('\n');
  }

  root.PEB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceStep };
})(typeof window !== 'undefined' ? window : this);
