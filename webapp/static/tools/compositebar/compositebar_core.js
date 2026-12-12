/* =====================================================================
 * compositebar_core.js —— 复合柱状图（环状柱 + 中心直角柱）
 * 挂载：root.CMP
 *
 * 一张图两套坐标系：
 *   ① 外圈极坐标：每个「时间 × 器官」一片花瓣，径向长度 = 该格均值；
 *      同一时间的器官连成一块（等角扇形），三块之间留 20° 空隙。
 *   ② 中心直角坐标：每个时间一根柱（柱高 = 该组全部重复观测的均值），
 *      柱上叠所有散点 + 均值±误差棒，相邻两组之间用粗箭头标升/降。
 *
 * 口径（从截图反推，不是拍脑袋）：
 *   量得花瓣内圈 r0=156.4px、最长瓣 293px；用 30 个瓣的 (均值, 瓣尖半径) 做线性拟合，
 *   得 r = 156.4 + 0.01583×值，相关系数 0.9998 —— 说明极轴**从 0 起于内圈**，
 *   轴顶约 9000（(300−156.4)/0.01583 = 9072，取整齐值 9000）。
 *   中心图的竖线位置（x=342/400/458，均值 6256/6332/6348）与误差棒半长
 *   （33.5/32/27.5px）反解出 y = 510.5 − 0.01471×值，误差棒正是 ±sd（不是 ±se：
 *   1W 的 sd=2278 → 2×2278×0.01471=67px，实测 67px；换成 se 只有 21px）。
 * ===================================================================== */
