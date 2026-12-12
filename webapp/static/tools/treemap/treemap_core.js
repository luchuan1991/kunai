/* 矩形树图内核（rectangular treemap）
 *
 * 形态（对齐平台卡片）：
 *   两级：先按分组切大块，再在每个分组里切子块；面积严格正比于数值；
 *   子块与分组同色、白色细线分隔；分组标签在左上角（A: 7），子块标签居中（a2: 2 (28.6%)）。
 *
 * 布局：标准平方化树图（Bruls / Huizing / van Wijk 2000），
 *   逐行贪心 —— 只要新元素能让这一行「最差长宽比」变好就继续加，否则换行。
 *   实测平台截图 A(7)/B(3)/C(3)/D(3) 在 1.76 长宽的画布上，
 *   得到「A 竖条占满左半 + B 横条在上 + C/D 并排在下」，与本算法输出一致。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    /* 原图四组，逐块采样 */
    original: {
      name: '原图配色',
      colors: ['#126AF2', '#9100AF', '#672430', '#835F4E', '#0B8A5A', '#C06A12',
        '#4A5C8A', '#8A2B5C', '#2E6B3E', '#6B4A8F'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    deep: {
      name: '深色六色',
      colors: ['#0B3C5D', '#8C1C13', '#2E4A2E', '#5B3A29', '#4A3B6B', '#1F5F5B'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],            /* 逐分组覆盖色；空 = 用配色方案 */
    borderColor: '#FFFFFF',
    borderWidth: 2,
    groupLabel: true,
    groupLabelSize: 11,
    childLabel: true,
    childLabelSize: 8,
    showValue: true,       /* 子块显示 ": 值" */
    showPct: true,         /* 子块显示 "(占比)" */
    pctBase: 'group',      /* group = 占本组比例；total = 占总体比例 */
    pctDigits: 1,
    pad: 0,                /* 分组内留白（px） */
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 900,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  function fmtNum(v) {
    if (!isFinite(v)) return '';
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }

  /* ---- 平方化树图 ---- */
  function worst(row, side) {
    if (!row.length) return Infinity;
    let sum = 0, rmax = 0, rmin = Infinity;
    row.forEach((a) => { sum += a; if (a > rmax) rmax = a; if (a < rmin) rmin = a; });
    const s2 = side * side;
    const t2 = sum * sum;
    return Math.max((s2 * rmax) / t2, t2 / (s2 * rmin));
  }

  /* items: [{value, ...}]，rect: {x,y,w,h}，返回带位置的副本 */
  function squarify(items, rect) {
    const list = items.slice();
    const out = [];
    if (!list.length) return out;
    let total = list.reduce((s, it) => s + (it.value > 0 ? it.value : 0), 0);
    if (!(total > 0)) return out;
    let r = { x: rect.x, y: rect.y, w: rect.w, h: rect.h };
    const scale = (r.w * r.h) / total;
    let rest = list.map((it) => ({ it, a: Math.max(1e-9, it.value) * scale }));

    while (rest.length) {
      const side = Math.min(r.w, r.h);
      const row = [];
      let best = Infinity;
      while (rest.length) {
        const cand = row.concat(rest[0].a);
        const w = worst(cand, side);
        if (w <= best) { best = w; row.push(rest[0]); rest = rest.slice(1); }
        else break;
      }
      const sum = row.reduce((s, o) => s + o.a, 0);
      if (r.w >= r.h) {
        /* 竖着切一列 */
        const colW = sum / r.h;
        let yy = r.y;
        row.forEach((o) => {
          const hh = o.a / colW;
          out.push({ it: o.it, x: r.x, y: yy, w: colW, h: hh });
          yy += hh;
        });
        r = { x: r.x + colW, y: r.y, w: Math.max(0, r.w - colW), h: r.h };
      } else {
        /* 横着切一条 */
        const rowH = sum / r.w;
        let xx = r.x;
        row.forEach((o) => {
          const ww = o.a / rowH;
          out.push({ it: o.it, x: xx, y: r.y, w: ww, h: rowH });
          xx += ww;
        });
        r = { x: r.x, y: r.y + rowH, w: r.w, h: Math.max(0, r.h - rowH) };
      }
    }
    return out;
  }

  /* ---- 解析：长表 group / name / value ---- */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));
    if (!rows.length) return { groups: [], total: 0, nItem: 0, nGroup: 0, skipped: 0, empty: true };

    const head = rows[0] || [];
    /* 第三格是数值 → 第一行就是数据；否则当表头 */
    const hasHead = head.length >= 3 && !isNum(head[2]);
    const body = hasHead ? rows.slice(1) : rows;

    const map = {};
    const order = [];
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      const nm = String(r[1] == null ? '' : r[1]).trim();
      if (!g) { skipped++; return; }
      if (!isNum(r[2])) { skipped++; return; }
      const v = +r[2];
      if (!(v > 0)) { skipped++; return; }   /* 面积图里非正值没法画 */
      if (!map[g]) { map[g] = { name: g, items: [], total: 0 }; order.push(g); }
      map[g].items.push({ name: nm || ('#' + (map[g].items.length + 1)), value: v });
      map[g].total += v;
    });

    const groups = order.map((g) => {
      const gp = map[g];
      gp.items.sort((a, b) => b.value - a.value);
      return gp;
    });
    const total = groups.reduce((s, g) => s + g.total, 0);

    return {
      groups, total, nItem: groups.reduce((s, g) => s + g.items.length, 0),
      nGroup: groups.length, skipped, empty: !groups.length,
    };
  }

  function textW(s, size) { return String(s).length * size * 0.56; }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 900);
    const H = Math.max(240, +st.height || 520);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（三列：分组 / 名称 / 正数值）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    const pad = 8;
    const plot = { x: pad, y: top, w: W - pad * 2, h: H - top - pad };

    /* 一级：分组按面积切 */
    const gItems = data.groups.map((g) => ({ value: g.total, g }));
    const gRects = squarify(gItems, plot);

    /* 分组 -> 颜色 */
    const colorOf = (i) => {
      const ov = Array.isArray(st.colors) && st.colors[i] ? st.colors[i] : '';
      return ov || pal.colors[i % pal.colors.length];
    };
    /* 分隔线样式：宽 0 就干脆不描边，避免留一圈 0 宽的无效属性 */
    const border = (+st.borderWidth > 0)
      ? ' stroke="' + st.borderColor + '" stroke-width="' + st.borderWidth + '"' : '';
    const idxOf = {};
    data.groups.forEach((g, i) => { idxOf[g.name] = i; });

    gRects.forEach((gr) => {
      const g = gr.it.g;
      const gi = idxOf[g.name];
      const base = colorOf(gi);

      /* 分组底块 */
      out.push('<rect x="' + gr.x.toFixed(2) + '" y="' + gr.y.toFixed(2) + '" width="' + Math.max(0, gr.w).toFixed(2)
        + '" height="' + Math.max(0, gr.h).toFixed(2) + '" fill="' + base + '"' + border + '/>');

      /* 子块 */
      const inner = {
        x: gr.x + (+st.pad || 0), y: gr.y + (+st.pad || 0),
        w: Math.max(0, gr.w - 2 * (+st.pad || 0)), h: Math.max(0, gr.h - 2 * (+st.pad || 0)),
      };
      /* 给分组标签留一条高度，避免压在子块上 */
      const headH = st.groupLabel ? Math.min(gr.h * 0.28, st.groupLabelSize * 1.75) : 0;
      const area = { x: inner.x, y: inner.y + headH, w: inner.w, h: Math.max(0, inner.h - headH) };
      const cItems = g.items.map((it) => ({ value: it.value, it }));
      const cRects = squarify(cItems, area);

      cRects.forEach((cr) => {
        const it = cr.it.it;
        out.push('<rect x="' + cr.x.toFixed(2) + '" y="' + cr.y.toFixed(2) + '" width="' + Math.max(0, cr.w).toFixed(2)
          + '" height="' + Math.max(0, cr.h).toFixed(2) + '" fill="' + base + '"' + border + '/>');

        if (!st.childLabel) return;
        let txt = it.name;
        if (st.showValue) txt += ': ' + fmtNum(it.value);
        if (st.showPct) {
          const denom = st.pctBase === 'total' ? data.total : g.total;
          const pct = denom > 0 ? (it.value / denom) * 100 : 0;
          txt += ' (' + pct.toFixed(Math.max(0, Math.min(3, +st.pctDigits || 0))) + '%)';
        }
        /* 放不下就缩字号，再放不下就不写 */
        let size = st.childLabelSize;
        let need = textW(txt, size);
        while (size > 5 && (need > cr.w - 6 || size * 1.6 > cr.h - 4)) {
          size *= 0.9;
          need = textW(txt, size);
        }
        if (need > cr.w - 6 || size * 1.6 > cr.h - 4) return;
        out.push('<text x="' + (cr.x + cr.w / 2).toFixed(2) + '" y="' + (cr.y + cr.h / 2 + size * 0.35).toFixed(2)
          + '" font-size="' + size.toFixed(1) + '" fill="#FFFFFF" text-anchor="middle">'
          + esc(txt) + '</text>');
      });

      /* 分组标签：左上角 */
      if (st.groupLabel && gr.h > st.groupLabelSize * 1.4) {
        let size = st.groupLabelSize;
        const txt = g.name + ': ' + fmtNum(g.total);
        while (size > 6 && textW(txt, size) > gr.w - 8) size *= 0.9;
        if (textW(txt, size) <= gr.w - 4) {
          out.push('<text x="' + (gr.x + 7).toFixed(2) + '" y="' + (gr.y + size * 1.45).toFixed(2)
            + '" font-size="' + size.toFixed(1) + '" fill="#FFFFFF" font-weight="700">'
            + esc(txt) + '</text>');
        }
      }
    });

    out.push('</svg>');
    data.rects = gRects.map((r) => ({ name: r.it.g.name, x: r.x, y: r.y, w: r.w, h: r.h }));
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,name,value'];
    data.groups.forEach((g) => g.items.forEach((it) => lines.push([g.name, it.name, it.value].join(','))));
    return lines.join('\n');
  }

  root.TRM = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, squarify, fmtNum };
})(typeof window !== 'undefined' ? window : this);
