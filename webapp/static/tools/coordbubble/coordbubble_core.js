/* 坐标气泡图内核（labelled bubble scatter）
 *
 * 输入：一张普通表格，列到角色的映射由外部给（哪列当 X、哪列当 Y、哪列当标签/大小/分组）。
 * 位置看 X/Y，面积看大小列，颜色看分组列，标签写在气泡上方。
 *
 * 口径
 * ----
 * 1. 半径按 √值 映射（面积编码），不是按值线性 —— 面积才是可比的视觉量。
 * 2. 标签默认写成「名称(大小)」，大小被写进标签，读者不必靠目测估面积。
 * 3. 不分组时（分组列 = 无）全部同色，图例自动隐藏。
 * 4. 轴范围默认含 0（数据最小值远小于最大值时），否则气泡贴边看不出量级。
 * 5. 气泡之间不做避让：重叠就是重叠，说明页写明 —— 硬挤开会伪造位置。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    platform: ['#C026D3', '#76C79C', '#95D923', '#4A90D9', '#E8843C', '#E0576B'],
    vivid: ['#7C3AED', '#10B981', '#84CC16', '#2563EB', '#F59E0B', '#EF4444'],
    muted: ['#9B7BA6', '#8FBFA6', '#B4C97A', '#7FA3C4', '#D3A375', '#C98B8B'],
  };
  const PALETTE_NAMES = { platform: '复刻原图（紫 / 青 / 黄绿）', vivid: '鲜明', muted: '低饱和' };

  const DEFAULT_STYLE = {
    width: 860, height: 560,
    palette: 'platform', single: '#C026D3',
    rMin: 6, rMax: 30, opacity: 0.95,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    xlab: '', ylab: '', labelSize: 10, tickCount: 6,
    grid: true, gridColor: '#eef0f5', axisColor: '#c9ced8',
    labelMode: 'name_value',   /* name | name_value | value | none */
    labelSize2: 9, labelColor: '#3a4252', labelGap: 6,
    legend: true, legendSize: 10, legendTitle: '',
    cleanZero: true,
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
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 6);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  /* 千分位：坐标轴用 10,000 这种写法，和平台一致 */
  function fmtNum(v, step) {
    if (Math.abs(v) < 1e-9) return '0';
    if (Math.abs(v) >= 1000 && step >= 1) {
      const s = String(Math.round(v));
      return s.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    return v.toFixed(dec);
  }
  function shortNum(v) {
    const a = Math.abs(v);
    if (a >= 1e8) return (v / 1e8).toFixed(1).replace(/\.0$/, '') + '亿';
    if (a >= 1e4) return (v / 1e4).toFixed(1).replace(/\.0$/, '') + '万';
    return String(Math.round(v * 100) / 100);
  }

  /* ---------------- 解析：按列映射取数 ---------------- */
  function parseTable(rows, map) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const m = map || {};
    const iX = m.x == null ? 0 : m.x;
    const iY = m.y == null ? 1 : m.y;
    const iL = m.label == null ? -1 : m.label;
    const iS = m.size == null ? -1 : m.size;
    const iG = m.group == null ? -1 : m.group;

    const pts = [];
    const groups = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iX]) || !isNum(r[iY])) { skipped++; continue; }
      const g = iG >= 0 ? String(r[iG] == null ? '' : r[iG]).trim() : '';
      if (g && groups.indexOf(g) < 0) groups.push(g);
      pts.push({
        x: parseFloat(r[iX]), y: parseFloat(r[iY]),
        label: iL >= 0 ? String(r[iL] == null ? '' : r[iL]).trim() : '',
        size: iS >= 0 && isNum(r[iS]) ? parseFloat(r[iS]) : null,
        g: g,
      });
    }
    if (!pts.length) throw new Error('没有可用的 X / Y 数值行');
    const rng = (k) => {
      let lo = Infinity, hi = -Infinity;
      pts.forEach((p) => { if (p[k] != null) { lo = Math.min(lo, p[k]); hi = Math.max(hi, p[k]); } });
      return [lo, hi];
    };
    const [xmin, xmax] = rng('x'), [ymin, ymax] = rng('y');
    const [smin, smax] = pts.some((p) => p.size != null) ? rng('size') : [0, 1];
    return {
      pts: pts, groups: groups, n: pts.length, skipped: skipped,
      xmin: xmin, xmax: xmax, ymin: ymin, ymax: ymax, smin: smin, smax: smax,
      head: head, hasSize: pts.some((p) => p.size != null),
      labs: [head[iX] || 'X', head[iY] || 'Y'],
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 860), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.platform;
    const hasGroup = data.groups.length > 0;
    const colorOf = (g) => (!hasGroup ? (st.single || '#C026D3')
      : pal[Math.max(0, data.groups.indexOf(g)) % pal.length]);

    const ml = 62, mb = 52, mt = st.title ? 42 : 24;
    const legendW = (st.legend !== false && hasGroup) ? 116 : 18;
    const L = ml, R = W - legendW, Tp = mt, Bt = H - mb;

    /* 轴范围：最小值为正但远小于最大值时从 0 起，和平台一致 */
    let x0 = data.xmin, x1 = data.xmax, y0 = data.ymin, y1 = data.ymax;
    if (st.cleanZero !== false) {
      if (x0 > 0 && x0 < (x1 - x0) * 0.45) x0 = 0;
      if (y0 > 0 && y0 < (y1 - y0) * 0.45) y0 = 0;
    }
    const xpad = (x1 - x0) * 0.06 || 1, ypad = (y1 - y0) * 0.08 || 1;
    x1 += xpad; y1 += ypad;

    const X = (v) => L + (v - x0) / ((x1 - x0) || 1) * (R - L);
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const xt = ticksOf(x0, x1, +st.tickCount || 6);
    const yt = ticksOf(y0, y1, +st.tickCount || 6);
    const ls = +st.labelSize || 10;

    /* 网格：只画横向 */
    if (st.grid !== false) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + Y(v).toFixed(1) + '" x2="' + R + '" y2="' + Y(v).toFixed(1)
          + '" stroke="' + esc(st.gridColor || '#eef0f5') + '" stroke-width="1"/>');
      });
    }

    /* 轴 */
    const axCol = st.axisColor || '#c9ced8';
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt + '" stroke="' + esc(axCol) + '" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt + '" stroke="' + esc(axCol) + '" stroke-width="1"/>');
    yt.ticks.forEach((v) => {
      out.push(T(L - 8, Y(v) + ls * 0.35, fmtNum(v, yt.step), {
        size: ls, font: font, fill: '#4a5262', anchor: 'end',
      }));
    });
    xt.ticks.forEach((v, i) => {
      /* 左下角原点已经由 y 轴的 0 交代过，x 轴再来一个 0 就是重复 */
      if (i === 0 && Math.abs(v) < 1e-9 && Math.abs(y0) < 1e-9) return;
      out.push(T(X(v), Bt + ls * 1.9, fmtNum(v, xt.step), {
        size: ls, font: font, fill: '#4a5262', anchor: 'middle',
      }));
    });
    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: ls + 0.5, font: font, fill: '#3a4252', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="15" y="' + ((Tp + Bt) / 2).toFixed(1) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ls + 0.5) + '" fill="#3a4252" text-anchor="middle" transform="rotate(-90 15 '
        + ((Tp + Bt) / 2).toFixed(1) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 气泡 */
    const smin = data.hasSize ? data.smin : 0;
    const smax = data.hasSize ? data.smax : 1;
    const sspan = (smax - smin) || 1;
    const rOf = (p) => {
      if (p.size == null) return (+st.rMin + +st.rMax) / 2;
      const f = Math.sqrt(Math.max(0, (p.size - smin) / sspan));
      return (+st.rMin || 6) + f * ((+st.rMax || 30) - (+st.rMin || 6));
    };
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 0.95 : +st.opacity));
    const mode = st.labelMode || 'name_value';
    const model = st.labelColor || '#3a4252';

    /* 先画气泡，再统一画标签，避免标签被后画的气泡压住 */
    const bubbles = [];
    data.pts.forEach((p) => {
      const r = rOf(p);
      const cx = X(p.x), cy = Y(p.y);
      bubbles.push({ p: p, r: r, cx: cx, cy: cy, col: colorOf(p.g) });
      out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + r.toFixed(2)
        + '" fill="' + esc(colorOf(p.g)) + '" fill-opacity="' + op + '">'
        + '<title>' + esc((p.label ? p.label + ' · ' : '') + data.labs[0] + '=' + p.x
          + ' · ' + data.labs[1] + '=' + p.y + (p.size != null ? ' · 大小=' + p.size : '')) + '</title></circle>');
    });
    if (mode !== 'none') {
      const fs = +st.labelSize2 || 9;
      const gap = +st.labelGap || 6;
      const tw = (txt) => txt.length * fs * (/[\u4e00-\u9fa5]/.test(txt) ? 1.0 : 0.55);
      const boxes = [];   /* 已占用的矩形：气泡 + 已放的标签 */
      bubbles.forEach((b) => boxes.push({ x0: b.cx - b.r, y0: b.cy - b.r, x1: b.cx + b.r, y1: b.cy + b.r }));
      const placed = [];
      const hit = (r) => boxes.some((o) => r.x0 < o.x1 && r.x1 > o.x0 && r.y0 < o.y1 && r.y1 > o.y0);

      /* 大球先占位：它周围空间最紧张，也最该优先读清楚 */
      const order = bubbles.slice().sort((a, b) => b.r - a.r);
      order.forEach((b) => {
        let txt = '';
        if (mode === 'name') txt = b.p.label;
        else if (mode === 'value') txt = b.p.size != null ? shortNum(b.p.size) : '';
        else txt = b.p.label + (b.p.size != null ? '(' + shortNum(b.p.size) + ')' : '');
        if (!txt) return;
        const w = tw(txt), h = fs * 1.05;
        const cands = [
          { x: b.cx, y: b.cy - b.r - gap, anchor: 'middle' },                    /* 上 */
          { x: b.cx, y: b.cy + b.r + gap + h, anchor: 'middle' },                /* 下 */
          { x: b.cx + b.r + 5, y: b.cy + h * 0.35, anchor: 'start' },            /* 右 */
          { x: b.cx - b.r - 5, y: b.cy + h * 0.35, anchor: 'end' },              /* 左 */
        ];
        let use = cands[0];
        for (const c of cands) {
          const x0 = c.anchor === 'middle' ? c.x - w / 2 : (c.anchor === 'start' ? c.x : c.x - w);
          const box = { x0: x0, y0: c.y - h, x1: x0 + w, y1: c.y + 2 };
          if (!hit(box)) { use = c; boxes.push(box); placed.push({ c: c, txt: txt }); return; }
        }
        /* 四个位置都挤：仍放上方，但不再参与避让 */
        const x0 = use.x - w / 2;
        boxes.push({ x0: x0, y0: use.y - h, x1: x0 + w, y1: use.y + 2 });
        placed.push({ c: use, txt: txt });
      });
      placed.forEach((it) => {
        out.push(T(it.c.x, it.c.y, it.txt, {
          size: fs, font: font, fill: model, anchor: it.c.anchor,
        }));
      });
    }

    /* 图例 */
    if (st.legend !== false && hasGroup) {
      const lx = R + 20;
      let ly = (Tp + Bt) / 2 - (data.groups.length * 20) / 2 + 12;
      const fs = +st.legendSize || 10;
      if (st.legendTitle) {
        out.push(T(lx, ly - 16, st.legendTitle, { size: fs - 0.5, font: font, fill: '#8b94a5' }));
      }
      data.groups.forEach((g) => {
        out.push('<circle cx="' + (lx + 5) + '" cy="' + (ly - 3.4) + '" r="5.5" fill="'
          + esc(colorOf(g)) + '" fill-opacity="' + op + '"/>');
        out.push(T(lx + 16, ly, g, { size: fs, font: font, fill: '#3a4252' }));
        ly += fs * 2;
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
    const out = [['x', 'y', 'label', 'size', 'group'].join(',')];
    data.pts.forEach((p) => out.push([p.x, p.y, p.label, p.size == null ? '' : p.size, p.g].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.CBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseTable: parseTable, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
