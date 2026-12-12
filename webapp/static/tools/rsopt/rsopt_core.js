/* 响应面优化：首列因变量 + 其余自变量 → OLS 拟合 → 每个自变量对的 3D 响应面
 *
 * 一阶模型：y = b0 + Σ bi·xi
 * 二阶模型：一阶 + Σ bii·xi² + Σ bij·xi·xj（标准 RSM 二次模型）
 *
 * 统计：正规方程求 OLS，协方差 MSE·(X'X)^-1，t 检验双尾 p 用 CH.ibeta
 *       （与 R 的 summary(lm) 口径一致）。二阶模型再求驻点：xs = -1/2·B^-1·b，
 *       Hessian 负定时为极大点。
 * 渲染：复用 surface3d_core.js 的 S3D.fig（正交投影 + 画家算法 + 色带）。
 * 依赖：corrheat_core.js（CH.ibeta）、surface3d_core.js（S3D.fig），二者须先加载。
 */
(function (root) {
  'use strict';

  const ORDERS = [
    { id: 1, name: '一阶模型', note: '只含一次项：响应面是一个平面。适合近似线性、找稳定操作点；不能描述曲率与极值。' },
    { id: 2, name: '二阶模型', note: '含平方项与两两交互项：响应面可弯曲，能求内部极大/极小点。样本数需多于参数个数。' },
  ];

  const DEFAULT_STYLE = {
    width: 660, height: 500,
    font: 'Arial', fontSize: 10,
    azim: -60, elev: 22, zAspect: 0.75,
    cmap: 'jet', mesh: true, shade: true, colorbar: true,
    title: '', titleSize: 13, titleColor: '#1c2230',
    axisTitleSize: 10, labelSize: 9, labelColor: '#26303f',
    axisColor: '#333b47', frameColor: '#b9c0cc',
    cbarTitle: '', cbarSize: 9, gridN: 40,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function combos(k) {
    const out = [];
    for (let i = 0; i < k; i++) for (let j = i + 1; j < k; j++) out.push([i, j]);
    return out;
  }

  /* --------------------------- 线性代数 --------------------------- */
  function inverse(M) {
    const n = M.length;
    const A = M.map((row, i) => row.concat(
      Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))));
    for (let col = 0; col < n; col++) {
      let piv = col;
      for (let r = col + 1; r < n; r++) {
        if (Math.abs(A[r][col]) > Math.abs(A[piv][col])) piv = r;
      }
      if (Math.abs(A[piv][col]) < 1e-12) throw new Error('设计矩阵接近奇异：可能有重复列或某因子恒定');
      if (piv !== col) { const t = A[piv]; A[piv] = A[col]; A[col] = t; }
      const d = A[col][col];
      for (let c = 0; c < 2 * n; c++) A[col][c] /= d;
      for (let r = 0; r < n; r++) {
        if (r === col) continue;
        const f = A[r][col];
        if (!f) continue;
        for (let c = 0; c < 2 * n; c++) A[r][c] -= f * A[col][c];
      }
    }
    return A.map((row) => row.slice(n));
  }
  function matVec(M, v) {
    return M.map((row) => row.reduce((s, x, j) => s + x * v[j], 0));
  }

  /* --------------------------- 统计 --------------------------- */
  function designRow(x, order) {
    const row = [1].concat(x);
    if (order === 2) {
      x.forEach((v) => row.push(v * v));
      for (let i = 0; i < x.length; i++) {
        for (let j = i + 1; j < x.length; j++) row.push(x[i] * x[j]);
      }
    }
    return row;
  }
  function termNames(names, order) {
    const out = ['const'].concat(names);
    if (order === 2) {
      names.forEach((n) => out.push(n + '^2'));
      for (let i = 0; i < names.length; i++) {
        for (let j = i + 1; j < names.length; j++) out.push(names[i] + '*' + names[j]);
      }
    }
    return out;
  }

  /* rows[0] = [因变量名, x1名, x2名, ...]；其后每行 = [y, x1, x2, ...] */
  function compute(rows, order) {
    order = Number(order) === 2 ? 2 : 1;
    if (!rows || rows.length < 3) throw new Error('至少要表头 + 2 行数据');
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') {
      throw new Error('统计核心没有加载：本工具依赖 corrheat_core.js');
    }
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const yname = head[0] || 'Y';
    const names = head.slice(1).filter(Boolean);
    const k = names.length;
    if (k !== 3) throw new Error('当前实现面向 3 个自变量，实际读到 ' + k + ' 个');

    const X = [], y = [], dropped = [];
    for (let i = 1; i < rows.length; i++) {
      const r = (rows[i] || []).map(num);
      if (!r.slice(0, k + 1).every(isFinite)) { dropped.push(i + 1); continue; }
      y.push(r[0]); X.push(r.slice(1, k + 1));
    }
    if (X.length < k + 2) throw new Error('有效样本数太少（至少 ' + (k + 2) + ' 行）');

    const D = X.map((row) => designRow(row, order));
    const p = D[0].length;
    if (X.length <= p) {
      throw new Error('样本数 ' + X.length + ' 不大于参数个数 ' + p
        + '，二阶模型无法估计；请增加实验点或改用一阶模型');
    }
    const XtX = Array.from({ length: p }, (_, a) =>
      Array.from({ length: p }, (_, b) => D.reduce((s, row) => s + row[a] * row[b], 0)));
    const Xty = Array.from({ length: p }, (_, a) =>
      D.reduce((s, row, i) => s + row[a] * y[i], 0));
    const inv = inverse(XtX);
    const beta = matVec(inv, Xty);

    const fitted = D.map((row) => row.reduce((s, v, j) => s + v * beta[j], 0));
    const sse = fitted.reduce((s, f, i) => s + (y[i] - f) ** 2, 0);
    const sst = y.reduce((s, v) => s + (v - y.reduce((a, b) => a + b, 0) / y.length) ** 2, 0);
    const df = X.length - p;
    const mse = sse / df;
    const r2 = 1 - sse / sst;
    const terms = termNames(names, order);
    const se = [], tval = [], pval = [];
    beta.forEach((b, i) => {
      const s = Math.sqrt(Math.max(0, mse * inv[i][i]));
      const t = s > 0 ? b / s : 0;
      se.push(s); tval.push(t);
      const pv = df > 0 ? CH.ibeta(df / 2, 0.5, df / (df + t * t)) : NaN;
      pval.push(pv);
    });

    /* 各因子在原始数据中的范围（作图用），其余因子固定在均值 */
    const ranges = [], means = [];
    for (let j = 0; j < k; j++) {
      const col = X.map((r) => r[j]);
      ranges.push([Math.min.apply(null, col), Math.max.apply(null, col)]);
      means.push(col.reduce((a, b) => a + b, 0) / col.length);
    }

    let stationary = null, yOpt = null, maxPoint = true;
    if (order === 2) {
      const lin = beta.slice(1, 4);
      const q = beta.slice(4, 7), cr = beta.slice(7, 10);
      const Bm = [
        [q[0], cr[0] / 2, cr[1] / 2],
        [cr[0] / 2, q[1], cr[2] / 2],
        [cr[1] / 2, cr[2] / 2, q[2]],
      ];
      try {
        const xs = matVec(inverse(Bm), lin.map((v) => -v / 2));
        /* Hessian = 2B；全部特征值 < 0 才是极大点 */
        const tr = Bm[0][0] + Bm[1][1] + Bm[2][2];
        const minor2 = Bm[0][0] * Bm[1][1] - Bm[0][1] * Bm[1][0];
        const det = Bm[0][0] * (Bm[1][1] * Bm[2][2] - Bm[1][2] * Bm[2][1])
          - Bm[0][1] * (Bm[1][0] * Bm[2][2] - Bm[1][2] * Bm[2][0])
          + Bm[0][2] * (Bm[1][0] * Bm[2][1] - Bm[1][1] * Bm[2][0]);
        maxPoint = (tr < 0 && minor2 > 0 && det < 0);
        stationary = xs;
        yOpt = predict({ beta, order }, xs);
      } catch (e) { stationary = null; }
    }

    return {
      yname, names, X, y, order, terms, beta, se, t: tval, p: pval,
      n: X.length, kparam: p, df, mse, r2,
      adjR2: 1 - (1 - r2) * (X.length - 1) / df,
      ranges, means, stationary, yOpt, maxPoint, dropped,
      pairs: combos(k),
    };
  }

  function predict(model, x) {
    const t = designRow(x, model.order);
    return t.reduce((s, v, i) => s + v * model.beta[i], 0);
  }

  /* --------------------------- 出图 --------------------------- */
  function surface(data, pairIdx, gridN) {
    const pair = data.pairs[pairIdx];
    if (!pair) throw new Error('没有这个因子组合');
    const [i, j] = pair;
    const n = Math.max(10, Math.min(80, Number(gridN) || 40));
    const x = [], y = [];
    for (let a = 0; a < n; a++) {
      x.push(data.ranges[i][0] + (data.ranges[i][1] - data.ranges[i][0]) * a / (n - 1));
      y.push(data.ranges[j][0] + (data.ranges[j][1] - data.ranges[j][0]) * a / (n - 1));
    }
    const z = y.map(() => new Array(n).fill(NaN));
    for (let a = 0; a < n; a++) {
      for (let b = 0; b < n; b++) {
        const vec = data.means.slice();
        vec[i] = x[a]; vec[j] = y[b];
        z[b][a] = predict(data, vec);
      }
    }
    return { x, y, z, nx: n, ny: n, pair,
             labs: [data.names[i], data.names[j], data.yname] };
  }

  function render(data, pairIdx, styleIn) {
    if (typeof S3D === 'undefined' || typeof S3D.fig !== 'function') {
      throw new Error('曲面核心没有加载：本工具依赖 surface3d_core.js');
    }
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const g = surface(data, pairIdx, st.gridN);
    const s = {
      width: st.width, height: st.height, font: st.font, fontSize: st.fontSize,
      azim: st.azim, elev: st.elev, zAspect: st.zAspect,
      cmap: st.cmap, mesh: st.mesh, shade: st.shade, colorbar: st.colorbar,
      title: st.title, titleSize: st.titleSize, titleColor: st.titleColor,
      axisTitleSize: st.axisTitleSize, labelSize: st.labelSize, labelColor: st.labelColor,
      axisColor: st.axisColor, frameColor: st.frameColor,
      cbarTitle: st.cbarTitle || data.yname, cbarSize: st.cbarSize,
    };
    return S3D.fig(g, { labs: g.labs }, s);
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['term,estimate,std_error,t_value,p_value,significant'];
    data.terms.forEach((nm, i) => {
      lines.push([nm, data.beta[i].toFixed(6), data.se[i].toFixed(6),
        data.t[i].toFixed(4), data.p[i].toExponential(4),
        data.p[i] < 0.05 ? 'yes' : 'no'].join(','));
    });
    lines.push('');
    lines.push(['model', 'n', 'params', 'df', 'R2', 'adjR2', 'MSE'].join(','));
    lines.push([data.order === 2 ? 'second' : 'first', data.n, data.kparam, data.df,
      data.r2.toFixed(6), data.adjR2.toFixed(6), data.mse.toFixed(6)].join(','));
    if (data.stationary) {
      lines.push('');
      lines.push(['stationary_point', data.stationary.map((v) => v.toFixed(4)).join('|'),
        data.yOpt.toFixed(6), data.maxPoint ? 'maximum' : 'not_maximum'].join(','));
    }
    return lines.join('\n');
  }

  root.RSO = { ORDERS, DEFAULT_STYLE, compute, predict, surface, render, toCsv };
})(window);
