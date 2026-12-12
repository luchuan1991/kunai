/* =====================================================================
 * halfring_core.js —— 半环柱状图
 * 挂载：root.HRB
 *
 * 180° 的半圆环：一行数据一个扇柄，柱从内孔往外长到「值」对应的半径；
 * 外圈一条实线半圆弧 + 每个分界一条虚线径向线；底部一条水平轴（0 在圆心、max 在外沿）。
 * 行按数值从大到小自动排，左边最大、右边最小（平台口径）。
 *
 * 口径（从截图反推）：
 *   圆心 (525,547)、外径 425、内孔 105（=0.247R）；9 个扇格各 20°、柱宽约 14°；
 *   轴 0 在圆心、1,200 在外沿，刻度 0/300/600/900/1,200（每 300 一格，105px）；
 *   1000 的柱尖落在 r≈381，与「r0 + 值/1200×(R−r0)」算出的 372 对得上。
 * ===================================================================== */
(function (root) {
  'use strict';

  var DEFAULT_STYLE = {
    width: 860,
    height: 560,
    scale: 1,
    offsetX: 0,
    offsetY: 0,

    holeRatio: 0.247,       /* 内孔 / 外径 */
    outerRatio: 0.94,
    barWidth: 0.70,         /* 柱宽 / 扇格角宽 */
    axisMax: null,          /* 空 = 自动（最大值向上取整齐值，并定刻度步长） */
    axisStep: null,
    sort: 'desc',           /* desc = 从大到小（平台默认）/ none = 保留原顺序 */

    barColor: '#FE2EC8',
    barOpacity: 1,
    arcColor: '#333333',
    guideColor: '#CCCCCC',
    guideDash: '4 3',
    showGuide: true,
    showArc: true,
    showAxis: true,
    axisColor: '#333333',
    axisTextSize: 11,
    axisTextColor: '#555555',
    axisTitle: '',
    axisTitleSize: 12,

    labelShow: true,
    labelSize: 12,
    labelColor: '#111111',
    labelRadius: 1.06,      /* 类别名所在半径 / 外径 */
    labelFont: 'Arial, Helvetica, sans-serif',

    valueShow: true,
    valueSize: 11,
    valueColor: '#3A0A2E',
    valueInset: 10,         /* 数值离柱尖往内缩多少（px） */

    title: '',
    titleSize: 16,
    titleColor: '#111111'
  };

  var PALETTE_NAMES = {
    magenta: '原图（洋红）',
    rose: '玫红',
    ocean: '海蓝',
    forest: '墨绿',
    violet: '紫罗兰'
  };

  var PALETTES = {
    magenta: ['#FE2EC8', '#CC3031'],
    rose: ['#E5446D', '#B03050'],
    ocean: ['#2C7FB8', '#1F5C86'],
    forest: ['#2E8B57', '#1F6440'],
    violet: ['#7B5EA7', '#59407A']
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
  function fmtTick(v) {
    var s = String(Math.round(v));
    return s.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    var out = { items: [], n: 0, total: 0, vmax: 0, skipped: 0, order: [] };
    if (!rows || !rows.length) { out.empty = true; return out; }
    var body = rows;
    if (!isNum((rows[0] || [])[1])) body = rows.slice(1);
    for (var i = 0; i < body.length; i++) {
      var r = body[i] || [];
      var name = r[0] == null ? '' : String(r[0]).trim();
      var v = r[1];
      if (!name || !isNum(v)) { out.skipped++; continue; }
      out.items.push({ name: name, value: +v, i0: out.items.length });
      out.total += +v;
      if (+v > out.vmax) out.vmax = +v;
    }
    out.order = out.items.slice();
    out.n = out.items.length;
    out.empty = out.n === 0;
    return out;
  }

  function sortItems(data, st) {
    var arr = data.items.slice();
    if ((st.sort || 'desc') === 'desc') {
      arr.sort(function (a, b) { return b.value - a.value || a.i0 - b.i0; });
    }
    return arr;
  }

  /* 轴顶先取整齐值、再四等分：1000 → 顶 1,200、步长 300（与截图 0/300/600/900/1,200 一致）。
   * 反过来「先定步长再定顶」会挑到 200，出 7 道刻度，与截图不符。 */
  function axisOf(data, st) {
    var mx = Math.max(data.vmax, 1e-9);
    var top;
    if (+st.axisMax > 0) {
      top = +st.axisMax;
    } else {
      var mag = Math.pow(10, Math.floor(Math.log10(mx)));
      var mult = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12];
      top = mag * 10;
      for (var i = 0; i < mult.length; i++) {
        if (mag * mult[i] >= mx * 1.02) { top = mag * mult[i]; break; }
      }
    }
    var step = +st.axisStep > 0 ? +st.axisStep : top / 4;
    var ticks = [];
    for (var t = 0; t <= top + 1e-9; t += step) ticks.push(Math.round(t * 1e6) / 1e6);
    return { axisMax: top, step: Math.round(step * 1e6) / 1e6, ticks: ticks };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, st) {
    st = st || {};
    var S = {};
    for (var k in DEFAULT_STYLE) S[k] = (st[k] === undefined || st[k] === null) ? DEFAULT_STYLE[k] : st[k];
    var sc = Math.max(0.2, Math.min(3, +S.scale || 1));
    var W = Math.max(240, +S.width || 860), H = Math.max(200, +S.height || 620);

    var out = [];
    var titleH = S.title ? (+S.titleSize) * 1.9 : 0;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + Math.round(W) + '" height="' + Math.round(H)
      + '" viewBox="0 0 ' + Math.round(W) + ' ' + Math.round(H) + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + Math.round(W) + '" height="' + Math.round(H) + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(H / 2) + '" font-size="14" fill="#888" text-anchor="middle">'
        + '没有可用的行：需要两列（名称 / 数值）</text></svg>');
      return out.join('');
    }

    if (S.title) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(titleH * 0.62) + '" font-size="' + (+S.titleSize)
        + '" fill="' + S.titleColor + '" text-anchor="middle" font-weight="600">' + esc(S.title) + '</text>');
    }

    var items = sortItems(data, S);
    var ax = axisOf(data, S);

    /* 版面：半圆占宽度的一半高度，底部留出轴文字 */
    var padB = (+S.axisTextSize) * 2.6 + 8;
    var R = Math.min((W - 24) / 2, H - padB - titleH - 40) * sc * Math.max(0.3, Math.min(1, +S.outerRatio));
    R = Math.max(40, R);
    var r0 = R * Math.max(0, Math.min(0.6, +S.holeRatio));
    var cx = W / 2 + (+S.offsetX || 0);
    var cy = H - padB + (+S.offsetY || 0);

    var n = items.length;
    var cell = 180 / n;
    var halfW = (cell * Math.max(0.2, Math.min(1, +S.barWidth))) / 2;
    var Rv = function (v) {
      var t = Math.max(0, Math.min(1, v / ax.axisMax));
      return r0 + t * (R - r0);
    };

    /* 角度：0 = 12 点、顺时针；左端 = 270°，右端 = 90° */
    function pt(r, deg) {
      var a = (deg * Math.PI) / 180;
      return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
    }
    function sector(rIn, rOut, d0, d1) {
      var p0 = pt(rOut, d0), p1 = pt(rOut, d1), p2 = pt(rIn, d1), p3 = pt(rIn, d0);
      var big = Math.abs(d1 - d0) > 180 ? 1 : 0;
      return 'M' + n2(p0[0]) + ' ' + n2(p0[1])
        + 'A' + n2(rOut) + ' ' + n2(rOut) + ' 0 ' + big + ' 1 ' + n2(p1[0]) + ' ' + n2(p1[1])
        + 'L' + n2(p2[0]) + ' ' + n2(p2[1])
        + 'A' + n2(rIn) + ' ' + n2(rIn) + ' 0 ' + big + ' 0 ' + n2(p3[0]) + ' ' + n2(p3[1]) + 'Z';
    }

    var A0 = 270;                      /* 左端 */
    var dash = ' stroke-dasharray="' + S.guideDash + '"';

    /* ---- 虚线径向分隔 ---- */
    if (S.showGuide) {
      out.push('<g id="hrb-guides">');
      for (var i = 0; i <= n; i++) {
        var d = A0 + i * cell;
        var p0 = pt(r0, d), p1 = pt(R, d);
        out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="' + n2(p1[1])
          + '" stroke="' + S.guideColor + '" stroke-width="1"' + dash + '/>');
      }
      out.push('</g>');
    }

    /* ---- 柱子 ---- */
    out.push('<g id="hrb-bars">');
    items.forEach(function (it, i) {
      var mid = A0 + (i + 0.5) * cell;
      var rv = Rv(it.value);
      it._mid = mid;
      it._rv = rv;
      if (rv - r0 < 0.5) return;
      out.push('<path d="' + sector(r0, rv, mid - halfW, mid + halfW) + '" fill="' + S.barColor
        + '" fill-opacity="' + (+S.barOpacity) + '" stroke="none">'
        + '<title>' + esc(it.name) + '：' + fmtVal(it.value) + '</title></path>');
    });
    out.push('</g>');

    /* ---- 外弧 + 直径 ---- */
    if (S.showArc) {
      var a1 = pt(R, A0), a2 = pt(R, A0 + 180);
      out.push('<path d="M' + n2(a1[0]) + ' ' + n2(a1[1]) + 'A' + n2(R) + ' ' + n2(R) + ' 0 0 1 '
        + n2(a2[0]) + ' ' + n2(a2[1]) + '" fill="none" stroke="' + S.arcColor + '" stroke-width="1.2"/>');
      out.push('<line x1="' + n2(cx - R) + '" y1="' + n2(cy) + '" x2="' + n2(cx - r0) + '" y2="' + n2(cy)
        + '" stroke="' + S.arcColor + '" stroke-width="1.2"/>');
      out.push('<line x1="' + n2(cx + r0) + '" y1="' + n2(cy) + '" x2="' + n2(cx + R) + '" y2="' + n2(cy)
        + '" stroke="' + S.arcColor + '" stroke-width="1.2"/>');
    }

    /* ---- 底部水平轴：0 在圆心、轴顶在外沿 ---- */
    if (S.showAxis) {
      out.push('<g id="hrb-axis">');
      ax.ticks.forEach(function (t) {
        var rr = Rv(t);
        var x = cx - rr;
        out.push('<line x1="' + n2(x) + '" y1="' + n2(cy) + '" x2="' + n2(x) + '" y2="' + n2(cy + 5)
          + '" stroke="' + S.axisColor + '" stroke-width="1"/>');
        out.push('<text x="' + n2(x) + '" y="' + n2(cy + 6 + (+S.axisTextSize) * 1.1) + '" font-size="'
          + n2((+S.axisTextSize) * sc) + '" fill="' + S.axisTextColor + '" text-anchor="middle">'
          + fmtTick(t) + '</text>');
      });
      if (S.axisTitle) {
        out.push('<text x="' + n2(cx - R / 2) + '" y="' + n2(cy + 6 + (+S.axisTextSize) * 2.4)
          + '" font-size="' + n2((+S.axisTitleSize) * sc) + '" fill="' + S.axisTextColor
          + '" text-anchor="middle">' + esc(S.axisTitle) + '</text>');
      }
      out.push('</g>');
    }

    /* ---- 类别名：外弧外侧，水平排 ---- */
    if (S.labelShow) {
      var lr = R * Math.max(0.5, +S.labelRadius);
      out.push('<g id="hrb-labels">');
      items.forEach(function (it) {
        var p = pt(lr, it._mid);
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+S.labelSize) * 0.34) + '" font-size="'
          + n2((+S.labelSize) * sc) + '" fill="' + S.labelColor + '" text-anchor="middle" font-family="'
          + esc(S.labelFont) + '">' + esc(it.name) + '</text>');
      });
      out.push('</g>');
    }

    /* ---- 数值：柱内靠外端，沿半径方向 ---- */
    if (S.valueShow) {
      out.push('<g id="hrb-values">');
      items.forEach(function (it) {
        if (it._rv == null) return;
        var rr = Math.max(r0 + 8, it._rv - (+S.valueInset) * sc);
        var rot = it._mid - 90;
        var flip = rot > 90 && rot < 270;
        if (flip) rot -= 180;
        var p = pt(rr, it._mid);
        var ty = p[1] + (+S.valueSize) * sc * 0.32;
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(ty) + '" font-size="' + n2((+S.valueSize) * sc)
          + '" fill="' + S.valueColor + '" text-anchor="middle" font-weight="600"'
          + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(ty) + ')">'
          + esc(fmtVal(it.value)) + '</text>');
      });
      out.push('</g>');
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data, st) {
    var arr = sortItems(data, st || DEFAULT_STYLE);
    var lines = ['name,value'];
    arr.forEach(function (it) { lines.push([it.name, it.value].join(',')); });
    return lines.join('\n');
  }

  root.HRB = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTES: PALETTES,
    PALETTE_NAMES: PALETTE_NAMES,
    parse: parse,
    axisOf: axisOf,
    sortItems: sortItems,
    render: render,
    fmtVal: fmtVal,
    toCsv: toCsv
  };
})(typeof window !== 'undefined' ? window : this);
