/* 玫瑰气泡图内核（rose bubble chart）
 *
 * 结构
 * ----
 * 圆被等分成 N 个扇区（N = 数据行数，首列组别名）；半径方向分 K 圈（K = 数值列数）。
 * 每个扇区 × 每一圈 = 一个格子：
 *   · 散点（bubble）：气泡落在该圈环带中线，面积 ∝ 数值，圈内标数值
 *   · 柱状（bar）   ：从该圈内缘沿半径长出来的花瓣，长度 ∝ 数值，末端标数值
 * 哪几列画成气泡、哪几列画成花瓣，由 style.scatterCols 决定，其余列一律柱状。
 *
 * 口径
 * ----
 * 1. 环形图没有真正的"数值轴"，所有列共用同一个比例尺（全局最大值），
 *    这样跨圈、跨扇区比较才成立；换比例尺会让不同圈的数值不可比。
 * 2. 角度只编码"行"，不编码数值：扇区等宽，否则会读出并不存在的差异。
 * 3. 气泡面积按 sqrt 映射到半径（感知面积而非半径），柱长按线性映射。
 * 4. 同一圈内数值差异过大时，小的会被压到看不清 —— 这是设计限制，说明页写明。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    platform: ['#D6A276', '#9E2CB1', '#7982D8', '#7FCBE0', '#B2728C', '#F0501E',
      '#4F9D69', '#E3B23C', '#5B6BB5', '#C97B84'],
    cool: ['#1F6FB2', '#2E9BC0', '#4FB3A6', '#7CC6A0', '#A8D08D', '#D9C36B',
      '#E08A5F', '#C9636E', '#A5527E', '#6B4E9B'],
    warm: ['#8C2F39', '#B3453B', '#D2691E', '#E09B3D', '#E8C05A', '#B7A24A',
      '#7E8B3E', '#4E7A4B', '#2F6D6A', '#3A5A8C'],
    mono: ['#0B3C5D', '#155A83', '#2478A6', '#3E96C0', '#63B0D3', '#8CC7E0',
      '#B4DAEA', '#D3E9F3', '#E8F2F8', '#F4F8FB'],
  };
  const PALETTE_NAMES = {
    platform: '平台原色（推荐）', cool: '冷色系', warm: '暖色系', mono: '单色梯度',
  };

  const DEFAULT_STYLE = {
    width: 860, height: 680,
    palette: 'platform',
    /* 哪些列画成气泡；其余列画成花瓣 */
    scatterCols: null,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    axisShow: true, axisLabelColor: '#2f3542', labelSize: 10,
    xlab: '', ylab: '',
    ringGrid: true, ringGridColor: '#e8ebf2',
    showVal: true, valSize: 7.6, valColorAuto: true, valColor: '#ffffff', hideTinyVal: true,
    showRingName: false, ringNameSize: 9,
    legend: true, legendSize: 10, legendTitle: '图层（内 → 外）',
    opacity: 0.92, gap: 0.86, hole: 0.30, track: false,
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rot ? ' transform="rotate(' + o.rot.toFixed(1) + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) {
    return v != null && String(v).trim() !== '' && isFinite(parseFloat(String(v).replace(/,/g, '')));
  }
  function num(v) { return parseFloat(String(v).replace(/,/g, '')); }
  function fmtVal(v) {
    if (!isFinite(v)) return '';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v))
      : String(Math.round(v * 100) / 100);
  }
  /* 极坐标：0° 在正上方，顺时针为正 */
  function pol(cx, cy, r, deg) {
    const a = (deg - 90) * Math.PI / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  }
  /* 环形扇段（rIn 内半径 → rOut 外半径）。参数名不要用 r2，会和上面的取整函数撞名 */
  function wedgePath(cx, cy, rIn, rOut, a0, a1) {
    const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
    const p0 = pol(cx, cy, rOut, a0), p1 = pol(cx, cy, rOut, a1);
    const p2 = pol(cx, cy, rIn, a1), p3 = pol(cx, cy, rIn, a0);
    return 'M' + r2(p0[0]) + ' ' + r2(p0[1])
      + ' A' + r2(rOut) + ' ' + r2(rOut) + ' 0 ' + large + ' 1 ' + r2(p1[0]) + ' ' + r2(p1[1])
      + ' L' + r2(p2[0]) + ' ' + r2(p2[1])
      + ' A' + r2(rIn) + ' ' + r2(rIn) + ' 0 ' + large + ' 0 ' + r2(p3[0]) + ' ' + r2(p3[1]) + ' Z';
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());

    /* 首列恒为组别，其余列按"是否大部分为数值"判定数值列 */
    const names = [], cols = [];
    for (let j = 1; j < head.length; j++) {
      let ok = 0, tot = 0;
      for (let i = 1; i < t.length; i++) {
        const v = t[i][j];
        if (v == null || String(v).trim() === '') continue;
        tot++;
        if (isNum(v)) ok++;
      }
      if (tot && ok / tot >= 0.6) { names.push(head[j] || ('V' + j)); cols.push(j); }
    }
    if (!cols.length) throw new Error('除首列外没找到数值列');

    const cats = [], data = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const cat = t[i][0] == null ? '' : String(t[i][0]).trim();
      if (!cat) { skipped++; continue; }
      const v = cols.map((j) => (isNum(t[i][j]) ? num(t[i][j]) : NaN));
      if (v.every((x) => !isFinite(x))) { skipped++; continue; }
      cats.push(cat);
      data.push(v);
    }
    if (!cats.length) throw new Error('没有可用的组别行');

    const flat = [].concat.apply([], data).filter(isFinite);
    const vmax = Math.max.apply(null, flat);
    const vmin = Math.min.apply(null, flat);
    return {
      cats: cats, cols: names, data: data,
      n: cats.length, k: names.length, vmax: vmax, vmin: vmin,
      skipped: skipped, nameCol: head[0] || '组别',
    };
  }

  /* 默认拆分：前两列 + 末列画气泡，中间列画花瓣（K=6 时即 平台示例的 3+3） */
  function defaultScatter(cols) {
    if (cols.length <= 2) return cols.slice();
    if (cols.length === 3) return [cols[0], cols[2]];
    return [cols[0], cols[1], cols[cols.length - 1]];
  }

  function colorList(st) {
    return PALETTES[st.palette] || PALETTES.platform;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(460, +st.width || 860), H = Math.max(420, +st.height || 680);
    const font = st.font || 'Arial';
    const pal = colorList(st);
    const N = data.n, K = data.k;
    const scatter = (st.scatterCols && st.scatterCols.length) ? st.scatterCols : defaultScatter(data.cols);
    const isBubble = data.cols.map((c) => scatter.indexOf(c) >= 0);
    const colorOf = (k) => pal[k % pal.length];

    const showLegend = st.legend !== false;
    const legendW = showLegend ? 148 : 16;
    const cx = 14 + (W - legendW - 28) / 2;
    const cy = H / 2 + (st.title ? 6 : 0) - 4;
    const Rmax = Math.max(70, Math.min((W - legendW - 56) / 2, (H - (st.title ? 74 : 44) - 46) / 2));
    const R = Rmax;
    const hole = Math.max(0.08, Math.min(0.42, +st.hole || 0.17));
    const r0 = R * hole;
    const band = (R - r0) / K;

    const gap = Math.max(0.5, Math.min(0.98, st.gap == null ? 0.86 : +st.gap));
    const step = 360 / N;
    const half = step * gap / 2;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 圈网格 */
    if (st.ringGrid) {
      for (let k = 0; k <= K; k++) {
        out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(r0 + k * band)
          + '" fill="none" stroke="' + esc(st.ringGridColor || '#e8ebf2') + '" stroke-width="0.9"/>');
      }
    }

    /* 逐格绘制：先底色带，再气泡 / 花瓣，最后数值 */
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 0.92 : +st.opacity));
    const vmax = data.vmax > 0 ? data.vmax : 1;

    for (let i = 0; i < N; i++) {
      const a0 = i * step - half, a1 = i * step + half;
      for (let k = 0; k < K; k++) {
        const v = data.data[i][k];
        const ri = r0 + k * band, ro = ri + band;
        const col = colorOf(k);
        /* 环带底：默认不铺底色，只留细白缝，否则整圈淡色会把花瓣衬成一片糊 */
        const trackOn = st.track !== false;
        if (trackOn && !isBubble[k]) {
          out.push('<path d="' + wedgePath(cx, cy, ri, ro, a0, a1) + '" fill="' + esc(col)
            + '" fill-opacity="0.07" stroke="#fff" stroke-width="0.8"/>');
        }
        if (!isFinite(v)) continue;

        if (isBubble[k]) {
          /* 气泡：落在环带中线，半径 ∝ sqrt(值)；再受环带厚度与扇区弧长双重限制，
             否则大值气泡会压到隔壁扇区的数字上 */
          const ac = i * step;
          const rmid = (ri + ro) / 2;
          const arc = 2 * Math.PI * rmid * (half * 2) / 360;
          const cap = Math.min(band * 0.46, arc * 0.44);
          const rr = Math.max(band * 0.09, cap * Math.sqrt(Math.max(0, v) / vmax));
          const p = pol(cx, cy, rmid, ac);
          out.push('<circle cx="' + r2(p[0]) + '" cy="' + r2(p[1]) + '" r="' + r2(rr)
            + '" fill="' + esc(col) + '" fill-opacity="' + op + '" stroke="#fff" stroke-width="0.9">'
            + '<title>' + esc(data.cats[i] + ' · ' + data.cols[k] + ' = ' + fmtVal(v)) + '</title></circle>');
          if (st.showVal && !(st.hideTinyVal !== false && rr < 6.2)) {
            const inside = rr >= 8.5;
            const tp = inside ? p : pol(cx, cy, rmid + rr + 1, ac);
            out.push(T(tp[0], tp[1] + (st.valSize || 8) * 0.34, fmtVal(v), {
              size: +st.valSize || 8, font: font,
              fill: inside ? (st.valColorAuto === false ? (st.valColor || '#fff') : '#ffffff') : '#5b6472',
              anchor: 'middle',
              weight: inside ? '600' : '',
            }));
          }
        } else {
          /* 花瓣：从环带内缘沿半径长出，长度 ∝ 值 */
          const frac = Math.max(0, Math.min(1, v / vmax));
          const re = ri + Math.max(band * 0.06, band * 0.96 * frac);
          out.push('<path d="' + wedgePath(cx, cy, ri, re, a0, a1) + '" fill="' + esc(col)
            + '" fill-opacity="' + op + '" stroke="#fff" stroke-width="0.8">'
            + '<title>' + esc(data.cats[i] + ' · ' + data.cols[k] + ' = ' + fmtVal(v)) + '</title></path>');
          if (st.showVal) {
            const mid = (ri + re) / 2, pv = pol(cx, cy, mid, i * step);
            const dark = (re - ri) > band * 0.30;
            out.push(T(pv[0], pv[1] + (st.valSize || 8.5) * 0.34, fmtVal(v), {
              size: +st.valSize || 8.5, font: font,
              fill: dark ? '#ffffff' : '#4a5262', anchor: 'middle', weight: dark ? '600' : '',
            }));
          }
        }
      }
    }

    /* 圈名（可选）：在每个环带的 12 点位置内侧标列名 */
    if (st.showRingName) {
      for (let k = 0; k < K; k++) {
        const p = pol(cx, cy, r0 + k * band + band / 2, 0);
        out.push(T(p[0], p[1] + 3, data.cols[k], {
          size: +st.ringNameSize || 9, font: font, fill: '#ffffff', anchor: 'middle',
        }));
      }
    }

    /* 中心孔留白 */
    out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(r0) + '" fill="#fff"/>');

    /* 组别标签：沿半径外推，左右自动翻转 */
    if (st.axisShow !== false) {
      const ls = +st.labelSize || 10;
      for (let i = 0; i < N; i++) {
        const deg = i * step;
        const p = pol(cx, cy, R + 10, deg);
        let rot = deg;
        let anchor = 'start';
        if (deg > 90 && deg < 270) { rot = deg + 180; anchor = 'end'; }
        else if (deg > 20 && deg < 160) { anchor = 'start'; }
        const dy = deg > 180 ? 3.2 : deg > 0 ? 3.2 : 3.2;
        out.push(T(p[0], p[1] + dy, data.cats[i], {
          size: ls, font: font, fill: st.axisLabelColor || '#2f3542',
          anchor: anchor, rot: rot, weight: '500',
        }));
      }
    }

    /* 图例（内 → 外） */
    if (showLegend) {
      const lx = W - legendW + 12;
      let ly = cy - (K * 20 + 26) / 2 + 14;
      const ls = +st.legendSize || 10;
      if (st.legendTitle) {
        out.push(T(lx, ly, st.legendTitle, { size: ls - 0.5, font: font, fill: '#8b94a5' }));
        ly += 18;
      }
      for (let k = 0; k < K; k++) {
        out.push('<circle cx="' + r2(lx + 5) + '" cy="' + r2(ly - 3.4) + '" r="5" fill="'
          + esc(colorOf(k)) + '" fill-opacity="' + op + '"/>');
        out.push(T(lx + 16, ly, data.cols[k] + (isBubble[k] ? '  ●' : '  ▮'), {
          size: ls, font: font, fill: '#2f3542',
        }));
        ly += 20;
      }
    }

    if (st.title) {
      out.push(T(W / 2, 28, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    if (st.xlab) {
      out.push(T(cx, H - 12, st.xlab, {
        size: 10.5, font: font, fill: '#4a5262', anchor: 'middle',
      }));
    }
    if (st.ylab) {
      out.push(T(14, cy, st.ylab, {
        size: 10.5, font: font, fill: '#4a5262', anchor: 'middle', rot: 0,
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [[data.nameCol].concat(data.cols).join(',')];
    data.cats.forEach((c, i) => {
      out.push([c].concat(data.data[i].map((v) => (isFinite(v) ? v : ''))).join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.RBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, defaultScatter: defaultScatter,
  };
})(typeof window !== 'undefined' ? window : this);
