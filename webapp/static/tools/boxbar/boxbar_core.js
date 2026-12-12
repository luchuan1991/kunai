/* 柱状箱线图内核（bar + boxplot，横向）
 *
 * 结构
 * ----
 * 两张表：表一是数据（一列一组），表二是映射（列名 → 分组）。
 * 每组画一根横向柱，柱长 = **均值**；柱身上叠一个横置箱线图
 * （箱 = Q1–Q3、中线 = 中位数、须 = 1.5×IQR 或极值）。
 *
 * 口径
 * ----
 * 1. 柱长是均值、不是中位数：数据偏态时均值会被尾部拉走，箱体（Q1–Q3）
 *    可能落在柱子中段偏左或偏右 —— 这不是画错，正是"均值 vs 分布"的差别。
 * 2. 须线默认 1.5×IQR，超出的点画成圆点；切换成"极值"时须线直接到 min/max，
 *    此时不会有离群点。
 * 3. 每列的有效样本量写进 tooltip，n < 5 的箱线图没有意义，状态栏会点出来。
 * 4. 颜色只区分分组，不编码数值。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（青 / 砖红 / 黄）',
      colors: ['#299D8F', '#D87659', '#E9C46A', '#6A4C93', '#3D7EA6', '#8AC926'] },
    soft: { name: '柔和',
      colors: ['#7FB8AE', '#E3A08A', '#EFD79A', '#9F8FC4', '#8FB3CF', '#BCD39A'] },
    nature: { name: '自然',
      colors: ['#2A9D8F', '#E76F51', '#E9C46A', '#264653', '#457B9D', '#A8DADC'] },
    gray: { name: '灰阶', colors: ['#4D4D4D', '#737373', '#999999', '#B3B3B3', '#CCCCCC'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 940, height: 520,
    scheme: 'platform', groupColors: {},
    boxColor: '#371EA3', boxOpacity: 1,
    barRatio: 0.66, boxRatio: 0.26, whisker: 'iqr',      /* iqr 1.5×IQR | minmax 极值 */
    order: 'mean',                                       /* mean | median | data */
    showMean: false, meanSize: 8, meanDigits: 2,
    grid: true, gridColor: '#eceff4',
    tickCount: 5, tickSize: 9.5, tickColor: '#3a4252',
    labelSize: 9.5, labelColor: '#2f3542',
    xlab: 'Value', ylab: '', axisTitleSize: 10,
    legend: true, legendPlace: 'inside', legendSize: 9,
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
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function fmtVal(v, d) {
    if (!isFinite(v)) return '';
    const n = Math.max(0, Math.min(4, d == null ? 2 : +d));
    const s = Math.abs(v).toFixed(n);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return (v < 0 ? '-' : '') + p.join('.');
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
  /* 分位数：线性插值（与 numpy 默认 linear 一致） */
  function quantile(sorted, p) {
    const n = sorted.length;
    if (!n) return NaN;
    if (n === 1) return sorted[0];
    const pos = (n - 1) * p;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* ---------------- 解析 ---------------- */
  function parseData(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('数据表至少要有表头 + 1 行');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const names = [];
    head.forEach((h, i) => { if (h) names.push({ name: h, col: i }); });
    if (!names.length) throw new Error('表头没有列名');
    const cols = {};
    names.forEach((n) => { cols[n.name] = []; });
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      names.forEach((n) => {
        const raw = r[n.col];
        if (raw == null || String(raw).trim() === '') return;
        if (!isNum(raw)) { skipped++; return; }
        cols[n.name].push(parseFloat(raw));
      });
    }
    names.forEach((n) => {
      if (!cols[n.name].length) throw new Error('列「' + n.name + '」没有可用的数值');
    });
    return { names: names.map((n) => n.name), cols: cols, skipped: skipped };
  }

  function parseMap(rows, names) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) throw new Error('分组表是空的');
    /* 第一行若是表头（既不是数据列名、也不是分组值）就跳过 */
    let start = 0;
    const first = t[0].map((c) => String(c == null ? '' : c).trim());
    if (!names || names.indexOf(first[0]) < 0) start = 1;
    const map = {};
    const groups = [];
    let missing = 0;
    for (let i = start; i < t.length; i++) {
      const k = String(t[i][0] == null ? '' : t[i][0]).trim();
      const g = String(t[i][1] == null ? '' : t[i][1]).trim();
      if (!k) continue;
      map[k] = g || '未分组';
      if (groups.indexOf(map[k]) < 0) groups.push(map[k]);
    }
    if (!Object.keys(map).length) throw new Error('分组表里没有「列名 → 分组」的对应行');
    names.forEach((n) => { if (!map[n]) { map[n] = '未分组'; missing++; if (groups.indexOf('未分组') < 0) groups.push('未分组'); } });
    /* 图例与配色按分组名排序：A / B / C 与示例图一致，也与"顺序由数据决定"脱钩 */
    groups.sort((a, b) => String(a).localeCompare(String(b), undefined, { numeric: true }));
    return { map: map, groups: groups, missing: missing };
  }

  /* ---------------- 统计 ---------------- */
  function statsOf(vals, whisker) {
    const v = vals.slice().sort((a, b) => a - b);
    const n = v.length;
    const mean = v.reduce((s, x) => s + x, 0) / n;
    const q1 = quantile(v, 0.25), q3 = quantile(v, 0.75), med = quantile(v, 0.5);
    const iqr = q3 - q1;
    let lo, hi, out = [];
    if (whisker === 'minmax') {
      lo = v[0]; hi = v[n - 1];
    } else {
      const fLo = q1 - 1.5 * iqr, fHi = q3 + 1.5 * iqr;
      lo = v[0]; hi = v[n - 1];
      for (let i = 0; i < n; i++) {
        if (v[i] >= fLo) { lo = v[i]; break; }
      }
      for (let i = n - 1; i >= 0; i--) {
        if (v[i] <= fHi) { hi = v[i]; break; }
      }
      out = v.filter((x) => x < fLo || x > fHi);
    }
    return { mean: mean, q1: q1, med: med, q3: q3, lo: lo, hi: hi, outliers: out, n: n, min: v[0], max: v[n - 1] };
  }

  function analyze(data, mapping, whisker) {
    const items = data.names.map((name) => {
      const st = statsOf(data.cols[name], whisker);
      return { name: name, group: mapping.map[name] || '未分组', st: st };
    });
    let hi = 0;
    items.forEach((it) => {
      const top = Math.max(it.st.mean, it.st.hi, it.st.max, it.st.q3);
      if (top > hi) hi = top;
    });
    return { items: items, groups: mapping.groups, max: hi, names: data.names.length };
  }

  function colorOf(st, group, idx) {
    if (st.groupColors && st.groupColors[group]) return st.groupColors[group];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(model, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(520, +st.width || 940);
    const H = Math.max(300, +st.height || 520);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9.5;
    const ls = +st.labelSize || 9.5;

    const items = model.items.slice();
    if (st.order === 'mean') items.sort((a, b) => b.st.mean - a.st.mean);
    else if (st.order === 'median') items.sort((a, b) => b.st.med - a.st.med);

    const legendBottom = st.legend !== false && st.legendPlace === 'bottom';
    const mb = ts * 2.1 + (st.xlab ? 18 : 0) + (legendBottom ? 22 : 0) + 8;
    const ml = 56, mr = st.legend !== false && st.legendPlace === 'inside' ? 74 : 26;
    const mt = (st.title ? 44 : 16) + 6;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    const amax = Math.max(1, model.max);
    const step = niceStep(amax, Math.max(2, +st.tickCount || 5));
    const top = Math.ceil(amax / step) * step;
    const gutter = 10;   /* 须线到轴上限时不贴住画布边 */
    const X = (v) => L + (Math.max(0, Math.min(top, v)) / top) * (R - L - gutter);

    const n = Math.max(1, items.length);
    const slot = (Bt - Tp) / n;
    const barH = Math.max(4, slot * Math.max(0.15, Math.min(0.9, +st.barRatio || 0.62)));
    const boxH = Math.max(6, slot * Math.max(0.12, Math.min(0.7, +st.boxRatio || 0.32)));

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 竖向网格 + x 刻度 */
    for (let v = 0; v <= top + 1e-9; v += step) {
      const x = X(v);
      if (st.grid !== false && v > 0) {
        out.push('<line x1="' + r2(x) + '" y1="' + r2(Tp) + '" x2="' + r2(x) + '" y2="' + r2(Bt)
          + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
      }
      out.push(T(x, Bt + ts * 1.8, fmtVal(v, 0), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'middle',
      }));
    }

    const side = [];
    items.forEach((it, i) => {
      const cy = Tp + slot * (i + 0.5);
      const gi = Math.max(0, model.groups.indexOf(it.group));
      const col = colorOf(st, it.group, gi);
      const s = it.st;

      /* 柱：长 = 均值 */
      out.push('<rect x="' + r2(X(0)) + '" y="' + r2(cy - barH / 2) + '" width="' + r2(Math.max(0.6, X(s.mean) - X(0)))
        + '" height="' + r2(barH) + '" fill="' + esc(col) + '"><title>'
        + esc(it.name + ' · ' + it.group + ' · 均值 ' + fmtVal(s.mean, 2) + ' · n=' + s.n) + '</title></rect>');

      /* 须线：细线 + 两端小横杠 */
      out.push('<line x1="' + r2(X(s.lo)) + '" y1="' + r2(cy) + '" x2="' + r2(X(s.hi)) + '" y2="' + r2(cy)
        + '" stroke="' + esc(st.boxColor || '#371EA3') + '" stroke-width="1.2"/>');
      out.push('<line x1="' + r2(X(s.lo)) + '" y1="' + r2(cy - boxH * 0.42) + '" x2="' + r2(X(s.lo))
        + '" y2="' + r2(cy + boxH * 0.42) + '" stroke="' + esc(st.boxColor || '#371EA3') + '" stroke-width="1.2"/>');
      out.push('<line x1="' + r2(X(s.hi)) + '" y1="' + r2(cy - boxH * 0.42) + '" x2="' + r2(X(s.hi))
        + '" y2="' + r2(cy + boxH * 0.42) + '" stroke="' + esc(st.boxColor || '#371EA3') + '" stroke-width="1.2"/>');

      /* 箱体 Q1–Q3 + 中位线 */
      out.push('<rect x="' + r2(X(s.q1)) + '" y="' + r2(cy - boxH / 2) + '" width="' + r2(Math.max(0.6, X(s.q3) - X(s.q1)))
        + '" height="' + r2(boxH) + '" fill="' + esc(st.boxColor || '#371EA3') + '" fill-opacity="' + (+st.boxOpacity || 1)
        + '"><title>' + esc(it.name + ' · Q1 ' + fmtVal(s.q1, 2) + ' / 中位 ' + fmtVal(s.med, 2)
        + ' / Q3 ' + fmtVal(s.q3, 2) + ' · 须 ' + fmtVal(s.lo, 2) + '–' + fmtVal(s.hi, 2)) + '</title></rect>');
      out.push('<line x1="' + r2(X(s.med)) + '" y1="' + r2(cy - boxH / 2) + '" x2="' + r2(X(s.med))
        + '" y2="' + r2(cy + boxH / 2) + '" stroke="#ffffff" stroke-width="2"/>');

      /* 离群点 */
      s.outliers.forEach((v) => {
        out.push('<circle cx="' + r2(X(v)) + '" cy="' + r2(cy) + '" r="2.6" fill="' + esc(st.boxColor || '#371EA3')
          + '"><title>' + esc(it.name + ' · 离群 ' + fmtVal(v, 2)) + '</title></circle>');
      });

      /* 均值数值 */
      if (st.showMean) {
        out.push(T(X(s.mean) + 4, cy + (+st.meanSize || 8) * 0.34, fmtVal(s.mean, st.meanDigits), {
          size: +st.meanSize || 8, font: font, fill: '#3a4252', anchor: 'start',
        }));
      }

      /* 组名（左侧） */
      out.push(T(L - 9, cy + ls * 0.34, it.name, {
        size: ls, font: font, fill: st.labelColor || '#2f3542', anchor: 'end',
      }));
      side.push({ cy: cy });
    });

    /* 轴线 */
    out.push('<line x1="' + r2(L) + '" y1="' + r2(Tp) + '" x2="' + r2(L) + '" y2="' + r2(Bt)
      + '" stroke="#c9ced8" stroke-width="1"/>');

    if (st.xlab) out.push(T((L + R) / 2, Bt + ts * 1.8 + (+st.axisTitleSize || 10) + 8, st.xlab, {
      size: +st.axisTitleSize || 10, font: font, fill: '#4a5262', anchor: 'middle',
    }));

    /* 图例：分组圆点 */
    if (st.legend !== false) {
      const gs = +st.legendSize || 9;
      if (st.legendPlace === 'inside') {
        /* 靠右外侧、垂直居中：柱长很少能占到最右端，压不到东西 */
        const lx = R + 14;
        const ly0 = (Tp + Bt) / 2 - (model.groups.length * gs * 1.75) / 2;
        model.groups.forEach((g, k) => {
          const y = ly0 + k * gs * 1.75 + gs;
          out.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(y - gs * 0.32) + '" r="3.6" fill="'
            + esc(colorOf(st, g, k)) + '"/>');
          out.push(T(lx + 12, y, g, { size: gs, font: font, fill: '#3a4252', anchor: 'start' }));
        });
      } else {
        let lx = L;
        const y = H - 10;
        model.groups.forEach((g, k) => {
          const w = String(g).length * gs * 0.62 + 20;
          out.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(y - gs * 0.32) + '" r="3.6" fill="'
            + esc(colorOf(st, g, k)) + '"/>');
          out.push(T(lx + 12, y, g, { size: gs, font: font, fill: '#3a4252', anchor: 'start' }));
          lx += w;
        });
      }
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
    const rows = [['name', 'group', 'n', 'mean', 'median', 'q1', 'q3', 'whisker_lo', 'whisker_hi']];
    model.items.forEach((it) => {
      rows.push([it.name, it.group, it.st.n, it.st.mean.toFixed(4), it.st.med.toFixed(4),
        it.st.q1.toFixed(4), it.st.q3.toFixed(4), it.st.lo.toFixed(4), it.st.hi.toFixed(4)]);
    });
    return rows.map((r) => r.join(',')).join('\n');
  }

  root.BBX = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseData: parseData, parseMap: parseMap, statsOf: statsOf, analyze: analyze,
    render: render, toCsv: toCsv, colorOf: colorOf, fmtVal: fmtVal,
  };
})(typeof window !== 'undefined' ? window : global);
