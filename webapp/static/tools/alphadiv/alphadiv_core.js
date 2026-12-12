/* α 多样性指数计算：丰度表 → 9 个指数 → 一张矢量表
 *
 * 输出是表不是图，所以这里直接把表画成 SVG（文字是矢量的，PNG/PDF 导出照样清晰）。
 *
 * 指数与公式（逐样本，计数矩阵）：
 *   S.obs        检出 OTU 数（count > 0）
 *   S.chao1      f2>0：S + f1²/(2f2)；f2=0：S + f1(f1−1)/2（偏差校正）
 *   se.chao1     f2>0：√[f2(0.5a² + a³ + 0.25a⁴)]，a = f1/f2；f2=0 用 Chao(1984) 的校正式
 *   S.ACE        Sabund + Srare/C + f1·γ²/C，C = 1 − f1/Nrare，rare 定义为 count ≤ 10
 *   se.ACE       √[Srare(1−C)/C + f1·γ²/C]
 *   Shannon      H = −Σ p ln p，再换算到所选底数（e / 2 / 10）
 *   Gini-Simpson 1 − Σ p²（不是经典 Simpson 的 Σp²，趋势与丰富度同向）
 *   Pielou       H / ln(S)，与对数底数无关
 *   Good's cov.  1 − f1/N
 */
