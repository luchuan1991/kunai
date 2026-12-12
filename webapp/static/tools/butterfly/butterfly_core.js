/* 蝶形并列柱状图内核（butterfly / back-to-back grouped bars）
 *
 * 结构
 * ----
 * 两张表共用同一列分组（Group），左表画在零线左侧、右表画在右侧；
 * 每一组占一条横带，带内每个指标一根横条，组间用虚线分隔。
 *
 * 口径
 * ----
 * 1. **左右各自一把尺**：左表按左表最大值定刻度、右表按右表最大值定刻度，
 *    所以"左边 40 与右边 80"可能一样长。要跨两侧比大小，必须自己换算，
 *    不能比像素 —— 这是这张图最容易被误读的地方，说明页写明。
 * 2. 组内两侧条高一致（同一 pitch），少指标的一侧整块居中；两侧指标不同，
 *    逐行对齐只会制造"第 1 行是同一件事"的错觉，所以不做对齐。
 * 3. 组的上下顺序默认取原表**倒序**（与平台示例一致：表里第一行在最下面）。
 * 4. 颜色只标识指标，不编码数值。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（灰 / 青 / 珊瑚 / 黄 / 墨绿）',
      colors: ['#5B595A', '#5BA1A1', '#EF6D75', '#FEBD5F', '#2F5C61', '#8C6BB1', '#E0A15F'] },
    muted: { name: '柔和',
      colors: ['#7D8590', '#7FB2B2', '#E39B9B', '#F2C97D', '#4E7A7D', '#A08BC0', '#D9A05B'] },
    cool: { name: '冷色',
      colors: ['#4A5568', '#48A0A0', '#E06C75', '#F0B44C', '#1F4E52', '#6A8CAF', '#9BB7D4'] },
    warm: { name: '暖色',
      colors: ['#6B4F3A', '#C98B5E', '#D9534F', '#F0AD4E', '#7A3E2E', '#B07AA1', '#E8A87C'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 980, height: 560,
    scheme: 'platform',
    leftColors: {}, rightColors: {},   /* 指标名 → 颜色，空则按方案取 */
    rightOffset: 3,                    /* 右侧从方案第 4 色起取，避免两侧撞色 */
    groupOrder: 'reverse',             /* reverse | data */
    sideLayout: 'fill',                /* fill 各侧铺满自己的带（平台原样）| even 两侧条高一致、少者居中 */
    barRatio: 0.66, bandPad: 0.14,
    bandSep: true, sepColor: '#8f949e',
    frame: true, frameColor: '#22252b', centerColor: '#22252b',
    showValues: false, valSize: 8.5, valDigits: 2, valColor: '#3a4252',
    groupLabelSize: 11, groupLabelColor: '#1f2430', groupLabelBold: false,
    tickSize: 8.5, tickColor: '#2f3542', tickIntervals: 4,
    xlabL: 'type1', xlabR: 'type2', axisTitleSize: 10, axisTitleColor: '#2f3542',
    legendPlace: 'bottom',             /* bottom 底部（默认，不压柱子）| inner 靠中线 | none */
    legendSize: 8.5,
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
  /* 刻度上限：向上取整到 1/2/2.5/5/10 ×10^k，让 39.26 → 40、79.55 → 80 */
  function niceMax(v) {
    if (!(v > 0)) return 1;
    const mag = Math.pow(10, Math.floor(Math.log10(v)));
    const f = v / mag;
    const cand = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < cand.length; i++) if (f <= cand[i] + 1e-9) return +(mag * cand[i]).toFixed(10);
    return mag * 10;
  }

  /* ---------------- 解析 ---------------- */
  /* 单表：首列分组，其余列为指标 */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const groups = [];
    const series = head.slice(1).filter((h) => h !== '');
    const cell = {};
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { skipped++; continue; }
      if (!cell[g]) { cell[g] = {}; groups.push(g); }
      for (let j = 1; j < head.length; j++) {
        if (!head[j]) continue;
        const raw = r[j];
        if (!isNum(raw)) continue;
        cell[g][head[j]] = parseFloat(raw);
      }
    }
    if (!groups.length) throw new Error('第一列没有可用的分组名');
    if (!series.length) throw new Error('除首列外至少还要一列指标');
    return { groups: groups, series: series, cell: cell, skipped: skipped, head: head };
  }

  /* 合表：以左表分组为准，右表按组名对齐 */
  function combine(L, R) {
    const groups = L.groups.slice();
    const warnings = [];
    const onlyL = groups.filter((g) => !R.cell[g]);
    const onlyR = R.groups.filter((g) => !L.cell[g]);
    if (onlyL.length) warnings.push('右表缺组：' + onlyL.join('、'));
    if (onlyR.length) warnings.push('左表缺组：' + onlyR.join('、'));

    const lv = {}, rv = {};
    let lmax = 0, rmax = 0, n = 0;
    groups.forEach((g) => {
      lv[g] = L.series.map((s) => {
        const v = L.cell[g] && isFinite(L.cell[g][s]) ? L.cell[g][s] : 0;
        if (v > lmax) lmax = v;
        return v;
      });
      rv[g] = R.series.map((s) => {
        const v = R.cell[g] && isFinite(R.cell[g][s]) ? R.cell[g][s] : 0;
        if (v > rmax) rmax = v;
        return v;
      });
      n += 1;
    });
    return {
      groups: groups, n: n, lv: lv, rv: rv,
      left: { series: L.series }, right: { series: R.series },
      lmax: lmax, rmax: rmax, warnings: warnings,
      lAxis: niceMax(lmax), rAxis: niceMax(rmax),
      skipped: (L.skipped || 0) + (R.skipped || 0),
    };
  }

  /* 颜色：方案 + 用户覆盖 */
  function colorOf(st, side, name, idx) {
    const map = side === 'left' ? st.leftColors : st.rightColors;
    if (map && map[name]) return map[name];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    const off = side === 'left' ? 0 : (+st.rightOffset || 0);
    return pal[(off + idx) % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(560, +st.width || 980);
    const H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 8.5;

    const legendPlace = st.legendPlace || 'inner';
    const legendRowsL = legendPlace === 'bottom' ? 1 : data.left.series.length;
    const needBottomLegend = legendPlace === 'bottom';
    const mb = ts * 2.2 + (+st.axisTitleSize || 10) + 14 + (needBottomLegend ? 26 : 0);
    const ml = 54, mr = 118;               /* 右侧留给分组名 */
    const mt = st.title ? 46 : 16;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const x0 = (L + R) / 2;
    const plotW = x0 - L;

    const nG = data.n || 1;
    const bandH = (Bt - Tp) / nG;
    const nLeft = data.left.series.length;
    const nRight = data.right.series.length;
    const maxSlots = Math.max(1, nLeft, nRight);
    const pad = Math.max(0, Math.min(0.45, +st.bandPad || 0));
    const fill = st.sideLayout === 'fill';
    const pitch = (bandH * (1 - pad)) / maxSlots;
    const pitchL = fill ? (bandH * (1 - pad)) / Math.max(1, nLeft) : pitch;
    const pitchR = fill ? (bandH * (1 - pad)) / Math.max(1, nRight) : pitch;
    const ratio = Math.max(0.1, Math.min(0.95, +st.barRatio || 0.66));
    const barH = Math.max(2, pitch * ratio);

    const lAxis = data.lAxis || 1, rAxis = data.rAxis || 1;
    const xL = (v) => x0 - (v / lAxis) * plotW;
    const xR = (v) => x0 + (v / rAxis) * plotW;

    const order = (st.groupOrder === 'data' ? data.groups.slice() : data.groups.slice().reverse());
    const bandTop = (i) => Tp + bandH * i;
    const bandCy = (i) => bandTop(i) + bandH / 2;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 组间虚线 */
    if (st.bandSep !== false) {
      for (let i = 1; i < nG; i++) {
        const y = bandTop(i);
        out.push('<line x1="' + r2(L) + '" y1="' + r2(y) + '" x2="' + r2(R) + '" y2="' + r2(y)
          + '" stroke="' + esc(st.sepColor || '#8f949e') + '" stroke-width="1" stroke-dasharray="4 3"/>');
      }
    }

    /* 条形 */
    order.forEach((g, i) => {
      const cy = bandCy(i);
      data.left.series.forEach((s, k) => {
        const v = (data.lv[g] || [])[k] || 0;
        const y = cy + (k - (nLeft - 1) / 2) * pitchL - (fill ? pitchL * ratio : barH) / 2;
        const xv = xL(v);
        out.push('<rect x="' + r2(xv) + '" y="' + r2(y) + '" width="' + r2(Math.max(0.4, x0 - xv))
          + '" height="' + r2(fill ? pitchL * ratio : barH) + '" fill="' + esc(colorOf(st, 'left', s, k)) + '"><title>'
          + esc(g + ' · ' + s + ' = ' + fmtVal(v, st.valDigits)) + '</title></rect>');
      });
      data.right.series.forEach((s, k) => {
        const v = (data.rv[g] || [])[k] || 0;
        const y = cy + (k - (nRight - 1) / 2) * pitchR - (fill ? pitchR * ratio : barH) / 2;
        const xv = xR(v);
        out.push('<rect x="' + r2(x0) + '" y="' + r2(y) + '" width="' + r2(Math.max(0.4, xv - x0))
          + '" height="' + r2(fill ? pitchR * ratio : barH) + '" fill="' + esc(colorOf(st, 'right', s, k)) + '"><title>'
          + esc(g + ' · ' + s + ' = ' + fmtVal(v, st.valDigits)) + '</title></rect>');
      });
    });

    /* 边框 + 中线 */
    if (st.frame !== false) {
      out.push('<rect x="' + r2(L) + '" y="' + r2(Tp) + '" width="' + r2(R - L) + '" height="' + r2(Bt - Tp)
        + '" fill="none" stroke="' + esc(st.frameColor || '#22252b') + '" stroke-width="1.2"/>');
    }
    out.push('<line x1="' + r2(x0) + '" y1="' + r2(Tp) + '" x2="' + r2(x0) + '" y2="' + r2(Bt)
      + '" stroke="' + esc(st.centerColor || '#22252b') + '" stroke-width="1.2"/>');

    /* 分组名（右侧外部） */
    const gls = +st.groupLabelSize || 11;
    order.forEach((g, i) => {
      out.push(T(R + 9, bandCy(i) + gls * 0.34, g, {
        size: gls, font: font, fill: st.groupLabelColor || '#1f2430',
        anchor: 'start', weight: st.groupLabelBold ? '600' : '',
      }));
    });

    /* 刻度：两侧各自从 0 到轴上限 */
    const ints = Math.max(2, Math.min(8, +st.tickIntervals || 4));
    const lStep = lAxis / ints, rStep = rAxis / ints;
    for (let k = 0; k <= ints; k++) {
      const vl = lStep * k, vr = rStep * k;
      if (k === 0) {
        out.push(T(x0 - 3, Bt + ts * 1.7, '0', { size: ts, font: font, fill: st.tickColor || '#2f3542', anchor: 'end' }));
        out.push(T(x0 + 3, Bt + ts * 1.7, '0', { size: ts, font: font, fill: st.tickColor || '#2f3542', anchor: 'start' }));
      } else {
        out.push(T(xL(vl), Bt + ts * 1.7, fmtVal(vl, 0), {
          size: ts, font: font, fill: st.tickColor || '#2f3542', anchor: 'middle',
        }));
        out.push(T(xR(vr), Bt + ts * 1.7, fmtVal(vr, 0), {
          size: ts, font: font, fill: st.tickColor || '#2f3542', anchor: 'middle',
        }));
      }
    }

    /* 两侧轴标题 */
    const ats = +st.axisTitleSize || 10;
    if (st.xlabL) out.push(T((L + x0) / 2, Bt + ts * 1.7 + ats + 10, st.xlabL, {
      size: ats, font: font, fill: st.axisTitleColor || '#2f3542', anchor: 'middle',
    }));
    if (st.xlabR) out.push(T((x0 + R) / 2, Bt + ts * 1.7 + ats + 10, st.xlabR, {
      size: ats, font: font, fill: st.axisTitleColor || '#2f3542', anchor: 'middle',
    }));

    /* 数值 */
    if (st.showValues) {
      const vs = +st.valSize || 8.5;
      order.forEach((g, i) => {
        const cy = bandCy(i);
        data.left.series.forEach((s, k) => {
          const v = (data.lv[g] || [])[k] || 0;
          const y = cy + (k - (nLeft - 1) / 2) * pitch;
          out.push(T(xL(v) - 4, y + vs * 0.34, fmtVal(v, st.valDigits), {
            size: vs, font: font, fill: st.valColor || '#3a4252', anchor: 'end',
          }));
        });
        data.right.series.forEach((s, k) => {
          const v = (data.rv[g] || [])[k] || 0;
          const y = cy + (k - (nRight - 1) / 2) * pitch;
          out.push(T(xR(v) + 4, y + vs * 0.34, fmtVal(v, st.valDigits), {
            size: vs, font: font, fill: st.valColor || '#3a4252', anchor: 'start',
          }));
        });
      });
    }

    /* 图例 */
    if (legendPlace !== 'none') {
      const ls = +st.legendSize || 8.5;
      const sw = 9, gapY = ls * 1.65;
      const entries = (side) => (side === 'left' ? data.left.series : data.right.series)
        .map((s, k) => ({ s: s, c: colorOf(st, side, s, k), w: textW(s, ls) }));

      if (legendPlace === 'bottom') {
        const baseY = Bt + ts * 1.7 + ats + 30;
        [['left', L], ['right', x0 + 16]].forEach((cfg) => {
          let lx = cfg[1];
          entries(cfg[0]).forEach((e) => {
            out.push('<rect x="' + r2(lx) + '" y="' + r2(baseY - sw + 1.5) + '" width="' + sw
              + '" height="' + sw + '" fill="' + esc(e.c) + '"/>');
            out.push(T(lx + sw + 5, baseY, e.s, { size: ls, font: font, fill: '#3a4252', anchor: 'start' }));
            lx += sw + 5 + e.w + 14;
          });
        });
      } else {
        /* 靠中线放：那里柱子最短，遮挡最小 */
        [['left', -1], ['right', 1]].forEach((cfg) => {
          const side = cfg[0], dir = cfg[1];
          const es = entries(side);
          if (!es.length) return;
          const boxW = sw + 6 + Math.max.apply(null, es.map((e) => e.w)) + 12;
          const boxH = es.length * gapY + 8;
          const bx = dir < 0 ? x0 - 12 - boxW : x0 + 12;
          const by = (Tp + Bt) / 2 - boxH / 2;
          out.push('<rect x="' + r2(bx) + '" y="' + r2(by) + '" width="' + r2(boxW) + '" height="' + r2(boxH)
            + '" fill="#ffffff" fill-opacity="0.92" stroke="#e3e7ee" stroke-width="1" rx="3"/>');
          es.forEach((e, k) => {
            const ey = by + 4 + gapY * k + gapY / 2;
            out.push('<rect x="' + r2(bx + 6) + '" y="' + r2(ey - sw / 2) + '" width="' + sw
              + '" height="' + sw + '" fill="' + esc(e.c) + '"/>');
            out.push(T(bx + 6 + sw + 5, ey + ls * 0.34, e.s, {
              size: ls, font: font, fill: '#3a4252', anchor: 'start',
            }));
          });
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

  function toCsv(data) {
    const head = ['Group'].concat(data.left.series.map((s) => s + '(left)'))
      .concat(data.right.series.map((s) => s + '(right)'));
    const rows = [head];
    data.groups.forEach((g) => {
      rows.push([g].concat(data.lv[g] || []).concat(data.rv[g] || []));
    });
    return rows.map((r) => r.map((c) => {
      const s = String(c == null ? '' : c);
      return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(',')).join('\n');
  }

  root.BFB = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseTable: parseTable, combine: combine, render: render, toCsv: toCsv,
    colorOf: colorOf, fmtVal: fmtVal, niceMax: niceMax,
  };
})(typeof window !== 'undefined' ? window : global);
