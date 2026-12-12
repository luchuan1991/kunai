/* 正负分面条形图内核（diverging bar chart）
 *
 * 结构
 * ----
 * 两列：name / value（带符号）。零线在中间，正值向右、负值向左，两组各自按
 * 绝对值排序；变量名右对齐贴在零线左侧（带白色底片，压在负值柱上仍可读）。
 *
 * 口径
 * ----
 * 1. 长度只从**零线**量起：柱长 = |value|，零线两侧共用同一把尺，因此
 *    "左边比右边长"是可比的，跨组比较不需要换尺。
 * 2. 排序是两组分别按 |value| 排，不混排 —— 正负是两个性质，混排会让读者
 *    以为 2.1 和 -2.8 是相邻量级。
 * 3. 变量名的白底片会盖住负值柱靠近零线的一小段；柱长本身没变，读数用
 *    悬停提示或「标数值」，不要拿被遮住的那几像素去估长度。
 * 4. 颜色只编码正负，不编码大小。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { pos: '#FF0080', neg: '#4000FF', name: '复刻原图（品红 / 蓝紫）' },
    redblue: { pos: '#E8332A', neg: '#2B62C4', name: '红 / 蓝（常规）' },
    orangeblue: { pos: '#E8833A', neg: '#3D7BBF', name: '橙 / 蓝' },
    tealpurple: { pos: '#1F9E8F', neg: '#7B4FBF', name: '青 / 紫' },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 980, height: 560,
    scheme: 'platform', posColor: null, negColor: null,
    order: 'absDesc',            /* absDesc | absAsc | valueDesc | data */
    posTop: true,                /* 正值组在上 */
    barRatio: 0.56,              /* 柱高占行高比例 */
    showVal: false, valSize: 8.5, valColor: '#3a4252', valDigits: 2,   /* 统一小数位，避免 5.1 与 4.36 混排 */
    showLabel: true, labelSize: 9, labelColor: '#1f2430', labelBold: false,
    labelPad: 5, labelBg: true,  /* 名字后面垫白底，压住柱身也读得清 */
    grid: true, gridColor: '#e9edf4', rowLine: true, rowLineColor: '#e7edf6',
    zeroColor: '#b9c0cc', axisColor: '#c9ced8',
    tickSize: 9.5, tickColor: '#3a4252', tickCount: 6,
    legend: true, legendSize: 9.5, legendCount: false,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    xlab: '', ylab: '', font: 'Arial',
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
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }

  /* 文字宽度估算：中文 1.0 字宽、大写/数字 0.62、小写 0.52、空格 0.3 */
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

  /* 固定小数位：图里所有数值同一精度，5.10 不会写成 5.1 */
  function fmtVal(v, d) {
    if (!isFinite(v)) return '';
    const n = Math.max(0, Math.min(4, d == null ? 2 : +d));
    const neg = v < 0 && Math.abs(v) >= Math.pow(10, -n) / 2;
    const s = Math.abs(v).toFixed(n);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return (neg ? '-' : '') + p.join('.');
  }

  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v * 100) / 100);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return p.join('.');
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

  /* 刻度：向外取整到 step 的倍数，再两边各留 0.35 step 的边距，
     刻度线因此落在画布内而不是贴边（与平台示例一致） */
  function axisOf(lo, hi, target) {
    if (hi < lo) { const t = lo; lo = hi; hi = t; }
    const step = niceStep(hi - lo, target || 7);
    const a = Math.floor(lo / step + 1e-9) * step;
    const b = Math.ceil(hi / step - 1e-9) * step;
    const pad = step * 0.35;
    return { step: step, min: a - pad, max: b + pad, tickLo: a, tickHi: b };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iN = find(/^(name|变量|名称|id|gene|item)$/i);
    let iV = find(/^(value|数值|值|log2fc|lfc|count|fc)$/i);
    if (iN < 0) iN = 0;
    if (iV < 0) iV = 1;

    const items = [];
    let skipped = 0, zeros = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      const v = parseFloat(r[iV]);
      if (!isFinite(v)) { skipped++; continue; }
      if (Math.abs(v) < 1e-12) { zeros++; continue; }
      items.push({ name: String(r[iN] == null ? '' : r[iN]).trim() || ('R' + i), v: v });
    }
    if (!items.length) throw new Error('没有可用的正负数值行');

    const pos = items.filter((o) => o.v > 0);
    const neg = items.filter((o) => o.v < 0);
    const vs = items.map((o) => o.v);
    const absMax = Math.max.apply(null, vs.map(Math.abs));
    const sumPos = pos.reduce((s, o) => s + o.v, 0);
    const sumNeg = neg.reduce((s, o) => s + o.v, 0);
    return {
      items: items, pos: pos, neg: neg, n: items.length, nPos: pos.length, nNeg: neg.length,
      skipped: skipped, zeros: zeros,
      vmin: Math.min.apply(null, vs), vmax: Math.max.apply(null, vs),
      absMax: absMax, posMax: pos.length ? Math.max.apply(null, pos.map((o) => o.v)) : 0,
      negMin: neg.length ? Math.min.apply(null, neg.map((o) => o.v)) : 0,
      sumPos: sumPos, sumNeg: sumNeg,
      nameHeader: head[iN] || 'name', valueHeader: head[iV] || 'value',
    };
  }

  /* ---------------- 排序 ----------------
   * 默认排成"蝴蝶形"：两组的绝对值都朝远离零线的方向增长，于是柱子从中间
   * 往外越来越长。这不是审美偏好 —— 混排或同向排会让读者把 2.1 和 -2.8 的
   * 长度差当成量级差，其实它们分属两个性质。
   */
  function sortGroups(data, st) {
    const key = (o) => Math.abs(o.v);
    const pos = data.pos.slice();
    const neg = data.neg.slice();
    const order = st.order || 'out';
    if (order === 'data') {
      /* 保持原表顺序，不动 */
    } else if (order === 'in') {
      /* 大值靠零线 */
      pos.sort((a, b) => key(a) - key(b));
      neg.sort((a, b) => key(b) - key(a));
    } else if (order === 'value') {
      /* 按带符号数值：正组从大到小、负组从小到大（负数绝对值降序） */
      pos.sort((a, b) => b.v - a.v);
      neg.sort((a, b) => b.v - a.v);
    } else {
      /* out：大值在外（默认） */
      pos.sort((a, b) => key(b) - key(a));
      neg.sort((a, b) => key(a) - key(b));
    }
    if (st.posTop === false) return neg.slice().reverse().concat(pos.slice().reverse());
    return pos.concat(neg);
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const sc = SCHEMES[st.scheme] || SCHEMES.platform;
    const posCol = st.posColor || sc.pos;
    const negCol = st.negColor || sc.neg;

    const items = sortGroups(data, st);
    const n = items.length;
    const W = Math.max(520, +st.width || 980);
    const H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9.5;

    const legendOn = st.legend !== false;
    const mb = ts * 2.1 + (st.xlab ? 20 : 0) + (legendOn ? 30 : 6) + 8;
    const ml = 26, mr = 22;
    const mt = (st.title ? 46 : 18) + 8;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    /* 单一符号的数据也要保住零线：否则 0 会落在画布外，柱子从边缘开始，长度就不可读了 */
    const ax = axisOf(Math.min(0, data.vmin), Math.max(0, data.vmax), +st.tickCount || 6);
    const span = ax.max - ax.min || 1;
    const X = (v) => L + ((v - ax.min) / span) * (R - L);
    const x0 = X(0);

    const rowH = (Bt - Tp) / Math.max(1, n);
    const barH = Math.max(3, rowH * Math.max(0.12, Math.min(0.95, +st.barRatio || 0.56)));
    const cyOf = (i) => Tp + rowH * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 竖向网格（每个刻度一条，0 那条交给零线） */
    if (st.grid !== false) {
      for (let v = ax.tickLo; v <= ax.tickHi + 1e-9; v += ax.step) {
        if (Math.abs(v) < 1e-9) continue;
        const x = X(v);
        out.push('<line x1="' + r2(x) + '" y1="' + r2(Tp) + '" x2="' + r2(x) + '" y2="' + r2(Bt)
          + '" stroke="' + esc(st.gridColor || '#e9edf4') + '" stroke-width="1"/>');
      }
    }

    /* 行分隔线 */
    if (st.rowLine !== false) {
      for (let i = 1; i < n; i++) {
        const y = Tp + rowH * i;
        out.push('<line x1="' + r2(L) + '" y1="' + r2(y) + '" x2="' + r2(R) + '" y2="' + r2(y)
          + '" stroke="' + esc(st.rowLineColor || '#eff3f8') + '" stroke-width="1"/>');
      }
    }

    /* 柱子：零线量起，正值向右、负值向左 */
    items.forEach((it, i) => {
      const cy = cyOf(i);
      const xv = X(it.v);
      const left = Math.min(x0, xv);
      const w = Math.abs(xv - x0);
      const col = it.v > 0 ? posCol : negCol;
      out.push('<rect x="' + r2(left) + '" y="' + r2(cy - barH / 2) + '" width="' + r2(Math.max(0.6, w))
        + '" height="' + r2(barH) + '" fill="' + esc(col) + '"><title>'
        + esc(it.name + ' = ' + fmtNum(it.v)) + '</title></rect>');
    });

    /* 零线与横轴 */
    out.push('<line x1="' + r2(x0) + '" y1="' + r2(Tp) + '" x2="' + r2(x0) + '" y2="' + r2(Bt)
      + '" stroke="' + esc(st.zeroColor || '#b9c0cc') + '" stroke-width="1"/>');
    out.push('<line x1="' + r2(L) + '" y1="' + r2(Bt) + '" x2="' + r2(R) + '" y2="' + r2(Bt)
      + '" stroke="' + esc(st.axisColor || '#c9ced8') + '" stroke-width="1"/>');

    /* 变量名：右对齐贴零线，垫白底 */
    if (st.showLabel !== false) {
      const fs = +st.labelSize || 9;
      const pad = +st.labelPad || 5;
      const weight = st.labelBold ? '600' : '';
      items.forEach((it, i) => {
        const cy = cyOf(i);
        const right = x0 - pad;
        const tw = textW(it.name, fs) * (st.labelBold ? 1.06 : 1);
        if (st.labelBg !== false) {
          out.push('<rect x="' + r2(right - tw - 3) + '" y="' + r2(cy - fs * 0.78)
            + '" width="' + r2(tw + 6) + '" height="' + r2(fs * 1.56) + '" fill="#ffffff" fill-opacity="0.96"/>');
        }
        out.push(T(right, cy + fs * 0.34, it.name, {
          size: fs, font: font, fill: st.labelColor || '#1f2430', anchor: 'end', weight: weight,
        }));
      });
    }

    /* 数值：贴在柱子的外侧端 */
    if (st.showVal) {
      const vs = +st.valSize || 8.5;
      items.forEach((it, i) => {
        const cy = cyOf(i);
        const xv = X(it.v);
        const positive = it.v > 0;
        out.push(T(positive ? xv + 4 : xv - 4, cy + vs * 0.34, fmtVal(it.v, st.valDigits), {
          size: vs, font: font, fill: st.valColor || '#3a4252',
          anchor: positive ? 'start' : 'end',
        }));
      });
    }

    /* 刻度 */
    for (let v = ax.tickLo; v <= ax.tickHi + 1e-9; v += ax.step) {
      out.push(T(X(v), Bt + ts * 1.9, fmtNum(+v.toFixed(6)), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'middle',
      }));
    }
    if (st.xlab) out.push(T((L + R) / 2, Bt + ts * 1.9 + 20, st.xlab, {
      size: ts + 0.5, font: font, fill: '#4a5262', anchor: 'middle',
    }));
    if (st.ylab) {
      out.push('<text x="14" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ts + 0.5) + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 14 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 图例：底部居中，两个圆点 */
    if (legendOn) {
      const ls = +st.legendSize || 9.5;
      const lp = '正值' + (st.legendCount ? '（' + data.nPos + '）' : '');
      const ln = '负值' + (st.legendCount ? '（' + data.nNeg + '）' : '');
      const gap = 22;
      const w1 = textW(lp, ls), w2 = textW(ln, ls);
      const total = 10 + w1 + gap + 10 + w2;
      let lx = W / 2 - total / 2;
      const ly = H - 12;
      [[posCol, lp], [negCol, ln]].forEach((it) => {
        out.push('<circle cx="' + r2(lx + 4) + '" cy="' + r2(ly - ls * 0.32) + '" r="3.6" fill="' + esc(it[0]) + '"/>');
        out.push(T(lx + 11, ly, it[1], { size: ls, font: font, fill: '#3a4252', anchor: 'start' }));
        lx += 11 + textW(it[1], ls) + gap;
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

  /* ---------------- 导出 ---------------- */
  function toCsv(data) {
    const items = data.items.slice();
    const rows = [[data.nameHeader || 'name', data.valueHeader || 'value']]
      .concat(items.map((o) => [o.name, o.v]));
    return rows.map((r) => r.map((c) => {
      const s = String(c == null ? '' : c);
      return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(',')).join('\n');
  }

  root.DVB = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseRows: parseRows, render: render, sortGroups: sortGroups, toCsv: toCsv,
    axisOf: axisOf, fmtNum: fmtNum, fmtVal: fmtVal,
  };
})(typeof window !== 'undefined' ? window : global);
