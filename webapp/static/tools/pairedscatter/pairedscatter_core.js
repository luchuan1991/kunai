/* 配对连线散点图：首列分组，其后每列为一次测量；同一行互为配对
 *
 * 统计：对每组的每两个测量做配对 T 检验或 Wilcoxon 符号秩检验。
 *   paired t  : t = mean(d)/(sd(d)/√n)，df=n−1，p = I_{df/(df+t²)}(df/2, 1/2)
 *   Wilcoxon  : 对 |d| 排平均秩，W+ 为正差秩和，正态近似（含 ties 校正与连续性校正）
 * 两者都复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 *
 * 出图：多分面 SVG（每组一面板），点按列着色分形，灰色细线连接同一受试者，
 * 顶部画显著性括号。纯 SVG，无外部图表库。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'paired_t', name: '配对T检验',
      note: '比较配对差值的均值是否为 0，要求差值近似正态、对离群值敏感。' },
    { id: 'wilcoxon', name: '配对秩和检验',
      note: 'Wilcoxon 符号秩，非参数、不要求正态、对离群值更稳健；p 用正态近似。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial',
    title: '', titleSize: 13, titleColor: '#1c2230',
    panelW: 330, height: 480,
    colors: ['#00A878', '#E5007D', '#B0B0B0', '#4A86C8', '#F5A623', '#7B1FA2'],
    markers: ['circle', 'square', 'square', 'circle', 'square', 'circle'],
    pointSize: 3.6, lineWidth: 0.8, lineColor: '#C9CDD4',
    jitter: 0.055, showBrackets: true,
    labelSize: 9, titlePanelSize: 12, bracketSize: 9,
    background: '#FFFFFF', axisColor: '#333333',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function starOf(p) {
    if (!isFinite(p)) return 'NS';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'NS';
  }
  function jitterOf(i) {
    const x = Math.sin((i + 1) * 12.9898) * 43758.5453;
    return (x - Math.floor(x)) * 2 - 1;
  }
  function rankAvg(a) {
    const idx = a.map((v, i) => i).sort((i, j) => a[i] - a[j]);
    const r = new Array(a.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && a[idx[j + 1]] === a[idx[i]]) j += 1;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) r[idx[k]] = avg;
      i = j + 1;
    }
    return r;
  }

  /* ---------------- 统计 ---------------- */
  function pairedT(x, y) {
    const d = [];
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      if (isFinite(x[i]) && isFinite(y[i])) d.push(x[i] - y[i]);
    }
    const n = d.length;
    if (n < 3) return { stat: NaN, p: NaN, n };
    const mu = d.reduce((a, b) => a + b, 0) / n;
    const s2 = d.reduce((s, v) => s + (v - mu) ** 2, 0) / (n - 1);
    if (!(s2 > 0)) return { stat: NaN, p: NaN, n };
    const t = mu / Math.sqrt(s2 / n);
    const df = n - 1;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') {
      throw new Error('统计核心没有加载：本工具依赖 corrheat_core.js');
    }
    const p = CH.ibeta(df / 2, 0.5, df / (df + t * t));
    return { stat: t, p, n };
  }

  function wilcoxon(x, y) {
    const d = [];
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      if (!isFinite(x[i]) || !isFinite(y[i])) continue;
      const v = x[i] - y[i];
      if (v !== 0) d.push(v);          // zero_method = wilcox：零差值剔除
    }
    const n = d.length;
    if (n < 3) return { stat: NaN, p: NaN, n };
    const ranks = rankAvg(d.map(Math.abs));
    let wp = 0, tie = 0;
    const counts = {};
    d.forEach((v, i) => {
      if (v > 0) wp += ranks[i];
      const key = String(Math.abs(v));
      counts[key] = (counts[key] || 0) + 1;
    });
    Object.keys(counts).forEach((k) => {
      const t = counts[k];
      tie += t * t * t - t;
    });
    const mu = n * (n + 1) / 4;
    const varW = n * (n + 1) * (2 * n + 1) / 24 - tie / 48;
    if (!(varW > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') {
      return { stat: wp, p: NaN, n };
    }
    const zRaw = (wp - mu) / Math.sqrt(varW);
    const z = zRaw > 0 ? Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varW))
      : -Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varW));
    return { stat: wp, p: Math.min(1, 2 * CH.normSF(Math.abs(z))), n };
  }

  /* rows[0] = [分组, 测量1, 测量2, ...] */
  function compute(rows, method) {
    method = method === 'wilcoxon' ? 'wilcoxon' : 'paired_t';
    if (!rows || rows.length < 3) throw new Error('至少要表头 + 2 行数据');
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const vars = head.slice(1).filter(Boolean);
    if (vars.length < 2) throw new Error('配对测量列至少要 2 列');
    const groups = [], panels = [], dropped = [];
    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const g = String(row[0] == null ? '' : row[0]).trim();
      if (!g) continue;
      let gi = groups.indexOf(g);
      if (gi < 0) { groups.push(g); gi = groups.length - 1; panels.push([]); }
      const vals = vars.map((_, j) => num(row[j + 1]));
      if (!vals.some(isFinite)) { dropped.push(r + 1); continue; }
      panels[gi].push(vals);
    }
    if (!panels.length) throw new Error('没有有效的分组数据');
    const out = panels.map((mat, gi) => {
      const pairs = [];
      for (let i = 0; i < vars.length; i++) {
        for (let j = i + 1; j < vars.length; j++) {
          const r = method === 'wilcoxon'
            ? wilcoxon(mat.map((x) => x[i]), mat.map((x) => x[j]))
            : pairedT(mat.map((x) => x[i]), mat.map((x) => x[j]));
          pairs.push({ i, j, stat: r.stat, p: r.p, n: r.n, star: starOf(r.p) });
        }
      }
      const flat = mat.filter((row) => row.every(isFinite)).flat();
      return { group: groups[gi], mat, pairs,
        min: flat.length ? Math.min.apply(null, flat) : 0,
        max: flat.length ? Math.max.apply(null, flat) : 1 };
    });
    return { groups, vars, panels: out, method, dropped };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, styleIn) {
    if (!data || !data.panels.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const np = data.panels.length, nv = data.vars.length;
    const panelW = Math.max(220, Number(st.panelW) || 330);
    const ml = 52, mr = 24, mt = (st.title ? Number(st.titleSize) + 20 : 24), mb = 52;
    const W = ml + np * panelW + (np - 1) * 24 + mr;
    const H = Math.max(300, Number(st.height) || 480);
    const plotW = panelW - 34;
    const plotH = H - mt - mb;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(mt - 14)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    data.panels.forEach((panel, pi) => {
      const L = ml + pi * (panelW + 24);
      const ymin = panel.min, ymax = panel.max;
      const span = (ymax - ymin) || 1;
      const baseLo = ymin - span * 0.08;
      const nBr = st.showBrackets ? panel.pairs.length : 0;
      const baseHi = ymax + span * (0.10 + 0.09 * nBr);
      const mapY = (v) => mt + plotH - (v - baseLo) / (baseHi - baseLo) * plotH;
      const mapX = (j, rowIdx) => L + 18 + (j + 0.5) / nv * plotW
        + jitterOf(rowIdx) * Number(st.jitter);

      /* 面板标题与坐标轴 */
      p.push('<text x="' + r2(L + 18 + plotW / 2) + '" y="' + (mt - 8)
        + '" font-size="' + st.titlePanelSize + '" font-weight="600" fill="#222222"'
        + ' text-anchor="middle">' + esc(panel.group) + '</text>');
      p.push('<line x1="' + r2(L + 18) + '" y1="' + (mt + plotH) + '" x2="'
        + r2(L + 18 + plotW) + '" y2="' + (mt + plotH) + '" stroke="'
        + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<line x1="' + r2(L + 18) + '" y1="' + mt + '" x2="' + r2(L + 18)
        + '" y2="' + (mt + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

      /* y 刻度 */
      const step = niceStep(ymax - ymin, 5);
      const dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
      for (let v = Math.ceil(baseLo / step - 1e-9) * step; v <= baseHi + 1e-9; v += step) {
        const y = r2(mapY(v));
        p.push('<line x1="' + r2(L + 15) + '" y1="' + y + '" x2="' + r2(L + 18)
          + '" y2="' + y + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
        p.push('<text x="' + r2(L + 12) + '" y="' + r2(y + 3) + '" font-size="'
          + st.labelSize + '" fill="#333333" text-anchor="end">'
          + esc(v.toFixed(dec)) + '</text>');
      }
      /* x 标签 */
      data.vars.forEach((v, j) => {
        p.push('<text x="' + r2(L + 18 + (j + 0.5) / nv * plotW) + '" y="'
          + (mt + plotH + 16) + '" font-size="' + st.labelSize
          + '" fill="#222222" text-anchor="middle">' + esc(v) + '</text>');
      });

      /* 配对连线 */
      panel.mat.forEach((row, ri) => {
        const pts = row.map((v, j) => (isFinite(v) ? [mapX(j, ri), mapY(v)] : null)).filter(Boolean);
        if (pts.length < 2) return;
        p.push('<polyline points="' + pts.map((q) => r2(q[0]) + ',' + r2(q[1])).join(' ')
          + '" fill="none" stroke="' + esc(st.lineColor) + '" stroke-width="'
          + st.lineWidth + '"/>');
      });
      /* 散点 */
      panel.mat.forEach((row, ri) => {
        row.forEach((v, j) => {
          if (!isFinite(v)) return;
          const x = r2(mapX(j, ri)), y = r2(mapY(v));
          const col = st.colors[j % st.colors.length];
          const mk = st.markers[j % st.markers.length];
          const tip = esc(panel.group + ' · ' + data.vars[j] + ' · 行' + (ri + 1) + ' = ' + v.toFixed(4));
          if (mk === 'circle') {
            p.push('<circle cx="' + x + '" cy="' + y + '" r="' + st.pointSize
              + '" fill="' + esc(col) + '"><title>' + tip + '</title></circle>');
          } else {
            const s2 = st.pointSize * 1.8;
            p.push('<rect x="' + r2(x - s2 / 2) + '" y="' + r2(y - s2 / 2) + '" width="'
              + r2(s2) + '" height="' + r2(s2) + '" fill="' + esc(col)
              + '"><title>' + tip + '</title></rect>');
          }
        });
      });

      /* 显著性括号 */
      if (st.showBrackets) {
        panel.pairs.forEach((pr, k) => {
          const yb = mapY(ymax + span * (0.10 + 0.09 * k));
          const x1 = r2(L + 18 + (pr.i + 0.5) / nv * plotW);
          const x2 = r2(L + 18 + (pr.j + 0.5) / nv * plotW);
          const tick = 5;
          p.push('<path d="M' + x1 + ' ' + r2(yb + tick) + 'L' + x1 + ' ' + r2(yb)
            + 'L' + x2 + ' ' + r2(yb) + 'L' + x2 + ' ' + r2(yb + tick)
            + '" fill="none" stroke="#666666" stroke-width="0.9"/>');
          p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(yb - 4)
            + '" font-size="' + st.bracketSize + '" fill="#333333" text-anchor="middle">'
            + esc(pr.star) + '</text>');
        });
      }
    });
    p.push('</svg>');
    return p.join('');
  }

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['group,var1,var2,method,n,statistic,p,significance'];
    data.panels.forEach((panel) => panel.pairs.forEach((pr) => {
      lines.push([panel.group, data.vars[pr.i], data.vars[pr.j], data.method,
        pr.n, isFinite(pr.stat) ? pr.stat.toFixed(6) : '',
        isFinite(pr.p) ? pr.p.toExponential(6) : '', pr.star].join(','));
    }));
    return lines.join('\n');
  }

  root.PS = { METHODS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
