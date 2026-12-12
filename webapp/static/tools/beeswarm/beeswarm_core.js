/* 蜂巢小提琴图（beeswarm / dot-violin）：基因 × 分组，每个格子里把观测值按值展开成蜂群
 *
 * 口径：
 *   - 横轴 = 数值（全局 min–max 映射），所以同一格里点往右偏就表示表达更高；
 *   - 纵向 = 分组；同格内重叠的点用「排布算法」上下错开（swarm / compactswarm / center / hex / square）；
 *   - 颜色 = 数值，≤0 一律浅灰（z 分数小于 0 就是低于平均，不再上色）；
 * 数据可以长表（gene/group/value 三列），也可以宽表（首列分组，其余列基因，一行一个观测）。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 600,
    pointR: 1.9,
    opacity: 0.9,
    gap: 1,
    layout: 'swarm',
    reverse: false,
    colorLow: '#dcdcdc',
    colorMid: '#e0b03c',
    colorHigh: '#7a5a00',
    title: '',
    font: 'Arial',
    titleColor: '#1c2230',
    titleSize: 16,
    axisSize: 11,
    labelSize: 11,
    legendSize: 10,
    showLegend: true,
    maxPerCell: 80,
    cellPad: 0.08,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", "PingFang SC", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (Math.round(x * 10) / 10) + ' '
        + (Math.round(y * 10) / 10) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function isCJK(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += isCJK(ch) ? size : size * 0.55;
    return w;
  }
  function fitText(s, size, maxW) {
    s = String(s == null ? '' : s);
    if (textW(s, size) <= maxW) return s;
    let out = '';
    for (const ch of s) {
      if (textW(out + ch + '…', size) > maxW) break;
      out += ch;
    }
    return out + '…';
  }
  function hex2rgb(h) {
    h = String(h || '#888888').replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    return A.map((v, i) => Math.round(v + (B[i] - v) * Math.max(0, Math.min(1, t))));
  }
  function niceTicks(lo, hi, n) {
    n = n || 4;
    if (!(hi > lo)) return [lo];
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step / 2; v += step) out.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return out;
  }

  /* ---------------- 解析 ---------------- */
  const GENE_COL = ['feature', 'gene', 'symbol', 'gene_symbol', '基因'];
  const GRP_COL = ['ident', 'group', 'cluster', 'celltype', 'cell_type', '亚群', '分组', '组别'];
  const VAL_COL = ['expression', 'value', 'expr', 'mean', 'value_norm', '表达', '数值'];

  function findCol(head, names) {
    const norm = head.map((h) => String(h).toLowerCase().replace(/[\s_\-.]/g, ''));
    for (const n of names) {
      const i = norm.indexOf(n.replace(/[\s_\-.]/g, ''));
      if (i >= 0) return i;
    }
    return -1;
  }

  /* 长表：首行是列名（认不出就按前三列 gene/group/value 处理） */
  function parseLong(rows) {
    const clean = (rows || []).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 2) throw new Error('数据太少：长表至少要有表头 + 1 行');
    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    let ig = findCol(head, GENE_COL), it = findCol(head, GRP_COL), iv = findCol(head, VAL_COL);
    let body = clean.slice(1);
    if (ig < 0 || it < 0 || iv < 0) {
      /* 认不出列名：第三格是数字就当成「没表头的三列」，否则认为列名写错了 */
      const thirdNumeric = isFinite(parseFloat(String(clean[0][2] == null ? '' : clean[0][2])));
      if (thirdNumeric) { ig = 0; it = 1; iv = 2; body = clean; }
      else {
        throw new Error('长表要三列：基因 / 分组 / 数值。现在读到的列名是「'
          + head.slice(0, 6).join('、') + '」——列名对不上就按前三列顺序读，但第一行第三格得是数字');
      }
    }
    const genes = [], groups = [], map = new Map();
    body.forEach((r) => {
      const g = String(r[ig] == null ? '' : r[ig]).trim();
      const t = String(r[it] == null ? '' : r[it]).trim();
      const v = parseFloat(String(r[iv] == null ? '' : r[iv]).replace(/,/g, ''));
      if (!g || !t || !isFinite(v)) return;                  // 缺失值直接跳过
      if (genes.indexOf(g) < 0) genes.push(g);
      if (groups.indexOf(t) < 0) groups.push(t);
      const k = g + '\u0001' + t;
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(v);
    });
    if (!genes.length) throw new Error('一个数值都没读到');
    const cells = [];
    genes.forEach((g, gi) => groups.forEach((t, ti) => {
      const arr = map.get(g + '\u0001' + t) || [];
      if (arr.length) cells.push({ gi, ti, vals: arr });
    }));
    return finish(genes, groups, cells);
  }

  /* 宽表：首列分组，其余列基因，一行一个观测 */
  function parseWide(rows) {
    const clean = (rows || []).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 2) throw new Error('数据太少：宽表至少要有表头 + 1 行');
    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    const genes = head.slice(1).filter((x) => x);
    if (!genes.length) throw new Error('宽表要「首列分组、其余列基因」，现在只有一列');
    const groups = [];
    const map = new Map();
    for (let i = 1; i < clean.length; i++) {
      const t = String(clean[i][0] == null ? '' : clean[i][0]).trim();
      if (!t) continue;
      if (groups.indexOf(t) < 0) groups.push(t);
      genes.forEach((g, j) => {
        const v = parseFloat(String(clean[i][j + 1] == null ? '' : clean[i][j + 1]).replace(/,/g, ''));
        if (!isFinite(v)) return;
        const k = g + '\u0001' + t;
        if (!map.has(k)) map.set(k, []);
        map.get(k).push(v);
      });
    }
    if (!groups.length) throw new Error('宽表第一列没有分组名');
    const cells = [];
    genes.forEach((g, gi) => groups.forEach((t, ti) => {
      const arr = map.get(g + '\u0001' + t) || [];
      if (arr.length) cells.push({ gi, ti, vals: arr });
    }));
    return finish(genes, groups, cells);
  }

  function finish(genes, groups, cells) {
    let vmin = Infinity, vmax = -Infinity, n = 0;
    cells.forEach((c) => {
      c.vals.sort((a, b) => a - b);
      c.vals.forEach((v) => { if (v < vmin) vmin = v; if (v > vmax) vmax = v; n++; });
    });
    const thin = cells.filter((c) => c.vals.length < 2).length;
    return { genes, groups, cells, vmin, vmax, n, thin };
  }

  /* log 变换：先加 offset 再取对数；offset 不够大会直接报错（与平台口径一致） */
  function applyLog(data, base, offset) {
    if (!base || base === 'none') return data;
    const off = Number(offset) || 0;
    let bad = 0;
    data.cells.forEach((c) => c.vals.forEach((v) => { if (v + off <= 0) bad++; }));
    if (bad) {
      throw new Error('有 ' + bad + ' 个数值加 ' + off + ' 后 ≤ 0，取不了对数。'
        + '把「log 预处理」改成正数（如 1），或先确认数据里没有 0/负值');
    }
    const f = base === 'log2' ? Math.log2 : Math.log10;
    data.cells.forEach((c) => { c.vals = c.vals.map((v) => f(v + off)); });
    let vmin = Infinity, vmax = -Infinity;
    data.cells.forEach((c) => c.vals.forEach((v) => { if (v < vmin) vmin = v; if (v > vmax) vmax = v; }));
    return Object.assign({}, data, { vmin, vmax, logged: base, logOffset: off });
  }

  /* ---------------- 蜂群排布 ----------------
   * 一格里 n 个点，x 已经归一化到 0..1（=数值位置）。重叠就上下错开。
   * 五种排布的区别只在「错开的方式」：
   *   swarm        标准蜂群：就近找空位，上下交替
   *   compactswarm 更紧：桶更宽（允许轻微重叠），堆得更矮
   *   center       不排：全压在中线，用颜色和横向密度看分布
   *   hex          蜂窝：奇数层整体平移半个点，最省空间
   *   square       方格：每个横向桶内从中间往外一列列填满
   * 返回 [{dy, dx}]，单位分别是「点间距」与「归一化 x」。 */
  function dodge(xs, layout, step) {
    const n = xs.length;
    const out = new Array(n);
    if (layout === 'center') {
      for (let i = 0; i < n; i++) out[i] = { dy: 0, dx: 0 };
      return out;
    }
    const k = layout === 'compactswarm' ? 0.8 : 1;
    const st = step * k;
    const q = (v) => Math.round(v / st);
    const used = new Map();               // bucket → Set(slot)
    /* 只检查同一个横向桶：相邻桶的 x 已经差了整整一个点距，不构成重叠。
     * 早先按 ±1 桶查，结果相邻桶互相把对方挤开，尾巴上的点被顶成锯齿。 */
    const free = (b, s2) => {
      const set = used.get(b);
      return !(set && set.has(s2));
    };
    if (layout === 'square') {
      const cols = new Map();
      for (let i = 0; i < n; i++) {
        const b = q(xs[i]);
        if (!cols.has(b)) cols.set(b, []);
        cols.get(b).push(i);
      }
      cols.forEach((arr) => {
        arr.forEach((idx, j) => {
          out[idx] = { dy: (j % 2 === 0 ? 1 : -1) * Math.ceil((j + 1) / 2), dx: 0 };
        });
      });
      return out;
    }
    for (let i = 0; i < n; i++) {
      const b = q(xs[i]);
      let s2 = 0, c = 0;
      while (c < 500) {
        if (free(b, s2)) break;
        c++;
        s2 = (c % 2 === 0 ? 1 : -1) * Math.ceil(c / 2);
      }
      if (!used.has(b)) used.set(b, new Set());
      used.get(b).add(s2);
      out[i] = { dy: s2, dx: layout === 'hex' && (Math.abs(s2) % 2 === 1) ? st * 0.5 : 0 };
    }
    return out;
  }

  function colorAt(st, v, vmax) {
    const t = v <= 0 || !(vmax > 0) ? 0 : Math.min(1, v / vmax);
    return t < 0.5 ? mix(st.colorLow, st.colorMid, t * 2) : mix(st.colorMid, st.colorHigh, (t - 0.5) * 2);
  }

  function svgWrap(st, inner, W, H) {
    W = Math.round(W || st.width); H = Math.round(H || st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  /* ---------------- 出图 ---------------- */
  function figBeeswarm(data, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    if (!data || !data.genes.length) {
      return svgWrap(st, T(W / 2, H / 2, '没有可画的数据', { anchor: 'middle', size: 14, fill: '#8b94a5' }), W, H);
    }
    const nG = data.genes.length;
    const groups = st.reverse ? data.groups.slice().reverse() : data.groups;
    const nT = groups.length;
    const padL = Math.min(W * 0.34, Math.max(56,
      Math.max.apply(null, groups.map((g) => textW(g, st.labelSize))) + 14));
    /* 基因名竖排（rotate 90 + anchor end），下边距要按最长的名字留够 */
    const padB = Math.min(210, 26 + Math.max.apply(null, data.genes.map((g) => textW(g, st.labelSize))) + 12);
    const padT = st.title ? 46 : 24;
    const padR = st.showLegend ? 88 : 26;
    const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;
    const cw = (x1 - x0) / nG, ch = (y1 - y0) / nT;
    const r = st.pointR;
    const pitch = Math.max(1.6, 2 * r * (st.gap || 1));

    /* 每格最多画多少点：先看纵向能塞几层 */
    const maxLayers = Math.max(3, Math.floor((ch - 2 * r) / pitch));
    const innerW = Math.max(6, cw * (1 - st.cellPad * 2));
    const buckets = Math.max(2, Math.floor(innerW / pitch));
    const cap = Math.min(st.maxPerCell, maxLayers * buckets);

    let vmin = data.vmin, vmax = data.vmax;
    if (!(vmax > vmin)) { vmax = vmin + 1; }
    const Xv = (v) => (v - vmin) / (vmax - vmin);

    const cellsByKey = new Map();
    data.cells.forEach((c) => cellsByKey.set(c.gi + ':' + c.ti, c));

    let s = '';
    let drawn = 0, skipped = 0, maxStack = 0;
    groups.forEach((gName, ti) => {
      const realTi = data.groups.indexOf(gName);
      const cy = y0 + (ti + 0.5) * ch;
      data.genes.forEach((g, gi) => {
        const cell = cellsByKey.get(gi + ':' + realTi);
        if (!cell || !cell.vals.length) return;
        const cx = x0 + (gi + 0.5) * cw;
        let vals = cell.vals;
        if (vals.length > cap) {
          const out = [];
          for (let i = 0; i < cap; i++) out.push(vals[Math.round(i * (vals.length - 1) / (cap - 1))]);
          vals = out;
          skipped += cell.vals.length - cap;
        }
        const xs = vals.map((v) => Xv(v));
        const dd = dodge(xs, st.layout, 1 / buckets);
        let mdy = 0;
        dd.forEach((d) => { mdy = Math.max(mdy, Math.abs(d.dy)); });
        maxStack = Math.max(maxStack, mdy);
        const limit = (ch - 2 * r) / 2;
        const kk = mdy * pitch > limit ? limit / (mdy * pitch) : 1;
        /* 一格里的点堆不下时会被压扁，点跟着缩小一点，否则整列糊成一根实线 */
        const rEff = Math.min(r, Math.max(0.9, kk * pitch * 0.52));
        vals.forEach((v, i) => {
          const px = cx - innerW / 2 + Math.min(1, Math.max(0, xs[i] + dd[i].dx)) * innerW;
          const py = cy + dd[i].dy * pitch * kk;
          s += '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + rEff.toFixed(2)
            + '" fill="rgb(' + colorAt(st, v, vmax).join(',') + ')" fill-opacity="' + st.opacity
            + '"></circle>';
          drawn++;
        });
      });
    });

    /* 只有基因名这条轴：横向位置是「格内数值」，没有全局数值轴 */
    s += '<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1 + '" stroke="#9aa3b2" stroke-width="1.1"></line>'
      + '<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x0 + '" y2="' + y0 + '" stroke="#9aa3b2" stroke-width="1.1"></line>';
    data.genes.forEach((g, gi) => {
      const cx = x0 + (gi + 0.5) * cw;
      s += T(cx, y1 + 12, fitText(g, st.labelSize, 200), {
        anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font, rotate: 90,
      });
    });
    /* 分组名 */
    groups.forEach((g, ti) => {
      s += T(x0 - 8, y0 + (ti + 0.5) * ch + st.labelSize * 0.36, fitText(g, st.labelSize, padL - 14),
        { anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font });
    });


    /* 色标 */
    if (st.showLegend) {
      const lw = 12, lh = Math.min(150, Math.max(70, (y1 - y0) * 0.45));
      const lx = x1 + 26, ly = y0 + 6;
      for (let i = 0; i < 36; i++) {
        const v = vmax - (i / 35) * (vmax - Math.max(0, vmin));
        s += '<rect x="' + lx + '" y="' + (ly + i * lh / 36).toFixed(1) + '" width="' + lw + '" height="'
          + (lh / 36 + 0.6).toFixed(1) + '" fill="rgb(' + colorAt(st, v, vmax).join(',') + ')"></rect>';
      }
      s += T(lx, ly - 7, '表达量', { size: st.legendSize, weight: 600, fill: '#26303f', font: st.font })
        + T(lx + lw + 5, ly + 8, (+vmax).toFixed(1), { size: st.legendSize - 1, fill: '#4a5262', font: st.font })
        + T(lx + lw + 5, ly + lh, (+Math.max(0, vmin)).toFixed(1), { size: st.legendSize - 1, fill: '#4a5262', font: st.font });
    }

    if (st.title) s += T(W / 2, 26, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    const svg = svgWrap(st, s, W, H);
    return { svg, drawn, skipped, maxStack, cells: data.cells.length };
  }

  /* 结果表：每格的点数 / 中位数 / 均值 */
  function tableCsv(data) {
    const head = ['gene', 'group', 'n', 'min', 'q25', 'median', 'q75', 'max', 'mean'];
    const body = [];
    data.cells.forEach((c) => {
      const v = c.vals, n = v.length;
      const q = (p) => v[Math.min(n - 1, Math.max(0, Math.round(p * (n - 1))))];
      const mean = v.reduce((a, b) => a + b, 0) / n;
      body.push([data.genes[c.gi], data.groups[c.ti], n, v[0].toFixed(3), q(0.25).toFixed(3),
        q(0.5).toFixed(3), q(0.75).toFixed(3), v[n - 1].toFixed(3), mean.toFixed(3)].join(','));
    });
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.BS = {
    parseLong, parseWide, applyLog, figBeeswarm, tableCsv, dodge, DEFAULTS, colorAt,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
