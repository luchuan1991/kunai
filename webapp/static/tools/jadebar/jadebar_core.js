/* 动态玉块图内核（progress rings / animated jade blocks）
 *
 * 形态（对齐平台卡片截图）：
 *   · 一组一圈，圈从 12 点起顺时针扫过，弧长 = 该组当前帧的数值 / 全表最大值；
 *   · 三圈叠在一条淡灰蓝的**底轨**上（底轨从最内圈的内沿一直到最外圈的外沿）；
 *   · 每圈是**圆头粗描边**，外面再套一圈深灰细描边；
 *   · 圆心竖排：组名 → 圆角胶囊（白底 + 该圈色描边 + 同色数字）；
 *   · 逐帧动画 = 逐列切换（本例 2001…2006），由页面的播放按钮和速度控制。
 *
 * 口径（从截图量的）：
 *   圆心 (606,468)、外径 306；三圈各厚 16px、间隙 2.5px（底轨 252~306 共 54px）；
 *   三色 #EB4F50 / #5BA44B / #F2CB48，底轨 #EBEEF6，描边 #5A5A5A。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图三色（红 / 绿 / 黄）',
      colors: ['#EB4F50', '#5BA44B', '#F2CB48', '#4A78B5', '#9B7BC4', '#4FA8A0', '#E08A3C', '#7D8B99'],
    },
    cool: {
      name: '冷色（蓝 / 青 / 紫）',
      colors: ['#3F6FB5', '#3FA3A0', '#8C6FBF', '#5B8FD6', '#63B57A', '#B07BC0', '#4E7FA8', '#7A8FA6'],
    },
    warm: {
      name: '暖色（橙 / 红 / 黄）',
      colors: ['#E2762E', '#D94F45', '#E8B33C', '#C46A3E', '#B5433F', '#D9A237', '#E08C5A', '#A85A48'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    labelMode: 'pct',      /* value | pct | both */
    ringW: 0.052,          /* 圈厚 / 外径 */
    ringGap: 0.008,        /* 圈间隙 / 外径 */
    startDeg: 0,           /* 0 = 12 点起顺时针 */
    fracMode: 'global',    /* global = 除以全表最大值；frame = 除以本帧最大值 */
    trackColor: '#EBEEF6',
    outline: '#5A5A5A',
    outlineW: 1,
    cap: 'round',
    labelSize: 12,
    labelGap: 40,          /* 中心各条目的垂直间距 */
    pillPad: 12,
    pillH: 26,
    groupLetterSize: 13,
    groupLetterColor: '#37474F',
    scale: 1,              /* 图形大小 */
    showFrame: true,       /* 右下角显示当前帧名 */
    frameSize: 13,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 780,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* 宽表：第一列分组，其余每列一帧（列名当帧名） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { groups: [], frames: [], values: [], vmax: 0, empty: true, skipped: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    if (nCol < 2) return empty;
    /* 表头判定（年份表头这个坑踩过一次）：首行除首格外全是数字、且最小值远大于正文最大值 → 是表头 */
    let bodyMax = 0;
    rows.slice(1).forEach((r) => { for (let j = 1; j < nCol; j++) { if (isNum(r[j]) && +r[j] > bodyMax) bodyMax = +r[j]; } });
    const row0Nums = [];
    for (let j = 1; j < nCol; j++) { if (isNum((rows[0] || [])[j])) row0Nums.push(+(rows[0] || [])[j]); }
    const hasHead = !isNum((rows[0] || [])[1])
      || (row0Nums.length === nCol - 1 && bodyMax > 0 && Math.min.apply(null, row0Nums) > bodyMax * 2);

    const groups = [];
    const values = [];
    let skipped = 0;
    let vmax = 0;
    rows.slice(hasHead ? 1 : 0).forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { skipped++; return; }
      const vals = [];
      let any = false;
      for (let j = 1; j < nCol; j++) {
        const v = isNum(r[j]) ? +r[j] : 0;
        if (isNum(r[j])) any = true;
        vals.push(v);
        if (v > vmax) vmax = v;
      }
      if (!any) { skipped++; return; }
      groups.push(g);
      values.push(vals);
    });
    if (!groups.length) return empty;

    const frames = [];
    for (let j = 1; j < nCol; j++) frames.push(hasHead ? (head[j] || ('帧' + (j))) : ('帧' + j));
    return { groups, frames, values, vmax, nFrame: frames.length, skipped, empty: false };
  }

  function render(data, style, frame) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 780);
    const H = Math.max(300, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第一列分组，其余每列一帧）</text></svg>');
      return out.join('');
    }

    const fi = Math.max(0, Math.min(data.nFrame - 1, +frame || 0));
    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const n = data.groups.length;
    const scale = Math.max(0.4, Math.min(1.6, +st.scale || 1));
    const R = Math.min(W, H - top - 20) / 2 * 0.94 * scale;
    const w = R * (+st.ringW || 0.052);
    const gap = R * (+st.ringGap || 0.008);
    const cx = W / 2;
    const cy = top + (H - top) / 2;
    const ringOuter = (i) => R - i * (w + gap);
    const trackIn = ringOuter(n - 1) - w;

    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };

    /* 底轨：一整条淡灰蓝，从最内圈内沿到最外圈外沿 */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2((R + trackIn) / 2)
      + '" fill="none" stroke="' + st.trackColor + '" stroke-width="' + n2(R - trackIn) + '"/>');

    /* 逐圈：底轨上画弧（深灰描边 + 主色） */
    const frameMax = Math.max.apply(null, data.values.map((row) => row[fi] || 0));
    data.groups.forEach((g, i) => {
      const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
      const v = (data.values[i] || [])[fi] || 0;
      const base = (st.fracMode === 'frame' ? frameMax : data.vmax) || 1;
      const frac = Math.max(0, Math.min(1, v / base));
      const rc = ringOuter(i) - w / 2;
      if (frac <= 0.0005) return;
      if (frac >= 0.9995) {
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rc) + '" fill="none" stroke="'
          + st.outline + '" stroke-width="' + n2(w + (+st.outlineW || 0) * 2) + '"/>');
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rc) + '" fill="none" stroke="'
          + color + '" stroke-width="' + n2(w) + '"/>');
        return;
      }
      const a1 = a0 + 360 * frac;
      const p1 = pt(a0, rc);
      const p2 = pt(a1, rc);
      const large = (a1 - a0) > 180 ? 1 : 0;
      const d = 'M' + n2(p1[0]) + ' ' + n2(p1[1]) + ' A' + n2(rc) + ' ' + n2(rc) + ' 0 ' + large + ' 1 '
        + n2(p2[0]) + ' ' + n2(p2[1]);
      out.push('<path d="' + d + '" fill="none" stroke="' + st.outline + '" stroke-width="'
        + n2(w + (+st.outlineW || 0) * 2) + '" stroke-linecap="' + st.cap + '"/>');
      out.push('<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="' + n2(w)
        + '" stroke-linecap="' + st.cap + '"/>');
    });

    /* 中心：组名 + 圆角胶囊（按条数整体居中） */
    const pillH = +st.pillH || 26;
    const itemH = pillH + st.groupLetterSize + 14;
    const blockH = n * itemH - 14;
    let y = cy - blockH / 2;
    data.groups.forEach((g, i) => {
      const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
      const v = (data.values[i] || [])[fi] || 0;
      const base = (st.fracMode === 'frame' ? frameMax : data.vmax) || 1;
      const pct = (v / base) * 100;
      let txt;
      if (st.labelMode === 'value') txt = String(v);
      else if (st.labelMode === 'both') txt = v + '（' + pct.toFixed(2) + '%）';
      else txt = pct.toFixed(2) + '%';

      const ly = y + st.groupLetterSize;
      out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.groupLetterSize
        + '" fill="' + st.groupLetterColor + '" text-anchor="middle">' + esc(g) + '</text>');
      const pillW = txt.length * st.labelSize * 0.62 + (+st.pillPad || 12) * 2;
      const py = ly + 5;
      out.push('<rect x="' + n2(cx - pillW / 2) + '" y="' + n2(py) + '" width="' + n2(pillW) + '" height="'
        + n2(pillH) + '" rx="' + n2(pillH / 2) + '" ry="' + n2(pillH / 2) + '" fill="#FFFFFF" stroke="'
        + color + '" stroke-width="2"/>');
      out.push('<text x="' + n2(cx) + '" y="' + n2(py + pillH / 2 + st.labelSize * 0.36) + '" font-size="'
        + st.labelSize + '" fill="' + color + '" text-anchor="middle" font-weight="700">'
        + esc(txt) + '</text>');
      y += itemH;
    });

    /* 当前帧名（右下角小字，方便看动画走到哪一年） */
    if (st.showFrame) {
      out.push('<text x="' + n2(W - 16) + '" y="' + n2(H - 14) + '" font-size="' + (st.frameSize || 13)
        + '" fill="#8A93A0" text-anchor="end">' + esc(data.frames[fi]) + '</text>');
    }

    out.push('</svg>');
    data.frameUsed = fi;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['group'].concat(data.frames).join(',')];
    data.groups.forEach((g, i) => lines.push([g].concat(data.values[i]).join(',')));
    return lines.join('\n');
  }

  root.JADE = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