(function (root) {
  'use strict';

  const K_RARE = 10;          // ACE 的稀有物种阈值（Chao & Lee 1992 用 10）
  const BASES = [
    { id: 'e', label: 'e（自然对数，nats）', v: Math.E },
    { id: '2', label: '2（bits）', v: 2 },
    { id: '10', label: '10（dits）', v: 10 },
  ];
  const COLS = [
    { key: 'sample', cn: '样本', num: false, w: 88 },
    { key: 'depth', cn: '深度', num: true, w: 64, int: true },
    { key: 'obs', cn: 'S.obs', num: true, w: 58, int: true },
    { key: 'chao1', cn: 'S.chao1', num: true, w: 74 },
    { key: 'seChao1', cn: 'se.chao1', num: true, w: 76 },
    { key: 'ace', cn: 'S.ACE', num: true, w: 72 },
    { key: 'seAce', cn: 'se.ACE', num: true, w: 70 },
    { key: 'shannon', cn: 'Shannon', num: true, w: 72 },
    { key: 'simpson', cn: 'Gini-Simpson', num: true, w: 96 },
    { key: 'pielou', cn: 'Pielou', num: true, w: 64 },
    { key: 'goods', cn: "Good's coverage", num: true, w: 108, dec: 4 },
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }

  /* ---------------- 单样本指数 ---------------- */
  function indices(counts, base) {
    const N = counts.reduce((a, b) => a + b, 0);
    const pos = counts.filter((v) => v > 0);
    const S = pos.length;
    if (!N || !S) {
      return { depth: N, obs: S, chao1: 0, seChao1: 0, ace: 0, seAce: 0,
        shannon: 0, simpson: 0, pielou: 0, goods: 0, f1: 0, f2: 0 };
    }
    const f1 = pos.filter((v) => v === 1).length;
    const f2 = pos.filter((v) => v === 2).length;

    let H = 0, D = 0;
    pos.forEach((c) => { const p = c / N; H -= p * Math.log(p); D += p * p; });
    const lnBase = Math.log(base || Math.E);
    const shannon = H / lnBase;
    /* Pielou = H / ln S；换底时分子分母同倍缩放，所以与底数无关 */
    const pielou = S > 1 ? H / Math.log(S) : 0;

    /* Chao1 */
    let chao1, seChao1;
    if (f2 > 0) {
      const a = f1 / f2;
      chao1 = S + (f1 * f1) / (2 * f2);
      seChao1 = Math.sqrt(f2 * (0.5 * a * a + a * a * a + 0.25 * a * a * a * a));
    } else {
      chao1 = S + (f1 * (f1 - 1)) / 2;
      /* f2=0 时经典方差式会退化，用 Chao(1984) 给 f2=0 情形的校正式 */
      const v = f1 > 0
        ? f1 * (f1 - 1) / 2 + f1 * Math.pow(2 * f1 - 1, 2) / 4 - Math.pow(f1, 4) / (4 * Math.max(1, chao1))
        : 0;
      seChao1 = Math.sqrt(Math.max(0, v));
    }

    /* ACE */
    const freq = new Array(K_RARE + 1).fill(0);
    let Srare = 0, Sabund = 0, Nrare = 0;
    pos.forEach((v) => {
      if (v <= K_RARE) { freq[v] += 1; Srare += 1; Nrare += v; }
      else Sabund += 1;
    });
    let sumIF = 0;
    for (let i = 2; i <= K_RARE; i++) sumIF += i * (i - 1) * freq[i];
    const C = Nrare > 0 ? 1 - freq[1] / Nrare : 0;
    let gamma = 0;
    if (C > 0 && Nrare > 1) {
      gamma = Math.max(0, (Srare * sumIF) / (C * Nrare * (Nrare - 1)) - 1);
    }
    let ace, seAce;
    if (Srare === 0 || C <= 0) {
      ace = Sabund + Srare;      // 全为常见种时退化成实测数
      seAce = 0;
    } else {
      ace = Sabund + Srare / C + (freq[1] * gamma) / C;
      seAce = Math.sqrt(Srare * (1 - C) / C + (freq[1] * gamma) / C);
    }

    return {
      depth: N, obs: S, chao1: chao1, seChao1: seChao1, ace: ace, seAce: seAce,
      shannon: shannon, simpson: 1 - D, pielou: pielou,
      goods: 1 - f1 / N, f1: f1, f2: f2,
    };
  }

  /* table: {otus, samples, mat}（来自 BT.parseAbundance） */
  function compute(table, base) {
    return table.samples.map((s, si) => {
      const counts = table.otus.map((__, fi) => table.mat[fi][si] || 0);
      const r = indices(counts, base);
      r.sample = s;
      return r;
    });
  }

  /* ---------------- 出图（矢量表） ---------------- */
  /* dec 可以由列自己覆盖：覆盖度贴近 1，两位小数看不出差别，固定 4 位 */
  function fmtVal(v, int, dec) {
    if (!isFinite(v)) return '—';
    if (int) return String(Math.round(v));
    if (v !== 0 && Math.abs(v) < Math.pow(10, -dec)) return v.toExponential(1);
    return v.toFixed(dec);
  }

  function fig(rows, st) {
    st = Object.assign({ width: 760, height: 620, font: 'Arial', size: 11, dec: 2, title: '', baseLabel: 'e' }, st || {});
    const F = fam(st.font);
    const pad = 14;
    const rowH = Math.max(16, Math.round(st.size * 1.85));
    const headH = Math.round(st.size * 2.2);
    const cols = COLS.map((c) => {
      const wid = Math.max(c.w * (st.size / 11), textW(c.cn, st.size) + 16);
      return Object.assign({}, c, { w: Math.round(wid) });
    });
    /* 数值列宽按最长内容再校一次，避免 1234.56 被压出格 */
    cols.forEach((c) => {
      if (!c.num) return;
      let m = textW(c.cn, st.size);
      rows.forEach((r) => {
        m = Math.max(m, textW(fmtVal(r[c.key], c.int, c.dec || st.dec), st.size));
      });
      c.w = Math.max(c.w, Math.round(m + 16));
    });
    const W = Math.max(st.width, pad * 2 + cols.reduce((a, c) => a + c.w, 0));
    const H = Math.max(st.height, pad * 2 + headH + rows.length * rowH + (st.title ? 30 : 0));
    const top = pad + (st.title ? 30 : 0);
    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(F) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';
    if (st.title) {
      s += '<text x="' + (W / 2) + '" y="' + (pad + st.size + 6) + '" font-size="' + (st.size + 4)
        + '" font-weight="600" fill="#1c2230" text-anchor="middle" font-family="' + esc(F) + '">'
        + esc(st.title) + '</text>';
    }

    /* 表头 */
    let x = pad;
    s += '<rect x="' + pad + '" y="' + top + '" width="' + (W - pad * 2) + '" height="' + headH
      + '" fill="#eef2f8"></rect>';
    cols.forEach((c) => {
      s += '<text x="' + (c.num ? x + c.w - 8 : x + 8) + '" y="' + (top + headH / 2 + st.size * 0.36)
        + '" font-size="' + st.size + '" font-weight="600" fill="#26303f"'
        + (c.num ? ' text-anchor="end"' : '') + '>' + esc(c.cn) + '</text>';
      x += c.w;
    });

    /* 数据行 */
    rows.forEach((r, i) => {
      const y = top + headH + i * rowH;
      if (i % 2 === 1) {
        s += '<rect x="' + pad + '" y="' + y + '" width="' + (W - pad * 2) + '" height="' + rowH
          + '" fill="#fafbfe"></rect>';
      }
      let cx = pad;
      cols.forEach((c) => {
        const v = c.key === 'sample' ? r.sample : fmtVal(r[c.key], c.int, c.dec || st.dec);
        s += '<text x="' + (c.num ? cx + c.w - 8 : cx + 8) + '" y="' + (y + rowH / 2 + st.size * 0.36)
          + '" font-size="' + st.size + '" fill="' + (c.num ? '#3a4252' : '#1c2230') + '"'
          + (c.num ? ' text-anchor="end"' : '') + '>' + esc(v) + '</text>';
        cx += c.w;
      });
      s += '<line x1="' + pad + '" y1="' + (y + rowH) + '" x2="' + (W - pad) + '" y2="' + (y + rowH)
        + '" stroke="#eef1f7"></line>';
    });

    /* 分组竖线：样本 | 丰富度估计 | 其他 */
    const sepAt = [1, 6];
    let acc = pad;
    cols.forEach((c, i) => {
      acc += c.w;
      if (sepAt.indexOf(i) >= 0) {
        s += '<line x1="' + acc + '" y1="' + top + '" x2="' + acc + '" y2="'
          + (top + headH + rows.length * rowH) + '" stroke="#dde3ee"></line>';
      }
    });
    return s + '</svg>';
  }

  function tableCsv(rows, dec) {
    const head = COLS.map((c) => c.cn);
    const body = rows.map((r) => COLS.map((c) => {
      if (c.key === 'sample') return '"' + String(r.sample).replace(/"/g, '""') + '"';
      return fmtVal(r[c.key], c.int, c.dec || dec);
    }).join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* 汇总一行文字，给状态栏用 */
  function summary(rows, dec) {
    const n = rows.length;
    if (!n) return null;
    const mean = (k) => rows.reduce((a, r) => a + r[k], 0) / n;
    const lowCov = rows.filter((r) => r.goods < 0.95);
    const worst = rows.slice().sort((a, b) => a.goods - b.goods)[0];
    return {
      n: n, meanDepth: mean('depth'), meanObs: mean('obs'), meanShannon: mean('shannon'),
      meanChao1: mean('chao1'), lowCov: lowCov.length, worst: worst,
    };
  }

  root.AD = {
    BASES: BASES, COLS: COLS, indices: indices, compute: compute,
    fig: fig, tableCsv: tableCsv, summary: summary, fmtVal: fmtVal,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
