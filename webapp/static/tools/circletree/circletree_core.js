/* 圆形树图内核（circular tree / two-level circle packing）
 *
 * 结构
 * ----
 * 三列 group / name / value：同一 group 的叶圆按 √value 定半径、塞进该组的父圆里，
 * 父圆再按同样的方式排布到画布上。一层分组、一层叶子，就是"圆里装小圆"。
 *
 * 口径
 * ----
 * 1. 叶圆半径 ∝ √value（面积编码），父圆半径由子圆包络撑出，不是简单相加。
 * 2. 父圆只表示"这组占了多大地方"，面积里含空隙，**不能拿父圆面积反推合计值**；
 *    合计要看图例或悬停提示。
 * 3. 同组叶片同色（饱和色），父圆用同色系浅色调，视觉上"一组一团"。
 * 4. 排布用共享库 Pack2D：不重叠，但不保证最优；同一份数据每次结果一致。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    platform: ['#F2B03C', '#EE7A7A', '#9C86D8', '#39CBBE', '#7FB069', '#E08B5F'],
    vivid: ['#F59E0B', '#14B8A6', '#EF4444', '#8B5CF6', '#22C55E', '#F97316'],
    muted: ['#D3A96A', '#8FBFA6', '#C98B8B', '#A79CC4', '#9DB58C', '#C7A08A'],
  };
  const PALETTE_NAMES = { platform: '复刻原图（黄 / 青 / 红 / 紫）', vivid: '鲜明', muted: '低饱和' };

  const DEFAULT_STYLE = {
    width: 720, height: 640,
    palette: 'platform',
    pad: 0.05,              /* 父圆相对叶圆包络的余量 */
    groupGap: 0.06,         /* 组与组之间的空隙（占组半径比例） */
    leafStroke: 1,          /* 叶圆描边粗细 */
    tint: 0.62,             /* 父圆比叶色浅多少（0=同色，1=全白） */
    opacity: 1,
    labelMode: 'name',      /* name | value | both | none */
    labelSize: 9.5, labelColor: '#1a1a1a', labelBold: true,
    minLabelR: 11,
    legend: true, legendSize: 10, legendValue: true,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    showGroupName: false, groupNameSize: 10,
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
  function hex2rgb(h) {
    const s = String(h || '#888888').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function mix(hex, target, k) {
    const a = hex2rgb(hex), b = hex2rgb(target);
    return rgb2hex(a.map((v, i) => v + (b[i] - v) * k));
  }
  const lighten = (hex, k) => mix(hex, '#ffffff', k);
  const darken = (hex, k) => mix(hex, '#000000', k);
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

    const recs = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      recs.push({
        g: String(r[iG] == null ? '' : r[iG]).trim() || '未分组',
        name: String(r[iN] == null ? '' : r[iN]).trim() || String(r[iV]),
        v: parseFloat(r[iV]),
      });
    }
    if (!recs.length) throw new Error('没有可用的数值行');

    const groups = [];
    const byGroup = {};
    recs.forEach((r) => {
      if (groups.indexOf(r.g) < 0) { groups.push(r.g); byGroup[r.g] = []; }
      byGroup[r.g].push(r);
    });
    const totals = {};
    groups.forEach((g) => { totals[g] = byGroup[g].reduce((s, r) => s + r.v, 0); });

    return {
      recs: recs, groups: groups, byGroup: byGroup, totals: totals,
      n: recs.length, skipped: skipped,
      vmin: Math.min.apply(null, recs.map((r) => r.v)),
      vmax: Math.max.apply(null, recs.map((r) => r.v)),
      labs: [head[iG] || 'group', head[iN] || 'name', head[iV] || 'value'],
    };
  }

  /* ---------------- 布局：叶 → 组 → 画布 ---------------- */
  function layout(data, st) {
    const vmin = data.vmin;
    const vmax = data.vmax;
    const span = (vmax - vmin) || 1;
    const rOf = (v) => 6 + Math.sqrt(Math.max(0, (v - vmin) / span)) * 14;   /* 相对半径 */

    const nodes = data.groups.map((g) => {
      const leaves = data.byGroup[g].map((r) => ({ r: rOf(r.v), rec: r }));
      const packed = Pack2D.pack(leaves);
      const pad = 1 + Math.max(0, Math.min(0.4, st.pad == null ? 0.05 : +st.pad));
      return {
        name: g, items: packed.items, r: packed.radius * pad,
        total: data.totals[g], count: leaves.length,
      };
    });

    /* 组圆之间再排一次；组间距用额外的空气圈近似 */
    const gapK = Math.max(0, Math.min(0.4, st.groupGap == null ? 0.06 : +st.groupGap));
    const shells = nodes.map((n) => ({ r: n.r * (1 + gapK), node: n }));
    const gp = Pack2D.pack(shells);
    gp.items.forEach((it) => { it.node.x = it.x; it.node.y = it.y; });
    nodes.forEach((n) => { if (n.x == null) { n.x = 0; n.y = 0; } });
    return { nodes: nodes, radius: gp.radius };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(380, +st.width || 720), H = Math.max(340, +st.height || 640);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.platform;
    const lay = layout(data, st);

    const legendW = st.legend === false ? 14 : 118;
    const avail = Math.min(W - legendW - 24, H - (st.title ? 62 : 30)) / 2;
    const k = avail / (lay.radius || 1);
    const cx = (W - legendW) / 2, cy = H / 2 + (st.title ? 8 : 0);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const tint = Math.max(0, Math.min(1, st.tint == null ? 0.62 : +st.tint));
    const lsw = Math.max(0, +st.leafStroke || 0);
    const mode = st.labelMode || 'name';
    const baseColor = (i) => pal[i % pal.length];

    lay.nodes.forEach((node, gi) => {
      const base = baseColor(gi);
      const gx = cx + node.x * k, gy = cy + node.y * k;
      const gr = node.r * k;

      out.push('<circle cx="' + r2(gx) + '" cy="' + r2(gy) + '" r="' + r2(gr)
        + '" fill="' + esc(lighten(base, tint)) + '" fill-opacity="' + op + '">'
        + '<title>' + esc(node.name + '：' + node.count + ' 项，合计 ' + Math.round(node.total * 100) / 100)
        + '</title></circle>');

      if (st.showGroupName) {
        out.push(T(gx, gy - gr + (+st.groupNameSize || 10) * 1.4, node.name, {
          size: +st.groupNameSize || 10, font: font, fill: darken(base, 0.35),
          anchor: 'middle', weight: '700',
        }));
      }

      node.items.forEach((it) => {
        const lx = gx + it.x * k, ly = gy + it.y * k, lr = it.r * k;
        out.push('<circle cx="' + r2(lx) + '" cy="' + r2(ly) + '" r="' + r2(lr)
          + '" fill="' + esc(lighten(base, 0.06)) + '" fill-opacity="' + op + '"'
          + (lsw > 0 ? ' stroke="' + esc(darken(base, 0.12)) + '" stroke-width="' + lsw + '"' : '')
          + '><title>' + esc(it.rec.name + ' · ' + it.rec.v) + '</title></circle>');

        if (mode === 'none' || lr < (+st.minLabelR || 10)) return;
        const txt = mode === 'value' ? fmtNum(it.rec.v)
          : mode === 'both' ? (it.rec.name + ' ' + fmtNum(it.rec.v)) : it.rec.name;
        /* 字号跟着叶子大小收，但不超过设定值 */
        const fs = Math.max(5, Math.min(+st.labelSize || 9.5, lr * 0.85));
        /* 粗体比常规宽约 8%，估算时一并算进去，免得字尾巴探出圆外 */
        const estW = txt.length * fs * (/[\u4e00-\u9fa5]/.test(txt) ? 1.0 : 0.6) * (st.labelBold ? 1.08 : 1);
        if (2 * lr < estW + 7) return;
        out.push(T(lx, ly + fs * 0.35, txt, {
          size: fs, font: font, fill: st.labelColor || '#1a1a1a',
          anchor: 'middle', weight: st.labelBold ? '700' : '400',
        }));
      });
    });

    /* 图例 */
    if (st.legend !== false) {
      const lx = W - legendW + 14;
      let ly = Math.max(64, cy - (lay.nodes.length * 22) / 2);
      const fs = +st.legendSize || 10;
      lay.nodes.forEach((node, gi) => {
        out.push('<circle cx="' + (lx + 5) + '" cy="' + r2(ly - 3.4) + '" r="5.5" fill="'
          + esc(baseColor(gi)) + '"/>');
        out.push(T(lx + 16, ly, node.name, { size: fs, font: font, fill: '#3a4252' }));
        if (st.legendValue !== false) {
          out.push(T(lx + 16, ly + fs * 1.05, fmtNum(node.total), {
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
    data.recs.forEach((r) => out.push([r.g, r.name, r.v].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.CTC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
