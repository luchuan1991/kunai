/* 3D 面积图内核（3D area chart / 3D filled curtain）
 *
 * 形态（对齐平台卡片）：
 *   每个系列是一块立在深度方向上的「幕布」：面积从 z=0 填到折线，幕布顶部压一条同色描边；
 *   系列按深度依次向后排，后画的先画（画家算法），前面的挡住后面的；
 *   z 轴带刻度与标题、x 轴标签在深度最前面、系列名标在深度轴末端（像原图的 Bob/Tom/Joe）。
 *
 * 投影口径（从平台截图反推）：
 *   x 轴每步 ≈ (+120, +20) px、深度每步 ≈ (+80, −87) px、z 每单位 ≈ 54 px，
 *   三者都是线性轴测；平台用的是透视图（x 间距 118→129 递增、深度间距 72 < 120），
 *   这里用轴测近似 —— 角度可调（depthDX / depthDY / zScale），观感一致但不做像素级复刻。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    /* 原图配色：前 → 后 依次取样 */
    original: {
      name: '原图配色',
      colors: ['#FE7F0E', '#AEC6E8', '#1F78B4', '#F2C14E', '#7FB3D5', '#C0392B'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    cool: {
      name: '冷色渐变',
      colors: ['#1B4F72', '#2E86C1', '#5DADE2', '#85C1E9', '#AED6F1', '#D6EAF8'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],          /* 逐系列覆盖色（截图里 Bob/Tom/Joe 各一个取色器）；空 = 用配色方案 */
    /* 视角：x 每步的屏幕位移（相对单位）、深度每步的屏幕位移、z 每单位的长度 */
    xStep: 1,
    xSlant: 0.17,      /* x 轴向右下倾 */
    depthDX: 0.62,     /* 深度向右偏 */
    depthDY: -0.42,    /* 深度向上抬（负值） */
    zScale: 0.42,      /* 每单位 z 的像素（相对单位） */
    zHeadroom: 1.4,    /* z 轴上限 = 数据最大值 × 1.4 再取整（原图 max 5 → 轴到 7，与截图一致） */
    zStep: 0,          /* 0 = 自动 */
    fillAlpha: 1,
    edgeWidth: 1.2,
    edgeDark: 0.72,    /* 描边 = 本色 × 这个系数（更暗） */
    box: true,         /* 背面墙 / 地面网格 */
    boxColor: '#E6E6E6',
    axisColor: '#9A9A9A',
    tickSize: 10,
    tickColor: '#4A4A4A',
    xLabel: true,
    xLabelSize: 10,
    seriesLabel: true, /* 系列名标在深度轴末端 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 760,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => {
      const n = Math.max(0, Math.min(255, Math.round(v)));
      return ('0' + n.toString(16)).slice(-2);
    }).join('');
  }
  function shade(hex, k) {
    return rgb2hex(hex2rgb(hex).map((v) => v * k));
  }
  function fmtTick(v) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10);
  }

  /* 宽表：**第一列是系列名，表头其余是 x 类别**
   * （这张卡片与「折线面积图」相反：那里系列在列、这里系列在行 —— 因为每块幕布就是一行数据）
   *
   * 例：
   *   name | a  b  c  d  e
   *   A    | 2  3  2  4  5
   *   B    | 1  2  5  3  4
   */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));
    if (!rows.length) return { cats: [], series: [], nSeries: 0, nCat: 0, vmax: 0, skipped: 0, empty: true };

    const head = rows[0] || [];
    /* 第二格是文字 → 第一行是表头（a/b/c…）；是数值 → 无表头，类别自动命名 */
    const hasHead = head.length >= 2 && !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows;
    const nCol = Math.max(...rows.map((r) => r.length));

    const cats = [];
    for (let j = 1; j < nCol; j++) {
      cats.push(hasHead ? (String(head[j] == null ? '' : head[j]).trim() || ('c' + j)) : 'c' + j);
    }

    const series = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      const vals = [];
      for (let j = 1; j < nCol; j++) vals.push(isNum(r[j]) ? +r[j] : NaN);
      series.push({ name: nm, vals });
    });

    let vmax = 0;
    let vmin = 0;
    series.forEach((s) => s.vals.forEach((v) => {
      if (!isFinite(v)) return;
      if (v > vmax) vmax = v;
      if (v < vmin) vmin = v;
    }));

    return {
      cats, series, nSeries: series.length, nCat: cats.length,
      vmax, vmin, skipped, empty: !cats.length || !series.length,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 760);
    const H = Math.max(240, +st.height || 520);
    const out = [];
    const n = data.nCat;          /* x 方向点数 */
    const S = data.nSeries;       /* 深度方向系列数 */

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第一列 x 类别，其余每列一个系列）</text></svg>');
      return out.join('');
    }

    /* ---- z 轴上限与刻度 ---- */
    const pal = PALETTES[st.palette] || PALETTES.original;
    const hr = isFinite(+st.zHeadroom) && +st.zHeadroom >= 1 ? +st.zHeadroom : 1.15;
    const want = (data.vmax > 0 ? data.vmax : 1) * hr;
    const zStepAuto = niceStep(want, 7);
    const step = +st.zStep > 0 ? +st.zStep : zStepAuto;
    const zTop = Math.max(step, Math.ceil(want / step - 1e-9) * step);
    const ticks = [];
    for (let v = 0; v <= zTop + 1e-9; v += step) ticks.push(+v.toFixed(10));

    /* ---- 版面：先算包围盒，再整体缩放平移 ---- */
    const ax = +st.xStep || 1;
    const aslant = +st.xSlant;
    const bdx = +st.depthDX;
    const bdy = +st.depthDY;
    const bz = +st.zScale;

    const padT = 18;
    let top = padT;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    const padB = st.xLabel ? st.xLabelSize * 2.6 : 14;
    const padL = 44;
    const padR = st.seriesLabel ? 56 : 18;
    const plotW = Math.max(60, W - padL - padR);
    const plotH = Math.max(60, H - top - padB);

    /* 相对单位下的包围盒 */
    const rx = (n > 1 ? (n - 1) * ax : ax) + (S > 1 ? (S - 1) * bdx : 0);
    const ryUp = (S > 1 ? Math.abs((S - 1) * bdy) : 0) + zTop * bz;
    const ryDown = (n > 1 ? (n - 1) * aslant : 0);
    const k = Math.min(plotW / Math.max(1e-6, rx), plotH / Math.max(1e-6, ryUp + ryDown));

    const ox = padL;
    const oy = top + ryUp * k;   /* z=0、x=0、s=0 的屏幕原点 */

    /* 投影：i 沿 x 轴（每步右移 + 下倾）、s 沿深度轴（每步右移 + 上抬，bdy 为负）、z 竖直 */
    const P = (i, s, z) => [
      ox + (i * ax + s * bdx) * k,
      oy + (i * aslant + s * bdy) * k - z * bz * k,
    ];

    const zAxis0 = P(0, 0, 0);

    /* ---- 背面墙 + 地面网格（先画，压在最底下） ---- */
    if (st.box) {
      const grid = [];
      /* 背面墙：深度最靠后那一层（s = S-1） */
      const sBack = S - 1;
      ticks.forEach((v) => {
        const a = P(0, sBack, v); const b = P(n - 1, sBack, v);
        grid.push('<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
          + '" y2="' + b[1].toFixed(1) + '" stroke="' + st.boxColor + '" stroke-width="1"/>');
      });
      for (let i = 0; i < n; i++) {
        const a = P(i, sBack, 0); const b = P(i, sBack, zTop);
        grid.push('<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
          + '" y2="' + b[1].toFixed(1) + '" stroke="' + st.boxColor + '" stroke-width="1"/>');
      }
      /* 地面：每个系列深度画一条 x 向线，每个 x 位置画一条深度向线 */
      for (let s = 0; s < S; s++) {
        const a = P(0, s, 0); const b = P(n - 1, s, 0);
        grid.push('<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
          + '" y2="' + b[1].toFixed(1) + '" stroke="' + st.boxColor + '" stroke-width="1"/>');
      }
      for (let i = 0; i < n; i++) {
        const a = P(i, 0, 0); const b = P(i, S - 1, 0);
        grid.push('<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
          + '" y2="' + b[1].toFixed(1) + '" stroke="' + st.boxColor + '" stroke-width="1"/>');
      }
      out.push('<g>' + grid.join('') + '</g>');
    }

    /* ---- z 轴（画在最前面那层的左端） ---- */
    const zt = P(0, 0, zTop);
    out.push('<line x1="' + zAxis0[0].toFixed(1) + '" y1="' + zAxis0[1].toFixed(1) + '" x2="' + zt[0].toFixed(1)
      + '" y2="' + zt[1].toFixed(1) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
    ticks.forEach((v) => {
      const p = P(0, 0, v);
      out.push('<text x="' + (p[0] - 7).toFixed(1) + '" y="' + (p[1] + st.tickSize * 0.36).toFixed(1)
        + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="end">'
        + fmtTick(v) + '</text>');
    });

    /* ---- 系列：从后往前画（画家算法，前面的遮住后面的） ---- */
    const drawList = [];
    for (let si = S - 1; si >= 0; si--) drawList.push(si);

    drawList.forEach((si) => {
      const s = data.series[si];
      const override = Array.isArray(st.colors) && st.colors[si] ? st.colors[si] : '';
      const base = override || pal.colors[si % pal.colors.length];
      const fill = +st.fillAlpha < 1
        ? 'fill-opacity="' + Math.max(0, Math.min(1, +st.fillAlpha)) + '"' : '';

      /* 逐段（缺测断开）构面 */
      let seg = [];
      const segs = [];
      s.vals.forEach((v, i) => {
        if (isFinite(v)) seg.push([i, v]);
        else if (seg.length) { segs.push(seg); seg = []; }
      });
      if (seg.length) segs.push(seg);

      segs.forEach((pts) => {
        if (!pts.length) return;
        const p0 = P(pts[0][0], si, 0);
        const d = ['M' + p0[0].toFixed(2) + ' ' + p0[1].toFixed(2)]
          .concat(pts.map((q) => {
            const p = P(q[0], si, q[1]);
            return 'L' + p[0].toFixed(2) + ' ' + p[1].toFixed(2);
          }))
          .concat((() => {
            const pl = P(pts[pts.length - 1][0], si, 0);
            return ['L' + pl[0].toFixed(2) + ' ' + pl[1].toFixed(2), 'Z'];
          })()).join(' ');
        out.push('<path d="' + d + '" fill="' + base + '" ' + fill + '/>');
        /* 顶部描边（数据线） */
        if (+st.edgeWidth > 0 && pts.length > 1) {
          const dl = 'M' + pts.map((q) => {
            const p = P(q[0], si, q[1]);
            return p[0].toFixed(2) + ' ' + p[1].toFixed(2);
          }).join(' L');
          out.push('<path d="' + dl + '" fill="none" stroke="' + shade(base, +st.edgeDark || 0.72)
            + '" stroke-width="' + st.edgeWidth + '" stroke-linejoin="round"/>');
        }
      });
    });

    /* ---- x 轴标签（标在最前面那一层的下方） ---- */
    if (st.xLabel) {
      data.cats.forEach((c, i) => {
        const p = P(i, 0, 0);
        out.push('<text x="' + p[0].toFixed(1) + '" y="' + (p[1] + st.xLabelSize * 1.7).toFixed(1)
          + '" font-size="' + st.xLabelSize + '" fill="' + st.tickColor + '" text-anchor="middle">'
          + esc(c) + '</text>');
      });
    }

    /* ---- 系列名：标在深度轴末端（最后一个 x、z=0） ---- */
    if (st.seriesLabel) {
      data.series.forEach((s, si) => {
        const p = P(n - 1, si, 0);
        out.push('<text x="' + (p[0] + 8).toFixed(1) + '" y="' + (p[1] + st.tickSize * 0.9).toFixed(1)
          + '" font-size="' + st.tickSize + '" fill="#555555">' + esc(s.name) + '</text>');
      });
    }

    out.push('</svg>');
    data.zTop = zTop;
    data.zStep = step;
    data.ticks = ticks;
    data.scale = k;
    return out.join('');
  }

  function toCsv(data) {
    /* 行 = 系列、列 = x 类别，与入参同形，导出后能直接再上传 */
    const lines = [['Name'].concat(data.cats).join(',')];
    data.series.forEach((s) => {
      lines.push([s.name].concat(s.vals.map((v) => (isFinite(v) ? v : ''))).join(','));
    });
    return lines.join('\n');
  }

  root.TRA = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, shade, niceStep };
})(typeof window !== 'undefined' ? window : this);
