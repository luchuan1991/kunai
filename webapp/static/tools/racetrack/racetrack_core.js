/* 跑道图（环形跑道图 / 蚊香图）内核 —— RTK
 *
 * 一个变量一圈，从 12 点起顺时针转，弧长 = 数值占满圈的比例。
 * 结构（截图量的，外径归一到 1.0）：
 *   - 孔 0.248、环宽 0.077、环间白缝 0.007，第一圈在内、最后一行在最外；
 *   - 每圈底下有一条**浅灰整圈跑道**，有值的那段用本圈颜色覆盖；
 *   - 弧的两端是**径向平口**（不是圆头），从 0% 那条竖线开始；
 *   - 外圈外面每 5% 一条小刻度 + 百分比标签（水平），0% 在正上方；
 *   - 圈名写在 12 点那条线的左侧、本圈中径处，右对齐，格式「名字- 值%」。
 *
 * 配色实测（由内到外九环，色值取自弧的中点）：
 *   #F78181 #FAAC58 #F7FE2E #9AFE2E #81F7BE #819FF7 #BE81F7 #E2A9F3 #F5A9BC
 * 弧端角度实测：10%→31°、20%→70°、30%→109°、50%→183°、90%→323°，
 * 与「值 × 3.6°」的偏差 ≤3°（截图自身渲染误差），按线性 0…100% ⇒ 0…360° 还原。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* 圆环 */
    startDeg: 0,          /* 0 = 12 点方向 */
    clockwise: true,
    holeR: 0.248,         /* 孔半径 / 外径 */
    ringW: 0.077,         /* 每圈宽度 / 外径 */
    ringGap: 0.007,       /* 圈间白缝 / 外径 */
    track: true,          /* 浅色整圈跑道 */
    trackColor: '#F7F8FB',
    /* 坐标轴 */
    axisMax: 100,         /* 百分比轴，默认满圈 = 100% */
    tickStep: 5,
    showTick: true,
    tickLen: 0.018,       /* 刻度线长 / 外径 */
    tickColor: '#8A9099',
    tickSize: 11,
    tickRotate: false,    /* 关 = 全部水平（原图如此） */
    tickColorText: '#333333',
    frame: true,          /* 最外那圈细线 */
    /* 圈名 */
    showRingLabel: true,
    labelMode: 'name-value',   /* name-value / name / value */
    labelSep: '- ',
    labelSize: 12,
    labelColor: '#222222',
    labelDx: 6,           /* 名字与 12 点竖线的间距（像素） */
    /* 标题 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2A2F3A',
    subText: '',
    subSize: 11,
    /* 颜色 */
    palette: 'original',
    ringColors: [],
    /* 其它 */
    pctDigits: 0,         /* 百分比小数位 */
    plotScale: 1,
  };

  const PALETTES = {
    original: ['#F78181', '#FAAC58', '#F7FE2E', '#9AFE2E', '#81F7BE',
      '#819FF7', '#BE81F7', '#E2A9F3', '#F5A9BC', '#E6B0AA', '#A9DFBF'],
    pastel: ['#8ECAE6', '#A2D2FF', '#BDE0FE', '#CDB4DB', '#FFC8DD', '#FFAFCC',
      '#FFB703', '#FB8500', '#90BE6D', '#43AA8B'],
    vivid: ['#E41A1C', '#FF7F00', '#FFD92F', '#A6D854', '#4DAF4A',
      '#377EB8', '#984EA3', '#F781BF', '#999999', '#66C2A5'],
    mono: ['#08306B', '#08519C', '#2171B5', '#4292C6', '#6BAED6',
      '#9ECAE1', '#C6DBEF', '#DEEBF7', '#F0F4F9'],
  };
  const PALETTE_NAMES = {
    original: '原图取色（九色柔和彩虹）',
    pastel: '粉彩十色',
    vivid: '高对比十色',
    mono: '单色渐变（深→浅）',
  };

  const isNum = (v) => {
    if (v == null || v === '') return false;
    if (typeof v === 'number') return isFinite(v);
    const s = String(v).trim().replace(/[%,，\s]/g, '');
    return s !== '' && isFinite(+s);
  };
  const num = (v) => (typeof v === 'number' ? v : +String(v).trim().replace(/[%,，\s]/g, ''));
  const n2 = (v) => { const r = Math.round(v * 100) / 100; return Object.is(r, -0) ? 0 : r; };
  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function fmtPct(v, dec) {
    const d = Math.max(0, Math.min(4, dec == null ? 0 : dec));
    const s = (+v).toFixed(d);
    return (d ? s : String(Math.round(+v * 1e6) / 1e6)) + '%';
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const nCol = (rows[0] || []).length;
    if (nCol < 2) throw new Error('至少要 2 列：变量名 / 百分比');

    const hasHead = !isNum((rows[0] || [])[1]);
    const body = hasHead ? rows.slice(1) : rows.slice();
    const items = [];
    let skipped = 0, vmax = 0;

    body.forEach((r) => {
      if (!r || !r.length) { skipped++; return; }
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm || !isNum(r[1])) { skipped++; return; }
      let v = num(r[1]);
      if (!(v >= 0)) { skipped++; return; }
      if (v > vmax) vmax = v;
      items.push({ name: nm, v });
    });
    if (!items.length) throw new Error('没有可用的行：名称与数值都要有');
    return { items, n: items.length, vmax, skipped, hasHead };
  }

  function colorsOf(st, n) {
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    for (let i = 0; i < n; i++) {
      const c = Array.isArray(st.ringColors) ? st.ringColors[i] : null;
      out.push(c || pal[i % pal.length]);
    }
    return out;
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const o = opt || {};
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const s = Math.max(0.3, +st.plotScale || 1);
    const colors = colorsOf(st, data.n);
    const out = [];

    const axisMax = +st.axisMax > 0 ? +st.axisMax : Math.max(100, Math.ceil(data.vmax));
    const step = +st.tickStep > 0 ? +st.tickStep : 5;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + n2(W) + '" height="' + n2(H)
      + '" viewBox="0 0 ' + n2(W) + ' ' + n2(H) + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + n2(W) + '" height="' + n2(H) + '" fill="#FFFFFF"/>');

    let top = 12;
    const titleText = st.titleText || o.title || '';
    if (titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.titleSize || 15) * 0.95) + '" font-size="'
        + (+st.titleSize || 15) + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="700">'
        + esc(titleText) + '</text>');
      top += (+st.titleSize || 15) * 1.6;
    }
    if (st.subText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.subSize || 11) * 0.9) + '" font-size="'
        + (+st.subSize || 11) + '" fill="#8B94A5" text-anchor="middle">' + esc(st.subText) + '</text>');
      top += (+st.subSize || 11) * 1.7;
    }

    /* 半径：外面要放百分比标签 */
    const padOut = (+st.tickSize || 11) * 2.6 + (+st.tickLen || 0.018) * 100;
    const cx = W / 2;
    const cy = top + (H - top - 8) / 2;
    const R = Math.max(60, Math.min(W / 2, (H - top - 8) / 2) - padOut * 0.55) * s;

    const rHole = R * Math.max(0.02, Math.min(0.7, +st.holeR || 0.248));
    const ringW = R * Math.max(0.005, Math.min(0.3, +st.ringW || 0.077));
    const gap = R * Math.max(0, Math.min(0.1, +st.ringGap || 0.007));
    const pitch = ringW + gap;

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    /* 圆弧（描边式，两端平口，与原图一致） */
    const arc = (r, a0, a1) => {
      const A = ptOf(a0, r), B = ptOf(a1, r);
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      return 'M' + n2(A[0]) + ' ' + n2(A[1]) + 'A' + n2(r) + ' ' + n2(r) + ' 0 ' + large + ' ' + sweep
        + ' ' + n2(B[0]) + ' ' + n2(B[1]);
    };

    /* ---- 圈：跑道 + 值弧 ---- */
    data.items.forEach((it, i) => {
      const rMid = rHole + ringW / 2 + i * pitch;
      if (st.track) {
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rMid) + '" fill="none" stroke="'
          + st.trackColor + '" stroke-width="' + n2(ringW) + '"/>');
      }
      const frac = Math.max(0, Math.min(1, it.v / axisMax));
      if (frac <= 0) return;
      const a1 = A0 + dir * 360 * frac;
      if (frac >= 0.9999) {
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rMid) + '" fill="none" stroke="'
          + colors[i % colors.length] + '" stroke-width="' + n2(ringW) + '"><title>' + esc(it.name) + '：'
          + fmtPct(it.v, st.pctDigits) + '</title></circle>');
      } else {
        out.push('<path d="' + arc(rMid, A0, a1) + '" fill="none" stroke="' + colors[i % colors.length]
          + '" stroke-width="' + n2(ringW) + '" stroke-linecap="butt"><title>' + esc(it.name) + '：'
          + fmtPct(it.v, st.pctDigits) + '</title></path>');
      }
    });

    /* ---- 最外细框 + 刻度 + 百分比标签 ---- */
    if (st.frame) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
        + st.tickColor + '" stroke-width="0.8" stroke-opacity="0.75"/>');
    }
    if (st.showTick) {
      const nTick = Math.floor(axisMax / step + 1e-9);
      for (let k = 0; k <= nTick; k++) {
        const v = k * step;
        const a = A0 + dir * 360 * (v / axisMax);
        if (k === nTick) continue;          /* 满圈那根与起点重合，不重复画 */
        const p0 = ptOf(a, R);
        const p1 = ptOf(a, R * (1 + (+st.tickLen || 0.018)));
        out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="' + n2(p1[1])
          + '" stroke="' + st.tickColor + '" stroke-width="1"/>');
        const pt = ptOf(a, R * (1 + (+st.tickLen || 0.018)) + (+st.tickSize || 11) * 0.7);
        let rot = st.tickRotate ? a : 0;
        if (rot > 90 && rot < 270) rot -= 180;
        const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(pt[0]) + ' ' + n2(pt[1]) + ')"' : '';
        out.push('<text x="' + n2(pt[0]) + '" y="' + n2(pt[1] + (+st.tickSize || 11) * 0.34)
          + '" font-size="' + (+st.tickSize || 11) + '" fill="' + st.tickColorText
          + '" text-anchor="middle"' + tf + '>' + fmtPct(v, 0) + '</text>');
      }
    }

    /* ---- 圈名：12 点竖线左侧、本圈中径、右对齐 ---- */
    if (st.showRingLabel) {
      data.items.forEach((it, i) => {
        const rMid = rHole + ringW / 2 + i * pitch;
        let txt;
        if (st.labelMode === 'name') txt = it.name;
        else if (st.labelMode === 'value') txt = fmtPct(it.v, st.pctDigits);
        else txt = it.name + (st.labelSep == null ? '- ' : st.labelSep) + fmtPct(it.v, st.pctDigits);
        const p = ptOf(A0, rMid);
        out.push('<text x="' + n2(p[0] - (+st.labelDx || 6)) + '" y="' + n2(p[1] + (+st.labelSize || 12) * 0.34)
          + '" font-size="' + (+st.labelSize || 12) + '" fill="' + st.labelColor
          + '" text-anchor="end">' + esc(txt) + '</text>');
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,value'];
    data.items.forEach((it) => lines.push([it.name, it.v].join(',')));
    return '\ufeff' + lines.join('\n');
  }

  root.RTK = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, render, toCsv, fmtPct, colorsOf,
  };
})(typeof window !== 'undefined' ? window : this);
