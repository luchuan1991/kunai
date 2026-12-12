/* 饼状分组柱状图内核（pie rings + radial bars）
 *
 * 形态（对齐平台卡片截图）：
 *   · 从圆心往外一层层套环，一层 = 一个层级列；最内层是整圆，不留孔；
 *   · 每层的**颜色是固定的**（层色），层内每个扇形写自己的类别值；
 *   · 最外一圈是**径向柱**，长度 = 最后一个数值列，颜色也按这个数值上一条连续色标；
 *   · 左上角一根竖色标（连续）+ 每条层级的图例（色块 + 列名）。
 *
 * 口径（从截图逐像素量的）：
 *   圆心 (364.5,508.5)；环宽 34px × 5 层（0/34/68/102/136/169）→ 每层等宽，R = 5 环；
 *   柱子从 169 起长到 ~230（约 1.8 环宽）；
 *   层色实测 #F47169 / #FDB5AB / #EE9F58 / #F7BE84 / #C6E0AF（**不是**由浅到深的单色阶，是逐层指定的）；
 *   柱色按数值：10.2 → #1F8E76（深墨绿）、90.6 → #F0E478（黄），中间 6 档采样。
 *   按 64 个扇格逐格采色核对过：柱色随 Death 单调变黄，与 Rt 无关
 *   （所以平台图例上标 "Rt" 是标错了列，本卡按数值列命名）。
 */
