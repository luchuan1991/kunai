/* 甘特图内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 横道图：每行一个项目，横条从「开始」画到「结束」，条上写**时长**（结束−开始）；
 *   · 横条是圆角矩形，行距的 0.72 高；条内数字是深色字 + 白色描边（压在任何底色上都读得清）；
 *   · 左侧纵轴只写项目名（无刻度线），底部横轴 0/10/…/80 带浅灰小刻度；
 *   · 轴标题「X轴」「Y轴」可改；Y 轴标题竖排在左上；没有网格线（平台默认隐藏）。
 *
 * 口径（从截图量的，1719×815 原图）：
 *   纵轴 x=197、横轴 y=737.5；x(0)=206、每单位 9.7px（0..82 → 206..1001）；
 *   行心 y=154 起、行距 37.6px（16 行）；条高 27px（0.72 行距）；
 *   16 条颜色逐个取众数：#C7CC3C #8FAD71 #72C9E5 #4C6083 #7B73C8 #6F91B6 #F9B44F #8FAD71
 *   #7093ED #65BEB8 #7093ED #4C6083 #65BEB8 #2595A1 #E998A9 #E77E8D。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图十六色（按行取色）',
      colors: ['#C7CC3C', '#8FAD71', '#72C9E5', '#4C6083', '#7B73C8', '#6F91B6', '#F9B44F', '#8FAD71',
        '#7093ED', '#65BEB8', '#7093ED', '#4C6083', '#65BEB8', '#2595A1', '#E998A9', '#E77E8D',
        '#B5A46B', '#7A9BB5', '#C98A8A', '#8A9E6B'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '低饱和八色',
      colors: ['#7FA6C8', '#C9A26E', '#8FC08A', '#B98A8A', '#8E86B8',
        '#6E9C9C', '#C9B078', '#8C99A6'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    barRatio: 0.72,       /* 条高 / 行距 */
    barRadius: 3,         /* 圆角半径（px） */
    barStrokeWidth: 0,
    labelShow: true,
    labelMode: 'dur',     /* dur 时长 | name 项目名 | span 起止 | none */
    labelSize: 12,
    labelBold: true,
    labelFill: '#222222',
    labelHalo: 2.4,       /* 白色描边宽度，0 = 不要 */
    labelOutside: true,   /* 条太窄时把字挪到条外 */
    catSize: 12,
    catBold: true,
    catColor: '#222222',
    xTitle: 'X轴',
    yTitle: 'Y轴',
    axisTitleSize: 13,
    axisTitleBold: true,
    axisTitleColor: '#222222',
    tickSize: 11,
    tickColor: '#222222',
    axisColor: '#222222',
    tickLen: 6,
    tickColor2: '#BBBBBB',
    xStep: 0,             /* 0 = 自动 */
    gridX: false,
    gridY: false,
    gridColor: '#E6E6E6',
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

  /* 日期解析：2026-01-05 / 2026/1/5 / 2026.1.5 / 20260105 */
  function toDate(v) {
    if (v == null || v === '') return null;
    if (v instanceof Date) return isNaN(v.getTime()) ? null : v;
    const s = String(v).trim();
    let m = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    m = s.match(/^(\d{4})(\d{2})(\d{2})$/);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    return null;            /* 认不出来就不当日期，别把 5654 当年份 */
  }
  const looksDate = (v) => typeof v !== 'number' && !!toDate(v);
  const dayOf = (d) => Math.round(d.getTime() / 86400000);      /* 1970 起的日序号，跨年也连续 */
  const fromDay = (v) => new Date(Math.round(v) * 86400000);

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
  /* 日期轴：跨年时把年份带到标签上，否则只写月-日 */
  function fmtDate(v, withYear) {
    const d = fromDay(v);
    const mm = ('0' + (d.getMonth() + 1)).slice(-2);
    const dd = ('0' + d.getDate()).slice(-2);
    return withYear ? (d.getFullYear() + '-' + mm + '-' + dd) : (mm + '-' + dd);
  }
  function tickLabel(v, step, data) {
    if (data.axisType !== 'date') return fmtNum(v, step);
    const multiYear = fromDay(data.tMax).getFullYear() !== fromDay(data.tMin).getFullYear();
    return fmtDate(v, multiYear || fromDay(v).getMonth() === 0 && fromDay(v).getDate() <= Math.max(1, step));
  }

  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    const s = v.toFixed(Math.min(dec, 3));
    return s.replace(/\.0+$/, '');
  }

  /* 三列：项目 / 开始 / 结束；开始与结束可以是数字，也可以是日期 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { items: [], axisType: 'num', empty: true, skipped: 0, tMin: 0, tMax: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    /* 首行第 2、3 格既不是数也不是日期，而下一行至少一格能认 → 首行是表头 */
    const okCell = (v) => isNum(v) || !!toDate(v);
    const headBad = !okCell(head[1]) || !okCell(head[2]);
    const nextOk = rows.length > 1 && (okCell((rows[1] || [])[1]) || okCell((rows[1] || [])[2]));
    const hasHead = headBad && nextOk;
    const body = hasHead ? rows.slice(1) : rows;

    /* 第一遍：逐行判断是「数字」还是「日期」，投票定轴类型 */
    const picked = [];
    let skipped = 0;
    let dateVotes = 0;
    let numVotes = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      const rawS = r[1];
      const rawE = r[2];
      if (looksDate(rawS) && looksDate(rawE)) {
        dateVotes++;
        picked.push({ name: nm, kind: 'date', s: dayOf(toDate(rawS)), e: dayOf(toDate(rawE)) });
      } else if (isNum(rawS) && isNum(rawE)) {
        numVotes++;
        picked.push({ name: nm, kind: 'num', s: +rawS, e: +rawE });
      } else {
        skipped++;
      }
    });
    if (!picked.length) return empty;

    const axisType = dateVotes > numVotes ? 'date' : 'num';
    const items = [];
    picked.forEach((x) => {
      if (x.kind !== axisType) { skipped++; return; }   /* 混着写的少数派当异常行 */
      items.push({ name: x.name, start: Math.min(x.s, x.e), end: Math.max(x.s, x.e) });
    });
    if (!items.length) return empty;
    let tMin = Infinity;
    let tMax = -Infinity;
    items.forEach((it) => {
      if (it.start < tMin) tMin = it.start;
      if (it.end > tMax) tMax = it.end;
    });
    return {
      items, axisType, tMin, tMax, skipped, empty: false,
      nameCol: hasHead && head[0] ? head[0] : 'type',
      startCol: hasHead && head[1] ? head[1] : 'start',
      endCol: hasHead && head[2] ? head[2] : 'end',
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 760);
    const H = Math.max(300, +st.height || 560);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（三列：项目 / 开始 / 结束）</text></svg>');
      return out.join('');
    }

    const n = data.items.length;
    const t0 = data.tMin;
    const t1 = data.tMax;
    const span = Math.max(1e-9, t1 - t0);
    const step = +st.xStep > 0 ? +st.xStep : niceStep(span, 10);
    const ticks = [];
    const first = Math.ceil(t0 / step - 1e-9) * step;
    for (let v = first; v <= t1 + step * 1e-6; v += step) ticks.push(+v.toFixed(10));

    /* ---- 版面 ---- */
    let yTopPad = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (yTopPad + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      yTopPad += st.titleSize * 1.9;
    }
    let catW = 0;
    data.items.forEach((it) => {
      let w = 0;
      for (let i = 0; i < it.name.length; i++) w += it.name.charCodeAt(i) > 0x2000 ? 1 : 0.58;
      catW = Math.max(catW, w * st.catSize);
    });
    const padL = Math.round(18 + (st.yTitle ? st.axisTitleSize * 1.6 : 0) + catW + 10);
    const padR = 22;
    const padB = Math.round(st.tickSize + 14 + (st.xTitle ? st.axisTitleSize * 1.9 : 0));
    const x0 = padL;
    const x1 = W - padR;
    const yBot = H - padB;
    const yTop = yTopPad + 6;
    const plotW = Math.max(60, x1 - x0);
    const plotH = Math.max(40, yBot - yTop);
    const rowH = plotH / n;

    /* 横轴留一点内缩，0 不贴着纵轴（原图 x(0)=206、纵轴 197，差 9px） */
    const inset = 9;
    const sx = (plotW - inset) / span;
    const xOf = (v) => x0 + inset + (v - t0) * sx;

    const barH = Math.max(4, rowH * Math.max(0.1, Math.min(1, +st.barRatio || 0.72)));
    const cyOf = (i) => yTop + rowH * (i + 0.5);

    /* ---- 网格 ---- */
    if (st.gridX) {
      ticks.forEach((v) => {
        out.push('<line x1="' + n2(xOf(v)) + '" y1="' + n2(yTop) + '" x2="' + n2(xOf(v)) + '" y2="'
          + n2(yBot) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      });
    }
    if (st.gridY) {
      for (let i = 0; i <= n; i++) {
        const y = yTop + rowH * i;
        out.push('<line x1="' + n2(x0) + '" y1="' + n2(y) + '" x2="' + n2(x1) + '" y2="' + n2(y)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
    }

    /* ---- 横条 + 条上文字 ---- */
    const labelText = (it) => {
      if (st.labelMode === 'name') return it.name;
      if (st.labelMode === 'span') return fmtNum(it.start, step) + '–' + fmtNum(it.end, step);
      return fmtNum(it.end - it.start, step);
    };
    data.items.forEach((it, i) => {
      const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
      const bx = xOf(it.start);
      const bw = Math.max(1.5, xOf(it.end) - bx);
      const cy = cyOf(i);
      const r = Math.max(0, Math.min(+st.barRadius || 0, barH / 2, bw / 2));
      out.push('<rect x="' + n2(bx) + '" y="' + n2(cy - barH / 2) + '" width="' + n2(bw) + '" height="'
        + n2(barH) + '" rx="' + n2(r) + '" ry="' + n2(r) + '" fill="' + color + '"'
        + (+st.barStrokeWidth > 0 ? ' stroke="' + color + '" stroke-width="' + st.barStrokeWidth + '"' : '')
        + '><title>' + esc(it.name) + '：' + fmtNum(it.start, step) + ' → ' + fmtNum(it.end, step)
        + '（时长 ' + fmtNum(it.end - it.start, step) + '）</title></rect>');
      if (!st.labelShow || st.labelMode === 'none' || +st.labelSize <= 0) return;
      const txt = labelText(it);
      if (!txt) return;
      let tw = 0;
      for (let k = 0; k < txt.length; k++) tw += txt.charCodeAt(k) > 0x2000 ? 1 : 0.56;
      tw *= st.labelSize;
      const inside = tw + 6 <= bw;
      let tx = bx + bw / 2;
      let anchor = 'middle';
      let halo = +st.labelHalo || 0;
      if (!inside) {
        if (!st.labelOutside) return;      /* 放不下就不写，别糊在别人身上 */
        tx = bx + bw + 4;
        anchor = 'start';
        halo = 0;
      }
      out.push('<text x="' + n2(tx) + '" y="' + n2(cy + st.labelSize * 0.34) + '" font-size="' + st.labelSize
        + '" fill="' + st.labelFill + '" text-anchor="' + anchor + '"'
        + (st.labelBold ? ' font-weight="700"' : '')
        + (halo > 0 ? ' stroke="#FFFFFF" stroke-width="' + halo + '" stroke-linejoin="round" paint-order="stroke"' : '')
        + '>' + esc(txt) + '</text>');
    });

    /* ---- 坐标轴 ---- */
    out.push('<line x1="' + n2(x0) + '" y1="' + n2(yTop) + '" x2="' + n2(x0) + '" y2="' + n2(yBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
    out.push('<line x1="' + n2(x0) + '" y1="' + n2(yBot) + '" x2="' + n2(x1) + '" y2="' + n2(yBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
    ticks.forEach((v) => {
      const x = xOf(v);
      if (+st.tickLen > 0) {
        out.push('<line x1="' + n2(x) + '" y1="' + n2(yBot) + '" x2="' + n2(x) + '" y2="'
          + n2(yBot + st.tickLen) + '" stroke="' + st.tickColor2 + '" stroke-width="1"/>');
      }
      out.push('<text x="' + n2(x) + '" y="' + n2(yBot + st.tickLen + st.tickSize + 2) + '" font-size="'
        + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="middle">'
        + esc(tickLabel(v, step, data)) + '</text>');
    });

    /* 项目名（纵轴） */
    data.items.forEach((it, i) => {
      out.push('<text x="' + n2(x0 - 8) + '" y="' + n2(cyOf(i) + st.catSize * 0.34) + '" font-size="'
        + st.catSize + '" fill="' + st.catColor + '" text-anchor="end"'
        + (st.catBold ? ' font-weight="700"' : '') + '>' + esc(it.name) + '</text>');
    });

    /* 轴标题 */
    if (st.xTitle) {
      out.push('<text x="' + n2((x0 + x1) / 2) + '" y="' + n2(H - 6) + '" font-size="' + st.axisTitleSize
        + '" fill="' + st.axisTitleColor + '" text-anchor="middle"'
        + (st.axisTitleBold ? ' font-weight="700"' : '') + '>' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = (yTop + yBot) / 2;
      out.push('<text x="' + n2(14) + '" y="' + n2(ty) + '" font-size="' + st.axisTitleSize
        + '" fill="' + st.axisTitleColor + '" text-anchor="middle"'
        + (st.axisTitleBold ? ' font-weight="700"' : '')
        + ' transform="rotate(-90 14 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    out.push('</svg>');
    data.ticks = ticks; data.stepUsed = step; data.axisMax = t1;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,start,end,duration'];
    data.items.forEach((it) => lines.push([it.name, it.start, it.end, it.end - it.start].join(',')));
    return lines.join('\n');
  }

  root.GAN = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, toDate };
})(typeof window !== 'undefined' ? window : this);
