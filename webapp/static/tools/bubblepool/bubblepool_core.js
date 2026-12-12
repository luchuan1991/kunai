/* 泡泡池图内核（bubble pool）
 *
 * 结构
 * ----
 * 没有坐标轴、没有柱子：所有泡泡按数值定大小（面积编码），一起挤进一个"池子"里。
 * 颜色区分分组，名称写在泡泡中央。可以理解为"把柱状图的柱子换成圆"。
 *
 * 口径
 * ----
 * 1. 半径 ∝ √值，**面积**才和数值成正比；直接按值取半径会把大值放大成好几倍。
 * 2. 排布用共享库 Pack2D：不重叠、但不保证数学最优；同一份数据每次结果一致。
 * 3. 泡泡之间可以留缝（gap）：先按放大后的半径排，再按原半径画，缝就出来了。
 * 4. 读数靠标签与悬停提示，别靠目测面积比 —— 人对面积的估读误差很大。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    platform: ['#F2B03C', '#EE7A7A', '#9C86D8', '#39CBBE', '#7FB069', '#E08B5F'],
    vivid: ['#F59E0B', '#EF4444', '#8B5CF6', '#14B8A6', '#22C55E', '#F97316'],
    muted: ['#D3A96A', '#C98B8B', '#A79CC4', '#8FBFA6', '#9DB58C', '#C7A08A'],
  };
  const PALETTE_NAMES = { platform: '复刻原图（黄 / 红 / 紫 / 青）', vivid: '鲜明', muted: '低饱和' };

  const DEFAULT_STYLE = {
    width: 720, height: 640,
    palette: 'platform',
    gap: 0.06,               /* 泡泡之间的缝（占半径比例） */
    strokeW: 0,
    labelMode: 'name',       /* name | value | both | none */
    labelSize: 10, labelColor: '#1a1a1a', labelBold: true, minLabelR: 11,
    legend: true, legendSize: 10, legendValue: true, legendTitle: '',
    pool: false, poolColor: '#f4f6fa',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    opacity: 1,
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    if (Math.abs(v) >= 10000) return (v / 1000).toFixed(1).replace(/\.0$/, '') + 'k';
    return String(Math.round(v * 100) / 100);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iG = find(/^(group|分组|组别|类别|categor)/i);
    let iN = find(/^(name|label|名称|标签|id|item)/i);
    let iV = find(/^(value|size|数值|值|count)/i);
    if (iG < 0) iG = 0;
    if (iN < 0) iN = 1;
    if (iV < 0) iV = 2;

    const items = [];
    const groups = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      const g = iG >= 0 ? String(r[iG] == null ? '' : r[iG]).trim() : '';
      if (g && groups.indexOf(g) < 0) groups.push(g);
      items.push({
        g: g, name: String(r[iN] == null ? '' : r[iN]).trim() || String(r[iV]),
        v: parseFloat(r[iV]),
      });
    }
    if (!items.length) throw new Error('没有可用的数值行');
    const vs = items.map((o) => o.v);
    return {
      items: items, groups: groups, n: items.length, skipped: skipped,
      vmin: Math.min.apply(null, vs), vmax: Math.max.apply(null, vs),
      total: vs.reduce((a, b) => a + b, 0),
      head: head,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(360, +st.width || 720), H = Math.max(320, +st.height || 640);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.platform;
    const hasGroup = data.groups.length > 0;
    const colorOf = (g) => pal[Math.max(0, data.groups.indexOf(g)) % pal.length] || pal[0];

    /* 相对半径：最大值归一，排完再统一缩放到画布 */
    const vmax = data.vmax || 1;
    const gap = Math.max(0, Math.min(0.5, st.gap == null ? 0.06 : +st.gap));
    const nodes = data.items.map((it) => ({
      rec: it,
      r: Math.sqrt(Math.max(0, it.v) / vmax),
    }));
    /* 排布用放大半径，绘制用原半径 —— 缝就出来了 */
    const shells = nodes.map((n) => ({ r: n.r * (1 + gap), node: n }));
    const packed = Pack2D.pack(shells);
    packed.items.forEach((it) => { it.node.x = it.x; it.node.y = it.y; });

    const legendW = (st.legend !== false && hasGroup) ? 116 : 16;
    const avail = Math.min(W - legendW - 30, H - (st.title ? 66 : 34)) / 2;
    const k = avail / (packed.radius || 1);
    const cx = (W - legendW) / 2, cy = H / 2 + (st.title ? 10 : 0);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    if (st.pool) {
      out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(packed.radius * k + 6)
        + '" fill="' + esc(st.poolColor || '#f4f6fa') + '"/>');
    }

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const sw = Math.max(0, +st.strokeW || 0);
    const mode = st.labelMode || 'name';

    nodes.forEach((n) => {
      const X = cx + n.x * k, Y = cy + n.y * k, R = n.r * k;
      const col = colorOf(n.rec.g);
      out.push('<circle cx="' + r2(X) + '" cy="' + r2(Y) + '" r="' + r2(R)
        + '" fill="' + esc(col) + '" fill-opacity="' + op + '"'
        + (sw > 0 ? ' stroke="#ffffff" stroke-width="' + sw + '"' : '')
        + '><title>' + esc((n.rec.g ? n.rec.g + ' · ' : '') + n.rec.name + ' · ' + n.rec.v)
        + '</title></circle>');
      if (mode === 'none' || R < (+st.minLabelR || 11)) return;
      const txt = mode === 'value' ? fmtNum(n.rec.v)
        : mode === 'both' ? (n.rec.name + ' ' + fmtNum(n.rec.v)) : n.rec.name;
      const fs = Math.max(5, Math.min(+st.labelSize || 10, R * 0.85));
      const estW = txt.length * fs * (/[\u4e00-\u9fa5]/.test(txt) ? 1.0 : 0.6) * (st.labelBold ? 1.08 : 1);
      if (2 * R < estW + 7) return;
      out.push(T(X, Y + fs * 0.35, txt, {
        size: fs, font: font, fill: st.labelColor || '#1a1a1a',
        anchor: 'middle', weight: st.labelBold ? '700' : '400',
      }));
    });

    if (st.legend !== false && hasGroup) {
      const lx = W - legendW + 14;
      let ly = Math.max(64, cy - (data.groups.length * 22) / 2);
      const fs = +st.legendSize || 10;
      if (st.legendTitle) {
        out.push(T(lx, ly - 16, st.legendTitle, { size: fs - 0.5, font: font, fill: '#8b94a5' }));
      }
      data.groups.forEach((g) => {
        const tot = data.items.filter((o) => o.g === g).reduce((s, o) => s + o.v, 0);
        out.push('<circle cx="' + (lx + 5) + '" cy="' + r2(ly - 3.4) + '" r="5.5" fill="'
          + esc(colorOf(g)) + '"/>');
        out.push(T(lx + 16, ly, g, { size: fs, font: font, fill: '#3a4252' }));
        if (st.legendValue !== false) {
          out.push(T(lx + 16, ly + fs * 1.05, fmtNum(tot), {
            size: fs - 1.5, font: font, fill: '#98a2b3',
          }));
          ly += fs * 2.4;
        } else {
          ly += fs * 2;
        }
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
    const out = [['group', 'name', 'value'].join(',')];
    data.items.forEach((o) => out.push([o.g, o.name, o.v].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.BPO = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
