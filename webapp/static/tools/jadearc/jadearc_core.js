/* =====================================================================
 * jadearc_core.js —— 玉块图（放射弧／径向导弧）
 * 挂载：root.JAR
 *
 * 一行一个环：最外圈是第一条数据，各环从 12 点方向起**顺时针**各扫一段，
 * 弧长 = 数值 × 固定比例（不是占合计的份额）；环端圆头，标签写在起点左侧。
 *
 * 口径（从截图反推）：
 *   圆心 (591.8, 467.3)、最外环外径 265.5；六条弧中径 253.5 / 214.5 / 175.5 / 137 / 99 / 60，
 *   节距 38.7、环厚 25（=0.094R）、环间白缝 13.7（=0.052R）。
 *   六条弧实测跨度 256.0 / 198.6 / 178.4 / 134.3 / 93.0 / 76.0，
 *   与数值 76/59/53/40/28/23 拟合得 **跨度 = 3.40×值 − 2.1**（逐条误差 <1°）→
 *   弧长按数值线性铺开、靠 3.4°/单位，最大值 76 扫 258°；**不是** value/合计×360
 *   （那样 A 只有 98°，与图不符）。
 * ===================================================================== */
(function (root) {
  'use strict';

  var DEFAULT_STYLE = {
    width: 820,
    height: 760,
    scale: 1,
    offsetX: 0,
    offsetY: 0,

    /* 环的几何：都相对最外环半径 R */
    ringThick: 0.094,      /* 环厚 / R（截图 25/265.5） */
    ringGap: 0.052,        /* 环间白缝 / R（13.7/265.5） */

    /* 弧 */
    startDeg: 0,           /* 0 = 12 点方向 */
    clockwise: true,
    sweepMode: 'value',    /* value = 数值 × 比例（原图如此）；share = 占合计的比例 × 360 */
    maxSweep: 256,         /* value 模式下，最大值扫过的角度（原图 76 → 实测 256°） */
    arcCap: 'round',       /* round = 圆头（原图）；butt = 平头 */

    /* 颜色：Tableau 10 实测值 */
    colors: ['#E25659', '#77B8B4', '#58A24D', '#F28F27', '#EFCA46', '#4E7AA9'],
    opacity: 1,

    /* 标签 */
    labelShow: true,
    showName: true,
    showN: true,
    showPct: true,
    pctDigits: 1,
    labelRatio: 0.86,      /* 字号 = 环厚 × 该倍数（截图量得 21/25 ≈ 0.85） */
    labelGap: 0.10,        /* 文字右端与弧端之间再留多少（相对 R） */
    labelColorFromRing: true,
    labelColor: '#333333',

    /* 标题 */
    title: '',
    titleSize: 16,
    titleColor: '#111111'
  };

  var PALETTE_NAMES = {
    original: '原图（Tableau 10）',
    set2: 'Set2 柔彩',
    dark2: 'Dark2 深色',
    jama: 'JAMA 灰蓝',
    warm: '暖色阶'
  };

  var PALETTES = {
    original: ['#E25659', '#77B8B4', '#58A24D', '#F28F27', '#EFCA46', '#4E7AA9',
      '#B07AA1', '#9C755F', '#EDC948', '#76B7B2'],
    set2: ['#66C2A5', '#FC8D62', '#8DA0CB', '#E78AC3', '#A6D854', '#FFD92F', '#E5C494', '#B3B3B3'],
    dark2: ['#1B9E77', '#D95F02', '#7570B3', '#E7298A', '#66A61E', '#E6AB02', '#A6761D', '#666666'],
    jama: ['#374E55', '#DF8F44', '#00A1D5', '#B24745', '#79AF97', '#6A6599', '#80796B'],
    warm: ['#B2182B', '#D6604D', '#F4A582', '#FDDBC7', '#2166AC', '#4393C3', '#92C5DE']
  };

  function isNum(v) {
    return v !== null && v !== undefined && v !== '' && isFinite(+v);
  }
  function n2(v) { return Math.round(v * 100) / 100; }
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function fmtVal(v) {
    var s = (+v).toFixed(2);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }

  /* ---------------- 解析 ---------------- */
  /* 两列：类别 / 数值。表头判定只看第 2 列（类别列本来就是文字） */
  function parse(rows) {
    var out = { items: [], n: 0, total: 0, vmax: 0, skipped: 0 };
    if (!rows || !rows.length) { out.empty = true; return out; }
    var body = rows;
    if (!isNum((rows[0] || [])[1])) body = rows.slice(1);

    for (var i = 0; i < body.length; i++) {
      var r = body[i] || [];
      var name = r[0] == null ? '' : String(r[0]).trim();
      var v = r[1];
      if (!name || !isNum(v)) { out.skipped++; continue; }
      out.items.push({ name: name, value: +v, index: out.items.length });
      out.total += +v;
      if (+v > out.vmax) out.vmax = +v;
    }
    out.n = out.items.length;
    out.items.forEach(function (it) {
      it.pct = out.total > 0 ? (it.value / out.total) * 100 : 0;
    });
    out.empty = out.n === 0;
    return out;
  }

  /* 每条弧要扫的角度 */
  function sweepOf(it, data, st) {
    var mode = st.sweepMode || 'value';
    if (mode === 'share') return data.total > 0 ? (it.value / data.total) * 360 : 0;
    var mx = data.vmax > 0 ? data.vmax : 1;
    return (it.value / mx) * Math.max(1, Math.min(359, +st.maxSweep || 256));
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, st) {
    st = st || {};
    var S = {};
    for (var k in DEFAULT_STYLE) S[k] = (st[k] === undefined || st[k] === null) ? DEFAULT_STYLE[k] : st[k];
    var sc = Math.max(0.2, Math.min(3, +S.scale || 1));
    var W = Math.max(240, +S.width || 820), H = Math.max(240, +S.height || 760);

    var out = [];
    var titleH = S.title ? (+S.titleSize) * 1.9 : 0;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + Math.round(W) + '" height="' + Math.round(H)
      + '" viewBox="0 0 ' + Math.round(W) + ' ' + Math.round(H) + '" font-family="Times New Roman, Times, serif">');
    out.push('<rect width="' + Math.round(W) + '" height="' + Math.round(H) + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(H / 2) + '" font-size="14" fill="#888" text-anchor="middle">'
        + '没有可用的行：需要两列（类别 / 数值）</text></svg>');
      return out.join('');
    }

    if (S.title) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(titleH * 0.62) + '" font-size="' + (+S.titleSize)
        + '" fill="' + S.titleColor + '" text-anchor="middle" font-weight="600">' + esc(S.title) + '</text>');
    }

    /* ---- 版面：环厚/白缝按 R 定；标签若塞不进左半幅，就把 R 收一点 ---- */
    var padT = 6 + titleH;
    var R0 = Math.min(W / 2 - 8, (H - padT) / 2 - 8);
    var thick = Math.max(4, R0 * (+S.ringThick));
    var gap = Math.max(0, R0 * (+S.ringGap));
    var pitch = thick + gap;
    var labelSize = Math.max(6, thick * (+S.labelRatio || 0.86));
    var maxChars = 1;
    data.items.forEach(function (it) {
      var t = labelOf(it, data, S);
      if (t.length > maxChars) maxChars = t.length;
    });
    var labelW = maxChars * labelSize * 0.52;
    var labelGapPx = R0 * (+S.labelGap || 0.10);
    var need = labelW + labelGapPx + thick / 2;
    var R = R0;
    if (need > R0) {                       /* 文字太长：整体缩到刚好放得下 */
      R = R0 * (R0 / need);
      thick = Math.max(4, R * (+S.ringThick));
      gap = Math.max(0, R * (+S.ringGap));
      pitch = thick + gap;
      labelSize = Math.max(6, thick * (+S.labelRatio || 0.86));
      labelGapPx = R * (+S.labelGap || 0.10);
    }
    /* 环太多时按「最内圈也要留出半个环厚」把节距压下来，别把后面的环直接丢掉 */
    var nRing = data.items.length;
    if (nRing > 1) {
      var pitchMax = (R - thick) / (nRing - 1);
      if (pitch > pitchMax) {
        var k2 = pitchMax / pitch;
        thick = Math.max(2, thick * k2);
        gap = Math.max(0, pitchMax - thick);
        pitch = thick + gap;
        labelSize = Math.max(5, thick * (+S.labelRatio || 0.86));
      }
    }

    var cx = W / 2 + (+S.offsetX || 0);
    var cy = (H + titleH) / 2 + (+S.offsetY || 0);

    var dir = S.clockwise === false ? -1 : 1;
    var a0 = +S.startDeg || 0;

    /* 顺时针为正：x 用 sin、y 用 −cos；逆时针把角度取负即可 */
    function ptOf(r, deg) {
      var a = (deg * Math.PI) / 180 * dir;
      return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
    }

    var pal = PALETTES[S.palette] || PALETTES.original;

    out.push('<g id="jar-arcs">');
    data.items.forEach(function (it, i) {
      var rMid = R - thick / 2 - i * pitch;
      if (rMid < thick / 2 - 1e-6) return;      /* 环太多、画不下了（留半个环厚给最内圈） */
      var color = (Array.isArray(S.colors) && S.colors[i]) || pal[i % pal.length];
      var sw = sweepOf(it, data, S);
      it._rMid = rMid;
      it._color = color;
      it._sweep = sw;

      /* 圆头端帽会各多出 thickness/2 的切向长度（换算成角度就是 thick/r 弧度），
       * 截图里「看得见的跨度」才是与数值成正比的那一段，所以路径本身要先扣掉两个端帽。 */
      var capDeg = S.arcCap === 'butt' ? 0 : (thick / rMid) * 180 / Math.PI;
      var swPath = Math.max(0.01, sw - capDeg);
      it._sweepPath = swPath;
      var p0 = ptOf(rMid, a0);
      var p1 = ptOf(rMid, a0 + swPath);
      var large = Math.abs(swPath) > 180 ? 1 : 0;
      var sweepFlag = dir > 0 ? 1 : 0;
      var d = 'M' + n2(p0[0]) + ' ' + n2(p0[1])
        + 'A' + n2(rMid) + ' ' + n2(rMid) + ' 0 ' + large + ' ' + sweepFlag + ' ' + n2(p1[0]) + ' ' + n2(p1[1]);
      out.push('<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="' + n2(thick)
        + '" stroke-opacity="' + (+S.opacity) + '" stroke-linecap="' + (S.arcCap === 'butt' ? 'butt' : 'round') + '">'
        + '<title>' + esc(it.name) + '：' + fmtVal(it.value) + '（' + it.pct.toFixed(1) + '%，扫 '
        + n2(sw) + '°）</title></path>');
    });
    out.push('</g>');

    /* ---- 标签：右对齐，写在起点左侧、垂直居中于本环 ---- */
    if (S.labelShow) {
      out.push('<g id="jar-labels">');
      data.items.forEach(function (it) {
        if (it._rMid == null) return;
        var txt = labelOf(it, data, S);
        var lx = cx - thick / 2 - labelGapPx;
        var ly = ptOf(it._rMid, a0)[1];
        var col = S.labelColorFromRing ? it._color : S.labelColor;
        out.push('<text x="' + n2(lx) + '" y="' + n2(ly + labelSize * 0.34) + '" font-size="' + n2(labelSize)
          + '" fill="' + col + '" text-anchor="end">' + esc(txt) + '</text>');
      });
      out.push('</g>');
    }

    out.push('</svg>');
    return out.join('');
  }

  function labelOf(it, data, S) {
    var parts = [];
    if (S.showN) parts.push('n=' + fmtVal(it.value));
    if (S.showPct) parts.push(it.pct.toFixed(Math.max(0, Math.min(3, +S.pctDigits))) + '%');
    var head = S.showName ? it.name : '';
    if (!parts.length) return head || it.name;
    var body = '(' + parts.join(',') + ')';
    return head ? head + ' ' + body : body;
  }

  /* ---------------- 导出 ---------------- */
  function toCsv(data) {
    var lines = ['class,value,pct'];
    data.items.forEach(function (it) {
      lines.push([it.name, it.value, it.pct.toFixed(4)].join(','));
    });
    return lines.join('\n');
  }

  /* 供页面显示用：每条弧的角度与半径 */
  function layout(data, st) {
    var S = {};
    for (var k in DEFAULT_STYLE) S[k] = (st && st[k] !== undefined && st[k] !== null) ? st[k] : DEFAULT_STYLE[k];
    return data.items.map(function (it) {
      return { name: it.name, value: it.value, sweep: sweepOf(it, data, S), pct: it.pct };
    });
  }

  root.JAR = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTES: PALETTES,
    PALETTE_NAMES: PALETTE_NAMES,
    parse: parse,
    render: render,
    sweepOf: sweepOf,
    layout: layout,
    fmtVal: fmtVal,
    toCsv: toCsv
  };
})(typeof window !== 'undefined' ? window : this);
