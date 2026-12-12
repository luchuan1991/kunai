/* 簇状柱形图内核（clustered / nested columns）
 *
 * 结构
 * ----
 * 三列：子柱 ID / 母柱 ID / 数值。横轴是母类，每个母类先画一根宽而浅的
 * 灰柱（高度 = 该母类下所有子柱之和），再在它前面并排画几根细彩柱（子柱）。
 *
 * 口径
 * ----
 * 1. 母柱高度是**子柱求和**，不是原始表里某一行的值；表里没有"合计"行也照样能画。
 * 2. 子柱与母柱共用同一把 y 轴，母柱顶端一定不低于最高的子柱 —— 一旦出现
 *    母柱比子柱矮，说明该母类下有子柱被漏掉或被重复计数，先查数据。
 * 3. 同一个（母, 子）出现多行按**求和**合并，状态栏会报合并了几对。
 * 4. 颜色只区分身份：子柱一色一类、母柱统一灰，不编码数值。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（紫 / 蓝 / 粉 / 青）',
      colors: ['#9E2CB1', '#7982D8', '#F1CACF', '#91BCB6', '#C9A227', '#6FA8DC', '#D98B5F'] },
    muted: { name: '柔和',
      colors: ['#9B6FB0', '#8E9BD6', '#EFC9CE', '#93BDB7', '#C9AE6B', '#8FB6D9', '#D3A08A'] },
    vivid: { name: '浓烈',
      colors: ['#7B1FA2', '#3949AB', '#EC7A8A', '#26A69A', '#F9A825', '#1E88E5', '#EF6C00'] },
    gray: { name: '灰阶（母柱彩色）',
      colors: ['#4A4A4A', '#6E6E6E', '#8F8F8F', '#B0B0B0', '#C9C9C9'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 980, height: 560,
    scheme: 'platform', childColors: {},
    motherColor: '#B4B4B4', motherOpacity: 1,
    motherRatio: 0.88,          /* 母柱宽占槽位比例 */
    childSpan: 0.94,            /* 子柱总宽占母柱宽比例 */
    showMother: true,
    showTotal: true, totalSize: 8.5, totalColor: '#3a4252', valDigits: 4,
    showChildVal: false, childValSize: 7.5, childValColor: '#3a4252',
    grid: true, gridColor: '#eceff4',
    tickCount: 6, tickSize: 9, tickColor: '#3a4252',
    labelSize: 9.5, labelColor: '#2f3542',
    xlab: '', ylab: '', axisTitleSize: 10,
    legend: true, legendSize: 9,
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
  function textW(txt, fs) {
    let w = 0;
    String(txt).split('').forEach((ch) => {
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += 1.0;
      else if (ch === ' ') w += 0.3;
      else if (/[A-Z0-9]/.test(ch)) w += 0.62;
      else w += 0.52;
    });
    return w * fs;
  }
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
  /* 轴：先按刻度数定步长，再把上限抬到整步长；柱子贴顶时再抬一格，
     于是"最高柱不顶格、刻度是整步长"两件事同时成立 */
  function axisOf(max, intervals) {
    const m = Math.max(1e-9, max);
    const step = niceStep(m, Math.max(2, +intervals || 6));
    let top = Math.ceil(m / step) * step;
    while (top - m < top * 0.06) top += step;
    return { step: step, max: +(top.toFixed(10)) };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim().toLowerCase());
    let iC = 0, iM = 1, iV = 2;
    const has = (re) => head.findIndex((h) => re.test(h));
    const v = has(/^(value|数值|值|count)$/);
    if (v >= 0) iV = v;
    /* 表头写了 mother / parent 的那列才是母类，否则按题面"子 / 母 / 值"固定顺序 */
    const m = has(/^(mother|parent|母|母柱|group2)$/);
    if (m >= 0) { iM = m; iC = m === 0 ? 1 : 0; }
    if (iV === iM) iV = [0, 1, 2].filter((k) => k !== iC && k !== iM)[0];

    const mothers = [], children = [], order = {};
    const cell = {};
    let merged = 0, skipped = 0, nonPositive = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const c = String(r[iC] == null ? '' : r[iC]).trim();
      const mo = String(r[iM] == null ? '' : r[iM]).trim();
      if (!c || !mo) { skipped++; continue; }
      if (!isNum(r[iV])) { skipped++; continue; }
      const val = parseFloat(r[iV]);
      if (!isFinite(val)) { skipped++; continue; }
      if (val <= 0) nonPositive++;
      if (!cell[mo]) { cell[mo] = {}; mothers.push(mo); }
      if (children.indexOf(c) < 0) { children.push(c); order[c] = children.length; }
      if (cell[mo][c] != null) merged++;
      cell[mo][c] = (cell[mo][c] || 0) + val;
    }
    if (!mothers.length) throw new Error('没有可用的行：检查前两列是否填了子柱 / 母柱名');
    if (!children.length) throw new Error('没有可用的子柱');

    const total = {};
    let vmax = 0;
    mothers.forEach((mo) => {
      let s = 0;
      Object.keys(cell[mo]).forEach((c) => { s += cell[mo][c]; });
      total[mo] = s;
      if (s > vmax) vmax = s;
    });
    return {
      mothers: mothers, children: children, cell: cell, total: total,
      nM: mothers.length, nC: children.length, vmax: vmax,
      merged: merged, skipped: skipped, nonPositive: nonPositive,
    };
  }

  function colorOf(st, name, idx) {
    if (st.childColors && st.childColors[name]) return st.childColors[name];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(520, +st.width || 980);
    const H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9;
    const ls = +st.labelSize || 9.5;

    const ax = axisOf(data.vmax, +st.tickCount || 6);
    const mb = ls * 1.9 + (st.xlab ? 20 : 0) + 18;
    const ml = 56, mr = 24;
    const mt = (st.title ? 44 : 18) + (st.legend !== false ? 22 : 0) + 8;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const slot = (R - L) / Math.max(1, data.nM);
    const Y = (v) => Bt - (v / ax.max) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 横向网格 + y 刻度 */
    for (let v = 0; v <= ax.max + 1e-9; v += ax.step) {
      const y = Y(v);
      if (st.grid !== false && v > 0) {
        out.push('<line x1="' + r2(L) + '" y1="' + r2(y) + '" x2="' + r2(R) + '" y2="' + r2(y)
          + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
      }
      out.push(T(L - 9, y + ts * 0.33, fmtVal(v, 0), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
      }));
    }

    /* 基线 */
    out.push('<line x1="' + r2(L) + '" y1="' + r2(Bt) + '" x2="' + r2(R) + '" y2="' + r2(Bt)
      + '" stroke="#c9ced8" stroke-width="1"/>');

    const mw = slot * Math.max(0.2, Math.min(1, +st.motherRatio || 0.88));
    const childTotalW = mw * Math.max(0.3, Math.min(1, +st.childSpan || 0.94));
    const cw = childTotalW / Math.max(1, data.nC);

    data.mothers.forEach((mo, i) => {
      const cx = L + slot * i + slot / 2;
      const bx = cx - mw / 2;
      const children = data.children.filter((c) => data.cell[mo][c] != null);

      /* 母柱：子柱合计 */
      if (st.showMother !== false) {
        const yt = Y(data.total[mo]);
        out.push('<rect x="' + r2(bx) + '" y="' + r2(yt) + '" width="' + r2(mw)
          + '" height="' + r2(Bt - yt) + '" fill="' + esc(st.motherColor || '#B4B4B4')
          + '" fill-opacity="' + (+st.motherOpacity || 1) + '"><title>'
          + esc(mo + ' · 合计 ' + fmtVal(data.total[mo], st.valDigits) + '（' + children.length + ' 项）')
          + '</title></rect>');
        if (st.showTotal !== false) {
          out.push(T(cx, yt - 5, fmtVal(data.total[mo], st.valDigits), {
            size: +st.totalSize || 8.5, font: font, fill: st.totalColor || '#3a4252', anchor: 'middle',
          }));
        }
      }

      /* 子柱：并排贴在母柱中央 */
      const startX = cx - childTotalW / 2;
      children.forEach((c) => {
        const k = data.children.indexOf(c);
        const v = data.cell[mo][c];
        const yt = Y(v);
        const x = startX + cw * k;
        out.push('<rect x="' + r2(x) + '" y="' + r2(yt) + '" width="' + r2(Math.max(0.6, cw - 0.6))
          + '" height="' + r2(Bt - yt) + '" fill="' + esc(colorOf(st, c, k)) + '"><title>'
          + esc(mo + ' · ' + c + ' = ' + fmtVal(v, st.valDigits)) + '</title></rect>');
        if (st.showChildVal) {
          out.push(T(x + cw / 2, yt - 4, fmtVal(v, st.valDigits), {
            size: +st.childValSize || 7.5, font: font, fill: st.childValColor || '#3a4252', anchor: 'middle',
          }));
        }
      });

      /* 母类名 */
      out.push(T(cx, Bt + ls * 1.75, mo, {
        size: ls, font: font, fill: st.labelColor || '#2f3542', anchor: 'middle',
      }));
    });

    if (st.xlab) out.push(T((L + R) / 2, Bt + ls * 1.75 + 16, st.xlab, {
      size: +st.axisTitleSize || 10, font: font, fill: '#4a5262', anchor: 'middle',
    }));
    if (st.ylab) {
      out.push('<text x="14" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (+st.axisTitleSize || 10) + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 14 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 图例：顶部居中，子柱 + 合计 */
    if (st.legend !== false) {
      const gs = +st.legendSize || 9;
      const items = data.children.map((c, k) => ({
        label: c, color: colorOf(st, c, k), w: textW(c, gs),
      }));
      if (st.showMother !== false) {
        items.push({ label: 'Total value', color: st.motherColor || '#B4B4B4', w: textW('Total value', gs) });
      }
      const sw = 10, gap = 8, step = sw + 5 + gap;
      const totalW = items.reduce((s, it) => s + step + it.w, 0) - gap;
      let lx = Math.max(L, (L + R) / 2 - totalW / 2);
      const ly = (st.title ? 44 : 18) + 4;
      items.forEach((it) => {
        out.push('<rect x="' + r2(lx) + '" y="' + r2(ly - 9) + '" width="' + sw + '" height="' + sw
          + '" fill="' + esc(it.color) + '"/>');
        out.push(T(lx + sw + 5, ly, it.label, { size: gs, font: font, fill: '#4a5262', anchor: 'start' }));
        lx += step + it.w;
      });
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

  function toCsv(data) {
    const rows = [['child', 'mother', 'value']];
    data.mothers.forEach((mo) => {
      data.children.forEach((c) => {
        if (data.cell[mo][c] != null) rows.push([c, mo, data.cell[mo][c]]);
      });
    });
    return rows.map((r) => r.join(',')).join('\n');
  }

  root.CBR = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, colorOf: colorOf,
    fmtVal: fmtVal, axisOf: axisOf,
  };
})(typeof window !== 'undefined' ? window : global);
