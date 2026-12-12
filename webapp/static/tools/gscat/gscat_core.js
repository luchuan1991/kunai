/* 分组散点图内核（Grouped scatter，组别着色 + 组区域框）
 *
 * 输入：4 列 —— 名称、X、Y、分组
 *   每行一个物质（如 OTU），颜色代表分组；每个分组再画一个虚线矩形区域，
 *   把该组点覆盖的范围框出来，组名标在框内左上角。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底、无网格、只有左/下两条细轴；坐标轴范围取数据上下取整、刻度 5 等分；
 *   点按组着色，区域为组包围盒外扩「留白」，虚线灰边 + 组色浅填充；
 *   图例为方形色块竖排（默认在画布右侧图内）。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  /* 默认调色板：前五个取自原卡片（Firmicutes / Proteobacteria / Host unknown /
   * Bacteroidetes / Actinobacteria 的实测色），后面为同明度的 Nature 常用色 */
  const PALETTE = [
    '#d6a276', '#9e2cb1', '#7982d8', '#f1cac7', '#91bcb6',
    '#c7534e', '#6a9a54', '#b0893f', '#5f8fb8', '#a86ba8',
    '#3f8f8a', '#c2a5d6',
  ];

  const DEFAULT_STYLE = {
    width: 720, height: 540,
    /* 底色与字 */
    font: 'Times', baseSize: 10, labelBold: false,
    title: '', titleOn: true, titleSize: 14, titleColor: '#1c2230', titleBold: false,
    /* 点 */
    ptSize: 5, alpha: 0.85, strokeW: 0, strokeColor: '#ffffff',
    /* 区域 */
    regionOn: true, regionPad: 1.5, regionLabelOn: true, regionDash: 'dashed',
    regionAlpha: 0.16, regionEdge: '#9e9e9e', regionEdgeW: 1,
    /* 轴 */
    xTitle: 'x', yTitle: 'y', axisTitleSize: 10, tickOn: true, arrowY: false,
    xMin: null, xMax: null, yMin: null, yMax: null, tickN: 5,
    /* 图例 */
    legendOn: true, legendPos: 'out', legendSize: 9, legendTitle: '',
    /* 颜色 */
    colors: {},
    axisColor: '#333333', textColor: '#1a1a1a', bg: '#ffffff',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Times' || f === 'Times New Roman') {
      return '"Times New Roman", "Nimbus Roman", "Songti SC", "SimSun", serif';
    }
    if (f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    return '"' + f + '", "Times New Roman", serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.style ? ' font-style="' + o.style + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  /* 刻度文字：最多两位小数，去掉无意义的尾零 */
  function fmt(v) {
    let s = (Math.round(v * 1e6) / 1e6).toFixed(2);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }
  function lighten(hex, k) {
    const h = String(hex).replace('#', '');
    const c = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
    const out = c.map((v) => Math.round(v + (255 - v) * k));
    return '#' + out.map((v) => v.toString(16).padStart(2, '0')).join('');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length);
    if (!body.length) throw new Error('没有数据');

    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[1]) != null && num(r[2]) != null).length;
    const hasHead = body.length > 1 && (num(h[1]) == null || num(h[2]) == null) && nNum >= 3;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const pts = [];
    let skipped = 0;
    body.forEach((r, i) => {
      const x = num(r[1]), y = num(r[2]);
      const g = r[3] == null || String(r[3]).trim() === '' ? '未分组' : String(r[3]).trim();
      if (x == null || y == null) { skipped++; return; }
      pts.push({ name: r[0] != null ? String(r[0]) : '#' + (i + 1), x: x, y: y, g: g });
    });
    if (!pts.length) throw new Error('没有可用的 X/Y 数值对');
    if (pts.length < 2) throw new Error('至少需要 2 个点');

    /* 分组按首次出现排序（与原卡片的图例顺序一致） */
    const groups = [];
    const byName = {};
    pts.forEach((p) => {
      if (!byName[p.g]) {
        const o = { name: p.g, pts: [], i: groups.length };
        byName[p.g] = o;
        groups.push(o);
      }
      byName[p.g].pts.push(p);
    });
    groups.forEach((g, i) => {
      const xs = g.pts.map((p) => p.x), ys = g.pts.map((p) => p.y);
      g.x0 = Math.min.apply(null, xs); g.x1 = Math.max.apply(null, xs);
      g.y0 = Math.min.apply(null, ys); g.y1 = Math.max.apply(null, ys);
      g.n = g.pts.length;
    });

    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    return {
      pts: pts, groups: groups, n: pts.length, head: head, skipped: skipped,
      xMin: Math.min.apply(null, xs), xMax: Math.max.apply(null, xs),
      yMin: Math.min.apply(null, ys), yMax: Math.max.apply(null, ys),
    };
  }

  /* 组色：优先用用户指定的颜色，其次按出现顺序取调色板 */
  function colorOf(g, i, style) {
    const over = (style && style.colors) || {};
    if (over[g] && /^#[0-9a-fA-F]{6}$/.test(over[g])) return over[g];
    return PALETTE[i % PALETTE.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +s.width || 720);
    const H = Math.max(300, +s.height || 540);
    const fs = +s.baseSize || 10;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();

    /* 轴范围：手动优先，否则数据上下取整 */
    const fx0 = num(s.xMin), fx1 = num(s.xMax), fy0 = num(s.yMin), fy1 = num(s.yMax);
    const x0 = fx0 != null ? fx0 : Math.floor(d.xMin);
    const x1 = fx1 != null ? fx1 : Math.ceil(d.xMax);
    const y0 = fy0 != null ? fy0 : Math.floor(d.yMin);
    const y1 = fy1 != null ? fy1 : Math.ceil(d.yMax);
    const dx = (x1 - x0) || 1, dy = (y1 - y0) || 1;

    const mt = showTitle ? 18 + (+s.titleSize || 14) : 16;
    const ml = 46, mr = 24;
    const lgW = s.legendOn && s.legendPos === 'out' ? 132 : 0;
    const mb = 26 + fs + (s.xTitle ? 14 : 0);
    const pw = W - ml - mr - lgW, ph = H - mt - mb;
    if (pw < 60 || ph < 60) throw new Error('画布太小，调大宽或高');

    const X = (v) => ml + (v - x0) / dx * pw;
    const Y = (v) => mt + ph - (v - y0) / dy * ph;
    const nTick = Math.max(2, Math.round(+s.tickN || 5));

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + pw / 2, 18, esc(s.title), {
        size: +s.titleSize || 14, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    const ac = esc(s.axisColor);

    /* 区域：先画填充 + 虚线边框，再标签，最后点压在上面 */
    const padX = dx * (+s.regionPad || 0) / 100;
    const padY = dy * (+s.regionPad || 0) / 100;
    if (s.regionOn) {
      d.groups.forEach((g, i) => {
        const c = colorOf(g.name, i, s);
        const rx = X(Math.max(x0, g.x0 - padX)), rx2 = X(Math.min(x1, g.x1 + padX));
        const ry = Y(Math.min(y1, g.y1 + padY)), ry2 = Y(Math.max(y0, g.y0 - padY));
        out.push('<rect x="' + rx.toFixed(1) + '" y="' + ry.toFixed(1) + '" width="'
          + Math.max(1, rx2 - rx).toFixed(1) + '" height="' + Math.max(1, ry2 - ry).toFixed(1)
          + '" fill="' + esc(c) + '" fill-opacity="' + (Math.max(0, +s.regionAlpha || 0)).toFixed(2)
          + '" stroke="' + esc(s.regionEdge) + '" stroke-width="' + (+s.regionEdgeW || 1)
          + '"' + (s.regionDash === 'none' ? '' : ' stroke-dasharray="4 4"') + '/>');
      });
      if (s.regionLabelOn) {
        d.groups.forEach((g, i) => {
          const c = colorOf(g.name, i, s);
          const rx = X(Math.max(x0, g.x0 - padX)) + 4;
          const ry = Y(Math.min(y1, g.y1 + padY)) + (+s.legendSize || 9) + 3;
          out.push(T(rx, ry, esc(g.name), {
            size: +s.legendSize || 9, fill: c, anchor: 'start', font: s.font,
          }));
        });
      }
    }

    /* 轴 */
    out.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (mt + ph) + '" stroke="' + ac + '" stroke-width="1"/>');
    out.push('<line x1="' + ml + '" y1="' + (mt + ph) + '" x2="' + (ml + pw) + '" y2="' + (mt + ph) + '" stroke="' + ac + '" stroke-width="1"/>');
    if (s.arrowY) {
      out.push('<path d="M' + (ml - 4) + ' ' + (mt + 7) + ' L' + ml + ' ' + mt + ' L' + (ml + 4) + ' ' + (mt + 7)
        + ' Z" fill="' + ac + '"/>');
    }

    /* 刻度：把范围 nTick 等分 */
    const tw = s.labelBold ? '700' : '';
    for (let i = 0; i < nTick; i++) {
      const xv = x0 + dx * i / (nTick - 1);
      const px = X(xv);
      if (s.tickOn) {
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + (mt + ph) + '" x2="' + px.toFixed(1) + '" y2="'
          + (mt + ph + 5) + '" stroke="' + ac + '" stroke-width="1"/>');
      }
      out.push(T(px, mt + ph + 6 + fs, fmt(xv), {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font, weight: tw,
      }));

      const yv = y0 + dy * i / (nTick - 1);
      const py = Y(yv);
      if (s.tickOn) {
        out.push('<line x1="' + (ml - 5) + '" y1="' + py.toFixed(1) + '" x2="' + ml + '" y2="' + py.toFixed(1)
          + '" stroke="' + ac + '" stroke-width="1"/>');
      }
      out.push(T(ml - 8, py + fs * 0.35, fmt(yv), {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font, weight: tw,
      }));
    }

    /* 点 */
    const r = Math.max(1, +s.ptSize || 5);
    const sw = Math.max(0, +s.strokeW || 0);
    const sop = Math.max(0.1, Math.min(1, +s.alpha || 1));
    d.groups.forEach((g, i) => {
      const c = esc(colorOf(g.name, i, s));
      g.pts.forEach((p) => {
        out.push('<circle cx="' + X(p.x).toFixed(1) + '" cy="' + Y(p.y).toFixed(1) + '" r="' + r.toFixed(2)
          + '" fill="' + c + '" fill-opacity="' + sop + '"'
          + (sw > 0 ? ' stroke="' + esc(s.strokeColor) + '" stroke-width="' + sw + '"' : '') + '/>');
      });
    });

    /* 图例：方形色块竖排 */
    if (s.legendOn) {
      const lfs = +s.legendSize || 9;
      const rowH = lfs * 1.75;
      const box = Math.max(7, lfs * 1.15);
      const hgt = d.groups.length * rowH;
      const out_ = s.legendPos === 'out';
      const bx = out_ ? ml + pw + 18 : ml + pw * 0.68;
      const by = out_ ? mt + 6 : mt + ph / 2 - hgt / 2;
      d.groups.forEach((g, i) => {
        const cy = by + i * rowH;
        out.push('<rect x="' + bx.toFixed(1) + '" y="' + cy.toFixed(1) + '" width="' + box.toFixed(1)
          + '" height="' + box.toFixed(1) + '" fill="' + esc(colorOf(g.name, i, s)) + '"/>');
        out.push(T(bx + box + 5, cy + box * 0.86, esc(g.name), {
          size: lfs, fill: s.textColor, anchor: 'start', font: s.font,
        }));
      });
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(ml + pw / 2, H - 5, esc(s.xTitle), {
        size: +s.axisTitleSize || 10, fill: s.textColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cx = 12, cy = mt + ph / 2;
      out.push(T(cx, cy, esc(s.yTitle), {
        size: +s.axisTitleSize || 10, fill: s.textColor, anchor: 'middle', font: s.font, rotate: -90,
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const rows = [['Name', 'X', 'Y', 'Group', 'Color']];
    const idx = {};
    d.groups.forEach((g, i) => { idx[g.name] = colorOf(g.name, i, style || {}); });
    d.pts.forEach((p) => rows.push([p.name, p.x, p.y, p.g, idx[p.g]]));
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.GSC = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    colorOf: colorOf,
    render: render,
    toCsv: toCsv,
    lighten: lighten,
  };
})(typeof window !== 'undefined' ? window : globalThis);
