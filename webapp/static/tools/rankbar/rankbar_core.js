/* 动态排名图（ranked horizontal bar / bar-by-rank）
 *
 * 一行一个类目、一根横条一个数值，按数值从大到小自上而下排队；
 * 每根条一个颜色，条端外侧写数值，左侧留一条竖轴 + 类目名。
 *
 * 版式（对齐平台原卡片「动态排名图」）
 * ------------------------------------
 *   实测截图 1695×799（页面 DPR 1.56），折回设计稿 760×560：
 *   竖轴在 x=190（截图像素 314），800 的网格线在 x=690（889.5），
 *   也就是 800 个单位铺 500px → 0.625px/单位；轴顶 y=60（182）、轴底 y=496（684）。
 *   6 根条：间距 72.7（截图 83.6）、条高 50.8（截图 58.5）→ 条高比 0.70；
 *   条与轴之间上下各留一档 11px，条起点就在轴上。
 *
 * 三处容易被当成"画漏了"的地方
 * ------------------------------
 *   1) **没有横轴基线**。y=0 那条横线平台根本没画，横向只靠 5 条浅蓝灰竖网格
 *      （#e6ebf3）定标，刻度数字直接落在轴底下方 20px。这不是我漏画。
 *   2) **左边轴线上有 7 道短刻度**（每根条的上下边界各一道，含首尾），
 *      朝左伸 6px，比轴线浅一档（#9d9fa5）。
 *   3) 条是直角矩形、没有描边；相邻两根之间留 22px 白缝。
 *
 * 数值与颜色
 * ----------
 *   截图里的 6 根条：756 / 656 / 556 / 456 / 356 / 256，等差 100，是原卡的合成示例。
 *   配色按条序循环：#32cd32 #da70d6 #ff7f50 #f5ad1d #35ab33 #4587e7
 *   （前三个正好是 CSS 的 limegreen / orchid / coral，后三个是实测值）。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL），导出即矢量。
 * 「出场动画」用 SMIL 写在 SVG 里，默认关闭 —— 导出 PNG/PDF 拍到的是首帧，
 * 开着动画导出会得到一排空条。
 */
