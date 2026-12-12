/* 效应值森林图内核
 *
 * 输入是一张两列的长表：组别 + 数值（每行一个观测）。
 * 第一组默认作对照，其余各组分别与对照比，按所选方法算效应量与 95% 置信区间。
 *
 * 这里只做解析、统计与几何刻度，不画图：
 *   - 解析两列长表（自动跳过表头、空行、非数值行）；
 *   - 按组聚合 n / 均值 / 标准差；
 *   - 五种效应量：MD、SMD(Hedges g)、ln(ROM)、SMDH、SMD1；
 *   - 正态近似的 95% CI 与双侧 z 检验 P 值；
 *   - x 轴 nice 刻度（1-2-2.5-5 档）。
 */
(function (root) {
  'use strict';

  /* 五种效应量的说明、轴标题、小数位 */
  const METHODS = {
    MD: {
      name: '原始均值差（MD）', xlab: '均值差（MD）', dec: 2,
      desc: '同一量纲的连续变量直接相减，单位与原始数据一致，最易解释。',
    },
    SMD: {
      name: '标准化均值差（SMD）', xlab: '标准化均值差（Hedges g）', dec: 3,
      desc: '用合并标准差标准化并做小样本校正，量纲不同或标准差差异大时用。',
    },
    ROM: {
      name: '均值比（ROM）', xlab: 'ln(均值比)', dec: 3,
      desc: '以均值比值衡量相对变化，图上取自然对数，0 表示两组均值相等。',
    },
    SMDH: {
      name: '异方差标准化均值差（SMDH）', xlab: '异方差标准化均值差（SMDH）', dec: 3,
      desc: '不假设方差齐，分母取两组标准差平方均值再开方，适合方差不齐。',
    },
    SMD1: {
      name: '基于对照组标准差的标准化均值差（SMD1）', xlab: '标准化均值差（SMD1）', dec: 3,
      desc: '只用对照组标准差标准化，适合对照组方差稳定、作为参照基准的情形。',
    },
  };

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    /* 清洗后必须还剩数字：中文表头会被洗成空串，Number('') === 0 会凭空多出一组 */
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  function zOf(conf) {
    if (conf === 0.9) return 1.6448536269514722;
    if (conf === 0.99) return 2.5758293035489004;
    return 1.959963984540054;
  }

  /* 标准正态 CDF（Abramowitz-Stegun 7.1.26，误差 < 1e-7） */
  function normCdf(x) {
    const t = 1 / (1 + 0.2316419 * Math.abs(x));
    const d = 0.3989422804014327 * Math.exp(-x * x / 2);
    const p = d * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937
      + t * (-1.821255978 + t * 1.330274429))));
    return x > 0 ? 1 - p : p;
  }

  /* ============================ 解析 ============================ */
  /* aoa 是二维数组（含表头）；返回 [{name, value}] */
  function parseRows(aoa) {
    if (!aoa || !aoa.length) throw new Error('没有内容');
    const rows = [];
    const skipped = [];
    aoa.forEach((r, i) => {
      if (!r) return;
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) return;
      const val = toNum(r[1]);
      if (!isFinite(val)) { if (i > 0) skipped.push(i + 1); return; }
      rows.push({ name: name, value: val });
    });
    if (!rows.length) {
      throw new Error('没读到数值：第一列放组名，第二列放数值');
    }
    return rows;
  }

  /* ============================ 分组 ============================ */
  function group(rows) {
    const map = new Map();
    rows.forEach((r) => {
      if (!map.has(r.name)) map.set(r.name, []);
      map.get(r.name).push(r.value);
    });
    const out = [];
    map.forEach((vals, name) => {
      const n = vals.length;
      const mean = vals.reduce((a, b) => a + b, 0) / n;
      const sd = n > 1
        ? Math.sqrt(vals.reduce((a, b) => a + (b - mean) * (b - mean), 0) / (n - 1))
        : NaN;
      out.push({
        name: name, values: vals, n: n, mean: mean, sd: sd,
        se: n > 1 ? sd / Math.sqrt(n) : NaN,
      });
    });
    return out;
  }

  /* ============================ 效应量 ============================ */
  /* t 处理组，c 对照组 */
  function calc(t, c, method, conf) {
    const nt = t.n, mt = t.mean, st = t.sd;
    const nc = c.n, mc = c.mean, sc = c.sd;
    let d = NaN, se = NaN, ratio = null;

    if (!(nt > 1) || !(nc > 1)) {
      return { d: NaN, se: NaN, lo: NaN, hi: NaN, p: NaN, ratio: null };
    }

    if (method === 'MD') {
      d = mt - mc;
      se = Math.sqrt(st * st / nt + sc * sc / nc);
    } else if (method === 'SMD') {
      const sp = Math.sqrt(((nt - 1) * st * st + (nc - 1) * sc * sc) / (nt + nc - 2));
      const J = 1 - 3 / (4 * (nt + nc) - 9);
      d = (mt - mc) / sp * J;
      se = Math.sqrt((nt + nc) / (nt * nc) + d * d / (2 * (nt + nc)));
    } else if (method === 'ROM') {
      if (!(mc > 0) || !(mt > 0)) throw new Error('均值比要求各组均值都大于 0');
      ratio = mt / mc;
      d = Math.log(ratio);
      se = Math.sqrt(st * st / (nt * mt * mt) + sc * sc / (nc * mc * mc));
    } else if (method === 'SMDH') {
      const sh = Math.sqrt((st * st + sc * sc) / 2);
      d = (mt - mc) / sh;
      se = Math.sqrt(st * st / (nt * sh * sh) + sc * sc / (nc * sh * sh) + d * d / (2 * (nt + nc)));
    } else if (method === 'SMD1') {
      d = (mt - mc) / sc;
      se = Math.sqrt(st * st / (nt * sc * sc) + d * d / (2 * nc));
    }

    const z = zOf(conf);
    const lo = d - z * se;
    const hi = d + z * se;
    const zs = se > 0 ? d / se : 0;
    const p = 2 * (1 - normCdf(Math.abs(zs)));
    return { d: d, se: se, lo: lo, hi: hi, p: isFinite(p) ? p : NaN, ratio: ratio };
  }

  /* ============================ 主流程 ============================ */
  function compute(aoa, opt) {
    const o = opt || {};
    const method = METHODS[o.method] ? o.method : 'MD';
    const conf = o.conf === 0.9 || o.conf === 0.99 ? o.conf : 0.95;

    const rows = parseRows(aoa);
    const gs = group(rows);
    if (gs.length < 2) throw new Error('只有 1 个组别，至少要 2 组才能比较');

    const ctrlName = (o.ctrl && gs.some((g) => g.name === o.ctrl)) ? o.ctrl : gs[0].name;
    const ctrl = gs.find((g) => g.name === ctrlName);
    const treats = gs.filter((g) => g.name !== ctrlName);

    const warnings = [];
    gs.forEach((g) => {
      if (g.n < 2) warnings.push('组「' + g.name + '」只有 ' + g.n + ' 个观测，算不出标准差');
      else if (g.n < 3) warnings.push('组「' + g.name + '」n=' + g.n + '，估计不稳定');
    });
    if (method === 'ROM' && (!(ctrl.mean > 0) || treats.some((t) => !(t.mean > 0)))) {
      throw new Error('均值比（ROM）要求各组均值都大于 0，当前数据存在非正均值');
    }

    const items = treats.map((g) => {
      const e = calc(g, ctrl, method, conf);
      return {
        name: g.name, n: g.n, mean: g.mean, sd: g.sd,
        d: e.d, se: e.se, lo: e.lo, hi: e.hi, p: e.p, ratio: e.ratio,
      };
    });

    return {
      method: method, conf: conf, ctrl: ctrl, ctrlName: ctrlName,
      groups: gs, items: items, n: rows.length, nSkipped: 0, warnings: warnings,
    };
  }

  /* ============================ 刻度 ============================ */
  function niceScale(min, max, target) {
    const want = target || 6;
    if (!isFinite(min) || !isFinite(max)) { min = -1; max = 1; }
    if (min === max) { min -= 1; max += 1; }
    const raw = (max - min) / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    let step;
    if (norm <= 1) step = 1;
    else if (norm <= 2) step = 2;
    else if (norm <= 2.5) step = 2.5;
    else if (norm <= 5) step = 5;
    else step = 10;
    step *= mag;
    const lo = Math.floor(min / step) * step;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    const cnt = Math.round((hi - lo) / step);
    for (let i = 0; i <= cnt; i++) ticks.push(Math.round((lo + i * step) / step) * step);
    return { lo: lo, hi: hi, step: step, ticks: ticks };
  }

  function fmtTick(v, step) {
    const dec = step >= 1 ? 0 : Math.min(3, Math.ceil(-Math.log10(step) + 1e-9));
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  function fmt(v, dec) {
    if (!isFinite(v)) return '—';
    return v.toFixed(dec == null ? 2 : dec);
  }

  function fmtP(p) {
    if (!isFinite(p)) return '—';
    if (p < 0.001) return '<0.001';
    return p.toFixed(3);
  }

  /* 结果导出 CSV */
  function csvOf(res) {
    const M = METHODS[res.method];
    const head = ['组别', 'n', '均值', '标准差', '效应值', 'lower', 'upper', 'P', '是否显著'];
    const lines = [head.join(',')];
    const c = res.ctrl;
    lines.push([c.name + '(对照)', c.n, c.mean.toFixed(4), c.sd.toFixed(4), '', '', '', '', '参照'].join(','));
    res.items.forEach((it) => {
      const sig = (it.lo > 0 || it.hi < 0) ? 'Y' : 'N';
      lines.push([it.name, it.n, it.mean.toFixed(4), it.sd.toFixed(4),
        isFinite(it.d) ? it.d.toFixed(M.dec) : '',
        isFinite(it.lo) ? it.lo.toFixed(M.dec) : '',
        isFinite(it.hi) ? it.hi.toFixed(M.dec) : '',
        isFinite(it.p) ? (it.p < 0.001 ? '<0.001' : it.p.toFixed(4)) : '',
        sig].join(','));
    });
    return lines.join('\n');
  }

  root.ESIZE = {
    METHODS: METHODS,
    toNum: toNum,
    parseRows: parseRows,
    group: group,
    calc: calc,
    compute: compute,
    niceScale: niceScale,
    fmtTick: fmtTick,
    fmt: fmt,
    fmtP: fmtP,
    csvOf: csvOf,
    zOf: zOf,
  };
})(window);
