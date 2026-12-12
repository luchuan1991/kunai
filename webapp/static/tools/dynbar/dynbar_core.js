/* 动态复合柱状图内核（animated grouped bars + pie）
 *
 * 输入：四列 Time / 组名 / 系列名 / 数值（长表）。
 * 输出：按年份切换的分组柱状图，右上角一个饼图给出该年三个系列的合计；
 *       底部时间轴可播放、可拖动。
 *
 * 口径
 * ----
 * 1. **纵轴全程固定**（用所有年份的极值定刻度）。轴跟着每帧缩放的话，
 *    "柱子变高"可能只是轴变矮了，读出来的趋势是假的。
 * 2. 帧间插值只是视觉过渡（smoothstep），不代表测到了中间年份；年份标签
 *    取最近的整年。
 * 3. 饼图 = 当前帧各系列在 10 个组上的**合计**，与柱子同源；不要拿饼的面积
 *    去和柱子的高度比，两者量纲不同。
 * 4. 每帧导出的是**当前帧**静态图，动画本身进不了 PDF/SVG。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（蓝 / 绿 / 橙）', colors: ['#58B2FF', '#02B84A', '#FF7031', '#9C6ADE', '#F2C230'] },
    soft: { name: '柔和', colors: ['#8FC3F0', '#7CC79A', '#F3A46B', '#B49BE0', '#EBD08A'] },
    vivid: { name: '浓烈', colors: ['#1E88E5', '#00C853', '#FF5722', '#8E24AA', '#FDD835'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 960, height: 560,
    scheme: 'platform', seriesColors: {},
    barRatio: 0.8,                /* 组内簇宽占槽位比例 */
    grid: true, gridColor: '#eceff4',
    tickCount: 5, tickSize: 9, tickColor: '#3a4252',
    catSize: 9.5, catColor: '#2f3542',
    legendSize: 9, legend: true,
    pie: true, pieR: 46,
    timeline: true, tlSize: 8.5, speed: 3, loop: true,
    showYear: false, yearSize: 26, yearColor: '#dfe4ec',
    xlab: 'X轴', ylab: '', axisTitleSize: 10,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.op != null ? ' opacity="' + o.op + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function textW(txt, fs) {
    let w = 0;
    String(txt).split('').forEach((ch) => {
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += 1.0;
      else if (ch === ' ') w += 0.3;
      else if (/[A-Z0-9]/.test(ch)) w += 0.62;
      else w += 0.52;
    });
    return w * fs;
  }
  function fmt(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v));
    return s.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < cand.length; i++) if (f <= cand[i] + 1e-9) return +(mag * cand[i]).toFixed(10);
    return mag * 10;
  }
  function smooth(t) { return t * t * (3 - 2 * t); }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const lower = head.map((h) => h.toLowerCase());
    const find = (re) => lower.findIndex((h) => re.test(h));
    let iT = find(/^(time|year|年份|时间|年)$/);
    let iV = find(/^(value|数值|值|count)$/);
    if (iT < 0) iT = 0;
    if (iV < 0) iV = head.length - 1;

    const rest = [];
    for (let j = 0; j < head.length; j++) if (j !== iT && j !== iV) rest.push(j);
    if (rest.length < 2) throw new Error('除时间与数值外，还需要「组」和「系列」两列');

    /* 哪一列是系列：优先看取值是否像 series1/2/3，其次看列名，最后看谁的不同值更少 */
    const uniq = (j) => {
      const s = new Set();
      for (let i = 1; i < t.length; i++) {
        const v = String(t[i][j] == null ? '' : t[i][j]).trim();
        if (v) s.add(v);
      }
      return Array.from(s);
    };
    let iS = -1;
    rest.forEach((j) => { if (iS < 0 && uniq(j).every((v) => /^series/i.test(v))) iS = j; });
    if (iS < 0) {
      rest.forEach((j) => { if (iS < 0 && /series|指标|系列/.test(lower[j])) iS = j; });
    }
    if (iS < 0) {
      const a = rest[0], b = rest[1];
      iS = uniq(a).length <= uniq(b).length ? a : b;
    }
    const iG = rest.filter((j) => j !== iS)[0];

    const years = [], groups = [], series = [], cell = {};
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const yr = String(t[i][iT] == null ? '' : t[i][iT]).trim();
      const g = String(t[i][iG] == null ? '' : t[i][iG]).trim();
      const s = String(t[i][iS] == null ? '' : t[i][iS]).trim();
      if (!yr || !g || !s || !isNum(t[i][iV])) { skipped++; continue; }
      const v = parseFloat(t[i][iV]);
      if (years.indexOf(yr) < 0) years.push(yr);
      if (groups.indexOf(g) < 0) groups.push(g);
      if (series.indexOf(s) < 0) series.push(s);
      if (!cell[yr]) cell[yr] = {};
      if (!cell[yr][g]) cell[yr][g] = {};
      cell[yr][g][s] = (cell[yr][g][s] || 0) + v;
    }
    if (!years.length) throw new Error('没有可用的年份');
    if (series.length < 2) throw new Error('系列少于 2 个，这张图没有意义');

    /* 年份按数值/字典序排，避免 2008 排在 2020 后面 */
    years.sort((a, b) => (isNum(a) && isNum(b) ? parseFloat(a) - parseFloat(b) : String(a).localeCompare(String(b))));

    let vmax = 0;
    years.forEach((y) => groups.forEach((g) => series.forEach((s) => {
      const v = (cell[y][g] || {})[s] || 0;
      if (v > vmax) vmax = v;
    })));
    return {
      years: years, groups: groups, series: series, cell: cell,
      nF: years.length, nG: groups.length, nS: series.length, vmax: vmax,
      skipped: skipped,
    };
  }

  function colorOf(st, name, idx) {
    if (st.seriesColors && st.seriesColors[name]) return st.seriesColors[name];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* 当前 pos（浮点帧）→ { 取整年份, 插值矩阵, 各系列合计 } */
  function frameAt(model, pos) {
    const maxP = model.nF - 1;
    const p = Math.max(0, Math.min(maxP, pos));
    const f0 = Math.floor(p), f1 = Math.min(maxP, f0 + 1);
    const k = smooth(f1 - f0 < 1e-9 ? 0 : p - f0);
    const y0 = model.years[f0], y1 = model.years[f1];
    const mat = model.groups.map((g) => model.series.map((s) => {
      const a = (model.cell[y0] && model.cell[y0][g] ? model.cell[y0][g][s] : 0) || 0;
      const b = (model.cell[y1] && model.cell[y1][g] ? model.cell[y1][g][s] : 0) || 0;
      return a + (b - a) * k;
    }));
    const totals = model.series.map((s, j) => mat.reduce((acc, row) => acc + row[j], 0));
    return { pos: p, f0: f0, f1: f1, k: k, yearIdx: Math.round(p), mat: mat, totals: totals };
  }

  /* ---------------- 出图 ---------------- */
  function render(model, stIn, posIn, playing) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(560, +st.width || 960), H = Math.max(360, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9;
    const cs = +st.catSize || 9.5;
    const fr = frameAt(model, posIn == null ? 0 : posIn);

    const tlH = st.timeline === false ? 0 : 62;
    const mb = 46 + tlH;
    const ml = 58;
    const mr = (st.legend === false ? 20 : 92) + (st.pie ? 0 : 0);
    const mt = (st.title ? 44 : 18) + 8;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    const gmax = Math.max(1e-9, model.vmax);
    const step = niceStep(gmax, Math.max(2, +st.tickCount || 5));
    const top = Math.ceil(gmax / step) * step;
    const Y = (v) => Bt - (Math.max(0, Math.min(top, v)) / top) * (Bt - Tp);

    const slot = (R - L) / Math.max(1, model.nG);
    const cluster = slot * Math.max(0.2, Math.min(0.95, +st.barRatio || 0.8));
    const bw = cluster / Math.max(1, model.nS) * 0.86;
    const gap = (cluster - bw * model.nS) / Math.max(1, model.nS - 1);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格 + y 刻度（全程固定） */
    for (let v = 0; v <= top + 1e-9; v += step) {
      const y = Y(v);
      if (st.grid !== false && v > 0) {
        out.push('<line x1="' + r2(L) + '" y1="' + r2(y) + '" x2="' + r2(R) + '" y2="' + r2(y)
          + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
      }
      out.push(T(L - 9, y + ts * 0.33, fmt(v), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
      }));
    }

    /* 柱子 */
    model.groups.forEach((g, i) => {
      const cx = L + slot * (i + 0.5);
      const x0 = cx - cluster / 2;
      model.series.forEach((s, j) => {
        const v = fr.mat[i][j];
        const h = Bt - Y(v);
        if (!(h > 0)) return;
        const x = x0 + j * (bw + gap);
        out.push('<rect x="' + r2(x) + '" y="' + r2(Y(v)) + '" width="' + r2(bw) + '" height="' + r2(h)
          + '" fill="' + esc(colorOf(st, s, j)) + '"><title>'
          + esc(model.years[fr.yearIdx] + ' · ' + g + ' · ' + s + ' = ' + fmt(v)) + '</title></rect>');
      });
      out.push(T(cx, Bt + cs * 1.7, g, {
        size: cs, font: font, fill: st.catColor || '#2f3542', anchor: 'middle',
      }));
    });

    /* 基线 */
    out.push('<line x1="' + r2(L) + '" y1="' + r2(Bt) + '" x2="' + r2(R) + '" y2="' + r2(Bt)
      + '" stroke="#c9ced8" stroke-width="1"/>');

    /* 年份水印（可选，压在柱子上层但很淡） */
    if (st.showYear) {
      out.push(T(L + 6, Tp + (+st.yearSize || 26), String(model.years[fr.yearIdx]), {
        size: +st.yearSize || 26, font: font, fill: st.yearColor || '#dfe4ec',
        anchor: 'start', weight: '700',
      }));
    }

    /* 饼图：当前帧各系列合计 */
    if (st.pie) {
      const pr = Math.max(18, Math.min(90, +st.pieR || 46));
      const pcx = R - pr - 42, pcy = Tp + pr + 12;
      const total = fr.totals.reduce((a, b) => a + b, 0) || 1;
      out.push('<circle cx="' + r2(pcx) + '" cy="' + r2(pcy) + '" r="' + r2(pr + 7)
        + '" fill="#ffffff" fill-opacity="0.94"/>');
      let a0 = -Math.PI / 2;
      const arcs = [];
      model.series.forEach((s, j) => {
        const frac = fr.totals[j] / total;
        const a1 = a0 + frac * Math.PI * 2;
        const big = a1 - a0 > Math.PI ? 1 : 0;
        const p0 = [pcx + Math.cos(a0) * pr, pcy + Math.sin(a0) * pr];
        const p1 = [pcx + Math.cos(a1) * pr, pcy + Math.sin(a1) * pr];
        if (frac > 0.999) {
          out.push('<circle cx="' + r2(pcx) + '" cy="' + r2(pcy) + '" r="' + r2(pr)
            + '" fill="' + esc(colorOf(st, s, j)) + '"/>');
        } else if (frac > 0.0001) {
          out.push('<path d="M' + r2(pcx) + ' ' + r2(pcy) + ' L' + r2(p0[0]) + ' ' + r2(p0[1])
            + ' A' + r2(pr) + ' ' + r2(pr) + ' 0 ' + big + ' 1 ' + r2(p1[0]) + ' ' + r2(p1[1]) + ' Z" fill="'
            + esc(colorOf(st, s, j)) + '"><title>' + esc(s + ' 合计 ' + fmt(fr.totals[j])) + '</title></path>');
        }
        arcs.push({ s: s, j: j, a0: a0, a1: a1, frac: frac });
        a0 = a1;
      });
      /* 标签：沿中角外推，左侧右对齐、右侧左对齐 */
      arcs.forEach((arc) => {
        if (arc.frac < 0.02) return;
        const am = (arc.a0 + arc.a1) / 2;
        const lx = pcx + Math.cos(am) * (pr + 10);
        const ly = pcy + Math.sin(am) * (pr + 10);
        const right = Math.cos(am) >= 0;
        const txt = arc.s + ' ' + fmt(fr.totals[arc.j]);
        out.push(T(lx + (right ? 4 : -4), ly + 3, txt, {
          size: +st.tlSize || 8.5, font: font, fill: '#4a5262', anchor: right ? 'start' : 'end',
        }));
      });
    }

    /* 图例：右侧竖排 */
    if (st.legend !== false) {
      const gs = +st.legendSize || 9;
      const sw = 10;
      const ly0 = (Tp + Bt) / 2 - (model.series.length * gs * 1.9) / 2;
      model.series.forEach((s, j) => {
        const y = ly0 + j * gs * 1.9 + gs;
        out.push('<rect x="' + r2(R + 16) + '" y="' + r2(y - sw + 2) + '" width="' + sw + '" height="' + sw
          + '" fill="' + esc(colorOf(st, s, j)) + '"/>');
        out.push(T(R + 16 + sw + 5, y, s, { size: gs, font: font, fill: '#3a4252', anchor: 'start' }));
      });
    }

    /* 轴标题 */
    const ats = +st.axisTitleSize || 10;
    if (st.xlab) out.push(T((L + R) / 2, Bt + cs * 1.7 + ats + 10, st.xlab, {
      size: ats, font: font, fill: '#4a5262', anchor: 'middle',
    }));
    if (st.ylab) {
      out.push('<text x="14" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + ats + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 14 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 时间轴：播放键、前后、轨道、年份刻度、把手 */
    if (st.timeline !== false) {
      const tl = +st.tlSize || 8.5;
      const ty = Bt + cs * 1.7 + ats + 34;
      const tx0 = L + 76, tx1 = R - 26;
      const nF = model.nF;
      const px = (p) => tx0 + (nF > 1 ? p / (nF - 1) : 0) * (tx1 - tx0);

      /* 播放 / 暂停 */
      out.push('<circle data-tl="play" cx="' + r2(L + 12) + '" cy="' + r2(ty) + '" r="11" fill="#ffffff" stroke="#b9c2d0" stroke-width="1.2" style="cursor:pointer"/>');
      if (playing) {
        out.push('<rect data-tl="play" x="' + r2(L + 8) + '" y="' + r2(ty - 5) + '" width="3" height="10" fill="#5b6472" style="cursor:pointer"/>');
        out.push('<rect data-tl="play" x="' + r2(L + 13) + '" y="' + r2(ty - 5) + '" width="3" height="10" fill="#5b6472" style="cursor:pointer"/>');
      } else {
        out.push('<path data-tl="play" d="M' + r2(L + 9) + ' ' + r2(ty - 5) + ' L' + r2(L + 17) + ' ' + r2(ty)
          + ' L' + r2(L + 9) + ' ' + r2(ty + 5) + ' Z" fill="#5b6472" style="cursor:pointer"/>');
      }
      /* 上一帧 / 下一帧 */
      out.push('<path data-tl="prev" d="M' + r2(L + 40) + ' ' + r2(ty - 7) + ' L' + r2(L + 31) + ' ' + r2(ty)
        + ' L' + r2(L + 40) + ' ' + r2(ty + 7) + ' Z" fill="#8b94a5" style="cursor:pointer"/>');
      out.push('<path data-tl="next" d="M' + r2(tx1 + 10) + ' ' + r2(ty - 7) + ' L' + r2(tx1 + 19) + ' ' + r2(ty)
        + ' L' + r2(tx1 + 10) + ' ' + r2(ty + 7) + ' Z" fill="#8b94a5" style="cursor:pointer"/>');

      /* 轨道 */
      out.push('<line x1="' + r2(tx0) + '" y1="' + r2(ty) + '" x2="' + r2(tx1) + '" y2="' + r2(ty)
        + '" stroke="#d9dfe9" stroke-width="2"/>');
      out.push('<line x1="' + r2(tx0) + '" y1="' + r2(ty) + '" x2="' + r2(px(fr.pos)) + '" y2="' + r2(ty)
        + '" stroke="#5B9BD5" stroke-width="2"/>');

      model.years.forEach((y, i) => {
        const x = px(i);
        out.push('<circle data-tl-idx="' + i + '" cx="' + r2(x) + '" cy="' + r2(ty) + '" r="3" fill="#ffffff" stroke="#b9c2d0" stroke-width="1.2" style="cursor:pointer"/>');
        out.push(T(x, ty + tl * 2.1, String(y), {
          size: tl, font: font, fill: '#6b7280', anchor: 'middle',
        }));
      });
      /* 把手 */
      out.push('<circle cx="' + r2(px(fr.pos)) + '" cy="' + r2(ty) + '" r="5.5" fill="#5B9BD5" stroke="#ffffff" stroke-width="1.6"/>');

      /* 供页面计算的几何（点击换算用） */
      out.push('<rect data-tl="track" x="' + r2(tx0) + '" y="' + r2(ty - 10) + '" width="' + r2(tx1 - tx0)
        + '" height="20" fill="transparent" data-x0="' + r2(tx0) + '" data-x1="' + r2(tx1)
        + '" data-nf="' + nF + '" style="cursor:pointer"/>');
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(model) {
    const rows = [['time', 'group'].concat(model.series)];
    model.years.forEach((y) => model.groups.forEach((g) => {
      rows.push([y, g].concat(model.series.map((s) => ((model.cell[y] || {})[g] || {})[s] || 0)));
    }));
    return rows.map((r) => r.join(',')).join('\n');
  }

  root.DCB2 = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, colorOf: colorOf,
    frameAt: frameAt, fmt: fmt,
  };
})(typeof window !== 'undefined' ? window : global);
