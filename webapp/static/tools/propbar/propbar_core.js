/* 比例柱状图内核（proportion bars，长表 Group × type × 若干重复列）
 *
 * 输入长表：Group | type | R1 | R2 …（每个 R 列是一次数值）
 *   每个 (Group, R) 画一根堆叠柱，柱高归一到 1.0，段＝type（KO / WT …）。
 *   同一 Group 的几根柱并排放，底部只标一次组名。
 *
 * 口径：分母是**该柱自身合计**，柱高恒为 1；所以图里比的是构成，不是绝对量。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（绿 / 橙 / 蓝 / 粉）',
      colors: ['#5CB85C', '#F0A030', '#4C78A8', '#F5858A', '#9B7EDE', '#7FB069', '#E07A5F', '#B56576'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    },
    muted: {
      name: '柔和',
      colors: ['#9DBF8B', '#E4C08A', '#8FB9D3', '#E3A5A8', '#B3A9D0', '#A8CDA0', '#DCA08C', '#C08E96'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    seriesMode: 'both',   /* both | first（只画 R1）| second（只画 R2） */
    barWidth: 0.78,       /* 单根柱宽 / 每根柱分到的槽宽 */
    whiteEdge: 1,
    yMax: 1,              /* 归一到 1.0 */
    yTicks: 4,            /* 0,0.25,0.5,0.75,1.0 */
    yTitle: 'fraction',
    showGrid: true,
    gridColor: '#E9ECF2',
    axisColor: '#2B2F45',
    axisSize: 9,
    labelSize: 9,
    pairGap: 0.12,        /* 组内两根柱之间的相对间隙 */
    showPct: false,
    pctSize: 7,
    thinCut: 18,
    showLegend: true,
    legendSize: 9,
    showSeriesMark: true, /* 在柱下写 R1 / R2 */
    seriesMarkSize: 7,
    titleText: '',
    titleSize: 13,
    titleColor: '#2B2F45',
    width: 820,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('没有数据：需要 Group / type / 若干数值列');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const series = head.slice(2).filter((h) => h !== '');
    if (!series.length) throw new Error('没认出数值列：第 3 列起应当是 R1 / R2 这类重复列');
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    const groups = [];
    const types = [];
    const cells = new Map();       /* group|type -> {ser: value} */
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      const t = String(r[1] == null ? '' : r[1]).trim();
      if (!g || !t) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      if (types.indexOf(t) < 0) types.push(t);
      const k = g + '\u0001' + t;
      if (!cells.has(k)) cells.set(k, {});
      const bag = cells.get(k);
      series.forEach((s, i) => {
        if (isNum(r[i + 2])) bag[s] = (bag[s] || 0) + +r[i + 2];
      });
    });
    if (!groups.length) throw new Error('没认出组：第 1 列不能为空');

    const bars = [];
    groups.forEach((g) => {
      series.forEach((s) => {
        const vals = types.map((t) => {
          const bag = cells.get(g + '\u0001' + t) || {};
          return bag[s] || 0;
        });
        const total = vals.reduce((a, b) => a + b, 0);
        if (total > 0) bars.push({ group: g, series: s, vals, total, pct: vals.map((v) => (v / total) * 100) });
      });
    });
    if (!bars.length) throw new Error('每一格都是 0，画不出来');
    return { groups, types, series, bars, nGroups: groups.length, nBars: bars.length, skipped };
  }

  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(300, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!d || !d.bars.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.9;
    }
    let legendH = 0;
    if (st.showLegend) {
      const items = d.types.map((t, i) => ({ name: t, c: colorOf(i) }));
      const unitOf = (it) => it.name.length * st.legendSize * 0.62 + st.legendSize + 16;
      const total = items.reduce((a, it) => a + unitOf(it), 0);
      let lx = (W - total) / 2;
      const ly = top + +st.legendSize + 2;
      out.push('<rect x="2" y="2" width="0" height="0" fill="#fff"/>');
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.85) + '" width="' + st.legendSize
          + '" height="' + st.legendSize + '" rx="1.5" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 4) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(it.name) + '</text>');
        lx += unitOf(it);
      });
      legendH = st.legendSize + 12;
    }

    /* 取的柱（both / 只第一 / 只第二） */
    const seriesWanted = st.seriesMode === 'first' ? [d.series[0]]
      : st.seriesMode === 'second' ? [d.series[d.series.length - 1]] : d.series;
    const shown = d.bars.filter((b) => seriesWanted.indexOf(b.series) >= 0);
    const perGroup = {};
    shown.forEach((b) => { perGroup[b.group] = (perGroup[b.group] || 0) + 1; });

    const L = 54;
    const R = 16;
    const B = 46;
    const plotTop = top + legendH + 8;
    const plotBot = H - B;
    const ph = plotBot - plotTop;
    const pw = W - L - R;
    const yMax = isNum(st.yMax) && +st.yMax > 0 ? +st.yMax : 1;
    const Y = (v) => plotBot - (v / yMax) * ph;

    const ticks = Math.max(1, +st.yTicks || 4);
    for (let k = 0; k <= ticks; k++) {
      const v = (yMax / ticks) * k;
      const yy = Y(v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 8) + '" y="' + n2(yy + 3.4) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + (v % 1 === 0 ? v.toFixed(2) : v.toFixed(2)) + '</text>');
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="' + n2(L - 40) + '" y="' + n2(ty) + '" font-size="' + (st.axisSize + 1)
        + '" fill="' + st.axisColor + '" text-anchor="middle" transform="rotate(-90 ' + n2(L - 40) + ' '
        + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }
    if (st.showGrid) out.push('<line x1="0" y1="0" x2="0" y2="0" stroke="none"/>');

    /* 组 → 槽位 */
    const nGrp = d.groups.filter((g) => perGroup[g]).length;
    const slot = pw / Math.max(1, nGrp);
    const inner = Math.max(0.2, 1 - (+st.pairGap || 0));
    d.groups.forEach((g) => {
      const list = shown.filter((b) => b.group === g);
      if (!list.length) return;
      const gi = d.groups.indexOf(g);
      const cx = L + slot * (gi + 0.5);
      const each = (slot * inner) / list.length;
      list.forEach((b, k) => {
        const bw = Math.max(2, each * Math.max(0.2, Math.min(1, +st.barWidth)));
        const bx = cx - (slot * inner) / 2 + each * k + (each - bw) / 2;
        let acc = 0;
        b.pct.forEach((p, ti) => {
          if (p <= 0) return;
          const y0 = Y(acc / 100 * yMax);
          acc += p;
          const y1 = Y(acc / 100 * yMax);
          out.push('<rect x="' + n2(bx) + '" y="' + n2(y1) + '" width="' + n2(bw) + '" height="'
            + n2(Math.max(0.4, y0 - y1)) + '" fill="' + colorOf(ti) + '" stroke="#FFFFFF" stroke-width="'
            + (+st.whiteEdge) + '"><title>' + esc(b.group) + ' · ' + esc(b.series) + ' · ' + esc(d.types[ti])
            + '：' + b.vals[ti] + '（' + p.toFixed(1) + '%）</title></rect>');
          if (st.showPct && (y0 - y1) >= +st.thinCut) {
            out.push('<text x="' + n2(bx + bw / 2) + '" y="' + n2((y0 + y1) / 2 + 3) + '" font-size="' + st.pctSize
              + '" fill="#FFFFFF" text-anchor="middle">' + p.toFixed(0) + '%</text>');
          }
        });
        if (st.showSeriesMark && perGroup[g] > 1) {
          out.push('<text x="' + n2(bx + bw / 2) + '" y="' + n2(plotBot + +st.seriesMarkSize + 4) + '" font-size="'
            + st.seriesMarkSize + '" fill="#8B94A5" text-anchor="middle">' + esc(b.series) + '</text>');
        }
      });
      out.push('<text x="' + n2(cx) + '" y="' + n2(plotBot + (perGroup[g] > 1 ? +st.seriesMarkSize + 4 : 0) + 12)
        + '" font-size="' + st.labelSize + '" fill="#4A5262" text-anchor="middle">' + esc(g) + '</text>');
    });

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, slot, nGrp };
    return out.join('');
  }

  function toCsv(d) {
    const rows = ['group,type,' + d.series.join(',')];
    d.groups.forEach((g) => {
      d.types.forEach((t) => {
        const bag = {};
        d.bars.filter((b) => b.group === g).forEach(() => {});
        rows.push([g, t].concat(d.series.map((s) => {
          const hit = d.bars.find((b) => b.group === g && b.series === s);
          return hit ? hit.vals[d.types.indexOf(t)] : 0;
        })).join(','));
      });
    });
    return rows.join('\n');
  }

  root.PPB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
