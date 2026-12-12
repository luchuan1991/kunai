/* 极坐标误差柱状图（多组 · 均值±误差）内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 圆周按分组等分，组内按名称再等分成若干扇格；
 *   · 每个分组一整片**淡色底纹**（同组柱色混白 80%），从中心孔铺到外环内沿；
 *   · 柱从中心孔往外长到均值，柱色=分组色，黑色描边；
 *   · 柱端画 ±误差（标准差 / 标准误差可切），两端带横帽；
 *   · 外圈一条**分组色环带**；同心虚线圆 + 扇格边界虚线；
 *   · 径向轴在正下方，刻度 0/5/10/…/25，数字写在轴右侧；中心孔里写数值列名。
 *
 * 口径（从截图量的）：
 *   圆心 (548.5,475.5)、外径 240、中心孔 36（0.15R）、外环带 0.93~1.0R、柱区到 0.90R；
 *   三组色 #3A4892 / #ED0000 / #008B45，底纹=柱色混白 80%（#ED0000 → (251,204,204) 实测吻合）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图三色（蓝 / 红 / 绿）',
      colors: ['#3A4892', '#ED0000', '#008B45', '#E8A33D', '#7A4E8C', '#2F7FBF', '#B15928', '#546E7A'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '低饱和四色',
      colors: ['#5B6E9E', '#C0504D', '#4F8A5B', '#C89B4A', '#7E6E9E', '#4A8A96', '#9A6B4F', '#6E6E6E'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    errType: 'sd',        /* sd | se */
    startDeg: 0,          /* 0 = 12 点起顺时针；分组按数据首次出现排 */
    holeR: 0.15,
    barOuter: 0.90,
    ringInner: 0.93,
    ringOuter: 1.0,
    trackTint: 0.8,       /* 底纹 = 柱色混白多少 */
    barWidth: 0.86,
    gapDeg: 0,
    strokeColor: '#111111',
    strokeWidth: 1.5,
    errColor: '#111111',
    errWidth: 1.6,
    capLen: 0.3,
    grid: true,
    gridColor: '#B9B9B9',
    gridDash: '3 3',
    spokes: true,
    axisDeg: 180,         /* 径向轴角度：180 = 正下方（原图） */
    axisSize: 10,
    tickStep: 0,          /* 0 = 自动 */
    centerText: '',       /* 空 = 用数值列名 */
    centerSize: 16,
    centerColor: '#111111',
    nameSize: 10,
    nameColor: '#1A1A1A',
    nameR: 1.07,
    nameRotate: true,
    groupLabel: true,
    groupSize: 12,
    legend: true,
    legendSize: 12,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 820,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const v = parseInt(s, 16);
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
  }
  function mixWhite(hex, t) {
    const c = hex2rgb(hex);
    const k = Math.max(0, Math.min(1, t));
    return '#' + c.map((x) => {
      const v = Math.round(x + (255 - x) * k);
      return ('0' + v.toString(16)).slice(-2);
    }).join('').toUpperCase();
  }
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

  /* 长表：分组 / 名称 / 数值（多行=重复观测，自动聚合成 均值±sd，se=sd/√n） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { groups: [], names: [], leaves: [], axisMax: 0, empty: true, skipped: 0, nGroup: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const hasHead = low.some((h) => /^(group|name|value|分组|名称|值|数值)/.test(h));
    const find = (re, dflt) => { for (let i = 0; i < low.length; i++) { if (re.test(low[i])) return i; } return dflt; };
    const iGrp = hasHead ? find(/^(group|分组|组别)$/, 0) : 0;
    const iName = hasHead ? find(/^(name|名称|类别|item|label)$/, 1) : 1;
    let iVal = hasHead ? find(/^(value|值|数值|count|mean)$/, 2) : 2;
    if (iVal === iGrp || iVal === iName || !(rows.length > 1 && isNum((rows[1] || [])[iVal]))) {
      for (let j = 0; j < nCol; j++) {
        if (j === iGrp || j === iName) continue;
        if (rows.length > 1 && isNum((rows[1] || [])[j])) { iVal = j; break; }
      }
    }
    const body = hasHead ? rows.slice(1) : rows;

    const groups = [];
    const names = [];
    const acc = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[iGrp] == null ? '' : r[iGrp]).trim();
      const nm = String(r[iName] == null ? '' : r[iName]).trim();
      const v = r[iVal];
      if (!g || !nm || !isNum(v)) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      if (names.indexOf(nm) < 0) names.push(nm);
      const key = g + '\u0001' + nm;
      if (!acc.has(key)) acc.set(key, { g, name: nm, n: 0, sum: 0, sq: 0 });
      const a = acc.get(key);
      a.n++; a.sum += +v; a.sq += (+v) * (+v);
    });
    if (!acc.size) return empty;

    const leaves = [];
    let vmax = 0;
    acc.forEach((a) => {
      const mean = a.sum / a.n;
      const sd = a.n > 1 ? Math.sqrt(Math.max(0, (a.sq - a.n * mean * mean) / (a.n - 1))) : 0;
      const se = a.n > 0 ? sd / Math.sqrt(a.n) : 0;
      leaves.push({ g: a.g, name: a.name, n: a.n, mean, sd, se });
      if (mean + Math.max(sd, se) > vmax) vmax = mean + Math.max(sd, se);
    });

    const step = niceStep(Math.max(vmax, 1), 5);
    const axisMax = Math.ceil(vmax / step - 1e-9) * step;
    return {
      groups, names, leaves, axisMax, step, vmax,
      nGroup: groups.length, nName: names.length,
      valueName: hasHead && head[iVal] ? head[iVal] : 'value',
      skipped, empty: false,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（分组 / 名称 / 数值 三列）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const legW = st.legend ? Math.max(96, Math.round(st.legendSize * 8)) : 14;
    const pad = 16;
    const cx = pad + (W - legW - pad * 2) / 2;
    const cy = top + (H - top - pad) / 2;
    const R = Math.min(W - legW - pad * 2, H - top - pad) / 2 - st.nameSize * 2.1;
    const r0 = R * (+st.holeR || 0.15);
    const rBarMax = R * (+st.barOuter || 0.9);
    const rRing0 = R * (+st.ringInner || 0.93);
    const rRing1 = R * (+st.ringOuter || 1.0);
    const span = rBarMax - r0;
    const ry = (v) => r0 + (v / (data.axisMax || 1)) * span;

    const step = +st.tickStep > 0 ? +st.tickStep : data.step;
    const ticks = [];
    for (let v = 0; v <= data.axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));

    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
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

    const nG = data.groups.length;
    const sector = 360 / nG;
    const gap = Math.max(0, +st.gapDeg || 0) / 2;

    /* 每组的名称列表（按出现顺序） */
    const namesOf = {};
    data.groups.forEach((g) => { namesOf[g] = []; });
    data.leaves.forEach((l) => { if (namesOf[l.g].indexOf(l.name) < 0) namesOf[l.g].push(l.name); });

    /* ---- 分组底纹 + 外环带 ---- */
    data.groups.forEach((g, gi) => {
      const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
      const d0 = a0 + gi * sector + gap;
      const d1 = a0 + (gi + 1) * sector - gap;
      out.push('<path d="' + ann(d0, d1, r0, rRing0) + '" fill="' + mixWhite(color, +st.trackTint || 0.8)
        + '" stroke="none"/>');
      out.push('<path d="' + ann(d0, d1, rRing0, rRing1) + '" fill="' + color + '" stroke="none"/>');
    });

    /* ---- 虚线网格：同心圆 + 扇格边界 ---- */
    if (st.grid) {
      ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(ry(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="1" stroke-dasharray="' + st.gridDash + '"/>');
      });
    }
    if (st.spokes) {
      data.groups.forEach((g, gi) => {
        const n = namesOf[g].length || 1;
        for (let k = 0; k <= n; k++) {
          const a = a0 + gi * sector + (k / n) * sector;
          const p1 = pt(a, r0);
          const p2 = pt(a, rRing0);
          out.push('<line x1="' + n2(p1[0]) + '" y1="' + n2(p1[1]) + '" x2="' + n2(p2[0]) + '" y2="'
            + n2(p2[1]) + '" stroke="' + st.gridColor + '" stroke-width="1" stroke-dasharray="'
            + st.gridDash + '"/>');
        }
      });
    }

    /* ---- 柱 + 误差棒 ---- */
    data.groups.forEach((g, gi) => {
      const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
      const n = namesOf[g].length || 1;
      const slot = sector / n;
      const half = slot * (+st.barWidth || 0.86) / 2;
      namesOf[g].forEach((nm, k) => {
        const lf = data.leaves.find((l) => l.g === g && l.name === nm);
        if (!lf) return;
        const mid = a0 + gi * sector + (k + 0.5) * slot;
        const d0 = mid - half + gap;
        const d1 = mid + half - gap;
        if (d1 <= d0) return;
        const rTip = Math.max(r0 + 0.6, ry(lf.mean));
        out.push('<path d="' + ann(d0, d1, r0, rTip) + '" fill="' + color + '" stroke="' + st.strokeColor
          + '" stroke-width="' + (+st.strokeWidth || 0) + '"><title>' + esc(g) + ' · ' + esc(nm)
          + '：均值 ' + lf.mean.toFixed(3) + '，n=' + lf.n + '，sd=' + lf.sd.toFixed(3)
          + (st.errType === 'se' ? '，se=' + lf.se.toFixed(3) : '') + '</title></path>');

        const err = st.errType === 'se' ? lf.se : lf.sd;
        if (err > 0 && +st.errWidth > 0) {
          const r1 = ry(Math.max(0, lf.mean - err));
          const r2 = ry(lf.mean + err);
          const pa = pt(mid, r1);
          const pb = pt(mid, r2);
          out.push('<line x1="' + n2(pa[0]) + '" y1="' + n2(pa[1]) + '" x2="' + n2(pb[0]) + '" y2="'
            + n2(pb[1]) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          const capHalf = (slot * Math.PI / 180) * r1 * (+st.capLen || 0.5);
          [[r1], [r2]].forEach((q) => {
            const q1 = pt(mid - 2.2, q[0]);
            const q2 = pt(mid + 2.2, q[0]);
            const dx = q2[0] - q1[0];
            const dy = q2[1] - q1[1];
            const len = Math.sqrt(dx * dx + dy * dy) || 1;
            const kk = capHalf / len;
            const mx = (q1[0] + q2[0]) / 2;
            const my = (q1[1] + q2[1]) / 2;
            out.push('<line x1="' + n2(mx - dx * kk) + '" y1="' + n2(my - dy * kk) + '" x2="'
              + n2(mx + dx * kk) + '" y2="' + n2(my + dy * kk) + '" stroke="' + st.errColor
              + '" stroke-width="' + st.errWidth + '"/>');
          });
        }
      });
    });

    /* ---- 径向轴 ---- */
    if (st.axisSize > 0) {
      const ad = +st.axisDeg || 0;
      const p1 = pt(ad, r0);
      const p2 = pt(ad, rRing0);
      out.push('<line x1="' + n2(p1[0]) + '" y1="' + n2(p1[1]) + '" x2="' + n2(p2[0]) + '" y2="'
        + n2(p2[1]) + '" stroke="#6E6E6E" stroke-width="1"/>');
      ticks.forEach((v) => {
        const q = pt(ad, ry(v));
        out.push('<text x="' + n2(q[0] + 6) + '" y="' + n2(q[1] + st.axisSize * 0.34) + '" font-size="'
          + st.axisSize + '" fill="#4A4A4A" text-anchor="start">' + fmtNum(v, step) + '</text>');
      });
    }

    /* ---- 名称标签（外圈，切向） ---- */
    data.groups.forEach((g, gi) => {
      const n = namesOf[g].length || 1;
      const slot = sector / n;
      namesOf[g].forEach((nm, k) => {
        const mid = a0 + gi * sector + (k + 0.5) * slot;
        const p = pt(mid, R * (+st.nameR || 1.06));
        let rot = mid;
        if (rot > 90 && rot < 270) rot -= 180;
        const tf = st.nameRotate
          ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.nameSize
          + '" fill="' + st.nameColor + '" text-anchor="middle"' + tf + '>' + esc(nm) + '</text>');
      });
    });

    /* ---- 分组名（组中点，稍大） ---- */
    if (st.groupLabel) {
      data.groups.forEach((g, gi) => {
        const mid = a0 + gi * sector + 2.2;   /* 原图把组名放在组的起点上 */
        const p = pt(mid, R * 1.02);
        let rot = mid;
        if (rot > 90 && rot < 270) rot -= 180;
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.groupSize
          + '" fill="#111111" font-weight="700" text-anchor="middle"'
          + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')">'
          + esc(g) + '</text>');
      });
    }

    /* ---- 中心孔 + 文字 ---- */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(r0 - 1) + '" fill="#FFFFFF"/>');
    const ctext = st.centerText || data.valueName;
    if (ctext) {
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy + st.centerSize * 0.34) + '" font-size="'
        + st.centerSize + '" fill="' + st.centerColor + '" text-anchor="middle" font-weight="700">'
        + esc(ctext) + '</text>');
    }

    /* ---- 图例 ---- */
    if (st.legend) {
      const lx = W - legW - pad + 8;
      let ly = cy - (nG * st.legendSize * 1.9) / 2;
      data.groups.forEach((g, gi) => {
        const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.82) + '" width="'
          + n2(st.legendSize) + '" height="' + n2(st.legendSize) + '" fill="' + color + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 6) + '" y="' + n2(ly) + '" font-size="'
          + st.legendSize + '" fill="#222222">' + esc(g) + '</text>');
        ly += st.legendSize * 1.9;
      });
    }

    out.push('</svg>');
    data.R = R; data.ticks = ticks; data.stepUsed = step;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,name,n,mean,sd,se,err'];
    data.leaves.forEach((l) => lines.push([l.g, l.name, l.n, l.mean.toFixed(4), l.sd.toFixed(4),
      l.se.toFixed(4), (l.sd || 0).toFixed(4)].join(',')));
    return lines.join('\n');
  }

  root.PRB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, mixWhite, niceStep };
})(typeof window !== 'undefined' ? window : this);
