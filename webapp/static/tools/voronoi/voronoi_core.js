/* 维诺树状图（九宫格）内核 —— Voronoi treemap
 *
 * 结构：每个样本（Titles）一块方格 → 方格内一个圆 → 圆内两级加权 Voronoi：
 *   第一级按 Group 切，第二级在每个 Group 的格子里按 Name 再切。
 * 几何：用「幂图（power diagram）」逼近加权 Voronoi——
 *   每个站点的格子 = 圆多边形被若干半平面裁剪后的交集，权重迭代到面积匹配目标。
 */
(function (root) {
  'use strict';

  /* 原图配色：从大色块（不是图例小方块）采样，实测就是 matplotlib tab10 前 8 色，
   * 第 9/10 个分组是纯洋红与纯蓝（平台图例 Y/Z 两项）。
   * 注意：图例小方块只有 9~10px，采样会被抗锯齿拉浅（#A883C9 之类），不能当填充色。 */
  const PAL = {
    voronoi: {
      name: '原图配色（tab10）',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#FF00FF', '#0000FF',
        '#BCBD22', '#17BECF', '#AEC7E8', '#FFBB78', '#98DF8A'],
    },
    tab20: {
      name: 'Tableau 二十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF',
        '#AEC7E8', '#FFBB78', '#98DF8A', '#FF9896', '#C5B0D5',
        '#C49C94', '#F7B6D2', '#C7C7C7', '#DBDB8D', '#9EDAE5'],
    },
    set3: {
      name: '柔和三号',
      colors: ['#8DD3C7', '#FFFFB3', '#BEBADA', '#FB8072', '#80B1D3',
        '#FDB462', '#B3DE69', '#FCCDE5', '#D9D9D9', '#BC80BD',
        '#CCEBC5', '#FFED6F', '#E5C494', '#A6CEE3', '#B2DF8A'],
    },
  };
  const PALETTE_NAMES = Object.keys(PAL).reduce((o, k) => { o[k] = PAL[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    cols: 0,              /* 0 = 自动（≈√n） */
    pad: 0.075,           /* 圆与方格边的留白（占方格内空高度比例） */
    sep: 1.1,             /* 白色分隔线宽 */
    sepGroup: 1.8,        /* 一级（分组之间）分隔线宽 */
    tileBorder: '#d9d9d9',
    title: true,
    titleBand: true,      /* 标题下的浅灰条 */
    titleSize: 11,
    titleColor: '#333333',
    label: false,         /* 是否在格子里写 Name */
    labelSize: 9,
    labelMin: 4,          /* 面积占比 ≥ 这么多才写标签（%） */
    legend: true,
    legendSize: 11,
    palette: 'voronoi',
    width: 900,
    height: 600,
    /* —— 单圆版专用 —— */
    titleText: '',        /* 单圆版的图标题，留空不画 */
    ring: true,           /* 圆的外圈细线 */
    ringColor: '#e6e6e6',
    labelColor: '#333333',
    labelFloor: 6,        /* 标签最小字号：再小就不写，避免出现看不清的碎字 */
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  /* ---------------- 几何工具 ---------------- */
  function circlePoly(cx, cy, r, n) {
    const p = [];
    const N = n || 96;
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2;
      p.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]);
    }
    return p;
  }

  function polyArea(poly) {
    if (!poly || poly.length < 3) return 0;
    let s = 0;
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length];
      s += a[0] * b[1] - b[0] * a[1];
    }
    return Math.abs(s) / 2;
  }

  function polyPerim(poly) {
    let s = 0;
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length];
      s += Math.hypot(b[0] - a[0], b[1] - a[1]);
    }
    return s;
  }

  function polyCentroid(poly) {
    let a = 0, cx = 0, cy = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const cross = p[0] * q[1] - q[0] * p[1];
      a += cross; cx += (p[0] + q[0]) * cross; cy += (p[1] + q[1]) * cross;
    }
    if (Math.abs(a) < 1e-12) {
      const m = poly.reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0]);
      return [m[0] / poly.length, m[1] / poly.length];
    }
    return [cx / (3 * a), cy / (3 * a)];
  }

  function bbox(poly) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    poly.forEach((p) => {
      if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0];
      if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1];
    });
    return { x0, y0, x1, y1 };
  }

  /* 保留 a·x + b·y ≤ c 的部分 */
  function clipHalf(poly, a, b, c) {
    const out = [];
    const n = poly.length;
    if (!n) return out;
    for (let i = 0; i < n; i++) {
      const P = poly[i], Q = poly[(i + 1) % n];
      const dp = a * P[0] + b * P[1] - c;
      const dq = a * Q[0] + b * Q[1] - c;
      if (dp <= 1e-12) out.push(P);
      if ((dp < -1e-12 && dq > 1e-12) || (dp > 1e-12 && dq < -1e-12)) {
        const t = dp / (dp - dq);
        out.push([P[0] + (Q[0] - P[0]) * t, P[1] + (Q[1] - P[1]) * t]);
      }
    }
    return out;
  }

  function inPoly(poly, x, y) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi)) inside = !inside;
    }
    return inside;
  }

  /* 单个站点的幂图格子 */
  function cellOf(i, sites, poly) {
    let p = poly;
    const si = sites[i];
    for (let j = 0; j < sites.length; j++) {
      if (j === i) continue;
      const sj = sites[j];
      const a = 2 * (sj.x - si.x);
      const b = 2 * (sj.y - si.y);
      const c = (sj.x * sj.x + sj.y * sj.y - si.x * si.x - si.y * si.y) + (si.w - sj.w);
      p = clipHalf(p, a, b, c);
      if (p.length < 3) return p;
    }
    return p;
  }

  /* 在给定多边形内撒点（黄金角螺旋 + 拒绝采样） */
  function seedSites(poly, n) {
    const bb = bbox(poly);
    const cx = (bb.x0 + bb.x1) / 2, cy = (bb.y0 + bb.y1) / 2;
    const rmax = 0.5 * Math.hypot(bb.x1 - bb.x0, bb.y1 - bb.y0);
    const pts = [];
    let k = 0;
    while (pts.length < n && k < n * 400) {
      const rr = rmax * Math.sqrt((k + 0.5) / (n * 1.6));
      const th = k * 2.399963229728653;
      const x = cx + rr * Math.cos(th), y = cy + rr * Math.sin(th);
      if (inPoly(poly, x, y)) pts.push({ x: x, y: y, w: 0 });
      k++;
    }
    /* 撒不够就退回质心抖动 */
    while (pts.length < n) {
      const j = pts.length;
      pts.push({
        x: cx + (j + 1) * 1e-3 * Math.cos(j * 2.4),
        y: cy + (j + 1) * 1e-3 * Math.sin(j * 2.4),
        w: 0,
      });
    }
    return pts;
  }

  /* 迭代权重，使各格面积逼近目标面积；返回 {cells, areas, err}
   * 关键：权重按「相对误差」更新（有界、不会炸），每 5 轮做一次 Lloyd 松弛
   * （把站点挪到各自格子的质心）—— 不做松弛时小区会被挤成 0 面积且再也回不来。 */
  function solvePower(poly, values, opts) {
    const n = values.length;
    if (n === 1) return { cells: [poly], areas: [polyArea(poly)], err: 0 };
    const totalV = values.reduce((s, v) => s + v, 0) || 1;
    const totalA = polyArea(poly);
    const targets = values.map((v) => (v / totalV) * totalA);
    const sites = seedSites(poly, n);
    const bb = bbox(poly);
    const R = 0.5 * Math.hypot(bb.x1 - bb.x0, bb.y1 - bb.y0);
    const iters = (opts && opts.iters) || 400;
    const tol = (opts && opts.tol) || 0.0015;
    const cf = (opts && opts.c) || 1.0;
    let cells = [], areas = [];
    let step = 1, prevErr = Infinity, err = Infinity;

    for (let it = 0; it < iters; it++) {
      cells = new Array(n);
      areas = new Array(n);
      err = 0;
      for (let i = 0; i < n; i++) {
        cells[i] = cellOf(i, sites, poly);
        areas[i] = polyArea(cells[i]);
        err += Math.abs(targets[i] - areas[i]) / totalA;
      }
      err /= n;
      if (err < tol) break;
      for (let i = 0; i < n; i++) {
        const ratio = (targets[i] - areas[i]) / (targets[i] + areas[i] + 1e-9);  /* [-1, 1] */
        sites[i].w += cf * step * ratio * R * R;
        if (!isFinite(sites[i].w)) sites[i].w = 0;
      }
      if (err > prevErr) step *= 0.72; else step = Math.min(1, step * 1.02);
      prevErr = err;
      if (it % 5 === 0) {
        for (let i = 0; i < n; i++) {
          if (cells[i] && cells[i].length >= 3 && areas[i] > 1e-9) {
            const c = polyCentroid(cells[i]);
            sites[i].x = c[0]; sites[i].y = c[1];
          }
        }
      }
    }
    cells = new Array(n); areas = new Array(n);
    for (let i = 0; i < n; i++) {
      cells[i] = cellOf(i, sites, poly);
      areas[i] = polyArea(cells[i]);
    }
    return { cells, areas, err };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || rows.length < 2) throw new Error('至少需要一行表头 + 一行数据');
    const samples = [];
    const byTitle = new Map();
    let skipped = 0;
    const gOrder = [];

    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const title = String(r[0] == null ? '' : r[0]).trim();
      const grp = String(r[1] == null ? '' : r[1]).trim();
      const name = String(r[2] == null ? '' : r[2]).trim();
      const raw = r[3];
      const v = typeof raw === 'number' ? raw : parseFloat(String(raw == null ? '' : raw).replace(/,/g, ''));
      if (!title || !grp || !name || !isFinite(v) || v <= 0) { skipped++; continue; }

      if (!byTitle.has(title)) {
        const s = { title: title, groups: [], map: new Map(), total: 0 };
        byTitle.set(title, s); samples.push(s);
      }
      const s = byTitle.get(title);
      if (!s.map.has(grp)) {
        const g = { name: grp, parts: [], total: 0 };
        s.map.set(grp, g); s.groups.push(g);
      }
      const g = s.map.get(grp);
      g.parts.push({ name: name, value: v });
      g.total += v;
      s.total += v;
      if (gOrder.indexOf(grp) < 0) gOrder.push(grp);
    }
    if (!samples.length) throw new Error('没有可用行（需要 Titles / Group / Name / Value 且 Value > 0）');

    const nGroup = gOrder.length;
    return {
      samples: samples,
      groups: gOrder,
      nGroup: nGroup,
      nName: new Set(samples.flatMap((s) => s.groups.flatMap((g) => g.parts.map((p) => p.name)))).size,
      grand: samples.reduce((a, s) => a + s.total, 0),
      skipped: skipped,
      err: 0,
    };
  }

  /* ---------------- 渲染 ---------------- */
  function pathOf(poly) {
    if (!poly || poly.length < 3) return '';
    let d = 'M' + poly[0][0].toFixed(2) + ' ' + poly[0][1].toFixed(2);
    for (let i = 1; i < poly.length; i++) d += 'L' + poly[i][0].toFixed(2) + ' ' + poly[i][1].toFixed(2);
    return d + 'Z';
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, Math.round(st.width));
    const H = Math.max(320, Math.round(st.height));
    const n = data.samples.length;
    const cols = Math.max(1, st.cols > 0 ? Math.round(st.cols) : Math.ceil(Math.sqrt(n)));
    const rows = Math.max(1, Math.ceil(n / cols));

    const legendW = st.legend
      ? Math.min(120, 20 + Math.max(...data.groups.map((g) => String(g).length)) * st.legendSize * 0.7)
      : 0;
    const padL = 16, padR = 16, padT = 14, padB = 14;
    const availW = W - padL - padR - legendW;
    const availH = H - padT - padB;
    const tile = Math.max(40, Math.min(availW / cols, availH / rows));
    const gridW = tile * cols, gridH = tile * rows;
    const gx = padL + Math.max(0, (availW - gridW) / 2);
    const gy = padT + Math.max(0, (availH - gridH) / 2);

    const pal = (PAL[st.palette] || PAL.voronoi).colors;
    const colorOf = {};
    data.groups.forEach((g, i) => { colorOf[g] = pal[i % pal.length]; });

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const titleH = st.title ? st.titleSize + 10 : 0;
    let errSum = 0, errN = 0;

    data.samples.forEach((s, idx) => {
      const cx0 = gx + (idx % cols) * tile;
      const cy0 = gy + Math.floor(idx / cols) * tile;
      /* 方格 + 标题条 */
      out.push('<rect x="' + cx0.toFixed(2) + '" y="' + cy0.toFixed(2) + '" width="' + tile.toFixed(2)
        + '" height="' + tile.toFixed(2) + '" fill="#ffffff" stroke="' + st.tileBorder + '" stroke-width="1"/>');
      if (st.title) {
        if (st.titleBand) {
          out.push('<rect x="' + (cx0 + 0.5).toFixed(2) + '" y="' + (cy0 + 0.5).toFixed(2) + '" width="'
            + (tile - 1).toFixed(2) + '" height="' + (titleH - 1).toFixed(2) + '" fill="#fafafa"/>');
          out.push('<line x1="' + cx0.toFixed(2) + '" y1="' + (cy0 + titleH).toFixed(2) + '" x2="'
            + (cx0 + tile).toFixed(2) + '" y2="' + (cy0 + titleH).toFixed(2)
            + '" stroke="' + st.tileBorder + '" stroke-width="0.8"/>');
        }
        out.push('<text x="' + (cx0 + tile / 2).toFixed(2) + '" y="' + (cy0 + titleH * 0.72).toFixed(2)
          + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + st.titleColor
          + '" text-anchor="middle">' + esc(s.title) + '</text>');
      }

      /* 圆 */
      const inner = tile - titleH;
      const r = Math.max(8, (inner / 2) * (1 - st.pad * 2));
      const ccx = cx0 + tile / 2;
      const ccy = cy0 + titleH + inner / 2;
      const disc = circlePoly(ccx, ccy, r, 112);

      if (!s.groups.length || s.total <= 0) {
        out.push('<circle cx="' + ccx.toFixed(2) + '" cy="' + ccy.toFixed(2) + '" r="' + r.toFixed(2)
          + '" fill="none" stroke="' + st.tileBorder + '" stroke-width="1"/>');
        return;
      }

      /* 第一级：按 Group 切 */
      const gVals = s.groups.map((g) => g.total);
      const L1 = solvePower(disc, gVals, { iters: 170, tol: 0.0022 });
      errSum += L1.err; errN++;

      s.groups.forEach((g, gi) => {
        const cell = L1.cells[gi];
        if (!cell || cell.length < 3) return;
        const col = colorOf[g.name] || '#cccccc';
        /* 二级：在组格子里按 Name 切 */
        const pVals = g.parts.map((p) => p.value);
        const L2 = solvePower(cell, pVals, { iters: 110, tol: 0.004 });
        L2.cells.forEach((sub, si) => {
          if (!sub || sub.length < 3) return;
          out.push('<path d="' + pathOf(sub) + '" fill="' + col + '" stroke="#ffffff" stroke-width="'
            + st.sep + '" stroke-linejoin="round"/>');
          if (st.label) {
            const ar = polyArea(sub) / (Math.PI * r * r) * 100;
            if (ar >= st.labelMin) {
              const c = polyCentroid(sub);
              out.push('<text x="' + c[0].toFixed(2) + '" y="' + (c[1] + st.labelSize * 0.35).toFixed(2)
                + '" font-size="' + st.labelSize + '" fill="#ffffff" text-anchor="middle">'
                + esc(g.parts[si].name) + '</text>');
            }
          }
        });
        /* 一级边界再加一道粗白线 */
        out.push('<path d="' + pathOf(cell) + '" fill="none" stroke="#ffffff" stroke-width="'
          + st.sepGroup + '" stroke-linejoin="round"/>');
      });
    });

    /* 图例 */
    if (st.legend) {
      const lx = gx + gridW + 14;
      const itemH = st.legendSize * 1.5;
      const sq = Math.max(7, Math.round(st.legendSize * 0.85));
      const legendH = data.groups.length * itemH;
      let ly = gy + Math.max(0, (gridH - legendH) / 2) + itemH * 0.5;
      data.groups.forEach((g) => {
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + (ly - sq / 2).toFixed(2) + '" width="' + sq
          + '" height="' + sq + '" fill="' + (colorOf[g] || '#ccc') + '"/>');
        out.push('<text x="' + (lx + sq + 6).toFixed(2) + '" y="' + (ly + st.legendSize * 0.35).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
        ly += itemH;
      });
    }

    out.push('</svg>');
    data.err = errN ? errSum / errN : 0;
    data.tiles = n;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['Titles,Group,Name,Value'];
    data.samples.forEach((s) => {
      s.groups.forEach((g) => {
        g.parts.forEach((p) => lines.push([s.title, g.name, p.name, p.value].join(',')));
      });
    });
    return lines.join('\n');
  }

  /* ---------------- 单圆版（三列：Group / Name / Value） ---------------- */
  function parseRows3(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const isNum = (v) => {
      const n = typeof v === 'number' ? v : parseFloat(String(v == null ? '' : v).replace(/,/g, ''));
      return isFinite(n);
    };
    /* 第一行第三列不是数字就当表头 */
    const start = rows[0] && isNum(rows[0][2]) ? 0 : 1;

    const s = { title: '', groups: [], map: new Map(), total: 0 };
    let skipped = 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const grp = String(r[0] == null ? '' : r[0]).trim();
      const name = String(r[1] == null ? '' : r[1]).trim();
      const raw = r[2];
      const v = typeof raw === 'number' ? raw : parseFloat(String(raw == null ? '' : raw).replace(/,/g, ''));
      if (!grp || !name || !isFinite(v) || v <= 0) { skipped++; continue; }
      if (!s.map.has(grp)) {
        const g = { name: grp, parts: [], total: 0 };
        s.map.set(grp, g); s.groups.push(g);
      }
      const g = s.map.get(grp);
      g.parts.push({ name: name, value: v });
      g.total += v;
      s.total += v;
    }
    if (!s.groups.length) throw new Error('没有可用行（Group / Name 不能为空，Value 必须 > 0）');
    const gOrder = s.groups.map((g) => g.name);
    return {
      samples: [s],
      groups: gOrder,
      nGroup: gOrder.length,
      nName: new Set(s.groups.flatMap((g) => g.parts.map((p) => p.name))).size,
      grand: s.total,
      skipped: skipped,
      err: 0,
      single: true,
    };
  }

  /* 点到多边形边界的最近距离（用作「质心处的内切半径」） */
  function distToBoundary(poly, x, y) {
    let best = Infinity;
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length];
      const vx = b[0] - a[0], vy = b[1] - a[1];
      const L2 = vx * vx + vy * vy;
      let t = L2 > 1e-12 ? ((x - a[0]) * vx + (y - a[1]) * vy) / L2 : 0;
      t = Math.max(0, Math.min(1, t));
      const dx = x - (a[0] + vx * t), dy = y - (a[1] + vy * t);
      const d = Math.hypot(dx, dy);
      if (d < best) best = d;
    }
    return best;
  }

  /* 文字宽度粗估（拉丁字符为主） */
  function textW(s, size) { return String(s).length * size * 0.60; }

  function renderSingle(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(380, Math.round(st.width));
    const H = Math.max(300, Math.round(st.height));
    const pal = (PAL[st.palette] || PAL.voronoi).colors;
    const colorOf = {};
    data.groups.forEach((g, i) => { colorOf[g] = pal[i % pal.length]; });

    const s = data.samples[0];
    const titleText = String(st.titleText == null ? '' : st.titleText).trim();
    const titleH = titleText ? st.titleSize + 12 : 0;

    const legendW = st.legend
      ? Math.min(110, 20 + Math.max(...data.groups.map((g) => String(g).length)) * st.legendSize * 0.72)
      : 0;
    const padL = 18, padR = 18;
    const availW = W - padL - padR - legendW;
    const availH = H - 16 - titleH;
    const r = Math.max(20, Math.min(availW, availH) / 2 * (1 - st.pad * 2));
    const ccx = padL + availW / 2;
    const ccy = 8 + titleH + availH / 2;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor
        + '" text-anchor="middle">' + esc(titleText) + '</text>');
    }

    const disc = circlePoly(ccx, ccy, r, 132);
    if (st.ring) {
      out.push('<circle cx="' + ccx.toFixed(2) + '" cy="' + ccy.toFixed(2) + '" r="' + r.toFixed(2)
        + '" fill="#ffffff" stroke="' + st.ringColor + '" stroke-width="1"/>');
    }

    const gVals = s.groups.map((g) => g.total);
    const L1 = solvePower(disc, gVals, { iters: 260, tol: 0.0018 });
    const circleArea = polyArea(disc);

    s.groups.forEach((g, gi) => {
      const cell = L1.cells[gi];
      if (!cell || cell.length < 3) return;
      const col = colorOf[g.name] || '#cccccc';
      const L2 = solvePower(cell, g.parts.map((p) => p.value), { iters: 160, tol: 0.003 });
      L2.cells.forEach((sub, si) => {
        if (!sub || sub.length < 3) return;
        out.push('<path d="' + pathOf(sub) + '" fill="' + col + '" stroke="#ffffff" stroke-width="'
          + st.sep + '" stroke-linejoin="round"/>');
        if (!st.label) return;
        const ar = polyArea(sub) / circleArea * 100;
        if (ar < st.labelMin) return;
        const part = g.parts[si];
        const c = polyCentroid(sub);
        /* 用「质心到边界的最短距离」当内切半径：细长格子里 dmin 很小 → 直接跳过，
         * 宁可少写一条标签，也不让文字压到相邻格子上（平台原图会溢出）。 */
        const dmin = distToBoundary(sub, c[0], c[1]);
        if (dmin < 3) return;
        let size = st.labelSize;
        /* 1.6×dmin 而不是 2×dmin：质心往往不在格子的正中，留一点余量，
         * 否则文字末端会压到白色分隔线上（实测「Nancy」就擦线了）。 */
        const fits = (sz) => textW(part.name, sz) <= 1.6 * dmin
          && textW(part.value, sz) <= 1.6 * dmin
          && sz * 2.6 <= 2 * dmin;
        const floor = Math.max(4.5, Math.min(10, st.labelFloor || 6));
        while (size > floor && !fits(size)) size *= 0.9;
        if (!fits(size)) return;
        out.push('<text x="' + c[0].toFixed(2) + '" y="' + (c[1] - size * 0.30).toFixed(2)
          + '" font-size="' + size.toFixed(1) + '" fill="' + st.labelColor
          + '" text-anchor="middle">' + esc(part.name) + '</text>');
        out.push('<text x="' + c[0].toFixed(2) + '" y="' + (c[1] + size * 1.05).toFixed(2)
          + '" font-size="' + size.toFixed(1) + '" fill="' + st.labelColor
          + '" text-anchor="middle">' + esc(part.value) + '</text>');
      });
      out.push('<path d="' + pathOf(cell) + '" fill="none" stroke="#ffffff" stroke-width="'
        + st.sepGroup + '" stroke-linejoin="round"/>');
    });

    if (st.legend) {
      const lx = padL + availW + 12;
      const itemH = st.legendSize * 1.5;
      const sq = Math.max(7, Math.round(st.legendSize * 0.85));
      const legendH = data.groups.length * itemH;
      let ly = ccy - legendH / 2 + itemH * 0.5;
      data.groups.forEach((g) => {
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + (ly - sq / 2).toFixed(2) + '" width="' + sq
          + '" height="' + sq + '" fill="' + (colorOf[g] || '#ccc') + '"/>');
        out.push('<text x="' + (lx + sq + 6).toFixed(2) + '" y="' + (ly + st.legendSize * 0.35).toFixed(2)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
        ly += itemH;
      });
    }
    out.push('</svg>');
    data.err = L1.err;
    data.circleR = r;
    return out.join('');
  }

  root.VTM = {
    DEFAULT_STYLE, PALETTES: PAL, PALETTE_NAMES,
    parseRows, render, parseRows3, renderSingle, toCsv,
    /* 便于自检 */
    polyArea, solvePower, circlePoly,
  };
})(typeof window !== 'undefined' ? window : this);