(function (root) {
  'use strict';

  const DW = 760, DH = 576;        /* 设计稿尺寸（560 是绘图区到轴标题，再留 16 的下缘） */
  const PL = 190, PR = 690;        /* 绘图区左右（800 个单位铺 500px） */
  const Y0 = 60, Y1 = 496;         /* 轴顶 / 轴底（6 根条 × 72.7） */

  const PALETTE = ['#32cd32', '#da70d6', '#ff7f50', '#f5ad1d', '#35ab33', '#4587e7'];

  const DEFAULT_STYLE = {
    width: DW, height: DH, bg: '#ffffff',
    /* 文字 */
    font: 'Arial', baseSize: 14.5, nameSize: 14.5, valSize: 14.5, tickSize: 14.5,
    nameColor: '#000000', valColor: '#333333', tickColor: '#000000',
    weight: '400',
    /* 标题 */
    titleOn: false, title: '', titleSize: 16, titleColor: '#1a1a1a', titleBold: true,
    /* 条 */
    barRatio: 0.70,                 /* 条高 / 间距，原卡 50.8/72.7 */
    capR: 15.5,                     /* 右端圆角半径；左端贴轴是直角，0 = 全直角 */
    sort: 'desc',                   /* desc / asc / asis */
    valOn: true, valDec: 0, valGap: 6.5, thousand: false,
    palette: PALETTE.slice(),
    /* 轴 */
    pl: PL, pr: PR, plAuto: true,
    yMin: '', yMax: '', yStep: '',
    gridOn: true, gridColor: '#e6ebf3', axisOn: true, axisColor: '#8a8c94', axisW: 1,
    tickOn: true, tickLen: 6, markColor: '#9d9fa5',   /* 左轴那 7 道短刻度 */
    xtickOn: true, xtickGap: 20,
    axisTitle: '（数量）', axisTitleOn: true, axisTitleSize: 16, axisTitleColor: '#000000',
    /* 出场动画（仅预览；导出请关掉） */
    anim: false, animDur: 0.6, animStagger: 0.09,
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Helvetica Neue", "Microsoft YaHei", sans-serif'; }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/[,，\s]/g, '').replace(/[%％]$/, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    return parseFloat(s);
  }
  function fmt(v, dec) {
    if (v == null || !isFinite(v)) return '';
    const d = dec == null ? 0 : dec;
    const s = d === 0 ? String(Math.round(v)) : Number(v).toFixed(d);
    return s;
  }
  function withSep(s, on) {
    if (!on) return s;
    const m = /^([+-]?)(\d+)(\.\d*)?$/.exec(s);
    if (!m) return s;
    return m[1] + m[2].replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (m[3] || '');
  }
  function n1(v) { return (Math.round(v * 10) / 10).toFixed(1); }

  function T(x, y, txt, o) {
    o = o || {};
    return '<text x="' + n1(x) + '" y="' + n1(y) + '"'
      + ' font-family="' + fam(o.font || 'Arial') + '"'
      + ' font-size="' + (o.size || 14.5) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + (o.fill || '#000') + '"'
      + ' text-anchor="' + (o.anchor || 'middle') + '"'
      + (o.cls ? ' class="' + o.cls + '"' : '')
      + '>' + esc(txt) + '</text>';
  }

  /* 估宽：中文按一个字号，西文按 0.55 个字号 —— 只用来决定左缘留白够不够 */
  function estW(s, fs) {
    let w = 0;
    for (const ch of String(s)) w += /[\u2e80-\u9fff\uff00-\uffef]/.test(ch) ? fs : fs * 0.55;
    return w;
  }

  /* ---------------- 数据 ---------------- */
  /* 两列：名称 / 数值。首行是表头还是数据，按「第二格能不能读成数」判断。 */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表格是空的');
    const clean = rows.filter((r) => r && r.length && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!clean.length) throw new Error('表格是空的');

    let start = 0, head = ['name', 'value'];
    const second = clean[0][1];
    if (num(second) == null && clean.length > 1 && num(clean[1][1]) != null) {
      head = [String(clean[0][0] == null ? 'name' : clean[0][0]), String(second == null ? 'value' : second)];
      start = 1;
    }

    const names = [], vals = [];
    for (let i = start; i < clean.length; i++) {
      const r = clean[i];
      const v = num(r[1]);
      if (v == null) continue;                     /* 数值读不出来就跳过这一行 */
      names.push(String(r[0] == null ? '' : r[0]).trim() || String(names.length + 1));
      vals.push(v);
    }
    if (!names.length) throw new Error('没找到数值：第二列得是数');
    return { head: head, names: names, vals: vals, n: names.length };
  }

  function build(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const pal = (s.palette && s.palette.length) ? s.palette : PALETTE;
    let idx = d.names.map((_, i) => i);
    const mode = s.sort || 'desc';
    if (mode === 'desc') idx.sort((a, b) => d.vals[b] - d.vals[a] || a - b);
    else if (mode === 'asc') idx.sort((a, b) => d.vals[a] - d.vals[b] || a - b);

    const bars = idx.map((i, k) => ({
      name: d.names[i], value: d.vals[i],
      src: i, rank: k + 1,
      color: pal[k % pal.length],
    }));
    let lo = Math.min.apply(null, d.vals), hi = Math.max.apply(null, d.vals);
    if (lo > 0) lo = 0;
    return { n: bars.length, bars: bars, head: d.head, lo: lo, hi: hi,
      sum: d.vals.reduce((a, b) => a + b, 0) };
  }

  /* 数值轴：0 起，约 5 档（原卡 800 → 步长 200） */
  function axisOf(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const manMin = s.yMin === '' || s.yMin == null ? null : +s.yMin;
    const manMax = s.yMax === '' || s.yMax == null ? null : +s.yMax;
    const manStep = s.yStep === '' || s.yStep == null ? null : +s.yStep;

    let min = isFinite(manMin) && manMin != null ? manMin : (d.lo < 0 ? d.lo : 0);
    let hi = isFinite(manMax) && manMax != null ? manMax : d.hi;
    if (hi <= min) hi = min + 1;

    let step;
    if (isFinite(manStep) && manStep > 0) {
      step = manStep;
    } else {
      const raw = (hi - min) / 5;
      const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
      const norm = raw / mag;
      step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    }
    let max = isFinite(manMax) && manMax != null ? hi : Math.ceil(hi / step - 1e-9) * step;
    if (max <= min) max = min + step;
    const n = Math.max(1, Math.round((max - min) / step));
    return { min: min, max: max, step: step, n: n };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = +s.width || DW, H = +s.height || DH;
    const fs = +s.baseSize || 14.5;
    const ax = axisOf(d, s);
    const n = d.n;

    /* 左缘留白：类目名太长时自动外扩（原卡单字母 190 就够） */
    let pl = +s.pl || PL;
    if (s.plAuto) {
      let need = 0;
      d.bars.forEach((b) => { need = Math.max(need, estW(b.name, +s.nameSize || fs)); });
      pl = Math.max(pl, Math.min(340, need + 26));
    }
    pl = Math.max(60, Math.min(420, pl));
    let pr = +s.pr || PR;
    if (pr <= pl + 80) pr = pl + 120;
    const plotW = pr - pl;
    const pitch = (Y1 - Y0) / Math.max(1, n);
    const bh = Math.max(2, pitch * Math.max(0.05, Math.min(0.95, +s.barRatio || 0.7)));

    const xOf = (v) => pl + (v - ax.min) / ((ax.max - ax.min) || 1) * plotW;
    const zeroX = Math.max(pl, Math.min(pr, xOf(0)));

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + DW + ' ' + DH + '">');
    out.push('<rect x="0" y="0" width="' + DW + '" height="' + DH + '" fill="' + s.bg + '"/>');

    /* ---------- 竖向网格（原卡只有竖线，没有横线） ---------- */
    if (s.gridOn) {
      let g = '<g stroke="' + s.gridColor + '" stroke-width="1">';
      for (let i = 0; i <= ax.n; i++) {
        const v = ax.min + i * ax.step;
        const X = xOf(v);
        if (i === 0 && s.axisOn) continue;          /* 与轴线重合，不重复画 */
        g += '<line x1="' + n1(X) + '" y1="' + Y0 + '" x2="' + n1(X) + '" y2="' + Y1 + '"/>';
      }
      out.push(g + '</g>');
    }

    /* ---------- 轴线 + 左侧 7 道短刻度 ---------- */
    if (s.axisOn) {
      out.push('<line x1="' + n1(pl) + '" y1="' + Y0 + '" x2="' + n1(pl) + '" y2="' + Y1
        + '" stroke="' + s.axisColor + '" stroke-width="' + (+s.axisW || 1) + '"/>');
    }
    if (s.tickOn) {
      let tk = '<g stroke="' + s.markColor + '" stroke-width="1">';
      for (let i = 0; i <= n; i++) {
        const Y = Y0 + pitch * i;
        tk += '<line x1="' + n1(pl) + '" y1="' + n1(Y) + '" x2="' + n1(pl - (+s.tickLen || 6)) + '" y2="' + n1(Y) + '"/>';
      }
      out.push(tk + '</g>');
    }

    /* ---------- 条：左端贴轴直角、右端圆头（原卡的圆角只落在右端） ---------- */
    const capR = Math.max(0, +s.capR || 0);
    const dur = Math.max(0.1, +s.animDur || 0.6);
    const stag = Math.max(0, +s.animStagger || 0.09);
    const defs = [];
    let g = '<g>';
    d.bars.forEach((b, i) => {
      const cy = Y0 + pitch * i + pitch / 2;
      const xa = xOf(Math.min(0, b.value)), xb = xOf(Math.max(0, b.value));
      const w = Math.max(0.6, Math.abs(xb - xa));
      const x = Math.min(xa, xb);
      const y = cy - bh / 2;
      const r = Math.min(capR, bh / 2, w);
      let shape;
      if (r > 0.5) {
        const p = 'M' + n1(x) + ' ' + n1(y)
          + 'H' + n1(x + w - r)
          + 'A' + n1(r) + ' ' + n1(r) + ' 0 0 1 ' + n1(x + w) + ' ' + n1(y + r)
          + 'V' + n1(y + bh - r)
          + 'A' + n1(r) + ' ' + n1(r) + ' 0 0 1 ' + n1(x + w - r) + ' ' + n1(y + bh)
          + 'H' + n1(x) + 'Z';
        shape = '<path d="' + p + '" fill="' + b.color + '"';
      } else {
        shape = '<rect x="' + n1(x) + '" y="' + n1(y) + '" width="' + n1(w) + '" height="' + n1(bh)
          + '" fill="' + b.color + '"';
      }
      /* 出场动画：用一个宽度递增的 clipPath 从左往右擦出来
       * —— 直接给 rect 的 width 加 animate 只有直角柱成立，圆头柱得靠裁剪 */
      if (s.anim) {
        const cid = 'rbc' + i;
        defs.push('<clipPath id="' + cid + '"><rect x="' + n1(x) + '" y="' + n1(y) + '" width="'
          + n1(w) + '" height="' + n1(bh) + '"><animate attributeName="width" from="0" to="' + n1(w)
          + '" dur="' + dur + 's" begin="' + n1(i * stag) + 's" fill="freeze" calcMode="spline"'
          + ' keyTimes="0;1" keySplines="0.25 0.1 0.25 1"/></rect></clipPath>');
        shape += ' clip-path="url(#' + cid + ')"';
      }
      g += shape + ' data-rank="' + b.rank + '"/>';
    });
    if (defs.length) out.push('<defs>' + defs.join('') + '</defs>');
    out.push(g + '</g>');

    /* ---------- 数值标签：条端外侧 8px，垂直居中 ---------- */
    if (s.valOn) {
      const vl = [];
      d.bars.forEach((b, i) => {
        const cy = Y0 + pitch * i + pitch / 2;
        const pos = b.value >= 0;
        const X = pos ? xOf(b.value) + (+s.valGap || 8) : xOf(b.value) - (+s.valGap || 8);
        const anim = s.anim
          ? '<animate attributeName="opacity" from="0" to="1" dur="0.3s" begin="'
            + n1(i * stag + dur * 0.35) + 's" fill="freeze"/>'
          : '';
        vl.push('<text x="' + n1(X) + '" y="' + n1(cy + (+s.valSize || fs) * 0.35) + '"'
          + ' font-family="' + fam(s.font) + '" font-size="' + (+s.valSize || fs) + '"'
          + (s.weight && s.weight !== '400' ? ' font-weight="' + s.weight + '"' : '')
          + ' fill="' + s.valColor + '" text-anchor="' + (pos ? 'start' : 'end') + '"'
          + ' data-val="' + esc(b.name) + '">' + esc(withSep(fmt(b.value, +s.valDec || 0), s.thousand)) + anim + '</text>');
      });
      out.push(vl.join(''));
    }

    /* ---------- 类目名：轴左 10px，右对齐，垂直居中 ---------- */
    const nl = [];
    d.bars.forEach((b, i) => {
      const cy = Y0 + pitch * i + pitch / 2;
      nl.push(T(pl - 10, cy + (+s.nameSize || fs) * 0.35, b.name, {
        font: s.font, size: +s.nameSize || fs, weight: s.weight, fill: s.nameColor, anchor: 'end',
      }));
    });
    out.push(nl.join(''));

    /* ---------- 刻度数字：轴底下方 20px，居中对齐网格线 ---------- */
    if (s.xtickOn) {
      const tl = [];
      for (let i = 0; i <= ax.n; i++) {
        const v = ax.min + i * ax.step;
        const dec = Math.abs(ax.step - Math.round(ax.step)) < 1e-9 ? 0 : 1;
        tl.push(T(xOf(v), Y1 + (+s.xtickGap || 20), withSep(fmt(v, dec), s.thousand), {
          font: s.font, size: +s.tickSize || fs, weight: s.weight, fill: s.tickColor,
        }));
      }
      out.push(tl.join(''));
    }

    /* ---------- 轴标题 ---------- */
    if (s.axisTitleOn && s.axisTitle) {
      out.push(T((pl + pr) / 2, Y1 + (+s.xtickGap || 20) + 38, s.axisTitle, {
        font: s.font, size: +s.axisTitleSize || 16, weight: '700', fill: s.axisTitleColor,
      }));
    }

    /* ---------- 标题 ---------- */
    if (s.titleOn && s.title) {
      out.push(T((pl + pr) / 2, 30, s.title, {
        font: s.font, size: +s.titleSize || 16, weight: s.titleBold ? '700' : '400', fill: s.titleColor,
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d) {
    const lines = ['排名,名称,数值'];
    d.bars.forEach((b) => lines.push([b.rank, b.name, b.value].join(',')));
    return lines.join('\n') + '\n';
  }

  root.RANKBAR = {
    DW: DW, DH: DH, PL: PL, PR: PR, Y0: Y0, Y1: Y1, PALETTE: PALETTE,
    parseRows: parseRows, build: build, axisOf: axisOf, render: render, toCsv: toCsv,
    fmt: fmt, withSep: withSep, esc: esc, estW: estW,
    DEFAULT_STYLE: DEFAULT_STYLE,
  };
})(window);
