/* 基因突变热图（Oncoplot 矩阵版）出图：基因 × 样本矩阵 + 顶部突变数 + 底部临床注释
 *
 * 输入：
 *   表1（必需）首行样本名、首列基因名，格内填突变类型（Missense_Mutation 等），空格表示无突变
 *   表2（可选）首行样本名（与表1 完全一致）、首列注释名，格内填该样本的注释取值
 *
 * 与瀑布图（tb-onco）的区别：瀑布图按"基因 × 样本"的布尔矩阵画，一格一个突变；
 * 这张允许格内写类型名，且必须带底部注释条，是论文里最常见的"临床特征 + 突变谱"合图。
 */
(function (root) {
  'use strict';

  const TYPE_COLORS = {
    Missense_Mutation: '#E23B2E',
    Nonsense_Mutation: '#8E2B20',
    Frame_Shift_Del: '#F0A03C',
    Frame_Shift_Ins: '#F2C14E',
    In_Frame_Del: '#6BAED6',
    In_Frame_Ins: '#4C9A2A',
    Splice_Site: '#7D6BB0',
    Multi_Hit: '#2B2B2B',
    Nonstop_Mutation: '#B5651D',
    Translation_Start_Site: '#C0392B',
    Silent: '#BFC4CE',
  };
  const TYPE_SHORT = {
    Missense_Mutation: 'Mu',
    Nonsense_Mutation: 'No',
    Frame_Shift_Del: 'FD',
    Frame_Shift_Ins: 'FI',
    In_Frame_Del: 'ID',
    In_Frame_Ins: 'II',
    Splice_Site: 'Sp',
    Multi_Hit: 'MH',
  };

  const DEFAULT_STYLE = {
    width: 760,
    height: 620,
    cellW: 0,
    cellH: 0,
    minCellW: 6,
    minCellH: 6,
    border: true,
    borderColor: '#FFFFFF',
    showCellText: 'auto',    // auto=格子够宽就写缩写 | always | none
    cellFontSize: 6.5,
    geneFontSize: 9,
    axisSize: 9,
    legendSize: 9,
    title: '',
    titleSize: 17,
    showTopBar: true,        // 顶部每样本突变数
    showAnn: true,           // 底部注释条
    annH: 11,
    sortSamples: 'none',     // none | count（按突变数降序）
    font: 'Arial',
    background: '#FFFFFF',
    typePalette: [],         // 留空用内置 TYPE_COLORS
    annColors: ['#4C72B0', '#D6403A', '#4C9A2A', '#F2C14E', '#7D6BB0', '#8A93A6', '#E08A5A'],
    countColors: ['#F7F7F7', '#FDD49E', '#FC8D59', '#D7301F', '#7F0000'],
    margins: { left: 74, right: 168, top: 34, bottom: 30 },
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9FFF]/.test(ch) ? size : size * 0.55;
    return w;
  }
  function hex2rgb(h) {
    h = String(h || '#000').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    const n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function toHex(c) {
    return '#' + c.map((v) => {
      const s = Math.max(0, Math.min(255, Math.round(v))).toString(16);
      return s.length === 1 ? '0' + s : s;
    }).join('');
  }
  function ramp(colors, t) {
    const k = Math.max(0, Math.min(1, t)) * (colors.length - 1);
    const i = Math.min(colors.length - 2, Math.floor(k));
    const f = k - i;
    const a = hex2rgb(colors[i]), b = hex2rgb(colors[i + 1]);
    return toHex([0, 1, 2].map((j) => a[j] * (1 - f) + b[j] * f));
  }

  /* ------------------------------ 解析 ------------------------------ */
  /* 表1 的原始行（第一行是表头，第一列是基因名）→ {genes, samples, cell} */
  function buildMatrix(rows) {
    if (!rows.length) throw new Error('表1 为空');
    const samples = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const genes = [];
    const cell = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      genes.push(g);
      cell.push(samples.map((_, j) => String(r[j + 1] == null ? '' : r[j + 1]).trim()));
    }
    return { genes, samples, cell };
  }

  /* 表2 的原始行（首行样本名、首列注释名）→ [{label, values}] */
  function buildAnnotations(rows, samples) {
    if (!rows.length || rows.length < 2) return [];
    const head = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const out = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const label = String(r[0] == null ? '' : r[0]).trim();
      if (!label) continue;
      // 按表头名字对齐列：表2 的样本顺序未必与表1 一致
      const map = {};
      head.forEach((s, j) => { if (s) map[s] = String(r[j + 1] == null ? '' : r[j + 1]).trim(); });
      out.push({ label, values: samples.map((s) => map[s] != null ? map[s] : '') });
    }
    return out;
  }

  function counts(m) {
    return m.samples.map((_, j) => m.cell.reduce((a, row) => a + (row[j] ? 1 : 0), 0));
  }

  function inventory(m) {
    const types = [];
    m.cell.forEach((row) => row.forEach((v) => { if (v && types.indexOf(v) < 0) types.push(v); }));
    types.sort((a, b) => a.localeCompare(b, 'en'));
    return types;
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(m, anns, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const s = Object.assign({}, style);   // 局部可变副本
    const W = Math.max(460, Number(s.width) || 1080);
    const H = Math.max(300, Number(s.height) || 620);
    const m0 = Object.assign({}, DEFAULT_STYLE.margins, s.margins || {});
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!m || !m.genes.length) return head + '</svg>';

    const types = inventory(m);
    const palette = (s.typePalette && s.typePalette.length) ? s.typePalette : null;
    const colorOf = (t) => {
      if (palette) return palette[types.indexOf(t) % palette.length];
      return TYPE_COLORS[t] || '#9AA3B2';
    };
    const legendW = m0.right;
    const titleH = s.title ? 32 : 0;

    /* 样本排序 */
    let order = m.samples.map((_, i) => i);
    const cnt = counts(m);
    if (s.sortSamples === 'count') order = order.slice().sort((a, b) => cnt[b] - cnt[a]);

    const nG = m.genes.length, nS = m.samples.length;
    const topH = s.showTopBar ? 12 + 4 : 0;
    const annsUse = s.showAnn ? anns : [];
    const bottomH = annsUse.length * (s.annH + 4);

    const plotX = m0.left;
    const plotY = m0.top + titleH + topH;
    const availW = W - m0.left - legendW;
    const availH = H - plotY - bottomH - m0.bottom;
    const cw = s.cellW > 0 ? s.cellW : Math.max(s.minCellW, Math.min(30, availW / nS));
    const ch = s.cellH > 0 ? s.cellH : Math.max(s.minCellH, Math.min(26, availH / nG));
    const gridW = cw * nS, gridH = ch * nG;

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(s.background) + '"/>');
    if (s.title) p.push(T(W / 2, 22, s.title, { size: s.titleSize, weight: 600, anchor: 'middle', font: s.font }));

    /* 顶部突变数条 */
    if (s.showTopBar) {
      const maxC = Math.max.apply(null, cnt.concat([1]));
      const by = plotY - (topH - 4);
      order.forEach((j, k) => {
        const color = ramp(s.countColors, cnt[j] / maxC);
        p.push('<rect x="' + r1(plotX + k * cw) + '" y="' + r1(by) + '" width="' + r1(Math.max(cw - 0.6, 1))
          + '" height="' + (topH - 8) + '" fill="' + color + '"><title>'
          + esc(m.samples[j] + '：' + cnt[j] + ' 个突变') + '</title></rect>');
      });
      p.push(T(plotX - 6, by + (topH - 8) / 2 + 3, 'Mut', { size: s.axisSize - 1, anchor: 'end', fill: '#666', font: s.font }));
    }

    /* 矩阵 */
    m.cell.forEach((row, i) => {
      const y = plotY + i * ch;
      p.push(T(plotX - 6, y + ch / 2 + s.geneFontSize * 0.36, m.genes[i], {
        size: s.geneFontSize, anchor: 'end', fill: '#333', font: s.font, weight: 400,
      }));
      order.forEach((j, k) => {
        const v = row[j];
        const x = plotX + k * cw;
        if (v) {
          p.push('<rect x="' + r1(x) + '" y="' + r1(y) + '" width="' + r1(cw) + '" height="' + r1(ch)
            + '" fill="' + colorOf(v) + '"><title>' + esc(m.genes[i] + ' · ' + m.samples[j] + '：' + v)
            + '</title></rect>');
          /* 格子窄到 8 px 也能塞下两个字母的缩写，别等到 13 px 才写字 */
          const showText = s.showCellText === 'always' || (s.showCellText === 'auto' && cw >= 8);
          if (showText) {
            const label = cw >= 30 ? v.replace(/_Mutation$/, '').replace(/_/g, ' ')
              : (TYPE_SHORT[v] || v.slice(0, 2));
            const fs = Math.min(s.cellFontSize, cw * 0.62);
            p.push(T(x + cw / 2, y + ch / 2 + fs * 0.36, label, {
              size: fs, anchor: 'middle', fill: '#FFFFFF', font: s.font,
            }));
          }
        } else if (s.border) {
          p.push('<rect x="' + r1(x) + '" y="' + r1(y) + '" width="' + r1(cw) + '" height="' + r1(ch)
            + '" fill="none" stroke="' + esc(s.borderColor) + '" stroke-width="0.7"/>');
        }
      });
    });

    /* 底部注释条 */
    if (annsUse.length) {
      let ay = plotY + gridH + 6;
      annsUse.forEach((an) => {
        const cats = [];
        an.values.forEach((v) => { if (v && cats.indexOf(v) < 0) cats.push(v); });
        p.push(T(plotX - 6, ay + s.annH / 2 + 3, an.label, { size: s.axisSize - 1, anchor: 'end', fill: '#444', font: s.font }));
        order.forEach((j, k) => {
          const v = an.values[j];
          const color = v ? s.annColors[cats.indexOf(v) % s.annColors.length] : '#F2F2F2';
          p.push('<rect x="' + r1(plotX + k * cw) + '" y="' + r1(ay) + '" width="' + r1(Math.max(cw - 0.4, 1))
            + '" height="' + s.annH + '" fill="' + color + '"><title>'
            + esc(m.samples[j] + ' · ' + an.label + '：' + (v || '—')) + '</title></rect>');
        });
        ay += s.annH + 4;
      });
    }

    /* 外框 */
    p.push('<rect x="' + plotX + '" y="' + plotY + '" width="' + r1(gridW) + '" height="' + r1(gridH)
      + '" fill="none" stroke="#C9CFD9" stroke-width="0.9"/>');

    /* 图例 */
    let lx = W - legendW + 14;
    let ly = plotY + 4;
    p.push(T(lx, ly, '突变类型', { size: s.legendSize + 1, weight: 600, font: s.font }));
    ly += 15;
    types.forEach((t) => {
      p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - 7) + '" width="9" height="9" rx="1" fill="' + colorOf(t) + '"/>');
      p.push(T(lx + 13, ly, t, { size: s.legendSize, fill: '#333', font: s.font }));
      ly += 13;
    });

    if (s.showTopBar) {
      ly += 6;
      p.push(T(lx, ly, '突变数', { size: s.legendSize + 1, weight: 600, font: s.font }));
      ly += 12;
      const maxC = Math.max.apply(null, cnt.concat([1]));
      const barW = 62, barH = 9;
      for (let i = 0; i < 24; i++) {
        p.push('<rect x="' + r1(lx + barW * i / 24) + '" y="' + r1(ly) + '" width="' + r1(barW / 24 + 0.5)
          + '" height="' + barH + '" fill="' + ramp(s.countColors, i / 23) + '"/>');
      }
      p.push(T(lx, ly + barH + 10, '0', { size: s.legendSize - 1, fill: '#666', font: s.font }));
      p.push(T(lx + barW, ly + barH + 10, String(maxC), { size: s.legendSize - 1, anchor: 'end', fill: '#666', font: s.font }));
      ly += barH + 16;
    }

    annsUse.forEach((an) => {
      const cats = [];
      an.values.forEach((v) => { if (v && cats.indexOf(v) < 0) cats.push(v); });
      ly += 4;
      p.push(T(lx, ly, an.label, { size: s.legendSize + 1, weight: 600, font: s.font }));
      ly += 14;
      cats.forEach((c, i) => {
        p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - 7) + '" width="9" height="9" rx="1" fill="'
          + s.annColors[i % s.annColors.length] + '"/>');
        p.push(T(lx + 13, ly, c, { size: s.legendSize, fill: '#333', font: s.font }));
        ly += 13;
      });
    });

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(m) {
    const head = ['Gene'].concat(m.samples);
    const lines = [head.join(',')];
    m.cell.forEach((row, i) => { lines.push([m.genes[i]].concat(row.map((v) => v || '')).join(',')); });
    return lines.join('\n');
  }

  root.MH = {
    DEFAULT_STYLE: DEFAULT_STYLE, TYPE_COLORS: TYPE_COLORS,
    buildMatrix: buildMatrix, buildAnnotations: buildAnnotations,
    counts: counts, inventory: inventory, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : globalThis);
