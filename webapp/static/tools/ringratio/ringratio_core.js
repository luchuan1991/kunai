/* 环状+柱状比例图内核（ring + radial bar ratio chart）
 *
 * 形态（对齐平台卡片截图）：
 *   · 圆周按分组等分成 N 个扇区（各 360/N 度），**从 12 点起逆时针**排，顺序就是数据里分组的先后；
 *   · 扇区内每项一根**径向柱**，从中心孔边缘起画，柱长 = 数值 / 本组最大值（所以每组都顶到同一个外圈）；
 *   · 外圈是一条**环带**，按项在**本组内的占比**切段，段长 = 数值 / 本组合计 × 扇区角，段内写百分比；
 *   · 组内配色是同一基色的深浅梯度：值最大的最深、最小的最浅；
 *   · 每组起始角度上画一根径向坐标轴，刻度 1…最大值-1，轴末端就是最大值。
 *
 * 口径（从截图逐像素量出来的，不是套模板）：
 *   圆心 (557,427)、外径 233、中心孔 55、柱区 55~197、环带 202~233；
 *   轴刻度间距 20.1px = 143px ÷ 7（组 A 的值域 1~7）；
 *   配色逐块采样：#AA8A6E / #768D56 / #FE5E60 为三组最深色；
 *   组内 k 档的浅色梯度 = 基色与白色按 i/(2(k−1)) 混合（k=4 → 每档 1/6，k=7 → 每档 1/12，
 *   实测两条梯度都落在 0.5 处最浅，逐通道复算误差 ≤2/255）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（棕 / 绿 / 红）',
      colors: ['#AA8A6E', '#768D56', '#FE5E60', '#6E8FB5', '#B98BB4', '#D8A657', '#7EA6A0', '#A6606B'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '柔和五色',
      colors: ['#9C8266', '#7C9160', '#E4736F', '#7893B0', '#B08CA8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    holeR: 0.236,          /* 中心孔半径 / 外径 */
    barOuter: 0.845,
    ringInner: 0.867,
    ringOuter: 1.0,
    barGapDeg: 0,          /* 柱与柱之间的角度留白 */
    ringGapDeg: 0,
    whiteEdge: 1.5,         /* 柱与环段的白色分隔线宽 */
    shadeTotal: 0.5,        /* 组内最深→最浅的混白总量（实测 0.5） */
    sortIn: 'data',         /* data | asc | desc：组内绘制顺序 */
    showPct: true,
    pctSize: 17,
    pctColor: '#333333',
    pctDecimals: 2,
    showAxis: true,
    axisColor: '#3B3B3B',
    axisSize: 15,
    tickLen: 6,
    showGroupName: true,
    groupNameSize: 20,
    groupNameR: 0.74,
    showBarName: false,     /* 柱名默认不画（原图也没有，只留悬浮提示） */
    barNameSize: 11,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 720,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const v = parseInt(s, 16);
    return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 };
  }
  function mixWhite(hex, t) {
    const c = hex2rgb(hex);
    const k = Math.max(0, Math.min(1, t));
    const f = (x) => Math.round(x + (255 - x) * k);
    return '#' + [f(c.r), f(c.g), f(c.b)].map((x) => ('0' + x.toString(16)).slice(-2)).join('').toUpperCase();
  }
  function darken(hex, k) {
    const c = hex2rgb(hex);
    const f = (x) => Math.round(x * (1 - k));
    return '#' + [f(c.r), f(c.g), f(c.b)].map((x) => ('0' + x.toString(16)).slice(-2)).join('').toUpperCase();
  }
  function fmtPct(v, dec) {
    const s = v.toFixed(Math.max(0, Math.min(4, dec)));
    return s.indexOf('.') >= 0 ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
  }

  /* 长表三列：name / group / value（顺序无所谓，按表头认；无表头则按 名称,分组,值） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { groups: [], nGroups: 0, nItems: 0, total: 0, skipped: 0, empty: true };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim().toLowerCase());
    const idx = (names, dflt) => {
      for (let i = 0; i < names.length; i++) {
        const k = head.indexOf(names[i]);
        if (k >= 0) return k;
      }
      return dflt;
    };
    const looksHead = head.some((h) => /^(name|名称|item|label)$/.test(h))
      || head.some((h) => /^(group|分组|组别|cluster)$/.test(h))
      || head.some((h) => /^(value|值|数值|count)$/.test(h));
    const iName = looksHead ? idx(['name', '名称', 'item', 'label'], 0) : 0;
    const iGrp = looksHead ? idx(['group', '分组', '组别', 'cluster'], 1) : 1;
    const iVal = looksHead ? idx(['value', '值', '数值', 'count'], 2) : 2;
    const body = looksHead ? rows.slice(1) : rows;

    const map = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[iGrp] == null ? '' : r[iGrp]).trim();
      const nm = String(r[iName] == null ? '' : r[iName]).trim();
      const v = r[iVal];
      if (!g || !isNum(v) || +v <= 0) { skipped++; return; }
      if (!map.has(g)) map.set(g, { name: g, items: [], sum: 0, max: 0 });
      const grp = map.get(g);
      grp.items.push({ name: nm || ('#' + (grp.items.length + 1)), value: +v });
      grp.sum += +v;
      if (+v > grp.max) grp.max = +v;
    });

    const groups = [];
    let total = 0;
    let nItems = 0;
    map.forEach((g) => { groups.push(g); total += g.sum; nItems += g.items.length; });
    if (!groups.length) return empty;

    groups.forEach((g) => {
      /* 深浅梯度按数值排名：最大的最深（0），最小的最浅（shadeTotal）。
       * 用**去重后的档位**排名，数值相同就同色 —— 否则并列的两项会被涂成深浅两色。 */
      const uniq = [];
      g.items.map((it) => it.value).sort((a, b) => b - a).forEach((v) => {
        if (!uniq.length || Math.abs(v - uniq[uniq.length - 1]) > 1e-12) uniq.push(v);
      });
      g.items.forEach((it) => {
        let r = 0;
        for (let i = 0; i < uniq.length; i++) { if (Math.abs(uniq[i] - it.value) <= 1e-12) { r = i; break; } }
        it.rank = r;
        it.k = uniq.length;
        it.pct = (it.value / g.sum) * 100;
      });
      g.axMax = Math.max(1, Math.ceil(g.max - 1e-9));
    });

    return { groups, nGroups: groups.length, nItems, total, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 720);
    const H = Math.max(320, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（三列：名称 / 分组 / 值，值须 &gt; 0）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const pad = 10;
    const cx = W / 2;
    const cy = top + (H - top - pad) / 2;
    const R = Math.min(W, H - top - pad) / 2 - pad;
    const rHole = R * +st.holeR;
    const rBar = R * +st.barOuter;
    const rRing0 = R * +st.ringInner;
    const rRing1 = R * +st.ringOuter;

    /* 角度：a=0 在 12 点，a 增大逆时针 */
    const pt = (a, r) => {
      const t = a * Math.PI / 180;
      return [cx - r * Math.sin(t), cy - r * Math.cos(t)];
    };
    const ringPath = (a0, a1, r0, r1) => {
      const big = (a1 - a0) > 180 ? 1 : 0;
      const p1 = pt(a0, r1);
      const p2 = pt(a1, r1);
      const p3 = pt(a1, r0);
      const p4 = pt(a0, r0);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + big + ' 0 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + big + ' 1 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };

    const sector = 360 / data.nGroups;
    const sortMode = st.sortIn || 'data';
    const shade = (it) => (it.k > 1 ? (it.rank / (it.k - 1)) * (+st.shadeTotal || 0) : 0);

    /* ---- 柱 ---- */
    data.groups.forEach((g, gi) => {
      const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
      const items = g.items.slice();
      if (sortMode === 'asc') items.sort((a, b) => a.value - b.value);
      if (sortMode === 'desc') items.sort((a, b) => b.value - a.value);
      const k = items.length;
      const slot = sector / k;
      const a0 = gi * sector;
      items.forEach((it, i) => {
        const gap = Math.max(0, +st.barGapDeg || 0) / 2;
        const s0 = a0 + i * slot + gap;
        const s1 = a0 + (i + 1) * slot - gap;
        if (s1 <= s0) return;
        const len = (it.value / g.max) * (rBar - rHole);
        const fill = mixWhite(color, shade(it));
        out.push('<path d="' + ringPath(s0, s1, rHole, rHole + Math.max(0.5, len))
          + '" fill="' + fill + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge || 0) + '">'
          + '<title>' + esc(it.name) + '：' + it.value + '（占 ' + esc(g.name) + ' 的 '
          + fmtPct(it.pct, 2) + '%）</title></path>');
        if (st.showBarName) {
          const am = (s0 + s1) / 2;
          const rr = rHole + Math.max(0.5, len) + st.barNameSize * 0.9;
          const p = pt(am, Math.min(rr, rBar + st.barNameSize * 1.6));
          let rot = am;
          if (rot > 90 && rot < 270) rot -= 180;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.barNameSize
            + '" fill="#4A5262" text-anchor="middle" transform="rotate(' + n2(rot) + ' ' + n2(p[0])
            + ' ' + n2(p[1]) + ')">' + esc(it.name) + '</text>');
        }
      });
    });

    /* ---- 外环（占比） ---- */
    data.groups.forEach((g, gi) => {
      const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
      const items = g.items.slice();
      if (sortMode === 'asc') items.sort((a, b) => a.value - b.value);
      if (sortMode === 'desc') items.sort((a, b) => b.value - a.value);
      const a0 = gi * sector;
      let acc = 0;
      items.forEach((it) => {
        const w = (it.value / g.sum) * sector;
        const gap = Math.max(0, +st.ringGapDeg || 0) / 2;
        const s0 = a0 + acc + gap;
        const s1 = a0 + acc + w - gap;
        acc += w;
        if (s1 <= s0) return;
        out.push('<path d="' + ringPath(s0, s1, rRing0, rRing1) + '" fill="' + mixWhite(color, shade(it))
          + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge || 0) + '"><title>'
          + esc(it.name) + '：' + fmtPct(it.pct, 2) + '%</title></path>');
        if (st.showPct) {
          const am = (s0 + s1) / 2;
          const p = pt(am, (rRing0 + rRing1) / 2 + st.pctSize * 0.34);
          let rot = am;
          if (rot > 90 && rot < 270) rot -= 180;
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.pctSize
            + '" fill="' + st.pctColor + '" text-anchor="middle" transform="rotate(' + n2(rot) + ' '
            + n2(p[0]) + ' ' + n2(p[1]) + ')">' + fmtPct(it.pct, st.pctDecimals) + '</text>');
        }
      });
    });

    /* ---- 每组起始角上的径向轴 ---- */
    if (st.showAxis) {
      data.groups.forEach((g, gi) => {
        const a = gi * sector;
        const p0 = pt(a, rHole);
        const p1 = pt(a, rBar);
        out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="'
          + n2(p1[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.3"/>');
        const unit = (rBar - rHole) / Math.max(1, g.axMax);
        for (let v = 1; v < g.axMax; v++) {
          const r = rHole + unit * v;
          const q = pt(a, r);
          const q2 = pt(a + 2.4, r);        /* 刻度朝扇区内侧（逆时针）挑出去 */
          out.push('<line x1="' + n2(q[0]) + '" y1="' + n2(q[1]) + '" x2="' + n2(q2[0]) + '" y2="'
            + n2(q2[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
          const q3 = pt(a + 5.2, r);
          out.push('<text x="' + n2(q3[0]) + '" y="' + n2(q3[1]) + '" font-size="' + st.axisSize
            + '" fill="' + st.axisColor + '" text-anchor="middle" dominant-baseline="middle">' + v + '</text>');
        }
      });
    }

    /* ---- 组名（沿半径写，落在柱区中段） ---- */
    if (st.showGroupName) {
      data.groups.forEach((g, gi) => {
        const color = (Array.isArray(st.colors) && st.colors[gi]) || pal.colors[gi % pal.colors.length];
        const am = gi * sector + sector / 2;
        const p = pt(am, R * (+st.groupNameR || 0.74));
        let rot = am;
        if (rot > 90 && rot < 270) rot -= 180;
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.groupNameSize
          + '" fill="' + darken(color, 0.18) + '" text-anchor="middle" font-weight="600"'
          + ' stroke="#FFFFFF" stroke-width="2.6" stroke-linejoin="round" paint-order="stroke"'
          + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')">'
          + esc(g.name) + '</text>');
      });
    }

    /* ---- 中心孔：白底 + 汇总 ---- */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rHole) + '" fill="#FFFFFF"/>');
    if (st.holeText) {
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy + 4) + '" font-size="' + Math.max(10, rHole * 0.34)
        + '" fill="#4A5262" text-anchor="middle">' + esc(st.holeText) + '</text>');
    }

    out.push('</svg>');
    data.rBar = rBar; data.rRing0 = rRing0; data.sector = sector;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,group,value,pct_in_group'];
    data.groups.forEach((g) => {
      g.items.forEach((it) => lines.push([it.name, g.name, it.value, it.pct.toFixed(2)].join(',')));
    });
    return lines.join('\n');
  }

  root.RING = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, mixWhite, darken };
})(typeof window !== 'undefined' ? window : this);
