/* PCoA 分析（普通版：散点 + 置信椭圆，不含质心连线与 PERMANOVA）
 *
 * 与「质心PCoA+PERMANOVA分析」共用底座：
 *   PCC.pcoa（双中心化 + Jacobi）、PCC.eigen2、PCC.fQuant、PCC.parseGroups
 * 差别在输入与出图：
 *   输入 支持两种文件类型——丰度表（先算距离）或**已经算好的距离矩阵**
 *   出图 只有点 + 椭圆 + 图例，标题居中加粗，轴标题写成 PCoA1(89.33%)
 *
 * 距离口径复用 BT.dist，与 β 多样性那几张卡同源。
 */
(function (root) {
  'use strict';

  const TYPES = [
    { id: 'abundance', label: '丰度表格文件', hint: '首列 ASV/OTU 名，其余列样本；先按所选算法算距离' },
    { id: 'distance', label: '样本距离矩阵文件', hint: '首行首列都是样本名，方阵；直接用，不再算距离' },
  ];
  const PALETTE = ['#f5a623', '#5bc0eb', '#e74c3c', '#4daf4a', '#984ea3', '#16a085', '#8e44ad', '#d35400'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.3;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }

  /* ---------------- 解析距离矩阵 ---------------- */
  function parseDistance(rows) {
    rows = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (rows.length < 3) throw new Error('距离矩阵至少要 2 个样本（现在是 ' + (rows.length - 1) + ' 行）');
    const head = rows[0].map((c) => String(c == null ? '' : c).trim());
    /* 左上角那格通常是空的或写着 sample/distance，不算样本名 */
    const hasCorner = !head[0] || /^(sample|id|name|distance|样本|距离)$/i.test(head[0]);
    const samples = (hasCorner ? head.slice(1) : head).filter((s) => s !== '');
    const n = samples.length;
    if (rows.length - 1 < n) {
      throw new Error('距离矩阵不是方阵：表头有 ' + n + ' 个样本，数据只有 ' + (rows.length - 1) + ' 行');
    }
    const D = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      const r = rows[i + 1];
      for (let j = 0; j < n; j++) {
        const v = Number(r[j + 1]);
        if (!isFinite(v)) {
          throw new Error('第 ' + (i + 2) + ' 行第 ' + (j + 2) + ' 列不是数值：「' + (r[j + 1] == null ? '' : r[j + 1]) + '」');
        }
        D[i * n + j] = v;
      }
    }
    for (let i = 0; i < n; i++) {
      if (Math.abs(D[i * n + i]) > 1e-9) {
        throw new Error('距离矩阵的对角线必须是 0，「' + samples[i] + '」自己到自己是 ' + D[i * n + i].toFixed(4));
      }
      for (let j = i + 1; j < n; j++) {
        const a = D[i * n + j], b = D[j * n + i];
        if (Math.abs(a - b) > 1e-6 * Math.max(1, Math.abs(a))) {
          throw new Error('距离矩阵不对称：「' + samples[i] + '」→「' + samples[j] + '」= ' + a.toFixed(4)
            + '，反过来是 ' + b.toFixed(4) + '。PCoA 要求对称矩阵');
        }
        if (a < 0) throw new Error('距离不能是负数：「' + samples[i] + '」与「' + samples[j] + '」= ' + a);
      }
    }
    return { samples: samples, D: D, n: n };
  }

  /* ---------------- 计算 ---------------- */
  function compute(input, grp, opts) {
    opts = opts || {};
    let samples, D, n, metric = null, nOtus = 0;
    if (input.type === 'distance') {
      samples = input.samples.slice();
      n = samples.length;
      D = input.D;
    } else {
      const table = input.table;
      samples = table.samples.slice();
      n = samples.length;
      nOtus = table.otus.length;
      const sm = BT.sampleMatrix(table);
      const zero = [];
      for (let i = 0; i < n; i++) {
        let s = 0;
        for (let k = 0; k < sm.p; k++) s += Math.abs(sm.M[i * sm.p + k]);
        if (!(s > 0)) zero.push(samples[i]);
      }
      if (zero.length) {
        throw new Error('这些样本的全部 ASV 丰度都是 0：' + zero.join('、')
          + '。距离矩阵在分母上会除以 0，请删掉该列或补数据后再跑。');
      }
      metric = opts.metric || 'bray';
      D = BT.dist(sm.M, sm.n, sm.p, metric);
      for (let i = 0; i < n * n; i++) if (!isFinite(D[i])) throw new Error('距离矩阵里有非数值（' + metric + '）');
    }
    if (n < 3) throw new Error('样本数不足 3 个，做不了 PCoA（现在 ' + n + ' 个）');

    const pc = PCC.pcoa(D, n);
    const labels = samples.map((s) => grp.map[s] || '未分组');
    const groups = [];
    labels.forEach((g) => { if (groups.indexOf(g) < 0) groups.push(g); });

    const level = Math.max(0.5, Math.min(0.999, Number(opts.level) || 0.95));
    const kind = opts.ellipse || 'data';
    const ellipses = [];
    groups.filter((g) => g !== '未分组').forEach((g) => {
      const idx = [];
      labels.forEach((l, i) => { if (l === g) idx.push(i); });
      const m = idx.length;
      if (m < 4) return;
      const cx = idx.reduce((s, i) => s + pc.coords[i][0], 0) / m;
      const cy = idx.reduce((s, i) => s + pc.coords[i][1], 0) / m;
      let sxx = 0, syy = 0, sxy = 0;
      idx.forEach((i) => {
        const dx = pc.coords[i][0] - cx, dy = pc.coords[i][1] - cy;
        sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
      });
      sxx /= (m - 1); syy /= (m - 1); sxy /= (m - 1);
      const e = PCC.eigen2(sxx, sxy, syy);
      let r = 1;
      if (kind !== 'sd') {
        const fq = PCC.fQuant(level, 2, m - 2);
        r = kind === 'mean' ? Math.sqrt(2 * (m - 1) / (m * (m - 2)) * fq)
          : Math.sqrt(2 * (m - 1) / (m - 2) * fq);
      }
      ellipses.push({
        group: g, x: cx, y: cy, n: m, level: level, kind: kind, r: r,
        a: r * Math.sqrt(e.l1), b: r * Math.sqrt(e.l2), ax: e.ax, ay: e.ay,
      });
    });

    return {
      type: input.type, metric: metric, n: n, nOtus: nOtus,
      samples: samples, labels: labels, groups: groups,
      coords: pc.coords, explained: pc.explained, lambda: pc.lambda, negEigen: pc.negEigen,
      ellipses: ellipses, level: level, ellipseType: kind,
      ungrouped: labels.filter((l) => l === '未分组').length,
    };
  }

  /* ---------------- 出图 ---------------- */
  function niceTicks(lo, hi, n) {
    n = n || 6;
    if (!(hi > lo)) return [lo];
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step / 2; v += step) {
      out.push(Math.abs(v) < step / 1e6 ? 0 : v);
    }
    return out;
  }

  function fig(res, st) {
    st = st || {};
    const F = st.font || 'Arial';
    const W = st.width || 640, H = st.height || 540;
    const titleH = st.title ? (st.titleSize || 14) + 12 : 8;
    const legendW = st.showLegend === false ? 0
      : Math.max.apply(null, res.groups.map((g) => textW(g, st.legendSize || 8)).concat([16])) + 26;
    const padL = 58, padR = 14 + legendW, padB = 46, padT = titleH + 8;
    const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;

    const xs = res.coords.map((c) => c[0]);
    const ys = res.coords.map((c) => c[1]);
    res.ellipses.forEach((e) => {
      const rx = Math.sqrt(e.a * e.a * e.ax * e.ax + e.b * e.b * e.ay * e.ay);
      const ry = Math.sqrt(e.a * e.a * e.ay * e.ay + e.b * e.b * e.ax * e.ax);
      xs.push(e.x - rx, e.x + rx);
      ys.push(e.y - ry, e.y + ry);
    });
    let xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    let ymin = Math.min.apply(null, ys), ymax = Math.max.apply(null, ys);
    const padx = (xmax - xmin) * 0.05 || 0.005;
    const pady = (ymax - ymin) * 0.05 || 0.005;
    xmin -= padx; xmax += padx; ymin -= pady; ymax += pady;

    const X = (v) => x0 + (v - xmin) / (xmax - xmin) * (x1 - x0);
    const Y = (v) => y1 - (v - ymin) / (ymax - ymin) * (y1 - y0);
    const colors = res.groups.map((g, i) => (st.colors && st.colors[g]) || PALETTE[i % PALETTE.length]);
    const colorOf = (g) => colors[res.groups.indexOf(g)] || '#9aa3b2';

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '"><rect width="' + W + '" height="' + H + '" fill="#ffffff"></rect>';

    /* 标题：平台原图是居中加粗的「PCoA」 */
    if (st.title) {
      s += T((x0 + x1) / 2, 6 + (st.titleSize || 14), st.title,
        {
          size: st.titleSize || 14, fill: st.titleColor || '#1c2230',
          weight: st.titleBold === false ? 400 : 700, anchor: 'middle', font: F,
        });
    }

    /* 网格 + 刻度 */
    const xt = niceTicks(xmin, xmax, 6), yt = niceTicks(ymin, ymax, 6);
    const tickSize = st.axisSize || 7.5;
    xt.forEach((v) => {
      if (v < xmin - 1e-12 || v > xmax + 1e-12) return;
      if (st.grid !== false) {
        s += '<line x1="' + X(v).toFixed(1) + '" y1="' + y0 + '" x2="' + X(v).toFixed(1) + '" y2="' + y1
          + '" stroke="#eef0f4" stroke-width="1"></line>';
      }
      s += T(X(v), y1 + tickSize + 4, fmtTick(v), { size: tickSize, fill: '#4a5262', anchor: 'middle', font: F });
    });
    yt.forEach((v) => {
      if (v < ymin - 1e-12 || v > ymax + 1e-12) return;
      if (st.grid !== false) {
        s += '<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1 + '" y2="' + Y(v).toFixed(1)
          + '" stroke="#eef0f4" stroke-width="1"></line>';
      }
      s += T(x0 - 5, Y(v) + tickSize * 0.35, fmtTick(v), { size: tickSize, fill: '#4a5262', anchor: 'end', font: F });
    });
    /* 边框用灰色：平台原图是浅灰细框，不是黑色 */
    s += '<rect x="' + x0 + '" y="' + y0 + '" width="' + (x1 - x0) + '" height="' + (y1 - y0)
      + '" fill="none" stroke="' + (st.frameColor || '#9aa0a6') + '" stroke-width="1"></rect>';

    /* 轴标题：默认 PCoA1(89.33%)，可手改 */
    const xTitle = st.xTitle || ('PCoA1(' + (res.explained[0] * 100).toFixed(2) + '%)');
    const yTitle = st.yTitle || ('PCoA2(' + (res.explained[1] * 100).toFixed(2) + '%)');
    s += T((x0 + x1) / 2, y1 + tickSize + 24, xTitle,
      { size: tickSize + 1.5, fill: '#26303f', anchor: 'middle', font: F })
      + T(14, (y0 + y1) / 2, yTitle,
        { size: tickSize + 1.5, fill: '#26303f', anchor: 'middle', rotate: -90, font: F });

    /* 椭圆 */
    if (st.showEllipse !== false) {
      res.ellipses.forEach((e) => {
        const pts = [];
        for (let i = 0; i <= 90; i++) {
          const t = Math.PI * 2 * i / 90;
          const u = e.a * Math.cos(t), v = e.b * Math.sin(t);
          pts.push([e.x + u * e.ax - v * e.ay, e.y + u * e.ay + v * e.ax]);
        }
        s += '<path d="M' + pts.map((p) => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L')
          + 'Z" fill="none" stroke="' + colorOf(e.group) + '" stroke-width="' + (st.ellipseW || 1)
          + '" opacity="' + (st.ellipseOpacity == null ? 0.9 : st.ellipseOpacity) + '"></path>';
      });
    }

    /* 点 */
    res.samples.forEach((smp, i) => {
      const g = res.labels[i];
      s += '<circle cx="' + X(res.coords[i][0]).toFixed(1) + '" cy="' + Y(res.coords[i][1]).toFixed(1)
        + '" r="' + (st.pointR || 2.2) + '" fill="' + (g === '未分组' ? '#9aa3b2' : colorOf(g)) + '"></circle>';
      if (st.showSampleName) {
        s += T(X(res.coords[i][0]) + 4, Y(res.coords[i][1]) - 3.5, smp,
          { size: st.labelSize || 6.5, fill: '#4a5262', font: F });
      }
    });

    /* 图例：右侧竖排，点 + 名字，无标题（平台原图如此） */
    if (st.showLegend !== false) {
      const ls = st.legendSize || 8;
      let ly = y0 + ls;
      const lx = x1 + 10;
      if (st.legendTitle) {
        s += T(lx, ly, st.legendTitle, { size: ls, fill: '#26303f', weight: 600, font: F });
        ly += ls + 4;
      }
      res.groups.forEach((g, i) => {
        s += '<circle cx="' + (lx + 3).toFixed(1) + '" cy="' + (ly - ls * 0.3).toFixed(1) + '" r="' + (ls * 0.3).toFixed(1)
          + '" fill="' + (g === '未分组' ? '#9aa3b2' : colors[i]) + '"></circle>'
          + T(lx + 9, ly, g, { size: ls, fill: '#3a4252', font: F });
        ly += ls + 4;
      });
    }

    s += '</svg>';
    return s;
  }

  function fmtTick(v) {
    const a = Math.abs(v);
    if (a >= 100) return String(Math.round(v));
    if (a >= 1) return String(+v.toFixed(1));
    if (a >= 0.01) return String(+v.toFixed(2));
    return String(+v.toPrecision(2));
  }

  function csvOf(res) {
    const rows = [['样本', '分组', 'PCoA1', 'PCoA2']];
    res.samples.forEach((s, i) => {
      rows.push([s, res.labels[i], res.coords[i][0].toFixed(6), res.coords[i][1].toFixed(6)]);
    });
    rows.push([]);
    rows.push(['轴', '特征值', '解释率(%)']);
    rows.push(['PCoA1', String(res.lambda ? res.lambda[0].toPrecision(6) : ''), (res.explained[0] * 100).toFixed(2)]);
    rows.push(['PCoA2', String(res.lambda ? res.lambda[1].toPrecision(6) : ''), (res.explained[1] * 100).toFixed(2)]);
    rows.push([]);
    rows.push(['分组', 'n', '椭圆长半轴', '椭圆短半轴', '椭圆类型', '置信水平']);
    res.ellipses.forEach((e) => {
      rows.push([e.group, String(e.n), e.a.toFixed(6), e.b.toFixed(6),
        e.kind === 'mean' ? '均值置信区间' : e.kind === 'sd' ? '1 SD' : '数据椭圆', String(e.level)]);
    });
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }
  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  root.PCO = {
    TYPES: TYPES, PALETTE: PALETTE,
    parseDistance: parseDistance, compute: compute, fig: fig, csvOf: csvOf,
  };
})(typeof window !== 'undefined' ? window : this);
