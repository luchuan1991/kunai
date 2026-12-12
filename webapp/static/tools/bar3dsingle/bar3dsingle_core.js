/* 3D 柱状图（单系列）内核
 *
 * 输入：两列 名称 / 数值。每个类别一根带厚度的方柱，柱顶标数值。
 *
 * 口径
 * ----
 * 1. 正交投影，azim / elev 与 line3d、surface3d、bar3d 完全同一套公式 ——
 *    同一平台里的几张 3D 图，视角语义必须一致，否则读者对不上。
 * 2. 柱子是"体"：顶面 + 朝向观察者的侧面，侧面压暗、顶面提亮；明暗只是立体感，
 *    不编码任何数据。
 * 3. 每根柱一色，颜色只作类别标识（不是数值高低）。要按数值上色请用色带卡。
 * 4. 数值标签写在柱顶上方；柱太矮时标签仍照写，位置固定在柱顶上方 —— 不随柱高跳动。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（十色）',
      colors: ['#40B6E6', '#FEB447', '#FF595D', '#001872', '#A7D952',
        '#E88BC4', '#FD8E61', '#2E6BFF', '#22D3EE', '#5B2BC4'] },
    vivid: { name: '浓烈',
      colors: ['#1E88E5', '#FB8C00', '#E53935', '#1A237E', '#7CB342',
        '#D81B60', '#F4511E', '#3949AB', '#00ACC1', '#8E24AA'] },
    soft: { name: '柔和',
      colors: ['#7EC8E3', '#F7C873', '#F29E9E', '#5C6BC0', '#B5D99C',
        '#E3B5D8', '#F5B08A', '#8FA9E8', '#8ED9DE', '#A48BD4'] },
    mono: { name: '单色梯度',
      colors: ['#08306b', '#14508f', '#2171b5', '#4292c6', '#6baed6',
        '#9ecae1', '#c6dbef', '#deebf7', '#2171b5', '#08306b'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 820, height: 520,
    azim: -62, elev: 18, zoom: 1,
    zScale: 7.4,                 /* 最高柱 = 多少倍格宽 */
    barW: 0.56, depth: 0.62,     /* 柱宽、柱深（都按格宽计） */
    scheme: 'platform', barColors: {},
    topLight: 0.16, sideDark: 0.2,
    grid: true, gridColor: '#e7eaf0',
    wall: true, wallColor: '#fbfcfd',
    showVal: true, valSize: 9, valDigits: 0, valBold: true, valColor: '#2f3542',
    catSize: 9, catColor: '#3a4252',
    tickSize: 8.5, tickColor: '#5b6472', tickCount: 7,
    xlab: 'X', ylab: 'Y', zlab: '', axisTitleSize: 10, axisColor: '#9aa3b2',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function hex2rgb(h) {
    const s = String(h || '#888').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function shade(hex, k) {
    const c = hex2rgb(hex);
    const t = k < 0 ? 0 : 255;
    const p = Math.abs(k);
    return rgb2hex(c.map((v) => v + (t - v) * p));
  }
  function fmtVal(v, d) {
    if (!isFinite(v)) return '';
    const n = Math.max(0, Math.min(3, d == null ? 0 : +d));
    const s = Math.abs(v).toFixed(n);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return (v < 0 ? '-' : '') + p.join('.');
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < cand.length; i++) if (f <= cand[i] + 1e-9) return +(mag * cand[i]).toFixed(10);
    return mag * 10;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim().toLowerCase());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iN = find(/^(name|item|category|类别|名称|变量)$/);
    let iV = find(/^(value|数值|值|count)$/);
    if (iN < 0) iN = 0;
    if (iV < 0) iV = 1;
    const items = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const name = String(t[i][iN] == null ? '' : t[i][iN]).trim();
      if (!name || !isNum(t[i][iV])) { skipped++; continue; }
      const v = parseFloat(t[i][iV]);
      if (!isFinite(v)) { skipped++; continue; }
      items.push({ name: name, v: v });
    }
    if (!items.length) throw new Error('没有可用的名称 + 数值行');
    return {
      items: items, n: items.length, skipped: skipped,
      vmax: Math.max.apply(null, items.map((o) => o.v)),
      vmin: Math.min.apply(null, items.map((o) => o.v)),
      nameHeader: t[0][iN] || 'name', valueHeader: t[0][iV] || 'value',
    };
  }

  /* ---------------- 投影（与 bar3d / line3d 同源） ---------------- */
  function basis(azDeg, elDeg) {
    const az = azDeg * Math.PI / 180, el = elDeg * Math.PI / 180;
    return {
      right: [-Math.sin(az), Math.cos(az), 0],
      up: [-Math.cos(az) * Math.sin(el), -Math.sin(az) * Math.sin(el), Math.cos(el)],
      depth: [Math.cos(az) * Math.cos(el), Math.sin(az) * Math.cos(el), Math.sin(el)],
    };
  }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

  function colorOf(st, name, idx) {
    if (st.barColors && st.barColors[name]) return st.barColors[name];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 820), H = Math.max(300, +st.height || 520);
    const font = st.font || 'Arial';
    const B = basis(+st.azim, +st.elev);
    const n = data.n;
    const zS = Math.max(1.5, +st.zScale || 7.4);
    const dmax = Math.max(1e-9, data.vmax);
    const z1 = (v) => Math.max(0, v) / dmax * zS;
    const dep = Math.max(0.2, Math.min(1.2, +st.depth || 0.62));
    const bw = Math.max(0.2, Math.min(0.92, +st.barW || 0.56));

    const axTop = (function () {
      const step = niceStep(dmax, Math.max(2, +st.tickCount || 7));
      return Math.ceil(dmax / step) * step;
    })();
    const yMax = z1(axTop);

    /* 场景 → 画布：等比例缩放，留出标签空间 */
    const padL = 62, padR = 26, padT = st.title ? 46 : 20, padB = 66;
    const L0 = padL, R0 = W - padR, T0 = padT, B0 = H - padB;
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    [[0, 0, 0], [n, 0, 0], [0, dep, 0], [n, dep, 0],
      [0, 0, yMax], [n, 0, yMax], [0, dep, yMax], [n, dep, yMax]].forEach((p) => {
      const sx = dot(p, B.right), sy = -dot(p, B.up);
      sxMin = Math.min(sxMin, sx); sxMax = Math.max(sxMax, sx);
      syMin = Math.min(syMin, sy); syMax = Math.max(syMax, sy);
    });
    const zoom = Math.max(0.4, Math.min(2.2, +st.zoom || 1));
    const sc = Math.min((R0 - L0) / ((sxMax - sxMin) || 1), (B0 - T0) / ((syMax - syMin) || 1))
      * 0.94 * zoom;
    const ox = (L0 + R0) / 2 - ((sxMin + sxMax) / 2) * sc;
    const oy = (T0 + B0) / 2 - ((syMin + syMax) / 2) * sc;
    const P = (p) => [ox + dot(p, B.right) * sc, oy - dot(p, B.up) * sc];
    const D = (p) => dot(p, B.depth);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const q = (pts, fill, stroke, sw) => {
      const d = pts.map((p, i) => (i ? 'L' : 'M') + r2(P(p)[0]) + ' ' + r2(P(p)[1])).join(' ') + ' Z';
      return '<path d="' + d + '" fill="' + fill + '"'
        + (stroke && stroke !== 'none' ? ' stroke="' + stroke + '" stroke-width="' + (sw || 0.6) + '"' : '') + '/>';
    };
    const line3 = (a, b, stroke, sw, dash) => {
      const p = P(a), r = P(b);
      return '<line x1="' + r2(p[0]) + '" y1="' + r2(p[1]) + '" x2="' + r2(r[0]) + '" y2="' + r2(r[1])
        + '" stroke="' + stroke + '" stroke-width="' + (sw || 1) + '"'
        + (dash ? ' stroke-dasharray="' + dash + '"' : '') + '/>';
    };

    /* 背板 + 网格：背板放在离视点最远的那一面 */
    const farY = D([0, 0, 0]) > D([0, dep, 0]) ? dep : 0;
    if (st.wall !== false) {
      out.push(q([[0, farY, 0], [n, farY, 0], [n, farY, yMax], [0, farY, yMax]],
        st.wallColor || '#fbfcfd', 'none'));
    }
    if (st.grid !== false) {
      const gc = st.gridColor || '#e7eaf0';
      for (let i = 0; i <= n; i++) out.push(line3([i, farY, 0], [i, farY, yMax], gc, 0.8));
      const step = niceStep(dmax, Math.max(2, +st.tickCount || 7));
      for (let v = 0; v <= axTop + 1e-9; v += step) {
        out.push(line3([0, farY, z1(v)], [n, farY, z1(v)], gc, 0.8));
      }
      /* 地面：沿 x 的淡线 */
      for (let i = 0; i <= n; i++) out.push(line3([i, 0, 0], [i, farY, 0], gc, 0.6));
    }

    /* 柱子：一根一根画，面按法线朝向可见性取舍 */
    const g = (1 - bw) / 2;
    const topK = Math.max(0, Math.min(0.6, +st.topLight || 0));
    const sideK = Math.max(0, Math.min(0.6, +st.sideDark || 0));
    /* 0 或负数不画柱：体块高度为 0 时只剩几条压扁的边，看着像画坏了 */
    const bars = data.items.map((it, i) => ({
      it: it, i: i, base: colorOf(st, it.name, i), z: z1(it.v),
      x0: i + g, x1: i + 1 - g, y0: 0, y1: dep,
    })).filter((b) => b.it.v > 0);
    bars.slice().sort((a, b) => D([(a.x0 + a.x1) / 2, (a.y0 + a.y1) / 2, 0]) - D([(b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, 0]))
      .forEach((b) => {
        const zz = b.z;
        /* 顶面 */
        out.push(q([[b.x0, b.y0, zz], [b.x1, b.y0, zz], [b.x1, b.y1, zz], [b.x0, b.y1, zz]],
          shade(b.base, topK), '#ffffff', 0.6));
        /* 朝向观察者的侧面：法线 · 深度 > 0 */
        if (dot([0, -1, 0], B.depth) > 0) {
          out.push(q([[b.x0, b.y0, 0], [b.x1, b.y0, 0], [b.x1, b.y0, zz], [b.x0, b.y0, zz]],
            b.base, '#ffffff', 0.6));
        }
        if (dot([0, 1, 0], B.depth) > 0) {
          out.push(q([[b.x0, b.y1, 0], [b.x1, b.y1, 0], [b.x1, b.y1, zz], [b.x0, b.y1, zz]],
            shade(b.base, -sideK), '#ffffff', 0.6));
        }
        if (dot([-1, 0, 0], B.depth) > 0) {
          out.push(q([[b.x0, b.y0, 0], [b.x0, b.y1, 0], [b.x0, b.y1, zz], [b.x0, b.y0, zz]],
            shade(b.base, -sideK), '#ffffff', 0.6));
        }
        if (dot([1, 0, 0], B.depth) > 0) {
          out.push(q([[b.x1, b.y0, 0], [b.x1, b.y1, 0], [b.x1, b.y1, zz], [b.x1, b.y0, zz]],
            shade(b.base, -sideK * 1.15), '#ffffff', 0.6));
        }
      });

    /* 数值：柱顶上方，固定偏移 */
    if (st.showVal !== false) {
      const vs = +st.valSize || 9;
      bars.forEach((b) => {
        const p = P([(b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, b.z]);
        out.push(T(p[0], p[1] - 6, fmtVal(b.it.v, st.valDigits), {
          size: vs, font: font, fill: st.valColor || '#2f3542', anchor: 'middle',
          weight: st.valBold ? '700' : '',
        }));
      });
    }

    /* 坐标轴与刻度 */
    const cs = +st.catSize || 9;
    const ts = +st.tickSize || 8.5;
    const ac = st.axisColor || '#9aa3b2';
    /* y 轴：左后竖线 + 刻度 */
    out.push(line3([0, farY, 0], [0, farY, yMax], ac, 1));
    const step2 = niceStep(dmax, Math.max(2, +st.tickCount || 7));
    for (let v = 0; v <= axTop + 1e-9; v += step2) {
      const p = P([0, farY, z1(v)]);
      out.push(T(p[0] - 7, p[1] + ts * 0.33, fmtVal(v, 0), {
        size: ts, font: font, fill: st.tickColor || '#5b6472', anchor: 'end',
      }));
    }
    /* x 轴：底边 + 类别名 */
    out.push(line3([0, 0, 0], [n, 0, 0], ac, 1));
    out.push(line3([0, 0, 0], [0, dep, 0], ac, 1));
    let catBottom = -Infinity;
    data.items.forEach((it, i) => {
      const p = P([i + 0.5, -0.34, 0]);
      catBottom = Math.max(catBottom, p[1] + cs * 0.4);
      out.push(T(p[0], p[1] + cs * 0.4, it.name, {
        size: cs, font: font, fill: st.catColor || '#3a4252', anchor: 'middle', weight: '600',
      }));
    });

    const ats = +st.axisTitleSize || 10;
    /* X 轴标题放在所有类别名下方（固定 22px），不然中间那个字母会和标题叠住 */
    if (st.xlab) {
      const cx = P([n / 2, 0, 0])[0];
      out.push(T(cx, Math.min(H - 8, catBottom + ats + 12), st.xlab, {
        size: ats, font: font, fill: '#4a5262', anchor: 'middle',
      }));
    }
    if (st.ylab) {
      const p = P([0, farY, yMax * 0.55]);
      out.push(T(p[0] - 46, p[1], st.ylab, {
        size: ats, font: font, fill: '#4a5262', anchor: 'middle', rotate: -90,
      }));
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    return [['name', 'value']].concat(data.items.map((o) => [o.name, o.v]))
      .map((r) => r.join(',')).join('\n');
  }

  root.B3S = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, colorOf: colorOf, fmtVal: fmtVal,
  };
})(typeof window !== 'undefined' ? window : global);
