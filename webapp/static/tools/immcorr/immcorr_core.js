/* 免疫细胞丰度 × 基因表达量 相关性热图（纯 SVG）
 *
 * 输入三张表：基因 × 样本表达量、样本 × 细胞类型丰度、要展示的基因清单。
 * 计算：逐「细胞类型 × 基因」在共有样本上求相关系数（pearson / spearman / kendall）
 * 与双侧 p，画成红（正相关）—白（0）—蓝（负相关）的热图，格子里按 p 打星号。
 *
 * p 值口径：pearson / spearman 用 t 分布精确式 p = I_{df/(df+t²)}(df/2, 1/2)；
 * kendall 用正态近似（tau-b 的方差 2(2n+5)/(9n(n−1))），样本 <20 时只能当参考。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 620,
    title: '',
    colorLow: '#2c5cb5',      // 负相关（蓝）
    colorMid: '#ffffff',
    colorHigh: '#c0392b',     // 正相关（红）
    font: 'Arial',
    titleSize: 16,
    titleColor: '#1c2230',
    labelSize: 11,
    axisSize: 11,
    legendSize: 11,
    showStar: true,
    showValue: false,
    showLegend: true,
    grid: true,
    rotate: 45,               // 列名旋转角度（45 = 斜排，90 = 竖排，0 = 横排）
    truncate: 120             // 列名最大像素宽
  };

  /* ---------------- 基础工具 ---------------- */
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
      + (o.opacity ? ' fill-opacity="' + o.opacity + '"' : '')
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
  function colorAt(st, v, vmax) {
    const t = Math.max(-1, Math.min(1, v / (vmax || 1)));
    return t < 0 ? mix(st.colorMid, st.colorLow, -t) : mix(st.colorMid, st.colorHigh, t);
  }
  function inkFor(v, vmax) {
    /* 底色深的时候字要反过来，否则星号看不见 */
    return Math.abs(v) / (vmax || 1) > 0.62 ? '#ffffff' : '#3a2b2b';
  }

  /* ---------------- 分布函数 ---------------- */
  function lgamma(z) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / z);
  }
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
    const qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
  }
  /* 相关系数双侧 p：t = r√((n−2)/(1−r²)) */
  function rPvalue(r, n) {
    const df = n - 2;
    if (df <= 0) return 1;
    if (Math.abs(r) >= 1) return 0;
    const t2 = (r * r * df) / (1 - r * r);
    return Math.max(0, Math.min(1, betai(df / 2, 0.5, df / (df + t2))));
  }
  function normSf(z) {          // 1 − Φ(z)
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? p : 1 - p;
  }

  /* ---------------- 相关系数 ---------------- */
  function ranks(arr) {
    const idx = arr.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
    const rk = new Array(arr.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && idx[j + 1][0] === idx[i][0]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) rk[idx[k][1]] = avg;
      i = j + 1;
    }
    return rk;
  }
  function pearson(a, b) {
    const n = a.length;
    let ma = 0, mb = 0;
    for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    let sa = 0, sb = 0, sab = 0;
    for (let i = 0; i < n; i++) {
      const da = a[i] - ma, db = b[i] - mb;
      sa += da * da; sb += db * db; sab += da * db;
    }
    if (sa <= 0 || sb <= 0) return 0;      // 常数序列：相关系数无定义，记 0
    return sab / Math.sqrt(sa * sb);
  }
  /* Kendall tau-b：C−D 除以并列校正后的分母 */
  function kendall(a, b) {
    const n = a.length;
    let c = 0, d = 0;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const da = a[i] - a[j], db = b[i] - b[j];
        const s = da * db;
        if (s > 0) c++;
        else if (s < 0) d++;
      }
    }
    const n0 = n * (n - 1) / 2;
    const tie = (v) => {
      const m = new Map();
      v.forEach((x) => m.set(x, (m.get(x) || 0) + 1));
      let s = 0;
      m.forEach((k) => { s += k * (k - 1) / 2; });
      return s;
    };
    const t1 = tie(a), t2 = tie(b);
    const den = Math.sqrt((n0 - t1) * (n0 - t2));
    return den > 0 ? (c - d) / den : 0;
  }
  function kendallP(tau, n) {
    if (n < 4) return 1;
    const s = Math.sqrt(2 * (2 * n + 5) / (9 * n * (n - 1)));
    return Math.max(0, Math.min(1, 2 * normSf(Math.abs(tau) / s)));
  }

  /* ---------------- 计算 ---------------- */
  /* input: {exprGenes:[], exprSamples:[], exprMat:[[]], cellTypes:[], abundSamples:[], abundMat:[[]], genes:[]} */
  function compute(input, opts) {
    const P = Object.assign({ method: 'pearson' }, opts || {});
    const sampleIdx = [];
    const probe = new Map();
    input.abundSamples.forEach((s, i) => probe.set(s, i));
    const shared = [];
    input.exprSamples.forEach((s) => {
      if (probe.has(s)) { shared.push(s); sampleIdx.push({ e: input.exprSamples.indexOf(s), a: probe.get(s) }); }
    });
    if (shared.length < 5) {
      throw new Error('两张表共有的样本只有 ' + shared.length + ' 个，相关系数至少要 5 个。'
        + '检查表一的列名与表二的行名是不是同一套样本标识');
    }
    const gIdx = new Map();
    input.exprGenes.forEach((g, i) => gIdx.set(g.toUpperCase(), i));
    const cols = [];
    const dropped = [];
    (input.genes || []).forEach((g) => {
      const i = gIdx.get(String(g).toUpperCase());
      if (i == null) dropped.push(g);
      else if (cols.indexOf(i) < 0) cols.push(i);
    });
    if (!cols.length) throw new Error('基因清单里没有一个能在表达表里找到（第 3 张表要写基因符号，与第 1 张表首列一致）');
    const rows = input.cellTypes.map((_, i) => i);

    const r = new Float64Array(rows.length * cols.length);
    const p = new Float64Array(rows.length * cols.length);
    const n = shared.length;
    const prep = (v) => (P.method === 'spearman' ? ranks(v) : v);
    const cellVecs = input.abundMat.map((row) => prep(sampleIdx.map((s) => row[s.a])));
    cols.forEach((gi, cj) => {
      const gv = prep(sampleIdx.map((s) => input.exprMat[gi][s.e]));
      rows.forEach((ri, j) => {
        const cv = cellVecs[ri];
        let val;
        if (P.method === 'kendall') {
          val = kendall(gv, cv);
          r[j * cols.length + cj] = val;
          p[j * cols.length + cj] = kendallP(val, n);
        } else {
          val = pearson(gv, cv);
          r[j * cols.length + cj] = val;
          p[j * cols.length + cj] = rPvalue(val, n);
        }
      });
    });

    return {
      rows: input.cellTypes.slice(),
      cols: cols.map((i) => input.exprGenes[i]),
      r, p, n,
      method: P.method,
      dropped,
      nGenesAsked: (input.genes || []).length,
      nCells: input.cellTypes.length,
    };
  }

  /* ---------------- 出图 ---------------- */
  function svgWrap(st, inner, W, H) {
    W = Math.round(W || st.width); H = Math.round(H || st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  function figHeatmap(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    if (!res || !res.rows.length || !res.cols.length) {
      return svgWrap(st, T(W / 2, H / 2, '没有可画的相关性', { anchor: 'middle', size: 14, fill: '#8b94a5' }), W, H);
    }
    const nR = res.rows.length, nC = res.cols.length;

    /* 颜色范围取对称的 ±max|r|（留 0.05 余量），白永远是 0 */
    let rmax = 0;
    for (let i = 0; i < res.r.length; i++) rmax = Math.max(rmax, Math.abs(res.r[i]));
    rmax = Math.min(1, Math.max(0.2, Math.ceil(rmax * 20) / 20));

    const colLabels = res.cols.map((g) => fitText(g, st.labelSize, st.truncate));
    const rad = (st.rotate || 0) * Math.PI / 180;
    const labelDrop = st.rotate ? Math.max.apply(null, colLabels.map((g) => textW(g, st.labelSize) * Math.abs(Math.sin(rad))).concat([0])) : 0;
    const padL = Math.min(W * 0.42, Math.max(80,
      Math.max.apply(null, res.rows.map((x) => textW(x, st.labelSize))) + 14));
    const padR = st.showLegend ? 118 : 26;
    const padT = st.title ? 46 : 22;
    const padB = (st.rotate ? Math.min(150, labelDrop + 16) : st.labelSize + 18) + 26;

    const x0 = padL, x1 = W - padR;
    const y0 = padT, y1 = H - padB;
    const cw = (x1 - x0) / nC, chh = (y1 - y0) / nR;

    let s = '';
    /* 格子 */
    for (let j = 0; j < nR; j++) {
      for (let c = 0; c < nC; c++) {
        const v = res.r[j * nC + c];
        const rgb = colorAt(st, v, rmax);
        const x = x0 + c * cw, y = y0 + j * chh;
        s += '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + cw.toFixed(1)
          + '" height="' + chh.toFixed(1) + '" fill="rgb(' + rgb.join(',') + ')"'
          + (st.grid ? ' stroke="#ffffff" stroke-width="1"' : '')
          + '><title>' + esc(res.rows[j] + ' × ' + res.cols[c] + '  r=' + v.toFixed(3)
            + '  p=' + (res.p[j * nC + c] < 1e-4 ? res.p[j * nC + c].toExponential(1) : res.p[j * nC + c].toFixed(3))
            + '  n=' + res.n) + '</title></rect>';
        const pv = res.p[j * nC + c];
        const stars = pv < 0.001 ? '***' : pv < 0.01 ? '**' : pv < 0.05 ? '*' : '';
        const txt = st.showValue ? v.toFixed(2) + (stars ? stars : '') : stars;
        if (txt && st.showStar) {
          s += T(x + cw / 2, y + chh / 2 + Math.min(st.axisSize, chh * 0.4) * 0.35, txt,
            { anchor: 'middle', size: Math.min(st.axisSize, chh * 0.8, 12), fill: inkFor(v, rmax), font: st.font });
        }
      }
    }
    /* 行名（细胞类型） */
    res.rows.forEach((nm, j) => {
      s += T(x0 - 8, y0 + (j + 0.5) * chh + st.labelSize * 0.36, fitText(nm, st.labelSize, padL - 14),
        { anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font });
    });
    /* 列名（基因） */
    colLabels.forEach((nm, c) => {
      const cx = x0 + (c + 0.5) * cw;
      if (st.rotate) {
        s += T(cx, y1 + 8, nm, {
          anchor: st.rotate > 0 ? 'start' : 'end', size: st.labelSize,
          fill: '#3a4252', font: st.font, rotate: st.rotate,
        });
      } else {
        s += T(cx, y1 + st.labelSize + 6, nm, { anchor: 'middle', size: st.labelSize, fill: '#3a4252', font: st.font });
      }
    });

    /* 色标：竖条 + 右侧刻度；星号说明放在竖条下方，别再挤在一起 */
    if (st.showLegend) {
      const lx = x1 + 22;
      const ly = y0 + 16;
      const lh = Math.min(190, Math.max(90, (y1 - y0) * 0.55));
      const bw = 16;
      const steps = 44;
      for (let i = 0; i < steps; i++) {
        const v = rmax - (i / (steps - 1)) * 2 * rmax;
        s += '<rect x="' + lx + '" y="' + (ly + i * lh / steps).toFixed(1) + '" width="' + bw + '" height="'
          + (lh / steps + 0.6).toFixed(1) + '" fill="rgb(' + colorAt(st, v, rmax).join(',') + ')"></rect>';
      }
      s += '<rect x="' + lx + '" y="' + ly + '" width="' + bw + '" height="' + lh
        + '" fill="none" stroke="#d8dee9"></rect>';
      const ticks = [rmax, rmax / 2, 0, -rmax / 2, -rmax];
      ticks.forEach((v) => {
        const yy = ly + (rmax - v) / (2 * rmax) * lh;
        s += T(lx + bw + 6, yy + st.legendSize * 0.35, v.toFixed(2),
          { size: st.legendSize, fill: '#4a5262', font: st.font });
      });
      s += T(lx, ly - 7, 'r', { size: st.legendSize, fill: '#26303f', font: st.font, weight: 600 });
      if (st.showStar) {
        const sy = ly + lh + 20;
        s += '<line x1="' + lx + '" y1="' + (sy - 12) + '" x2="' + (lx + bw + 44) + '" y2="' + (sy - 12)
          + '" stroke="#e3e8f0"></line>'
          + T(lx, sy, '*  p<0.05', { size: st.legendSize, fill: '#6b7484', font: st.font })
          + T(lx, sy + 14, '**  p<0.01', { size: st.legendSize, fill: '#6b7484', font: st.font })
          + T(lx, sy + 28, '*** p<0.001', { size: st.legendSize, fill: '#6b7484', font: st.font });
      }
    }

    if (st.title) s += T(W / 2, 26, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    return svgWrap(st, s, W, H);
  }

  /* 结果表：细胞类型 × 基因 的 r / p，长表便于二次作图 */
  function tableCsv(res) {
    const head = ['cell_type', 'gene', 'r', 'p', 'n', 'method'];
    const body = [];
    for (let j = 0; j < res.rows.length; j++) {
      for (let c = 0; c < res.cols.length; c++) {
        body.push([res.rows[j], res.cols[c],
          res.r[j * res.cols.length + c].toFixed(4),
          res.p[j * res.cols.length + c].toExponential(3),
          res.n, res.method].join(','));
      }
    }
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.IMM = {
    compute, figHeatmap, tableCsv, DEFAULTS,
    // 供自测/复用
    _stats: { pearson, kendall, ranks, rPvalue, kendallP, normSf, betai },
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
