/* 风车柱状图内核（pinwheel / circular bar plot，多组并排）
 *
 * 形态（对齐平台卡片截图 / Nature Comput Sci 案例）：
 *   · A 列每个分组 = 一个独立的"风车"，并排摆开；
 *   · 每个风车里 B 列的每个亚组 = 一片细长的扇叶，从中心孔向外伸，长度＝数值；
 *   · 扇叶按顺序配色（同一套色循环），叶尖外侧写亚组名（沿半径方向）；
 *   · 中心留一个小白圆，写分组名；
 *   · 右侧一条可选图例（按第一组的亚组名列出配色）。
 *
 * 口径：柱从中心孔 r0 起、最长到 R；扇叶等角，宽度 = 360/n × barWidth；
 *       每个风车内部按"本组最大值"归一（跨组不比较，这是平台说明里写明的）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图多彩',
      colors: ['#2F5FA8', '#E07B39', '#5FA55A', '#8C4FA8', '#D9536F', '#4FA8A0',
        '#C9A227', '#6E7FA8', '#B0603C', '#7A9E4F'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    cool: {
      name: '冷色系',
      colors: ['#2F5FA8', '#4A82C4', '#6FA3D6', '#3F8FA0', '#4FA8A0',
        '#5FA55A', '#7A9E4F', '#6E7FA8', '#8C4FA8', '#4A6FA8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    startDeg: 0,
    holeR: 0.12,
    barWidth: 0.82,
    strokeWidth: 0,          /* 扇叶之间默认不留描边 */
    strokeColor: '#FFFFFF',
    barTextSize: 8,
    barTextColor: '#333333',
    barTextR: 1.02,          /* 叶尖文字的半径倍数 */
    showBarText: true,
    centerTextSize: 12,
    centerTextColor: '#1A1A1A',
    legend: true,
    legendSize: 9,
    legendTitleSize: 10,
    panelTitle: false,       /* 每个风车下面再写一遍分组名（中心已有，默认关） */
    panelTitleSize: 12,
    colGap: 1.32,            /* 风车之间的水平间距（相对直径） */
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 900,
    height: 640,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { groups: [], vmax: 0, empty: true, skipped: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    const hasHead = low.some((h) => /^(group|type|value|分组|类型|亚组|值)/.test(h));
    const find = (re, dflt) => { for (let i = 0; i < low.length; i++) { if (re.test(low[i])) return i; } return dflt; };
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const iGrp = hasHead ? find(/^(group|分组|组别)$/, 0) : 0;
    const iType = hasHead ? find(/^(type|类型|亚组|name|名称)$/, 1) : 1;
    let iVal = hasHead ? find(/^(value|值|数值|count)$/, 2) : 2;
    if (!(rows.length > 1 && isNum((rows[1] || [])[iVal]))) iVal = nCol - 1;

    const groups = [];
    const index = new Map();
    let skipped = 0;
    let vmax = 0;
    rows.slice(hasHead ? 1 : 0).forEach((r) => {
      const g = String(r[iGrp] == null ? '' : r[iGrp]).trim();
      const t = String(r[iType] == null ? '' : r[iType]).trim();
      const v = r[iVal];
      if (!g || !t || !isNum(v)) { skipped++; return; }
      if (!index.has(g)) { index.set(g, { name: g, items: [], max: 0 }); groups.push(index.get(g)); }
      const G = index.get(g);
      G.items.push({ type: t, value: +v });
      if (+v > G.max) G.max = +v;
      if (+v > vmax) vmax = +v;
    });
    if (!groups.length) return empty;
    return { groups, vmax, nGroup: groups.length, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || 900);
    const H = Math.max(320, +st.height || 640);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（分组 / 亚组 / 数值 三列）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const n = data.groups.length;
    const legW = st.legend ? Math.max(86, Math.round(st.legendSize * 9)) : 12;
    const cols = n <= 3 ? n : Math.ceil(n / 2);
    const rows = Math.ceil(n / cols);
    const padX = 12;
    const availW = W - legW - padX * 2;
    const availH = H - top - 12;
    const cellW = availW / cols;
    const cellH = availH / rows;
    const R = Math.min(cellW / (+st.colGap || 1.32), cellH) / 2 * 0.82;
    const r0 = R * (+st.holeR || 0.12);

    const a0 = +st.startDeg || 0;
    const pt = (cx, cy, deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    const wedge = (cx, cy, d0, d1, ra, rb) => {
      const big = (d1 - d0) > 180 ? 1 : 0;
      const p1 = pt(cx, cy, d0, ra);
      const p2 = pt(cx, cy, d1, ra);
      const p3 = pt(cx, cy, d1, rb);
      const p4 = pt(cx, cy, d0, rb);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(ra) + ' ' + n2(ra) + ' 0 ' + big + ' 1 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(rb) + ' ' + n2(rb) + ' 0 ' + big + ' 0 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };

    data.groups.forEach((G, gi) => {
      const col = gi % cols;
      const row = Math.floor(gi / cols);
      const cx = padX + cellW * (col + 0.5);
      const cy = top + cellH * (row + 0.5);
      const k = G.items.length;
      const slot = 360 / k;
      const half = slot * (+st.barWidth || 0.82) / 2;
      const span = R - r0;

      G.items.forEach((it, i) => {
        const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
        const mid = a0 + i * slot + slot / 2;
        const r1 = r0 + (it.value / (G.max || 1)) * span;
        out.push('<path d="' + wedge(cx, cy, mid - half, mid + half, Math.max(r0 + 0.4, r1), r0)
          + '" fill="' + color + '" stroke="' + st.strokeColor + '" stroke-width="'
          + (+st.strokeWidth || 0) + '"><title>' + esc(G.name) + ' · ' + esc(it.type) + '：'
          + it.value + '</title></path>');

        if (st.showBarText) {
          const p = pt(cx, cy, mid, R * (+st.barTextR || 1.04));
          let rot = mid;
          if (rot > 90 && rot < 270) rot -= 180;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.barTextSize
            + '" fill="' + st.barTextColor + '" text-anchor="middle"'
            + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')">'
            + esc(it.type) + '</text>');
        }
      });

      /* 中心孔 + 组名 */
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(r0 - 0.5) + '" fill="#FFFFFF"/>');
      if (st.centerTextSize > 0) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(cy + st.centerTextSize * 0.34) + '" font-size="'
          + st.centerTextSize + '" fill="' + st.centerTextColor + '" text-anchor="middle"'
          + ' font-weight="600">' + esc(G.name) + '</text>');
      }
      if (st.panelTitle) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(cy + R + st.panelTitleSize * 2.2) + '" font-size="'
          + st.panelTitleSize + '" fill="#37474F" text-anchor="middle">' + esc(G.name) + '</text>');
      }
    });

    /* 图例：按第一组的亚组名配颜色 */
    if (st.legend) {
      const first = data.groups[0];
      const lx = W - legW - padX + 6;
      let ly = top + 12;
      out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.legendTitleSize
        + '" font-weight="600" fill="#222222">' + esc(first.name) + '</text>');
      ly += st.legendSize * 1.8;
      first.items.forEach((it, i) => {
        const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.82) + '" width="'
          + n2(st.legendSize) + '" height="' + n2(st.legendSize) + '" fill="' + color + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 5) + '" y="' + n2(ly) + '" font-size="'
          + st.legendSize + '" fill="#222222">' + esc(it.type) + '</text>');
        ly += st.legendSize * 1.6;
      });
    }

    out.push('</svg>');
    data.R = R;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,type,value'];
    data.groups.forEach((G) => G.items.forEach((it) => lines.push([G.name, it.type, it.value].join(','))));
    return lines.join('\n');
  }

  root.PIN = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
