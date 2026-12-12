/* 普式分析（Procrustes analysis）——计算与 SVG 渲染
 *
 * 数据一 / 数据二：行=物质、列=样本（两份列名一致）
 * 数据三：样本 → 分组
 *
 * 口径（与平台截图逐个对上）：
 *   Bray-Curtis（原始计数）→ PCoA 取前两轴 → 中心化 + 各向同性缩放 + 旋转
 *   r = 叠合后的 Procrustes 相关系数，M2 = 1 - r^2，置换检验（默认 999 次）
 *   图上 type2 画在 r * (旋转后的构型) 的位置，因此连线平方和 / ||X||^2 恰好等于 M2
 */
(function (root) {
  'use strict';

  var DEFAULT_STYLE = {
    width: 800, height: 470,
    colA: '#FF9933', colB: '#F63333',
    col3: '#4C78A8', col4: '#55A868',
    pointSize: 3.6, triSize: 4.2,
    lineWidth: 0.9, lineColor: '#1A1A1A',
    showLabels: true, labelSize: 5.8,
    showFrame: true, showCross: true, showRotAxes: true,
    showLegend: true, legendSize: 7.4,
    fontSize: 7.2, titleSize: 9.4, xTitle: '', yTitle: '',
    showStat: true, statSize: 9.2,
    font: 'Arial',
  };

  var DIMS = [
    { id: 'pcoa', name: 'PCoA', note: '主坐标分析：对 Bray-Curtis 距离做特征分解，轴解释度是特征值占比。' },
    { id: 'pca', name: 'PCA', note: '主成分分析：对中心化后的丰度矩阵做特征分解，轴解释度是方差占比。' },
    { id: 'nmds', name: 'NMDS', note: '非度量多维尺度：只保留距离的秩次关系，迭代拟合；没有“解释度”这一说。' },
  ];

  /* ---------- 基础工具 ---------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function family(f) {
    return f === 'Times' ? "Times New Roman, Times, serif" : "Arial, Helvetica, sans-serif";
  }
  function isNum(v) { return v !== '' && v != null && isFinite(Number(v)); }

  function rngFrom(seed) {
    var s = seed >>> 0 || 1;
    return function () {
      s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0;
      return s / 4294967296;
    };
  }

  /* ---------- 线性代数 ---------- */
  function jacobiEigen(Ain, n) {
    var A = Ain.map(function (r) { return r.slice(); });
    var V = [];
    for (var i = 0; i < n; i++) {
      V.push(new Array(n).fill(0));
      V[i][i] = 1;
    }
    for (var sweep = 0; sweep < 100; sweep++) {
      var off = 0;
      for (var p = 0; p < n; p++) for (var q = p + 1; q < n; q++) off += A[p][q] * A[p][q];
      if (off < 1e-20) break;
      for (p = 0; p < n; p++) {
        for (q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-18) continue;
          var theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          var t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          var c = 1 / Math.sqrt(t * t + 1);
          var s = t * c;
          for (var k = 0; k < n; k++) {
            var akp = A[k][p], akq = A[k][q];
            A[k][p] = c * akp - s * akq;
            A[k][q] = s * akp + c * akq;
          }
          for (k = 0; k < n; k++) {
            var apk = A[p][k], aqk = A[q][k];
            A[p][k] = c * apk - s * aqk;
            A[q][k] = s * apk + c * aqk;
          }
          for (k = 0; k < n; k++) {
            var vkp = V[k][p], vkq = V[k][q];
            V[k][p] = c * vkp - s * vkq;
            V[k][q] = s * vkp + c * vkq;
          }
        }
      }
    }
    var idx = [];
    for (i = 0; i < n; i++) idx.push(i);
    idx.sort(function (a, b) { return A[b][b] - A[a][a]; });
    return {
      values: idx.map(function (i) { return A[i][i]; }),
      vectors: idx.map(function (i) { return V.map(function (row) { return row[i]; }); }),
    };
  }

  /* ---------- 距离与降维 ---------- */
  function brayCurtis(M) {
    var n = M.length, D = [];
    for (var i = 0; i < n; i++) D.push(new Array(n).fill(0));
    for (i = 0; i < n; i++) {
      for (var j = i + 1; j < n; j++) {
        var num = 0, den = 0;
        for (var k = 0; k < M[i].length; k++) {
          num += Math.abs(M[i][k] - M[j][k]);
          den += M[i][k] + M[j][k];
        }
        var d = den > 0 ? num / den : 0;
        D[i][j] = D[j][i] = d;
      }
    }
    return D;
  }

  function pcoa(D, dims) {
    var n = D.length, i, j;
    var rowM = new Array(n).fill(0), total = 0;
    for (i = 0; i < n; i++) {
      for (j = 0; j < n; j++) rowM[i] += D[i][j] * D[i][j];
      total += rowM[i];
    }
    total /= (n * n);
    var G = [];
    for (i = 0; i < n; i++) {
      G.push(new Array(n));
      for (j = 0; j < n; j++) {
        G[i][j] = -0.5 * (D[i][j] * D[i][j] - rowM[i] / n - rowM[j] / n + total);
      }
    }
    var eig = jacobiEigen(G, n);
    var pos = eig.values.filter(function (v) { return v > 1e-9; });
    var sumPos = pos.reduce(function (a, b) { return a + b; }, 0) || 1;
    var coords = [];
    for (i = 0; i < n; i++) coords.push([]);
    for (var k = 0; k < dims; k++) {
      var lam = eig.values[k] > 0 ? eig.values[k] : 0;
      for (i = 0; i < n; i++) coords[i].push(eig.vectors[k][i] * Math.sqrt(lam));
    }
    return {
      coords: coords,
      pct: [eig.values[0] / sumPos * 100, eig.values[1] / sumPos * 100],
    };
  }

  function pca(M, dims) {
    var n = M.length, p = M[0].length, i, j;
    var mean = new Array(p).fill(0);
    for (i = 0; i < n; i++) for (j = 0; j < p; j++) mean[j] += M[i][j] / n;
    var C = [];
    for (i = 0; i < p; i++) C.push(new Array(p).fill(0));
    for (i = 0; i < n; i++) {
      for (var a = 0; a < p; a++) {
        for (var b = a; b < p; b++) C[a][b] += (M[i][a] - mean[a]) * (M[i][b] - mean[b]);
      }
    }
    for (a = 0; a < p; a++) for (b = 0; b < a; b++) C[a][b] = C[b][a];
    var eig = jacobiEigen(C, p);
    var sum = eig.values.filter(function (v) { return v > 1e-9; })
      .reduce(function (x, y) { return x + y; }, 0) || 1;
    var coords = [];
    for (i = 0; i < n; i++) {
      var row = [];
      for (var k = 0; k < dims; k++) {
        var s = 0;
        for (j = 0; j < p; j++) s += (M[i][j] - mean[j]) * eig.vectors[k][j];
        row.push(s);
      }
      coords.push(row);
    }
    return {
      coords: coords,
      pct: [Math.max(0, eig.values[0]) / sum * 100, Math.max(0, eig.values[1]) / sum * 100],
    };
  }

  /* SMACOF：单调回归用 PAVA，位移用 Guttman 变换 */
  function pava(y, w) {
    var blocks = [];
    for (var i = 0; i < y.length; i++) {
      blocks.push({ s: y[i] * w[i], w: w[i], n: 1 });
      while (blocks.length > 1) {
        var p = blocks[blocks.length - 2], q = blocks[blocks.length - 1];
        if (p.s / p.w <= q.s / q.w) break;
        p.s += q.s; p.w += q.w; p.n += q.n;
        blocks.pop();
      }
    }
    var out = [];
    blocks.forEach(function (b) {
      for (var k = 0; k < b.n; k++) out.push(b.s / b.w);
    });
    return out;
  }

  function nmds(D, dims) {
    var n = D.length, i, j, k, iter;
    var start = pcoa(D, 2).coords;
    var X = start.map(function (row) { return row.slice(0, 2); });
    var scale = 0;
    for (i = 0; i < n; i++) for (j = i + 1; j < n; j++) scale += D[i][j];
    scale = scale / (n * (n - 1) / 2) || 1;
    var d = [], pairs = [];
    for (i = 0; i < n; i++) {
      d.push(new Array(n).fill(0));
      for (j = i + 1; j < n; j++) pairs.push([i, j]);
    }
    for (iter = 0; iter < 200; iter++) {
      for (i = 0; i < n; i++) {
        for (j = i + 1; j < n; j++) {
          d[i][j] = d[j][i] = Math.hypot(X[i][0] - X[j][0], X[i][1] - X[j][1]) || 1e-9;
        }
      }
      /* 距离的秩 → 用 PAVA 拟合单调回归得到 disparities */
      var order = pairs.slice().sort(function (a, b) { return D[a[0]][a[1]] - D[b[0]][b[1]]; });
      var fit = pava(order.map(function (p) { return d[p[0]][p[1]]; }),
        order.map(function () { return 1; }));
      var disp = new Array(n);
      for (i = 0; i < n; i++) disp[i] = new Array(n).fill(0);
      order.forEach(function (p, t) { disp[p[0]][p[1]] = disp[p[1]][p[0]] = fit[t]; });
      /* Guttman 变换 */
      var nx = [];
      for (i = 0; i < n; i++) nx.push([0, 0]);
      for (i = 0; i < n; i++) {
        var den = 0;
        for (j = 0; j < n; j++) {
          if (i === j) continue;
          var r = disp[i][j] / d[i][j];
          den += r;
          nx[i][0] += r * X[j][0];
          nx[i][1] += r * X[j][1];
        }
        if (den > 0) { nx[i][0] /= den; nx[i][1] /= den; }
      }
      var move = 0;
      for (i = 0; i < n; i++) {
        move += Math.hypot(nx[i][0] - X[i][0], nx[i][1] - X[i][1]);
        X[i] = nx[i];
      }
      if (move < 1e-9 * scale) break;
    }
    /* 统一缩放到与距离同量级 */
    var ss = 0;
    for (i = 0; i < n; i++) ss += X[i][0] * X[i][0] + X[i][1] * X[i][1];
    var dsum = 0, cnt = 0;
    for (i = 0; i < n; i++) for (j = i + 1; j < n; j++) { dsum += D[i][j]; cnt++; }
    var f = (dsum / cnt) / (Math.sqrt(ss / n) || 1);
    return {
      coords: X.map(function (row) { return [row[0] * f, row[1] * f]; }),
      pct: [NaN, NaN],
    };
  }

  /* ---------- Procrustes ---------- */
  function procrustes(X, Y) {
    var n = X.length, i, j, k;
    var mx = [0, 0], my = [0, 0];
    for (i = 0; i < n; i++) {
      mx[0] += X[i][0] / n; mx[1] += X[i][1] / n;
      my[0] += Y[i][0] / n; my[1] += Y[i][1] / n;
    }
    var Xc = [], Yc = [], ssX = 0, ssY = 0;
    for (i = 0; i < n; i++) {
      Xc.push([X[i][0] - mx[0], X[i][1] - mx[1]]);
      Yc.push([Y[i][0] - my[0], Y[i][1] - my[1]]);
      ssX += Xc[i][0] * Xc[i][0] + Xc[i][1] * Xc[i][1];
      ssY += Yc[i][0] * Yc[i][0] + Yc[i][1] * Yc[i][1];
    }
    var sc = ssY > 0 ? Math.sqrt(ssX / ssY) : 1;
    for (i = 0; i < n; i++) { Yc[i][0] *= sc; Yc[i][1] *= sc; }

    /* 2×2 的 H = Yc^T Xc，最优旋转角由 atan2(H01-H10, H00+H11) 给出 */
    var h00 = 0, h01 = 0, h10 = 0, h11 = 0;
    for (i = 0; i < n; i++) {
      h00 += Yc[i][0] * Xc[i][0];
      h01 += Yc[i][0] * Xc[i][1];
      h10 += Yc[i][1] * Xc[i][0];
      h11 += Yc[i][1] * Xc[i][1];
    }
    var ang = Math.atan2(h01 - h10, h00 + h11);
    var c = Math.cos(ang), s = Math.sin(ang);
    var Yrot = Yc.map(function (row) {
      return [row[0] * c - row[1] * s, row[0] * s + row[1] * c];
    });
    /* 也试一次镜像（第二轴取负）再旋转，取叠合更好的那个——与 SVD 允许反射的口径一致 */
    var Yflip = Yc.map(function (row) { return [row[0], -row[1]]; });
    var g00 = 0, g01 = 0, g10 = 0, g11 = 0;
    for (i = 0; i < n; i++) {
      g00 += Yflip[i][0] * Xc[i][0];
      g01 += Yflip[i][0] * Xc[i][1];
      g10 += Yflip[i][1] * Xc[i][0];
      g11 += Yflip[i][1] * Xc[i][1];
    }
    var ang2 = Math.atan2(g01 - g10, g00 + g11);
    var c2 = Math.cos(ang2), s2 = Math.sin(ang2);
    var Yrot2 = Yflip.map(function (row) {
      return [row[0] * c2 - row[1] * s2, row[0] * s2 + row[1] * c2];
    });
    var numA = 0, numB = 0, ssA = 0, ssB = 0;
    for (i = 0; i < n; i++) {
      numA += Xc[i][0] * Yrot[i][0] + Xc[i][1] * Yrot[i][1];
      numB += Xc[i][0] * Yrot2[i][0] + Xc[i][1] * Yrot2[i][1];
      ssA += Yrot[i][0] * Yrot[i][0] + Yrot[i][1] * Yrot[i][1];
      ssB += Yrot2[i][0] * Yrot2[i][0] + Yrot2[i][1] * Yrot2[i][1];
    }
    if (ssB > 0 && numB / Math.sqrt(ssB) > (ssA > 0 ? numA / Math.sqrt(ssA) : -Infinity)) {
      Yrot = Yrot2;
      ang = ang2;
      ang = Math.PI - ang; /* 镜像后坐标轴方向要跟着翻 */
    }
    var num = 0, ssYr = 0;
    for (i = 0; i < n; i++) {
      num += Xc[i][0] * Yrot[i][0] + Xc[i][1] * Yrot[i][1];
      ssYr += Yrot[i][0] * Yrot[i][0] + Yrot[i][1] * Yrot[i][1];
    }
    var r = ssX > 0 && ssYr > 0 ? num / Math.sqrt(ssX * ssYr) : 0;
    var Yfit = Yrot.map(function (row) { return [row[0] * r, row[1] * r]; });
    var ss = 0;
    for (i = 0; i < n; i++) {
      ss += (Xc[i][0] - Yfit[i][0]) ** 2 + (Xc[i][1] - Yfit[i][1]) ** 2;
    }
    return { X: Xc, Y: Yfit, Yrot: Yrot, r: r, m2: 1 - r * r, ss: ss, ang: ang, ssX: ssX };
  }

  /* ---------- 解析三张表 ---------- */
  function parseMat(rows) {
    var head = rows[0] || [];
    var cols = [];
    for (var j = 1; j < head.length; j++) {
      var s = String(head[j] == null ? '' : head[j]).trim();
      if (s) cols.push({ idx: j, name: s });
    }
    var body = rows.slice(1).filter(function (r) { return r && String(r[0] || '').trim() !== ''; });
    return {
      cols: cols.map(function (c) { return c.name; }),
      body: body,
      idx: cols.map(function (c) { return c.idx; }),
      names: body.map(function (r) { return String(r[0]).trim(); }),
    };
  }

  function parseGroup(rows) {
    var out = {};
    var order = [];
    var start = 0;
    if (rows[0] && String(rows[0][1] || '').toLowerCase().match(/group|组/)) start = 1;
    for (var i = start; i < rows.length; i++) {
      var r = rows[i];
      if (!r) continue;
      var s = String(r[0] == null ? '' : r[0]).trim();
      var g = String(r[1] == null ? '' : r[1]).trim();
      if (!s || !g) continue;
      if (!out[s]) { out[s] = g; if (order.indexOf(g) < 0) order.push(g); }
    }
    return { map: out, groups: order };
  }

  function compute(t1, t2, t3, opt) {
    opt = opt || {};
    var dim = opt.dim || 'pcoa';
    var nperm = Number(opt.nperm || 999);
    var seed = Number(opt.seed || 20261125);
    var A = parseMat(t1), B = parseMat(t2), G = parseGroup(t3);
    if (!A.cols.length || !B.cols.length) throw new Error('数据一/数据二缺少样本列');
    if (!G.groups.length) throw new Error('数据三分组表是空的');

    var samples = A.cols.filter(function (c) {
      return B.cols.indexOf(c) >= 0 && G.map[c] != null;
    });
    if (samples.length < 3) throw new Error('三张表能对上的样本不足 3 个');
    if (samples.length < 4) throw new Error('样本太少，普式分析至少要 4 个样本');

    function mat(P) {
      var out = [];
      for (var i = 0; i < P.body.length; i++) {
        var row = P.body[i], vals = [], ok = true;
        for (var k = 0; k < samples.length; k++) {
          var j = P.cols.indexOf(samples[k]);
          var v = row[P.idx[j]];
          if (!isNum(v)) { ok = false; break; }
          vals.push(Number(v));
        }
        if (ok) out.push(vals);
      }
      return out;
    }
    var M1 = mat(A), M2 = mat(B);
    if (M1.length < 2) throw new Error('可用的物质少于 2 行');
    if (M1.length !== M2.length) {
      var nmin = Math.min(M1.length, M2.length);
      M1 = M1.slice(0, nmin); M2 = M2.slice(0, nmin);
    }

    var nFeat = M1.length;
    /* mat() 给的是 物质 × 样本，降维要的是 样本 × 物质，这里转置 */
    function transpose(M) {
      var out = [];
      for (var j = 0; j < M[0].length; j++) {
        out.push(M.map(function (r) { return r[j]; }));
      }
      return out;
    }
    M1 = transpose(M1); M2 = transpose(M2);

    function ord(M) {
      if (dim === 'pca') return pca(M, 2);
      if (dim === 'nmds') return nmds(brayCurtis(M), 2);
      return pcoa(brayCurtis(M), 2);
    }
    var o1 = ord(M1), o2 = ord(M2);
    var fit = procrustes(o1.coords, o2.coords);

    var rnd = rngFrom(seed);
    var idx = [];
    for (var i = 0; i < samples.length; i++) idx.push(i);
    var cnt = 0, perm = [];
    for (var t = 0; t < nperm; t++) {
      for (var q = idx.length - 1; q > 0; q--) {
        var jj = Math.floor(rnd() * (q + 1));
        var tmp = idx[q]; idx[q] = idx[jj]; idx[jj] = tmp;
      }
      var Yp = idx.map(function (k) { return o2.coords[k]; });
      var m = procrustes(o1.coords, Yp).m2;
      perm.push(m);
      if (m <= fit.m2 + 1e-12) cnt += 1;
    }

    var groups = G.groups.filter(function (g) {
      return samples.some(function (s) { return G.map[s] === g; });
    });
    return {
      samples: samples, groups: groups,
      gmap: G.map,
      X: fit.X, Y: fit.Y, r: fit.r, m2: fit.m2, ss: fit.ss,
      ang: fit.ang, p: (cnt + 1) / (nperm + 1), nperm: nperm,
      pct1: o1.pct, pct2: o2.pct, dim: dim,
      nFeat: nFeat, nSample: samples.length,
      permMin: Math.min.apply(null, perm),
    };
  }

  /* ---------- 渲染 ---------- */
  function niceTicks(lo, hi, count) {
    var span = hi - lo;
    if (!(span > 0)) return [lo];
    var raw = span / Math.max(2, count);
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var cands = [1, 2, 2.5, 3, 5, 10].map(function (m) { return m * mag; });
    var step = cands[cands.length - 1];
    for (var i = 0; i < cands.length; i++) if (cands[i] >= raw) { step = cands[i]; break; }
    var out = [];
    for (var v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    }
    return out;
  }

  function fmtTick(v) {
    if (Math.abs(v) >= 1) return String(Math.round(v * 100) / 100);
    return String(Math.round(v * 1000) / 1000);
  }

  function render(data, style) {
    var st = Object.assign({}, DEFAULT_STYLE, style || {});
    var W = Number(st.width), H = Number(st.height);
    var ml = 68, mr = 100, mt = 40, mb = 50;
    var pw = W - ml - mr, ph = H - mt - mb;
    var n = data.samples.length;

    var allx = [], ally = [];
    data.X.forEach(function (p) { allx.push(p[0]); ally.push(p[1]); });
    data.Y.forEach(function (p) { allx.push(p[0]); ally.push(p[1]); });
    var xmin = Math.min.apply(null, allx), xmax = Math.max.apply(null, allx);
    var ymin = Math.min.apply(null, ally), ymax = Math.max.apply(null, ally);
    var xpad = (xmax - xmin) * 0.06 || 0.1, ypad = (ymax - ymin) * 0.06 || 0.1;
    xmin -= xpad; xmax += xpad; ymin -= ypad; ymax += ypad;

    var mapX = function (v) { return ml + (v - xmin) / ((xmax - xmin) || 1) * pw; };
    var mapY = function (v) { return mt + ph - (v - ymin) / ((ymax - ymin) || 1) * ph; };

    var p = [];
    var clipId = 'pclip' + (render.seq = (render.seq || 0) + 1);
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    p.push('<defs><clipPath id="' + clipId + '"><rect x="' + ml + '" y="' + mt
      + '" width="' + pw + '" height="' + ph + '"/></clipPath></defs>');

    /* 旋转后的坐标轴（type2 的坐标框架方向），画在原点 */
    if (st.showRotAxes) {
      var c = Math.cos(data.ang), s = Math.sin(data.ang);
      var T = 4 * Math.max(xmax - xmin, ymax - ymin);
      [[c, s], [-s, c]].forEach(function (d) {
        p.push('<line x1="' + r2(mapX(-d[0] * T)) + '" y1="' + r2(mapY(-d[1] * T))
          + '" x2="' + r2(mapX(d[0] * T)) + '" y2="' + r2(mapY(d[1] * T))
          + '" stroke="#D2D2D2" stroke-width="0.9" clip-path="url(#' + clipId + ')"/>');
      });
    }
    /* 0 处虚线十字 */
    if (st.showCross) {
      if (ymin < 0 && ymax > 0) {
        p.push('<line x1="' + ml + '" y1="' + r2(mapY(0)) + '" x2="' + (ml + pw)
          + '" y2="' + r2(mapY(0)) + '" stroke="#D6D6D6" stroke-width="0.9" stroke-dasharray="6 4"/>');
      }
      if (xmin < 0 && xmax > 0) {
        p.push('<line x1="' + r2(mapX(0)) + '" y1="' + mt + '" x2="' + r2(mapX(0))
          + '" y2="' + (mt + ph) + '" stroke="#D6D6D6" stroke-width="0.9" stroke-dasharray="6 4"/>');
      }
    }

    /* 配对连线 */
    for (var i = 0; i < n; i++) {
      p.push('<line x1="' + r2(mapX(data.X[i][0])) + '" y1="' + r2(mapY(data.X[i][1]))
        + '" x2="' + r2(mapX(data.Y[i][0])) + '" y2="' + r2(mapY(data.Y[i][1]))
        + '" stroke="' + esc(st.lineColor) + '" stroke-width="' + st.lineWidth
        + '" stroke-linecap="round"/>');
    }

    /* 点：圆=type1，三角=type2，按分组着色 */
    var palette = [st.colA, st.colB, st.col3, st.col4];
    function colorOf(g) {
      var k = data.groups.indexOf(g);
      return palette[(k < 0 ? 0 : k) % palette.length];
    }
    for (i = 0; i < n; i++) {
      var col = colorOf(data.gmap[data.samples[i]]);
      var cx = r2(mapX(data.X[i][0])), cy = r2(mapY(data.X[i][1]));
      p.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + st.pointSize
        + '" fill="' + esc(col) + '"/>');
      var tx = r2(mapX(data.Y[i][0])), ty = r2(mapY(data.Y[i][1])), t = st.triSize;
      p.push('<polygon points="' + tx + ',' + r2(ty - t * 1.25) + ' ' + r2(tx - t * 1.1) + ','
        + r2(ty + t * 0.75) + ' ' + r2(tx + t * 1.1) + ',' + r2(ty + t * 0.75)
        + '" fill="' + esc(col) + '"/>');
    }
    if (st.showLabels) {
      for (i = 0; i < n; i++) {
        var lx = mapX(data.X[i][0]), ly = mapY(data.X[i][1]);
        var left = data.X[i][0] < 0;
        p.push('<text x="' + r2(lx + (left ? -5 : 5)) + '" y="' + r2(ly + (left ? 2 : -6))
          + '" font-size="' + st.labelSize + '" fill="#333333" text-anchor="'
          + (left ? 'end' : 'start') + '">' + esc(data.samples[i]) + '</text>');
      }
    }

    /* 轴与刻度 */
    if (st.showFrame) {
      p.push('<rect x="' + ml + '" y="' + mt + '" width="' + pw + '" height="' + ph
        + '" fill="none" stroke="#333333" stroke-width="0.8"/>');
    }
    var xt = niceTicks(xmin, xmax, 5), yt = niceTicks(ymin, ymax, 5);
    xt.forEach(function (v) {
      var x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + (mt + ph) + '" x2="' + x + '" y2="' + (mt + ph + 3.4)
        + '" stroke="#333333" stroke-width="0.8"/>');
      p.push('<text x="' + x + '" y="' + (mt + ph + st.fontSize + 8) + '" font-size="' + st.fontSize
        + '" fill="#1A1A1A" text-anchor="middle">' + esc(fmtTick(v)) + '</text>');
    });
    yt.forEach(function (v) {
      var y = r2(mapY(v));
      p.push('<line x1="' + (ml - 3.4) + '" y1="' + y + '" x2="' + ml + '" y2="' + y
        + '" stroke="#333333" stroke-width="0.8"/>');
      p.push('<text x="' + (ml - 6) + '" y="' + r2(y + st.fontSize * 0.34) + '" font-size="'
        + st.fontSize + '" fill="#1A1A1A" text-anchor="end">' + esc(fmtTick(v)) + '</text>');
    });

    /* 轴标题 */
    var dimName = data.dim === 'pca' ? 'PC' : (data.dim === 'nmds' ? 'NMDS' : 'PCo');
    var x0 = data.dim === 'pcoa' ? 'PCo1' : (data.dim === 'pca' ? 'PC1' : 'NMDS1');
    var y0 = data.dim === 'pcoa' ? 'PCo2' : (data.dim === 'pca' ? 'PC2' : 'NMDS2');
    var xtTitle = st.xTitle || (x0 + (isFinite(data.pct1[0]) ? '(' + data.pct1[0].toFixed(2) + '%)' : ''));
    var ytTitle = st.yTitle || (y0 + (isFinite(data.pct1[1]) ? '(' + data.pct1[1].toFixed(2) + '%)' : ''));
    p.push('<text x="' + r2(ml + pw / 2) + '" y="' + (H - 8) + '" font-size="' + st.titleSize
      + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle">' + esc(xtTitle) + '</text>');
    var ty2 = r2(mt + ph / 2);
    p.push('<text x="16" y="' + ty2 + '" font-size="' + st.titleSize
      + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle" transform="rotate(-90 16 '
      + ty2 + ')">' + esc(ytTitle) + '</text>');

    /* 顶部统计量 */
    if (st.showStat) {
      p.push('<text x="' + r2(ml + pw / 2) + '" y="' + (mt - 12) + '" font-size="' + st.statSize
        + '" font-weight="bold" fill="#1A1A1A" text-anchor="middle">M2 = ' + data.m2.toFixed(4)
        + '    P-value = ' + data.p.toFixed(4) + '</text>');
    }

    /* 图例：分组 + 类型 */
    if (st.showLegend) {
      var lx = W - mr + 16;
      var ly = mt + ph * 0.34;
      p.push('<text x="' + lx + '" y="' + r2(ly - 12) + '" font-size="' + st.legendSize
        + '" fill="#1A1A1A">group</text>');
      data.groups.forEach(function (g, gi) {
        var y = ly + gi * (st.legendSize * 1.9);
        p.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(y) + '" r="' + st.pointSize
          + '" fill="' + esc(colorOf(g)) + '"/>');
        p.push('<text x="' + r2(lx + 13) + '" y="' + r2(y + st.legendSize * 0.34)
          + '" font-size="' + st.legendSize + '" fill="#1A1A1A">' + esc(g) + '</text>');
      });
      var y2 = ly + data.groups.length * (st.legendSize * 1.9) + 22;
      p.push('<text x="' + lx + '" y="' + r2(y2 - 10) + '" font-size="' + st.legendSize
        + '" fill="#1A1A1A">type</text>');
      p.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(y2 + 3) + '" r="' + st.pointSize
        + '" fill="#1A1A1A"/>');
      p.push('<text x="' + r2(lx + 13) + '" y="' + r2(y2 + 3 + st.legendSize * 0.34)
        + '" font-size="' + st.legendSize + '" fill="#1A1A1A">type1</text>');
      var y3 = y2 + st.legendSize * 1.9;
      p.push('<polygon points="' + r2(lx + 4) + ',' + r2(y3 - st.triSize * 1.2) + ' '
        + r2(lx + 4 - st.triSize) + ',' + r2(y3 + st.triSize * 0.7) + ' '
        + r2(lx + 4 + st.triSize) + ',' + r2(y3 + st.triSize * 0.7) + '" fill="#1A1A1A"/>');
      p.push('<text x="' + r2(lx + 13) + '" y="' + r2(y3 + st.legendSize * 0.34)
        + '" font-size="' + st.legendSize + '" fill="#1A1A1A">type2</text>');
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    var line = ['sample,group,type1_axis1,type1_axis2,type2_axis1,type2_axis2,residual'];
    for (var i = 0; i < data.samples.length; i++) {
      var dx = data.X[i][0] - data.Y[i][0], dy = data.X[i][1] - data.Y[i][1];
      line.push([data.samples[i], data.gmap[data.samples[i]],
        r2(data.X[i][0]), r2(data.X[i][1]), r2(data.Y[i][0]), r2(data.Y[i][1]),
        r2(Math.hypot(dx, dy))].join(','));
    }
    line.push('');
    line.push(['M2', r2(data.m2), 'r', r2(data.r), 'P', r2(data.p), 'perm', data.nperm].join(','));
    return line.join('\n');
  }

  root.PROC = {
    compute: compute, render: render, toCsv: toCsv,
    DEFAULT_STYLE: DEFAULT_STYLE, DIMS: DIMS,
  };
})(window);
