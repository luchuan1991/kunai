/* 极坐标误差柱状图（悬垂式 · 外缘起画）内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 宽表：第一列表头 = 分组名（type），第一行 = 物质 ID（圆周类别）；
 *   · 圆周按物质 ID 等分，每个物质下若干根柱**并排**；柱从**外缘往里长**，
 *     值越大柱尖越靠近圆心（原图口径：越靠中心＝数量越大）；
 *   · 柱端画 ±误差（标准差 / 标准误 / 95% 置信区间可切），黑色虚线 + 两端横帽；
 *     误差越过 0 时外端直接贴到外缘；
 *   · 柱尖外侧写数值，字随切线方向转；
 *   · 12 点方向一根径向轴，0 在外缘、轴顶在圆心侧，刻度数字写在轴右侧（水平）；
 *   · 物质名写在圆外，切向旋转；图例在正下方居中。
 *
 * 口径（从截图量的）：
 *   圆心 (384,439)、外径 150px、最深柱尖 36px → 中心留白 ≈ 0.24R；
 *   每槽 18.9°（19 个城市），柱块约占 0.78 槽宽，柱间留白约 0.2 根宽；
 *   四组色 #D6A276 / #9E2CB1 / #7982D8 / #F1CACF（逐色取众数，各 3000+ 像素）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图四色（棕 / 紫 / 蓝 / 粉）',
      colors: ['#D6A276', '#9E2CB1', '#7982D8', '#F1CACF',
        '#5AA469', '#E3B23C', '#8C6BB1', '#4A8FB5'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '低饱和四色',
      colors: ['#C9A26E', '#9E6BA8', '#7C8CC4', '#E8C3C9',
        '#6E9C84', '#C9B078', '#8E7CA8', '#7A93A8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    errType: 'sd',        /* sd | se | ci */
    startDeg: 0,          /* 0 = 12 点起顺时针，第一个物质落在 12 点右侧 */
    blockRatio: 0.78,     /* 每个物质占槽宽的比例（余下是槽间留白） */
    barGap: 0.22,         /* 组内柱与柱之间的留白比例 */
    rimR: 1.0,            /* 柱外端所在半径（相对外径） */
    holeR: 0.24,          /* 最深柱尖能到的最小半径（中心留白） */
    strokeWidth: 0,       /* 柱描边，0 = 不描边（原图无描边） */
    strokeColor: '#FFFFFF',
    errWidth: 1.15,
    errColor: '#111111',
    errDash: '3 2.2',     /* 空串 = 实线 */
    capPx: 5.5,           /* 误差棒横帽长度（px） */
    errOverlap: true,     /* 误差越过 0 时贴到外缘 */
    valueLabel: true,
    valueSize: 6.5,
    valueColor: '#1A1A1A',
    nameSize: 9,
    nameColor: '#222222',
    nameR: 1.045,
    nameRotate: true,
    axis: true,
    axisDeg: 0,           /* 0 = 12 点方向 */
    axisSize: 6.5,
    axisColor: '#4A4A4A',
    axisStep: 0,          /* 0 = 自动 */
    axisHalo: true,       /* 刻度数字垫白边，压住柱体也读得清 */
    rim: false,
    rimColor: '#DDE2E8',
    spokes: true,
    spokeColor: '#E7ECF2',
    legend: true,
    legendSize: 10.5,
    legendGap: 16,
    centerText: '',
    centerSize: 11,
    centerColor: '#111111',
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 780,
    height: 760,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* 均匀步长：候选集里必须带 1.5 / 2.5 / 3，否则 1844 这种量级会被拉成 2000 */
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
  /* 轴顶：先定步长，再向上取整到步长的整数倍；圈数超过 6 就换更粗一档 */
  function axisOf(vmax) {
    const top = Math.max(+vmax || 0, 1e-9);
    let target = 5;
    for (let it = 0; it < 10; it++) {
      const step = niceStep(top, target);
      const cnt = Math.ceil(top / step - 1e-9);
      if (cnt >= 1 && cnt <= 6) return { step, axisMax: +(cnt * step).toFixed(10), nTick: cnt };
      target = cnt > 6 ? target - 0.5 : target + 1;
      if (target < 1) target = 1;
    }
    const step = niceStep(top, 5);
    return { step, axisMax: Math.ceil(top / step - 1e-9) * step, nTick: 6 };
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    const s = v.toFixed(Math.min(dec, 3));
    return s.replace(/\.0+$/, '');
  }

  /* 宽表：首行首格是分组列名，其余格是物质 ID；首列每行一个分组，同组多行 = 重复观测 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = {
      groups: [], items: [], leaves: [], axisMax: 0, step: 0, nTick: 0,
      empty: true, skipped: 0, nSingle: 0, groupName: 'group',
    };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    if (head.length < 2) return empty;
    /* 表头判定：首行第 2 格起必须多数不是数字（全是数字说明把数据行当表头了） */
    const headCells = head.slice(1).filter((h) => h !== '');
    if (!headCells.length) return empty;
    const headNum = headCells.filter((h) => isNum(h)).length;
    const body = (headNum > headCells.length * 0.5) ? rows : rows.slice(1);
    const items = head.slice(1).map((h, i) => h || ('C' + (i + 1)));

    const groups = [];
    const acc = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      items.forEach((nm, j) => {
        const v = r[j + 1];
        if (!isNum(v)) return;
        const key = g + '\u0001' + nm;
        if (!acc.has(key)) acc.set(key, { g, name: nm, n: 0, sum: 0, sq: 0 });
        const a = acc.get(key);
        a.n++; a.sum += +v; a.sq += (+v) * (+v);
      });
    });
    if (!acc.size) return empty;

    const leaves = [];
    let nSingle = 0;
    let vmax = 0;
    acc.forEach((a) => {
      const mean = a.sum / a.n;
      const sd = a.n > 1 ? Math.sqrt(Math.max(0, (a.sq - a.n * mean * mean) / (a.n - 1))) : 0;
      const se = a.n > 0 ? sd / Math.sqrt(a.n) : 0;
      const ci = 1.96 * se;   /* 95% 置信区间半宽（正态近似） */
      if (a.n < 2) nSingle++;
      leaves.push({ g: a.g, name: a.name, n: a.n, mean, sd, se, ci });
      if (mean + Math.max(sd, se) > vmax) vmax = mean + Math.max(sd, se);
    });

    const ax = axisOf(vmax);
    return {
      groups, items, leaves, axisMax: ax.axisMax, step: ax.step, nTick: ax.nTick,
      vmax, nGroup: groups.length, nItem: items.length,
      groupName: head[0] || 'group',
      nSingle, skipped, empty: false,
    };
  }

  function errOf(lf, type) {
    if (!lf || lf.n < 2) return 0;
    if (type === 'se') return lf.se;
    if (type === 'ci') return lf.ci;
    return lf.sd;
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || 780);
    const H = Math.max(340, +st.height || 760);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首行=物质 ID，首列=分组）</text></svg>');
      return out.join('');
    }

    /* 轴顶随误差口径变（sd / se / ci 的最大值不同），柱长与刻度一起重算 */
    let vmax = 0;
    data.leaves.forEach((lf) => {
      const v = lf.mean + errOf(lf, st.errType);
      if (v > vmax) vmax = v;
    });
    const ax = (+st.axisStep > 0)
      ? { step: +st.axisStep, axisMax: Math.ceil(vmax / +st.axisStep - 1e-9) * +st.axisStep }
      : axisOf(vmax);
    const axisMax = ax.axisMax || 1;
    const step = ax.step || 1;
    const ticks = [];
    for (let v = 0; v <= axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));

    /* ---- 版面 ---- */
    const pad = 12;
    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.8;
    }
    const legH = st.legend ? (st.legendSize * 2.4) : 0;
    const lab = st.nameSize * 2.3;                 /* 圆外名称占的边距 */
    /* 上下各留一个名称位：圆外那圈字压在留白里，别顶到图例和标题 */
    const R = Math.max(30, Math.min((W - 2 * pad - 2 * lab) / 2,
      (H - top - legH - 2 * pad) / 2 - lab));
    const cx = W / 2;
    const cy = top + pad + lab + R;
    const r0 = R * Math.max(0.05, Math.min(0.45, +st.holeR || 0.24));
    const rOut = R * Math.max(0.5, Math.min(1.05, +st.rimR || 1));
    const ry = (v) => rOut - (rOut - r0) * (Math.max(0, v) / axisMax);

    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    /* 环扇：ra = 半径小（靠圆心）那侧，rb = 半径大那侧 */
    const ann = (d0, d1, ra, rb) => {
      const big = Math.abs(d1 - d0) > 180 ? 1 : 0;
      const p1 = pt(d0, ra);
      const p2 = pt(d1, ra);
      const p3 = pt(d1, rb);
      const p4 = pt(d0, rb);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(ra) + ' ' + n2(ra) + ' 0 ' + big + ' 1 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(rb) + ' ' + n2(rb) + ' 0 ' + big + ' 0 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };
    const capDeg = (px, r) => (px / Math.max(1, r)) * 180 / Math.PI;

    const a0 = +st.startDeg || 0;
    const nI = data.items.length;
    const nG = data.groups.length;
    const slot = 360 / Math.max(1, nI);
    const blockR = Math.max(0.3, Math.min(1, +st.blockRatio || 0.78));
    const block = slot * blockR;
    const barW = block / Math.max(1, nG);
    const draw = barW * (1 - Math.max(0, Math.min(0.8, +st.barGap || 0)));
    const slotPad = (slot - block) / 2;

    /* ---- 扇格细引线 + 外缘圈 ---- */
    if (st.spokes) {
      for (let i = 0; i <= nI; i++) {
        const a = a0 + i * slot;
        const p1 = pt(a, r0 * 0.98);
        const p2 = pt(a, rOut);
        out.push('<line x1="' + n2(p1[0]) + '" y1="' + n2(p1[1]) + '" x2="' + n2(p2[0]) + '" y2="'
          + n2(p2[1]) + '" stroke="' + st.spokeColor + '" stroke-width="0.9"/>');
      }
    }
    if (st.rim) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rOut)
        + '" fill="none" stroke="' + st.rimColor + '" stroke-width="0.9"/>');
    }

    /* ---- 柱 + 误差棒 + 数值 ---- */
    const cell = {};
    data.leaves.forEach((lf) => { cell[lf.g + '\u0001' + lf.name] = lf; });
    const errTypeName = st.errType === 'se' ? '标准误差' : (st.errType === 'ci' ? '95% 置信区间' : '标准差');

    data.items.forEach((nm, i) => {
      const base = a0 + i * slot + slotPad;
      data.groups.forEach((g, j) => {
        const lf = cell[g + '\u0001' + nm];
        if (!lf) return;
        const color = (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length];
        const mid = base + (j + 0.5) * barW;
        const d0 = mid - draw / 2;
        const d1 = mid + draw / 2;
        const rTip = Math.min(rOut - 0.8, ry(lf.mean));
        out.push('<path d="' + ann(d0, d1, rTip, rOut) + '" fill="' + color + '"'
          + (+st.strokeWidth > 0 ? ' stroke="' + st.strokeColor + '" stroke-width="' + st.strokeWidth + '"' : ' stroke="none"')
          + '><title>' + esc(g) + ' · ' + esc(nm) + '：均值 ' + lf.mean.toFixed(2)
          + '，n=' + lf.n + '，' + errTypeName + '=' + errOf(lf, st.errType).toFixed(2)
          + '</title></path>');

        /* 误差棒：mean±err，越靠圆心值越大，所以 r(mean+err) < r(mean−err) */
        const err = errOf(lf, st.errType);
        if (err > 0 && +st.errWidth > 0) {
          const ri = ry(lf.mean + err);
          const ro = ry(st.errOverlap ? Math.max(0, lf.mean - err) : lf.mean - err);
          const pa = pt(mid, ri);
          const pb = pt(mid, ro);
          out.push('<line x1="' + n2(pa[0]) + '" y1="' + n2(pa[1]) + '" x2="' + n2(pb[0]) + '" y2="'
            + n2(pb[1]) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"'
            + (st.errDash ? ' stroke-dasharray="' + st.errDash + '"' : '') + '/>');
          if (+st.capPx > 0) {
            [ri, ro].forEach((r) => {
              const h = capDeg(+st.capPx, r) / 2;
              const q1 = pt(mid - h, r);
              const q2 = pt(mid + h, r);
              out.push('<line x1="' + n2(q1[0]) + '" y1="' + n2(q1[1]) + '" x2="' + n2(q2[0])
                + '" y2="' + n2(q2[1]) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
            });
          }
        }

        /* 数值：贴在柱尖稍靠外，字随切线转 */
        if (st.valueLabel && +st.valueSize > 0) {
          const len = rOut - rTip;
          const rv = Math.min(rOut - 1.5, rTip + Math.max(5.5, Math.min(11, len * 0.32)));
          const p = pt(mid, rv);
          let rot = mid;
          if (rot > 90 && rot < 270) rot += 180;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + st.valueSize * 0.34)
            + '" font-size="' + st.valueSize + '" fill="' + st.valueColor
            + '" text-anchor="middle" transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' '
            + n2(p[1]) + ')">' + fmtNum(lf.mean, step) + '</text>');
        }
      });
    });

    /* ---- 径向轴（0 在外缘，轴顶靠圆心） ---- */
    if (st.axis && +st.axisSize > 0) {
      const ad = +st.axisDeg || 0;
      const p1 = pt(ad, rOut);
      const p2 = pt(ad, r0);
      out.push('<line x1="' + n2(p1[0]) + '" y1="' + n2(p1[1]) + '" x2="' + n2(p2[0]) + '" y2="'
        + n2(p2[1]) + '" stroke="#9AA3AF" stroke-width="1"/>');
      ticks.forEach((v) => {
        const r = ry(v);
        const p = pt(ad, r);
        const t1 = pt(ad - capDeg(3, r), r);
        const t2 = pt(ad + capDeg(3, r), r);
        out.push('<line x1="' + n2(t1[0]) + '" y1="' + n2(t1[1]) + '" x2="' + n2(t2[0]) + '" y2="'
          + n2(t2[1]) + '" stroke="#9AA3AF" stroke-width="1"/>');
        out.push('<text x="' + n2(p[0] + 4.5) + '" y="' + n2(p[1] + st.axisSize * 0.34)
          + '" font-size="' + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="start"'
          + (st.axisHalo ? ' stroke="#FFFFFF" stroke-width="2.4" paint-order="stroke"' : '')
          + '>' + fmtNum(v, step) + '</text>');
      });
    }

    /* ---- 物质名（圆外，切向） ---- */
    data.items.forEach((nm, i) => {
      const mid = a0 + i * slot + slot / 2;
      const p = pt(mid, rOut * Math.max(1.01, +st.nameR || 1.045));
      let rot = mid;
      if (rot > 90 && rot < 270) rot -= 180;
      const tf = st.nameRotate
        ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + st.nameSize * 0.34) + '" font-size="'
        + st.nameSize + '" fill="' + st.nameColor + '" text-anchor="middle"' + tf + '>'
        + esc(nm) + '</text>');
    });

    /* ---- 中心文字 ---- */
    if (st.centerText) {
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy + st.centerSize * 0.34) + '" font-size="'
        + st.centerSize + '" fill="' + st.centerColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.centerText) + '</text>');
    }

    /* ---- 图例（正下方居中，横向） ---- */
    if (st.legend) {
      const sz = st.legendSize;
      const items = data.groups.map((g, j) => ({
        g,
        c: (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length],
        w: sz * 0.86 + 5 + String(g).length * sz * 0.98,
      }));
      const total = items.reduce((s, it) => s + it.w, 0) + st.legendGap * (items.length - 1);
      let lx = (W - total) / 2;
      const ly = H - legH / 2 - 2;
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - sz * 0.82) + '" width="' + n2(sz * 0.86)
          + '" height="' + n2(sz * 0.86) + '" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + sz * 0.86 + 5) + '" y="' + n2(ly) + '" font-size="' + sz
          + '" fill="#222222">' + esc(it.g) + '</text>');
        lx += it.w + st.legendGap;
      });
    }

    out.push('</svg>');
    data.R = R; data.ticks = ticks; data.stepUsed = step; data.axisUsed = axisMax;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,name,n,mean,sd,se,ci95'];
    data.leaves.forEach((l) => lines.push([l.g, l.name, l.n, l.mean.toFixed(4), l.sd.toFixed(4),
      l.se.toFixed(4), l.ci.toFixed(4)].join(',')));
    return lines.join('\n');
  }

  root.PHB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, axisOf, niceStep, errOf };
})(typeof window !== 'undefined' ? window : this);