(function (root) {
  'use strict';

  /* ---------------- 默认样式 ---------------- */
  var DEFAULT_STYLE = {
    width: 860,
    height: 780,
    scale: 1,
    offsetY: 0,

    /* 颜色：花瓣与柱同色，柱再压 0.8 透明度（截图实测 169,188,245 → 186,201,247） */
    colors: ['#A9BCF5', '#F5A9D0', '#BEF781'],
    barAlpha: 0.8,
    petalWidth: 0.75,        /* 花瓣角宽 / 每格角宽 */
    blockGap: 20,            /* 三块之间的空隙（度） */
    startDeg: 0,             /* 第一片的起始角（0 = 12 点，顺时针） */

    /* 外圈极轴 */
    axisMax: null,           /* 空 = 自动（最大均值向上取到 500 的整数倍） */
    petalStroke: '#FFFFFF',  /* 花瓣描边（截图里就是白缝） */
    petalStrokeW: 0.6,

    /* 花瓣文字：值在内、名字在外 */
    labelMode: 'valueName',  /* valueName / value / name / none */
    labelSize: 12.5,
    labelColor: '#111111',
    labelGap: 2.5,           /* 文字与瓣尖的间隙 */
    labelFont: '"Times New Roman", Times, serif',

    /* 中心直角柱 */
    centerShow: true,
    centerAxisMax: null,     /* 空 = 自动（最大观测值向上取整到刻度整数倍） */
    centerAxisStep: null,
    centerBarW: 0.9,         /* 柱宽 / 槽宽 */
    centerAlpha: 0,          /* 柱再叠一层的透明度（0 = 不加） */
    dotShow: true,
    dotR: 3.5,
    dotFill: '#FFFFFF',
    dotFillOpacity: 0.55,
    dotStrokeOpacity: 0.95,
    errShow: true,
    errType: 'sd',           /* sd = 标准差，se = 标准误差 */
    errCapW: 0.14,           /* 端帽半宽 / 柱宽（截图实测 ~7px / 52px） */
    errColor: '#333333',
    errW: 1.4,

    /* 趋势箭头 */
    arrowShow: true,
    arrowMode: 'line',       /* line = 连成一条折线，只在末端一个箭头（截图样式）；seg = 每段一个箭头 */
    arrowW: 5,
    arrowHead: 11,
    riseColor: '#31B404',
    fallColor: '#D1495B',

    /* 中心图坐标轴 */
    axisColor: '#666666',
    gridColor: '#E8ECF2',
    gridShow: true,
    axisTextSize: 9.5,
    axisTextAngle: 45,       /* 截图里刻度文字是斜 45° 的；0 = 水平 */
    yTitle: 'Number',
    yTitleSize: 12.5,
    xTitle: '',
    xTitleSize: 11.5,

    /* 标题 */
    title: '',
    titleSize: 15,
    titleColor: '#111111'
  };

  var PALETTE_NAMES = {
    original: '原图（蓝 / 粉 / 浅绿）',
    set2: 'Set2 柔彩',
    dark2: 'Dark2 深色',
    jama: 'JAMA 灰蓝',
    mono: '单色阶'
  };

  var PALETTES = {
    original: ['#A9BCF5', '#F5A9D0', '#BEF781', '#F7E5A9', '#A9E5F5', '#D9B3F5'],
    set2: ['#66C2A5', '#FC8D62', '#8DA0CB', '#E78AC3', '#A6D854', '#FFD92F'],
    dark2: ['#1B9E77', '#D95F02', '#7570B3', '#E7298A', '#66A61E', '#E6AB02'],
    jama: ['#374E55', '#DF8F44', '#00A1D5', '#B24745', '#79AF97', '#6A6599'],
    mono: ['#9ECAE1', '#6BAED6', '#3182BD', '#08519C', '#C6DBEF', '#4292C6']
  };

  /* ---------------- 小工具 ---------------- */
  function isNum(v) {
    return v !== null && v !== undefined && v !== '' && isFinite(+v);
  }

  function round(v, d) {
    var k = Math.pow(10, d == null ? 6 : d);
    return Math.round(v * k) / k;
  }

  /* 千分位（截图里轴刻度写 2,000） */
  function fmtTick(v, dec) {
    var s = (+v).toFixed(dec == null ? 0 : dec);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    var neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    var p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + p.join('.');
  }

  /* 花瓣上的值：不带千分位、去尾零（截图写 8203 / 6759.75 / 7626.5） */
  function fmtVal(v) {
    var s = (+v).toFixed(2);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function n2(v) { return Math.round(v * 100) / 100; }

  function mean(a) {
    if (!a.length) return 0;
    var s = 0;
    for (var i = 0; i < a.length; i++) s += a[i];
    return s / a.length;
  }

  function sdOf(a) {
    var n = a.length;
    if (n < 2) return 0;
    var m = mean(a), s = 0;
    for (var i = 0; i < n; i++) s += (a[i] - m) * (a[i] - m);
    return Math.sqrt(s / (n - 1));
  }

  /* ---------------- 解析 ---------------- */
  /* 三列：分组 / 小分组 / 值；同一「分组+小分组」多行 = 重复观测 */
  function parse(rows) {
    var out = { groups: [], nGroup: 0, nCell: 0, nObs: 0, skipped: 0, vmax: 0, vmaxObs: 0 };
    if (!rows || !rows.length) { out.empty = true; return out; }

    /* 表头判定：只看**第 3 列**。分类列本来就是文字（1W / brain），
     * 拿第 1、2 列判会把无表头的第一行数据当表头吃掉；数值列是不是数字才是那个开关。 */
    var body = rows;
    var head = rows[0] || [];
    if (!isNum(head[2])) body = rows.slice(1);

    var gMap = Object.create(null);   /* 分组名 → 组对象 */
    var order = [];
    for (var i = 0; i < body.length; i++) {
      var r = body[i] || [];
      var g = r[0] == null ? '' : String(r[0]).trim();
      var o = r[1] == null ? '' : String(r[1]).trim();
      var v = r[2];
      if (!g || !o || !isNum(v)) { out.skipped++; continue; }
      var grp = gMap[g];
      if (!grp) {
        grp = { name: g, items: [], all: [], itemMap: Object.create(null) };
        gMap[g] = grp;
        order.push(grp);
      }
      var it = grp.itemMap[o];
      if (!it) {
        it = { name: o, values: [] };
        grp.itemMap[o] = it;
        grp.items.push(it);
      }
      it.values.push(+v);
      grp.all.push(+v);
      out.nObs++;
      if (+v > out.vmaxObs) out.vmaxObs = +v;
    }

    order.forEach(function (grp) {
      grp.items.forEach(function (it) {
        it.n = it.values.length;
        it.mean = mean(it.values);
        it.sd = sdOf(it.values);
        it.se = it.n > 1 ? it.sd / Math.sqrt(it.n) : 0;
        if (it.mean > out.vmax) out.vmax = it.mean;
      });
      grp.n = grp.all.length;
      grp.mean = mean(grp.all);
      grp.sd = sdOf(grp.all);
      grp.se = grp.n > 1 ? grp.sd / Math.sqrt(grp.n) : 0;
      out.nCell += grp.items.length;
    });

    out.groups = order;
    out.nGroup = order.length;
    out.empty = order.length === 0;
    return out;
  }

  /* 外圈极轴：挑「留白落在 1%~12% 之间、且档位最小」的整齐值。
   * 8585 → 9000（留白 4.8%，与截图轴顶吻合）；18 → 20；100 这种正好压线的另给 6% 余量。 */
  function ringAxis(data, st) {
    if (+st.axisMax > 0) return { axisMax: +st.axisMax };
    var mx = Math.max(data.vmax, 1e-9);
    var cands = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000];
    for (var i = 0; i < cands.length; i++) {
      var top = Math.ceil(mx / cands[i] - 1e-9) * cands[i];
      var h = top / mx - 1;
      if (h >= 0.01 && h <= 0.12) return { axisMax: round(top, 6) };
    }
    /* 没有合适档（例如 mx 正好是整齐数）：给 6% 余量、保留 3 位有效数字 */
    var t = mx * 1.06;
    var mag = Math.pow(10, Math.floor(Math.log10(t)) - 2);
    return { axisMax: round(Math.ceil(t / mag) * mag, 6) };
  }

  /* 中心图竖轴：刻度先定，轴顶 = 最大观测值向上取整到刻度（9863 → 10,000，与截图一致） */
  function centerAxis(data, st) {
    var mx = Math.max(data.vmaxObs, 1);
    var step = +st.centerAxisStep > 0 ? +st.centerAxisStep : null;
    var cands = [50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000];
    if (!step) {
      for (var i = 0; i < cands.length; i++) {
        var n = Math.ceil(mx / cands[i] - 1e-9) + 1;
        if (n >= 4 && n <= 7) { step = cands[i]; break; }
      }
      if (!step) step = Math.pow(10, Math.floor(Math.log10(mx)));
    }
    var top = +st.centerAxisMax > 0 ? +st.centerAxisMax : Math.ceil(mx / step - 1e-9) * step;
    var ticks = [];
    for (var k = 0; k * step <= top + 1e-9; k++) ticks.push(round(k * step, 6));
    return { axisMax: top, step: step, ticks: ticks };
  }

  /* ---------------- 路径 ---------------- */
  function pt(cx, cy, r, deg) {
    var a = (deg * Math.PI) / 180;
    return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  }

  /* 环形扇片（花瓣）：内外两段弧，两端是径向平口 */
  function ring(cx, cy, r0, r1, a0, a1) {
    var p0 = pt(cx, cy, r1, a0), p1 = pt(cx, cy, r1, a1);
    var p2 = pt(cx, cy, r0, a1), p3 = pt(cx, cy, r0, a0);
    var big = Math.abs(a1 - a0) > 180 ? 1 : 0;
    return 'M' + n2(p0[0]) + ' ' + n2(p0[1])
      + 'A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + big + ' 1 ' + n2(p1[0]) + ' ' + n2(p1[1])
      + 'L' + n2(p2[0]) + ' ' + n2(p2[1])
      + 'A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + big + ' 0 ' + n2(p3[0]) + ' ' + n2(p3[1])
      + 'Z';
  }

  /* 固定种子的抖动：两条均匀分布相加，中间密两边疏，像截图里的散点 */
  function jitterAt(i, seed) {
    var x = Math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453;
    var a = x - Math.floor(x);
    var y = Math.sin((i + 1) * 39.3468 + seed * 11.135) * 24634.6345;
    var b = y - Math.floor(y);
    return (a + b - 1);   /* −1..1，三角分布 */
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, st) {
    st = st || {};
    var S = {};
    for (var k in DEFAULT_STYLE) S[k] = (st[k] === undefined || st[k] === null) ? DEFAULT_STYLE[k] : st[k];
    var sc = Math.max(0.2, Math.min(3, +S.scale || 1));
    var W = Math.max(240, +S.width || 860), H = Math.max(240, +S.height || 780);
    S = applyScale(S, sc, W, H);

    var out = [];
    var titleH = S.title ? +S.titleSize * 1.9 : 0;

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + Math.round(W) + '" height="' + Math.round(H)
      + '" viewBox="0 0 ' + Math.round(W) + ' ' + Math.round(H) + '" font-family="' + esc(S.labelFont) + '">');
    out.push('<rect width="' + Math.round(W) + '" height="' + Math.round(H) + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(H / 2) + '" font-size="14" fill="#888" text-anchor="middle">'
        + '没有可用的行：需要三列（分组 / 小分组 / 数值）</text></svg>');
      return out.join('');
    }

    if (S.title) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(titleH * 0.62) + '" font-size="' + S.titleSize
        + '" fill="' + S.titleColor + '" text-anchor="middle" font-weight="600">' + esc(S.title) + '</text>');
    }

    var cx = W / 2;
    var cy = (H + titleH) / 2 + (+S.offsetY || 0);

    /* ---- 版面：先按最长标签反推极轴半径，再定孔 ---- */
    var ax = ringAxis(data, S);
    var groups = data.groups;
    var maxChars = 1;
    groups.forEach(function (g) {
      g.items.forEach(function (it) {
        var t = fmtVal(it.mean) + ' ' + g.name + '_' + it.name;
        if (t.length > maxChars) maxChars = t.length;
      });
    });
    var labelLen = maxChars * (+S.labelSize) * 0.56;
    var Rtot = Math.min(W / 2, (H - titleH) / 2) - 6;
    var rAxis = Math.max(60, Rtot - labelLen / 2 - 4);
    var r0 = rAxis * 0.521;                    /* 截图实测 156.4 / 300 */
    var gap = Math.max(0, Math.min(60, +S.blockGap));
    var blockSpan = (360 - gap * groups.length) / groups.length;
    var a0 = +S.startDeg || 0;

    /* ---- 花瓣 ---- */
    var petals = [];
    groups.forEach(function (g, gi) {
      var color = (Array.isArray(S.colors) && S.colors[gi]) || PALETTES.original[gi % 6];
      var n = g.items.length;
      var cell = blockSpan / n;
      var start = a0 + gi * (blockSpan + gap);
      g.items.forEach(function (it, i) {
        var c0 = start + i * cell;
        var half = (cell * Math.max(0.1, Math.min(1, +S.petalWidth))) / 2;
        var mid = c0 + cell / 2;
        var rTip = r0 + (it.mean / ax.axisMax) * (rAxis - r0);
        petals.push({
          g: g, gi: gi, it: it, color: color,
          a0: c0 + cell / 2 - half, a1: c0 + cell / 2 + half, mid: mid,
          rTip: rTip, edge0: c0, edge1: c0 + cell
        });
      });
    });

    out.push('<g id="cmp-petals">');
    petals.forEach(function (p) {
      out.push('<path d="' + ring(cx, cy, r0, p.rTip, p.a0, p.a1)
        + '" fill="' + p.color + '" stroke="' + S.petalStroke + '" stroke-width="' + (+S.petalStrokeW) + '">'
        + '<title>' + esc(p.g.name + '_' + p.it.name) + '：' + fmtVal(p.it.mean)
        + '（n=' + p.it.n + '，sd=' + fmtVal(p.it.sd) + '）</title></path>');
    });
    out.push('</g>');

    /* 内圈（孔边界） */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(r0)
      + '" fill="#FFFFFF" stroke="#333333" stroke-width="1"/>');

    /* ---- 花瓣文字：值在内、名字在外 ---- */
    if (S.labelMode !== 'none') {
      out.push('<g id="cmp-labels">');
      petals.forEach(function (p) {
        var rot = p.mid - 90;
        var flip = rot > 90 && rot < 270;
        if (flip) rot -= 180;
        var vTxt = fmtVal(p.it.mean);
        var nTxt = p.g.name + '_' + p.it.name;
        var showV = S.labelMode === 'valueName' || S.labelMode === 'value';
        var showN = S.labelMode === 'valueName' || S.labelMode === 'name';
        var fs = +S.labelSize;
        /* 文字基线抬到 0.32×字号，再**绕这个抬起来的点**旋转：绕原点转会把字整条搓到隔壁瓣上 */
        function put(r, txt, anchor) {
          var pt0 = pt(cx, cy, r, p.mid);
          var ty = pt0[1] + fs * 0.32;
          return '<text x="' + n2(pt0[0]) + '" y="' + n2(ty) + '" font-size="' + fs
            + '" fill="' + S.labelColor + '" text-anchor="' + anchor
            + '" transform="rotate(' + n2(rot) + ' ' + n2(pt0[0]) + ' ' + n2(ty) + ')">'
            + esc(txt) + '</text>';
        }
        if (showV) out.push(put(p.rTip - (+S.labelGap), vTxt, flip ? 'start' : 'end'));
        if (showN) out.push(put(p.rTip + (+S.labelGap), nTxt, flip ? 'end' : 'start'));
      });
      out.push('</g>');
    }

    /* ---- 中心直角柱 ---- */
    if (S.centerShow) out.push(centerPlot(data, S, cx, cy, r0, groups));

    out.push('</svg>');
    return out.join('');
  }

  function applyScale(S, sc, W, H) {
    if (sc === 1) return S;
    /* centerBarW / petalWidth 是比例，不能跟着缩放 */
    var keys = ['labelSize', 'dotR', 'errW', 'arrowW', 'arrowHead',
      'axisTextSize', 'yTitleSize', 'xTitleSize', 'titleSize', 'petalStrokeW'];
    var T = {};
    for (var k in S) T[k] = S[k];
    keys.forEach(function (k) { T[k] = (+S[k]) * sc; });
    T.labelGap = (+S.labelGap) * sc;
    T.width = W;
    T.height = H;
    return T;
  }

  function centerPlot(data, S, cx, cy, r0, groups) {
    var ax = centerAxis(data, S);
    var out = [];
    var n = groups.length;

    /* 面板：截图 187×147，孔半径 156 → 宽 1.20×r0、高 0.94×r0 */
    var pw = r0 * 1.20;
    var ph = r0 * 0.94;
    var leftM = Math.max(34, (+S.axisTextSize) * 3.2 + 16);
    var botM = Math.max(20, (+S.axisTextSize) * 2.2);
    var rightM = 6;
    var blockW = leftM + pw + rightM;
    var blockH = ph + botM;

    var xL = cx - blockW / 2 + leftM;
    var yBot = cy - blockH / 2 + ph;
    var yTop = yBot - ph;
    var xR = xL + pw;

    var yOf = function (v) { return yBot - (v / ax.axisMax) * ph; };
    var slot = pw / n;
    var barW = slot * Math.max(0.3, Math.min(1, +S.centerBarW));

    out.push('<g id="cmp-center">');

    /* 网格 + 刻度 */
    if (S.gridShow) {
      ax.ticks.forEach(function (t) {
        if (t === 0) return;
        out.push('<line x1="' + n2(xL) + '" y1="' + n2(yOf(t)) + '" x2="' + n2(xR) + '" y2="' + n2(yOf(t))
          + '" stroke="' + S.gridColor + '" stroke-width="1"/>');
      });
    }

    /* 柱子 */
    var bars = [];
    groups.forEach(function (g, i) {
      var color = (Array.isArray(S.colors) && S.colors[i]) || PALETTES.original[i % 6];
      var xc = xL + (i + 0.5) * slot;
      var y = yOf(g.mean);
      bars.push({ g: g, i: i, color: color, xc: xc, y: y, mean: g.mean });
      out.push('<rect x="' + n2(xc - barW / 2) + '" y="' + n2(y) + '" width="' + n2(barW)
        + '" height="' + n2(yBot - y) + '" fill="' + color + '" fill-opacity="' + (+S.barAlpha) + '">'
        + '<title>' + esc(g.name) + '：均值 ' + fmtVal(g.mean) + '（n=' + g.n + '）</title></rect>');
    });

    /* 散点（全部重复观测） */
    if (S.dotShow) {
      out.push('<g id="cmp-dots">');
      bars.forEach(function (b, bi) {
        /* 数值从小到大排一遍再抖，避免同一高度挤成一坨 */
        var idx = b.g.all.map(function (v, i) { return { v: v, i: i }; })
          .sort(function (a, c) { return a.v - c.v || a.i - c.i; });
        idx.forEach(function (o, k) {
          var jx = jitterAt(k, bi + 1) * barW * 0.36;
          var px = b.xc + jx;
          var py = yOf(o.v);
          out.push('<circle cx="' + n2(px) + '" cy="' + n2(py) + '" r="' + n2(+S.dotR)
            + '" fill="' + S.dotFill + '" fill-opacity="' + (+S.dotFillOpacity)
            + '" stroke="' + b.color + '" stroke-width="1.1" stroke-opacity="' + (+S.dotStrokeOpacity) + '"/>');
        });
      });
      out.push('</g>');
    }

    /* 趋势箭头：指向更高的一组；升用绿、降用红 */
    if (S.arrowShow && bars.length > 1) {
      out.push('<g id="cmp-arrow">');
      var segs = [];
      for (var i = 0; i < bars.length - 1; i++) {
        var A = bars[i], B = bars[i + 1];
        var rise = B.mean >= A.mean;
        segs.push({
          x1: A.xc, y1: yOf((A.mean + B.mean) / 2),
          x2: B.xc, y2: yOf((A.mean + B.mean) / 2),
          rise: rise, color: rise ? S.riseColor : S.fallColor
        });
      }
      var hw = +S.arrowHead;
      segs.forEach(function (s, si) {
        var last = si === segs.length - 1;
        var drawHead = S.arrowMode === 'seg' || last;
        var x2 = s.x2, y2 = s.y2;
        var dir = s.rise ? 1 : -1;                 /* 指向更高的一组 */
        var xTip = dir > 0 ? x2 : s.x1;
        var xTail = dir > 0 ? s.x1 : s.x2;
        var shaftEnd = xTip - dir * (drawHead ? hw * 0.72 : 0);
        out.push('<line x1="' + n2(xTail) + '" y1="' + n2(s.y1) + '" x2="' + n2(shaftEnd) + '" y2="' + n2(s.y1)
          + '" stroke="' + s.color + '" stroke-width="' + n2(+S.arrowW) + '" stroke-linecap="round"/>');
        if (drawHead) {
          out.push('<path d="M' + n2(xTip) + ' ' + n2(s.y1)
            + 'L' + n2(xTip - dir * hw) + ' ' + n2(s.y1 - hw * 0.42)
            + 'L' + n2(xTip - dir * hw) + ' ' + n2(s.y1 + hw * 0.42) + 'Z" fill="' + s.color + '"/>');
        }
      });
      out.push('</g>');
    }

    /* 误差棒 */
    if (S.errShow) {
      out.push('<g id="cmp-err">');
      bars.forEach(function (b) {
        var e = S.errType === 'se' ? b.g.se : b.g.sd;
        var yHi = yOf(b.mean + e), yLo = yOf(b.mean - e);
        var cap = barW * Math.max(0.05, Math.min(0.9, +S.errCapW));
        out.push('<line x1="' + n2(b.xc) + '" y1="' + n2(yHi) + '" x2="' + n2(b.xc) + '" y2="' + n2(yLo)
          + '" stroke="' + S.errColor + '" stroke-width="' + n2(+S.errW) + '"/>');
        out.push('<line x1="' + n2(b.xc - cap) + '" y1="' + n2(yHi) + '" x2="' + n2(b.xc + cap) + '" y2="' + n2(yHi)
          + '" stroke="' + S.errColor + '" stroke-width="' + n2(+S.errW) + '"/>');
        out.push('<line x1="' + n2(b.xc - cap) + '" y1="' + n2(yLo) + '" x2="' + n2(b.xc + cap) + '" y2="' + n2(yLo)
          + '" stroke="' + S.errColor + '" stroke-width="' + n2(+S.errW) + '"/>');
      });
      out.push('</g>');
    }

    /* 坐标轴 */
    out.push('<line x1="' + n2(xL) + '" y1="' + n2(yTop - 2) + '" x2="' + n2(xL) + '" y2="' + n2(yBot)
      + '" stroke="' + S.axisColor + '" stroke-width="1"/>');
    out.push('<line x1="' + n2(xL) + '" y1="' + n2(yBot) + '" x2="' + n2(xR) + '" y2="' + n2(yBot)
      + '" stroke="' + S.axisColor + '" stroke-width="1"/>');

    var ang = ((+S.axisTextAngle) * Math.PI) / 180;
    ax.ticks.forEach(function (t) {
      var y = yOf(t);
      out.push('<line x1="' + n2(xL - 3) + '" y1="' + n2(y) + '" x2="' + n2(xL) + '" y2="' + n2(y)
        + '" stroke="' + S.axisColor + '" stroke-width="1"/>');
      var tf = '';
      var tx = xL - 5, ty = y + 1;
      if (+S.axisTextAngle) {
        tx = xL - 5 - Math.cos(ang) * 2;
        ty = y + Math.sin(ang) * 2;
        tf = ' transform="rotate(' + (-(+S.axisTextAngle)) + ' ' + n2(tx) + ' ' + n2(ty) + ')"';
      }
      out.push('<text x="' + n2(tx) + '" y="' + n2(ty + (+S.axisTextSize) * 0.34) + '" font-size="' + (+S.axisTextSize)
        + '" fill="' + S.labelColor + '" text-anchor="end"' + tf + '>' + fmtTick(t, 0) + '</text>');
    });

    /* x 轴标签 */
    bars.forEach(function (b) {
      var ty = yBot + 5 + (+S.axisTextSize) * 0.95;
      var tf = ' transform="rotate(' + (-(+S.axisTextAngle)) + ' ' + n2(b.xc) + ' ' + n2(ty) + ')"';
      out.push('<text x="' + n2(b.xc) + '" y="' + n2(ty) + '" font-size="' + ((+S.axisTextSize) * 1.05)
        + '" fill="' + S.labelColor + '" text-anchor="' + (+S.axisTextAngle ? 'end' : 'middle') + '"'
        + (+S.axisTextAngle ? tf : '') + '>' + esc(b.g.name) + '</text>');
    });

    /* y 轴标题 */
    if (S.yTitle) {
      var tx2 = xL - leftM + 7;
      out.push('<text x="' + n2(tx2) + '" y="' + n2((yTop + yBot) / 2) + '" font-size="' + (+S.yTitleSize)
        + '" fill="' + S.labelColor + '" text-anchor="middle" transform="rotate(-90 ' + n2(tx2)
        + ' ' + n2((yTop + yBot) / 2) + ')">' + esc(S.yTitle) + '</text>');
    }
    if (S.xTitle) {
      out.push('<text x="' + n2((xL + xR) / 2) + '" y="' + n2(yBot + botM - 2) + '" font-size="' + (+S.xTitleSize)
        + '" fill="' + S.labelColor + '" text-anchor="middle">' + esc(S.xTitle) + '</text>');
    }

    out.push('</g>');
    return out.join('');
  }

  /* ---------------- 导出 CSV（每个「分组+小分组」一行） ---------------- */
  function toCsv(data, st) {
    st = st || DEFAULT_STYLE;
    var lines = ['group,item,n,mean,sd,se'];
    data.groups.forEach(function (g) {
      g.items.forEach(function (it) {
        lines.push([g.name, it.name, it.n, round(it.mean, 4), round(it.sd, 4), round(it.se, 4)].join(','));
      });
    });
    return lines.join('\n');
  }

  root.CMP = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTES: PALETTES,
    PALETTE_NAMES: PALETTE_NAMES,
    parse: parse,
    render: render,
    ringAxis: ringAxis,
    centerAxis: centerAxis,
    fmtTick: fmtTick,
    fmtVal: fmtVal,
    toCsv: toCsv
  };
})(typeof window !== 'undefined' ? window : this);
