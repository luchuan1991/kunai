/* 成比例面积图内核（proportional area chart）
 *
 * 形态（对齐平台卡片）：
 *   一行若干图形，图形中心排在同一水平线上，形心等距；
 *   图形尺寸与数值成比例，每个图形正上方一个名称标签；无坐标轴、无网格、无图例。
 *
 * 尺寸口径（从平台截图实测反推）：
 *   直径 32 / 29 / 52 / 80 px 对应 10 / 9 / 16 / 25，
 *   r/v 分别为 1.60 / 1.67 / 1.625 / 1.60（含最小的 4 → r≈6.25, r/v≈1.56），
 *   即 r = v / vmax × rMax —— **半径线性**、过原点。
 *   注意：这种口径下面积是数值的平方关系，所以卡片叫「面积图」但视觉放大是平方级的；
 *   需要严格「面积正比」时切到 scaleMode='area'（r ∝ √v）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    /* 原图配色：逐圆从圆心采样 */
    original: {
      name: '原图配色',
      colors: ['#2E2EFE', '#000000', '#7401DF', '#FE2EF7', '#DF0101',
        '#00A000', '#FF8C00', '#00CED1', '#8B4513', '#FF69B4'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    soft: {
      name: '柔和六色',
      colors: ['#6BAED6', '#FDAE6B', '#74C476', '#FB6A4A', '#9E9AC8', '#969696'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    shape: 'circle',      /* circle | rect */
    scaleMode: 'linear',  /* linear（原图口径，r∝v）/ area（面积正比，r∝√v） */
    sizeScale: 1,         /* 整体缩放系数 */
    maxRadius: 0,         /* 0 = 自动（按格子宽与带高取小） */
    minRadius: 1.4,       /* 下限：值为 0 也留一点，否则看不见 */
    rectCorner: 0,        /* 矩形圆角 */
    outline: false,
    outlineColor: '#FFFFFF',
    outlineWidth: 1,
    colorMode: 'byItem',  /* byItem = 每个图形一个色（原图）；single = 统一色 */
    singleColor: '#2E2EFE',
    palette: 'original',
    label: true,
    labelMode: 'name',    /* name | nameValue */
    labelSize: 12,
    labelColor: '#1A1A1A',
    labelGap: 10,         /* 标签底边到图形顶端的间距 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 880,
    height: 360,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  /* 两位有效数字：数值标签别写成 10.0000 这种 */
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const a = Math.abs(v);
    if (a === 0) return '0';
    if (a >= 1000) return String(Math.round(v));
    if (a >= 100) return String(Math.round(v * 10) / 10);
    if (a >= 1) return String(Math.round(v * 100) / 100);
    return String(+v.toPrecision(2));
  }

  /* 支持两种输入：
   * ① 平台原样（两行转置）：第一行 name / typeA / typeB …，第二行 value / 10 / 4 …
   * ② 长表：name,value 各占一行
   *
   * 两种都试着解析一遍，取「成功条目更多」的那个（并列时优先转置，即平台默认）。
   * 这样脏数据不会把格式判断带偏 —— 单个格子写错时仍按原格式读，只跳过那一项。
   */
  function pickTransposed(head, second) {
    const items = []; let skipped = 0;
    const n = Math.min(head.length, second.length);
    for (let j = 1; j < n; j++) {
      const nm = String(head[j] == null ? '' : head[j]).trim();
      if (!nm) { skipped++; continue; }
      if (!isNum(second[j])) { skipped++; continue; }
      const v = +second[j];
      if (v < 0) { skipped++; continue; }
      items.push({ name: nm, value: v });
    }
    return { items, skipped };
  }

  function pickLong(rows) {
    const items = []; let skipped = 0;
    const head = rows[0] || [];
    /* 第二列是数值 → 第一行就是数据（无表头）；第二列是文字 → 第一行当表头跳过 */
    const start = (head.length >= 2 && !isNum(head[1])) ? 1 : 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i];
      if (!r || r.length < 2) { skipped++; continue; }
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; continue; }
      if (!isNum(r[1])) { skipped++; continue; }
      const v = +r[1];
      if (v < 0) { skipped++; continue; }
      items.push({ name: nm, value: v });
    }
    return { items, skipped };
  }

  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));

    const head = rows[0] || [];
    const second = rows[1] || [];
    const canTranspose = rows.length === 2 && head.length >= 2 && second.length >= 2;

    let layout = 'long';
    let res;
    if (canTranspose) {
      const t = pickTransposed(head, second);
      const l = pickLong(rows);
      if (t.items.length >= l.items.length) { res = t; layout = 'transposed'; }
      else res = l;
    } else {
      res = pickLong(rows);
    }

    const items = res.items;
    let vmax = 0;
    let vmin = Infinity;
    items.forEach((it) => {
      if (it.value > vmax) vmax = it.value;
      if (it.value < vmin) vmin = it.value;
    });
    if (!items.length) vmin = 0;

    return {
      items, n: items.length, vmax, vmin: isFinite(vmin) ? vmin : 0,
      skipped: res.skipped, layout, empty: items.length === 0,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(240, +st.width || 880);
    const H = Math.max(160, +st.height || 420);
    const n = data.n || 0;
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!n) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（需要 name + 一个非负数值）</text></svg>');
      data.rMax = 0;
      return out.join('');
    }

    const padL = 24, padR = 24, padB = 20;
    let top = 18;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    /* 垂直布局：把「标签 + 一行图形」当成一个整块，在可用高度里居中。
     * 标签紧贴最大圆的上沿（平台原图就是这样，不是浮在画布顶部）。 */
    const availH = Math.max(60, H - top - padB);
    const labelBlockH = st.label ? st.labelSize * 1.5 + st.labelGap : 0;
    const plotW = W - padL - padR;
    const slotW = plotW / n;

    /* 最大半径：不超过格宽的 30%、也不超过可用高度里除标签外的一半（原图 r/slot ≈ 0.27） */
    const autoR = Math.min(slotW * 0.30, (availH - labelBlockH) * 0.46);
    const rMax = (+st.maxRadius > 0 ? +st.maxRadius : autoR) * (isFinite(+st.sizeScale) ? +st.sizeScale : 1);
    const blockH = labelBlockH + 2 * rMax;
    const blockTop = top + Math.max(0, (availH - blockH) / 2);
    const labelY = blockTop + st.labelSize;
    const cy = blockTop + labelBlockH + rMax;
    const vmax = data.vmax > 0 ? data.vmax : 1;
    const scale = st.scaleMode === 'area';

    data.items.forEach((it, i) => {
      const cx = padL + slotW * (i + 0.5);
      let r = (scale ? Math.sqrt(it.value / vmax) : it.value / vmax) * rMax;
      if (!isFinite(r) || r < 0) r = 0;
      /* 只有真正 >0 的值才走最小半径兜底；0 就画不出来（标签仍在，不会凭空多一个点） */
      if (it.value > 0) r = Math.max(r, +st.minRadius || 0);
      const color = st.colorMode === 'single'
        ? st.singleColor : pal.colors[i % pal.colors.length];
      const stroke = st.outline
        ? ' stroke="' + st.outlineColor + '" stroke-width="' + st.outlineWidth + '"' : '';

      if (r <= 0) {
        it.r = 0; it.cx = cx;
        if (st.label) {
          const t0 = st.labelMode === 'nameValue'
            ? it.name + ' (' + fmtNum(it.value) + ')' : it.name;
          out.push('<text x="' + cx.toFixed(2) + '" y="' + labelY.toFixed(2) + '" font-size="'
            + st.labelSize + '" fill="' + st.labelColor + '" text-anchor="middle" font-weight="600">'
            + esc(t0) + '</text>');
        }
        return;
      }
      if (st.shape === 'rect') {
        const side = r * 2;
        const rx = +st.rectCorner > 0 ? ' rx="' + Math.min(+st.rectCorner, r) + '"' : '';
        out.push('<rect x="' + (cx - r).toFixed(2) + '" y="' + (cy - r).toFixed(2)
          + '" width="' + side.toFixed(2) + '" height="' + side.toFixed(2) + '" fill="' + color
          + '"' + rx + stroke + '/>');
      } else {
        out.push('<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + r.toFixed(2)
          + '" fill="' + color + '"' + stroke + '/>');
      }

      if (st.label) {
        const txt = st.labelMode === 'nameValue'
          ? it.name + ' (' + fmtNum(it.value) + ')' : it.name;
        out.push('<text x="' + cx.toFixed(2) + '" y="' + labelY.toFixed(2) + '" font-size="'
          + st.labelSize + '" fill="' + st.labelColor + '" text-anchor="middle" font-weight="600">'
          + esc(txt) + '</text>');
      }

      it.r = r;
      it.cx = cx;
    });

    out.push('</svg>');
    data.rMax = rMax;
    data.cy = cy;
    data.scaleMode = scale ? 'area' : 'linear';
    data.shape = st.shape === 'rect' ? 'rect' : 'circle';
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,value,radius,share'];
    const total = data.items.reduce((s, it) => s + (isFinite(it.value) ? it.value : 0), 0);
    data.items.forEach((it) => {
      const share = total > 0 ? (it.value / total) : 0;
      lines.push([it.name, it.value,
        isFinite(it.r) ? it.r.toFixed(2) : '', share.toFixed(4)].join(','));
    });
    return lines.join('\n');
  }

  root.PPA = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, fmtNum };
})(typeof window !== 'undefined' ? window : this);