(function (root) {
  'use strict';

  const LEVEL_COLORS = ['#F47169', '#FDB5AB', '#EE9F58', '#F7BE84', '#C6E0AF', '#DCEBD0', '#EAF3E4', '#F4F8EF'];
  const BAR_RAMP = ['#1F8E76', '#3FA374', '#6DB86C', '#94C767', '#C4D96E', '#F0E478'];
  const PALETTES = {
    original: { name: '原图层色（红→橙→浅绿）', levels: LEVEL_COLORS, bars: BAR_RAMP },
    cool: {
      name: '冷色（蓝→青→浅蓝）',
      levels: ['#4A78B5', '#8FB3D9', '#3F9CB0', '#A8D5DE', '#CBD9E8', '#E1EAF4', '#EFF4F9', '#F7FAFD'],
      bars: ['#1F4E79', '#2E6FA8', '#4E96C4', '#7FBBD6', '#B7DCEA', '#EAF6FB'],
    },
    green: {
      name: '绿色（深→浅）',
      levels: ['#3F7A4E', '#8FBF8A', '#6FA55C', '#B5D3A0', '#D3E4C4', '#E6F0DC', '#F1F7EC', '#F8FBF5'],
      bars: ['#1F5C36', '#31794A', '#4E9A5F', '#7CBB77', '#B2D79E', '#E8F3DC'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    levelColors: [],        /* 逐层覆盖色；空则用配色方案的层色 */
    startDeg: 0,            /* 0 = 12 点起顺时针（与截图一致） */
    innerR: 0,              /* >0 时最内层挖孔 */
    gapDeg: 0,              /* 扇形之间的缝隙（度） */
    strokeWidth: 1,
    strokeColor: '#FFFFFF',
    barMax: 0.36,           /* 柱子最长 = 0.36 倍环区外径（截图 61/169） */
    barWidth: 0.9,
    showRingText: true,
    ringTextRotate: false,   /* true = 字随角度转（原图样式）；false = 全部水平，窄扇格里更读得清 */
    ringTextSize: 6.5,
    ringTextColor: '#3A3A3A',
    showBarText: true,
    barTextDec: 2,
    barTextSize: 6.5,
    barTextColor: '#2B2B2B',
    legend: true,
    legendSize: 8,
    legendTitleSize: 9,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 820,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const v = parseInt(s, 16);
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
  }
  function rampAt(ramp, t) {
    const k = Math.max(0, Math.min(1, t)) * (ramp.length - 1);
    const i = Math.min(ramp.length - 2, Math.floor(k));
    const f = k - i;
    const a = hex2rgb(ramp[i]);
    const b = hex2rgb(ramp[i + 1]);
    return '#' + [0, 1, 2].map((j) => {
      const v = Math.round(a[j] + (b[j] - a[j]) * f);
      return ('0' + v.toString(16)).slice(-2);
    }).join('').toUpperCase();
  }

  /* 表头：前 n-1 列是层级，最后一列是数值 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { levels: [], leaves: [], vmin: 0, vmax: 0, empty: true, skipped: 0, nLeaf: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const last = nCol - 1;
    const hasHead = !isNum((rows[0] || [])[last]) && String((rows[0] || [])[last] || '') !== '';
    const body = hasHead ? rows.slice(1) : rows;
    const nLevel = Math.max(1, last);

    const leaves = [];
    let skipped = 0;
    let vmin = Infinity, vmax = -Infinity;
    body.forEach((r) => {
      if (!r || r.length === 0) { skipped++; return; }
      const v = r[last];
      if (!isNum(v)) { skipped++; return; }
      const path = [];
      for (let j = 0; j < nLevel; j++) path.push(String(r[j] == null ? '' : r[j]).trim() || '—');
      leaves.push({ path, value: +v });
      if (+v < vmin) vmin = +v;
      if (+v > vmax) vmax = +v;
    });
    if (!leaves.length) return empty;

    const levels = [];
    for (let j = 0; j < nLevel; j++) {
      const seen = [];
      leaves.forEach((lf) => { if (seen.indexOf(lf.path[j]) < 0) seen.push(lf.path[j]); });
      levels.push({ name: hasHead && head[j] ? head[j] : ('层级' + (j + 1)), values: seen });
    }
    return {
      levels, leaves, names: levels.map((l) => l.name),
      valueName: hasHead && head[last] ? head[last] : '数值',
      vmin, vmax, nLeaf: leaves.length, skipped, empty: false,
    };
  }

  /* 叶子等分角度，逐层向上聚合成节点 */
  function buildTree(data) {
    const n = data.nLeaf;
    const span = 360 / n;
    const layers = [];
    for (let d = 0; d < data.levels.length; d++) {
      const nodes = [];
      data.leaves.forEach((lf, i) => {
        const key = lf.path.slice(0, d + 1).join('\u0001');
        const lastNode = nodes[nodes.length - 1];
        if (lastNode && lastNode.key === key) {
          lastNode.a1 = (i + 1) * span;
          lastNode.count++;
        } else {
          nodes.push({ key, label: lf.path[d], a0: i * span, a1: (i + 1) * span, count: 1, depth: d });
        }
      });
      layers.push(nodes);
    }
    return { layers, span };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（前几列层级，最后一列数值）</text></svg>');
      return out.join('');
    }

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const tree = buildTree(data);
    const k = data.levels.length;
    const legW = st.legend ? Math.max(132, Math.round(st.legendSize * 15)) : 14;
    const pad = 14;
    const cx = pad + (W - legW - pad * 2) / 2;
    const cy = top + (H - top - pad) / 2;
    /* 给柱尖外面的数值标签留出余量，否则 12 点方向那串数字会被画布切掉 */
    const labelPad = st.showBarText ? st.barTextSize * 3.4 : 6;
    const avail = Math.min(W - legW - pad * 2, H - top - pad) / 2 - labelPad;
    const Rout = Math.max(40, avail) / (1 + (+st.barMax || 0.36));
    const rIn = Rout * Math.max(0, Math.min(0.55, +st.innerR || 0));
    const u = (Rout - rIn) / k;                    /* 每层环宽 */
    const barBase = Rout;
    const barLen = Rout * (+st.barMax || 0.36);

    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    const ann = (d0, d1, r0, r1) => {
      const big = (d1 - d0) > 180 ? 1 : 0;
      const p1 = pt(d0, r1);
      const p2 = pt(d1, r1);
      const p3 = pt(d1, r0);
      const p4 = pt(d0, r0);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + big + ' 1 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + big + ' 0 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };
    const gap = Math.max(0, +st.gapDeg || 0) / 2;
    const lvColors = pal.levels.map((c, i) => ((Array.isArray(st.levelColors) && st.levelColors[i]) || c));
    const barRamp = pal.bars;
    const vs = (data.vmax - data.vmin) || 1;
    const tOf = (v) => (v - data.vmin) / vs;

    /* ---- 逐层画环 ---- */
    tree.layers.forEach((nodes, d) => {
      const r0 = rIn + u * d;
      const r1 = r0 + u;
      nodes.forEach((nd) => {
        const d0 = a0 + nd.a0 + gap;
        const d1 = a0 + nd.a1 - gap;
        if (d1 <= d0) return;
        out.push('<path d="' + ann(d0, d1, r0, r1) + '" fill="' + lvColors[d % lvColors.length]
          + '" stroke="' + st.strokeColor + '" stroke-width="' + (+st.strokeWidth || 0) + '"><title>'
          + esc(data.levels[d].name) + '：' + esc(nd.label) + '（' + nd.count + ' 格）</title></path>');
        if (st.showRingText) {
          const mid = (d0 + d1) / 2;
          const p = pt(mid, (r0 + r1) / 2);
          /* 扇格太窄就只在够宽时写，否则文字会糊成一团 */
          const arcLen = (d1 - d0) * Math.PI / 180 * (r0 + r1) / 2;
          if (arcLen < String(nd.label).length * st.ringTextSize * 0.62) return;
          let rot = mid;
          if (rot > 90 && rot < 270) rot -= 180;
          const tf = st.ringTextRotate
            ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
          out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + st.ringTextSize * 0.34) + '" font-size="'
            + st.ringTextSize + '" fill="' + st.ringTextColor + '" text-anchor="middle"' + tf + '>'
            + esc(nd.label) + '</text>');
        }
      });
    });

    /* ---- 最外圈柱子 ---- */
    data.leaves.forEach((lf, i) => {
      const mid = a0 + i * tree.span + tree.span / 2;
      const half = tree.span * (+st.barWidth || 0.9) / 2 - gap;
      const len = (lf.value / (data.vmax || 1)) * barLen;
      const d0 = mid - half;
      const d1 = mid + half;
      if (d1 <= d0) return;
      out.push('<path d="' + ann(d0, d1, barBase, barBase + Math.max(0.5, len)) + '" fill="'
        + rampAt(barRamp, tOf(lf.value)) + '" stroke="' + st.strokeColor + '" stroke-width="'
        + Math.min(1, +st.strokeWidth || 0) + '"><title>'
        + esc(lf.path.join(' / ')) + '：' + lf.value + '</title></path>');
      if (st.showBarText) {
        const p = pt(mid, barBase + Math.max(0.5, len) + st.barTextSize * 2.0);
        let rot = mid - 90;
        if (rot > 90) rot -= 180;
        if (rot < -90) rot += 180;
        out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.barTextSize
          + '" fill="' + st.barTextColor + '" text-anchor="middle"'
          + ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')">'
          + (+lf.value).toFixed(Math.max(0, Math.min(4, +st.barTextDec))) + '</text>');
      }
    });

    /* ---- 图例：连续色标 + 层级色块 ---- */
    if (st.legend) {
      const gid = 'pgb_grad';
      const lx = W - legW - pad + 4;
      let ly = top + 10;
      out.push('<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">'
        + barRamp.map((c, i) => '<stop offset="' + (i / (barRamp.length - 1)).toFixed(3)
          + '" stop-color="' + c + '"/>').join('')
        + '</linearGradient></defs>');
      out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.legendTitleSize
        + '" font-weight="600" fill="#222222">' + esc(data.valueName) + '</text>');
      const gh = Math.min(150, H * 0.28);
      const gy = ly + 8;
      out.push('<rect x="' + n2(lx) + '" y="' + n2(gy) + '" width="14" height="' + n2(gh)
        + '" fill="url(#' + gid + ')"/>');
      [data.vmax, (data.vmax + data.vmin) / 2, data.vmin].forEach((v, i) => {
        out.push('<text x="' + n2(lx + 20) + '" y="' + n2(gy + gh * i / 2 + st.legendSize * 0.34)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + (+v).toFixed(2) + '</text>');
      });
      ly = gy + gh + st.legendSize * 2.4;
      data.levels.forEach((lv, d) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.85) + '" width="'
          + n2(st.legendSize) + '" height="' + n2(st.legendSize) + '" fill="'
          + lvColors[d % lvColors.length] + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 6) + '" y="' + n2(ly) + '" font-size="'
          + st.legendSize + '" fill="#222222">' + esc(lv.name) + '</text>');
        ly += st.legendSize * 1.7;
      });
    }

    out.push('</svg>');
    data.u = u; data.rOuter = Rout; data.span = tree.span;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [data.levels.map((l) => l.name).concat([data.valueName]).join(',')];
    data.leaves.forEach((lf) => lines.push(lf.path.concat([lf.value]).join(',')));
    return lines.join('\n');
  }

  root.PGB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, LEVEL_COLORS, BAR_RAMP, parse, render, toCsv, rampAt, buildTree };
})(typeof window !== 'undefined' ? window : this);
