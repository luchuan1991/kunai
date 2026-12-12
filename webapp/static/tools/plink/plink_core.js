/* 分组配对检验连线图（指数比例）
 * 表结构：第 1 列变量（= 每幅小图标题）、第 2 列颜色分组、第 3 列起为参与配对检验的各组；
 * 同一行跨列两两配对，NA 不参与涉及该列的那次检验。
 * t 分布尾概率复用 corrheat_core.js 的 CH.ibeta，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Times', fontSize: 9.5, labelSize: 10.5,
    colors: ['#FDBE39', '#1A1A1A', '#4C78A8', '#C44E52', '#55A868'],
    width: 720, height: 470,
    pointSize: 4.6, lineWidth: 0.9, lineColor: '#4D4D4D',
    showLines: true, showBrackets: true, log: false,
    showLegend: true, legendSize: 9.5,
    titleSize: 13, yTitle: '', axisColor: '#4D4D4D',
  };
  const TESTS = [
    { id: 't', name: '配对T检验', note: '比较两列差值的均值是否偏离 0，要求差值近似正态；对离群值敏感' },
    { id: 'wilcox', name: '配对秩和检验', note: 'Wilcoxon 符号秩，比较差值的中位数，不要求正态；样本少时用精确分布' },
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    if (f === 'Times') return '"Times New Roman", "SimSun", serif';
    return '"Arial", "Microsoft YaHei", sans-serif';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
  }
  function rankAvg(a) {
    const idx = a.map((v, i) => i).sort((x, y) => a[x] - a[y]);
    const r = new Array(a.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && a[idx[j + 1]] === a[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    return r;
  }
  function hasCH() { return typeof CH !== 'undefined' && typeof CH.ibeta === 'function'; }
  function tSF2(t, df) {
    if (!isFinite(t) || !isFinite(df) || df <= 0 || !hasCH()) return NaN;
    return CH.ibeta(df / 2, 0.5, df / (df + t * t));
  }
  function tPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) d.push(a[i] - b[i]);
    if (d.length < 2) return { stat: NaN, p: NaN };
    const se = sd(d) / Math.sqrt(d.length);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = mean(d) / se;
    return { stat: t, p: tSF2(t, d.length - 1) };
  }
  /* Wilcoxon 符号秩：无结时 DP 精确分布，有结退正态近似 */
  function wilcoxPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) { const v = a[i] - b[i]; if (v !== 0) d.push(v); }
    if (!d.length) return { stat: NaN, p: 1 };
    const abs = d.map(Math.abs), r = rankAvg(abs);
    let W = 0;
    d.forEach((v, i) => { if (v > 0) W += r[i]; });
    const sum = d.length * (d.length + 1) / 2;
    if (d.length <= 60) {
      /* 把秩乘以 2 变成整数（并列时取平均秩会出现 .5），再枚举符号组合 */
      const rr = r.map((v) => Math.round(v * 2));
      const maxS = rr.reduce((s, v) => s + v, 0);
      let ways = new Array(maxS + 1).fill(0);
      ways[0] = 1;
      rr.forEach((v) => {
        const nx = ways.slice();
        for (let s = 0; s + v <= maxS; s++) if (ways[s]) nx[s + v] += ways[s];
        ways = nx;
      });
      const W2 = Math.round(W * 2);
      let lo = 0, hi = 0;
      for (let s = 0; s <= maxS; s++) {
        if (s <= W2) lo += ways[s];
        if (s >= W2) hi += ways[s];
      }
      const tot = Math.pow(2, d.length);
      return { stat: Math.min(W, sum - W), p: Math.min(1, 2 * Math.min(lo, hi) / tot) };
    }
    let tc = 0;
    Object.keys(cnt).forEach((k) => { const t = cnt[k]; tc += t ** 3 - t; });
    const m = d.length * (d.length + 1) / 4;
    const varW = d.length * (d.length + 1) * (2 * d.length + 1) / 24 - tc / 48;
    if (!(varW > 0) || !hasCH()) return { stat: Math.min(W, sum - W), p: NaN };
    const z = Math.max(0, Math.abs(W - m) - 0.5) / Math.sqrt(varW);
    return { stat: Math.min(W, sum - W), p: Math.min(1, 2 * CH.normSF(z)) };
  }
  function starOf(p) {
    if (!isFinite(p)) return 'ns';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }
  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p >= 1e-4) return p.toFixed(4);
    return p.toExponential(1);
  }

  /* 解析：第 1 列变量、第 2 列色组、其余列为配对组；无表头时按首行是否全数值判断 */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行数据');
    const h = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    let headless = false;
    if (h.length > 2 && isFinite(num(h[2])) && isFinite(num(h[1])) === false) headless = false;
    if (h.length > 2 && isFinite(num(h[2])) && isFinite(num(h[1]))) headless = true;
    const start = headless ? 0 : 1;
    const cols = headless
      ? h.slice(2).map((x, i) => 'G' + (i + 1))
      : h.slice(2);
    const body = [];
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const v = String(r[0] == null ? '' : r[0]).trim();
      const g = String(r[1] == null ? '' : r[1]).trim();
      if (!v || !g) continue;
      const vals = cols.map((_, k) => num(r[k + 2]));
      body.push({ v, g, vals });
    }
    if (!cols.length) throw new Error('配对列少于 1 列');
    return { cols, body };
  }

  function niceTicks(lo, hi, want) {
    const span = (hi - lo) || 1;
    const raw = span / (want || 4);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 3, 5, 10].map((m) => m * mag);
    let step = cands[0];
    for (let i = 0; i < cands.length; i++) if (cands[i] >= raw) { step = cands[i]; break; }
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Number(v.toFixed(10)));
    }
    return out;
  }

  function compute(rows, opt) {
    opt = opt || {};
    const test = opt.test === 'wilcox' ? 'wilcox' : 't';
    const log = !!opt.log;
    const { cols, body } = parse(rows);
    const vars = [], groups = [];
    body.forEach((r) => {
      if (vars.indexOf(r.v) < 0) vars.push(r.v);
      if (groups.indexOf(r.g) < 0) groups.push(r.g);
    });
    const pairs = [];
    for (let i = 0; i < cols.length; i++) {
      for (let j = i + 1; j < cols.length; j++) pairs.push([i, j]);
    }

    const panels = vars.map((v) => {
      const rowsV = body.filter((r) => r.v === v);
      let ymin = Infinity, ymax = -Infinity;
      rowsV.forEach((r) => r.vals.forEach((y) => {
        if (!isFinite(y)) return;
        if (log && y <= 0) return;
        ymin = Math.min(ymin, y);
        ymax = Math.max(ymax, y);
      }));
      if (!isFinite(ymin)) { ymin = 0; ymax = 1; }
      const tests = pairs.map(([i, j]) => {
        const a = [], b = [];
        rowsV.forEach((r) => {
          const x = r.vals[i], y = r.vals[j];
          if (isFinite(x) && isFinite(y)) { a.push(x); b.push(y); }
        });
        if (a.length < 3) {
          return { i, j, n: a.length, p: NaN, star: 'ns', m1: NaN, m2: NaN, diff: NaN, stat: NaN };
        }
        const tr = test === 'wilcox' ? wilcoxPaired(a, b) : tPaired(a, b);
        return {
          i, j, n: a.length, p: tr.p, stat: tr.stat, star: starOf(tr.p),
          m1: mean(a), m2: mean(b), diff: mean(a) - mean(b),
        };
      }).filter((t) => t.n >= 3);
      return { v, rows: rowsV, ymin, ymax, tests };
    });

    return { cols, vars, groups, body, panels, test, log, nRow: body.length };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.panels || !data.panels.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60">'
        + '<text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(520, Number(st.width) || 720);
    const H = Math.max(340, Number(st.height) || 470);
    const nP = data.panels.length;
    const ml = Math.max(44, Number(st.labelSize) * 4.2);
    const mr = st.showLegend ? 78 : 18;
    const top = Number(st.titleSize) + 22;
    const bottom = 46;
    const gap = Math.max(38, Number(st.labelSize) * 3.6);
    const avail = W - ml - mr - gap * (nP - 1);
    const pw = Math.max(90, avail / nP);
    const ph = H - top - bottom;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    data.panels.forEach((pn, pi) => {
      /* 某面板全是非正值时 log 无定义，自动退回线性，避免整幅图变空白 */
      const useLog = !!data.log && pn.ymin > 0 && isFinite(pn.ymin) && pn.ymax > 0;
      const x0 = ml + pi * (pw + gap);
      const yTop = top, yBot = top + ph;

      /* 值域：顶部留白按“实际有几层括号”给，避免层数少时上方大片空白 */
      const nSig = pn.tests.filter((t) => t.star !== 'ns').length;
      let ylo, yhi;
      if (useLog) {
        const dec = Math.log10(pn.ymax) - Math.log10(pn.ymin);
        ylo = Math.pow(10, Math.log10(pn.ymin) - 0.05 * dec);
        yhi = Math.pow(10, Math.log10(pn.ymax) + (0.22 + 0.090 * nSig) * dec);
      } else {
        const span = pn.ymax - pn.ymin;
        if (pn.ymin > 0) {
          /* 数据贴着 0 时给一点下余量，否则点会被 x 轴切掉一半 */
          ylo = (pn.ymin < 0.02 * span) ? -0.035 * span : 0;
        } else {
          ylo = pn.ymin - 0.06 * span;
        }
        yhi = pn.ymax + (0.205 + 0.075 * nSig) * (pn.ymax - ylo);
      }
      const mapY = (v) => {
        if (useLog) {
          const a = Math.log10(Math.max(v, ylo)), l0 = Math.log10(ylo), l1 = Math.log10(yhi);
          return yBot - (a - l0) / ((l1 - l0) || 1) * ph;
        }
        return yBot - (v - ylo) / ((yhi - ylo) || 1) * ph;
      };
      const nC = data.cols.length;
      const inner = pw * 0.72;
      const step = inner / Math.max(1, nC - 1);
      const xAt = (i) => x0 + pw / 2 + (i - (nC - 1) / 2) * step;

      /* y 刻度 */
      let ticks;
      if (useLog) {
        ticks = [];
        for (let k = -6; k <= 8; k++) {
          const t = Math.pow(10, k);
          if (t >= ylo && t <= Math.max(pn.ymax * 1.6, ylo * 10)) ticks.push(t);
        }
      } else {
        ticks = niceTicks(ylo, yhi, 5);
      }
      ticks.forEach((v) => {
        const y = r2(mapY(v));
        p.push('<line x1="' + r2(x0 - 3.2) + '" y1="' + y + '" x2="' + r2(x0) + '" y2="' + y
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<text x="' + r2(x0 - 6) + '" y="' + r2(y + st.fontSize * 0.34) + '" font-size="'
          + st.fontSize + '" font-weight="bold" fill="#1A1A1A" text-anchor="end">'
          + esc(String(v)) + '</text>');
      });
      /* 轴线 */
      p.push('<line x1="' + r2(x0) + '" y1="' + yTop + '" x2="' + r2(x0) + '" y2="' + yBot
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<line x1="' + r2(x0) + '" y1="' + yBot + '" x2="' + r2(x0 + pw) + '" y2="' + yBot
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      /* x 刻度 */
      const labY = yBot + st.fontSize + 9;
      data.cols.forEach((c, i) => {
        const x = r2(xAt(i));
        p.push('<line x1="' + x + '" y1="' + yBot + '" x2="' + x + '" y2="' + r2(yBot + 3.2)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<text x="' + x + '" y="' + r2(labY) + '" font-size="' + st.fontSize
          + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle">' + esc(c) + '</text>');
      });
      /* 连线 */
      if (st.showLines) {
        pn.rows.forEach((r) => {
          const ok = r.vals.every((y, k) => isFinite(y) && (!useLog || y > 0));
          if (!ok) return;
          const d = r.vals.map((y, k) => r2(xAt(k)) + ' ' + r2(mapY(y))).join(' L');
          p.push('<path d="M' + d + '" fill="none" stroke="' + esc(st.lineColor)
            + '" stroke-width="' + st.lineWidth + '" stroke-linecap="round"/>');
        });
      }
      /* 点 */
      const rad = Number(st.pointSize);
      data.groups.forEach((g, gi) => {
        const color = st.colors[gi % st.colors.length];
        pn.rows.forEach((r) => {
          if (r.g !== g) return;
          r.vals.forEach((y, k) => {
            if (!isFinite(y) || (useLog && y <= 0)) return;
            p.push('<circle cx="' + r2(xAt(k)) + '" cy="' + r2(mapY(y)) + '" r="' + rad
              + '" fill="' + esc(color) + '"/>');
          });
        });
      });
      /* 括号：纵坐标用面板比例，与数据量级无关 */
      if (st.showBrackets) {
        let lvl = 0;
        pn.tests.slice()
          .filter((t) => t.star !== 'ns')
          .sort((a, b) => ((a.j - a.i) - (b.j - b.i)) || (a.i - b.i))
          .forEach((t) => {
          /* 与 Python 版同一套：最宽的一条贴顶，窄的依次往下 */
          const y = yTop + ph * (0.052 + 0.079 * (nSig - 1 - lvl));
          lvl += 1;
          const xa = xAt(t.i), xb = xAt(t.j), cap = 7;
          p.push('<path d="M' + r2(xa) + ' ' + r2(y + cap) + ' L' + r2(xa) + ' ' + r2(y)
            + ' L' + r2(xb) + ' ' + r2(y) + ' L' + r2(xb) + ' ' + r2(y + cap)
            + '" fill="none" stroke="#333333" stroke-width="0.9"/>');
          p.push('<text x="' + r2((xa + xb) / 2) + '" y="' + r2(y - 3) + '" font-size="'
            + (st.fontSize + 0.5) + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle">'
            + esc(t.star) + '</text>');
        });
      }
      /* 面板标题 */
      p.push('<text x="' + r2(x0 + pw / 2) + '" y="' + r2(top - 14) + '" font-size="'
        + st.titleSize + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle">'
        + esc(pn.v) + '</text>');
      /* 左侧第一个面板的 y 轴标题 */
      if (pi === 0 && st.yTitle) {
        const ty = r2(yTop + ph / 2), tx = r2(x0 - st.labelSize * 2.9);
        p.push('<text x="' + tx + '" y="' + ty + '" font-size="' + st.labelSize
          + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle" transform="rotate(-90 '
          + tx + ' ' + ty + ')">' + esc(st.yTitle + (useLog ? ' (log10)' : '')) + '</text>');
      }
    });

    /* 图例 */
    if (st.showLegend) {
      const lx = W - mr + 12, ly = top + ph * 0.55;
      data.groups.forEach((g, gi) => {
        const y = ly + gi * (st.legendSize * 1.7);
        p.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(y) + '" r="' + Number(st.pointSize)
          + '" fill="' + esc(st.colors[gi % st.colors.length]) + '"/>');
        p.push('<text x="' + r2(lx + 14) + '" y="' + r2(y + st.legendSize * 0.34)
          + '" font-size="' + st.legendSize + '" font-weight="bold" fill="#1A1A1A">'
          + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['var,pair,n,mean1,mean2,mean_diff,stat,p,significance'];
    data.panels.forEach((pn) => {
      pn.tests.forEach((t) => {
        lines.push([pn.v, data.cols[t.i] + ' vs ' + data.cols[t.j], t.n,
          isFinite(t.m1) ? t.m1.toFixed(4) : '', isFinite(t.m2) ? t.m2.toFixed(4) : '',
          isFinite(t.diff) ? t.diff.toFixed(4) : '',
          isFinite(t.stat) ? t.stat.toFixed(4) : '',
          isFinite(t.p) ? t.p.toExponential(6) : '', t.star].join(','));
      });
    });
    return lines.join('\n');
  }

  root.PLINK = { TESTS, DEFAULT_STYLE, compute, render, toCsv, fmtP, starOf };
})(window);
