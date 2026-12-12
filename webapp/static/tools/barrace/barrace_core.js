/* 动态柱状图内核（单帧渲染，页面负责逐帧播放）
 *
 * 形态（对齐平台卡片截图）：
 *   · 横向条形，按当前帧数值**从大到小**排；行名在左（灰、右对齐），数值写在条尾；
 *   · 背景右下角一个很大的浅灰**年份水印**（就是当前帧的表头）；
 *   · 竖直浅灰网格线 + 左侧轴线与每行小刻度；默认没有底部数值刻度；
 *   · 颜色**跟着名目走**（不跟名次走），播放时换名次不换色。
 *
 * 口径（从 1759×813 原图量的）：条高 ≈ 行距 0.72；水印字号 ≈ 画布高 0.22、色 #EAEAEA；
 * 行名 #666 / 13px；数值 13px / #333；网格 #F0F0F0。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图二十色',
      colors: ['#16357F', '#C81E2E', '#1F1FA8', '#F8DFA8', '#F6A8A8', '#17559E',
        '#1D5A80', '#E88BC8', '#F8F890', '#C00F2E', '#2E5E8C', '#7B2D8E',
        '#4A9B8E', '#D9A441', '#8C6BB1', '#B15928', '#5B7C99', '#C0504D', '#4F8A5B', '#8B8B8B'],
    },
    vivid: {
      name: '鲜亮循环',
      colors: ['#2E86DE', '#E74C3C', '#8E44AD', '#F1C40F', '#1ABC9C', '#E67E22',
        '#34495E', '#16A085', '#C0392B', '#2980B9', '#D35400', '#7F8C8D'],
    },
    muted: {
      name: '低饱和循环',
      colors: ['#4A6FA5', '#B98A8A', '#8E86B8', '#C9B078', '#8FC08A', '#7FA6C8',
        '#6E9C9C', '#A99BC0', '#C9A26E', '#8C99A6'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    frame: -1,            /* -1 = 用最后一帧 */
    sort: 'desc',         /* desc | asc | none */
    barRatio: 0.72,
    barRadius: 0,
    nameSize: 13,
    nameColor: '#666666',
    valueSize: 13,
    valueColor: '#333333',
    watermark: true,
    watermarkSize: 0.22,
    watermarkColor: '#EAEAEA',
    grid: true,
    gridColor: '#F0F0F0',
    axisShow: true,
    axisColor: '#999999',
    tickLen: 4,
    xTicks: false,
    tickSize: 10,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 760,
    height: 560,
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

  /* 宽表：首列名目，其余每列一帧（列名就是年份这类标签） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { names: [], frames: [], data: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const rest = head.slice(1).filter((h) => h !== '');
    /* 表头判定：首格是名称类词，或后面还有非数字列名；年份当列名（2000…）也算表头 */
    const hasHead = rest.length > 0 && (/^(group|name|type|id|label|名称|地区|国家|项目|类别|年份)/i.test(head[0])
      || rest.some((h) => !isNum(h)));
    const body = hasHead ? rows.slice(1) : rows;

    const frames = [];
    for (let j = 1; j < nCol; j++) frames.push(hasHead && head[j] ? head[j] : String(j));
    const names = [];
    const data = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      names.push(nm);
      data.push(frames.map((_, j) => (isNum(r[j + 1]) ? +r[j + 1] : 0)));
    });
    if (!names.length) return empty;
    return { names, frames, data, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 760);
    const H = Math.max(280, +st.height || 560);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首列名目，其余每列一帧）</text></svg>');
      return out.join('');
    }

    const nF = data.frames.length;
    const fi = (st.frame >= 0 && st.frame < nF) ? Math.floor(st.frame) : nF - 1;
    const frameName = data.frames[fi];
    const rows = data.names.map((nm, i) => ({ nm, v: data.data[i][fi] || 0, idx: i }));
    if (st.sort === 'desc') rows.sort((a, b) => b.v - a.v);
    else if (st.sort === 'asc') rows.sort((a, b) => a.v - b.v);
    const n = rows.length;
    const vmax = Math.max.apply(null, rows.map((r) => r.v).concat([1]));

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    let nameW = 0;
    rows.forEach((r) => {
      let w = 0;
      for (let i = 0; i < r.nm.length; i++) w += r.nm.charCodeAt(i) > 0x2000 ? 1 : 0.58;
      nameW = Math.max(nameW, w * st.nameSize);
    });
    const padL = Math.round(nameW + 14);
    const padR = Math.round(st.valueSize * 3.4);
    const padB = st.xTicks ? st.tickSize + 16 : 14;
    const x0 = padL;
    const x1 = W - padR;
    const yBot = H - padB;
    const plotH = Math.max(40, yBot - top - 4);
    const rowH = plotH / n;
    const barH = rowH * Math.max(0.2, Math.min(1, +st.barRatio || 0.72));
    const xOf = (v) => x0 + (v / vmax) * (x1 - x0);

    if (st.watermark && frameName) {
      const fs = Math.round(H * Math.max(0.05, Math.min(0.45, +st.watermarkSize || 0.22)));
      out.push('<text x="' + n2(x1 - 6) + '" y="' + n2(yBot - 4) + '" font-size="' + fs
        + '" fill="' + st.watermarkColor + '" text-anchor="end" font-weight="700">'
        + esc(frameName) + '</text>');
    }
    if (st.grid) {
      const step = niceStep(vmax, 4);
      for (let v = step; v <= vmax + 1e-9; v += step) {
        out.push('<line x1="' + n2(xOf(v)) + '" y1="' + n2(top) + '" x2="' + n2(xOf(v)) + '" y2="'
          + n2(yBot) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
    }

    rows.forEach((r, i) => {
      const cy = top + rowH * (i + 0.5);
      const color = (Array.isArray(st.colors) && st.colors[r.idx]) || pal.colors[r.idx % pal.colors.length];
      const rr = Math.max(0, Math.min(+st.barRadius || 0, barH / 2, (xOf(r.v) - x0) / 2));
      out.push('<rect x="' + n2(x0) + '" y="' + n2(cy - barH / 2) + '" width="' + n2(Math.max(0.6, xOf(r.v) - x0))
        + '" height="' + n2(barH) + '" rx="' + n2(rr) + '" ry="' + n2(rr) + '" fill="' + color + '"><title>' + esc(r.nm) + '（' + esc(frameName)
        + '）：' + fmt(r.v) + '</title></rect>');
      out.push('<text x="' + n2(x0 - 8) + '" y="' + n2(cy + st.nameSize * 0.34) + '" font-size="'
        + st.nameSize + '" fill="' + st.nameColor + '" text-anchor="end">' + esc(r.nm) + '</text>');
      out.push('<line x1="' + n2(x0 - (+st.tickLen)) + '" y1="' + n2(cy) + '" x2="' + n2(x0 - 1) + '" y2="'
        + n2(cy) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(Math.min(x1 + 4, xOf(r.v) + 6)) + '" y="' + n2(cy + st.valueSize * 0.34)
        + '" font-size="' + st.valueSize + '" fill="' + st.valueColor + '">' + fmt(r.v) + '</text>');
    });

    if (st.axisShow) {
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(top) + '" x2="' + n2(x0) + '" y2="' + n2(yBot)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
    }
    if (st.xTicks) {
      const step = niceStep(vmax, 4);
      for (let v = 0; v <= vmax + 1e-9; v += step) {
        out.push('<text x="' + n2(xOf(v)) + '" y="' + n2(yBot + st.tickSize + 6) + '" font-size="'
          + st.tickSize + '" fill="#666666" text-anchor="middle">' + fmt(v) + '</text>');
      }
    }

    out.push('</svg>');
    data.frameUsed = fi; data.frameName = frameName; data.vmax = vmax; data.nFrame = nF;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['name'].concat(data.frames).join(',')];
    data.names.forEach((nm, i) => lines.push([nm].concat(data.data[i]).join(',')));
    return lines.join('\n');
  }

  root.BAR = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
