/* 复合柱饼图内核（柱 + 饼同图）
 *
 * 形态（对齐平台卡片截图）：
 *   · 左/下：按数值从大到小排的柱，柱顶写数值；
 *   · 右上：一个饼，扇区与柱同色，引线拉出「名称 (n=数值, 占比%)」；
 *   · 柱子表示绝对量，饼表示占全体的比例，两套坐标互不换算。
 *
 * 口径（从 1564×771 原图量的）：柱宽 ≈ 槽 0.55；饼半径 ≈ 绘图区宽 0.18；
 * 柱顶数值 13px #333；引线灰 #999；十色按名次取（深绿→薄荷→米→粉→蓝灰…）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图十色（深绿系）',
      colors: ['#2F6E63', '#8FC9A9', '#F8F0C8', '#F6D5D5', '#B7C9DA', '#DCE8C8',
        '#1F4A44', '#8FD0C0', '#2F6E63', '#E8DCC8'],
    },
    vivid: {
      name: '鲜亮十色',
      colors: ['#1ABC9C', '#2ECC71', '#F1C40F', '#E74C3C', '#3498DB', '#9B59B6',
        '#16A085', '#27AE60', '#F39C12', '#C0392B'],
    },
    muted: {
      name: '低饱和十色',
      colors: ['#6E9C84', '#A8C8A0', '#DCCFA8', '#E0B8B8', '#9FB3C4', '#C8D8B8',
        '#4E6E66', '#8FB8AC', '#6E9C84', '#D8CCB8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    barRatio: 0.55,
    pieShow: true,
    pieR: 0.19,          /* 饼半径 / 画布宽 */
    piePos: 'tr',        /* tr 右上 | br 右下 */
    gapDeg: 0.6,
    startDeg: 0,
    labelLeader: true,
    labelSize: 10,
    valueSize: 13,
    valueColor: '#333333',
    nameSize: 12,
    axisShow: true,
    grid: true,
    gridColor: '#EDEDED',
    tickSize: 11,
    yTitle: 'count',
    titleText: '',
    titleSize: 15,
    width: 760,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  const fmt = (v) => String(Math.round(v));
  const pct = (v) => (v * 100).toFixed(v * 100 < 1 ? 2 : 1) + '%';

  /* 两列：名称 / 数值（首行可当表头） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { items: [], total: 0, empty: true, skipped: 0 };
    if (!rows.length) return empty;
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const hasHead = head.length > 1 && !isNum(head[1]) && rows.length > 1 && isNum((rows[1] || [])[1]);
    const body = hasHead ? rows.slice(1) : rows;
    const items = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const v = r[1];
      if (!nm || !isNum(v)) { skipped++; return; }
      items.push({ name: nm, value: +v });
    });
    if (!items.length) return empty;
    let total = 0;
    items.forEach((it) => { total += it.value; });
    items.sort((a, b) => b.value - a.value);
    items.forEach((it) => { it.share = total > 0 ? it.value / total : 0; });
    return { items, total, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 760);
    const H = Math.max(300, +st.height || 520);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（两列：名称 / 数值）</text></svg>');
      return out.join('');
    }

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const n = data.items.length;
    const vmax = data.items[0].value || 1;
    const step = niceStep(vmax, 5);
    const axisMax = Math.ceil(vmax / step) * step;
    const pieW = st.pieShow ? W * 0.46 : 0;
    const padL = st.yTitle ? 46 : 30;
    const padB = 42;
    const x0 = padL;
    const x1 = W - pieW - 10;
    const yBot = H - padB;
    const plotH = yBot - top - 8;
    const yOf = (v) => yBot - (v / axisMax) * plotH;
    const slot = (x1 - x0) / n;
    const bw = slot * Math.max(0.2, Math.min(0.9, +st.barRatio || 0.55));
    const cxOf = (i) => x0 + (i + 0.5) * slot;

    if (st.grid) {
      for (let v = step; v <= axisMax; v += step) {
        out.push('<line x1="' + n2(x0) + '" y1="' + n2(yOf(v)) + '" x2="' + n2(x1) + '" y2="' + n2(yOf(v))
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
    }
    if (st.axisShow) {
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(top) + '" x2="' + n2(x0) + '" y2="' + n2(yBot)
        + '" stroke="#333333" stroke-width="1"/>');
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(yBot) + '" x2="' + n2(x1) + '" y2="' + n2(yBot)
        + '" stroke="#333333" stroke-width="1"/>');
      for (let v = 0; v <= axisMax; v += step) {
        out.push('<text x="' + n2(x0 - 6) + '" y="' + n2(yOf(v) + st.tickSize * 0.34) + '" font-size="'
          + st.tickSize + '" fill="#666666" text-anchor="end">' + fmt(v) + '</text>');
      }
      if (st.yTitle) {
        const ty = (top + yBot) / 2;
        out.push('<text x="14" y="' + n2(ty) + '" font-size="' + st.tickSize + '" fill="#333333"'
          + ' text-anchor="middle" transform="rotate(-90 14 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
      }
    }

    data.items.forEach((it, i) => {
      const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
      const cx = cxOf(i);
      const y = yOf(it.value);
      out.push('<rect x="' + n2(cx - bw / 2) + '" y="' + n2(y) + '" width="' + n2(bw) + '" height="'
        + n2(Math.max(0.6, yBot - y)) + '" fill="' + color + '"><title>' + esc(it.name) + '：'
        + fmt(it.value) + '（' + pct(it.share) + '）</title></rect>');
      out.push('<text x="' + n2(cx) + '" y="' + n2(y - 6) + '" font-size="' + st.valueSize
        + '" fill="' + st.valueColor + '" text-anchor="middle">' + fmt(it.value) + '</text>');
      out.push('<text x="' + n2(cx) + '" y="' + n2(yBot + st.nameSize + 8) + '" font-size="' + st.nameSize
        + '" fill="#333333" text-anchor="middle">' + esc(it.name) + '</text>');
    });

    /* 饼 + 引线标签 */
    if (st.pieShow && pieW > 0) {
      const R = Math.min(W * Math.max(0.05, Math.min(0.3, +st.pieR || 0.19)), H * 0.26);
      const pcx = x1 + pieW * 0.40;
      const pcy = (st.piePos === 'br' ? yBot - R - 26 : top + R + 30);
      let a = +st.startDeg || 0;
      const gap = Math.max(0, +st.gapDeg || 0);
      data.items.forEach((it, i) => {
        const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
        const sweep = it.share * 360;
        const a0 = a + gap / 2;
        const a1 = a + sweep - gap / 2;
        a += sweep;
        if (a1 <= a0) return;
        const p0 = [pcx + R * Math.cos((a0 - 90) * Math.PI / 180), pcy + R * Math.sin((a0 - 90) * Math.PI / 180)];
        const p1 = [pcx + R * Math.cos((a1 - 90) * Math.PI / 180), pcy + R * Math.sin((a1 - 90) * Math.PI / 180)];
        const big = (a1 - a0) > 180 ? 1 : 0;
        out.push('<path d="M' + n2(pcx) + ' ' + n2(pcy) + 'L' + n2(p0[0]) + ' ' + n2(p0[1]) + 'A' + n2(R)
          + ' ' + n2(R) + ' 0 ' + big + ' 1 ' + n2(p1[0]) + ' ' + n2(p1[1]) + 'Z" fill="' + color
          + '"><title>' + esc(it.name) + '：' + pct(it.share) + '</title></path>');
        const am = (a0 + a1) / 2;
        const right = Math.cos((am - 90) * Math.PI / 180) >= 0;
        const lx = pcx + (R + 6) * Math.cos((am - 90) * Math.PI / 180);
        const ly = pcy + (R + 6) * Math.sin((am - 90) * Math.PI / 180);
        const ex = pcx + (R + 16) * Math.cos((am - 90) * Math.PI / 180);
        if (st.labelLeader) {
          out.push('<line x1="' + n2(lx) + '" y1="' + n2(ly) + '" x2="' + n2(ex) + '" y2="' + n2(ly)
            + '" stroke="#999999" stroke-width="0.8"/>');
        }
        out.push('<text x="' + n2(right ? ex + 2 : ex - 2) + '" y="' + n2(ly + st.labelSize * 0.34)
          + '" font-size="' + st.labelSize + '" fill="#555555" text-anchor="' + (right ? 'start' : 'end')
          + '">' + esc(it.name) + ' (n=' + fmt(it.value) + ', ' + pct(it.share) + ')</text>');
      });
    }

    out.push('</svg>');
    data.axisMax = axisMax; data.stepUsed = step;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,value,share'];
    data.items.forEach((it) => lines.push([it.name, it.value, (it.share * 100).toFixed(2) + '%'].join(',')));
    return lines.join('\n');
  }

  root.CBP = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
