/* =====================================================================
 * fanbar_core.js —— 扇形柱状图（放射柱 / 两半扇）
 * 挂载：root.FAN
 *
 * 一圈被上下两条缝切成两半，每半 n 个扇形；每个扇形里：
 *   ① 浅色底扇（从内孔铺到外圈，长度固定 = 满格）
 *   ② 深红实心柱（从内孔长到 值 对应的半径）
 *   ③ 值写在柱尖外侧，类别名写在外圈内侧，两条都沿半径方向、随角度旋转并自动翻正
 * 两半画的是**同一份数据**（后半是前半转 180°），所以图形中心对称 —— 截图如此。
 *
 * 口径（从截图反推）：
 *   圆心 (392,440)、外径 281；32 个扇格（两半各 16），格距 10.125°、格宽约 8.1°（占 0.8），
 *   上下两条缝各 18°；内孔约 0.2R，最长柱尖约 0.85R。
 * ===================================================================== */
(function (root) {
  'use strict';

  var DEFAULT_STYLE = {
    width: 820,
    height: 760,
    scale: 1,
    offsetX: 0,
    offsetY: 0,

    outerRatio: 0.99,      /* 外圈半径 / 可用半边长 */
    holeRatio: 0.20,       /* 内孔 / 外径 */
    barRatio: 0.62,        /* 最长柱尖 / 外径 */
    gapDeg: 18,            /* 上下两条缝的角度 */
    fillRatio: 0.80,       /* 扇格宽度 / 格距 */
    barWidth: 0.66,        /* 柱宽 / 扇格宽（两侧留浅色边） */
    mirror: true,          /* 后半圈再画一遍（转 180°），原图如此 */
    startDeg: 0,           /* 0 = 12 点方向（缝的中线） */

    barColor: '#D1433F',
    trackColor: '#F8E4E4',
    barEdge: 'none',

    labelShow: true,
    labelSize: 9,
    labelFont: 'Arial, Helvetica, sans-serif',
    labelColor: '#555555',
    namePos: 0.80,         /* 类别名所在半径 / 外径 */
    valueGap: 4,           /* 值文字与柱尖的距离（px） */
    showName: true,
    showValue: true,

    /* 中心的三处文字 */
    centerText: '数据占比',
    centerSize: 18,
    centerColor: '#222222',
    leftText: '数量',
    rightText: '单位',
    sideSize: 13,
    sideColor: '#B9B9B9',

    title: '',
    titleSize: 16,
    titleColor: '#111111'
  };

  var PALETTE_NAMES = {
    red: '原图（砖红 / 浅粉）',
    ocean: '海蓝',
    forest: '墨绿',
    violet: '紫罗兰',
    gray: '灰阶'
  };

  var PALETTES = {
    red: ['#D1433F', '#F8E4E4'],
    ocean: ['#2C6E9B', '#DCE8F2'],
    forest: ['#2E7D4F', '#DDEEE3'],
    violet: ['#6B4C9A', '#E6DFF2'],
    gray: ['#666666', '#EDEDED']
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
  function parse(rows) {
    var out = { items: [], n: 0, total: 0, vmin: Infinity, vmax: -Infinity, skipped: 0 };
    if (!rows || !rows.length) { out.empty = true; return out; }
    var body = rows;
    if (!isNum((rows[0] || [])[1])) body = rows.slice(1);

    for (var i = 0; i < body.length; i++) {
      var r = body[i] || [];
      var name = r[0] == null ? '' : String(r[0]).trim();
      var v = r[1];
      if (!name || !isNum(v)) { out.skipped++; continue; }
      out.items.push({ name: name, value: +v });
      out.total += +v;
      if (+v < out.vmin) out.vmin = +v;
      if (+v > out.vmax) out.vmax = +v;
    }
    out.n = out.items.length;
    if (!isFinite(out.vmin)) out.vmin = 0;
    if (!isFinite(out.vmax)) out.vmax = 1;
    out.empty = out.n === 0;
    return out;
  }

  /* ---------------- 绘制 ---------------- */
  function render(data, st) {
    st = st || {};
    var S = {};
    for (var k in DEFAULT_STYLE) S[k] = (st[k] === undefined || st[k] === null) ? DEFAULT_STYLE[k] : st[k];
    var sc = Math.max(0.2, Math.min(3, +S.scale || 1));
    var W = Math.max(240, +S.width || 820), H = Math.max(240, +S.height || 760);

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

    var cx = W / 2 + (+S.offsetX || 0);
    var cy = (H + titleH) / 2 + (+S.offsetY || 0);
    var R = Math.min(W / 2 - 4, (H - titleH) / 2 - 4) * sc * Math.max(0.3, Math.min(1, +S.outerRatio));
    var rHole = R * Math.max(0, Math.min(0.6, +S.holeRatio));
    var rBarMax = R * Math.max(0.2, Math.min(0.99, +S.barRatio));

    var gap = Math.max(0, Math.min(60, +S.gapDeg));
    var half = 180 - gap;
    var nSrc = data.items.length;
    var pitch = half / nSrc;
    var halfW = (pitch * Math.max(0.2, Math.min(1, +S.fillRatio))) / 2;
    /* 柱比底扇窄一圈，两侧留出浅色边（截图如此，不然柱把底扇全盖住就看不到外圈了） */
    var barHalf = halfW * Math.max(0.3, Math.min(1, +S.barWidth));
    var a0 = +S.startDeg || 0;

    var labelSize = Math.max(5, (+S.labelSize) * sc);
    var vmax = data.vmax > 0 ? data.vmax : 1;
    var vmin = Math.min(0, data.vmin);

    function pt(r, deg) {
      var a = (deg * Math.PI) / 180;
      return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
    }
    /* 扇环：内孔到外圈 */
    function wedge(r0, r1, d0, d1) {
      var p0 = pt(r1, d0), p1 = pt(r1, d1), p2 = pt(r0, d1), p3 = pt(r0, d0);
      var big = Math.abs(d1 - d0) > 180 ? 1 : 0;
      return 'M' + n2(p0[0]) + ' ' + n2(p0[1])
        + 'A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + big + ' 1 ' + n2(p1[0]) + ' ' + n2(p1[1])
        + 'L' + n2(p2[0]) + ' ' + n2(p2[1])
        + 'A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + big + ' 0 ' + n2(p3[0]) + ' ' + n2(p3[1]) + 'Z';
    }

    /* 每一格：右半 i=0..n-1 从缝后开始顺时针；左半 = 右半整体转 180° */
    var slots = [];
    data.items.forEach(function (it, i) {
      var mid = a0 + gap / 2 + (i + 0.5) * pitch;
      slots.push({ it: it, i: i, mid: mid });
      if (S.mirror) slots.push({ it: it, i: i, mid: mid + 180 });
    });

    out.push('<g id="fan-tracks">');
    slots.forEach(function (s) {
      out.push('<path d="' + wedge(rHole, R, s.mid - halfW, s.mid + halfW)
        + '" fill="' + S.trackColor + '" stroke="none"/>');
    });
    out.push('</g>');

    out.push('<g id="fan-bars">');
    slots.forEach(function (s) {
      var t = (s.it.value - vmin) / (vmax - vmin || 1);
      var rr = rHole + Math.max(0, Math.min(1, t)) * (rBarMax - rHole);
      s.tip = rr;
      if (rr - rHole < 0.5) return;
      out.push('<path d="' + wedge(rHole, rr, s.mid - barHalf, s.mid + barHalf)
        + '" fill="' + S.barColor + '" stroke="none">'
        + '<title>' + esc(s.it.name) + '：' + fmtVal(s.it.value) + '</title></path>');
    });
    out.push('</g>');

    /* ---- 标签：沿半径方向，左半自动翻正 ---- */
    if (S.labelShow && (S.showName || S.showValue)) {
      out.push('<g id="fan-labels">');
      slots.forEach(function (s) {
        var rot = s.mid - 90;
        var flip = rot > 90 && rot < 270;
        if (flip) rot -= 180;
        function put(r, txt, anchor, fs, col) {
          var p = pt(r, s.mid);
          var ty = p[1] + fs * 0.32;
          return '<text x="' + n2(p[0]) + '" y="' + n2(ty) + '" font-size="' + n2(fs)
            + '" fill="' + col + '" text-anchor="' + anchor
            + '" font-family="' + esc(S.labelFont) + '"'
            + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(ty) + ')">'
            + esc(txt) + '</text>';
        }
        if (S.showName) out.push(put(R * Math.max(0.4, Math.min(0.99, +S.namePos)), s.it.name, 'middle', labelSize, S.labelColor));
        if (S.showValue && s.tip != null) {
          out.push(put(s.tip + (+S.valueGap) * sc, fmtVal(s.it.value), flip ? 'end' : 'start', labelSize, S.labelColor));
        }
      });
      out.push('</g>');
    }

    /* ---- 中心三处文字 ---- */
    out.push('<g id="fan-center">');
    if (S.centerText) {
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy) + '" font-size="' + n2((+S.centerSize) * sc)
        + '" fill="' + S.centerColor + '" text-anchor="middle" font-weight="700"'
        + ' transform="rotate(90 ' + n2(cx) + ' ' + n2(cy) + ')">' + esc(S.centerText) + '</text>');
    }
    if (S.leftText) {
      var pl = pt(rHole * 0.55, a0 + 270);
      out.push('<text x="' + n2(pl[0]) + '" y="' + n2(pl[1]) + '" font-size="' + n2((+S.sideSize) * sc)
        + '" fill="' + S.sideColor + '" text-anchor="middle"'
        + ' transform="rotate(90 ' + n2(pl[0]) + ' ' + n2(pl[1]) + ')">' + esc(S.leftText) + '</text>');
    }
    if (S.rightText) {
      var pr = pt(rHole * 0.55, a0 + 90);
      out.push('<text x="' + n2(pr[0]) + '" y="' + n2(pr[1]) + '" font-size="' + n2((+S.sideSize) * sc)
        + '" fill="' + S.sideColor + '" text-anchor="middle"'
        + ' transform="rotate(90 ' + n2(pr[0]) + ' ' + n2(pr[1]) + ')">' + esc(S.rightText) + '</text>');
    }
    out.push('</g>');

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    var lines = ['name,value'];
    data.items.forEach(function (it) { lines.push([it.name, it.value].join(',')); });
    return lines.join('\n');
  }

  root.FAN = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTES: PALETTES,
    PALETTE_NAMES: PALETTE_NAMES,
    parse: parse,
    render: render,
    fmtVal: fmtVal,
    toCsv: toCsv
  };
})(typeof window !== 'undefined' ? window : this);
